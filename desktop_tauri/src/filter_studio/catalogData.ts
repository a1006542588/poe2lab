import type {
  BuiltinSoundItem,
  CatalogClassItem,
  FilterCategoryId,
  RgbaTuple,
  SandboxDropSample,
  VisualFilterRule,
  VoiceCueItem,
} from './types';

export interface CategoryMeta {
  id: FilterCategoryId;
  label: string;
  short: string;
  accent: string;
  svgPath: string;
}

export const STUDIO_CATEGORIES: CategoryMeta[] = [
  {
    id: 'all',
    label: '全部规则',
    short: '全部',
    accent: '#e6b86a',
    svgPath: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  },
  {
    id: 'currency',
    label: '通货与神圣',
    short: '通货',
    accent: '#f4c868',
    svgPath: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 5v10m-4-6h8',
  },
  {
    id: 'waystones',
    label: '引路石与碑牌',
    short: '异界图',
    accent: '#c084fc',
    svgPath: 'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3V6zm6-3v15m6-12v15',
  },
  {
    id: 'uniques',
    label: '传奇暗金',
    short: '传奇',
    accent: '#fb923c',
    svgPath: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21 7 14.2 2 9.3l6.9-1z',
  },
  {
    id: 'equipment',
    label: '做装底材',
    short: '装备',
    accent: '#38bdf8',
    svgPath: 'M12 3l8 3v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-3z',
  },
  {
    id: 'league',
    label: '预兆与赛季',
    short: '赛季',
    accent: '#f472b6',
    svgPath: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7zm10-3a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  },
  {
    id: 'gems',
    label: '技能与精魂石',
    short: '技能石',
    accent: '#4ade80',
    svgPath: 'M6 3h12l4 6-10 12L2 9l4-6zm0 6h12',
  },
  {
    id: 'jewels',
    label: '珠宝',
    short: '珠宝',
    accent: '#2dd4bf',
    svgPath: 'M12 2l7 7-7 13L5 9l7-7z',
  },
  {
    id: 'flasks',
    label: '药剂与咒符',
    short: '药剂',
    accent: '#60a5fa',
    svgPath: 'M9 3h6m-5 0v5l-5 8a3 3 0 0 0 2.6 4.5h8.8A3 3 0 0 0 19 16l-5-8V3',
  },
  {
    id: 'misc',
    label: '任务与杂项',
    short: '杂项',
    accent: '#94a3b8',
    svgPath: 'M4 7h16M4 12h16M4 17h10',
  },
];

export const SHAPE_CN: Record<string, string> = {
  Star: '五角星',
  Diamond: '菱形',
  Circle: '圆形',
  Square: '正方形',
  Triangle: '三角形',
  Hexagon: '六边形',
  Cross: '十字',
  Moon: '月亮',
  Raindrop: '水滴',
  Kite: '风筝',
  Pentagon: '五边形',
  UpsideDownHouse: '倒屋信标',
};

export const EFFECT_COLOR_CN: Record<string, string> = {
  Red: '红色',
  Yellow: '黄色',
  Orange: '橙色',
  Cyan: '青色',
  Blue: '蓝色',
  Purple: '紫色',
  Pink: '粉色',
  Green: '绿色',
  White: '白色',
  Brown: '棕色',
  Grey: '灰色',
};

export const EFFECT_COLOR_HEX: Record<string, string> = {
  Red: '#ef4444',
  Green: '#4ade80',
  Blue: '#60a5fa',
  Brown: '#c2854c',
  White: '#f8fafc',
  Yellow: '#facc15',
  Cyan: '#22d3ee',
  Grey: '#94a3b8',
  Orange: '#fb923c',
  Pink: '#f472b6',
  Purple: '#c084fc',
};

export const RARITY_CN_MAP: Record<string, string> = {
  Normal: '普通',
  Magic: '魔法',
  Rare: '稀有',
  Unique: '传奇',
};

export interface ConditionFieldSpec {
  key: string;
  label: string;
  group: 'core' | 'numeric' | 'defense' | 'flag' | 'style';
  kind: 'list' | 'rarity' | 'mods' | 'numeric' | 'bool' | 'style';
  min?: number;
  max?: number;
  defaultVal?: any;
  hint?: string;
}

