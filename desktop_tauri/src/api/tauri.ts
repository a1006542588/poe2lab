import { invoke as tauriInvoke } from '@tauri-apps/api/core';
import { listen as tauriListen, type UnlistenFn } from '@tauri-apps/api/event';
import { open as tauriDialogOpen } from '@tauri-apps/plugin-dialog';
import { openUrl as tauriOpenUrl } from '@tauri-apps/plugin-opener';
import { getCurrentWindow } from '@tauri-apps/api/window';
import vfxPresets from '../data/vfxPresets.json';
import type {
  AffixQuery,
  AffixQueryResponse,
  AppConfig,
  AuthState,
  CustomPriceItemEntry,
  ExpeditionBoardPlan,
  ExpeditionIsland,
  ExpeditionResult,
  ExpeditionRuneDef,
  FarmCommitRow,
  FarmPreview,
  FilterAppearanceConfig,
  FilterPresetId,
  FilterPresetMeta,
  FilterThemeId,
  FilterThemeMeta,
  FontMetricsInfo,
  GameInstallation,
  HotkeyStats,
  LogSnapshot,
  MarketUpdatedPayload,
  OverlayLabel,
  ParsedClipboardItem,
  PatchBackupEntry,
  Poe2IniPerfConfig,
  PriceCheckRequestPayload,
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

export interface LocalPriceFacts {
  category: string;
  rarity: string;
  corrupted: boolean;
  values: Record<string, number>;
  mods: Array<{ id: string; value?: number | null; tier?: number | null }>;
}

export interface LocalPatchCatalog {
  packages: Array<{ id: string; label: string; kinds: string[]; file_count: number; bytes: number }>;
  skipped_bundles: number;
  skipped_archives: number;
  skipped_invalid: number;
}

export type InstallMode = 'compatible' | 'overwrite';
export interface PatchResult {
  ok: boolean;
  message?: string;
  error?: string;
  suggestion?: string;
  confirmation_required?: boolean;
  status?: 'compatible' | 'overwrite' | 'unknown';
  plan_token?: string;
  conflict_mode?: InstallMode;
  baseline?: 'verified' | 'snapshot' | 'unknown';
  can_overwrite?: boolean;
  can_install?: boolean;
  can_undo?: boolean;
  skipped?: string[];
  files?: number;
  overwrites?: number;
  identical?: number;
}

function desktopPatchRequired(): PatchResult {
  return { ok: false, error: '请在桌面客户端中检查并安装补丁。' };
}

function desktopFarmRequired(): never {
  throw new Error('请在桌面客户端中绑定日志和记录刷图收益。');
}

/** A legacy shared path is safe only while neither realm has its own setting. */
export function patchGameDir(config: AppConfig | null, realm: Realm): string {
  const cn = config?.poe2_game_dir_cn?.trim();
  const global = config?.poe2_game_dir_global?.trim();
  if (cn || global) return (realm === 'cn' ? cn : global) || '';
  return config?.realm === realm ? config.poe2_game_dir?.trim() || '' : '';
}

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
    if (event === 'price-check-request') {
      return tauriListen<T>(event, e => handler(e.payload), { target: 'price_popup' });
    }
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
    sound_choice: 'auto',
    sound_pack: '',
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

let mockConfig: AppConfig = {
  realm: 'global',
  server_url: 'https://poe2lab.cc',
  global_league: 'Conquerors of Wraeclast',
  cn_league: '瓦尔克拉斯征服者',
  cn_poesessid: '',
  global_poesessid: '',
  account_name_global: '',
  account_name_cn: '',
  cn_de_rate: 0,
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
  cn_system_hotkeys: true,
  cn_copy_action: 'off',
  auto_elevate_admin: false,
  hotkeys: {
    price_check: 'Ctrl+D',
    market_search: 'Alt+S',
    watchlist_toggle: 'Alt+M',
    map_hud: 'Alt+H',
    expedition_overlay: 'Alt+F',
    stash_scan: 'Alt+V',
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
    min_exalted: 0,
    include_currency: true,
    include_uniques: true,
    include_waystones: true,
    include_map_hazards: true,
    include_tablets: true,
    tablet_isolated_mode: true,
    colorize_price_names: true,
    include_affix_tiers: true,
    csd_mode: 'color_and_tag',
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
      cn: { enabled: false, de_rate: 0, dc_rate: 0, global_mult: 1.0, category_mults: {}, items: {}, updated_at: 0 },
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
  { name_en: 'Divine Orb', name_cn: '神圣石', category: 'Currency' },
  { name_en: 'Chaos Orb', name_cn: '混沌石', category: 'Currency' },
  { name_en: 'Exalted Orb', name_cn: '崇高石', category: 'Currency' },
  { name_en: 'Mirror of Kalandra', name_cn: '卡兰德的魔镜', category: 'Currency' },
  { name_en: "Hinekora's Lock", name_cn: '辛格拉的发辫', category: 'Currency' },
  { name_en: 'Orb of Annulment', name_cn: '剥离石', category: 'Currency' },
  { name_en: 'Fracturing Orb', name_cn: '破溃宝珠', category: 'Currency' },
  { name_en: "Perfect Jeweller's Orb", name_cn: '完美工匠石', category: 'Currency' },
  { name_en: 'Omen of Whittling', name_cn: '消减预兆', category: 'Omen' },
  { name_en: 'Omen of Light', name_cn: '光明预兆', category: 'Omen' },
  { name_en: 'Omen of Sinistral Erasure', name_cn: '左抹预兆', category: 'Omen' },
  { name_en: 'Omen of Dextral Erasure', name_cn: '右抹预兆', category: 'Omen' },
  { name_en: 'Breach Tablet', name_cn: '裂隙碑牌', category: 'Tablet' },
  { name_en: 'Ritual Tablet', name_cn: '祭祀碑牌', category: 'Tablet' },
  { name_en: 'Delirium Tablet', name_cn: '迷雾碑牌', category: 'Tablet' },
  { name_en: 'Expedition Tablet', name_cn: '探险碑牌', category: 'Tablet' },
  { name_en: 'Overseer Tablet', name_cn: '霸主碑牌', category: 'Tablet' },
  { name_en: 'Headhunter', name_cn: '猎首', category: 'Unique' },
  { name_en: 'Astramentis', name_cn: '百属链', category: 'Unique' },
  { name_en: "Aldur's Saga", name_cn: '奥杜尔之传说', category: 'Expedition' },
];

function buildMockMarket(realmOverride?: string): MarketUpdatedPayload {
  const realm = (realmOverride || mockConfig.realm) as Realm;
  return {
    realm, league: realm === 'cn' ? mockConfig.cn_league : mockConfig.global_league,
    source: 'unavailable', available: false, stale: false, updated_at: '',
    d2e: 0, d2c: 0, is_custom_rate: false, item_count: 0,
    items: [], ticker_items: [], watchlist_items: [],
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
        version: '3.2.7',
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
      realm: mockConfig.realm, league: mockConfig.realm === 'cn' ? mockConfig.cn_league : mockConfig.global_league,
      session_id: '', status: 'missing', sampled_at: 0,
      watching: false, path: '', detected_paths: [], current_zone: '', in_map: false,
      active_run: null, run_count: 0, total_map_sec: 0, avg_sec: 0, fast_sec: 0,
      maps_per_hour: 0, hideout_sec: 0, hideout_pct: 0, total_deaths: 0,
      detected_character: '', trade_whisper_count: 0, recent_runs: [], recent_whispers: [],
      farm: {
        scope: '', entries: [], income_ex: 0, cost_ex: 0, net_ex: 0, d2e: null, ex_per_hour: null,
        net_div: null, div_per_hour: null, unpriced: 0, priced: 0, elapsed_sec: 0,
        updated_at: '', source: '', warning: '',
      },
    })),

  setClientTxtPath: (path: string) => safeInvoke<LogSnapshot>('set_client_txt_path', { path }, desktopFarmRequired),

  farmPreview: (scope: string, runId: string, text: string) =>
    safeInvoke<FarmPreview>('farm_preview', { scope, runId, text }, desktopFarmRequired),

  farmCommit: (scope: string, runId: string, token: string, rows: FarmCommitRow[], costEx: number) =>
    safeInvoke<LogSnapshot>('farm_commit', { scope, runId, token, rows, costEx }, desktopFarmRequired),

  farmSetPrice: (scope: string, id: string, unitEx: number) =>
    safeInvoke<LogSnapshot>('farm_set_price', { scope, id, unitEx }, desktopFarmRequired),

  farmUndo: (scope: string, id: string) =>
    safeInvoke<LogSnapshot>('farm_undo', { scope, id }, desktopFarmRequired),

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
      current_version: '3.2.7',
      latest_version: '3.2.7',
      has_update: false,
      manifest: null,
      error: null,
    })),

  downloadAndInstallUpdate: () =>
    safeInvoke<any>('download_and_install_update', undefined, () => ({
      ok: true,
      version: '3.2.7',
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
    safeInvoke<HotkeyStats>('get_hotkey_stats', undefined, () => ({
      ok: false, dll_loaded: false, system_mode: false, system_running: false, system_active: false,
      system_registered: 0, system_conflicts: [], system_triggered: 0, last_action: '',
      last_error: '请在桌面客户端中检查快捷键。',
    })),

  setHotkeyRecording: (recording: boolean) => safeInvoke<void>('set_hotkey_recording', { recording }),
  reloadHotkeys: () => safeInvoke<{ ok: boolean; error?: string; last_error?: string }>('reload_hotkeys', undefined,
    () => ({ ok: false, error: '请在桌面客户端中重载快捷键。' })),
  reanchorHotkeyHook: () => safeInvoke<boolean>('reanchor_hotkey_hook', undefined, () => false),

  showOverlayWindow: (label: OverlayLabel | 'main', focus = false) =>
    safeInvoke<any>('show_overlay_window', { label, focus }, () => ({ ok: true, label, visible: true })),

  hideOverlayWindow: (label: OverlayLabel | 'main') =>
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

  getLastPriceCheck: () => safeInvoke<PriceCheckRequestPayload | null>('get_last_price_check', undefined, () => null),

  resetPricePopupSize: () =>
    safeInvoke<{ ok: boolean; width?: number; height?: number }>('reset_price_popup_size', undefined, () => {
      mockConfig.popup_width = 0;
      mockConfig.popup_height = 0;
      return { ok: true, width: 520, height: 640 };
    }),

  startCurrentWindowResize: async (
    direction: 'East' | 'North' | 'NorthEast' | 'NorthWest' | 'South' | 'SouthEast' | 'SouthWest' | 'West' = 'SouthEast',
  ) => {
    if (!isTauriRuntime()) return;
    try {
      await getCurrentWindow().startResizeDragging(direction);
    } catch {
      // Ignore if window resize dragging is unavailable
    }
  },

  getCurrentWindowOuterPos: async (): Promise<{ x: number; y: number } | null> => {
    if (!isTauriRuntime()) return null;
    try {
      const pos = await getCurrentWindow().outerPosition();
      return { x: pos.x, y: pos.y };
    } catch {
      return null;
    }
  },

  sendGameCommand: (command: string) =>
    safeInvoke<any>('send_game_command', { command }, () => ({
      ok: true,
      message: `已向游戏发送官方指令：${command}`,
    })),

  // ---- Market & Trade2 ----
  getMarketSnapshot: (realm?: string) =>
    safeInvoke<MarketUpdatedPayload>('get_market_snapshot', { realm }, () => buildMockMarket(realm)),

  syncMarketNow: (manual = true, realm?: Realm) =>
    safeInvoke<any>('sync_market_now', { manual, realm }, () => {
      return { ok: false, error: '请在桌面客户端中刷新行情。', snapshot: buildMockMarket(realm) };
    }),

  getTabletPrices: () => safeInvoke<any>('get_tablet_prices', undefined, () => ({ ok: true, tablets: {} })),

  fillMissingPrice: (realm: Realm, key: string) =>
    safeInvoke<{ realm: Realm; league: string; key: string; sample_count: number; exalted: number }>(
      'fill_missing_price', { realm, key }, () => { throw new Error('请在桌面客户端查询市集。'); }),

  updateCustomPrice: (realm: Realm, key: string, entry: CustomPriceItemEntry | null) =>
    safeInvoke<MarketUpdatedPayload>('update_custom_price', { realm, key, entry }, () => {
      const cp = mockConfig.price_patch_options.custom_prices[realm];
      if (entry) cp.items[key] = entry;
      else delete cp.items[key];
      emitMockEvent('config-updated', structuredClone(mockConfig));
      const snap = buildMockMarket(realm);
      emitMockEvent('market-updated', snap);
      return snap;
    }),

  updateCustomPricesConfig: (realm: Realm, config: RealmCustomPrices) =>
    safeInvoke<MarketUpdatedPayload>('update_custom_prices_config', { realm, config }, () => {
      mockConfig.price_patch_options.custom_prices[realm] = config;
      emitMockEvent('config-updated', structuredClone(mockConfig));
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

  priceAiPreview: (facts: LocalPriceFacts) =>
    safeInvoke<{ prompt: string; models: string[] }>('price_ai_preview', { facts },
      () => Promise.reject('请在桌面客户端中连接本机模型。')),

  priceAiExplain: (facts: LocalPriceFacts, model: string, approved: string, confirmed: boolean) =>
    safeInvoke<string>('price_ai_explain', { facts, model, approved, confirmed },
      () => Promise.reject('请在桌面客户端中连接本机模型。')),

  matchMarketText: (pattern: string, rows: string[]) =>
    safeInvoke<number[]>('match_market_text', { pattern, rows }, () => {
      throw new Error('请在桌面客户端使用本地正则筛选。');
    }),

  openMarketPortal: (realm: Realm, result: { realm?: Realm; query_id?: string; league?: string } | null, external: boolean) => {
    const same = result?.realm === realm ? result : null;
    return safeInvoke<void>('open_market_portal', {
      realm, queryId: same?.query_id || null, league: same?.league || null, external,
    }, () => { throw new Error('请在桌面客户端打开官方市集。'); });
  },

  executeMarketSearch: (params: Record<string, any>) =>
    safeInvoke<TradeSearchResult>('execute_market_search', { params }, () => ({
      ok: false,
      error: '请在桌面客户端中查询市集。',
      realm: params.realm || mockConfig.realm,
    })),

  trade2TeleportHideout: (realm: Realm, travelId: string, confirmed: boolean) =>
    safeInvoke<{ ok: boolean; confirm?: boolean; need_cookie?: boolean; message?: string; error?: string }>(
      'trade2_teleport_hideout',
      { realm, travelId, confirmed },
      () => ({
        ok: false,
        error: '请在桌面客户端使用市集传送。',
      }),
    ),

  // ---- Loot Filter & 5 Female Voices ----
  filterGetMetadata: () =>
    safeInvoke<any>('filter_get_metadata', undefined, () => ({
      presets: FILTER_PRESETS_DEFAULT,
      themes: FILTER_THEMES_DEFAULT,
      voice_packs: VOICE_PACKS_DEFAULT,
      icon_shapes: [...OFFICIAL_ICON_SHAPES],
      effect_colors: [...OFFICIAL_EFFECT_COLORS],
    })),

  filterGetStudioCatalog: () =>
    safeInvoke<any>('filter_get_studio_catalog', undefined, () => ({
      ok: true,
      classes: [],
      en_to_cn_qq: {},
      bases: [],
      builtin_sounds: [],
      default_sandbox_drops: [],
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
      filter_text: `# PoE2 Lab v3.2.7 Official Filter (${request.preset} / ${request.appearance.theme})\nShow # T0 Mirror & Divine\n    Class "Currency"\n    BaseType "Mirror of Kalandra" "Divine Orb" "Hinekora's Lock"\n    SetFontSize 45\n    MinimapIcon 0 Red Star\n    PlayEffect Red\n    CustomAlertSoundOptional "poe2lab_divine.mp3" ${request.appearance.sound_volume}\n`,
    })),

  filterInstallToGame: async (params: {
    request: any;
    filename: string;
    installVoicePack: boolean;
    volumeBoostDb?: number;
    previewToken?: string;
  }) => {
    if (!isTauriRuntime()) throw new Error('请使用桌面客户端安装过滤器。');
    // One-click and onboarding do not have a separate preview step.
    const token = params.previewToken ?? (await safeInvoke<{ preview_token: string }>(
      'filter_compile_preview', { request: params.request, volumeBoostDb: params.volumeBoostDb },
    )).preview_token;
    if (!token) throw new Error('未取得过滤预览，请重新预览。');
    return safeInvoke<any>('filter_install_to_game', { ...params, previewToken: token });
  },

  filterImportExternal: (filePath: string, options: Record<string, any>, entry?: number) =>
    safeInvoke<any>('filter_import_external', { filePath, options, entry }, () => ({
      ok: true,
      source_path: filePath,
      rule_count: 142,
      upgraded_count: 18,
      stripped_attribution: true,
      filter_text: '# Imported & Cleaned by PoE2 Lab v3.2.7\nShow # Currency - Divine\n    Class "Currency"\n    BaseType "Divine Orb"\n    SetFontSize 45\n',
      groups: [
        { name: '通货与高阶通货', rule_count: 24, enabled: true, rules: [{ index: 0, action: 'Show', comment: 'T0 魔镜 / 神圣石', enabled: true }, { index: 1, action: 'Show', comment: 'T1 破溃 / 完美工匠 / 剥离', enabled: true }] },
        { name: '先驱石板与引路石', rule_count: 31, enabled: true, rules: [{ index: 2, action: 'Show', comment: 'T15-T16 八词引路石', enabled: true }, { index: 3, action: 'Show', comment: '裂隙 / 祭祀 / 霸主石板', enabled: true }] },
        { name: '赛季新底材与做装白胚', rule_count: 42, enabled: true, rules: [{ index: 4, action: 'Show', comment: 'Sanguar Oil / 锻印 / iLvl 82 底材', enabled: true }] },
        { name: '常规屏蔽规则', rule_count: 45, enabled: true, rules: [{ index: 5, action: 'Hide', comment: '隐藏低阶白蓝散件', enabled: true }] },
      ],
    })),

  filterSaveImported: (filterText: string, filename: string, voicePackId?: string, exportOnly = false, importId?: number) =>
    safeInvoke<any>('filter_save_imported', { filterText, filename, voicePackId, exportOnly, importId }, () => ({
      ok: false,
      error: '请使用桌面客户端保存过滤器。',
    })),

  filterLintText: (filterText: string) =>
    safeInvoke<any>('filter_lint_text', { filterText }, () => ({
      valid: true,
      error_count: 0,
      warning_count: 0,
      rule_count: Math.max(1, (filterText.match(/^(Show|Hide|Minimal)/gm) || []).length),
      diagnostics: [],
    })),

  filterSimulateDrop: (filterText: string, item: Record<string, any>, official = false) =>
    safeInvoke<any>('filter_simulate_drop', { filterText, item, official }, () => ({
      matched: true,
      action: 'Show',
      rule_index: 0,
      rule_comment: 'T0/T1 高价值掉落规则',
      font_size: 42,
      sound: 'poe2lab_divine.mp3',
      minimap_icon: '0 Yellow Diamond',
      beam: 'Yellow Permanent',
    })),

  filterAuditionVoiceCue: (packId: string, cueId: string) =>
    safeInvoke<{ pack_id: string; cue_id: string; data_url: string }>(
      'filter_audition_voice_cue', { packId, cueId },
      () => { throw new Error('请在桌面客户端试听本地语音。'); },
    ),

  filterListCustomSounds: () =>
    safeInvoke<{
      ok: boolean;
      store_dir?: string;
      sounds: Array<{ filename: string; label: string; ext: string; size_bytes: number; voice_file: string }>;
    }>('filter_list_custom_sounds', undefined, () => ({ ok: true, sounds: [] })),

  filterImportCustomSound: (filePath: string, label?: string) =>
    safeInvoke<{
      ok: boolean;
      sound: { filename: string; label: string; ext: string; size_bytes: number; voice_file: string };
      sounds: Array<{ filename: string; label: string; ext: string; size_bytes: number; voice_file: string }>;
    }>('filter_import_custom_sound', { filePath, label }, () => {
      throw new Error('请在桌面客户端导入本地自定义音效。');
    }),

  filterDeleteCustomSound: (filename: string) =>
    safeInvoke<{
      ok: boolean;
      deleted?: string;
      sounds: Array<{ filename: string; label: string; ext: string; size_bytes: number; voice_file: string }>;
    }>('filter_delete_custom_sound', { filename }, () => ({ ok: true, sounds: [] })),

  filterAuditionCustomSound: (filename: string) =>
    safeInvoke<{
      ok: boolean;
      filename: string;
      label: string;
      voice_file: string;
      mime: string;
      data_url: string;
      size_bytes: number;
    }>('filter_audition_custom_sound', { filename }, () => {
      throw new Error('请在桌面客户端试听本地自定义音效。');
    }),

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
        { id: 'chill_round_m', name: '寒蝉半圆体 (内置 SIL OFL 开源)', description: '仅用于字体体检和保存偏好。' },
        { id: 'default', name: '游戏原生字体', description: '保留游戏或汉化方案的字体和字号。' },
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

  vfxGetPresets: async (): Promise<VfxBdSkillPreset[]> => {
    const raw = await safeInvoke<VfxBdSkillPreset[] | { bd_presets: VfxBdSkillPreset[] }>(
      'vfx_get_presets', undefined, () => vfxPresets,
    );
    const list = Array.isArray(raw) ? raw : raw?.bd_presets;
    if (!Array.isArray(list)) throw new Error('特效技能列表格式异常，请检查客户端版本。');
    return list;
  },

  vfxApplyPatch: (gameDir: string, config: Record<string, any>, planToken?: string) =>
    safeInvoke<PatchResult>('vfx_apply_patch', { gameDir, config, planToken }, desktopPatchRequired),

  vfxRestoreOnly: (gameDir: string) =>
    safeInvoke<PatchResult>('vfx_restore_only', { gameDir }, desktopPatchRequired),

  // ---- Client Patches ----
  patchInspectGame: (gameDir: string) =>
    safeInvoke<any>('patch_inspect_game', { gameDir }, desktopPatchRequired),

  patchGetPresets: () =>
    safeInvoke<any>('patch_get_presets', undefined, () => [
      { id: 'standard_full', name: '标准全能版（汉化 + 物价 + 玩法增强）', desc: '国际服一步到位首选：全套简体汉化、5档真彩色物价、8碑牌独立底材、9大终局QOL与图标翻新。' },
      { id: 'zh_only', name: '纯净汉化版（零改名）', desc: '仅安装干净的简体中文界面与翻译，不改动任何物品名与词缀提示。' },
      { id: 'cn_zero_rename_v3', name: '国服零改名查价版', desc: '保留装备原名，支持图标标价和碑牌增强。装备词缀默认按类别整行染色，不加徽章。' },
    ]),

  patchScanLocal: (root: string) =>
    safeInvoke<LocalPatchCatalog>('patch_scan_local', { root }, () => {
      throw new Error('请在桌面客户端中扫描本地目录。');
    }),

  patchApplyLocal: (gameDir: string, root: string, ids: string[], planToken?: string) =>
    safeInvoke<PatchResult>('patch_apply_local', { gameDir, root, ids, planToken }, desktopPatchRequired),

  patchApplyBundle: (gameDir: string, preset: string, options: Record<string, any>, planToken?: string, mode: InstallMode = 'compatible') => {
    // A saved preset must never be allowed to approve a future write.
    const { plan_token, conflict_mode, ...settings } = options;
    return safeInvoke<PatchResult>('patch_apply_bundle', {
      gameDir, preset, options: { ...settings, conflict_mode: mode, ...(planToken ? { plan_token: planToken } : {}) },
    }, desktopPatchRequired);
  },

  patchSyncPricesOnly: (gameDir: string, planToken?: string) =>
    safeInvoke<PatchResult>('patch_sync_prices_only', { gameDir, planToken }, desktopPatchRequired),

  patchUninstallSlot: (gameDir: string, slot: 'price' | 'zh', withPrice = false) =>
    safeInvoke<PatchResult>('patch_uninstall_slot', { gameDir, slot, withPrice }, desktopPatchRequired),

  patchRestoreGame: (gameDir: string, logicalOnly = false, undoLast = false) =>
    safeInvoke<PatchResult>('patch_restore_game', { gameDir, logicalOnly, undoLast }, desktopPatchRequired),

  patchResetGameLanguage: () =>
    safeInvoke<PatchResult>('patch_reset_game_language', undefined, desktopPatchRequired),

  patchListBackups: async (gameDir: string) => {
    const raw = await safeInvoke<any>('patch_list_backups', { gameDir }, () => []);
    return (Array.isArray(raw) ? raw : raw?.backups || []) as PatchBackupEntry[];
  },

  patchDeleteBackup: (name: string, gameDir: string) =>
    safeInvoke<PatchResult>('patch_delete_backup', { name, gameDir }, desktopPatchRequired),

  // ---- Expedition Advisor ----
  expeditionGetCatalogs: () =>
    safeInvoke<{
      remnants: Array<{ bd_tag: string; name_zh: string }>;
      runes: ExpeditionRuneDef[];
      islands: ExpeditionIsland[];
      last_result: ExpeditionResult | null;
    }>('expedition_get_catalogs', undefined, () => ({
      remnants: [], runes: EXPEDITION_33_RUNES, islands: [], last_result: null,
    })),

  expeditionAnalyzeBoard: (request: Record<string, unknown>, showOverlay = true) =>
    safeInvoke<ExpeditionBoardPlan>('expedition_analyze_board', { request, showOverlay }, () => {
      throw new Error('请在桌面端分析遗迹词条。');
    }),

  expeditionOptimizeRunes: (request: {
    runes: string[];
    logbook_dig_sites?: number | null;
    island_id?: string | null;
  }) =>
    safeInvoke<RuneAdvisorReport>('expedition_optimize_runes', { request }, () => ({
      resolved_runes: EXPEDITION_33_RUNES.filter((r) => request.runes.includes(r.key)),
      priority_order: [], synergy_combos: [], lethal_traps: [], overall_grade: '—',
      warnings: ['这是符文目录预览，请在桌面端评估组合与危险。'],
    })),

  expeditionLocalModels: () => safeInvoke<string[]>('expedition_local_models', undefined, () => {
    throw new Error('本机识图需在桌面端使用。');
  }),

  expeditionScanScreen: (params: {
    bdAvoidTags: string[];
    priorityMode: string;
    preferAi: boolean;
    confirmed?: boolean;
    model?: string;
    fallbackText?: string;
    islandId?: string | null;
    logbookDigSites?: number | null;
    manualRunes?: string[];
  }) => safeInvoke<ExpeditionResult>('expedition_scan_screen', params, () => {
    throw new Error('请在桌面端分析遗迹词条。');
  }),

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
    else if (action === 'hide') await api.hideOverlayWindow('main');
    else if (action === 'close') await win.close();
  },
};
