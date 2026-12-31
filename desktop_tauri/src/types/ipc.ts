// ============================================================================
// PoE2 Lab v3.0 — Strongly Typed IPC Contracts (100% aligned with Track D & E)
// ============================================================================

export type Realm = 'global' | 'cn';
export type CnCopyAction = 'off' | 'price' | 'farm';

export interface HotkeyStats {
  ok: boolean;
  dll_loaded: boolean;
  stats?: { hook_alive: number; enabled: number; game_only: number; intercepted_count: number };
  system_mode: boolean;
  system_running: boolean;
  system_active: boolean;
  system_registered: number;
  last_game_count?: number | null;
  game_higher?: boolean | null;
  system_conflicts: string[];
  system_triggered: number;
  last_error: string;
  last_action: string;
}

export interface PriceCheckRequestPayload {
  raw_text: string;
  cursor_x: number;
  cursor_y: number;
  source: string;
  request_id?: number;
  error?: string;
}

export type OverlayLabel =
  | 'ticker_overlay'
  | 'watchlist_overlay'
  | 'expedition_overlay'
  | 'price_popup'
  | 'market_overlay'
  | 'hud_overlay';

export interface LivePriceTickerConfig {
  enabled: boolean;
  mode: 'compact' | 'detailed' | 'minimal' | string;
  pinned_items: string[];
  opacity: number;
  scale: number;
  click_through: boolean;
  orientation: 'horizontal' | 'vertical' | string;
  x: number;
  y: number;
  only_in_game: boolean;
}

export interface WatchlistGroup {
  id: string;
  name: string;
  items: string[];
}

export interface LivePriceWatchlistConfig {
  enabled: boolean;
  groups: WatchlistGroup[];
  pinned_items: string[];
  refresh_minutes_global: number;
  refresh_minutes_cn: number;
}

export interface CustomFontConfig {
  mode: 'default' | 'preset' | 'custom' | string;
  preset_id: string;
  family_name: string;
  local_path: string;
  scale_enabled?: boolean | null;
  ui_scale: number;
  tooltip_scale: number;
  quad_stash_scale?: number;
  line_spacing: number;
  pseudo_sc: boolean;
}

export interface CustomPriceItemEntry {
  value: number;
  unit: 'D' | 'C' | 'E' | string;
  name_cn: string;
  name_en: string;
  category: string;
  custom: boolean;
  updated_at: number;
}

export interface RealmCustomPrices {
  enabled: boolean;
  de_rate: number;
  dc_rate: number;
  global_mult: number;
  category_mults: Record<string, number>;
  items: Record<string, CustomPriceItemEntry>;
  updated_at: number;
}

export interface AppConfig {
  realm: Realm;
  server_url: string;
  global_league: string;
  cn_league: string;
  cn_poesessid: string;
  global_poesessid: string;
  account_name_global: string;
  account_name_cn: string;
  cn_de_rate: number;
  cn_mult: number;
  trade_net_mode: string;
  trade_proxy_url: string;
  trade_prefer_ipv4: boolean;
  trade_cloud_fallback: boolean;
  client_txt_path: string;
  client_txt_path_global: string;
  client_txt_path_cn: string;
  poe2_game_dir: string;
  poe2_game_dir_global: string;
  poe2_game_dir_cn: string;
  hotkeys_enabled: boolean;
  hotkeys_game_only: boolean;
  cn_system_hotkeys: boolean;
  cn_copy_action: CnCopyAction;
  auto_elevate_admin: boolean;
  hotkeys: Record<string, string>;
  always_on_top: boolean;
  opacity: number;
  popup_mode: boolean;
  popup_opacity: number;
  popup_auto_hide: boolean;
  popup_width?: number;
  popup_height?: number;
  popup_pinned?: boolean;
  popup_x?: number | null;
  popup_y?: number | null;
  hud_visible: boolean;
  hud_locked: boolean;
  hud_opacity: number;
  hud_layout: string;
  hud_pos: [number, number];
  hud_fields: Record<string, boolean>;
  auth_token: string;
  auth_username: string;
  cloud_last_sync: string;
  price_patch_options: Record<string, any>;
  price_patch_last_meta: Record<string, any>;
  onboarding_completed: boolean;
  live_price_ticker: LivePriceTickerConfig;
  live_price_watchlist: LivePriceWatchlistConfig;
  custom_font: CustomFontConfig;
  vfx_profile: string;
  filter_preset_id: string;
  filter_theme_id: string;
  filter_voice_pack: string;
  filter_appearance: Record<string, any>;
  expedition_bd_avoid: string[];
  [key: string]: any;
}

