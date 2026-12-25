// Offline: node --test tests/trade_categories.test.mjs
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import ts from 'typescript';

// Load the production TypeScript/TSX in memory, without mounting an overlay,
// importing the Tauri bridge, reading the clipboard or connecting to a model.
function loadOverlay(file, modules, extraExports = '') {
  const source = readFileSync(new URL(`../src/overlays/${file}`, import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(`${source}\n${extraExports}`, {
    fileName: file,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact', esModuleInterop: true,
    },
  });
  const exports = {};
  new Function('exports', 'require', outputText)(exports, (id) => {
    assert.ok(Object.hasOwn(modules, id), `Unexpected dependency: ${id}`);
    return modules[id];
  });
  return exports;
}

const catalog = JSON.parse(readFileSync(
  new URL('../src-tauri/src/market_client/categories.json', import.meta.url), 'utf8',
));
const categories = loadOverlay('tradeCategories.ts', {
  '../../src-tauri/src/market_client/categories.json': catalog,
  './modTints': loadOverlay('modTints.ts', {
    '../../crates/poe2lab_engines/src/affix_colors.json': JSON.parse(readFileSync(
      new URL('../crates/poe2lab_engines/src/affix_colors.json', import.meta.url), 'utf8',
    )),
    '../../crates/poe2lab_engines/src/affix_tiers.json': JSON.parse(readFileSync(
      new URL('../crates/poe2lab_engines/src/affix_tiers.json', import.meta.url), 'utf8',
    )),
  }),
});
const { itemFacts } = loadOverlay('PriceAiDialog.tsx', {
  './tradeCategories': categories, '../api/tauri': {}, 'preact/hooks': {}, 'preact/jsx-runtime': {},
}, 'export { itemFacts };');

// Keep expectations independent of the shared catalog. Every fixture contains
// mutually incompatible fields, as if switching from one category to another.
const profiles = {
  attack: 'weapon weapon.bow weapon.crossbow weapon.warstaff weapon.spear weapon.onemace weapon.twomace weapon.onesword weapon.twosword weapon.oneaxe weapon.twoaxe weapon.dagger weapon.claw weapon.flail weapon.talisman',
  caster: 'weapon.wand weapon.staff',
  sceptre: 'weapon.sceptre',
  armour: 'armour armour.helmet armour.chest armour.gloves armour.boots armour.focus',
  shield: 'armour.shield armour.buckler',
  accessory: 'armour.quiver accessory accessory.amulet accessory.ring accessory.belt',
  jewel: 'jewel',
  flask: 'flask flask.life flask.mana flask.charm',
  gem: 'gem gem.activegem gem.metagem',
  support: 'gem.supportgem',
  currency: 'currency currency.omen',
  waystone: 'map.waystone',
  tablet: 'map.tablet',
  area: 'map.logbook map.barya map.ultimatum',
  other: 'map',
};
const cases = Object.entries(profiles).flatMap(([profile, names]) =>
  names.split(' ').map((category) => [category, profile]));

function fixture(category) {
  return {
    trade2_category: category, rarity: '稀有', corrupted: false, ilvl: 83, quality: 20,
    sockets: 3, gem_level: 19, tablet_uses: 6, area_level: 78, waystone_tier: 15,
    waystone_stats: { drop_chance: 80, packsize: 20, iir: 40, rare_monsters: 20 },
    local_stats: {
      pdps: 400, edps: 30, total_dps: 430, spirit: 120,
      armour: 200, evasion: 100, energy_shield: 40, block: 20,
    },
    implicits: [], enchants: [],
    explicits: [{ stat_id: 'explicit.stat_210067635', roll_val: 18, tier: 2, raw: 'PRIVATE MOD' }],
    raw_cleaned: 'PRIVATE CLIPBOARD', account: 'PRIVATE ACCOUNT', name: 'PRIVATE ITEM',
    base_type: 'PRIVATE BASE', listings: ['PRIVATE LISTING'], instant_price: { price_source: 'PRIVATE' },
  };
}

test('exactly the 48 supported categories plus the unrestricted selector', () => {
  const ids = categories.CATEGORIES.map(({ val }) => val);
  assert.equal(ids.length, 49);
  assert.deepEqual(ids.sort(), ['', ...cases.map(([category]) => category)].sort());
});

for (const [category, profile] of cases) {
  test(`${category}: isolated search filters and anonymous AI attributes`, () => {
    const item = fixture(category);
    const criteria = categories.itemCriteria(item);
    const is = (...list) => list.includes(profile);
    const equipment = is('attack', 'caster', 'sceptre', 'armour', 'shield');
    const gem = is('gem', 'support');
    const defence = is('armour', 'shield');
    const hasMods = !gem && !is('currency');
    const craftable = equipment || is('accessory');
    const expected = {
      rarity: !gem && !is('currency', 'area', 'other'),
      ilvl: craftable || is('jewel', 'flask'), quality: craftable || gem || is('flask'),
      mods: hasMods, craft: craftable, corrupted: !is('currency', 'flask', 'other'),
      req: craftable || gem || is('flask'), dps: is('attack'), spirit: is('sceptre'),
      rune_sockets: equipment, defence, block: is('shield'), gem_level: gem,
      gem_sockets: is('gem'), stack_size: is('currency'), waystone: is('waystone'),
      tablet: is('tablet'), area_level: is('area'),
    };
    for (const [key, allowed] of Object.entries(expected)) {
      assert.equal(criteria.allows(key), allowed, key);
    }
    assert.equal(criteria.useBase, gem || is('currency', 'tablet'));
    assert.equal(categories.itemCriteria({ ...item, rarity: '普通' }).craft, craftable);
    assert.deepEqual(criteria.extra, {
      ...(equipment && { rune_sockets_min: '3' }),
      ...(defence && { ar_min: '170', ev_min: '85' }),
      ...(is('shield') && { block_min: '17' }),
      ...(gem && { gem_level_min: '19' }),
      ...(is('gem') && { gem_sockets_min: '3' }),
      ...(is('area') && { area_level_min: '78' }),
      ...(is('tablet') && { tablet_uses: '6' }),
      ...(is('waystone') && {
        map_tier_min: '15', map_bonus_min: '68', map_packsize_min: '17',
        map_iir_min: '34', map_rare_monsters_min: '17',
      }),
    });
    assert.deepEqual(itemFacts(item), {
      category, rarity: '稀有', corrupted: false,
      values: {
        ...(expected.ilvl && { 物等: 83 }), ...(expected.quality && { 品质: 20 }),
        ...((equipment || is('gem')) && { 插槽: 3 }),
        ...(is('attack') && { 物理秒伤: 400, 元素秒伤: 30, 总秒伤: 430 }),
        ...(is('sceptre') && { 精魂: 120 }),
        ...(defence && { 护甲: 200, 闪避: 100, 能量护盾: 40 }),
        ...(is('shield') && { 格挡: 20 }), ...(gem && { 宝石等级: 19 }),
        ...(is('area') && { 区域等级: 78 }), ...(is('tablet') && { 碑牌次数: 6 }),
        ...(is('waystone') && { 引路阶: 15, 掉图率: 80, 怪群规模: 20, 稀有怪物: 20, 物品稀有度: 40 }),
      },
      mods: hasMods ? [{ id: 'explicit.stat_210067635', value: 18, tier: 2 }] : [],
    });
  });
}

test('AI facts reject arbitrary strings in typed fields and limit the mod list', () => {
  const item = fixture('weapon.bow');
  item.rarity = item.corrupted = item.quality = 'PRIVATE';
  item.local_stats.total_dps = Infinity;
  item.implicits = [{ stat_id: 'PRIVATE' }, { stat_id: 'explicit.stat_12', roll_val: 'PRIVATE', tier: 'PRIVATE' }];
  item.enchants = Array(20).fill(item.explicits[0]);
  const facts = itemFacts(item);
  assert.equal(facts.mods.length, 16);
  assert.deepEqual(facts.mods[0], { id: 'explicit.stat_12', value: null, tier: null });
  assert.equal(facts.corrupted, false);
  assert.equal(facts.rarity, '');
  assert.ok(!('品质' in facts.values) && !('总秒伤' in facts.values));
  assert.doesNotMatch(JSON.stringify(facts), /PRIVATE/);
  assert.equal(itemFacts(fixture('PRIVATE')).category, '');
});