export const CONDITION_FIELD_SPECS: ConditionFieldSpec[] = [
  // Core item matchers
  { key: 'classes', label: '物品分类 (Class)', group: 'core', kind: 'list', hint: '匹配官盘物品大类（可堆叠通货、弓类、引路石等）' },
  { key: 'baseTypes', label: '基底类型 (BaseType)', group: 'core', kind: 'list', hint: '支持中文搜索，自动输出官盘精确英文底材名' },
  { key: 'rarity', label: '稀有度 (Rarity)', group: 'core', kind: 'rarity', hint: '普通 / 魔法 / 稀有 / 传奇' },
  { key: 'explicitMods', label: '显性词缀 (HasExplicitMod)', group: 'core', kind: 'mods', hint: '联动 PoE2 1.0 词缀百科选择器' },

  // PoE2 1.0 numeric & tier conditions
  { key: 'itemLevel', label: '物品等级 (ItemLevel)', group: 'numeric', kind: 'numeric', min: 1, max: 100, defaultVal: { op: '>=', value: 81 } },
  { key: 'areaLevel', label: '区域等级 (AreaLevel)', group: 'numeric', kind: 'numeric', min: 1, max: 100, defaultVal: { op: '>=', value: 65 } },
  { key: 'waystoneTier', label: '引路石阶级 (WaystoneTier)', group: 'numeric', kind: 'numeric', min: 1, max: 16, defaultVal: { op: '>=', value: 15 } },
  { key: 'unidentifiedItemTier', label: '未鉴定阶级 (UnidentifiedItemTier)', group: 'numeric', kind: 'numeric', min: 1, max: 5, defaultVal: { op: '>=', value: 4 } },
  { key: 'stackSize', label: '堆叠数量 (StackSize)', group: 'numeric', kind: 'numeric', min: 1, max: 5000, defaultVal: { op: '>=', value: 5 } },
  { key: 'quality', label: '品质 (Quality)', group: 'numeric', kind: 'numeric', min: 0, max: 30, defaultVal: { op: '>=', value: 15 } },
  { key: 'gemLevel', label: '宝石等级 (GemLevel)', group: 'numeric', kind: 'numeric', min: 1, max: 21, defaultVal: { op: '>=', value: 19 } },
  { key: 'dropLevel', label: '掉落等级 (DropLevel)', group: 'numeric', kind: 'numeric', min: 1, max: 100, defaultVal: { op: '>=', value: 70 } },

  // Defense / Sockets / Size
  { key: 'sockets', label: '插槽孔数 (Sockets)', group: 'defense', kind: 'numeric', min: 0, max: 6, defaultVal: { op: '>=', value: 2 } },
  { key: 'baseArmour', label: '基础护甲值 (BaseArmour)', group: 'defense', kind: 'numeric', min: 0, max: 2000, defaultVal: { op: '>=', value: 500 } },
  { key: 'baseEvasion', label: '基础闪避值 (BaseEvasion)', group: 'defense', kind: 'numeric', min: 0, max: 2000, defaultVal: { op: '>=', value: 500 } },
  { key: 'baseEnergyShield', label: '基础能量护盾 (BaseEnergyShield)', group: 'defense', kind: 'numeric', min: 0, max: 1500, defaultVal: { op: '>=', value: 200 } },
  { key: 'width', label: '物品占格宽 (Width)', group: 'defense', kind: 'numeric', min: 1, max: 4, defaultVal: { op: '<=', value: 1 } },
  { key: 'height', label: '物品占格高 (Height)', group: 'defense', kind: 'numeric', min: 1, max: 4, defaultVal: { op: '<=', value: 2 } },
  { key: 'corruptedMods', label: '腐化词缀数 (CorruptedMods)', group: 'defense', kind: 'numeric', min: 0, max: 5, defaultVal: { op: '>=', value: 1 } },

  // Boolean state flags
  { key: 'corrupted', label: '已腐化 (Corrupted)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'twiceCorrupted', label: '双瓦腐化 (TwiceCorrupted)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'identified', label: '已鉴定 (Identified)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'fracturedItem', label: '破裂锁词 (FracturedItem)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'mirrored', label: '已复制 (Mirrored)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'anyEnchantment', label: '有附魔 (AnyEnchantment)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'isVaalUnique', label: '瓦尔传奇 (IsVaalUnique)', group: 'flag', kind: 'bool', defaultVal: true },
  { key: 'hasVaalUniqueMod', label: '含瓦尔词缀 (HasVaalUniqueMod)', group: 'flag', kind: 'bool', defaultVal: true },

  // Style & audio toggles
  { key: 'textColor', label: '字体颜色', group: 'style', kind: 'style' },
  { key: 'bgColor', label: '背景颜色', group: 'style', kind: 'style' },
  { key: 'borderColor', label: '边框颜色', group: 'style', kind: 'style' },
  { key: 'fontSize', label: '字体大小', group: 'style', kind: 'style' },
  { key: 'minimapIcon', label: '小地图图标', group: 'style', kind: 'style' },
  { key: 'playEffect', label: '掉落光柱', group: 'style', kind: 'style' },
  { key: 'alertSound', label: '内置系统音效 (1–16)', group: 'style', kind: 'style' },
  { key: 'customSound', label: '自定义女声音效', group: 'style', kind: 'style' },
  { key: 'disableDropSound', label: '禁用默认掉落音', group: 'style', kind: 'style' },
];

