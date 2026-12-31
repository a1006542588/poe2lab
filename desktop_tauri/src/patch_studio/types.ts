import type { Overrides, PaintedKey, Position } from '../pages/workshop/itemIconOptions';
import type { CsdMode } from '../pages/workshop/patchBundleOptions';
import type { VfxPreferences } from '../pages/workshop/vfxPreferences';
import type { MarketUpdatedPayload, VfxBdSkillPreset } from '../types/ipc';

export type PatchCategoryId =
  | 'all'
  | 'pricing'
  | 'affix'
  | 'alerts'
  | 'icons'
  | 'atlas'
  | 'qol'
  | 'system';

export type PatchPreviewKind =
  | 'ground_price'
  | 'item_tooltip'
  | 'stash_icons'
  | 'gameplay_hud'
  | 'vfx_font_hud';

export interface PatchCategoryMeta {
  id: PatchCategoryId;
  label: string;
  short: string;
  accent: string;
  svgPath: string;
}

export interface PatchModuleSpec {
  id: string;
  category: Exclude<PatchCategoryId, 'all'>;
  group: string;
  title: string;
  subtitle: string;
  assetTag: string;
  previewKind: PatchPreviewKind;
  accentHex: string;
  keywords: string;
  /** Optional platform scope: omitted means both desktop and web. */
  platformOnly?: 'desktop' | 'web';
  /** Optional realm scope: omitted means both global and cn. */
  realmOnly?: 'global' | 'cn';
}

export interface CustomAffixRule {
  stat_id?: string;
  family_id?: string;
  keyword?: string;
  label?: string;
  color_hex?: string;
  badge?: string;
  min_val?: number | null;
  enabled?: boolean;
}

export interface PatchFontConfig {
  mode: 'default' | 'preset' | 'custom';
  preset_id: string;
  family_name: string;
  local_path: string;
  scale_enabled?: boolean | null;
  ui_scale: number;
  tooltip_scale: number;
  quad_stash_scale: number;
  line_spacing: number;
  pseudo_sc: boolean;
}

export interface PatchModEntry {
  id: string;
  name: string;
  text: string;
  affixType: 'prefix' | 'suffix';
  category: string;
  maxIlvl: number;
  tierCount: number;
}

export interface PatchStateBundle {
  /** Raw price_patch_options object (100% compatible with Rust ConfigStore & patch_engine). */
  ppo: Record<string, any>;
  /** VFX preferences (synced to vfxPreferences local storage on Desktop or draft on Web). */
  vfx: VfxPreferences;
  /** Custom font & UI scale settings. */
  font: PatchFontConfig;
  /** Web bonus regex + INI draft (optional). */
  webTools?: {
    regexLang: 'cn_zh' | 'global_en';
    avoidIds: string[];
    wantIds: string[];
    gearIds: string[];
    iniPreset: string;
  };
}

export interface PatchStudioAdapter {
  platform: 'desktop' | 'web';
  realm: 'global' | 'cn';
  d2e: number;
  d2c: number;
  hasRates: boolean;
  marketInfoText: string;
  market?: MarketUpdatedPayload | null;
  /** Painted PNG icon map (data/asset URLs for the 15 official painted icons). */
  paintedIcons: Record<PaintedKey, string>;
  /** Initial state loaded from Desktop ConfigStore or Web localStorage/cloud. */
  state: PatchStateBundle;
  /** Busy stage label when Desktop patch engine is inspecting/writing. */
  busyStage?: string;
  /** Currently installed independent patch slots detected on local client (Desktop only). */
  installedSlots?: {
    zh: boolean;
    price: boolean;
    vfx: boolean;
    loading?: boolean;
  };
  /** Available BD VFX skill presets. */
  vfxPresets: VfxBdSkillPreset[];
  /** Available font presets (Desktop). */
  fontPresets?: Array<{ id: string; name: string; path?: string; desc?: string }>;
  /** Optional Web catalog for regex & INI presets. */
  webRegexCatalog?: {
    waystone_avoid?: Array<{ id: string; label: string; desc: string; danger?: string; cn?: string; en?: string }>;
    waystone_want?: Array<{ id: string; label: string; desc: string; cn?: string; en?: string }>;
    vendor_gear?: Array<{ id: string; label: string; desc: string; cn?: string; en?: string }>;
    ini_presets?: Record<string, { name: string; desc: string; values?: Record<string, string> }>;
  };

  /** Persist partial updates to price_patch_options / vfx / font. */
  onPatchPpo: (patch: Record<string, any>) => Promise<void> | void;
  onUpdateVfx: (next: VfxPreferences) => void;
  onUpdateFont: (patch: Partial<PatchFontConfig>) => Promise<void> | void;
  onUpdateWebTools?: (patch: Partial<NonNullable<PatchStateBundle['webTools']>>) => void;
  onRealmSwitch?: (next: 'global' | 'cn') => void;

  /** Primary actions */
  onApplyMainPatch?: (opts: Record<string, any>) => Promise<{ ok: boolean; message: string; suggestion?: string }>;
  onUninstallSlot?: (slot: 'price' | 'zh', withPrice?: boolean) => Promise<{ ok: boolean; message: string }>;
  onRefreshPricesOnly?: () => Promise<{ ok: boolean; message: string }>;
  onApplyVfxPatch?: (vfx: VfxPreferences) => Promise<{ ok: boolean; message: string }>;
  onRestoreVfxOnly?: () => Promise<{ ok: boolean; message: string }>;
  onBrowseLocalFont?: () => Promise<void>;
  onOpenCustomPricesTab?: () => void;
  onOpenAffixEncyclopediaTab?: () => void;
  onOpenLocalThirdPartyPanel?: () => void;
  onFillMissingIconPrice?: (baseNameEn: string) => Promise<void>;

  /** Affix search (19,940 PoE2 1.0 mods on both Desktop & Web!) */
  queryAffixMods: (slotSlug: string, searchText: string) => Promise<PatchModEntry[]>;

  /** Cloud Vault sync & community share */
  onCloudPush?: (bundle: PatchStateBundle) => Promise<{ ok: boolean; message: string }>;
  onCloudPull?: () => Promise<{ ok: boolean; ppo?: Record<string, any>; message: string }>;
  onDownloadIniZip?: (iniPreset: string) => Promise<void>;
  onToast: (msg: string, kind?: 'ok' | 'err' | 'info') => void;
}

export type IconEditState = {
  selected: Set<string>;
  position: Position;
  overrides: Overrides;
  showPrice: boolean;
  csdMode: CsdMode;
};
