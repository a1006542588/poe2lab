import catalog from '../../src-tauri/src/market_client/categories.json';
import type { ListingItemCard, ListingModDetail, ParsedClipboardItem, ParsedModLine, Realm } from '../types/ipc';
import { MOD_TINTS, modSection, modSource, tierColor } from './modTints';

export const CATEGORIES = [
  { val: '', label: '全部物品分类' },
  ...catalog.categories.map(([val, label]) => ({ val, label })),
];

const profiles = new Map(catalog.categories.map(([code, , profile]) => [
  code, catalog.profiles[profile as keyof typeof catalog.profiles],
]));

export function tradeFeatures(category: string) {
  const fields = profiles.get(category);
  return (name: string) => !category || Boolean(fields?.includes(name));
}

export const TABLET_USES = 'pseudo.pseudo_number_of_uses_remaining';
export const TOTAL_ELEMENTAL_RES = 'pseudo.pseudo_total_elemental_resistance';
export const MOD_LABELS: Record<string, string> = {
  pseudo: '综合', implicit: '基底', explicit: '显', fractured: '破裂', enchant: '附魔',
  crafted: '工艺', desecrated: '亵渎', corrupted: '腐化', rune: '符文', augment: '符文', sanctum: '试炼', skill: '技能', unknown: '待辨',
};

type DisplayMod = Pick<ListingModDetail, 'kind' | 'tier' | 'affix' | 'display_source'>;

export function modDisplay(mod: DisplayMod) {
  const kind = modSource(mod.kind, mod.display_source);
  const side = mod.affix === 'prefix' ? '前' : mod.affix === 'suffix' ? '后' : '';
  const source = kind === 'explicit' ? side || '显' : (MOD_LABELS[kind] || '待辨') + side;
  const sourceStyle = MOD_TINTS[modSection(kind, mod.affix)];
  // A real explicit can have a known tier without a known side. Never infer tiers
  // from a grade, a stat ID, item corruption or text such as "[T1]".
  const physical = mod.kind === 'explicit' || (mod.kind !== 'pseudo' && modSection(mod.kind) !== 'other');
  const color = physical ? tierColor(mod.tier) : undefined;
  return {
    source,
    tier: color ? `T${mod.tier}` : '',
    style: color ? { ...sourceStyle, '--mod-tier': color } : sourceStyle,
  };
}

export function modBadge(mod: DisplayMod) {
  const { source, tier } = modDisplay(mod);
  return source + tier;
}

export function itemCriteria(item: ParsedClipboardItem) {
  const category = profiles.has(item.trade2_category) ? item.trade2_category : '';
  // The manual "all categories" search is unrestricted, an unidentified item is not.
  const allows = category ? tradeFeatures(category) : () => false;
  const gem = allows('gem_level');
  const currency = allows('stack_size');
  const tablet = category === 'map.tablet';
  const waystone = category === 'map.waystone';
  const unique = item.rarity === '传奇';
  const craft = allows('craft') && ['普通', '魔法'].includes(item.rarity) && item.ilvl >= 80;
  const values = item.local_stats;
  const extra: Record<string, string> = {};
  const add = (key: string, n: number) => { if (Number.isFinite(n) && n > 0) extra[key] = String(n); };
  if (gem) {
    add('gem_level_min', item.gem_level);
    if (allows('gem_sockets')) add('gem_sockets_min', item.sockets);
  }
  if (tablet) add('tablet_uses', item.tablet_uses);
  if (waystone) {
    const ws = item.waystone_stats;
    add('map_tier_min', item.waystone_tier);
    if (ws?.iir >= 20) add('map_iir_min', Math.floor(ws.iir * 0.85));
    if (ws?.packsize >= 15) add('map_packsize_min', Math.floor(ws.packsize * 0.85));
    if (ws?.rare_monsters >= 15) add('map_rare_monsters_min', Math.floor(ws.rare_monsters * 0.85));
    if (ws?.drop_chance >= 60) add('map_bonus_min', Math.floor(ws.drop_chance * 0.85));
  }
  if (category && allows('area_level')) add('area_level_min', item.area_level);
  if (allows('defence') && values) {
    add('ar_min', Math.floor(values.armour * 0.85));
    add('ev_min', Math.floor(values.evasion * 0.85));
    if (allows('block')) add('block_min', Math.floor(values.block * 0.85));
  }
  if (allows('rune_sockets')) add('rune_sockets_min', item.sockets);
  return {
    category, gem, currency, tablet, waystone, unique, craft, extra, allows,
    useBase: gem || currency || tablet || unique || craft || !category,
    baseEn: (tablet && item.tablet_canonical_en) || item.base_type_en || item.base_type || item.base_type_cn || '',
    baseCn: (tablet && item.tablet_canonical_cn) || item.base_type_cn || item.base_type || item.base_type_en || '',
  };
}