export const DEFAULT_BUILTIN_SOUNDS: BuiltinSoundItem[] = [
  { id: '1', label: '1 · 经典神圣清脆钟声' },
  { id: '2', label: '2 · 常用通货轻敲提示' },
  { id: '3', label: '3 · 传奇暗金重击回响' },
  { id: '4', label: '4 · 异界引路石低鸣' },
  { id: '5', label: '5 · 技能宝石晶体声' },
  { id: '6', label: '6 · 镜子级超级爆发重音' },
  { id: '7', label: '7 · 锐利金属提示' },
  { id: '8', label: '8 · 高阶地图共鸣' },
  { id: '9', label: '9 · 柔和短促叮咚' },
  { id: '10', label: '10 · 特殊碎片空灵音' },
  { id: '11', label: '11 · 做装极品底材清音' },
  { id: '12', label: '12 · 预兆仪式低沉钟' },
  { id: '13', label: '13 · 远征日志脆响' },
  { id: '14', label: '14 · 迷雾精华水晶音' },
  { id: '15', label: '15 · 巅峰钥匙重锤音' },
  { id: '16', label: '16 · 极简提示短音' },
];

export const DEFAULT_VOICE_CUES: VoiceCueItem[] = [
  { id: 'poe2lab_mirror', file: 'poe2lab_mirror.mp3', label_cn: '卡兰德的魔镜', tier: 'T0' },
  { id: 'poe2lab_divine', file: 'poe2lab_divine.mp3', label_cn: '神圣石', tier: 'T0' },
  { id: 'poe2lab_hinekora_lock', file: 'poe2lab_hinekora_lock.mp3', label_cn: '辛格拉的发辫', tier: 'T0' },
  { id: 'poe2lab_perfect_exalt', file: 'poe2lab_perfect_exalt.mp3', label_cn: '完美崇高石', tier: 'T1' },
  { id: 'poe2lab_perfect_chaos', file: 'poe2lab_perfect_chaos.mp3', label_cn: '完美混沌石', tier: 'T1' },
  { id: 'poe2lab_perfect_jeweller', file: 'poe2lab_perfect_jeweller.mp3', label_cn: '完美工匠石', tier: 'T1' },
  { id: 'poe2lab_fracture', file: 'poe2lab_fracture.mp3', label_cn: '破溃宝珠', tier: 'T1' },
  { id: 'poe2lab_annul', file: 'poe2lab_annul.mp3', label_cn: '剥离石', tier: 'T1' },
  { id: 'poe2lab_greater_orb', file: 'poe2lab_greater_orb.mp3', label_cn: '高阶通货', tier: 'T2' },
  { id: 'poe2lab_omen_high', file: 'poe2lab_omen_high.mp3', label_cn: '高级预兆', tier: 'T1' },
  { id: 'poe2lab_omen', file: 'poe2lab_omen.mp3', label_cn: '预兆', tier: 'T2' },
  { id: 'poe2lab_chaos', file: 'poe2lab_chaos.mp3', label_cn: '混沌石', tier: 'T2' },
  { id: 'poe2lab_exalt', file: 'poe2lab_exalt.mp3', label_cn: '崇高石', tier: 'T3' },
  { id: 'poe2lab_vaal', file: 'poe2lab_vaal.mp3', label_cn: '瓦尔宝珠', tier: 'T3' },
  { id: 'poe2lab_chance', file: 'poe2lab_chance.mp3', label_cn: '机会石', tier: 'T2' },
  { id: 'poe2lab_quality_currency', file: 'poe2lab_quality_currency.mp3', label_cn: '品质通货', tier: 'T3' },
  { id: 'poe2lab_unique_t0', file: 'poe2lab_unique_t0.mp3', label_cn: 'T0 超级暗金', tier: '传奇' },
  { id: 'poe2lab_unique_high', file: 'poe2lab_unique_high.mp3', label_cn: '高级暗金', tier: '传奇' },
  { id: 'poe2lab_unique_mid', file: 'poe2lab_unique_mid.mp3', label_cn: '稀有暗金', tier: '传奇' },
  { id: 'poe2lab_waystone_t16', file: 'poe2lab_waystone_t16.mp3', label_cn: '16阶引路石', tier: '异界' },
  { id: 'poe2lab_waystone_t15', file: 'poe2lab_waystone_t15.mp3', label_cn: '15阶引路石', tier: '异界' },
  { id: 'poe2lab_waystone_high', file: 'poe2lab_waystone_high.mp3', label_cn: '高阶引路石', tier: '异界' },
  { id: 'poe2lab_tablet_unique', file: 'poe2lab_tablet_unique.mp3', label_cn: '传奇先驱石板', tier: '异界' },
  { id: 'poe2lab_tablet_high', file: 'poe2lab_tablet_high.mp3', label_cn: '高级先驱石板', tier: '异界' },
  { id: 'poe2lab_tablet', file: 'poe2lab_tablet.mp3', label_cn: '先驱石板', tier: '异界' },
  { id: 'poe2lab_logbook', file: 'poe2lab_logbook.mp3', label_cn: '先祖秘藏日志', tier: '异界' },
  { id: 'poe2lab_base_82', file: 'poe2lab_base_82.mp3', label_cn: '82级毕业底材', tier: '底材' },
  { id: 'poe2lab_base_fractured', file: 'poe2lab_base_fractured.mp3', label_cn: '破裂锁词底材', tier: '底材' },
  { id: 'poe2lab_rare_t5', file: 'poe2lab_rare_t5.mp3', label_cn: '未鉴定5阶稀有', tier: '底材' },
  { id: 'poe2lab_rare_t4', file: 'poe2lab_rare_t4.mp3', label_cn: '未鉴定4阶稀有', tier: '底材' },
  { id: 'poe2lab_rare_t3', file: 'poe2lab_rare_t3.mp3', label_cn: '未鉴定3阶稀有', tier: '底材' },
  { id: 'poe2lab_gem_20', file: 'poe2lab_gem_20.mp3', label_cn: '20级未切割宝石', tier: '宝石' },
  { id: 'poe2lab_gem_19', file: 'poe2lab_gem_19.mp3', label_cn: '19级未切割宝石', tier: '宝石' },
  { id: 'poe2lab_gem_skill', file: 'poe2lab_gem_skill.mp3', label_cn: '技能宝石', tier: '宝石' },
  { id: 'poe2lab_jewel_unique', file: 'poe2lab_jewel_unique.mp3', label_cn: '传奇珠宝', tier: '珠宝' },
  { id: 'poe2lab_jewel_high', file: 'poe2lab_jewel_high.mp3', label_cn: '高级珠宝', tier: '珠宝' },
  { id: 'poe2lab_rune_high', file: 'poe2lab_rune_high.mp3', label_cn: '高级符文', tier: '工艺' },
  { id: 'poe2lab_rune', file: 'poe2lab_rune.mp3', label_cn: '符文', tier: '工艺' },
  { id: 'poe2lab_soulcore_high', file: 'poe2lab_soulcore_high.mp3', label_cn: '高级灵核', tier: '工艺' },
  { id: 'poe2lab_quest', file: 'poe2lab_quest.mp3', label_cn: '任务物品', tier: '任务' },
];