export interface GameInstallation {
  path: string;
  realm: string;
  client_type?: 'official' | 'steam' | 'epic' | 'wegame' | 'unknown' | string;
  launcher: string;
  launcher_label?: string;
  storage_mode?: 'ggpk' | 'bundles2' | 'unknown' | string;
  client_txt?: string | null;
  cn_version?: string | null;
  has_bundles2: boolean;
}

export interface ProcessGuardStatus {
  running: boolean;
  matched_processes: string[];
  target_dir?: string | null;
}

export interface ActiveMapRun {
  run_id: string;
  zone: string;
  zone_cn: string;
  tier: number;
  start_time: string;
  start_ts: number;
  elapsed_sec: number;
  deaths: number;
}

export interface MapRunRecord {
  run_id: string;
  zone: string;
  zone_cn: string;
  tier: number;
  start_time: string;
  duration_sec: number;
  portals: number;
  deaths: number;
  whispers: number;
  area_level: number;
}

export interface WhisperEvent {
  id: string;
  time: string;
  ts: number;
  sender: string;
  message: string;
  is_trade: boolean;
  direction: 'buy' | 'sell' | string;
  item?: string | null;
  price_amount?: number | null;
  price_currency?: string | null;
}

export interface FarmQuote {
  name: string;
  quantity: number;
  unit_ex: number | null;
  source: string;
  reason: string;
}

export interface FarmPreview {
  token: string;
  quotes: FarmQuote[];
  updated_at: string;
  source: string;
}

export interface FarmCommitRow {
  index: number;
  quantity: number;
  unit_ex: number | null;
}

export interface FarmEntry extends FarmQuote {
  id: string;
  run_id: string;
  kind: 'loot' | 'cost';
  at: number;
}

export interface FarmSummary {
  scope: string;
  revision?: number;
  entries_omitted?: boolean;
  entries: FarmEntry[];
  income_ex: number;
  cost_ex: number;
  net_ex: number;
  d2e: number | null;
  ex_per_hour: number | null;
  net_div: number | null;
  div_per_hour: number | null;
  unpriced: number;
  priced: number;
  elapsed_sec: number;
  updated_at: string;
  source: string;
  warning: string;
}

export interface LogSnapshot {
  realm: string;
  league: string;
  session_id: string;
  status: 'live' | 'idle' | 'missing' | 'offline' | 'error';
  sampled_at: number;
  farm: FarmSummary;
  watching: boolean;
  path: string;
  detected_paths: string[];
  current_zone: string;
  zone_start_ts?: number;
  in_map: boolean;
  active_run?: ActiveMapRun | null;
  run_count: number;
  total_map_sec?: number;
  avg_sec: number;
  fast_sec: number;
  maps_per_hour: number;
  hideout_sec: number;
  hideout_pct: number;
  total_deaths: number;
  detected_character: string;
  trade_whisper_count: number;
  recent_runs: MapRunRecord[];
  recent_whispers: WhisperEvent[];
}

export interface AuthState {
  authenticated: boolean;
  logged_in: boolean;
  checked: boolean;
  user?: {
    username?: string;
    email?: string;
    is_vip?: boolean;
    tier?: string;
    [k: string]: any;
  } | null;
  quota?: {
    text_remaining?: number;
    text_limit?: number;
    vision_remaining?: number;
    vision_limit?: number;
    [k: string]: any;
  } | null;
  notifications?: { unread_count?: number; [k: string]: any };
  bonus_text_quota: number;
  bonus_vision_quota: number;
  badges: any[];
  equipped_badge: string;
  equipped_badge_label: string;
}

export interface PoesessidCapturedEvent {
  realm: string;
  masked: string;
  valid: boolean;
  leagues_count: number;
  message: string;
}

export interface MarketItemRow {
  id?: string;
  aliases?: string[];
  price_basis?: string;
  latest_datetime?: string;
  updated_at?: string;
  stale?: boolean;
  name_en: string;
  name_cn: string;
  category?: string;
  divine: number;
  chaos: number;
  exalted: number;
  change_24h?: number;
  price_source?: string;
  sample_count?: number;
  sampled_at?: number;
  realm?: string;
  league?: string;
  is_custom?: boolean;
  suppressed?: boolean;
}

