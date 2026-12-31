//! Thread-safe persistent configuration store for PoE2 Lab Overlay v3.
//!
//! - Stores strictly locally at `%APPDATA%\PoE2LabOverlay\config.json` (never uploads POESESSID).
//! - 100% backwards-compatible with v2 `config.json` keys via `#[serde(default)]` + `#[serde(flatten)]`.
//! - Adds v3 configuration blocks: `onboarding_completed`, `live_price_ticker`,
//!   `live_price_watchlist`, `custom_font`, `vfx_profile`, `filter_preset_id`,
//!   `filter_theme_id`, `filter_voice_pack`, `filter_appearance`, `expedition_bd_avoid`.
//! - Atomic persistence via `<config>.<pid>.<seq>.tmp` + rename.

use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, RwLock};

pub const APP_VERSION: &str = env!("CARGO_PKG_VERSION");
pub const APP_NAME: &str = "PoE2LabOverlay";
pub const DEFAULT_SERVER_URL: &str = "https://poe2lab.cc";

static SAVE_SEQ: AtomicU64 = AtomicU64::new(1);

pub fn get_data_dir() -> PathBuf {
    let base = std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("USERPROFILE").map(PathBuf::from))
        .or_else(|| std::env::var_os("HOME").map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("."));
    let dir = base.join(APP_NAME);
    let _ = fs::create_dir_all(&dir);
    dir
}

pub fn get_config_path() -> PathBuf {
    get_data_dir().join("config.json")
}

pub fn get_market_cache_path() -> PathBuf {
    get_data_dir().join("market_cache.json")
}

const BUNDLE_TOOL: &str = "poe2lab_bundle_tool.exe";

// Legacy %APPDATA% hotfix/assets writers can successfully modify the client
// and still omit fields required by the v3 readback contract. Do not try
// alternate copies when the paired executable is missing or mismatched.
fn paired_writer(root: &Path) -> Result<PathBuf, String> {
    use sha2::{Digest, Sha256};
    let path = root.join("resources").join(BUNDLE_TOOL);
    let mut file = fs::File::open(&path).map_err(|err| match err.kind() {
        std::io::ErrorKind::NotFound => {
            "缺少配套的补丁写入器，请将整个工具包解压到新目录，保留 resources 文件夹。"
        }
        _ => "打开配套的补丁写入器失败，请检查工具目录权限。",
    })?;
    let mut sha = Sha256::new();
    std::io::copy(&mut file, &mut sha)
        .map_err(|_| "读取配套的补丁写入器失败，请检查工具目录权限。")?;
    if format!("{:x}", sha.finalize()) != env!("POE2LAB_WRITER_SHA256") {
        return Err("补丁写入器与主程序版本不匹配，已停止操作。请将同一版本的完整工具包解压到新目录。".into());
    }
    Ok(path)
}

pub(crate) fn get_bundle_tool_exe() -> Result<PathBuf, String> {
    #[cfg(any(test, debug_assertions))]
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    #[cfg(not(any(test, debug_assertions)))]
    let root = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(Path::to_owned))
        .ok_or("读取工具安装目录失败。")?;
    paired_writer(&root)
}

/// Locate a runtime resource file across hotfix, bundled resources, executable dir, and dev fallbacks.
pub fn find_resource_file(filename: &str) -> Option<PathBuf> {
    // The packaged self-test must validate the exact same executable as IPC.
    if filename.eq_ignore_ascii_case(BUNDLE_TOOL) {
        return get_bundle_tool_exe().ok();
    }
    let mut candidates: Vec<PathBuf> = Vec::new();

    if let Some(appdata) = std::env::var_os("APPDATA") {
        let hf = PathBuf::from(appdata).join(APP_NAME).join("hotfix");
        candidates.push(hf.join("assets").join(filename));
        candidates.push(hf.join(filename));
    }

    if let Ok(exe) = std::env::current_exe() {
        if let Some(exe_dir) = exe.parent() {
            candidates.push(exe_dir.join("resources").join(filename));
            candidates.push(exe_dir.join("assets").join(filename));
            candidates.push(exe_dir.join(filename));
            candidates.push(exe_dir.join("_internal").join("assets").join(filename));
        }
    }

    #[cfg(any(test, debug_assertions))]
    {
        let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        candidates.push(manifest_dir.join("resources").join(filename));
        candidates.push(manifest_dir.join(filename));
        if let Some(repo_root) = manifest_dir.parent().and_then(|p| p.parent()) {
            candidates.push(repo_root.join("overlay_desktop").join("assets").join(filename));
            candidates.push(repo_root.join("overlay_desktop").join(filename));
        }
    }

    candidates.into_iter().find(|p| p.is_file())
}

// ============================================================================
// v3 Typed Sub-Configs
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct LivePriceTickerConfig {
    pub enabled: bool,
    /// Display density: "compact" | "detailed" | "minimal"
    pub mode: String,
    pub pinned_items: Vec<String>,
    pub opacity: f64,
    pub scale: f64,
    pub click_through: bool,
    /// Layout direction: "horizontal" | "vertical"
    pub orientation: String,
    pub x: i32,
    pub y: i32,
    pub only_in_game: bool,
}

