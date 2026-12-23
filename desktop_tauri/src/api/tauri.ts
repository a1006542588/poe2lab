import { invoke as tauriInvoke } from '@tauri-apps/api/core';
import { listen as tauriListen, type UnlistenFn } from '@tauri-apps/api/event';
import { open as tauriDialogOpen } from '@tauri-apps/plugin-dialog';
import { openUrl as tauriOpenUrl } from '@tauri-apps/plugin-opener';
import { getCurrentWindow } from '@tauri-apps/api/window';
import type {
  AffixQuery,
  AffixQueryResponse,
  AppConfig,
  AuthState,
  CustomPriceItemEntry,
  ExpeditionBoardPlan,
  ExpeditionRuneDef,
  FilterAppearanceConfig,
  FilterPresetId,
  FilterPresetMeta,
  FilterThemeId,
  FilterThemeMeta,
  FontMetricsInfo,
  GameInstallation,
  LogSnapshot,
  MarketUpdatedPayload,
  OverlayLabel,
  ParsedClipboardItem,
  PatchBackupEntry,
  Poe2IniPerfConfig,
  ProcessGuardStatus,
  Realm,
  RealmCustomPrices,
  RuneAdvisorReport,
  SystemFontEntry,
  TierAppearance,
  TradeSearchResult,
  VfxBdSkillPreset,
  VoicePackMeta,
} from '../types/ipc';

// ============================================================================
// Runtime Detection & Safe Invoke / Event Bridge (Zero Crash in Browser Preview)
// ============================================================================

let activeAuditionAudio: HTMLAudioElement | null = null;

export function isTauriRuntime(): boolean {
  return (
    typeof window !== 'undefined' &&
    Boolean((window as any).__TAURI_INTERNALS__ || (window as any).__TAURI__)
  );
}

type MockListener = (payload: any) => void;
const mockBus = new Map<string, Set<MockListener>>();

export function emitMockEvent(event: string, payload: any): void {
  const listeners = mockBus.get(event);
  if (!listeners) return;
  listeners.forEach((fn) => fn(payload));
}

export async function listenEvent<T = any>(
  event: string,
  handler: (payload: T) => void,
): Promise<UnlistenFn> {
  if (isTauriRuntime()) {
    return tauriListen<T>(event, (e) => handler(e.payload));
  }
  if (!mockBus.has(event)) mockBus.set(event, new Set());
  const set = mockBus.get(event)!;
  set.add(handler);
  return () => {
    set.delete(handler);
  };
}

async function safeInvoke<T>(
  cmd: string,
  args?: Record<string, unknown>,
  fallback?: () => T | Promise<T>,
): Promise<T> {
  if (isTauriRuntime()) {
    return tauriInvoke<T>(cmd, args);
  }
  if (fallback) {
    return await fallback();
  }
  return {} as T;
}

// ============================================================================
// Rich Realistic Browser-Preview Mock State & Catalogs
// ============================================================================

export const OFFICIAL_ICON_SHAPES = [
  'Circle',
  'Diamond',
  'Hexagon',
  'Square',
  'Star',
  'Triangle',
  'Cross',
  'Moon',
  'Raindrop',
  'Kite',
  'Pentagon',
  'UpsideDownHouse',
] as const;

export const OFFICIAL_EFFECT_COLORS = [
  'Red',
  'Green',
  'Blue',
  'Brown',
  'White',
  'Yellow',
  'Cyan',
  'Grey',
  'Orange',
  'Pink',
  'Purple',
] as const;

export const VOICE_PACKS_DEFAULT: VoicePackMeta[] = [
  {
    id: 'xinglan_sweet',
    name: '星岚 · 元气甜妹',
    short_name: '星岚',
    badge: '元气甜妹',
    style_desc: '明朗活泼的元气搭档声线，出神圣/魔镜热情欢呼，刷图氛围拉满。',
  },
  {
    id: 'feiyue_mature',
    name: '绯月 · 温柔御姐',
    short_name: '绯月',
    badge: '温柔御姐',
    style_desc: '丝滑沉静的温柔御姐声线，语调舒缓从容，久刷不吵不腻。',
  },
  {
    id: 'shuangyu_anchor',
    name: '霜语 · 清冷女播',
    short_name: '霜语',
    badge: '清冷女播',
    style_desc: '干脆利落的电竞播报声线，极简精准直呼品名，高强度速刷零疲劳。',
  },
  {
    id: 'nuomi_cute',
    name: '糯米 · 软萌甜声',
    short_name: '糯米',
    badge: '软萌甜声',
    style_desc: '软糯甜美少女声线，轻快灵动治愈感十足，出货瞬间甜度拉满。',
  },
  {
    id: 'beibei_dongbei',
    name: '北北 · 俏皮东北妹',
    short_name: '北北',
    badge: '俏皮东北妹',
    style_desc: '爽朗接地气的东北妹子方言报货，掉大货直接喊你捡钱。',
  },
];

export const FILTER_PRESETS_DEFAULT: FilterPresetMeta[] = [
  { id: 'campaign', slug: 'campaign', name: '1档 · 剧情开荒 Lv1-65', description: '全开荒友好，保留实用药剂、过渡装备与基础通货，零误藏。', min_exalted_cutoff: 0, recommended_ilvl: 1 },
  { id: 'early_maps', slug: 'early_maps', name: '2档 · 异界起步 T1-T9', description: '收敛白蓝垃圾装，高亮引路石、先驱碑牌与基础做装通货。', min_exalted_cutoff: 0.2, recommended_ilvl: 65 },
  { id: 'mid_maps', slug: 'mid_maps', name: '3档 · 异界进阶 T10-T15', description: '高阶未鉴定分流，过滤低级底材，专注异界刷图效率。', min_exalted_cutoff: 1, recommended_ilvl: 75 },
  { id: 'speed_farm', slug: 'speed_farm', name: '4档 · 高效速刷 iLvl 80-81', description: '小额通货启用堆叠门限，清屏速刷手感极佳。', min_exalted_cutoff: 2, recommended_ilvl: 80 },
  { id: 'endgame_mf_5e', slug: 'endgame_mf_5e', name: '5档 · 终极打宝 屏蔽<5E', description: '依据实时汇率动态屏蔽 <5E 掉落，专注高回报产出。', min_exalted_cutoff: 5, recommended_ilvl: 82 },
  { id: 'uber_divine_10e', slug: 'uber_divine_10e', name: '6档 · 极速神圣 屏蔽<10E', description: '满油清屏专用，只留神圣、魔镜、高阶未鉴与顶级底材。', min_exalted_cutoff: 10, recommended_ilvl: 82 },
  { id: 'craft_bases', slug: 'craft_bases', name: '专精A · 做装白胚淘金版', description: '高亮 iLvl 81-82 顶级底材、分裂装、精髓、锻印与预兆。', min_exalted_cutoff: 2, recommended_ilvl: 81 },
  { id: 'league_mechanic', slug: 'league_mechanic', name: '专精B · 赛季机制专精版', description: '全力高亮裂隙、迷雾、炸坟日志、碑牌、催化剂与雕像。', min_exalted_cutoff: 1.5, recommended_ilvl: 78 },
];

export const FILTER_THEMES_DEFAULT: FilterThemeMeta[] = [
  { id: 'obsidian_gold', slug: 'obsidian_gold', name: '经典暗黑鎏金', description: '玄曜黑底搭配鎏金红白高阶分层。', default_box_size: 'standard' },
  { id: 'neon_loot', slug: 'neon_loot', name: '高对比霓虹打宝', description: '电光青/品红/烈橙，暗场一眼锁死。', default_box_size: 'standard' },
  { id: 'morandi_eye', slug: 'morandi_eye', name: '莫兰迪护眼低饱和', description: '雾面低饱和配色，久刷不刺眼。', default_box_size: 'standard' },
  { id: 'emerald_minimal', slug: 'emerald_minimal', name: '翡翠暗影极简', description: '翡翠绿与深黑极简体系，清爽克制。', default_box_size: 'standard' },
  { id: 'sakura_pastel', slug: 'sakura_pastel', name: '樱粉糖果清新', description: '柔和樱粉与薰衣草清新辨识。', default_box_size: 'standard' },
  { id: 'colorblind_high_contrast', slug: 'colorblind_high_contrast', name: '色弱/护眼高反差', description: '蓝/黄/白/紫安全配色 + 默认大框。', default_box_size: 'comfort_large' },
];