export interface MarketUpdatedPayload {
  source: 'poe.ninja' | 'poecurrency.top' | 'cn_live_api' | 'unavailable';
  source_mode?: 'public' | 'validated' | '';
  available: boolean;
  stale: boolean;
  cached_item_count?: number;
  realm: Realm | string;
  league: string;
  updated_at: string;
  d2e: number;
  d2c: number;
  is_custom_rate: boolean;
  item_count: number;
  items: MarketItemRow[];
  ticker_items: MarketItemRow[];
  watchlist_items: MarketItemRow[];
}

export interface AffinityEntry {
  en: string;
  cn: string;
  tier: string;
  tag: string;
  steps: string[];
  stat_id: string;
}

export interface ParsedModLine {
  raw: string;
  clean: string;
  display_cn?: string;
  kind: string;
  display_source?: string | null;
  source_hint?: string | null;
  affix?: string | null;
  tier?: number | null;
  roll_val?: number | null;
  value_grade: 'S' | 'A' | 'B' | 'C' | string;
  stat_id?: string | null;
  stat_text_cn?: string | null;
  stat_inverted?: boolean;
  affinity?: AffinityEntry | null;
}

export interface InstantMarketEstimate {
  name_cn: string;
  name_en: string;
  unit_divine: number;
  unit_chaos: number;
  unit_exalted: number;
  total_divine: number;
  total_chaos: number;
  total_exalted: number;
  stack_size: number;
  price_source: string;
}

export interface ParsedClipboardItem {
  ok: boolean;
  error?: string | null;
  raw_cleaned: string;
  item_class: string;
  rarity: string;
  name: string;
  name_en?: string;
  name_cn?: string;
  base_type: string;
  base_type_en?: string;
  base_type_cn?: string;
  trade2_category: string;
  is_cn: boolean;
  ilvl: number;
  quality: number;
  stack_size: number;
  stack_max: number;
  sockets: number;
  corrupted: boolean;
  unidentified: boolean;
  gem_level: number;
  area_level: number;
  instant_price?: InstantMarketEstimate | null;
  local_stats: {
    pdps: number;
    edps: number;
    cdps: number;
    total_dps: number;
    aps: number;
    reload_time: number;
    crit: number;
    armour: number;
    evasion: number;
    energy_shield: number;
    block: number;
    spirit: number;
  };
  waystone_tier: number;
  waystone_stats: {
    iir: number;
    packsize: number;
    rare_monsters: number;
    drop_chance: number;
    magic_monsters: number;
    revives?: number | null;
  };
  tablet_uses: number;
  tablet_canonical_en?: string | null;
  tablet_canonical_cn?: string | null;
  implicits: ParsedModLine[];
  explicits: ParsedModLine[];
  fractured: ParsedModLine[];
  enchants: ParsedModLine[];
  affinities: AffinityEntry[];
}

export interface ListingModDetail {
  cn: string;
  en?: string;
  kind: string;
  display_source?: string | null;
  affix?: string | null;
  tier?: number | null;
  stat_id?: string | null;
}

export interface ListingItemCard {
  trade2_category?: string;
  rarity: string;
  ilvl: number;
  quality: number;
  corrupted: boolean;
  sockets: number;
  fractured_item: boolean;
  desecrated: boolean;
  open_prefixes?: number | null;
  open_suffixes?: number | null;
  props: string[];
  enchants: string[];
  implicits: string[];
  fractured: string[];
  explicits: string[];
  runes: string[];
  mod_details: ListingModDetail[];
}

export interface TradeListingRow {
  id: string;
  account: string;
  character: string;
  online_status: string;
  icon: string;
  fee: number;
  /** Local handle; the seller's travel token never leaves the Rust client. */
  travel_id?: string;
  travel_ready?: boolean;
  price_amount: number;
  price_currency: string;
  exalted_eq: number;
  divine_eq: number;
  indexed: string;
  is_instant: boolean;
  suspect: boolean;
  suspect_reason: string;
  item_name_cn: string;
  item_type_cn: string;
  item_name_en: string;
  item_type_en: string;
  item_card?: ListingItemCard;
  whisper: string;
}