impl Default for LivePriceTickerConfig {
    fn default() -> Self {
        Self {
            enabled: false,
            mode: "compact".to_string(),
            pinned_items: vec![
                "Divine Orb".to_string(),
                "Chaos Orb".to_string(),
                "Mirror of Kalandra".to_string(),
                "Hinekora's Lock".to_string(),
                "Omen of Whittling".to_string(),
                "Orb of Annulment".to_string(),
            ],
            opacity: 0.86,
            scale: 1.0,
            click_through: true,
            orientation: "horizontal".to_string(),
            x: 24,
            y: 18,
            only_in_game: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct WatchlistGroup {
    pub id: String,
    pub name: String,
    pub items: Vec<String>,
}

impl Default for WatchlistGroup {
    fn default() -> Self {
        Self {
            id: "core".to_string(),
            name: "核心通货".to_string(),
            items: Vec::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct LivePriceWatchlistConfig {
    pub enabled: bool,
    pub groups: Vec<WatchlistGroup>,
    pub pinned_items: Vec<String>,
    /// Allowed: 5 | 15 | 30 | 60 (default 15)
    pub refresh_minutes_global: u32,
    /// Allowed: 15 | 30 | 60 (default 30)
    pub refresh_minutes_cn: u32,
}

impl Default for LivePriceWatchlistConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            groups: vec![
                WatchlistGroup {
                    id: "currency".to_string(),
                    name: "核心通货".to_string(),
                    items: vec![
                        "Divine Orb".to_string(),
                        "Chaos Orb".to_string(),
                        "Exalted Orb".to_string(),
                        "Mirror of Kalandra".to_string(),
                        "Hinekora's Lock".to_string(),
                        "Orb of Annulment".to_string(),
                        "Fracturing Orb".to_string(),
                        "Perfect Jeweller's Orb".to_string(),
                    ],
                },
                WatchlistGroup {
                    id: "omens".to_string(),
                    name: "高阶预兆".to_string(),
                    items: vec![
                        "Omen of Whittling".to_string(),
                        "Omen of Light".to_string(),
                        "Omen of Sinistral Erasure".to_string(),
                        "Omen of Dextral Erasure".to_string(),
                    ],
                },
                WatchlistGroup {
                    id: "endgame".to_string(),
                    name: "终局碑牌".to_string(),
                    items: vec![
                        "Breach Tablet".to_string(),
                        "Ritual Tablet".to_string(),
                        "Delirium Tablet".to_string(),
                        "Expedition Tablet".to_string(),
                        "Overseer Tablet".to_string(),
                    ],
                },
            ],
            pinned_items: vec![
                "Divine Orb".to_string(),
                "Chaos Orb".to_string(),
                "Mirror of Kalandra".to_string(),
                "Omen of Whittling".to_string(),
            ],
            refresh_minutes_global: 15,
            refresh_minutes_cn: 30,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct CustomFontConfig {
    /// "default" | "preset" | "custom"
    pub mode: String,
    pub preset_id: String,
    pub family_name: String,
    pub local_path: String,
    /// Independent toggle for UISettings pure-numeric font scaling (`None` = auto when scaled).
    #[serde(default)]
    pub scale_enabled: Option<bool>,
    pub ui_scale: f64,
    pub tooltip_scale: f64,
    pub quad_stash_scale: f64,
    pub line_spacing: f64,
    pub pseudo_sc: bool,
}

impl Default for CustomFontConfig {
    fn default() -> Self {
        Self {
            mode: "default".to_string(),
            preset_id: "cn_serif".to_string(),
            family_name: String::new(),
            local_path: String::new(),
            scale_enabled: None,
            ui_scale: 1.0,
            tooltip_scale: 1.0,
            quad_stash_scale: 1.0,
            line_spacing: 1.2,
            pseudo_sc: false,
        }
    }
}

// ============================================================================
// Root AppConfig (v2 Backwards-Compatible + Full v3 Fields)
// ============================================================================

pub fn default_hotkeys() -> HashMap<String, String> {
    let mut m = HashMap::new();
    for (k, v) in [
        ("price_check", "Ctrl+D"),
        ("market_search", "Alt+S"),
        ("watchlist_toggle", "Alt+M"),
        ("map_hud", "Alt+H"),
        ("expedition_overlay", "Alt+F"),
        ("ground_scan", "Alt+G"),
        ("snip_appraise", "Alt+X"),
        ("compare_gear", "Alt+E"),
        ("campaign", "Alt+C"),
        ("stash_scan", "Alt+V"),
        ("hud_lock", "Alt+L"),
        ("bag_overlay", "Alt+B"),
        ("bag_list_next", "F2"),
        ("hideout", "F5"),
        ("reload_filter", "F6"),
        ("toggle_show", "F9"),
    ] {
        m.insert(k.to_string(), v.to_string());
    }
    m
}

pub fn default_hud_fields() -> HashMap<String, bool> {
    let mut m = HashMap::new();
    for k in [
        "zone", "timer", "runs", "avg", "mph", "cost", "profit", "div_hr", "deaths", "whisper",
    ] {
        m.insert(k.to_string(), true);
    }
    m
}

pub fn default_price_patch_options() -> Value {
    serde_json::from_str(
        r#"{
        "include_global_zh": false,
        "global_zh_mode": "zh_cn_full",
        "global_zh_slot": "ja_jp",
        "global_zh_font": "cn_serif",
        "global_zh_subtitles": true,
        "preserve_base_names": false,
        "include_icon_overhaul": true,
        "include_uncut_gems": true,
        "icon_show_price": true,
        "icon_style": "banana_art",
        "include_currency": true,
        "include_uniques": true,
        "include_waystones": true,
        "include_map_hazards": true,
        "include_tablets": true,
        "include_tablet_base_prices": true,
        "include_tablet_affix_prices": true,
        "tablet_isolated_mode": true,
        "colorize_price_names": true,
        "colorize_tablet_affixes": true,
        "price_palette": {
            "low": "auto",
            "chaos": "auto",
            "high_chaos": "auto",
            "divine": "auto",
            "top_divine": "auto"
        },
        "unique_label_mode": "follow_style",
        "hide_chaos_self": false,
        "include_affix_tiers": true,
        "include_expedition_trials": true,
        "include_ocean_rumours": true,
        "include_expedition_runes": true,
        "expedition_rune_style": "banana_art",
        "include_minimap_boost": true,
        "include_item_purposes": true,
        "include_craft_bases": true,
        "include_arabic_numerals": true,
        "auto_sync_enabled": true,
        "auto_sync_interval_hours": 6,
        "csd_mode": "color_and_tag",
        "min_exalted": 0.0,
        "style": "prefix",
        "target_lang": "auto",
        "price_currency_cfg": {
            "preset": "dce",
            "enable_d": true,
            "enable_c": true,
            "enable_e": true,
            "d_min_d": 1.0,
            "c_min_c": 3.0,
            "label_style": "en",
            "label_d": "D",
            "label_c": "C",
            "label_e": "E",
            "divine_show_in": "auto"
        },
        "custom_prices": {
            "cn": {
                "enabled": true,
                "de_rate": 0,
                "dc_rate": 0,
                "global_mult": 1.0,
                "category_mults": {},
                "items": {},
                "updated_at": 0
            },
            "global": {
                "enabled": false,
                "de_rate": 0,
                "dc_rate": 0,
                "global_mult": 1.0,
                "category_mults": {},
                "items": {},
                "updated_at": 0
            }
        },
        "custom_rules": {
            "enabled": true,
            "build_preset": "default",
            "map_overrides": {},
            "gear_highlights": [],
            "expedition_overrides": {},
            "custom_keywords": []
        }
    }"#,
    )
    .expect("valid default price_patch_options json")
}

fn merge_price_patch_defaults(saved: Value) -> Value {
    let mut options = default_price_patch_options();
    // Seed the workshop's preferred keys before merging. Otherwise their defaults
    // mask legacy choices; explicit modern values in `saved` must still win.
    match saved["csd_config"]["mode"].as_str() {
        Some("value_only" | "color_only") => options["csd_mode"] = "value_only".into(),
        Some("line_only") => options["csd_mode"] = "line_only".into(),
        _ => {}
    }
    for (legacy, current) in [
        ("apply_tablet_isolation", "tablet_isolated_mode"),
        ("apply_icon_overhaul", "include_icon_overhaul"),
    ] {
        if let Some(enabled) = saved[legacy].as_bool() {
            options[current] = enabled.into();
        }
    }
    deep_merge_json(&mut options, saved);
    options
}

fn default_realm() -> String { "global".to_string() }
fn default_server_url() -> String { DEFAULT_SERVER_URL.to_string() }
fn default_global_league() -> String { "Conquerors of Wraeclast".to_string() }
fn default_cn_league() -> String { "瓦尔克拉斯征服者".to_string() }
fn default_cn_mult() -> f64 { 1.0 }
fn default_trade_net_mode() -> String { "auto".to_string() }
fn default_true() -> bool { true }
fn default_cn_copy_action() -> String { "off".into() }
fn default_opacity() -> f64 { 0.96 }
fn default_popup_opacity() -> f64 { 0.91 }
fn default_hud_opacity() -> f64 { 0.84 }
fn default_hud_layout() -> String { "horizontal".to_string() }
fn default_hud_pos() -> [i32; 2] { [24, 96] }
fn default_strategy() -> String { "breach_juiced".to_string() }
fn default_pob_class() -> String { "锐眼".to_string() }
fn default_pob_skill() -> String { "闪电箭".to_string() }
fn default_pob_level() -> u32 { 90 }
fn default_campaign_char() -> String { "1.0 主号".to_string() }
fn default_campaign_chars() -> Value { json!({ "1.0 主号": {} }) }
fn default_price_alerts() -> Value {
    json!([
        {"id": "alert_div_buy", "query": "神圣石", "op": "lte", "target": 150, "unit": "E", "enabled": false},
        {"id": "alert_omen_sell", "query": "消减预兆", "op": "gte", "target": 2.5, "unit": "D", "enabled": false}
    ])
}
fn default_empty_obj() -> Value { json!({}) }
fn default_empty_arr() -> Value { json!([]) }
fn default_market_w() -> u32 { 1160 }
fn default_market_h() -> u32 { 760 }
fn default_vfx_profile() -> String { "balanced".to_string() }
fn default_filter_preset_id() -> String { "default".to_string() }
fn default_filter_theme_id() -> String { "sanctum_gold".to_string() }
fn default_filter_voice_pack() -> String { "default".to_string() }

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct AppConfig {
    // ---- Core Realm & Auth (v2 compatible) ----
    #[serde(default = "default_realm")]
    pub realm: String,
    #[serde(default = "default_server_url")]
    pub server_url: String,
    #[serde(default = "default_global_league")]
    pub global_league: String,
    #[serde(default = "default_cn_league")]
    pub cn_league: String,
    #[serde(default)]
    pub cn_poesessid: String,
    #[serde(default)]
    pub global_poesessid: String,
    #[serde(default)]
    pub account_name_global: String,
    #[serde(default)]
    pub account_name_cn: String,
    #[serde(default)]
    pub cn_de_rate: f64,
    #[serde(default = "default_cn_mult")]
    pub cn_mult: f64,

    // ---- Trade Network ----
    #[serde(default = "default_trade_net_mode")]
    pub trade_net_mode: String,
    #[serde(default)]
    pub trade_proxy_url: String,
    #[serde(default = "default_true")]
    pub trade_prefer_ipv4: bool,
    #[serde(default = "default_true")]
    pub trade_cloud_fallback: bool,

    // ---- Paths ----
    #[serde(default)]
    pub client_txt_path: String,
    #[serde(default)]
    pub client_txt_path_global: String,
    #[serde(default)]
    pub client_txt_path_cn: String,
    #[serde(default)]
    pub poe2_game_dir: String,
    #[serde(default)]
    pub poe2_game_dir_global: String,
    #[serde(default)]
    pub poe2_game_dir_cn: String,

    // ---- Hotkeys ----
    #[serde(default = "default_true")]
    pub hotkeys_enabled: bool,
    #[serde(default = "default_true")]
    pub hotkeys_game_only: bool,
    #[serde(default = "default_true")]
    pub cn_system_hotkeys: bool,
    #[serde(default = "default_cn_copy_action")]
    pub cn_copy_action: String,
    #[serde(default)]
    pub auto_elevate_admin: bool,
    #[serde(default = "default_hotkeys")]
    pub hotkeys: HashMap<String, String>,

    // ---- Window & HUD ----
    #[serde(default = "default_true")]
    pub always_on_top: bool,
    #[serde(default = "default_opacity")]
    pub opacity: f64,
    #[serde(default = "default_true")]
    pub popup_mode: bool,
    #[serde(default = "default_popup_opacity")]
    pub popup_opacity: f64,
    #[serde(default = "default_true")]
    pub popup_auto_hide: bool,
    #[serde(default)]
    pub popup_width: u32,
    #[serde(default)]
    pub popup_height: u32,
    #[serde(default)]
    pub popup_pinned: bool,
    #[serde(default)]
    pub popup_x: Option<i32>,
    #[serde(default)]
    pub popup_y: Option<i32>,
    #[serde(default)]
    pub compact_mode: bool,
    #[serde(default = "default_true")]
    pub auto_multi_tier: bool,
    #[serde(default = "default_true")]
    pub filter_price_voice: bool,
    #[serde(default)]
    pub auto_refresh_filter: bool,
    #[serde(default)]
    pub hud_visible: bool,
    #[serde(default)]
    pub hud_locked: bool,
    #[serde(default = "default_hud_opacity")]
    pub hud_opacity: f64,
    #[serde(default = "default_hud_layout")]
    pub hud_layout: String,
    #[serde(default = "default_hud_pos")]
    pub hud_pos: [i32; 2],
    #[serde(default = "default_hud_fields")]
    pub hud_fields: HashMap<String, bool>,

    // ---- Gameplay & Account ----
    #[serde(default = "default_strategy")]
    pub active_strategy_id: String,
    #[serde(default)]
    pub pob_code: String,
    #[serde(default = "default_pob_class")]
    pub pob_class: String,
    #[serde(default = "default_pob_skill")]
    pub pob_skill: String,
    #[serde(default = "default_pob_level")]
    pub pob_level: u32,
    #[serde(default)]
    pub cn_sync_token: String,
    #[serde(default)]
    pub auth_token: String,
    #[serde(default)]
    pub auth_username: String,
    #[serde(default = "default_true")]
    pub auto_check_update: bool,
    #[serde(default = "default_campaign_char")]
    pub campaign_active_char: String,
    #[serde(default = "default_campaign_chars")]
    pub campaign_chars: Value,
    #[serde(default = "default_price_alerts")]
    pub price_alerts: Value,
    #[serde(default)]
    pub cloud_last_sync: String,
    #[serde(default = "default_empty_obj")]
    pub cloud_filter_preset: Value,

    // ---- Patch & Market UI (v2 compatible) ----
    #[serde(default = "default_price_patch_options")]
    pub price_patch_options: Value,
    #[serde(default = "default_empty_obj")]
    pub price_patch_last_meta: Value,
    #[serde(default)]
    pub price_patch_options_updated_at: f64,
    #[serde(default = "default_empty_obj")]
    pub price_patch_applied_options: Value,
    #[serde(default)]
    pub window_width: u32,
    #[serde(default)]
    pub window_height: u32,
    #[serde(default = "default_empty_arr")]
    pub market_bookmarks: Value,
    #[serde(default = "default_empty_arr")]
    pub market_history: Value,
    #[serde(default)]
    pub market_blacklist: Vec<String>,
    #[serde(default)]
    pub market_bilingual: bool,
    #[serde(default = "default_opacity")]
    pub market_opacity: f64,
    #[serde(default = "default_market_w")]
    pub market_width: u32,
    #[serde(default = "default_market_h")]
    pub market_height: u32,
    #[serde(default = "default_empty_obj")]
    pub filter_studio_state: Value,

    // ---- v3 New Native Fields ----
    #[serde(default)]
    pub onboarding_completed: bool,
    #[serde(default)]
    pub live_price_ticker: LivePriceTickerConfig,
    #[serde(default)]
    pub live_price_watchlist: LivePriceWatchlistConfig,
    #[serde(default)]
    pub custom_font: CustomFontConfig,
    #[serde(default = "default_vfx_profile")]
    pub vfx_profile: String,
    #[serde(default = "default_filter_preset_id")]
    pub filter_preset_id: String,
    #[serde(default = "default_filter_theme_id")]
    pub filter_theme_id: String,
    #[serde(default = "default_filter_voice_pack")]
    pub filter_voice_pack: String,
    #[serde(default = "default_empty_obj")]
    pub filter_appearance: Value,
    #[serde(default)]
    pub expedition_bd_avoid: Vec<String>,

    /// Catch-all map preserving any unknown legacy v2 or future keys losslessly on round-trip.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            realm: default_realm(),
            server_url: default_server_url(),
            global_league: default_global_league(),
            cn_league: default_cn_league(),
            cn_poesessid: String::new(),
            global_poesessid: String::new(),
            account_name_global: String::new(),
            account_name_cn: String::new(),
            cn_de_rate: 0.0,
            cn_mult: 1.0,
            trade_net_mode: default_trade_net_mode(),
            trade_proxy_url: String::new(),
            trade_prefer_ipv4: true,
            trade_cloud_fallback: true,
            client_txt_path: String::new(),
            client_txt_path_global: String::new(),
            client_txt_path_cn: String::new(),
            poe2_game_dir: String::new(),
            poe2_game_dir_global: String::new(),
            poe2_game_dir_cn: String::new(),
            hotkeys_enabled: true,
            hotkeys_game_only: true,
            cn_system_hotkeys: true,
            cn_copy_action: default_cn_copy_action(),
            auto_elevate_admin: false,
            hotkeys: default_hotkeys(),
            always_on_top: true,
            opacity: default_opacity(),
            popup_mode: true,
            popup_opacity: default_popup_opacity(),
            popup_auto_hide: true,
            popup_width: 0,
            popup_height: 0,
            popup_pinned: false,
            popup_x: None,
            popup_y: None,
            compact_mode: false,
            auto_multi_tier: true,
            filter_price_voice: true,
            auto_refresh_filter: false,
            hud_visible: false,
            hud_locked: false,
            hud_opacity: default_hud_opacity(),
            hud_layout: default_hud_layout(),
            hud_pos: default_hud_pos(),
            hud_fields: default_hud_fields(),
            active_strategy_id: default_strategy(),
            pob_code: String::new(),
            pob_class: default_pob_class(),
            pob_skill: default_pob_skill(),
            pob_level: default_pob_level(),
            cn_sync_token: String::new(),
            auth_token: String::new(),
            auth_username: String::new(),
            auto_check_update: true,
            campaign_active_char: default_campaign_char(),
            campaign_chars: default_campaign_chars(),
            price_alerts: default_price_alerts(),
            cloud_last_sync: String::new(),
            cloud_filter_preset: default_empty_obj(),
            price_patch_options: default_price_patch_options(),
            price_patch_last_meta: default_empty_obj(),
            price_patch_options_updated_at: 0.0,
            price_patch_applied_options: default_empty_obj(),
            window_width: 0,
            window_height: 0,
            market_bookmarks: default_empty_arr(),
            market_history: default_empty_arr(),
            market_blacklist: Vec::new(),
            market_bilingual: false,
            market_opacity: default_opacity(),
            market_width: default_market_w(),
            market_height: default_market_h(),
            filter_studio_state: default_empty_obj(),
            onboarding_completed: false,
            live_price_ticker: LivePriceTickerConfig::default(),
            live_price_watchlist: LivePriceWatchlistConfig::default(),
            custom_font: CustomFontConfig::default(),
            vfx_profile: default_vfx_profile(),
            filter_preset_id: default_filter_preset_id(),
            filter_theme_id: default_filter_theme_id(),
            filter_voice_pack: default_filter_voice_pack(),
            filter_appearance: default_empty_obj(),
            expedition_bd_avoid: Vec::new(),
            extra: Map::new(),
        }
    }
}

impl AppConfig {
    pub fn normalize(&mut self) {
        if self.realm != "global" && self.realm != "cn" {
            self.realm = "global".to_string();
        }
        // Expose the same effective leagues to the HUD and ledger as the
        // market service, even for legacy configurations containing "".
        self.cn_league = self.active_league(Some("cn"));
        self.global_league = self.active_league(Some("global"));
        if self.server_url.trim().is_empty() {
            self.server_url = DEFAULT_SERVER_URL.to_string();
        } else {
            self.server_url = self.server_url.trim().trim_end_matches('/').to_string();
        }

        if !matches!(self.cn_copy_action.as_str(), "price" | "farm") {
            self.cn_copy_action = default_cn_copy_action();
        }
        // Merge missing default hotkeys so older v2 configs automatically get new v3 hotkeys
        for (k, v) in default_hotkeys() {
            self.hotkeys.entry(k).or_insert(v);
        }
        if self.popup_width > 0 {
            self.popup_width = self.popup_width.clamp(340, 2400);
        }
        if self.popup_height > 0 {
            self.popup_height = self.popup_height.clamp(340, 1800);
        }
        for (k, v) in default_hud_fields() {
            self.hud_fields.entry(k).or_insert(v);
        }

        // Clamp visual & refresh parameters safely
        self.opacity = self.opacity.clamp(0.30, 1.0);
        self.popup_opacity = self.popup_opacity.clamp(0.30, 1.0);
        self.hud_opacity = self.hud_opacity.clamp(0.25, 1.0);
        self.live_price_ticker.opacity = self.live_price_ticker.opacity.clamp(0.25, 1.0);
        self.live_price_ticker.scale = self.live_price_ticker.scale.clamp(0.7, 1.6);
        if self.live_price_ticker.orientation != "horizontal"
            && self.live_price_ticker.orientation != "vertical"
        {
            self.live_price_ticker.orientation = "horizontal".to_string();
        }
        self.live_price_watchlist.refresh_minutes_global =
            match self.live_price_watchlist.refresh_minutes_global {
                5 | 15 | 30 | 60 => self.live_price_watchlist.refresh_minutes_global,
                m if m < 10 => 5,
                m if m < 22 => 15,
                m if m < 45 => 30,
                _ => 60,
            };
        self.live_price_watchlist.refresh_minutes_cn =
            match self.live_price_watchlist.refresh_minutes_cn {
                15 | 30 | 60 => self.live_price_watchlist.refresh_minutes_cn,
                m if m < 22 => 15,
                m if m < 45 => 30,
                _ => 60,
            };
        self.custom_font.ui_scale = self.custom_font.ui_scale.clamp(0.75, 1.6);
        self.custom_font.tooltip_scale = self.custom_font.tooltip_scale.clamp(0.75, 1.6);
        self.custom_font.line_spacing = self.custom_font.line_spacing.clamp(0.9, 2.0);
    }

    pub fn active_poesessid(&self, realm_override: Option<&str>) -> String {
        let r = realm_override.unwrap_or(&self.realm);
        if r == "cn" {
            self.cn_poesessid.trim().to_string()
        } else {
            self.global_poesessid.trim().to_string()
        }
    }

    pub fn active_league(&self, realm_override: Option<&str>) -> String {
        let r = realm_override.unwrap_or(&self.realm);
        if r == "cn" {
            let l = self.cn_league.trim();
            if l.is_empty() { default_cn_league() } else { l.to_string() }
        } else {
            let l = self.global_league.trim();
            if l.is_empty() { default_global_league() } else { l.to_string() }
        }
    }
}

/// Deep-merge JSON objects: keys in `patch` recursively merge into `base` when both are objects.
pub fn deep_merge_json(base: &mut Value, patch: Value) {
    match (base, patch) {
        (Value::Object(base_map), Value::Object(patch_map)) => {
            for (k, v) in patch_map {
                match base_map.get_mut(&k) {
                    Some(existing) if existing.is_object() && v.is_object() => {
                        deep_merge_json(existing, v);
                    }
                    _ => {
                        base_map.insert(k, v);
                    }
                }
            }
        }
        (base_slot, other) => {
            *base_slot = other;
        }
    }
}

/// Recursively strip any sensitive credential keys before cloud vault or community upload.
pub fn strip_sensitive_json(val: &Value) -> Value {
    match val {
        Value::Object(map) => {
            let mut out = Map::new();
            for (k, v) in map {
                let kl = k.to_lowercase();
                let is_sensitive = kl.contains("poesessid")
                    || kl.contains("password")
                    || kl.contains("passwd")
                    || kl.contains("cookie")
                    || kl.contains("secret")
                    || kl.contains("api_key")
                    || kl.contains("apikey")
                    || kl.contains("auth_token")
                    || kl.contains("access_token")
                    || kl.contains("refresh_token")
                    || kl.contains("sync_token")
                    || kl == "token"
                    || kl == "authorization";
                if !is_sensitive {
                    out.insert(k.clone(), strip_sensitive_json(v));
                }
            }
            Value::Object(out)
        }
        Value::Array(arr) => Value::Array(arr.iter().map(strip_sensitive_json).collect()),
        _ => val.clone(),
    }
}

// ============================================================================
// Thread-Safe Atomic ConfigStore
// ============================================================================

#[derive(Clone)]
pub struct ConfigStore {
    path: PathBuf,
    inner: Arc<RwLock<AppConfig>>,
}

impl ConfigStore {
    pub fn new_default() -> Self {
        Self::from_path(get_config_path())
    }

    pub fn from_path(path: PathBuf) -> Self {
        let cfg = Self::load_from_disk(&path);
        Self {
            path,
            inner: Arc::new(RwLock::new(cfg)),
        }
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    fn load_from_disk(path: &Path) -> AppConfig {
        if path.is_file() {
            if let Ok(raw) = fs::read_to_string(path) {
                if let Ok(mut parsed_val) = serde_json::from_str::<Value>(&raw) {
                    // Merge default price_patch_options subkeys underneath legacy user config
                    if let Value::Object(ref mut obj) = parsed_val {
                        if let Some(user_ppo) = obj.get("price_patch_options").cloned() {
                            obj.insert("price_patch_options".to_string(), merge_price_patch_defaults(user_ppo));
                        }
                    }
                    if let Ok(mut cfg) = serde_json::from_value::<AppConfig>(parsed_val) {
                        cfg.normalize();
                        return cfg;
                    }
                }
            }
        }
        let mut def = AppConfig::default();
        def.normalize();
        def
    }

    pub fn get(&self) -> AppConfig {
        self.inner
            .read()
            .unwrap_or_else(|e| e.into_inner())
            .clone()
    }

    pub fn update_fn<F>(&self, f: F) -> Result<AppConfig, String>
    where
        F: FnOnce(&mut AppConfig),
    {
        let snapshot = {
            let mut guard = self.inner.write().unwrap_or_else(|e| e.into_inner());
            f(&mut guard);
            guard.normalize();
            guard.clone()
        };
        self.write_atomic(&snapshot)?;
        Ok(snapshot)
    }

    pub fn update_patch(&self, patch: Value) -> Result<AppConfig, String> {
        if !patch.is_object() {
            return Err("Config patch must be a JSON object".to_string());
        }
        let snapshot = {
            let mut guard = self.inner.write().unwrap_or_else(|e| e.into_inner());
            let mut current_val =
                serde_json::to_value(&*guard).map_err(|e| format!("serialize config: {e}"))?;
            let validate_keys = patch.get("hotkeys").is_some();
            deep_merge_json(&mut current_val, patch);
            let mut next: AppConfig =
                serde_json::from_value(current_val).map_err(|e| format!("invalid config patch: {e}"))?;
            next.normalize();
            if validate_keys {
                crate::hotkeys_overlay::validate_changed_bindings(&guard.hotkeys, &next.hotkeys)?;
            }
            *guard = next.clone();
            next
        };
        self.write_atomic(&snapshot)?;
        Ok(snapshot)
    }

    pub fn set_poesessid(&self, realm: &str, value: &str) -> Result<AppConfig, String> {
        let clean = value.trim().to_string();
        let is_cn = realm.eq_ignore_ascii_case("cn");
        self.update_fn(|cfg| {
            if is_cn {
                cfg.cn_poesessid = clean;
            } else {
                cfg.global_poesessid = clean;
            }
        })
    }

    pub fn get_poesessid(&self, realm: &str) -> String {
        let cfg = self.get();
        cfg.active_poesessid(Some(realm))
    }

    pub fn save(&self) -> Result<(), String> {
        let snap = self.get();
        self.write_atomic(&snap)
    }

    fn write_atomic(&self, cfg: &AppConfig) -> Result<(), String> {
        if let Some(parent) = self.path.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("create config dir failed: {e}"))?;
        }
        let payload =
            serde_json::to_string_pretty(cfg).map_err(|e| format!("serialize config: {e}"))?;
        let seq = SAVE_SEQ.fetch_add(1, Ordering::Relaxed);
        let pid = std::process::id();
        let file_name = self
            .path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("config.json");
        let tmp_path = self.path.with_file_name(format!("{file_name}.{pid}.{seq}.tmp"));

        fs::write(&tmp_path, payload.as_bytes()).map_err(|e| format!("write tmp config: {e}"))?;
        if let Err(_rename_err) = fs::rename(&tmp_path, &self.path) {
            let _ = fs::remove_file(&tmp_path);
            fs::write(&self.path, payload.as_bytes())
                .map_err(|e| format!("fallback write config: {e}"))?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn patch_defaults_preserve_legacy_choices_without_overriding_workshop_settings() {
        for (mode, expected) in [("value_only", "value_only"), ("color_only", "value_only"), ("line_only", "line_only")] {
            let mut saved = json!({
                "csd_config": {"mode": mode},
                "apply_tablet_isolation": false,
                "apply_icon_overhaul": false
            });
            let migrated = merge_price_patch_defaults(saved.clone());
            assert_eq!(migrated["csd_mode"], expected);
            assert_eq!(migrated["tablet_isolated_mode"], false);
            assert_eq!(migrated["include_icon_overhaul"], false);
            assert_eq!(merge_price_patch_defaults(migrated.clone()), migrated);

            saved["csd_mode"] = "color_and_tag".into();
            saved["tablet_isolated_mode"] = true.into();
            saved["include_icon_overhaul"] = true.into();
            let current = merge_price_patch_defaults(saved);
            assert_eq!(current["csd_mode"], "color_and_tag");
            assert_eq!(current["tablet_isolated_mode"], true);
            assert_eq!(current["include_icon_overhaul"], true);
        }
    }

    #[test]
    fn writer_is_bound_to_the_desktop_build_and_never_resolved_from_hotfix() {
        let dir = tempdir().unwrap();
        let root = dir.path();
        let shipped = get_bundle_tool_exe().unwrap();
        assert_eq!(find_resource_file(BUNDLE_TOOL), Some(shipped.clone()));
        for wrong_dir in ["hotfix/assets", "hotfix", "assets", "_internal/assets", ""] {
            fs::create_dir_all(root.join(wrong_dir)).unwrap();
            fs::copy(&shipped, root.join(wrong_dir).join(BUNDLE_TOOL)).unwrap();
        }
        assert!(paired_writer(root).unwrap_err().contains("缺少"));
        fs::create_dir_all(root.join("resources")).unwrap();
        let path = root.join("resources").join(BUNDLE_TOOL);
        fs::write(&path, b"earlier release").unwrap();
        assert!(paired_writer(root).unwrap_err().contains("版本不匹配"));
        fs::copy(&shipped, &path).unwrap();
        assert_eq!(paired_writer(root).unwrap(), path);
    }

    #[test]
    fn round_trip_preserves_v2_and_v3_fields() {
        let dir = tempdir().unwrap();
        let cfg_path = dir.path().join("config.json");

        // Write a realistic legacy v2 config with an unknown custom field
        let v2_raw = json!({
            "realm": "cn",
            "cn_league": "瓦尔克拉斯征服者",
            "cn_poesessid": "secret_local_cookie_1234",
            "hotkeys": { "price_check": "Alt+D" },
            "legacy_v2_flag": "keep_me_intact",
            "price_patch_options": {
                "include_currency": false,
                "custom_prices": {
                    "cn": { "enabled": true, "de_rate": 210 }
                }
            }
        });
        fs::write(&cfg_path, serde_json::to_string_pretty(&v2_raw).unwrap()).unwrap();

        let store = ConfigStore::from_path(cfg_path.clone());
        let loaded = store.get();
        assert_eq!(loaded.realm, "cn");
        assert_eq!(loaded.cn_poesessid, "secret_local_cookie_1234");
        assert_eq!(loaded.hotkeys.get("price_check").map(String::as_str), Some("Alt+D"));
        // New v3 hotkeys merged automatically
        assert_eq!(loaded.hotkeys.get("expedition_overlay").map(String::as_str), Some("Alt+F"));
        // New v3 defaults populated
        assert!(!loaded.onboarding_completed);
        assert_eq!(loaded.live_price_watchlist.refresh_minutes_global, 15);
        assert_eq!(loaded.live_price_watchlist.refresh_minutes_cn, 30);
        assert_eq!(loaded.vfx_profile, "balanced");
        assert_eq!(
            loaded.extra.get("legacy_v2_flag").and_then(|v| v.as_str()),
            Some("keep_me_intact")
        );

        // Apply partial deep-merge update for v3 fields
        let updated = store
            .update_patch(json!({
                "onboarding_completed": true,
                "live_price_ticker": { "enabled": true, "opacity": 0.78, "only_in_game": false },
                "custom_font": { "mode": "preset", "preset_id": "noto_sc", "ui_scale": 1.15 },
                "expedition_bd_avoid": ["immune_fire", "no_leech"]
            }))
            .unwrap();
        assert!(updated.onboarding_completed);
        assert!(updated.live_price_ticker.enabled);
        assert!((updated.live_price_ticker.opacity - 0.78).abs() < 1e-6);
        assert_eq!(updated.live_price_ticker.orientation, "horizontal"); // preserved!
        assert_eq!(updated.custom_font.preset_id, "noto_sc");
        assert_eq!(updated.expedition_bd_avoid, vec!["immune_fire", "no_leech"]);

        // Reload from disk to verify atomic persistence
        let reloaded = ConfigStore::from_path(cfg_path).get();
        assert!(reloaded.onboarding_completed);
        assert!(reloaded.live_price_ticker.enabled);
        assert_eq!(reloaded.cn_poesessid, "secret_local_cookie_1234");
        assert_eq!(
            reloaded.extra.get("legacy_v2_flag").and_then(|v| v.as_str()),
            Some("keep_me_intact")
        );
    }

    #[test]
    fn strip_sensitive_removes_poesessid_and_tokens() {
        let input = json!({
            "realm": "cn",
            "cn_poesessid": "abc",
            "global_poesessid": "def",
            "auth_token": "jwt",
            "nested": {
                "cookie": "xyz",
                "safe_key": 42
            }
        });
        let cleaned = strip_sensitive_json(&input);
        assert!(cleaned.get("cn_poesessid").is_none());
        assert!(cleaned.get("global_poesessid").is_none());
        assert!(cleaned.get("auth_token").is_none());
        assert!(cleaned["nested"].get("cookie").is_none());
        assert_eq!(cleaned["nested"]["safe_key"], 42);
        assert_eq!(cleaned["realm"], "cn");
    }
}