export function buildDefaultTiersForTheme(theme: FilterThemeId): Record<string, TierAppearance> {
  const mk = (
    text_color: [number, number, number, number],
    border_color: [number, number, number, number],
    bg_color: [number, number, number, number],
    font_size: number,
    icon_enabled: boolean,
    icon_size: number,
    icon_color: string,
    icon_shape: string,
    beam_mode: string,
    beam_color: string,
    builtin_sound_id: number | null,
  ): TierAppearance => ({
    text_color,
    border_color,
    bg_color,
    font_size,
    icon_enabled,
    icon_size,
    icon_color,
    icon_shape,
    beam_mode,
    beam_color,
    builtin_sound_id,
  });

  if (theme === 'neon_loot') {
    return {
      t0_mirror_divine: mk([255, 0, 128, 255], [0, 255, 255, 255], [255, 255, 255, 255], 45, true, 0, 'Pink', 'Star', 'permanent', 'Pink', 6),
      t1_high_div: mk([0, 255, 255, 255], [255, 0, 220, 255], [14, 8, 34, 248], 42, true, 0, 'Cyan', 'Diamond', 'permanent', 'Cyan', 1),
      t2_chaos: mk([255, 255, 0, 255], [255, 100, 0, 255], [20, 10, 32, 240], 38, true, 1, 'Yellow', 'Triangle', 'temp', 'Yellow', 2),
      t3_exalt: mk([100, 255, 160, 255], [0, 220, 120, 240], [8, 24, 20, 235], 34, true, 2, 'Green', 'Circle', 'temp', 'Green', 3),
      unique: mk([255, 120, 0, 255], [255, 230, 0, 255], [32, 10, 24, 245], 40, true, 1, 'Orange', 'Kite', 'permanent', 'Orange', 3),
      exceptional_craft: mk([160, 240, 255, 255], [0, 180, 255, 255], [10, 22, 48, 245], 38, true, 1, 'Blue', 'Hexagon', 'temp', 'Blue', 2),
      maps_tablets: mk([240, 160, 255, 255], [210, 0, 255, 255], [26, 8, 44, 245], 38, true, 1, 'Purple', 'Cross', 'temp', 'Purple', 5),
      low_misc: mk([175, 200, 220, 215], [70, 110, 140, 175], [10, 14, 24, 210], 26, false, 2, 'White', 'Circle', 'none', 'White', null),
    };
  }
  if (theme === 'morandi_eye') {
    return {
      t0_mirror_divine: mk([246, 236, 228, 255], [214, 118, 104, 255], [128, 46, 48, 245], 45, true, 0, 'Red', 'Star', 'permanent', 'Red', 6),
      t1_high_div: mk([242, 228, 198, 255], [204, 174, 126, 255], [64, 54, 44, 240], 41, true, 0, 'Yellow', 'Diamond', 'permanent', 'Yellow', 1),
      t2_chaos: mk([218, 228, 224, 255], [136, 168, 160, 245], [40, 50, 52, 235], 37, true, 1, 'Cyan', 'Circle', 'temp', 'Cyan', 2),
      t3_exalt: mk([214, 206, 194, 255], [148, 138, 124, 220], [42, 40, 38, 225], 33, true, 2, 'Brown', 'Moon', 'none', 'White', 3),
      unique: mk([234, 184, 146, 255], [198, 138, 98, 240], [54, 38, 32, 238], 39, true, 1, 'Orange', 'Raindrop', 'temp', 'Orange', 3),
      exceptional_craft: mk([206, 224, 236, 255], [122, 158, 186, 240], [34, 46, 58, 235], 37, true, 1, 'Blue', 'Pentagon', 'temp', 'Blue', 2),
      maps_tablets: mk([224, 212, 234, 255], [164, 142, 186, 240], [48, 40, 58, 235], 37, true, 1, 'Purple', 'Square', 'temp', 'Purple', 5),
      low_misc: mk([174, 174, 170, 210], [102, 102, 100, 165], [32, 32, 34, 205], 26, false, 2, 'White', 'Circle', 'none', 'White', null),
    };
  }
  if (theme === 'emerald_minimal') {
    return {
      t0_mirror_divine: mk([10, 24, 18, 255], [0, 255, 170, 255], [235, 255, 244, 255], 45, true, 0, 'Green', 'Star', 'permanent', 'Green', 6),
      t1_high_div: mk([120, 255, 198, 255], [32, 218, 146, 255], [10, 36, 26, 245], 42, true, 0, 'Green', 'Diamond', 'permanent', 'Green', 1),
      t2_chaos: mk([186, 248, 226, 255], [70, 180, 150, 240], [12, 28, 26, 235], 37, true, 1, 'Cyan', 'Circle', 'temp', 'Cyan', 2),
      t3_exalt: mk([196, 222, 206, 255], [96, 134, 114, 210], [14, 20, 18, 225], 33, true, 2, 'Grey', 'Hexagon', 'none', 'White', 3),
      unique: mk([255, 208, 128, 255], [220, 168, 72, 250], [24, 22, 12, 240], 39, true, 1, 'Yellow', 'Kite', 'temp', 'Yellow', 3),
      exceptional_craft: mk([140, 238, 255, 255], [46, 178, 210, 245], [10, 26, 34, 238], 37, true, 1, 'Cyan', 'UpsideDownHouse', 'temp', 'Cyan', 2),
      maps_tablets: mk([234, 255, 242, 255], [92, 224, 160, 245], [14, 34, 28, 238], 37, true, 1, 'Green', 'Square', 'temp', 'Green', 5),
      low_misc: mk([158, 174, 164, 205], [64, 82, 72, 160], [10, 14, 12, 205], 25, false, 2, 'White', 'Circle', 'none', 'White', null),
    };
  }
  if (theme === 'sakura_pastel') {
    return {
      t0_mirror_divine: mk([255, 64, 146, 255], [255, 110, 180, 255], [255, 244, 250, 255], 45, true, 0, 'Pink', 'Star', 'permanent', 'Pink', 6),
      t1_high_div: mk([255, 198, 228, 255], [255, 138, 198, 255], [58, 20, 44, 245], 42, true, 0, 'Pink', 'Moon', 'permanent', 'Pink', 1),
      t2_chaos: mk([224, 204, 255, 255], [186, 146, 255, 245], [38, 24, 58, 238], 38, true, 1, 'Purple', 'Raindrop', 'temp', 'Purple', 2),
      t3_exalt: mk([255, 234, 196, 255], [236, 192, 132, 230], [44, 30, 34, 230], 34, true, 2, 'Yellow', 'Circle', 'none', 'White', 3),
      unique: mk([255, 178, 124, 255], [255, 146, 94, 250], [54, 26, 24, 242], 40, true, 1, 'Orange', 'Kite', 'temp', 'Orange', 3),
      exceptional_craft: mk([196, 238, 255, 255], [132, 208, 255, 245], [24, 34, 56, 238], 38, true, 1, 'Cyan', 'Diamond', 'temp', 'Cyan', 2),
      maps_tablets: mk([255, 218, 242, 255], [228, 134, 216, 245], [46, 20, 48, 238], 38, true, 1, 'Pink', 'Pentagon', 'temp', 'Pink', 5),
      low_misc: mk([210, 198, 212, 215], [122, 106, 128, 170], [28, 22, 34, 210], 26, false, 2, 'White', 'Circle', 'none', 'White', null),
    };
  }
  if (theme === 'colorblind_high_contrast') {
    return {
      t0_mirror_divine: mk([0, 32, 96, 255], [0, 114, 255, 255], [255, 240, 0, 255], 45, true, 0, 'Yellow', 'Star', 'permanent', 'Yellow', 6),
      t1_high_div: mk([255, 240, 0, 255], [255, 255, 255, 255], [0, 62, 156, 255], 44, true, 0, 'Blue', 'Diamond', 'permanent', 'Blue', 1),
      t2_chaos: mk([255, 255, 255, 255], [86, 180, 233, 255], [16, 40, 92, 250], 41, true, 1, 'Cyan', 'Circle', 'temp', 'Cyan', 2),
      t3_exalt: mk([240, 228, 66, 255], [204, 192, 48, 245], [20, 24, 40, 245], 38, true, 1, 'Yellow', 'Triangle', 'temp', 'Yellow', 3),
      unique: mk([255, 255, 255, 255], [204, 121, 255, 255], [64, 18, 108, 250], 42, true, 0, 'Purple', 'Square', 'permanent', 'Purple', 3),
      exceptional_craft: mk([120, 220, 255, 255], [255, 255, 255, 255], [12, 32, 68, 248], 40, true, 1, 'Cyan', 'Hexagon', 'temp', 'Cyan', 2),
      maps_tablets: mk([255, 246, 140, 255], [180, 130, 255, 255], [28, 20, 62, 248], 40, true, 1, 'Purple', 'Cross', 'temp', 'Purple', 5),
      low_misc: mk([228, 232, 240, 230], [130, 140, 165, 200], [16, 18, 28, 225], 32, false, 2, 'White', 'Circle', 'none', 'White', null),
    };
  }
  return {
    t0_mirror_divine: mk([255, 0, 0, 255], [255, 0, 0, 255], [255, 255, 255, 255], 45, true, 0, 'Red', 'Star', 'permanent', 'Red', 6),
    t1_high_div: mk([255, 215, 0, 255], [255, 215, 0, 255], [40, 12, 12, 245], 42, true, 0, 'Yellow', 'Diamond', 'permanent', 'Yellow', 1),
    t2_chaos: mk([255, 232, 168, 255], [218, 165, 32, 255], [26, 20, 14, 240], 38, true, 1, 'Orange', 'Circle', 'temp', 'Orange', 2),
    t3_exalt: mk([240, 210, 130, 255], [160, 125, 55, 230], [18, 16, 22, 230], 34, true, 2, 'Brown', 'Hexagon', 'temp', 'Brown', 3),
    unique: mk([255, 140, 40, 255], [255, 140, 40, 255], [36, 16, 6, 245], 40, true, 1, 'Orange', 'Kite', 'permanent', 'Orange', 3),
    exceptional_craft: mk([230, 248, 255, 255], [80, 200, 255, 255], [14, 28, 42, 240], 38, true, 1, 'Cyan', 'Pentagon', 'temp', 'Cyan', 2),
    maps_tablets: mk([255, 255, 255, 255], [186, 110, 255, 255], [28, 14, 44, 240], 38, true, 1, 'Purple', 'Square', 'temp', 'Purple', 5),
    low_misc: mk([190, 185, 175, 220], [90, 85, 80, 180], [14, 14, 18, 210], 26, false, 2, 'White', 'Circle', 'none', 'White', null),
  };
}

export const EXPEDITION_33_RUNES: ExpeditionRuneDef[] = [
  // 10 Rare Runes
  { key: 'power', is_rare: true, zh: '强化', tw: '強化', en: 'Power', desc: '强化遗物上所有其他符文（顶级放大器）', tier: 'S', loot_score: 100, danger_score: 20 },
  { key: 'time', is_rare: true, zh: '升稀', tw: '升稀', en: 'Time', desc: '怪物以更高稀有度重生（核心爆装乘区）', tier: 'S', loot_score: 95, danger_score: 25 },
  { key: 'bond', is_rare: true, zh: '词缀', tw: '詞綴', en: 'Bond', desc: '稀有怪群+多词缀+转移词缀（超高掉落）', tier: 'S', loot_score: 92, danger_score: 35 },
  { key: 'death', is_rare: true, zh: '合怪', tw: '合怪', en: 'Death', desc: '击杀怪物汇聚成更强怪物（高收益+高危）', tier: 'A', loot_score: 86, danger_score: 55 },
  { key: 'oath', is_rare: true, zh: '召友', tw: '召友', en: 'Oath', desc: '怪物召唤友方增援（增加怪量）', tier: 'A', loot_score: 76, danger_score: 25 },
  { key: 'soul', is_rare: true, zh: '聚魂', tw: '聚魂', en: 'Soul', desc: '吞噬灵魂强化（中收益高伤害）', tier: 'B', loot_score: 60, danger_score: 45 },
  { key: 'life', is_rare: true, zh: '共血', tw: '共血', en: 'Life', desc: '怪物共享生命（与合怪/结界同出极肉）', tier: 'B', loot_score: 45, danger_score: 50 },
  { key: 'ward', is_rare: true, zh: '结界', tw: '結界', en: 'Ward', desc: '怪物拥有符文保护结界', tier: 'B', loot_score: 40, danger_score: 45 },
  { key: 'sky', is_rare: true, zh: '风柱', tw: '風柱', en: 'Sky', desc: '遗物引导元素龙卷风', tier: 'B', loot_score: 38, danger_score: 40 },
  { key: 'earth', is_rare: true, zh: '尖塔', tw: '尖塔', en: 'Earth', desc: '遗物引导大地尖塔', tier: 'B', loot_score: 36, danger_score: 38 },
  // 23 Normal Runes
  { key: 'opulent', is_rare: false, zh: '掉宝', tw: '掉寶', en: 'Opulent', desc: '大幅增加怪物稀有度（核心掉宝）', tier: 'S', loot_score: 96, danger_score: 5 },
  { key: 'rebirth', is_rare: false, zh: '重生', tw: '重生', en: 'Rebirth', desc: '死亡几率重生（双倍怪+双倍掉宝）', tier: 'S', loot_score: 90, danger_score: 15 },
  { key: 'wisdom', is_rare: false, zh: '经验', tw: '經驗', en: 'Wisdom', desc: '大幅增加经验值（冲级核心）', tier: 'A', loot_score: 70, danger_score: 5 },
  { key: 'protective', is_rare: false, zh: '护盾', tw: '護盾', en: 'Protective', desc: '间歇获得维里西姆防护罩', tier: 'B', loot_score: 25, danger_score: 20 },
  { key: 'stone', is_rare: false, zh: '护甲', tw: '護甲', en: 'Stone', desc: '护甲+晕眩门槛+大地牢狱', tier: 'B', loot_score: 24, danger_score: 22 },
  { key: 'arcane', is_rare: false, zh: '能盾', tw: '能盾', en: 'Arcane', desc: '额外能盾+破盾晕眩新星', tier: 'B', loot_score: 24, danger_score: 28 },
  { key: 'adaptive', is_rare: false, zh: '适应', tw: '適應', en: 'Adaptive', desc: '获得伤害适应减伤', tier: 'B', loot_score: 20, danger_score: 30 },
  { key: 'bloodletting', is_rare: false, zh: '腐血', tw: '腐血', en: 'Bloodletting', desc: '吸血+禁偷取+腐化之血（偷取BD天敌）', tier: 'TRAP', loot_score: 22, danger_score: 80 },
  { key: 'cyclonic', is_rare: false, zh: '破防', tw: '破防', en: 'Cyclonic', desc: '击中曝晒+破甲+凋零（全防御蒸发）', tier: 'TRAP', loot_score: 25, danger_score: 78 },
  { key: 'toxic', is_rare: false, zh: '剧毒', tw: '劇毒', en: 'Toxic', desc: '全伤中毒+死亡毒爆', tier: 'TRAP', loot_score: 24, danger_score: 65 },
  { key: 'enrage', is_rare: false, zh: '激怒', tw: '激怒', en: 'Enrage', desc: '周期性激怒增伤', tier: 'B', loot_score: 22, danger_score: 42 },
  { key: 'fire', is_rare: false, zh: '火伤', tw: '火傷', en: 'Fire', desc: '额外火焰伤害', tier: 'B', loot_score: 22, danger_score: 30 },
  { key: 'cold', is_rare: false, zh: '冰伤', tw: '冰傷', en: 'Cold', desc: '额外冰霜伤害', tier: 'B', loot_score: 22, danger_score: 32 },
  { key: 'lightning', is_rare: false, zh: '电伤', tw: '電傷', en: 'Lightning', desc: '额外闪电伤害', tier: 'B', loot_score: 22, danger_score: 35 },
  { key: 'tempest', is_rare: false, zh: '风暴', tw: '風暴', en: 'Tempest', desc: '免感电冰缓+全伤感电冰缓', tier: 'B', loot_score: 22, danger_score: 45 },
  { key: 'electrocuting', is_rare: false, zh: '触电', tw: '觸電', en: 'Electrocuting', desc: '闪电触电+感电地面', tier: 'B', loot_score: 22, danger_score: 48 },
  { key: 'gasp', is_rare: false, zh: '燃地', tw: '燃地', en: 'Gasp', desc: '额外火伤+点燃+燃烧地面', tier: 'B', loot_score: 22, danger_score: 40 },
  { key: 'prismatic', is_rare: false, zh: '三相', tw: '三相', en: 'Prismatic', desc: '全伤三异常+全元素抗性', tier: 'B', loot_score: 24, danger_score: 46 },
  { key: 'celestial', is_rare: false, zh: '死爆', tw: '死爆', en: 'Celestial', desc: '死亡几率火/冰/电爆炸（连环猝死）', tier: 'TRAP', loot_score: 26, danger_score: 85 },
  { key: 'momentum', is_rare: false, zh: '加速', tw: '加速', en: 'Momentum', desc: '加速+无法减速至基础以下（贴脸秒杀）', tier: 'TRAP', loot_score: 25, danger_score: 75 },
  { key: 'vision', is_rare: false, zh: '反诅', tw: '反詛', en: 'Vision', desc: '反射诅咒+反射感电冰缓', tier: 'TRAP', loot_score: 22, danger_score: 72 },
  { key: 'tidal', is_rare: false, zh: '浪潮', tw: '浪潮', en: 'Tidal', desc: '遗物引导浪潮', tier: 'B', loot_score: 22, danger_score: 35 },
  { key: 'moon', is_rare: false, zh: '月光', tw: '月光', en: 'Moon', desc: '遗物引导映月光束', tier: 'B', loot_score: 22, danger_score: 35 },
];

