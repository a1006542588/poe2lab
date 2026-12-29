export type RgbaTuple = [number, number, number, number];

export type FilterRuleAction = 'Show' | 'Hide' | 'Minimal';

export type CompareOp = '>=' | '<=' | '==' | '>' | '<';

export type FilterCategoryId =
  | 'all'
  | 'currency'
  | 'waystones'
  | 'uniques'
  | 'equipment'
  | 'jewels'
  | 'gems'
  | 'flasks'
  | 'league'
  | 'misc';

export interface NumericCondition {
  op: CompareOp;
  value: number;
}

export interface RarityCondition {
  op: CompareOp;
  value: 'Normal' | 'Magic' | 'Rare' | 'Unique';
}

export interface ExplicitModCondition {
  op: CompareOp;
  count: number;
  mods: string[];
}

export interface FilterConditions {
  classes?: string[];
  classExact?: boolean;
  baseTypes?: string[];
  baseTypeExact?: boolean;
  rarity?: RarityCondition;
  explicitMods?: ExplicitModCondition;

  // Numeric PoE2 1.0 conditions
  itemLevel?: NumericCondition;
  areaLevel?: NumericCondition;
  dropLevel?: NumericCondition;
  quality?: NumericCondition;
  stackSize?: NumericCondition;
  sockets?: NumericCondition;
  waystoneTier?: NumericCondition;
  unidentifiedItemTier?: NumericCondition;
  gemLevel?: NumericCondition;
  baseArmour?: NumericCondition;
  baseEvasion?: NumericCondition;
  baseEnergyShield?: NumericCondition;
  width?: NumericCondition;
  height?: NumericCondition;
  corruptedMods?: NumericCondition;

  // Boolean flags
  corrupted?: boolean;
  twiceCorrupted?: boolean;
  identified?: boolean;
  fracturedItem?: boolean;
  mirrored?: boolean;
  anyEnchantment?: boolean;
  isVaalUnique?: boolean;
  hasVaalUniqueMod?: boolean;

  // Lossless passthrough for unrecognized directives in imported 3rd-party filters
  rawExtraConditions: string[];
}

export interface MinimapIconStyle {
  enabled: boolean;
  size: 0 | 1 | 2;
  color: string;
  shape: string;
}

export interface PlayEffectStyle {
  enabled: boolean;
  color: string;
  temp: boolean;
}

export interface AlertSoundStyle {
  enabled: boolean;
  id: string;
  volume: number;
  positional?: boolean;
}

export interface CustomSoundStyle {
  enabled: boolean;
  path: string;
  volume: number;
  optional: boolean;
}

export interface FilterStyle {
  textColor?: RgbaTuple;
  bgColor?: RgbaTuple;
  borderColor?: RgbaTuple;
  fontSize?: number;
  minimapIcon?: MinimapIconStyle;
  playEffect?: PlayEffectStyle;
  alertSound?: AlertSoundStyle;
  customSound?: CustomSoundStyle;
  disableDropSound?: boolean;
}

export interface VisualFilterRule {
  id: string;
  action: FilterRuleAction;
  enabled: boolean;
  continueFlow: boolean;
  category: Exclude<FilterCategoryId, 'all'>;
  group: string;
  title: string;
  comment: string;
  leadingComments: string[];
  conditions: FilterConditions;
  style: FilterStyle;
}

export interface CatalogClassItem {
  en: string;
  cn: string;
}

export interface CatalogBaseItem {
  name_en: string;
  name_cn: string;
  category: string;
  req_level: number;
  attr: string;
  en_valid?: boolean;
  cn_valid?: boolean;
}

export interface BuiltinSoundItem {
  id: string;
  label: string;
}

export interface VoiceCueItem {
  id: string;
  file: string;
  label_cn: string;
  category?: string;
  tier?: string;
}

export interface CustomSoundEntry {
  filename: string;
  label: string;
  ext: string;
  size_bytes: number;
  voice_file: string;
}

export interface MarketPriceEntry {
  name_en: string;
  name_cn: string;
  category: string;
  divine: number;
  chaos: number;
  exalted: number;
  price_source?: string;
}