export function itemDefaults(item: ParsedClipboardItem) {
  const { allows, gem, unique, craft, useBase, extra } = itemCriteria(item);
  const rarity: Record<string, string> = { 传奇: 'unique', 稀有: 'rare', 魔法: 'magic', 普通: 'normal' };
  const dps = item.local_stats?.total_dps || 0;
  const es = item.local_stats?.energy_shield || 0;
  const spirit = item.local_stats?.spirit || 0;
  return {
    useBase, extra,
    rarityFilter: allows('rarity') && !craft ? rarity[item.rarity] || '' : '',
    useIlvl: craft, ilvlMin: item.ilvl > 0 ? String(item.ilvl) : '',
    useQuality: allows('quality') && (gem ? item.quality > 0 : item.quality > 20),
    qualityMin: item.quality > 0 ? String(item.quality) : '',
    corruptedOpt: allows('corrupted') && item.corrupted ? 'true' as const : 'any' as const,
    useDps: allows('dps') && !unique && dps >= 220, dpsMin: dps > 0 ? String(Math.floor(dps * 0.88)) : '',
    useEs: allows('defence') && !unique && es >= 250, esMin: es > 0 ? String(Math.floor(es * 0.88)) : '',
    useSpirit: allows('spirit') && !unique && spirit >= 35, spiritMin: spirit > 0 ? String(Math.floor(spirit * 0.9)) : '',
  };
}

export type ItemOptions = Omit<ReturnType<typeof itemDefaults>, 'corruptedOpt'> & {
  corruptedOpt: 'any' | 'false' | 'true';
  realm: Realm;
  status: string;
  currency: string;
};

// Both entry points and the handoff use the same query identity and enabled ranges.
export function itemFilters(item: ParsedClipboardItem, opts: ItemOptions) {
  const { category, allows, baseEn, baseCn, unique, extra } = itemCriteria(item);
  const cn = opts.realm === 'cn';
  const name = unique && (!opts.rarityFilter || opts.rarityFilter === 'unique')
    ? (cn ? item.name_cn : item.name_en) || item.name : '';
  const type = opts.useBase ? (cn ? baseCn : baseEn) : '';
  const ranges: Record<string, string> = {};
  const add = (key: string, enabled: boolean, value: string) => {
    if (enabled && Number.isFinite(Number(value)) && Number(value) > 0) ranges[key] = value;
  };
  for (const key of Object.keys(extra)) add(key, true, opts.extra[key]);
  add('ilvl_min', allows('ilvl') && opts.useIlvl, opts.ilvlMin);
  add('quality_min', allows('quality') && opts.useQuality, opts.qualityMin);
  add('dps_min', allows('dps') && opts.useDps, opts.dpsMin);
  add('es_min', allows('defence') && opts.useEs, opts.esMin);
  add('spirit_min', allows('spirit') && opts.useSpirit, opts.spiritMin);
  return {
    realm: opts.realm, status: opts.status, price_currency: opts.currency,
    item_name: name, item_type: type, category,
    label: name ? item.name_cn || name : type ? baseCn || type : '',
    rarity: allows('rarity') ? opts.rarityFilter : '',
    corrupted: allows('corrupted') && opts.corruptedOpt !== 'any' ? opts.corruptedOpt : '',
    extra: ranges,
  };
}

export function scaleModMin(value: number | null | undefined, factor: number, option = false) {
  if (option || value == null || !Number.isFinite(value)) return '';
  if (Math.abs(value) <= 6 || factor === 1) return String(value);
  const scaled = value > 0 ? value * factor : value * (2 - factor);
  return String(Number.isInteger(value) ? Math.floor(scaled) : Number(scaled.toFixed(3)));
}

export function numericBound(value: unknown) {
  if (typeof value === 'string' && value.trim()) value = Number(value);
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined;
}

// The option identifies the skill or lineage; those two Trade2 templates
// also have a separate numeric roll. Other current options are categorical.
export function optionOnlyStat(id?: string | null) {
  return Boolean(id?.includes('|') && !/^explicit\.stat_(448592698|3418580811)\|/.test(id));
}

// Category-specific pseudo stats are intentional filters, never clipboard affixes.
export function allowsStat(category: string, id: string, physical = false): boolean {
  const allows = tradeFeatures(category);
  if (!allows('mods') || typeof id !== 'string') return false;
  if (id.startsWith('pseudo.')) {
    if (physical || !/^pseudo\.pseudo_\w+$/.test(id)) return false;
    if (!category) return true;
    if (id === TABLET_USES) return allows('tablet') || category === 'map';
    if (category.startsWith('map')) {
      return (category === 'map' || allows('waystone')) && id === 'pseudo.pseudo_number_of_affix_mods';
    }
    if (/^pseudo\.pseudo_number_of_(?:prefix|suffix|implicit|affix)_mods$/.test(id)) return true;
    if (id.startsWith('pseudo.pseudo_number_of_')) return allows('craft');
    return allows('craft') || category === 'jewel';
  }
  if (/^sanctum\.(?:sanctum_effect|stat)_\d+$/.test(id)) return !category || category === 'map' || category === 'map.barya';
  if (/^skill\.\w+$/.test(id)) return !category || allows('craft') || category === 'jewel';
  if (/^(?:rune|augment)\./.test(id) && !allows('rune_sockets')) return false;
  if (category && id.includes('|')) {
    if (id.startsWith('explicit.stat_3076483222|')) return category === 'map' || category === 'map.ultimatum';
    if (id.includes('.stat_2954116742|')) return category === 'accessory' || category === 'accessory.amulet';
    if (!allows('craft') && category !== 'jewel') return false;
    if (/\.(?:stat_1867001943|stat_2541588780|stat_3850797892|stat_3891355829|stat_3642528642|stat_3418580811|stat_2422708892|stat_3831171903)\|/.test(id)) {
      return category === 'jewel';
    }
  }
  return /^(?:explicit|implicit|fractured|crafted|enchant|rune|augment|desecrated)\.(?:stat_\d+|forgemarked)(?:\|\d+)?$/.test(id);
}