export const VFX_BD_PRESETS_DEFAULT: VfxBdSkillPreset[] = [
  { id: 'lightning_arrow_rod', name: '电箭电杆 (Lightning Arrow / Rod)', summary: '削减闪电箭连锁电弧与电杆高频雷暴粒子，保留地面落雷圈边界。', target_path_prefixes: [], recommended_density: 0.25 },
  { id: 'lightning_spear_whirlwind', name: '闪电矛旋风 (Lightning Spear / Twister)', summary: '精简闪电长矛分裂电弧与旋风持续风尘粒子，团战稳帧明显。', target_path_prefixes: [], recommended_density: 0.2 },
  { id: 'spark_comet', name: '电球冰彗星 (Spark / Comet)', summary: '限制满屏电球尾迹与冰彗星碎冰雾效，避免显存吃紧。', target_path_prefixes: [], recommended_density: 0.15 },
  { id: 'monk_bell_herald', name: '武僧古钟捷 (Tempest Bell / Heralds)', summary: '收敛敲钟冲击波与冰雷双捷连环炸屏闪光，护眼稳帧。', target_path_prefixes: [], recommended_density: 0.25 },
  { id: 'crossbow_grenades', name: '战弩手雷 (Explosive / Gas Grenades)', summary: '压制连发手雷爆炸火光与厚重烟雾，地面视野更通透。', target_path_prefixes: [], recommended_density: 0.2 },
  { id: 'minion_dd', name: '召唤爆尸 (Arsonist / Detonate Dead)', summary: '降低骷髅纵火犯漫天火球与爆尸黑烟密度，告别幻灯片。', target_path_prefixes: [], recommended_density: 0.2 },
  { id: 'poison_prolif', name: '毒气蔓延 (Gas Arrow / Plague Bearer)', summary: '将浓密毒雾降至 20% 轮廓保留模式，既不遮怪也能看清地板。', target_path_prefixes: [], recommended_density: 0.2 },
  { id: 'warrior_fissure', name: '战士裂地 (Volcanic Fissure / Sunder)', summary: '清理裂地熔岩飞溅碎片与高频震屏，保留打击感。', target_path_prefixes: [], recommended_density: 0.25 },
];

let mockConfig: AppConfig = {
  realm: 'global',
  server_url: 'https://poe2lab.cc',
  global_league: 'Conquerors of Wraeclast',
  cn_league: '瓦尔克拉斯征服者',
  cn_poesessid: '',
  global_poesessid: '',
  account_name_global: '',
  account_name_cn: '',
  cn_de_rate: 210,
  cn_mult: 1.0,
  trade_net_mode: 'auto',
  trade_proxy_url: '',
  trade_prefer_ipv4: true,
  trade_cloud_fallback: true,
  client_txt_path: '',
  client_txt_path_global: '',
  client_txt_path_cn: '',
  poe2_game_dir: 'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2',
  poe2_game_dir_global: 'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2',
  poe2_game_dir_cn: '',
  hotkeys_enabled: true,
  hotkeys_game_only: true,
  auto_elevate_admin: false,
  hotkeys: {
    price_check: 'Ctrl+D',
    market_search: 'Alt+S',
    watchlist_toggle: 'Alt+M',
    map_hud: 'Alt+H',
    expedition_overlay: 'Alt+F',
    ground_scan: 'Alt+G',
    snip_appraise: 'Alt+X',
    hud_lock: 'Alt+L',
    hideout: 'F5',
    reload_filter: 'F6',
    toggle_show: 'F9',
  },
  always_on_top: true,
  opacity: 0.96,
  popup_mode: true,
  popup_opacity: 0.92,
  popup_auto_hide: true,
  hud_visible: false,
  hud_locked: false,
  hud_opacity: 0.84,
  hud_layout: 'horizontal',
  hud_pos: [24, 96],
  hud_fields: {
    zone: true,
    timer: true,
    runs: true,
    avg: true,
    mph: true,
    cost: true,
    profit: true,
    div_hr: true,
    deaths: true,
    whisper: true,
  },
  auth_token: '',
  auth_username: '',
  cloud_last_sync: '',
  price_patch_options: {
    include_global_zh: true,
    preserve_base_names: false,
    include_icon_overhaul: true,
    include_uncut_gems: true,
    icon_show_price: true,
    include_currency: true,
    include_uniques: true,
    include_waystones: true,
    include_map_hazards: true,
    include_tablets: true,
    tablet_isolated_mode: true,
    colorize_price_names: true,
    csd_mode: 'value_only',
    price_palette: {
      low: '#94A3B8',
      chaos: '#38BDF8',
      high_chaos: '#C084FC',
      divine: '#E6B86A',
      top_divine: '#F87171',
    },
    qol_pack: {
      enable_mappins_campaign_rewards: true,
      enable_vaal_temple_rooms_medallions: true,
      enable_chaos_trial_ultimatum: true,
      enable_high_value_chests: true,
      enable_sekhema_seven_blessings: true,
      enable_endgame_good_maps: true,
      enable_sailing_20_islands: true,
      enable_npc_tags_and_talk: true,
      enable_short_commands_and_extras: true,
    },
    custom_prices: {
      cn: { enabled: true, de_rate: 210, dc_rate: 70, global_mult: 1.0, category_mults: {}, items: {}, updated_at: 0 },
      global: { enabled: false, de_rate: 0, dc_rate: 0, global_mult: 1.0, category_mults: {}, items: {}, updated_at: 0 },
    },
  },
  price_patch_last_meta: {},
  onboarding_completed: true,
  live_price_ticker: {
    enabled: true,
    mode: 'compact',
    pinned_items: ['Divine Orb', 'Chaos Orb', 'Mirror of Kalandra', "Hinekora's Lock", 'Omen of Whittling', 'Orb of Annulment'],
    opacity: 0.86,
    scale: 1.0,
    click_through: true,
    orientation: 'horizontal',
    x: 24,
    y: 18,
    only_in_game: true,
  },
  live_price_watchlist: {
    enabled: true,
    groups: [
      { id: 'currency', name: '核心通货', items: ['Divine Orb', 'Chaos Orb', 'Exalted Orb', 'Mirror of Kalandra', "Hinekora's Lock", 'Orb of Annulment', 'Fracturing Orb', "Perfect Jeweller's Orb"] },
      { id: 'omens', name: '高阶预兆', items: ['Omen of Whittling', 'Omen of Light', 'Omen of Sinistral Erasure', 'Omen of Dextral Erasure'] },
      { id: 'endgame', name: '终局碑牌', items: ['Breach Tablet', 'Ritual Tablet', 'Delirium Tablet', 'Expedition Tablet', 'Overseer Tablet'] },
    ],
    pinned_items: ['Divine Orb', 'Chaos Orb', 'Mirror of Kalandra', 'Omen of Whittling'],
    refresh_minutes_global: 15,
    refresh_minutes_cn: 30,
  },
  custom_font: {
    mode: 'preset',
    preset_id: 'chill_round',
    family_name: '寒蝉半圆体 (SIL OFL)',
    local_path: '',
    ui_scale: 1.0,
    tooltip_scale: 1.05,
    line_spacing: 1.2,
    pseudo_sc: false,
  },
  vfx_profile: 'balanced',
  filter_preset_id: 'speed_farm',
  filter_theme_id: 'obsidian_gold',
  filter_voice_pack: 'xinglan_sweet',
  filter_appearance: {},
  expedition_bd_avoid: ['lightning', 'crit'],
};

const MOCK_MARKET_ITEMS = [
  { name_en: 'Divine Orb', name_cn: '神圣石', category: 'Currency', divine: 1.0, chaos: 62, exalted: 186, change_24h: 2.4 },
  { name_en: 'Chaos Orb', name_cn: '混沌石', category: 'Currency', divine: 0.016, chaos: 1, exalted: 3.0, change_24h: -0.8 },
  { name_en: 'Exalted Orb', name_cn: '崇高石', category: 'Currency', divine: 0.0054, chaos: 0.33, exalted: 1.0, change_24h: 0.0 },
  { name_en: 'Mirror of Kalandra', name_cn: '卡兰德的魔镜', category: 'Currency', divine: 685, chaos: 42470, exalted: 127410, change_24h: 4.1 },
  { name_en: "Hinekora's Lock", name_cn: '辛格拉的发辫', category: 'Currency', divine: 48.5, chaos: 3007, exalted: 9021, change_24h: 6.2 },
  { name_en: 'Orb of Annulment', name_cn: '剥离石', category: 'Currency', divine: 0.14, chaos: 8.7, exalted: 26, change_24h: 1.5 },
  { name_en: 'Fracturing Orb', name_cn: '破溃宝珠', category: 'Currency', divine: 1.85, chaos: 114.7, exalted: 344, change_24h: 3.8 },
  { name_en: "Perfect Jeweller's Orb", name_cn: '完美工匠石', category: 'Currency', divine: 2.4, chaos: 148.8, exalted: 446, change_24h: -1.9 },
  { name_en: 'Omen of Whittling', name_cn: '消减预兆', category: 'Omen', divine: 5.2, chaos: 322, exalted: 967, change_24h: 5.5 },
  { name_en: 'Omen of Light', name_cn: '光明预兆', category: 'Omen', divine: 3.1, chaos: 192, exalted: 576, change_24h: 1.1 },
  { name_en: 'Omen of Sinistral Erasure', name_cn: '左抹预兆', category: 'Omen', divine: 4.6, chaos: 285, exalted: 856, change_24h: 2.0 },
  { name_en: 'Omen of Dextral Erasure', name_cn: '右抹预兆', category: 'Omen', divine: 4.4, chaos: 273, exalted: 818, change_24h: -0.6 },
  { name_en: 'Breach Tablet', name_cn: '裂隙碑牌', category: 'Tablet', divine: 0.12, chaos: 7.4, exalted: 22, change_24h: 4.2 },
  { name_en: 'Ritual Tablet', name_cn: '祭祀碑牌', category: 'Tablet', divine: 0.18, chaos: 11.2, exalted: 34, change_24h: 2.9 },
  { name_en: 'Delirium Tablet', name_cn: '迷雾碑牌', category: 'Tablet', divine: 0.09, chaos: 5.6, exalted: 17, change_24h: -1.2 },
  { name_en: 'Expedition Tablet', name_cn: '探险碑牌', category: 'Tablet', divine: 0.08, chaos: 5.0, exalted: 15, change_24h: 0.4 },
  { name_en: 'Overseer Tablet', name_cn: '霸主碑牌', category: 'Tablet', divine: 0.25, chaos: 15.5, exalted: 46, change_24h: 8.4 },
  { name_en: 'Headhunter', name_cn: '猎首', category: 'Unique', divine: 52, chaos: 3224, exalted: 9672, change_24h: 1.7 },
  { name_en: 'Astramentis', name_cn: '百属链', category: 'Unique', divine: 95, chaos: 5890, exalted: 17670, change_24h: -2.1 },
  { name_en: "Aldur's Saga", name_cn: '奥杜尔之传说', category: 'Expedition', divine: 0.85, chaos: 52.7, exalted: 158, change_24h: 3.1 },
];