/** Picks the most accurate bundled `poe2lab_*.mp3` filename for a visual filter rule instead of defaulting everything to Divine Orb. */
export function pickDefaultVoiceCueForRule(rule: VisualFilterRule): string {
  const c = rule.conditions || {};
  const bases = (c.baseTypes || []).join(' ').toLowerCase();
  const classes = (c.classes || []).join(' ').toLowerCase();
  const isUnique = (c.rarity?.value || '').toLowerCase() === 'unique';

  if (classes.includes('quest items') || classes.includes('instance local items')) return 'poe2lab_quest.mp3';
  if (isUnique) {
    if (c.isVaalUnique) return 'poe2lab_vaal_unique.mp3';
    if (c.twiceCorrupted) return 'poe2lab_double_corrupt_unique.mp3';
    if (bases.includes('tablet') || classes.includes('tablet')) return 'poe2lab_tablet_unique.mp3';
    if (classes.includes('jewels') || bases.includes('jewel') || bases.includes('time-lost')) return 'poe2lab_jewel_unique.mp3';
    if (bases.includes('flask') || bases.includes('charm')) return 'poe2lab_unique_flask.mp3';
    return (rule.style?.fontSize || 0) >= 42 ? 'poe2lab_unique_high.mp3' : 'poe2lab_unique_mid.mp3';
  }
  if (bases.includes('mirror of kalandra') || bases.includes('mirror shard')) return 'poe2lab_mirror.mp3';
  if (bases.includes('divine orb')) return 'poe2lab_divine.mp3';
  if (bases.includes("hinekora's lock")) return 'poe2lab_hinekora_lock.mp3';
  if (bases.includes('perfect jeweller')) return 'poe2lab_perfect_jeweller.mp3';
  if (bases.includes('perfect chaos')) return 'poe2lab_perfect_chaos.mp3';
  if (bases.includes('perfect exalted')) return 'poe2lab_perfect_exalt.mp3';
  if (bases.includes('fracturing orb')) return 'poe2lab_fracture.mp3';
  if (bases.includes('orb of annulment')) return 'poe2lab_annul.mp3';
  if (bases.includes('orb of chance')) return 'poe2lab_chance.mp3';
  if (bases.includes('greater ')) return 'poe2lab_greater_orb.mp3';
  if (bases.includes('lesser jeweller') || bases.includes("artificer's") || bases.includes("arcanist's") || bases.includes("glassblower's") || bases.includes("blacksmith's") || bases.includes("armourer's")) {
    return 'poe2lab_quality_currency.mp3';
  }
  if (bases.includes('chaos orb')) return 'poe2lab_chaos.mp3';
  if (bases.includes('exalted orb')) return 'poe2lab_exalt.mp3';
  if (bases.includes('vaal orb')) return 'poe2lab_vaal.mp3';
  if (bases.includes('orb of alchemy')) return 'poe2lab_alchemy.mp3';
  if (bases.includes('regal orb')) return 'poe2lab_regal.mp3';
  if (bases.includes('gemcutter')) return 'poe2lab_gcp.mp3';
  if (bases.includes('omen') || classes.includes('omen')) return 'poe2lab_omen_high.mp3';
  if (bases.includes('sanguar') || bases.includes('forgemark')) return 'poe2lab_forgemark.mp3';
  if (bases.includes('alloy')) return 'poe2lab_alloy_high.mp3';
  if (classes.includes('waystones') || c.waystoneTier) {
    const wt = c.waystoneTier?.value || 0;
    if (wt >= 16) return 'poe2lab_waystone_t16.mp3';
    if (wt >= 15) return 'poe2lab_waystone_t15.mp3';
    return wt >= 10 ? 'poe2lab_waystone_high.mp3' : 'poe2lab_waystone_mid.mp3';
  }
  if (classes.includes('gem')) {
    const lv = c.gemLevel?.value || c.itemLevel?.value || 0;
    if (lv >= 21) return 'poe2lab_gem_21.mp3';
    if (lv >= 20) return 'poe2lab_gem_20.mp3';
    if (lv >= 19) return 'poe2lab_gem_19.mp3';
    if (classes.includes('spirit')) return 'poe2lab_gem_spirit.mp3';
    if (classes.includes('support')) return 'poe2lab_gem_support.mp3';
    return 'poe2lab_gem_skill.mp3';
  }
  if (classes.includes('logbook')) return 'poe2lab_logbook.mp3';
  if (classes.includes('tablet') || bases.includes('tablet')) return 'poe2lab_tablet_high.mp3';
  if (classes.includes('wombgift')) return 'poe2lab_wombgift.mp3';
  if (bases.includes('ultimatum')) return 'poe2lab_ultimatum.mp3';
  if (bases.includes('djinn barya') || classes.includes('trial coins')) return 'poe2lab_barya_high.mp3';
  if (classes.includes('relics')) return 'poe2lab_relic.mp3';
  if (classes.includes('map fragments') || classes.includes('breachstones')) return 'poe2lab_fragment_high.mp3';
  if (classes.includes('pinnacle keys')) return 'poe2lab_pinnacle_key.mp3';
  if (classes.includes('vault keys')) return 'poe2lab_reliquary_key.mp3';
  if (bases.includes('soul core')) return 'poe2lab_soulcore_high.mp3';
  if (bases.includes('idol')) return 'poe2lab_idol_high.mp3';
  if (classes.includes('augment')) return bases.includes('rune') ? 'poe2lab_rune_high.mp3' : 'poe2lab_rune.mp3';
  if (classes.includes('jewels')) return 'poe2lab_jewel_high.mp3';
  if (bases.includes('catalyst')) return 'poe2lab_catalyst_high.mp3';
  if (bases.includes('liquid ') || bases.includes('emotion')) return 'poe2lab_emotion_high.mp3';
  if (bases.includes('essence')) return bases.includes('perfect') ? 'poe2lab_essence_perfect.mp3' : 'poe2lab_essence_greater.mp3';
  if (bases.includes('splinter') || bases.includes('shard') || bases.includes('artifact')) return 'poe2lab_splinter.mp3';
  if (bases.includes('gold')) return 'poe2lab_gold_big.mp3';
  if (c.fracturedItem) return 'poe2lab_base_fractured.mp3';
  if (c.unidentifiedItemTier) {
    const t = c.unidentifiedItemTier.value;
    return t >= 5 ? 'poe2lab_rare_t5.mp3' : t >= 4 ? 'poe2lab_rare_t4.mp3' : 'poe2lab_rare_t3.mp3';
  }
  if (c.sockets && c.sockets.value >= 2) return c.sockets.value >= 4 ? 'poe2lab_exceptional_4s.mp3' : c.sockets.value >= 3 ? 'poe2lab_exceptional_3s.mp3' : 'poe2lab_exceptional_2s.mp3';
  if (c.quality && c.quality.value >= 10) return 'poe2lab_exceptional_qual.mp3';
  if (c.itemLevel && c.itemLevel.value >= 81) return c.itemLevel.value >= 82 ? 'poe2lab_base_82.mp3' : 'poe2lab_base_81.mp3';
  if (rule.category === 'uniques') return 'poe2lab_unique_mid.mp3';
  if (rule.category === 'waystones') return 'poe2lab_waystone_high.mp3';
  if (rule.category === 'gems') return 'poe2lab_gem_skill.mp3';
  if (rule.category === 'jewels') return 'poe2lab_jewel_high.mp3';
  if (rule.category === 'equipment') return 'poe2lab_base_82.mp3';
  if (rule.category === 'flasks') return 'poe2lab_exceptional_flask.mp3';
  if (rule.category === 'league') return 'poe2lab_fragment.mp3';
  return 'poe2lab_exalt.mp3';
}