export interface HistogramBucket {
  label: string;
  count: number;
  min_ex: number;
  max_ex: number;
}

export interface DenoisedPriceSummary {
  sample_count: number;
  clean_count: number;
  suspect_count: number;
  fair_min_ex: number;
  fair_median_ex: number;
  fair_max_ex: number;
  sell_fast?: string | null;
  sell_normal?: string | null;
  sell_patient?: string | null;
  histogram: HistogramBucket[];
}

export interface TradeSearchResult {
  ok: boolean;
  error?: string;
  warning?: string;
  realm?: Realm;
  league?: string;
  query_id?: string;
  portal_url?: string;
  total?: number;
  via_relay?: boolean;
  d2e?: number;
  d2c?: number;
  listings?: TradeListingRow[];
  summary?: DenoisedPriceSummary;
}

export interface PatchProgressEvent {
  stage: string;
  percent: number;
  message: string;
}

export interface PatchBackupEntry {
  name: string;
  path: string;
  size_bytes: number;
  file_count: number;
}

// Loot Filter Engine types
export type FilterPresetId =
  | 'campaign'
  | 'early_maps'
  | 'mid_maps'
  | 'speed_farm'
  | 'endgame_mf_5e'
  | 'uber_divine_10e'
  | 'craft_bases'
  | 'league_mechanic';

export type FilterThemeId =
  | 'obsidian_gold'
  | 'neon_loot'
  | 'morandi_eye'
  | 'emerald_minimal'
  | 'sakura_pastel'
  | 'colorblind_high_contrast';

export type BoxSizePreset = 'compact' | 'standard' | 'comfort_large' | 'elder_xl';
export type IconStrategy = 'all' | 'mid_high' | 'jackpot_only' | 'none';

export interface TierAppearance {
  text_color: [number, number, number, number];
  border_color: [number, number, number, number];
  bg_color: [number, number, number, number];
  font_size: number;
  icon_enabled: boolean;
  icon_size: number; // 0 Large | 1 Medium | 2 Small
  icon_color: string;
  icon_shape: string;
  beam_mode: 'permanent' | 'temp' | 'none' | string;
  beam_color: string;
  builtin_sound_id?: number | null;
  /** 'auto', 'none', 'builtin', or a bundled poe2lab_* cue ID. */
  sound_choice?: string;
  /** Empty inherits the global voice; otherwise a bundled pack ID. */
  sound_pack?: string;
}

export interface FilterStrategy {
  focus: '' | 'sailing' | 'expedition';
  locked_bases: string[];
  hidden_bases: string[];
  strict_hide_unknown: boolean;
}

export interface FilterAppearanceConfig {
  theme: FilterThemeId;
  box_size_preset: BoxSizePreset;
  font_size_offset: number;
  font_size_min_floor: number;
  jackpot_boost: number;
  icon_strategy: IconStrategy;
  voice_pack_id: string;
  sound_volume: number;
  compat_price_patch: boolean;
  strategy?: FilterStrategy;
  tiers: Record<string, TierAppearance>;
  /** UI-only preferences kept across theme changes. */
  pinned?: string[];
}

export interface VoicePackMeta {
  id: string;
  name: string;
  short_name?: string;
  badge?: string;
  style_desc: string;
}

export interface FilterPresetMeta {
  id: FilterPresetId;
  slug: string;
  name: string;
  description: string;
  min_exalted_cutoff: number;
  recommended_ilvl: number;
}

export interface FilterThemeMeta {
  id: FilterThemeId;
  slug: string;
  name: string;
  description: string;
  default_box_size: BoxSizePreset;
}

// Font, INI & VFX types
export interface SystemFontEntry {
  display_name: string;
  file_path: string;
  extension: string;
  size_bytes: number;
}

export interface FontMetricsInfo {
  family_name_en: string;
  family_name_zh: string;
  sfnt_flavor: string;
  num_tables: number;
  num_glyphs: number;
  units_per_em: number;
  win_height_ratio: number;
  cjk_glyph_count: number;
  total_mapped_codepoints: number;
  oversized_chat_icon_warning: boolean;
  warning_message?: string | null;
  recommended_item_popup_line_spacing: number;
  recommended_size_compensation: number;
}