function buildMockMarket(realmOverride?: string): MarketUpdatedPayload {
  const realm = (realmOverride || mockConfig.realm) as Realm;
  const cp: RealmCustomPrices = mockConfig.price_patch_options?.custom_prices?.[realm] || {
    enabled: false,
    de_rate: 0,
    dc_rate: 0,
    global_mult: 1,
    category_mults: {},
    items: {},
    updated_at: 0,
  };
  const d2e = cp.enabled && cp.de_rate > 1 ? cp.de_rate : realm === 'cn' ? 210 : 186;
  const d2c = cp.enabled && cp.dc_rate > 1 ? cp.dc_rate : realm === 'cn' ? 70 : 62;
  const items = MOCK_MARKET_ITEMS.map((it) => {
    const customEntry = cp.enabled ? cp.items?.[it.name_en] || cp.items?.[it.name_cn] : undefined;
    if (customEntry) {
      const div = customEntry.unit === 'D' ? customEntry.value : customEntry.unit === 'C' ? customEntry.value / d2c : customEntry.value / d2e;
      return {
        ...it,
        divine: Number(div.toFixed(3)),
        chaos: Number((div * d2c).toFixed(1)),
        exalted: Number((div * d2e).toFixed(1)),
        price_source: 'custom_item',
        is_custom: true,
        suppressed: customEntry.value <= 0,
      };
    }
    const mult = cp.enabled ? (cp.global_mult || 1) * (cp.category_mults?.[it.category] || 1) : 1;
    const div = it.name_en === 'Divine Orb' ? 1 : it.divine * mult;
    return {
      ...it,
      divine: Number(div.toFixed(4)),
      chaos: Number((div * d2c).toFixed(2)),
      exalted: Number((div * d2e).toFixed(1)),
      price_source: cp.enabled ? 'custom_rate' : 'global_ref',
      is_custom: cp.enabled,
      suppressed: false,
    };
  });
  const pick = (names: string[]) =>
    names
      .map((n) => items.find((i) => i.name_en === n || i.name_cn === n))
      .filter(Boolean) as typeof items;
  return {
    realm,
    league: realm === 'cn' ? mockConfig.cn_league : mockConfig.global_league,
    updated_at: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
    d2e,
    d2c,
    is_custom_rate: Boolean(cp.enabled && (cp.de_rate > 1 || cp.dc_rate > 1)),
    item_count: items.length,
    items,
    ticker_items: pick(mockConfig.live_price_ticker.pinned_items),
    watchlist_items: pick(mockConfig.live_price_watchlist.pinned_items),
  };
}

function deepMerge(target: any, patch: any): any {
  if (!patch || typeof patch !== 'object' || Array.isArray(patch)) return patch;
  const out = { ...(target || {}) };
  for (const [k, v] of Object.entries(patch)) {
    if (v && typeof v === 'object' && !Array.isArray(v) && out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) {
      out[k] = deepMerge(out[k], v);
    } else {
      out[k] = v;
    }
  }
  return out;
}

// ============================================================================
// Exported Typed API Surface (100% Aligned with Track D & Track G)
// ============================================================================