export interface SandboxDropSample {
  id: string;
  name_en: string;
  name_cn: string;
  class_en: string;
  rarity: 'Normal' | 'Magic' | 'Rare' | 'Unique';
  ilvl: number;
  area_level?: number;
  stack: number;
  waystone_tier: number;
  unid_tier: number;
  sockets: number;
  quality: number;
  gem_level?: number;
  base_es?: number;
  corrupted: boolean;
  identified?: boolean;
  explicit_mods?: string[];
}

export interface StudioCatalog {
  classes: CatalogClassItem[];
  enToCn: Record<string, string>;
  cnToEn: Record<string, string>;
  bases: CatalogBaseItem[];
  builtinSounds: BuiltinSoundItem[];
  voiceCues: VoiceCueItem[];
  sandboxDrops: SandboxDropSample[];
}

export interface StyleCluster {
  key: string;
  label: string;
  sampleTitle: string;
  style: Pick<FilterStyle, 'textColor' | 'bgColor' | 'borderColor' | 'fontSize' | 'minimapIcon' | 'playEffect'>;
  ruleIds: string[];
}

export interface LocalSimResult {
  matched: boolean;
  action: FilterRuleAction;
  matchedRuleIds: string[];
  matchedIndices: number[];
  finalRuleTitle: string;
  fontSize: number;
  textColor?: RgbaTuple;
  bgColor?: RgbaTuple;
  borderColor?: RgbaTuple;
  minimapIcon?: MinimapIconStyle;
  playEffect?: PlayEffectStyle;
  soundLabel: string;
  trace: string[];
}

export interface ModOptionItem {
  id: string;
  name: string;
  text: string;
  affixType: 'prefix' | 'suffix';
  category: string;
  maxIlvl: number;
  tierCount: number;
}

export interface FilterStudioAdapter {
  platform: 'desktop' | 'web';
  realm: 'global' | 'cn';
  d2e: number;
  d2c: number;
  marketItems: MarketPriceEntry[];
  voicePackId: string;
  presetId: string;
  themeId: string;
  wegameTrapDetected?: boolean;
  wegameTrapMessage?: string;

  loadCatalog(): Promise<StudioCatalog>;
  loadPresetFilterText(presetId: string, themeId: string, voicePackId: string, compatPricePatch: boolean): Promise<{
    filterText: string;
    marketStatus?: string;
  }>;
  importLocalFile?(restyle?: boolean): Promise<{
    filterText: string;
    filename: string;
    importId?: number;
    bundledCount?: number;
    choices?: string[];
    filePath?: string;
    summary?: string;
  } | null>;
  importArchiveEntry?(filePath: string, entryIndex: number, restyle?: boolean): Promise<{
    filterText: string;
    filename: string;
    importId?: number;
    bundledCount?: number;
    summary?: string;
  } | null>;
  saveOrInstallFilter(params: {
    filterText: string;
    filename: string;
    voicePackId: string;
    soundMode: 'voice' | 'builtin';
    exportOnly: boolean;
    importId?: number;
  }): Promise<{ ok: boolean; message: string; cancelled?: boolean }>;
  lintFilter?(filterText: string): Promise<{ valid: boolean; error_count: number; warning_count: number; rule_count: number; diagnostics?: any[] }>;
  auditionVoiceCue(packId: string, cueId: string): Promise<void>;
  listCustomSounds?(): Promise<CustomSoundEntry[]>;
  importCustomSound?(): Promise<{ sound: CustomSoundEntry; sounds: CustomSoundEntry[] } | null>;
  deleteCustomSound?(filename: string): Promise<CustomSoundEntry[]>;
  auditionCustomSound?(filename: string): Promise<void>;
  queryAffixMods(categorySlug: string, searchText: string): Promise<ModOptionItem[]>;
  migrateWeGameTrap?(): Promise<{ ok: boolean; message: string }>;
  shareToCommunity?(filterText: string, title: string, summary: string): Promise<{ ok: boolean; shareId?: string; message: string }>;
  onRealmSwitch?(realm: 'global' | 'cn'): void;
  onVoicePackChange?(packId: string): void;
  onToast(message: string, kind?: 'ok' | 'err' | 'info'): void;
}