export interface Poe2IniPerfConfig {
  preset: 'balanced' | 'high_fps' | 'ultra_potato_juiced' | 'custom';
  use_dynamic_particle_culling2: boolean;
  framerate_limit_enabled: boolean;
  framerate_limit: number;
  background_framerate_limit_enabled: boolean;
  background_framerate_limit: number;
  engine_multithreading_mode: string;
  hide_all_filtered_ground_items: boolean;
  light_quality: number;
  screenspace_effects: number;
  time_manipulation_effects: boolean;
  reduce_user_interface_animations: boolean;
  show_enemy_mini_life_bars: boolean;
  show_ally_mini_life_bars: boolean;
}

export interface VfxBdSkillPreset {
  id: string;
  name: string;
  summary: string;
  target_path_prefixes: string[];
  recommended_density: number;
}

// Expedition Advisor types
export interface ExpeditionRuneDef {
  key: string;
  game_name?: string;
  is_rare: boolean;
  zh: string;
  tw: string;
  en: string;
  desc: string;
  tier: 'S' | 'A' | 'B' | 'TRAP' | string;
  loot_score: number;
  danger_score: number;
}

export interface RankedRemnantDecision {
  card_id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  status: 'RECOMMENDED' | 'CAUTION' | 'FORBIDDEN';
  rank?: number | null;
  cumulative_score: number;
  matched_loot_mods: string[];
  matched_danger_mods: string[];
  badge_text: string;
  tactical_reason: string;
}

export interface ExpeditionBoardPlan {
  decisions: RankedRemnantDecision[];
  safe_detonation_order: string[];
  forbidden_card_ids: string[];
  placement_summary: string;
  warnings?: string[];
}

export interface ExpeditionIsland {
  id: string;
  grade: string;
  name: string;
  detail: string;
  digs: number;
}

export interface ExpeditionResult {
  mode?: 'local_vision' | 'offline_text';
  plan: ExpeditionBoardPlan;
  rune_report: RuneAdvisorReport | null;
  timestamp: string;
}

export interface RuneAdvisorReport {
  warnings?: string[];
  resolved_runes: ExpeditionRuneDef[];
  priority_order: string[];
  synergy_combos: Array<{
    combo_name: string;
    grade: string;
    matched_runes: string[];
    advice: string;
  }>;
  lethal_traps: Array<{
    combo_name: string;
    grade: string;
    matched_runes: string[];
    advice: string;
  }>;
  overall_grade: string;
  aldur_saga_advice?: {
    should_invest: boolean;
    verdict: string;
    reason: string;
  } | null;
}

// Affix Encyclopedia types
export interface AffixQuery {
  category?: string | null;
  attribute_variant: 'all' | 'str' | 'dex' | 'int' | 'str_dex' | 'str_int' | 'dex_int';
  tags: string[];
  source: 'all' | 'base' | 'essence' | 'desecrated' | 'rune';
  ilvl_bracket: 'all' | 'lv1_to45' | 'lv46_to65' | 'lv66_to75' | 'lv76_to81' | 'lv82_plus';
  max_ilvl?: number | null;
  affix_type?: string | null;
  search_text?: string | null;
  sort_by: 'weight_share_desc' | 'ilvl_desc' | 'ilvl_asc' | 'tier_count_desc' | 'name_asc';
}

export interface AffixTierRow {
  tier_rank: number;
  name: string;
  level: number;
  text: string;
  weight: number;
  weight_share_pct: number;
}

export interface AffixFamilySummary {
  family_id: string;
  category: string;
  category_slug: string;
  attribute_variant: string;
  source: string;
  affix_type: string;
  mod_family: string;
  top_tier_text: string;
  tier_count: number;
  min_ilvl: number;
  max_ilvl: number;
  total_weight: number;
  weight_share_pct: number;
  tags: string[];
  tiers: AffixTierRow[];
}

export interface AffixQueryResponse {
  total_matching_families: number;
  total_matching_tiers: number;
  pool_total_weight: number;
  categories: string[];
  tag_facets: Array<{ tag: string; family_count: number; tier_count: number }>;
  families: AffixFamilySummary[];
}

export interface CommunityShareItem {
  share_code: string;
  title: string;
  category: string;
  realm: string;
  author?: string;
  summary?: string;
  likes?: number;
  imports?: number;
  created_at?: string;
  tags?: string[];
  payload?: any;
}