export const api = {
  // ---- Config / Info ----
  getConfig: () => safeInvoke<AppConfig>('get_config', undefined, () => structuredClone(mockConfig)),

  updateConfig: (patch: Record<string, any>) =>
    safeInvoke<AppConfig>('update_config', { patch }, () => {
      mockConfig = deepMerge(mockConfig, patch);
      emitMockEvent('config-updated', mockConfig);
      emitMockEvent('market-updated', buildMockMarket());
      return structuredClone(mockConfig);
    }),

  getAppInfo: () =>
    safeInvoke<{ version: string; runtime: string; tls: string; config_path: string }>(
      'get_app_info',
      undefined,
      () => ({
        version: '3.0.0',
        runtime: 'browser-preview',
        tls: 'rustls-webpki-roots',
        config_path: '%APPDATA%\\PoE2LabOverlay\\config.json',
      }),
    ),

  // ---- Game Detection & Client.txt ----
  classifyGameDir: (path: string) =>
    safeInvoke<{ path: string; realm: string; cn_version?: string | null }>(
      'classify_game_dir',
      { path },
      () => {
        const low = path.toLowerCase();
        const isCn = low.includes('wegame') || low.includes('rail_apps') || low.includes('降临');
        return { path, realm: isCn ? 'cn' : path.trim() ? 'global' : 'unknown', cn_version: isCn ? '1.0.0.48' : null };
      },
    ),

  detectGameInstallations: () =>
    safeInvoke<GameInstallation[]>('detect_game_installations', undefined, () => [
      {
        path: 'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2',
        realm: 'global',
        client_txt: 'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2\\logs\\Client.txt',
        cn_version: null,
        has_bundles2: true,
        launcher: 'Steam',
      },
      {
        path: 'E:\\WeGameApps\\rail_apps\\流放之路：降临',
        realm: 'cn',
        client_txt: 'E:\\WeGameApps\\rail_apps\\流放之路：降临\\logs\\Client_CN.txt',
        cn_version: '1.0.0.48',
        has_bundles2: true,
        launcher: 'WeGame',
      },
    ]),

  detectClientLogs: (preferRealm?: string) =>
    safeInvoke<string[]>('detect_client_logs', { preferRealm }, () => [
      'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2\\logs\\Client.txt',
    ]),

  checkPoe2Running: (targetDir?: string) =>
    safeInvoke<ProcessGuardStatus>('check_poe2_running', { targetDir }, () => ({
      running: false,
      matched_processes: [],
      target_dir: targetDir || null,
    })),

  getLogSnapshot: () =>
    safeInvoke<LogSnapshot>('get_log_snapshot', undefined, () => ({
      watching: true,
      path: 'D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2\\logs\\Client.txt',
      detected_paths: [],
      current_zone: '奥瑞亚广场 (T15·Lv.79)',
      in_map: true,
      active_run: {
        zone: '奥瑞亚广场 (T15·Lv.79)',
        zone_cn: '奥瑞亚广场',
        tier: 15,
        start_time: '20:42:10',
        start_ts: Date.now() / 1000 - 112,
        elapsed_sec: 112,
        deaths: 0,
      },
      run_count: 14,
      avg_sec: 168,
      fast_sec: 118,
      maps_per_hour: 18.4,
      hideout_sec: 410,
      hideout_pct: 15,
      total_deaths: 1,
      detected_character: 'ExileV3',
      trade_whisper_count: 4,
      div_per_hour: 6.85,
      net_div: 4.32,
      recent_runs: [
        { zone: '奥瑞亚广场 (T15·Lv.79)', zone_cn: '奥瑞亚广场', tier: 15, start_time: '20:36:12', duration_sec: 145, portals: 1, deaths: 0, whispers: 1, area_level: 79 },
        { zone: '圣洁大堂 (T16·Lv.80)', zone_cn: '圣洁大堂', tier: 16, start_time: '20:32:40', duration_sec: 182, portals: 1, deaths: 0, whispers: 0, area_level: 80 },
        { zone: '猩红神庙 (T15·Lv.79)', zone_cn: '猩红神庙', tier: 15, start_time: '20:28:15', duration_sec: 162, portals: 2, deaths: 1, whispers: 2, area_level: 79 },
      ],
      recent_whispers: [
        { id: 'w1', time: '20:41:08', ts: Date.now() / 1000 - 90, sender: 'TraderNova', message: 'Hi, I would like to buy your Omen of Whittling listed for 5 divine', is_trade: true, direction: 'sell', item: 'Omen of Whittling', price_amount: 5, price_currency: 'divine' },
      ],
    })),

  setClientTxtPath: (path: string) => safeInvoke<LogSnapshot>('set_client_txt_path', { path }),

  // ---- Auth, Cloud Vault, Community, Wishes & 1-Click POESESSID ----
  authLogin: (username: string, password: string) =>
    safeInvoke<any>('auth_login', { username, password }, () => ({
      ok: true,
      message: `欢迎回来，${username}！`,
      account: {
        authenticated: true,
        logged_in: true,
        checked: true,
        user: { username, tier: 'Lab Member' },
        quota: { text_remaining: 48, text_limit: 50, vision_remaining: 18, vision_limit: 20 },
        bonus_text_quota: 10,
        bonus_vision_quota: 5,
        badges: [],
        equipped_badge: '',
        equipped_badge_label: '',
      },
    })),

  authRefreshMe: () =>
    safeInvoke<AuthState>('auth_refresh_me', undefined, () => ({
      authenticated: Boolean(mockConfig.auth_username),
      logged_in: Boolean(mockConfig.auth_username),
      checked: true,
      user: mockConfig.auth_username ? { username: mockConfig.auth_username } : null,
      quota: { text_remaining: 30, text_limit: 30, vision_remaining: 10, vision_limit: 10 },
      bonus_text_quota: 0,
      bonus_vision_quota: 0,
      badges: [],
      equipped_badge: '',
      equipped_badge_label: '',
    })),

  authGetCached: () =>
    safeInvoke<AuthState>('auth_get_cached', undefined, () => ({
      authenticated: Boolean(mockConfig.auth_username),
      logged_in: Boolean(mockConfig.auth_username),
      checked: true,
      user: mockConfig.auth_username ? { username: mockConfig.auth_username } : null,
      quota: { text_remaining: 30, text_limit: 30, vision_remaining: 10, vision_limit: 10 },
      bonus_text_quota: 0,
      bonus_vision_quota: 0,
      badges: [],
      equipped_badge: '',
      equipped_badge_label: '',
    })),

  authLogout: () =>
    safeInvoke<any>('auth_logout', undefined, () => {
      mockConfig.auth_token = '';
      mockConfig.auth_username = '';
      return { ok: true, message: '已安全退出账号' };
    }),

  cloudVaultPull: () =>
    safeInvoke<any>('cloud_vault_pull', undefined, () => ({
      ok: true,
      synced_at: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
      message: '已从云端拉取最新配置（本地 POESESSID 绝不上传）',
    })),

  cloudVaultPush: (extra?: Record<string, any>) =>
    safeInvoke<any>('cloud_vault_push', { extra }, () => ({
      ok: true,
      synced_at: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
      message: '已将配置安全备份至云端！',
    })),

  communityListShares: (params?: {
    category?: string;
    realm?: string;
    sort?: string;
    q?: string;
    page?: number;
    limit?: number;
  }) =>
    safeInvoke<any>('community_list_shares', params || {}, () => ({
      ok: true,
      items: [
        { share_code: 'FLT-8201', title: '1.0 极速清屏 5E 过滤 + 星岚甜妹语音', category: 'filter', realm: 'global', author: 'ExileCraft', summary: '适合电箭/闪电矛 T15-T16 满油速刷，保留 iLvl 82 顶级底材与预兆。', likes: 342, imports: 1290, created_at: '2026-12-22', tags: ['过滤', '速刷', 'iLvl82'] },
        { share_code: 'PRC-3094', title: '腾讯国服瓦尔克拉斯实时校准物价表', category: 'cn_price', realm: 'cn', author: '国服搬砖团', summary: '按国服最新 1D=210E 汇率及预兆/碑牌实际成交价校准，零改名查价友好。', likes: 218, imports: 984, created_at: '2026-12-23', tags: ['国服物价', '碑牌'] },
        { share_code: 'PCH-1140', title: '终局全能补丁：8碑牌独立 + 词缀仅染数值', category: 'patch', realm: 'global', author: 'WraeclastLab', summary: '无冲突查价友好配置，开启全部 9 项终局 QOL 提示与图标翻新。', likes: 164, imports: 615, created_at: '2026-12-21', tags: ['补丁配置', '零冲突'] },
        { share_code: 'RGX-7742', title: 'T15-T16 高收益引路石反伤/减抗避雷正则', category: 'regex', realm: 'all', author: 'MapRunner', summary: '一键过滤减最大抗、禁回血、禁偷取，高亮高稀有度+怪群词缀。', likes: 289, imports: 1503, created_at: '2026-12-20', tags: ['正则', '引路石'] },
      ],
    })),

  communityGetShare: (shareCode: string) =>
    safeInvoke<any>('community_get_share', { shareCode }, () => ({ ok: true, share_code: shareCode })),

  communityPublishShare: (payload: Record<string, any>) =>
    safeInvoke<any>('community_publish_share', { payload }, () => ({
      ok: true,
      share_code: 'LAB-' + Math.floor(1000 + Math.random() * 9000),
      message: '已成功发布到社区共建广场！',
    })),

  communityShareAction: (shareCode: string, action: 'like' | 'import' | 'report', body?: any) =>
    safeInvoke<any>('community_share_action', { shareCode, action, body }, () => ({
      ok: true,
      message: action === 'like' ? '点赞成功' : action === 'import' ? '已成功导入方案到本地！' : '已反馈',
    })),

  wishesSubmit: (payload: Record<string, any>) =>
    safeInvoke<any>('wishes_submit', { payload }, () => ({ ok: true, message: '许愿提案已提交！' })),

  wishesVote: (wishId: number) =>
    safeInvoke<any>('wishes_vote', { wishId }, () => ({ ok: true, message: '已为该提案 +1 助力！' })),

  checkDesktopManifest: (force = true) =>
    safeInvoke<any>('check_desktop_manifest', { force }, () => ({
      ok: true,
      current_version: '3.0.4',
      latest_version: '3.0.4',
      has_update: false,
      manifest: null,
      error: null,
    })),

  downloadAndInstallUpdate: () =>
    safeInvoke<any>('download_and_install_update', undefined, () => ({
      ok: true,
      version: '3.0.4',
      message: '已启动自动升级程序！',
    })),

  openPoesessidLoginWindow: (realm: Realm) =>
    safeInvoke<any>('open_poesessid_login_window', { realm }, () => {
      setTimeout(() => {
        if (realm === 'cn') mockConfig.cn_poesessid = 'cn_demo_poesessid_9a8f7c6b5e4d3c2a1b';
        else mockConfig.global_poesessid = 'gl_demo_poesessid_1f2e3d4c5b6a7988';
        emitMockEvent('poesessid-captured', {
          realm,
          masked: 'poes****88a1',
          valid: true,
          leagues_count: 4,
          message: '验证通过（检测到 4 个官方赛区）',
        });
      }, 1500);
      return { ok: true, realm, message: '已打开官方登录窗口' };
    }),

  cancelPoesessidLogin: () =>
    safeInvoke<boolean>('cancel_poesessid_login', undefined, () => {
      emitMockEvent('poesessid-login-cancelled', { cancelled: true });
      return true;
    }),

  verifyAndSavePoesessid: (realm: Realm, cookieValue: string) =>
    safeInvoke<any>('verify_and_save_poesessid', { realm, cookieValue }, () => {
      const ok = cookieValue.trim().length >= 16;
      if (ok) {
        if (realm === 'cn') mockConfig.cn_poesessid = cookieValue.trim();
        else mockConfig.global_poesessid = cookieValue.trim();
      }
      return {
        ok,
        realm,
        leagues_count: ok ? 4 : 0,
        masked: ok ? `${cookieValue.slice(0, 4)}****${cookieValue.slice(-4)}` : '',
        message: ok ? '验证通过（已安全保存至本地）' : 'POESESSID 格式过短，请检查后重试',
      };
    }),

  // ---- Hotkeys & 6 Native Overlays ----
  getHotkeyStats: () =>
    safeInvoke<any>('get_hotkey_stats', undefined, () => ({
      ok: true,
      dll_loaded: true,
      dll_path: 'resources/poe2lab_hotkey.dll',
      stats: { hook_alive: 1, enabled: 1, game_only: 1, reanchor_count: 0, intercepted_count: 42 },
    })),

  reloadHotkeys: () => safeInvoke<any>('reload_hotkeys', undefined, () => ({ ok: true, registered_count: 16 })),
  reanchorHotkeyHook: () => safeInvoke<boolean>('reanchor_hotkey_hook', undefined, () => true),

  showOverlayWindow: (label: OverlayLabel, focus = false) =>
    safeInvoke<any>('show_overlay_window', { label, focus }, () => ({ ok: true, label, visible: true })),

  hideOverlayWindow: (label: OverlayLabel) =>
    safeInvoke<any>('hide_overlay_window', { label }, () => ({ ok: true, label, visible: false })),

  toggleOverlayWindow: (label: OverlayLabel) =>
    safeInvoke<any>('toggle_overlay_window', { label }, () => ({ ok: true, label })),

  setOverlayClickThrough: (label: OverlayLabel, clickThrough: boolean, opacity?: number) =>
    safeInvoke<any>('set_overlay_click_through', { label, clickThrough, opacity }, () => ({
      ok: true,
      label,
      click_through: clickThrough,
      opacity,
    })),

  positionOverlayWindow: (params: {
    label: OverlayLabel;
    x: number;
    y: number;
    width?: number;
    height?: number;
    opacity?: number;
    clickThrough?: boolean;
  }) => safeInvoke<any>('position_overlay_window', params, () => ({ ok: true, ...params })),

  syncTickerOverlay: () => safeInvoke<any>('sync_ticker_overlay', undefined, () => ({ ok: true })),

  getLastPriceCheck: () =>
    safeInvoke<{ raw_text: string; cursor_x: number; cursor_y: number; source: string } | null>(
      'get_last_price_check',
      undefined,
      () => null,
    ),

  sendGameCommand: (command: string) =>
    safeInvoke<any>('send_game_command', { command }, () => ({
      ok: true,
      message: `已向游戏发送官方指令：${command}`,
    })),

  // ---- Market & Trade2 ----
  getMarketSnapshot: (realm?: string) =>
    safeInvoke<MarketUpdatedPayload>('get_market_snapshot', { realm }, () => buildMockMarket(realm)),

  syncMarketNow: (manual = true) =>
    safeInvoke<any>('sync_market_now', { manual }, () => {
      const snap = buildMockMarket();
      emitMockEvent('market-updated', snap);
      return { ok: true, snapshot: snap };
    }),

  getTabletPrices: () => safeInvoke<any>('get_tablet_prices', undefined, () => ({ ok: true, tablets: {} })),

  updateCustomPrice: (realm: Realm, key: string, entry: CustomPriceItemEntry | null) =>
    safeInvoke<MarketUpdatedPayload>('update_custom_price', { realm, key, entry }, () => {
      const cp = mockConfig.price_patch_options.custom_prices[realm];
      if (entry) cp.items[key] = entry;
      else delete cp.items[key];
      const snap = buildMockMarket(realm);
      emitMockEvent('market-updated', snap);
      return snap;
    }),

  updateCustomPricesConfig: (realm: Realm, config: RealmCustomPrices) =>
    safeInvoke<MarketUpdatedPayload>('update_custom_prices_config', { realm, config }, () => {
      mockConfig.price_patch_options.custom_prices[realm] = config;
      const snap = buildMockMarket(realm);
      emitMockEvent('market-updated', snap);
      return snap;
    }),

  parseClipboardItem: (rawText: string) =>
    safeInvoke<ParsedClipboardItem>('parse_clipboard_item', { rawText }, () => ({
      ok: true,
      raw_cleaned: rawText,
      item_class: 'Bows',
      rarity: '稀有',
      name: '暴风尖刺',
      base_type: '双弦弓',
      trade2_category: 'weapon.bow',
      is_cn: true,
      ilvl: 82,
      quality: 20,
      stack_size: 1,
      stack_max: 1,
      sockets: 2,
      corrupted: false,
      unidentified: false,
      gem_level: 0,
      area_level: 0,
      local_stats: { pdps: 382, edps: 145, cdps: 0, total_dps: 527, aps: 1.54, reload_time: 0, crit: 7.8, armour: 0, evasion: 0, energy_shield: 0, block: 0, spirit: 0 },
      waystone_tier: 0,
      waystone_stats: { iir: 0, packsize: 0, rare_monsters: 0, drop_chance: 0, magic_monsters: 0, revives: null },
      tablet_uses: 0,
      implicits: [{ raw: '弓类攻击额外发射 1 支箭矢', clean: '弓类攻击额外发射 1 支箭矢', kind: 'implicit', value_grade: 'S' }],
      explicits: [
        { raw: '物理伤害提高 176%', clean: '物理伤害提高 176%', kind: 'explicit', affix: 'prefix', tier: 1, roll_val: 176, value_grade: 'S', stat_id: 'explicit.stat_1509134228' },
        { raw: '所有投射物技能等级 +4', clean: '所有投射物技能等级 +4', kind: 'explicit', affix: 'suffix', tier: 1, roll_val: 4, value_grade: 'S', stat_id: 'explicit.stat_2422708892' },
        { raw: '攻击速度提高 24%', clean: '攻击速度提高 24%', kind: 'explicit', affix: 'suffix', tier: 2, roll_val: 24, value_grade: 'A', stat_id: 'explicit.stat_210067635' },
        { raw: '暴击率提高 32%', clean: '暴击率提高 32%', kind: 'explicit', affix: 'suffix', tier: 2, roll_val: 32, value_grade: 'A', stat_id: 'explicit.stat_587431675' },
      ],
      fractured: [],
      enchants: [],
      affinities: [],
    })),

  marketSuggestItems: (query: string, limit = 18, categoryGroup = '') =>
    safeInvoke<any[]>('market_suggest_items', { query, limit, categoryGroup }, () =>
      MOCK_MARKET_ITEMS.filter(
        (i) => i.name_cn.includes(query) || i.name_en.toLowerCase().includes(query.toLowerCase()),
      )
        .slice(0, limit)
        .map((i) => ({ name: i.name_en, name_cn: i.name_cn, type: i.name_en, category: i.category })),
    ),

  marketSuggestStats: (query: string, limit = 24, statType = '') =>
    safeInvoke<any[]>('market_suggest_stats', { query, limit, statType }, () => {
      const sample = [
        { id: 'explicit.stat_2250533757', text: '#% 移动速度提高', en: '#% increased Movement Speed', type: 'explicit' },
        { id: 'explicit.stat_3299347043', text: '+# 最大生命', en: '+# to maximum Life', type: 'explicit' },
        { id: 'explicit.stat_2422708892', text: '所有投射物技能等级 +#', en: '+# to Level of all Projectile Skills', type: 'explicit' },
        { id: 'explicit.stat_1509134228', text: '物理伤害提高 #%', en: '#% increased Physical Damage', type: 'explicit' },
        { id: 'pseudo.pseudo_total_elemental_resistance', text: '总元素抗性 +#%', en: '+#% total Elemental Resistance', type: 'pseudo' },
        { id: 'explicit.stat_3981240776', text: '+# 精魂', en: '+# to Spirit', type: 'explicit' },
        { id: 'explicit.stat_587431675', text: '暴击率提高 #%', en: '#% increased Critical Hit Chance', type: 'explicit' },
      ];
      return sample.filter((s) => !query || s.text.includes(query) || s.en.toLowerCase().includes(query.toLowerCase())).slice(0, limit);
    }),

  executeMarketSearch: (params: Record<string, any>) =>
    safeInvoke<TradeSearchResult>('execute_market_search', { params }, () => ({
      ok: true,
      realm: params.realm || mockConfig.realm,
      league: mockConfig.global_league,
      query_id: 'demo_q_9021',
      portal_url: 'https://www.pathofexile.com/trade2',
      total: 42,
      via_relay: false,
      d2e: 186,
      d2c: 62,
      listings: [
        { id: 'l0', account: 'LowballBot', price_amount: 45, price_currency: 'exalted', exalted_eq: 45, divine_eq: 0.24, indexed: '4小时前', is_instant: false, suspect: true, suspect_reason: '显著低于中位价（疑似压价）', item_name_cn: '暴风尖刺', item_type_cn: '双弦弓', item_name_en: 'Gale Needle', item_type_en: 'Dualstring Bow', whisper: '@LowballBot Hi, I would like to buy your Dualstring Bow for 45 exalted' },
        { id: 'l1', account: 'WraeclastSmith', price_amount: 2.0, price_currency: 'divine', exalted_eq: 372, divine_eq: 2.0, indexed: '12分钟前', is_instant: true, suspect: false, suspect_reason: '', item_name_cn: '疾风长弓', item_type_cn: '双弦弓', item_name_en: 'Windbow', item_type_en: 'Dualstring Bow', whisper: '@WraeclastSmith Hi, I would like to buy your Dualstring Bow for 2 divine' },
        { id: 'l2', account: 'ArrowCraft', price_amount: 2.5, price_currency: 'divine', exalted_eq: 465, divine_eq: 2.5, indexed: '28分钟前', is_instant: true, suspect: false, suspect_reason: '', item_name_cn: '裂空短弓', item_type_cn: '双弦弓', item_name_en: 'Skyrender', item_type_en: 'Dualstring Bow', whisper: '@ArrowCraft Hi, I would like to buy your Dualstring Bow for 2.5 divine' },
        { id: 'l3', account: 'AtlasHunter', price_amount: 3.0, price_currency: 'divine', exalted_eq: 558, divine_eq: 3.0, indexed: '1小时前', is_instant: false, suspect: false, suspect_reason: '', item_name_cn: '天穹狙击', item_type_cn: '双弦弓', item_name_en: 'Apex Bow', item_type_en: 'Dualstring Bow', whisper: '@AtlasHunter Hi, I would like to buy your Dualstring Bow for 3 divine' },
      ],
      summary: {
        sample_count: 10,
        clean_count: 9,
        suspect_count: 1,
        fair_min_ex: 372,
        fair_median_ex: 465,
        fair_max_ex: 620,
        sell_fast: '2.0 D',
        sell_normal: '2.5 D',
        sell_patient: '3.2 D',
        histogram: [
          { label: '1.8D', count: 1, min_ex: 330, max_ex: 380 },
          { label: '2.2D', count: 3, min_ex: 380, max_ex: 440 },
          { label: '2.6D', count: 4, min_ex: 440, max_ex: 510 },
          { label: '3.1D', count: 2, min_ex: 510, max_ex: 590 },
          { label: '3.8D', count: 1, min_ex: 590, max_ex: 700 },
        ],
      },
    })),

  // ---- Loot Filter & 5 Female Voices ----
  filterGetMetadata: () =>
    safeInvoke<any>('filter_get_metadata', undefined, () => ({
      presets: FILTER_PRESETS_DEFAULT,
      themes: FILTER_THEMES_DEFAULT,
      voice_packs: VOICE_PACKS_DEFAULT,
      icon_shapes: [...OFFICIAL_ICON_SHAPES],
      effect_colors: [...OFFICIAL_EFFECT_COLORS],
    })),

  filterCompilePreview: (request: {
    preset: FilterPresetId;
    appearance: FilterAppearanceConfig;
    rates?: { divine_to_exalted: number; divine_to_chaos: number };
    custom_rules?: any[];
  }) =>
    safeInvoke<any>('filter_compile_preview', { request }, () => ({
      preset: request.preset,
      theme: request.appearance.theme,
      rule_count: 68,
      dynamic_cutoff_exalted: request.preset === 'uber_divine_10e' ? 10 : request.preset === 'endgame_mf_5e' ? 5 : 2,
      required_voice_files: ['poe2lab_divine.mp3', 'poe2lab_mirror.mp3'],
      filter_text: `# PoE2 Lab v3.0 Official Filter (${request.preset} / ${request.appearance.theme})\nShow # T0 Mirror & Divine\n    Class "Currency"\n    BaseType "Mirror of Kalandra" "Divine Orb" "Hinekora's Lock"\n    SetFontSize 45\n    MinimapIcon 0 Red Star\n    PlayEffect Red\n    CustomAlertSoundOptional "poe2lab_divine.mp3" ${request.appearance.sound_volume}\n`,
    })),

  filterInstallToGame: (params: {
    request: any;
    filename: string;
    installVoicePack: boolean;
    volumeBoostDb?: number;
  }) =>
    safeInvoke<any>('filter_install_to_game', params, () => ({
      ok: true,
      installed_path: `%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\${params.filename}`,
      voice_files_copied: params.installVoicePack ? 112 : 0,
      message: `已成功安装过滤「${params.filename}」${params.installVoicePack ? '并部署 112 条原创女声音效！' : '！'}`,
    })),

  filterImportExternal: (filePath: string, options: Record<string, any>) =>
    safeInvoke<any>('filter_import_external', { filePath, options }, () => ({
      ok: true,
      source_path: filePath,
      rule_count: 142,
      upgraded_count: 18,
      stripped_attribution: true,
      filter_text: '# Imported & Cleaned by PoE2 Lab v3.0\nShow # Currency - Divine\n    Class "Currency"\n    BaseType "Divine Orb"\n    SetFontSize 45\n',
      groups: [
        { name: '通货与高阶通货', rule_count: 24, enabled: true, rules: [{ index: 0, action: 'Show', comment: 'T0 魔镜 / 神圣石', enabled: true }, { index: 1, action: 'Show', comment: 'T1 破溃 / 完美工匠 / 剥离', enabled: true }] },
        { name: '先驱石板与引路石', rule_count: 31, enabled: true, rules: [{ index: 2, action: 'Show', comment: 'T15-T16 八词引路石', enabled: true }, { index: 3, action: 'Show', comment: '裂隙 / 祭祀 / 霸主石板', enabled: true }] },
        { name: '赛季新底材与做装白胚', rule_count: 42, enabled: true, rules: [{ index: 4, action: 'Show', comment: 'Sanguar Oil / 锻印 / iLvl 82 底材', enabled: true }] },
        { name: '常规屏蔽规则', rule_count: 45, enabled: true, rules: [{ index: 5, action: 'Hide', comment: '隐藏低阶白蓝散件', enabled: true }] },
      ],
    })),

  filterSaveImported: (filterText: string, filename: string, voicePackId?: string) =>
    safeInvoke<any>('filter_save_imported', { filterText, filename, voicePackId }, () => ({
      ok: true,
      message: `已保存定制过滤「${filename}」至游戏过滤目录！`,
    })),

  filterLintText: (filterText: string) =>
    safeInvoke<any>('filter_lint_text', { filterText }, () => ({
      valid: true,
      error_count: 0,
      warning_count: 0,
      rule_count: Math.max(1, (filterText.match(/^(Show|Hide|Minimal)/gm) || []).length),
      diagnostics: [],
    })),

  filterSimulateDrop: (filterText: string, item: Record<string, any>) =>
    safeInvoke<any>('filter_simulate_drop', { filterText, item }, () => ({
      matched: true,
      action: 'Show',
      rule_index: 0,
      rule_comment: 'T0/T1 高价值掉落规则',
      font_size: 42,
      sound: 'poe2lab_divine.mp3',
      minimap_icon: '0 Yellow Diamond',
      beam: 'Yellow Permanent',
    })),

  filterAuditionVoiceCue: async (packId: string, cueId = 'poe2lab_divine') => {
    const res = await safeInvoke<any>('filter_audition_voice_cue', { packId, cueId }, () => {
      try {
        const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        const freqMap: Record<string, number> = {
          xinglan_sweet: 660,
          feiyue_mature: 440,
          shuangyu_anchor: 520,
          nuomi_cute: 740,
          beibei_dongbei: 580,
        };
        osc.type = 'triangle';
        osc.frequency.value = freqMap[packId] || 560;
        gain.gain.setValueAtTime(0.08, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + 0.36);
      } catch {
        // Ignore audio context autoplay restrictions in headless preview
      }
      return { ok: true, pack_id: packId, cue_id: cueId };
    });
    if (res?.data_url && typeof Audio !== 'undefined') {
      try {
        if (activeAuditionAudio) {
          activeAuditionAudio.pause();
          activeAuditionAudio.currentTime = 0;
        }
        activeAuditionAudio = new Audio(res.data_url);
        activeAuditionAudio.volume = 0.85;
        await activeAuditionAudio.play();
      } catch {
        // Autoplay restriction fallback
      }
    }
    return res;
  },

  filterDetectCnEnv: () =>
    safeInvoke<any>('filter_detect_cn_env', undefined, () => ({
      wegame_trap_detected: false,
      trapped_files: [],
      active_filter_dir: '%USERPROFILE%\\Documents\\My Games\\Path of Exile 2',
    })),

  filterMigrateWeGameTrap: () =>
    safeInvoke<any>('filter_migrate_wegame_trap', undefined, () => ({
      ok: true,
      migrated_count: 0,
      message: '已检查并迁移 WeGameFilters 目录下的过滤文件至正确位置！',
    })),

  // ---- Font, INI & VFX ----
  fontListOptions: async () => {
    const raw = await safeInvoke<any>('font_list_options', undefined, () => ({
      presets: [
        { id: 'chill_round_m', name: '寒蝉全圆体 (内置 SIL OFL 开源)', description: '圆润清晰、高辨识度，无版权风险，推荐首选' },
        { id: 'default', name: '游戏原生字体', description: '保持客户端默认字体，仅调整 UI 缩放比例' },
        { id: 'cn_serif', name: '国服筑紫风格字体', description: '经典东方暗黑衬线质感，适合剧情与装备品鉴' },
      ],
      system_fonts: [
        { display_name: 'Microsoft YaHei UI (微软雅黑)', file_path: 'C:\\Windows\\Fonts\\msyh.ttc', extension: 'ttc', size_bytes: 18400000 },
        { display_name: 'SimHei (黑体)', file_path: 'C:\\Windows\\Fonts\\simhei.ttf', extension: 'ttf', size_bytes: 9750000 },
        { display_name: 'HarmonyOS Sans SC', file_path: 'C:\\Windows\\Fonts\\HarmonyOS_Sans_SC_Regular.ttf', extension: 'ttf', size_bytes: 11200000 },
      ],
    }));
    const mergedPresets = Array.isArray(raw?.presets)
      ? raw.presets
      : [...(raw?.ofl_presets || []), ...(raw?.builtin_presets || [])];
    return {
      presets: mergedPresets,
      system_fonts: (raw?.system_fonts || []) as SystemFontEntry[],
    };
  },

  fontInspectFile: async (path: string) => {
    const raw = await safeInvoke<any>('font_inspect_file', { path }, () => ({
      family_name_en: 'ChillRoundM',
      family_name_zh: '寒蝉全圆体',
      sfnt_flavor: 'TrueType',
      num_tables: 14,
      num_glyphs: 28412,
      units_per_em: 1000,
      win_height_ratio: 1.18,
      cjk_glyph_count: 21048,
      total_mapped_codepoints: 27820,
      oversized_chat_icon_warning: false,
      warning_message: null,
      recommended_item_popup_line_spacing: 0,
      recommended_size_compensation: 1.0,
    }));
    return (raw?.metrics ?? raw) as FontMetricsInfo;
  },

  iniGetStatus: () =>
    safeInvoke<any>('ini_get_status', undefined, () => ({
      detected_paths: ['%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini'],
      has_backup: true,
    })),

  iniApplyPerf: (config: Poe2IniPerfConfig) =>
    safeInvoke<any>('ini_apply_perf', { config }, () => ({
      ok: true,
      keys_updated: 13,
      message: `已应用 PoE2 1.0 真键名稳帧方案（${config.preset}），并自动备份原配置！`,
    })),

  iniRestoreBackup: (iniPath?: string) =>
    safeInvoke<any>('ini_restore_backup', { iniPath }, () => ({
      ok: true,
      message: '已无损还原原始 INI 配置文件！',
    })),

  vfxGetPresets: async () => {
    const raw = await safeInvoke<any>('vfx_get_presets', undefined, () => VFX_BD_PRESETS_DEFAULT);
    return (Array.isArray(raw) ? raw : raw?.bd_presets || VFX_BD_PRESETS_DEFAULT) as VfxBdSkillPreset[];
  },

  vfxApplyPatch: (gameDir: string, config: Record<string, any>) =>
    safeInvoke<any>('vfx_apply_patch', { gameDir, config }, () => ({
      ok: true,
      processed_ao: 36,
      processed_pet: 124,
      processed_env: 18,
      message: '已完成技能特效安全精简（严格跳过 Shaders 与迷雾核心）！',
    })),

  vfxRestoreOnly: (gameDir: string) =>
    safeInvoke<any>('vfx_restore_only', { gameDir }, () => ({
      ok: true,
      message: '已独立卸载技能特效精简层，汉化与物价补丁保持完整！',
    })),

  // ---- Client Patches ----
  patchInspectGame: (gameDir: string) =>
    safeInvoke<any>('patch_inspect_game', { gameDir }, () => ({
      ok: true,
      game_dir: gameDir,
      has_bundles2: true,
      patched: true,
      backup_ready: true,
      realm: gameDir.toLowerCase().includes('wegame') ? 'cn' : 'global',
      message: '客户端结构健康，备份完好，可安全安装或 2 秒极速更新物价。',
    })),

  patchGetPresets: () =>
    safeInvoke<any>('patch_get_presets', undefined, () => [
      { id: 'standard_full', name: '标准全能版（汉化 + 物价 + 玩法增强）', desc: '国际服一步到位首选：全套简体汉化、5档真彩色物价、8碑牌独立底材、9大终局QOL与图标翻新。' },
      { id: 'zh_only', name: '纯净汉化版（零改名）', desc: '仅安装干净的简体中文界面与翻译，不改动任何物品名与词缀提示。' },
      { id: 'cn_zero_rename_v3', name: '国服零改名查价版', desc: '专为腾讯国服设计：不修改装备原名，Ctrl+D 查价 100% 精准，完整保留图标标价、8碑牌与仅染数值词缀！' },
    ]),

  patchApplyBundle: (gameDir: string, preset: string, options: Record<string, any>) =>
    safeInvoke<any>('patch_apply_bundle', { gameDir, preset, options }, async () => {
      for (const step of [
        { stage: 'inspect', percent: 18, message: '体检客户端目录与备份状态...' },
        { stage: 'extract', percent: 45, message: '解包核心数据表与词缀描述文件...' },
        { stage: 'build', percent: 76, message: '编译 5 档真彩色物价、8 碑牌隔离与程序化 DDS 图标...' },
        { stage: 'apply', percent: 100, message: '原子写入完成，重启游戏即可生效！' },
      ]) {
        emitMockEvent('patch-progress', step);
        await new Promise((r) => setTimeout(r, 180));
      }
      return { ok: true, message: '客户端补丁一键安装完成！' };
    }),

  patchSyncPricesOnly: (gameDir: string) =>
    safeInvoke<any>('patch_sync_prices_only', { gameDir }, async () => {
      emitMockEvent('patch-progress', { stage: 'sync_prices', percent: 50, message: '正在极速刷新最新物价标签...' });
      await new Promise((r) => setTimeout(r, 240));
      emitMockEvent('patch-progress', { stage: 'sync_prices', percent: 100, message: '2 秒极速市价刷新完成！' });
      return { ok: true, message: '客户端市价数据已刷新至最新！' };
    }),

  patchRestoreGame: (gameDir: string, logicalOnly = false) =>
    safeInvoke<any>('patch_restore_game', { gameDir, logicalOnly }, () => ({
      ok: true,
      message: '已无损还原至官方原版客户端状态！',
    })),

  patchResetGameLanguage: () =>
    safeInvoke<any>('patch_reset_game_language', undefined, () => ({
      ok: true,
      message: '已将游戏配置文件语言重置为 English，可彻底解决语言报错无法启动问题！',
    })),

  patchListBackups: async () => {
    const raw = await safeInvoke<any>('patch_list_backups', undefined, () => [
      { name: 'backup_2026-12-22_pre_patch', path: '.poe2lab_price_backup\\backup_2026-12-22_pre_patch', size_bytes: 18640000, file_count: 14 },
    ]);
    return (Array.isArray(raw) ? raw : raw?.backups || []) as PatchBackupEntry[];
  },

  patchDeleteBackup: (name: string) =>
    safeInvoke<boolean>('patch_delete_backup', { name }, () => true),

  // ---- Expedition Advisor ----
  expeditionGetCatalogs: () =>
    safeInvoke<{ remnants: any[]; runes: ExpeditionRuneDef[] }>('expedition_get_catalogs', undefined, () => ({
      remnants: [],
      runes: EXPEDITION_33_RUNES,
    })),

  expeditionAnalyzeBoard: (request: Record<string, any>, showOverlay = true) =>
    safeInvoke<ExpeditionBoardPlan>('expedition_analyze_board', { request, showOverlay }, () => {
      const plan: ExpeditionBoardPlan = {
        decisions: [
          { card_id: 'R1', x: 220, y: 180, w: 190, h: 90, status: 'RECOMMENDED', rank: 1, cumulative_score: 224.4, matched_loot_mods: ['符文怪物数量翻倍', '挖掘宝箱掉落物品数量提高'], matched_danger_mods: [], badge_text: '#1 ★ 优先爆破 (224分)', tactical_reason: '双高倍乘区叠加，首炸可放大后续全部箱子与符文怪！' },
          { card_id: 'R2', x: 520, y: 240, w: 190, h: 90, status: 'RECOMMENDED', rank: 2, cumulative_score: 148.0, matched_loot_mods: ['先祖秘藏日志几率提高', '怪物掉落物品数量提高'], matched_danger_mods: [], badge_text: '#2 ★ 优先爆破 (148分)', tactical_reason: '第二爆吃满日志掉落与全局数量乘区。' },
          { card_id: 'R3', x: 810, y: 200, w: 190, h: 90, status: 'FORBIDDEN', rank: null, cumulative_score: -999, matched_loot_mods: ['额外掉落通货'], matched_danger_mods: ['怪物免疫闪电伤害'], badge_text: '⛔ 避雷: 怪物免疫闪电伤害', tactical_reason: '命中当前 BD 禁忌标签，严禁纳入爆破圈！' },
        ],
        safe_detonation_order: ['R1', 'R2'],
        forbidden_card_ids: ['R3'],
        placement_summary: '建议爆破链顺序：#1 R1 → #2 R2（共避雷 1 个禁炸遗物）；前 2 枚炸药优先吃满高倍乘区！',
      };
      emitMockEvent('expedition-result', plan);
      return plan;
    }),

  expeditionOptimizeRunes: (request: {
    runes: string[];
    logbook_dig_sites?: number | null;
    island_id?: string | null;
  }) =>
    safeInvoke<RuneAdvisorReport>('expedition_optimize_runes', { request }, () => {
      const set = new Set(request.runes);
      const resolved = EXPEDITION_33_RUNES.filter((r) => set.has(r.key) || set.has(r.zh));
      const synergy_combos: RuneAdvisorReport['synergy_combos'] = [];
      const lethal_traps: RuneAdvisorReport['lethal_traps'] = [];
      const hasCore = ['time', 'bond', 'rebirth', 'death'].some((k) => set.has(k));
      if (set.has('power') && set.has('opulent') && hasCore) {
        synergy_combos.push({
          combo_name: 'S级满油爆装神组合（强化 + 掉宝 + 核心倍增）',
          grade: 'S',
          matched_runes: ['强化', '掉宝', ...resolved.filter((r) => ['time', 'bond', 'rebirth', 'death'].includes(r.key)).map((r) => r.zh)],
          advice: '顶级掉宝黄金组合！优先点亮「强化」放首爆位，再连「掉宝」与核心倍增符文！',
        });
      } else if (set.has('power') && (set.has('opulent') || hasCore)) {
        synergy_combos.push({
          combo_name: 'A级高收益增幅组合（强化联动）',
          grade: 'A',
          matched_runes: resolved.filter((r) => ['power', 'opulent', 'time', 'bond', 'rebirth', 'death'].includes(r.key)).map((r) => r.zh),
          advice: '「强化」已联动核心掉宝符文，建议优先连锁点亮！',
        });
      }
      if (set.has('celestial') && (set.has('momentum') || set.has('cyclonic'))) {
        lethal_traps.push({
          combo_name: '☠ 致命连环猝死陷阱（死爆 + 加速/破防）',
          grade: 'LETHAL_TRAP',
          matched_runes: ['死爆', set.has('momentum') ? '加速' : '破防'],
          advice: '极易瞬秒满防角色！务必拆开或放弃其中至少 1–2 枚！',
        });
      }
      if (set.has('bloodletting') && set.has('vision')) {
        lethal_traps.push({
          combo_name: '☠ 续航崩溃陷阱（腐血 + 反诅）',
          grade: 'LETHAL_TRAP',
          matched_runes: ['腐血', '反诅'],
          advice: '禁偷取叠加反射诅咒，攻击吸血与自施法诅咒流慎选！',
        });
      }
      const overall_grade = synergy_combos.some((c) => c.grade === 'S')
        ? 'S'
        : lethal_traps.length && !synergy_combos.length
        ? 'DANGER'
        : synergy_combos.length
        ? 'A'
        : 'B';
      const digs = request.logbook_dig_sites ?? 0;
      const isBoss = (request.island_id || '').includes('Boss');
      const isS = request.island_id === 'ExpeditionLogBook_Heath';
      return {
        resolved_runes: resolved,
        priority_order: [...resolved]
          .sort((a, b) => b.loot_score * 2 - b.danger_score - (a.loot_score * 2 - a.danger_score))
          .map((r) => `${r.zh}(${r.key})`),
        synergy_combos,
        lethal_traps,
        overall_grade,
        aldur_saga_advice:
          request.logbook_dig_sites !== undefined || request.island_id
            ? isBoss
              ? { should_invest: false, verdict: '❌ 严禁投入「奥杜尔之传说」', reason: 'BOSS 岛无大坑挖坟位，投入奥杜尔之传说会直接血亏！' }
              : isS || digs >= 4 || (digs >= 3 && overall_grade === 'S')
              ? { should_invest: true, verdict: '✅ 强烈推荐投入「奥杜尔之传说」', reason: `当前 ${digs} 个挖坟坑位配合核心符文，投入奥杜尔之传说可成倍放大收益！` }
              : { should_invest: false, verdict: '⚠ 建议裸刷，留着奥杜尔给 4+ 坑好岛', reason: `当前仅 ${digs} 个坑位且未凑齐 S 级组合，直刷回本更稳。` }
            : null,
      };
    }),

  expeditionScanScreen: async (params: {
    bdAvoidTags: string[];
    priorityMode: string;
    preferAi: boolean;
  }) => {
    const raw = await safeInvoke<any>('expedition_scan_screen', params, () =>
      api.expeditionAnalyzeBoard({ remnants: [], bd_avoid_tags: params.bdAvoidTags, priority_mode: params.priorityMode }, true),
    );
    const plan = (raw?.plan ?? raw) as ExpeditionBoardPlan;
    return {
      ...plan,
      guidance: raw?.guidance as string | undefined,
      rune_report: raw?.rune_report as RuneAdvisorReport | undefined,
    };
  },

  // ---- Affix Encyclopedia (Ctrl+K) ----
  affixGetMetadata: () =>
    safeInvoke<any>('affix_get_metadata', undefined, () => ({
      categories: ['弓类 (Bows)', '法杖 (Wands)', '胸甲 (Body Armours)', '鞋子 (Boots)', '戒指 (Rings)', '项链 (Amulets)', '引路石 (Waystones)'],
      sources: ['all', 'base', 'essence', 'desecrated', 'rune'],
    })),

  affixQuery: (query: AffixQuery) =>
    safeInvoke<AffixQueryResponse>('affix_query', { query }, () => {
      const sample = [
        {
          family_id: 'bows_phys_pct',
          category: '弓类 (Bows)',
          category_slug: 'weapon.bow',
          attribute_variant: 'dex',
          source: 'base',
          affix_type: 'prefix',
          mod_family: 'LocalPhysicalDamagePercent',
          top_tier_text: '物理伤害提高 (170–179)%',
          tier_count: 8,
          min_ilvl: 1,
          max_ilvl: 82,
          total_weight: 5400,
          weight_share_pct: 9.8,
          tags: ['physical', 'damage', 'attack'],
          tiers: [
            { tier_rank: 1, name: '残酷的', level: 82, text: '物理伤害提高 (170–179)%', weight: 100, weight_share_pct: 0.18 },
            { tier_rank: 2, name: '暴虐的', level: 73, text: '物理伤害提高 (155–169)%', weight: 250, weight_share_pct: 0.45 },
            { tier_rank: 3, name: '残忍的', level: 60, text: '物理伤害提高 (135–154)%', weight: 600, weight_share_pct: 1.09 },
            { tier_rank: 4, name: '锋利的', level: 46, text: '物理伤害提高 (110–134)%', weight: 1000, weight_share_pct: 1.82 },
          ],
        },
        {
          family_id: 'bows_proj_lvl',
          category: '弓类 (Bows)',
          category_slug: 'weapon.bow',
          attribute_variant: 'dex',
          source: 'base',
          affix_type: 'suffix',
          mod_family: 'ProjectileSkillGemLevel',
          top_tier_text: '所有投射物技能等级 +4',
          tier_count: 4,
          min_ilvl: 25,
          max_ilvl: 82,
          total_weight: 1650,
          weight_share_pct: 3.1,
          tags: ['gem', 'attack', 'projectile'],
          tiers: [
            { tier_rank: 1, name: '贯穿之', level: 82, text: '所有投射物技能等级 +4', weight: 150, weight_share_pct: 0.28 },
            { tier_rank: 2, name: '飞矢之', level: 68, text: '所有投射物技能等级 +3', weight: 400, weight_share_pct: 0.74 },
            { tier_rank: 3, name: '箭雨之', level: 45, text: '所有投射物技能等级 +2', weight: 1100, weight_share_pct: 2.04 },
          ],
        },
        {
          family_id: 'boots_ms',
          category: '鞋子 (Boots)',
          category_slug: 'armour.boots',
          attribute_variant: 'dex',
          source: 'base',
          affix_type: 'prefix',
          mod_family: 'MovementVelocity',
          top_tier_text: '移动速度提高 35%',
          tier_count: 6,
          min_ilvl: 1,
          max_ilvl: 82,
          total_weight: 6000,
          weight_share_pct: 14.2,
          tags: ['speed'],
          tiers: [
            { tier_rank: 1, name: '疾风', level: 82, text: '移动速度提高 35%', weight: 500, weight_share_pct: 1.18 },
            { tier_rank: 2, name: '迅捷', level: 65, text: '移动速度提高 30%', weight: 1000, weight_share_pct: 2.36 },
            { tier_rank: 3, name: '灵动', level: 50, text: '移动速度提高 25%', weight: 1200, weight_share_pct: 2.84 },
          ],
        },
        {
          family_id: 'chest_life',
          category: '胸甲 (Body Armours)',
          category_slug: 'armour.chest',
          attribute_variant: 'str',
          source: 'base',
          affix_type: 'prefix',
          mod_family: 'IncreasedLife',
          top_tier_text: '+(160–179) 最大生命',
          tier_count: 10,
          min_ilvl: 1,
          max_ilvl: 82,
          total_weight: 9200,
          weight_share_pct: 17.4,
          tags: ['life'],
          tiers: [
            { tier_rank: 1, name: '泰坦的', level: 82, text: '+(160–179) 最大生命', weight: 600, weight_share_pct: 1.13 },
            { tier_rank: 2, name: '巨人的', level: 72, text: '+(140–159) 最大生命', weight: 900, weight_share_pct: 1.70 },
          ],
        },
        {
          family_id: 'wands_lightning_lvl',
          category: '法杖 (Wands)',
          category_slug: 'weapon.wand',
          attribute_variant: 'int',
          source: 'essence',
          affix_type: 'prefix',
          mod_family: 'LightningSpellSkillLevel',
          top_tier_text: '所有闪电法术技能等级 +5',
          tier_count: 5,
          min_ilvl: 16,
          max_ilvl: 81,
          total_weight: 2100,
          weight_share_pct: 4.4,
          tags: ['lightning', 'caster', 'gem'],
          tiers: [
            { tier_rank: 1, name: '雷神精髓', level: 81, text: '所有闪电法术技能等级 +5', weight: 120, weight_share_pct: 0.25 },
            { tier_rank: 2, name: '风暴的', level: 66, text: '所有闪电法术技能等级 +4', weight: 380, weight_share_pct: 0.79 },
          ],
        },
        {
          family_id: 'ring_chaos_res',
          category: '戒指 (Rings)',
          category_slug: 'accessory.ring',
          attribute_variant: 'all',
          source: 'desecrated',
          affix_type: 'suffix',
          mod_family: 'ChaosResistance',
          top_tier_text: '+(24–27)% 混沌抗性',
          tier_count: 5,
          min_ilvl: 16,
          max_ilvl: 81,
          total_weight: 2800,
          weight_share_pct: 5.2,
          tags: ['chaos', 'resistance'],
          tiers: [
            { tier_rank: 1, name: '深渊亵渎之', level: 81, text: '+(24–27)% 混沌抗性', weight: 250, weight_share_pct: 0.46 },
            { tier_rank: 2, name: '流亡之', level: 65, text: '+(19–23)% 混沌抗性', weight: 550, weight_share_pct: 1.02 },
          ],
        },
        {
          family_id: 'amulet_spirit',
          category: '项链 (Amulets)',
          category_slug: 'accessory.amulet',
          attribute_variant: 'int',
          source: 'base',
          affix_type: 'prefix',
          mod_family: 'LocalSpirit',
          top_tier_text: '+(46–50) 精魂',
          tier_count: 6,
          min_ilvl: 10,
          max_ilvl: 78,
          total_weight: 3400,
          weight_share_pct: 6.9,
          tags: ['mana', 'caster', 'critical'],
          tiers: [
            { tier_rank: 1, name: '圣灵的', level: 78, text: '+(46–50) 精魂', weight: 300, weight_share_pct: 0.61 },
            { tier_rank: 2, name: '清澄的', level: 62, text: '+(38–45) 精魂', weight: 650, weight_share_pct: 1.32 },
          ],
        },
      ];

      const filtered = sample.filter((f) => {
        if (query.category && f.category !== query.category) return false;
        if (query.attribute_variant !== 'all' && f.attribute_variant !== query.attribute_variant) return false;
        if (query.source !== 'all' && f.source !== query.source) return false;
        if (query.affix_type && f.affix_type !== query.affix_type) return false;
        if (query.tags.length > 0 && !query.tags.every((t) => f.tags.includes(t))) return false;
        if (query.search_text) {
          const q = query.search_text.toLowerCase();
          const hit = f.top_tier_text.toLowerCase().includes(q) || f.mod_family.toLowerCase().includes(q) || f.category.toLowerCase().includes(q);
          if (!hit) return false;
        }
        return true;
      });

      const tagMap = new Map<string, { fam: number; tier: number }>();
      for (const f of sample) {
        for (const t of f.tags) {
          const cur = tagMap.get(t) || { fam: 0, tier: 0 };
          cur.fam += 1;
          cur.tier += f.tier_count;
          tagMap.set(t, cur);
        }
      }

      return {
        total_matching_families: filtered.length,
        total_matching_tiers: filtered.reduce((acc, f) => acc + f.tier_count, 0),
        pool_total_weight: filtered.reduce((acc, f) => acc + f.total_weight, 0),
        categories: Array.from(new Set(sample.map((s) => s.category))),
        tag_facets: Array.from(tagMap.entries()).map(([tag, c]) => ({
          tag,
          family_count: c.fam,
          tier_count: c.tier,
        })),
        families: filtered,
      };
    }),

  affixExportMarket: (modId: string) =>
    safeInvoke<any>('affix_export_market', { modId }, () => ({
      ok: true,
      mod_id: modId,
      stat_text: modId,
    })),

  affixExportColor: (modId: string, colorHex: string) =>
    safeInvoke<any>('affix_export_color', { modId, colorHex }, () => ({
      ok: true,
      mod_id: modId,
      color_hex: colorHex,
      message: `已将词缀 ${modId} 加入自定义染色清单 (${colorHex})！`,
    })),

  // ---- Native Dialogs, External Opener & Window Controls ----
  pickDirectory: async (title = '选择目录'): Promise<string | null> => {
    if (!isTauriRuntime()) return null;
    const res = await tauriDialogOpen({ directory: true, multiple: false, title });
    return typeof res === 'string' ? res : null;
  },

  pickFile: async (title: string, extensions: string[]): Promise<string | null> => {
    if (!isTauriRuntime()) return null;
    const res = await tauriDialogOpen({
      directory: false,
      multiple: false,
      title,
      filters: [{ name: title, extensions }],
    });
    return typeof res === 'string' ? res : null;
  },

  openExternalUrl: async (url: string): Promise<void> => {
    if (isTauriRuntime()) {
      await tauriOpenUrl(url);
    } else {
      window.open(url, '_blank', 'noopener,noreferrer');
    }
  },

  windowControl: async (action: 'minimize' | 'maximize' | 'hide' | 'close'): Promise<void> => {
    if (!isTauriRuntime()) return;
    const win = getCurrentWindow();
    if (action === 'minimize') await win.minimize();
    else if (action === 'maximize') await win.toggleMaximize();
    else if (action === 'hide') await win.hide();
    else if (action === 'close') await win.close();
  },
};