export const DEFAULT_CLASSES: CatalogClassItem[] = [
  { en: 'Stackable Currency', cn: '可堆叠通货' },
  { en: 'Currency', cn: '通货' },
  { en: 'Omen', cn: '预兆' },
  { en: 'Waystones', cn: '引路石' },
  { en: 'Tablet', cn: '先驱碑牌' },
  { en: 'Expedition Logbooks', cn: '先祖秘藏日志' },
  { en: 'Map Fragments', cn: '地图碎片' },
  { en: 'Pinnacle Keys', cn: '巅峰钥匙' },
  { en: 'Trial Coins', cn: '试炼硬币' },
  { en: 'Inscribed Ultimatum', cn: '铭刻最后通牒' },
  { en: 'Skill Gems', cn: '技能宝石' },
  { en: 'Support Gems', cn: '辅助宝石' },
  { en: 'Uncut Skill Gems', cn: '未切割技能宝石' },
  { en: 'Uncut Spirit Gems', cn: '未切割精魂宝石' },
  { en: 'Uncut Support Gems', cn: '未切割辅助宝石' },
  { en: 'Jewels', cn: '珠宝' },
  { en: 'Amulets', cn: '项链' },
  { en: 'Rings', cn: '戒指' },
  { en: 'Belts', cn: '腰带' },
  { en: 'Bows', cn: '弓类' },
  { en: 'Crossbows', cn: '战弩' },
  { en: 'Quarterstaves', cn: '节杖' },
  { en: 'Spears', cn: '战矛' },
  { en: 'Wands', cn: '法杖' },
  { en: 'Staves', cn: '长杖' },
  { en: 'Sceptres', cn: '权杖' },
  { en: 'One Hand Maces', cn: '单手锤' },
  { en: 'Two Hand Maces', cn: '双手锤' },
  { en: 'One Hand Swords', cn: '单手剑' },
  { en: 'Two Hand Swords', cn: '双手剑' },
  { en: 'Daggers', cn: '匕首' },
  { en: 'Talismans', cn: '魔符' },
  { en: 'Body Armours', cn: '胸甲' },
  { en: 'Helmets', cn: '头盔' },
  { en: 'Gloves', cn: '手套' },
  { en: 'Boots', cn: '鞋子' },
  { en: 'Shields', cn: '盾牌' },
  { en: 'Bucklers', cn: '轻盾' },
  { en: 'Foci', cn: '法器' },
  { en: 'Quivers', cn: '箭袋' },
  { en: 'Life Flasks', cn: '生命药剂' },
  { en: 'Mana Flasks', cn: '魔力药剂' },
  { en: 'Charms', cn: '咒符' },
  { en: 'Relics', cn: '圣所遗物' },
  { en: 'Socketable', cn: '符文与灵核' },
  { en: 'Quest Items', cn: '任务物品' },
];

