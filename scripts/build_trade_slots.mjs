// node scripts/build_trade_slots.mjs
// Offline join: the affix catalogue has slot/side but no Trade2 IDs. Keep the
// numeric suffixes only. Trade2 type, scope and option remain authoritative.
import { readFileSync, existsSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = new URL('../', import.meta.url);
const read = path => readFileSync(new URL(path, root), 'utf8');
const rows = path => read(`output/${path}.jsonl`).trim().split(/\r?\n/).map(JSON.parse);
const resource = name => JSON.parse(read(`desktop_tauri/src-tauri/resources/${name}.json`));
const target = new URL('desktop_tauri/src-tauri/src/market_client/slots.json', root);
const catalog = resource('poe2_affix_catalog');
const slots = {}, bases = {}, skills = {};
const bySlug = {
  Foci: 'armour.focus', Shields: 'armour.shield', Tower_Shields: 'armour.shield',
  Crest_Shields: 'armour.shield', Targes: 'armour.shield', Bucklers: 'armour.buckler',
  Quivers: 'armour.quiver', Daggers: 'weapon.dagger', Bows: 'weapon.bow',
  Crossbows: 'weapon.crossbow', Spears: 'weapon.spear', Wands: 'weapon.wand',
  Staves: 'weapon.staff', Sceptres: 'weapon.sceptre', Quarterstaves: 'weapon.warstaff',
  One_Hand_Maces: 'weapon.onemace', Two_Hand_Maces: 'weapon.twomace',
  One_Hand_Swords: 'weapon.onesword', Two_Hand_Swords: 'weapon.twosword',
  One_Hand_Axes: 'weapon.oneaxe', Two_Hand_Axes: 'weapon.twoaxe',
  Talismans: 'weapon.talisman', Flails: 'weapon.flail', Claws: 'weapon.claw',
  Helmets: 'armour.helmet', Gloves: 'armour.gloves', Boots: 'armour.boots',
  Body_Armours: 'armour.chest', Amulets: 'accessory.amulet', Rings: 'accessory.ring',
  Belts: 'accessory.belt', Charms: 'flask.charm', Life_Flasks: 'flask.life',
  Mana_Flasks: 'flask.mana', Jewels: 'jewel',
};
const slotFor = slug => bySlug[slug.replace(/(_(?:str|dex|int))+$/, '')];
const byClass = Object.fromEntries(catalog.categories.map(({ cat, slug }) =>
  [cat.split('(')[0], slotFor(slug)]));
Object.assign(byClass, { 珠宝: 'jewel', 塔盾: 'armour.shield', 纹章盾: 'armour.shield', 圆盾: 'armour.shield' });

function skeleton(text) {
  return text.toLowerCase()
    .replace(/\((local|global|charm|flask|jewel|区域|全域|咒符|药剂|珠宝)\)/g, '')
    .replace(/\([+-]?\d+(?:\.\d+)?\s*[—–~-]\s*[+-]?\d+(?:\.\d+)?\)/g, '#')
    .replace(/\d+(?:\.\d+)?/g, '#').replace(/[^\p{L}#]/gu, '');
}
const stats = new Map(), skillNames = new Map();
for (const stat of resource('trade2_stats_map')) {
  if (stat.t === 'skill') {
    for (const text of [stat.cn, stat.cn_alt].filter(Boolean)) {
      const key = skeleton(text.split('#').at(-1));
      if (!skillNames.has(key)) skillNames.set(key, new Set());
      skillNames.get(key).add(stat.id);
    }
  }
  const numeric = stat.id.match(/\.stat_(\d+)$/);
  if (!numeric || stat.t === 'sanctum') continue;
  for (const text of [stat.en, stat.cn, stat.cn_alt]) {
    if (!text) continue;
    const key = skeleton(text);
    if (!stats.has(key)) stats.set(key, new Set());
    stats.get(key).add(Number(numeric[1]));
  }
}
function record(slot, side, text) {
  if (!slot || !text) return;
  for (const part of text.split(/ \/ |\n/)) {
    const matches = stats.get(skeleton(part));
    if (!matches) continue;
    const bucket = (slots[slot] ??= {})[side] ??= new Set();
    for (const id of matches) bucket.add(id);
  }
}
for (const { c, a, cn, en, f } of catalog.mods) {
  const slot = slotFor(catalog.categories[c].slug);
  const side = catalog.affix_types[a];
  record(slot, side, cn);
  record(slot, side, en);
  // The local affix is listed only as a reduction. Trade2 indexes this
  // exact family as an increase with a negative roll, not as a map penalty.
  if (f?.includes('LocalAttributeRequirements') && cn?.startsWith('属性需求降低')) {
    record(slot, side, cn.replace('属性需求降低', '属性需求提高'));
  }
  if (side === 'bonded') {
    if (cn) record(slot, side, `羁绊：${cn}`);
    if (en) record(slot, side, `Bonded: ${en}`);
  }
}
function recordSkills(slot, names) {
  if (!slot) return;
  for (const name of names || []) {
    for (const id of skillNames.get(skeleton(name.name || name)) || []) {
      (skills[id] ??= new Set()).add(slot);
    }
  }
}
const inTrade = new Set(resource('trade2_items_map').map(x => x.t?.toLowerCase()));
for (const row of rows('bases/poe2_bases')) {
  const slot = slotFor(row.category_slug);
  const key = row.name_en?.trim().toLowerCase();
  if (!slot) continue;
  if (key && inTrade.has(key)) (bases[slot] ??= new Set()).add(key);
  recordSkills(slot, row.granted_skills);
  for (const text of row.implicits) record(slot, 'implicit', text);
}
for (const row of rows('uniques/poe2_uniques')) {
  const slot = byClass[row.item_class];
  recordSkills(slot, row.granted_skills);
  for (const text of row.implicit_mods) record(slot, 'implicit', text);
  for (const text of row.explicit_mods) record(slot, 'unique', text);
}

// The optional local jewel tables are missing from the equipment catalogue.
// A source checkout without this cache reuses the last complete jewel snapshot.
const jewels = ['Emerald', 'Diamond', 'Ruby', 'Sapphire'].flatMap(gem =>
  [gem, `Time-Lost_${gem}`].map(name => `cache/${name}.html`));
if (jewels.every(path => existsSync(new URL(path, root)))) {
  for (const path of jewels) {
    const data = JSON.parse(read(path).match(/new ModsView\((\{[^\n]+\})\);/)[1]);
    for (const source of ['normal', 'liquid', 'desecrated', 'corrupted', 'corruption_upgrade']) {
      for (const row of data[source] || []) {
        const side = source.startsWith('corrupt') ? 'corrupted' : source === 'desecrated'
          ? source : row.ModGenerationTypeID === '1' ? 'prefix' : 'suffix';
        record('jewel', side, row.str.replace(/<[^>]*>/g, ''));
      }
    }
  }
} else {
  const previous = JSON.parse(readFileSync(target, 'utf8')).slots.jewel;
  for (const side of ['prefix', 'suffix', 'corrupted', 'desecrated']) {
    if (previous[side]) slots.jewel[side] = new Set(previous[side]);
  }
}
const sorted = obj => Object.keys(obj).sort();
const slotLines = sorted(slots).map(slot => {
  const fields = sorted(slots[slot]).map(k =>
    `      "${k}": ${JSON.stringify([...slots[slot][k]].sort((a, b) => a - b))}`);
  return `    "${slot}": {\n${fields.join(',\n')}\n    }`;
});
const baseLines = sorted(bases).map(slot => `    "${slot}": ${JSON.stringify([...bases[slot]].sort())}`);
const skillLines = sorted(skills).map(id => `    "${id}": ${JSON.stringify([...skills[id]].sort())}`);
writeFileSync(target, `{\n  "slots": {\n${slotLines.join(',\n')}\n  },\n  "skills": {\n${skillLines.join(',\n')}\n  },\n  "bases": {\n${baseLines.join(',\n')}\n  }\n}\n`);
console.log(`Generated ${fileURLToPath(target)}: ${slotLines.length} slot profiles.`);