export function matchesMod(category: string, mod: Pick<ParsedModLine, 'kind' | 'stat_id'>) {
  if (!mod.stat_id || !allowsStat(category, mod.stat_id, true)) return false;
  const type = mod.stat_id.split('.')[0];
  if (type === 'skill' || type === 'sanctum') return true;
  const normalize = (kind: string) => kind === 'augment' ? 'rune' : kind;
  return normalize(mod.kind) === normalize(type);
}

export function itemMods(item: ParsedClipboardItem) {
  const { category, allows } = itemCriteria(item);
  if (!allows('mods')) return [];
  // The parser mirrors fractured rows into explicits for older consumers.
  // Deduplicate only those mirrors, never genuine same-text modifiers.
  const explicit = item.explicits || [];
  const extraFractures = (item.fractured || []).filter(m => !explicit.some(other =>
    other.kind === 'fractured' && m.clean === other.clean && other.stat_id === m.stat_id));
  const lines: ParsedModLine[] = [];
  for (const m of [...(item.enchants || []), ...(item.implicits || []), ...explicit, ...extraFractures]) {
    const id = matchesMod(category, m) ? m.stat_id : null;
    lines.push({ ...m, stat_id: id });
  }
  // Two lines sharing a Trade2 ID cannot be independently constrained.
  // Don't submit duplicate min filters or add their rolls twice to pseudos.
  const counts = new Map<string, number>();
  for (const m of lines) if (m.stat_id) counts.set(m.stat_id, (counts.get(m.stat_id) || 0) + 1);
  for (const m of lines) if (m.stat_id && counts.get(m.stat_id)! > 1) {
    m.stat_id = null;
    m.source_hint = '市集将同类词缀合并显示，保留各条原文，不单独推算合值。';
  }
  return lines;
}

export function modSelectPriority(m: Pick<ParsedModLine, 'kind' | 'value_grade' | 'affinity'>) {
  if (m.affinity) return 0;
  if (m.kind === 'fractured') return 1;
  if (m.value_grade === 'S') return 2;
  if (m.value_grade === 'A') return 3;
  if (m.value_grade === 'B') return 4;
  return 5;
}

export function defaultStatIds(item: ParsedClipboardItem) {
  const { tablet, unique, waystone } = itemCriteria(item);
  const ranked = itemMods(item)
    .filter(m => m.stat_id && !waystone && (m.affinity || tablet || (!unique && modSelectPriority(m) <= 3)))
    .sort((a, b) => modSelectPriority(a) - modSelectPriority(b));
  return new Set(ranked.slice(0, tablet ? 2 : 3).map(m => m.stat_id!));
}

export function listingInfo(card: Partial<ListingItemCard> = {}, fallback = '') {
  const category = card.trade2_category || fallback;
  const allows = tradeFeatures(category);
  const mods: ListingModDetail[] = [];
  if (allows('mods')) {
    if (card.mod_details?.length) mods.push(...card.mod_details);
    else {
      // Older result snapshots have text arrays but no searchable IDs.
      for (const [field, kind] of [
        ['enchants', 'enchant'], ['implicits', 'implicit'], ['fractured', 'fractured'],
        ['explicits', 'explicit'], ['runes', 'rune'],
      ] as const) {
        for (const cn of card[field] || []) mods.push({ cn, kind });
      }
    }
  }
  const props = (card.props || []).filter(p => {
    if (/^[总物元]DPS/.test(p)) return allows('dps');
    if (/^(护甲|闪避|护盾)/.test(p)) return allows('defence');
    if (/^格挡/.test(p)) return allows('block');
    if (/^精魂/.test(p)) return allows('spirit');
    if (/^(稀有度|群规模|掉率|T\d)/.test(p)) return allows('waystone');
    return true;
  });
  return { category, allows, mods, props };
}

export const EXTRA_LABELS: Record<string, string> = {
  gem_level_min: '宝石等级', gem_sockets_min: '辅助孔', tablet_uses: '剩余次数',
  area_level_min: '区域等级', ar_min: '护甲', ev_min: '闪避', block_min: '格挡%',
  rune_sockets_min: '符文孔', map_tier_min: '引路阶', map_iir_min: '稀有度%',
  map_packsize_min: '怪群%', map_rare_monsters_min: '稀有怪%', map_bonus_min: '掉图%',
};