export const DEFAULT_CORE_EN_TO_CN: Record<string, string> = {
  'Mirror of Kalandra': '卡兰德的魔镜',
  'Divine Orb': '神圣石',
  "Hinekora's Lock": '辛格拉的发辫',
  'Chaos Orb': '混沌石',
  'Exalted Orb': '崇高石',
  'Orb of Annulment': '剥离石',
  'Fracturing Orb': '破溃宝珠',
  "Perfect Jeweller's Orb": '完美工匠石',
  "Greater Jeweller's Orb": '高阶工匠石',
  "Lesser Jeweller's Orb": '低阶工匠石',
  'Vaal Orb': '瓦尔宝珠',
  'Orb of Alchemy': '点金石',
  'Regal Orb': '富豪石',
  'Orb of Chance': '机会石',
  'Orb of Augmentation': '增幅石',
  'Orb of Transmutation': '蜕变石',
  'Scroll of Wisdom': '知识卷轴',
  "Gemcutter's Prism": '宝石匠的棱镜',
  "Artificer's Orb": '工匠打孔石',
  "Blacksmith's Whetstone": '磨刀石',
  "Armourer's Scrap": '护甲片',
  'Gold': '金币',
  'Omen of Whittling': '消减预兆',
  'Omen of Light': '光明预兆',
  'Omen of Sinistral Erasure': '左抹预兆',
  'Omen of Dextral Erasure': '右抹预兆',
  'Omen of Sinistral Annulment': '左剥预兆',
  'Omen of Dextral Annulment': '右剥预兆',
  'Breach Tablet': '裂隙碑牌',
  'Ritual Tablet': '祭祀碑牌',
  'Delirium Tablet': '迷雾碑牌',
  'Expedition Tablet': '先祖秘藏碑牌',
  'Overseer Tablet': '霸主碑牌',
  'Irradiated Tablet': '辐射碑牌',
  'Heavy Belt': '重革腰带',
  'Utility Belt': '实用腰带',
  'Stellar Amulet': '星辉项链',
  'Sapphire Ring': '蓝玉戒指',
  'Gold Ring': '金光戒指',
  'Dualstring Bow': '双弦弓',
  'Gemini Bow': '双子弓',
  'Waystone (Tier 15)': '引路石（15阶）',
  'Waystone (Tier 16)': '引路石（16阶）',
  'Uncut Skill Gem (Level 20)': '未切割技能宝石（20级）',
  'Uncut Spirit Gem (Level 20)': '未切割精魂宝石（20级）',
};

export const DEFAULT_SANDBOX_SAMPLES: SandboxDropSample[] = [
  { id: 's_mirror', name_en: 'Mirror of Kalandra', name_cn: '卡兰德的魔镜', class_en: 'Stackable Currency', rarity: 'Normal', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_div', name_en: 'Divine Orb', name_cn: '神圣石', class_en: 'Stackable Currency', rarity: 'Normal', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_omen', name_en: 'Omen of Whittling', name_cn: '消减预兆', class_en: 'Omen', rarity: 'Normal', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_chaos', name_en: 'Chaos Orb', name_cn: '混沌石', class_en: 'Stackable Currency', rarity: 'Normal', ilvl: 80, area_level: 80, stack: 3, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_exalt', name_en: 'Exalted Orb', name_cn: '崇高石', class_en: 'Stackable Currency', rarity: 'Normal', ilvl: 80, area_level: 80, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_hh', name_en: 'Heavy Belt', name_cn: '重革腰带 (猎首底)', class_en: 'Belts', rarity: 'Unique', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_ws15', name_en: 'Waystone (Tier 15)', name_cn: '15阶引路石', class_en: 'Waystones', rarity: 'Rare', ilvl: 81, area_level: 81, stack: 1, waystone_tier: 15, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_tab', name_en: 'Breach Tablet', name_cn: '裂隙碑牌', class_en: 'Tablet', rarity: 'Magic', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
  { id: 's_bow', name_en: 'Gemini Bow', name_cn: '双子弓 (82物等·2孔)', class_en: 'Bows', rarity: 'Normal', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 2, quality: 16, corrupted: false },
  { id: 's_unid5', name_en: 'Stellar Amulet', name_cn: '星辉项链 (未鉴5阶)', class_en: 'Amulets', rarity: 'Rare', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 5, sockets: 0, quality: 0, corrupted: false },
  { id: 's_gem20', name_en: 'Uncut Skill Gem (Level 20)', name_cn: '20级未切割技能宝石', class_en: 'Skill Gems', rarity: 'Normal', ilvl: 82, area_level: 82, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, gem_level: 20, corrupted: false },
  { id: 's_junk', name_en: 'Crude Bow', name_cn: '低阶蓝装粗制弓', class_en: 'Bows', rarity: 'Magic', ilvl: 74, area_level: 79, stack: 1, waystone_tier: 0, unid_tier: 0, sockets: 0, quality: 0, corrupted: false },
];

export const CURATED_PALETTE_SWATCHES: Array<{ name: string; rgba: RgbaTuple }> = [
  { name: '魔镜白底', rgba: [255, 255, 255, 255] },
  { name: '神圣赤红', rgba: [210, 32, 36, 255] },
  { name: '鎏金尊耀', rgba: [230, 184, 106, 255] },
  { name: '亮金文字', rgba: [255, 224, 130, 255] },
  { name: '暗金烈橙', rgba: [255, 138, 42, 255] },
  { name: '异界紫辉', rgba: [192, 112, 255, 255] },
  { name: '卓越冰青', rgba: [56, 210, 248, 255] },
  { name: '翡翠绿意', rgba: [74, 222, 128, 255] },
  { name: '樱花粉彩', rgba: [244, 114, 182, 255] },
  { name: '玄黑深底', rgba: [14, 16, 24, 242] },
  { name: '暗红底框', rgba: [52, 12, 18, 245] },
  { name: '深紫底框', rgba: [32, 14, 48, 242] },
  { name: '深青底框', rgba: [12, 34, 48, 242] },
  { name: '暗褐底框', rgba: [46, 22, 10, 245] },
  { name: '柔和灰银', rgba: [175, 182, 196, 220] },
];

/** Pure Web Audio harmonic audition synthesizer for official PoE2 builtin sounds 1–16 (0 network latency). */
export function playBuiltinSoundSynth(soundId: string, volume = 220): void {
  try {
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const idNum = Math.max(1, Math.min(16, Number(soundId) || 1));
    const gainNorm = Math.max(0.03, Math.min(0.28, (volume / 300) * 0.22));
    const chords: Record<number, number[]> = {
      1: [587.3, 880, 1174.7],
      2: [440, 659.3],
      3: [220, 329.6, 554.4],
      4: [196, 293.7, 392],
      5: [659.3, 987.8, 1318.5],
      6: [261.6, 523.3, 784, 1046.5],
      7: [740, 1108.7],
      8: [293.7, 440, 587.3],
      9: [523.3, 659.3],
      10: [392, 587.3, 880],
      11: [493.9, 740, 987.8],
      12: [174.6, 261.6, 349.2],
      13: [622.3, 932.3],
      14: [554.4, 830.6, 1108.7],
      15: [164.8, 246.9, 493.9],
      16: [698.5],
    };
    const freqs = chords[idNum] || [523.3, 784];
    const now = ctx.currentTime;
    freqs.forEach((f, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = idNum === 6 || idNum === 3 || idNum === 15 ? 'sawtooth' : idx === 0 ? 'triangle' : 'sine';
      osc.frequency.setValueAtTime(f, now + idx * 0.035);
      gain.gain.setValueAtTime(0.0001, now + idx * 0.035);
      gain.gain.exponentialRampToValueAtTime(gainNorm / freqs.length, now + idx * 0.035 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.035 + (idNum === 6 ? 0.55 : 0.34));
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.035);
      osc.stop(now + idx * 0.035 + (idNum === 6 ? 0.58 : 0.36));
    });
    window.setTimeout(() => ctx.close().catch(() => {}), 800);
  } catch {
    // Ignore autoplay blocks
  }
}

/** Substring + ordered character subsequence fuzzy match (e.g. "双子弓" matches "双子之弓"). */
export function fuzzyMatchText(haystack: string, query: string): boolean {
  const q = query.trim().toLowerCase().replace(/\s+/g, '');
  if (!q) return true;
  const h = haystack.toLowerCase();
  if (h.includes(q)) return true;
  let qi = 0;
  for (let hi = 0; hi < h.length && qi < q.length; hi++) {
    if (h[hi] === q[qi]) qi++;
  }
  return qi === q.length;
}
