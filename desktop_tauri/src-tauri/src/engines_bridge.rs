//! Tauri v2 Engine Bridge — Exposes all 5 Pure-Rust PoE2 Lab 1.0 Domain Engines
//! (`filter_engine`, `font_vfx_engine`, `patch_engine`, `expedition_advisor`, `affix_encyclopedia`)
//! over clean camelCase Tauri IPC commands with streaming `"patch-progress"` & `"expedition-result"` events.

use crate::config::{find_resource_file, get_bundle_tool_exe, APP_NAME};
use crate::game_detect::{
    classify_poe2_dir_detail, detect_poe2_installations, is_poe2_running, validate_patch_target,
};
use crate::AppState;
use chrono::{DateTime, Utc};
use poe2lab_engines::affix_encyclopedia::{
    catalog_tier_rank, AffixEncyclopedia, AffixFamilySummary, AffixQuery, AffixQueryResponse,
    AffixRecord, AffixSource, AttributeVariant, CustomAffixColorExportPayload, MarketSearchExportPayload,
};
use poe2lab_engines::expedition_advisor::{
    analyze_expedition_board, build_expedition_vision_payload, capture_screen_png_bytes,
    expedition_33_runes_catalog, expedition_remnant_catalog, optimize_expedition_runes,
    parse_expedition_ocr_text, DetectedRemnantCard, ExpeditionBoardPlan, ExpeditionBoardRequest,
    ExpeditionPriorityMode, RuneAdvisorReport, RuneAdvisorRequest,
};
#[cfg(test)]
use poe2lab_engines::filter_engine::compile_official_filter;
use poe2lab_engines::filter_engine::{
    bundled_voice_manifest as get_voice_manifest, is_voice_pack, voice_cue_filename, TierSound,
    default_tiers_for_theme, detect_cn_filter_env,
    import_external_filter, lint_filter, list_filter_presets, list_filter_themes,
    list_voice_packs, migrate_cn_wegame_filters, simulate_drop, CnFilterEnvReport,
    CompiledFilterResult, DropSimulationResult, FilterCatalog, FilterCompileRequest,
    FilterThemeId, FilterTierId, ImportUpgradeOptions, LintReport,
    SimulatedDropItem, OFFICIAL_EFFECT_COLORS, OFFICIAL_ICON_SHAPES,
};
use poe2lab_engines::font_vfx_engine::{
    apply_poe2_ini_perf, compile_vfx_staging, detect_poe2_ini_paths,
    enumerate_windows_fonts, VfxSelection, list_vfx_bd_presets,
    parse_font_info, restore_poe2_ini_backup, IniPatchReport, IniPerfPreset,
    Poe2IniPerfConfig, VfxStagingConfig,
};
use poe2lab_engines::patch_engine::{
    apply_qol_datc64_patch, build_priced_tablet_resources, compute_price_color_thresholds,
    delete_patch_backup, format_item_price_name_v2, get_patch_preset_config, list_patch_backups,
    normalize_affix_keyword, patch_ocean_with_style,
    patch_minimap_icons_boost, patch_words_datc64, redirect_tablet_inherits_in_baseitems,
    migrate_global_ini_language, reset_game_language_to_english, sailing_islands_catalog, short_slash_commands,
    strip_price_tags_surgically, BundleToolClient, CsdColorMode,
    CsdPatchConfig, CustomAffixCsdRule, Datc64Table, GearColorScheme, PatchBundleConfig, PatchPresetBundle,
    PriceColorThresholds, PriceCurrencyConfig,
    QolPackConfig, TabletLabel, TABLET_META_SPECS,
};
use regex::Regex;
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use tauri::{AppHandle, Emitter, State};

mod affix_install;
mod audio;
mod filter_assets;
mod filter_session;
mod fonts;
pub(crate) use fonts::font_compatibility_check;
mod icons;
use audio::get_voice_pack_dir;
#[cfg(test)]
use audio::copy_voice_pack_mp3s;
pub mod local_import;
#[cfg(test)]
mod market_tests;
mod patch_guard;
mod sailing_runes;
pub(crate) use sailing_runes::rune_art_check;
mod translation;
mod vfx;
use patch_guard::{patch_lock, PatchSnapshot};

const CSD_FILES: &[&str] = &[
    "stat_descriptions.csd",
    "map_stat_descriptions.csd",
    "endgame_map_stat_descriptions.csd",
    "sanctum_relic_stat_descriptions.csd",
    "monster_stat_descriptions.csd",
    "expedition_relic_stat_descriptions.csd",
    "expedition_relic_special_stat_descriptions.csd",
    "chest_stat_descriptions.csd",
];

// ============================================================================
// Lazily-Cached Domain Assets (FilterCatalog, VoiceManifest, AffixEncyclopedia)
// ============================================================================

static FILTER_CATALOG_CACHE: OnceLock<FilterCatalog> = OnceLock::new();
static AFFIX_STATE_CACHE: OnceLock<AffixCatalogState> = OnceLock::new();
static FONT_OPTIONS_CACHE: OnceLock<Value> = OnceLock::new();

/// Pre-warms heavy JSON / font catalogs on a background thread shortly after app boot
/// so switching to Filter Pro, Custom Fonts, or Affix Encyclopedia is 0ms instant.
pub fn warm_caches_background() {
    let _ = get_filter_catalog();
    let _ = get_voice_manifest();
    let _ = get_affix_state();
    let _ = font_list_options_sync();
}

pub struct AffixCatalogState {
    pub encyclopedia: AffixEncyclopedia,
    pub version: String,
    pub total: usize,
    pub categories: Value,
    pub sources: Vec<String>,
    pub tags: Vec<String>,
    pub family_by_id: HashMap<String, AffixFamilySummary>,
    pub family_by_mod_name: HashMap<String, String>,
}

/// Locate a runtime resource directory across hotfix, bundled resources, executable dir, and dev fallbacks.
pub fn find_resource_dir(rel_dir: &str) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();

    if let Some(appdata) = std::env::var_os("APPDATA") {
        let hf = PathBuf::from(appdata).join(APP_NAME).join("hotfix");
        candidates.push(hf.join("assets").join(rel_dir));
        candidates.push(hf.join(rel_dir));
    }

    if let Ok(exe) = std::env::current_exe() {
        if let Some(exe_dir) = exe.parent() {
            candidates.push(exe_dir.join("resources").join(rel_dir));
            candidates.push(exe_dir.join("assets").join(rel_dir));
            candidates.push(exe_dir.join(rel_dir));
        }
    }

    #[cfg(any(test, debug_assertions))]
    {
        let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        candidates.push(manifest_dir.join("resources").join(rel_dir));
        candidates.push(manifest_dir.join(rel_dir));
        if let Some(repo_root) = manifest_dir.parent().and_then(|p| p.parent()) {
            candidates.push(repo_root.join("overlay_desktop").join("assets").join(rel_dir));
        }
    }

    candidates.into_iter().find(|p| p.is_dir())
}

/// Resolves Windows `Documents\My Games\Path of Exile 2` (respecting Registry Shell Folder redirection & OneDrive).
pub fn resolve_poe2_docs_dir() -> PathBuf {
    #[cfg(windows)]
    {
        use winreg::enums::HKEY_CURRENT_USER;
        use winreg::RegKey;

        let hkcu = RegKey::predef(HKEY_CURRENT_USER);
        for sub in [
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        ] {
            if let Ok(key) = hkcu.open_subkey(sub) {
                if let Ok(raw) = key.get_value::<String, _>("Personal") {
                    let expanded = if raw.contains("%USERPROFILE%") {
                        let up = std::env::var("USERPROFILE").unwrap_or_default();
                        raw.replace("%USERPROFILE%", &up)
                    } else {
                        raw
                    };
                    let p = PathBuf::from(expanded).join("My Games").join("Path of Exile 2");
                    if p.is_dir() || p.parent().map(|d| d.is_dir()).unwrap_or(false) {
                        return p;
                    }
                }
            }
        }
    }

    let home = std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));
    let primary = home.join("Documents").join("My Games").join("Path of Exile 2");
    if primary.is_dir() {
        return primary;
    }
    let onedrive = home
        .join("OneDrive")
        .join("Documents")
        .join("My Games")
        .join("Path of Exile 2");
    if onedrive.is_dir() {
        return onedrive;
    }
    primary
}

fn get_filter_catalog() -> &'static FilterCatalog {
    FILTER_CATALOG_CACHE.get_or_init(|| {
        if let Some(path) = find_resource_file("filter_catalog.json") {
            if let Ok(cat) = FilterCatalog::load_from_json_path(&path) {
                return cat;
            }
        }
        FilterCatalog::builtin()
    })
}

fn sanitize_filter_filename(raw: Option<&str>, default_name: &str) -> String {
    let base = raw
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(default_name);
    let stripped = base
        .replace(['/', '\\', ':', '*', '?', '"', '<', '>', '|'], "_")
        .replace("..", "_");
    let trimmed = stripped.trim_matches([' ', '.']);
    let stem = if trimmed.is_empty() {
        default_name.trim_end_matches(".filter")
    } else {
        trimmed
            .strip_suffix(".filter")
            .or_else(|| trimmed.strip_suffix(".FILTER"))
            .unwrap_or(trimmed)
    };
    format!("{stem}.filter")
}

fn resolve_game_dir(state: &AppState, explicit: Option<&str>) -> Result<String, String> {
    let dir = resolve_game_candidate(state, explicit)?;
    validate_patch_target(&dir, &state.cfg.get().realm)?;
    Ok(dir)
}

fn resolve_game_candidate(state: &AppState, explicit: Option<&str>) -> Result<String, String> {
    if let Some(raw) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
        if Path::new(raw).is_dir() {
            return Ok(raw.to_string());
        }
        return Err(format!("指定的游戏目录不存在：{raw}"));
    }
    let c = state.cfg.get();
    // Match the UI's realm selection even when an older caller omits gameDir.
    // A missing path must never redirect a patch or a restore to the other client.
    let preferred = if c.poe2_game_dir_cn.trim().is_empty() && c.poe2_game_dir_global.trim().is_empty() {
        c.poe2_game_dir.trim()
    } else if c.realm == "cn" {
        c.poe2_game_dir_cn.trim()
    } else {
        c.poe2_game_dir_global.trim()
    };
    if !preferred.is_empty() {
        return Path::new(preferred).is_dir().then(|| preferred.to_owned())
            .ok_or_else(|| "当前区服的游戏目录不存在，请重新选择。".into());
    }
    let detected = detect_poe2_installations(&[]);
    if let Some(inst) = detected.iter().find(|i| i.realm == c.realm) {
        return Ok(inst.path.clone());
    }
    Err("未检测到《流放之路 2》游戏目录，请先在设置或工坊中手动选择游戏安装目录。".to_string())
}

fn emit_patch_progress(app: &AppHandle, percent: u8, stage: &str, detail: &str, status: &str) {
    let _ = app.emit(
        "patch-progress",
        json!({
            "percent": percent,
            "stage": stage,
            "detail": detail,
            "message": detail,
            "status": status
        }),
    );
}

fn make_temp_work_dir(prefix: &str) -> Result<tempfile::TempDir, String> {
    tempfile::Builder::new().prefix(prefix).tempdir().map_err(|e| format!("创建临时工作目录失败：{e}"))
}

// ============================================================================
// Voice Pack MP3 Cue Mapper (aligns compiler output with all 112 bundled MP3s)
// ============================================================================

/// Extracts only active condition lines (excluding `#` comments and style directives) so comment
/// text such as "Jewellery", "T15-T16", or "Soul Cores" never triggers a wrong voice cue.
fn extract_rule_conditions_lower(block_text: &str) -> String {
    let mut out = String::new();
    for raw in block_text.lines() {
        let code = raw.split('#').next().unwrap_or("").trim();
        if code.is_empty() {
            continue;
        }
        let kw = code.split_whitespace().next().unwrap_or("");
        if matches!(
            kw,
            "Show"
                | "Hide"
                | "Continue"
                | "SetFontSize"
                | "SetTextColor"
                | "SetBorderColor"
                | "SetBackgroundColor"
                | "MinimapIcon"
                | "PlayEffect"
                | "PlayAlertSound"
                | "PlayAlertSoundPositional"
                | "CustomAlertSound"
                | "CustomAlertSoundOptional"
                | "DisableDropSound"
                | "EnableDropSound"
                | "DisableDropSoundIfAlertSound"
                | "EnableDropSoundIfAlertSound"
        ) {
            continue;
        }
        out.push_str(&code.to_ascii_lowercase());
        out.push('\n');
    }
    out
}

/// Selects the most accurate flat ASCII `poe2lab_*.mp3` filename from the 112-cue voice pack
/// based strictly on rule conditions and fallback tier tag (`t0`..`map`).
/// Returns `None` for low-tier items with no dedicated spoken phrase (e.g., Scroll of Wisdom /
/// Orb of Transmutation / Orb of Augmentation) so they use a neutral built-in alert sound
/// instead of misannouncing an unrelated currency.
fn pick_mp3_cue_for_rule(block_text: &str, fallback_tier_short: &str) -> Option<&'static str> {
    let low = extract_rule_conditions_lower(block_text);
    let is_unique = low.contains("rarity unique")
        || low.contains("rarity == unique")
        || low.contains("rarity >= unique");

    // 1) Progression / Quest items
    if low.contains("quest items") || low.contains("instance local items") {
        return Some("poe2lab_quest.mp3");
    }

    // 2) Unique items (evaluate BEFORE generic base/tablet/jewel/currency checks!)
    if is_unique {
        if low.contains("isvaalunique") || low.contains("hasvaaluniquemod") {
            return Some("poe2lab_vaal_unique.mp3");
        }
        if low.contains("twicecorrupted") {
            return Some("poe2lab_double_corrupt_unique.mp3");
        }
        if low.contains("tablet") {
            return Some("poe2lab_tablet_unique.mp3");
        }
        if low.contains("\"jewels\"") || low.contains("jewel\"") || low.contains("time-lost") {
            return Some("poe2lab_jewel_unique.mp3");
        }
        if low.contains("flask") || low.contains("charm") {
            return Some("poe2lab_unique_flask.mp3");
        }
        if low.contains("relic") {
            return Some("poe2lab_relic_unique.mp3");
        }
        return Some(match fallback_tier_short {
            "t0" => "poe2lab_unique_t0.mp3",
            "t1" => "poe2lab_unique_high.mp3",
            _ => "poe2lab_unique_mid.mp3",
        });
    }

    // 3) Twice-corrupted non-unique gear
    if low.contains("twicecorrupted") {
        return Some("poe2lab_double_corrupt.mp3");
    }

    // 4) Exact T0 / named currencies (check multi-word Greater/Perfect/Lesser BEFORE bare orb names!)
    if low.contains("mirror of kalandra") || low.contains("mirror shard") {
        return Some("poe2lab_mirror.mp3");
    }
    if low.contains("divine orb") {
        return Some("poe2lab_divine.mp3");
    }
    if low.contains("hinekora's lock") {
        return Some("poe2lab_hinekora_lock.mp3");
    }
    if low.contains("perfect jeweller") {
        return Some("poe2lab_perfect_jeweller.mp3");
    }
    if low.contains("perfect chaos") {
        return Some("poe2lab_perfect_chaos.mp3");
    }
    if low.contains("perfect exalted") {
        return Some("poe2lab_perfect_exalt.mp3");
    }
    if low.contains("fracturing orb") {
        return Some("poe2lab_fracture.mp3");
    }
    if low.contains("orb of annulment") {
        return Some("poe2lab_annul.mp3");
    }
    if low.contains("orb of chance") {
        return Some("poe2lab_chance.mp3");
    }
    if low.contains("greater chaos orb")
        || low.contains("greater exalted orb")
        || low.contains("greater jeweller")
        || low.contains("greater regal orb")
        || low.contains("greater orb of transmutation")
        || low.contains("greater orb of augmentation")
    {
        return Some("poe2lab_greater_orb.mp3");
    }
    if low.contains("lesser jeweller")
        || low.contains("artificer's orb")
        || low.contains("arcanist's etcher")
        || low.contains("glassblower's bauble")
        || low.contains("blacksmith's whetstone")
        || low.contains("armourer's scrap")
        || low.contains("orb of extraction")
    {
        return Some("poe2lab_quality_currency.mp3");
    }
    if low.contains("gemcutter") {
        return Some("poe2lab_gcp.mp3");
    }
    if low.contains("chaos orb") {
        return Some("poe2lab_chaos.mp3");
    }
    if low.contains("exalted orb") {
        return Some("poe2lab_exalt.mp3");
    }
    if low.contains("vaal orb") {
        return Some("poe2lab_vaal.mp3");
    }
    if low.contains("orb of alchemy") {
        return Some("poe2lab_alchemy.mp3");
    }
    if low.contains("regal orb") {
        return Some("poe2lab_regal.mp3");
    }
    if low.contains("scroll of wisdom")
        || low.contains("orb of transmutation")
        || low.contains("orb of augmentation")
    {
        return None;
    }

    // 5) Boss trophies, Sailing Sagas, Keys, Forgemarks, Omens, Alloys
    if low.contains("origin core")
        || low.contains("origin cradle")
        || low.contains("origin spark")
        || low.contains("bloodstone of sevira")
        || low.contains("'s saga")
    {
        return Some("poe2lab_boss_trophy.mp3");
    }
    if low.contains("vault keys") || low.contains("reliquary") {
        return Some("poe2lab_reliquary_key.mp3");
    }
    if low.contains("pinnacle keys") || low.contains("audience with the king") {
        return Some("poe2lab_pinnacle_key.mp3");
    }
    if low.contains("undying hide") {
        return Some("poe2lab_undying_hide.mp3");
    }
    if low.contains("forgemark") || low.contains("sanguar") {
        return Some(if fallback_tier_short == "t0" {
            "poe2lab_forgemark_t0.mp3"
        } else {
            "poe2lab_forgemark.mp3"
        });
    }
    if low.contains("alloy") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1") {
            "poe2lab_alloy_high.mp3"
        } else {
            "poe2lab_alloy.mp3"
        });
    }
    if low.contains("omen") {
        return Some(match fallback_tier_short {
            "t0" => "poe2lab_omen_t0.mp3",
            "t1" => "poe2lab_omen_high.mp3",
            _ => "poe2lab_omen.mp3",
        });
    }

    // 6) Gems (check BEFORE generic itemlevel / crafting fallbacks!)
    if low.contains("uncut skill gems")
        || low.contains("uncut spirit gems")
        || low.contains("uncut support gems")
        || low.contains("\"skill gems\"")
        || low.contains("\"support gems\"")
    {
        if low.contains("lineage") {
            return Some("poe2lab_lineage_high.mp3");
        }
        if low.contains("itemlevel >= 21") || low.contains("gemlevel >= 21") {
            return Some("poe2lab_gem_21.mp3");
        }
        if low.contains("itemlevel >= 20") || low.contains("gemlevel >= 20") {
            return Some("poe2lab_gem_20.mp3");
        }
        if low.contains("itemlevel >= 19") || low.contains("gemlevel >= 19") {
            return Some("poe2lab_gem_19.mp3");
        }
        if low.contains("uncut spirit gems") && !low.contains("uncut skill gems") {
            return Some("poe2lab_gem_spirit.mp3");
        }
        if (low.contains("uncut support gems") || low.contains("\"support gems\""))
            && !low.contains("uncut skill gems")
        {
            return Some("poe2lab_gem_support.mp3");
        }
        return Some("poe2lab_gem_skill.mp3");
    }
    if low.contains("lineage") {
        return Some("poe2lab_lineage_high.mp3");
    }

    // 7) Waystones, Logbooks, Tablets, League Mechanics, Trials, Fragments, Splinters
    if low.contains("\"waystones\"") || low.contains("waystonetier") {
        if low.contains("waystonetier >= 16") || low.contains("waystonetier == 16") {
            return Some("poe2lab_waystone_t16.mp3");
        }
        if low.contains("waystonetier >= 15") || low.contains("waystonetier == 15") {
            return Some("poe2lab_waystone_t15.mp3");
        }
        if low.contains("waystonetier >= 10")
            || low.contains("waystonetier >= 11")
            || low.contains("waystonetier >= 12")
            || low.contains("waystonetier >= 13")
            || low.contains("waystonetier >= 14")
        {
            return Some("poe2lab_waystone_high.mp3");
        }
        return Some("poe2lab_waystone_mid.mp3");
    }
    if low.contains("expedition logbook") || low.contains("logbook") {
        return Some("poe2lab_logbook.mp3");
    }
    if low.contains("\"tablet\"") || low.contains("tablet\"") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1") {
            "poe2lab_tablet_high.mp3"
        } else {
            "poe2lab_tablet.mp3"
        });
    }
    if low.contains("wombgift") {
        return Some("poe2lab_wombgift.mp3");
    }
    if low.contains("inscribed ultimatum") {
        return Some("poe2lab_ultimatum.mp3");
    }
    if low.contains("djinn barya") || low.contains("trial coins") {
        return Some(if low.contains("djinn barya") || matches!(fallback_tier_short, "t0" | "t1") {
            "poe2lab_barya_high.mp3"
        } else {
            "poe2lab_barya.mp3"
        });
    }
    if low.contains("\"relics\"") {
        return Some("poe2lab_relic.mp3");
    }
    if low.contains("map fragments") || low.contains("breachstones") || low.contains("misc map items") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1") {
            "poe2lab_fragment_high.mp3"
        } else {
            "poe2lab_fragment.mp3"
        });
    }
    if low.contains("catalyst") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1" | "t2") {
            "poe2lab_catalyst_high.mp3"
        } else {
            "poe2lab_catalyst.mp3"
        });
    }
    if low.contains("liquid ") || low.contains("emotion") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1" | "t2") {
            "poe2lab_emotion_high.mp3"
        } else {
            "poe2lab_emotion.mp3"
        });
    }
    if low.contains("essence") {
        return Some(if low.contains("perfect") {
            "poe2lab_essence_perfect.mp3"
        } else if low.contains("greater") {
            "poe2lab_essence_greater.mp3"
        } else {
            "poe2lab_essence.mp3"
        });
    }
    if low.contains("splinter")
        || low.contains("artifact")
        || low.contains("exotic coinage")
        || low.contains(" shard")
    {
        return Some("poe2lab_splinter.mp3");
    }

    // 8) Socketables (Class "Augment": Soul Cores, Idols, Runes)
    if low.contains("soul core") {
        return Some("poe2lab_soulcore_high.mp3");
    }
    if low.contains("\"idol\"") || low.contains("idol\"") {
        return Some(if matches!(fallback_tier_short, "t0" | "t1" | "t2") {
            "poe2lab_idol_high.mp3"
        } else {
            "poe2lab_idol.mp3"
        });
    }
    if low.contains("\"augment\"") {
        return Some(if low.contains("greater ") || low.contains("perfect ") || low.contains("rune of") {
            "poe2lab_rune_high.mp3"
        } else {
            "poe2lab_rune.mp3"
        });
    }

    // 9) Jewels (strictly Class "Jewels", NEVER matches "Jeweller" or "Jewellery"!)
    if low.contains("\"jewels\"") {
        return Some("poe2lab_jewel_high.mp3");
    }

    // 10) Gold
    if low.contains("\"gold\"") {
        return Some("poe2lab_gold_big.mp3");
    }

    // 11) Gear: Fractured, Enchanted, Unidentified Tiers, Quality/Sockets Salvage, Craft Bases, Flasks
    if low.contains("fractureditem") {
        return Some("poe2lab_base_fractured.mp3");
    }
    if low.contains("anyenchantment") {
        return Some("poe2lab_base_t0.mp3");
    }
    if low.contains("unidentifieditemtier >= 5") {
        return Some("poe2lab_rare_t5.mp3");
    }
    if low.contains("unidentifieditemtier >= 4") {
        return Some("poe2lab_rare_t4.mp3");
    }
    if low.contains("unidentifieditemtier") {
        return Some("poe2lab_rare_t3.mp3");
    }
    if low.contains("sockets >= 4") {
        return Some("poe2lab_exceptional_4s.mp3");
    }
    if low.contains("sockets >= 3") {
        return Some("poe2lab_exceptional_3s.mp3");
    }
    if low.contains("sockets >= 2") {
        return Some("poe2lab_exceptional_2s.mp3");
    }
    if low.contains("quality >=") {
        return Some("poe2lab_exceptional_qual.mp3");
    }
    if low.contains("itemlevel >= 82") {
        return Some("poe2lab_base_82.mp3");
    }
    if low.contains("itemlevel >= 81") {
        return Some("poe2lab_base_81.mp3");
    }
    if low.contains("\"rings\"") && low.contains("\"amulets\"") {
        return Some("poe2lab_rare_t3.mp3");
    }
    if low.contains("life flasks") || low.contains("mana flasks") {
        return Some("poe2lab_exceptional_flask.mp3");
    }
    if low.contains("\"charms\"") {
        return Some("poe2lab_exceptional_charm.mp3");
    }

    Some(match fallback_tier_short {
        "t0" => "poe2lab_divine.mp3",
        "t1" => "poe2lab_perfect_exalt.mp3",
        "t2" => "poe2lab_chaos.mp3",
        "t3" => "poe2lab_exalt.mp3",
        "unique" => "poe2lab_unique_mid.mp3",
        "craft" => "poe2lab_base_82.mp3",
        "map" => "poe2lab_waystone_high.mp3",
        _ => return None,
    })
}

/// Rewrites placeholder `poe2lab_v_<pack>_<tier>.wav` sound directives emitted by `compile_official_filter`
/// to real bundled flat-ASCII `poe2lab_*.mp3` cues and updates `required_voice_files`.
fn remap_compiled_voice_cues_to_mp3(compiled: &mut CompiledFilterResult) {
    let re_wav = Regex::new(
        r#"^(\s*)CustomAlertSoundOptional(\s+)"(PoE2Lab_[a-z0-9_]+/)?poe2lab_v_[a-z0-9_]+_(t0|t1|t2|t3|unique|craft|map|low)\.wav"(\s+\d+.*)$"#,
    )
    .unwrap();
    let re_selected = Regex::new(
        r#"^\s*CustomAlertSoundOptional\s+"(PoE2Lab_[a-z0-9_]+/)?(poe2lab_[a-z0-9_]+)\.mp3"\s+\d+"#,
    ).unwrap();
    let re_custom = Regex::new(
        r#"^\s*CustomAlertSound(?:Optional)?\s+"(PoE2Lab_Custom/[a-z0-9][a-z0-9_-]{0,63}\.(?:mp3|wav|ogg))"\s+\d+"#,
    ).unwrap();

    let mut used_mp3s: HashSet<String> = HashSet::new();
    let mut out_blocks: Vec<String> = Vec::new();
    let mut cur_block: Vec<String> = Vec::new();

    let flush_block = |block: &mut Vec<String>, out: &mut Vec<String>, used: &mut HashSet<String>| {
        if block.is_empty() {
            return;
        }
        let joined = block.join("\n");
        for line in block.iter_mut() {
            if let Some(caps) = re_wav.captures(line) {
                let prefix = caps.get(3).map_or("", |m| m.as_str());
                if let Some(cue) = pick_mp3_cue_for_rule(&joined, &caps[4]) {
                    let mp3 = format!("{prefix}{cue}");
                    *line = format!("{}CustomAlertSoundOptional{}\"{}\"{}", &caps[1], &caps[2], mp3, &caps[5]);
                    used.insert(mp3);
                } else {
                    // No matching spoken cue in pack: emit a clean built-in alert sound rather than wrong speech.
                    *line = format!("{}PlayAlertSound 4{}", &caps[1], &caps[5]);
                }
            } else if let Some(caps) = re_selected.captures(line) {
                // An explicit tier selection is already an MP3, not an auto cue.
                // Keep it in the deployment list even in a mixed auto/manual pack.
                if let Some(file) = voice_cue_filename(&caps[2]) {
                    let prefix = caps.get(1).map_or("", |m| m.as_str());
                    used.insert(format!("{prefix}{file}"));
                }
            } else if let Some(caps) = re_custom.captures(line) {
                used.insert(caps[1].to_owned());
            }
        }
        out.push(block.join("\n"));
        block.clear();
    };

    for line in compiled.filter_text.lines() {
        let trim = line.trim();
        if trim.is_empty() {
            flush_block(&mut cur_block, &mut out_blocks, &mut used_mp3s);
            out_blocks.push(String::new());
        } else {
            cur_block.push(line.to_string());
        }
    }
    flush_block(&mut cur_block, &mut out_blocks, &mut used_mp3s);

    if !used_mp3s.is_empty() {
        compiled.filter_text = out_blocks.join("\n");
        if !compiled.filter_text.ends_with('\n') {
            compiled.filter_text.push('\n');
        }
        let mut sorted: Vec<String> = used_mp3s.into_iter().collect();
        sorted.sort();
        compiled.required_voice_files = sorted;
    }
}

// Different presets may coexist in the same game folder. Keep each pack in its
// own subdirectory instead of overwriting every installed preset's recordings.
fn scope_filter_voices(compiled: &mut CompiledFilterResult, pack: &str) {
    if compiled.required_voice_files.is_empty() || !is_voice_pack(pack) {
        return;
    }
    let re = Regex::new(r#"(?m)^([ \t]*CustomAlertSoundOptional[ \t]+)"(poe2lab_[a-z0-9_]+\.mp3)""#).unwrap();
    let names = &mut compiled.required_voice_files;
    compiled.filter_text = re.replace_all(&compiled.filter_text, |caps: &regex::Captures<'_>| {
        if names.binary_search_by(|file| file.as_str().cmp(&caps[2])).is_ok() {
            format!("{}\"PoE2Lab_{pack}/{}\"", &caps[1], &caps[2])
        } else {
            caps[0].to_owned()
        }
    }).into_owned();
    for name in names.iter_mut() {
        if !name.starts_with("PoE2Lab_") {
            *name = format!("PoE2Lab_{pack}/{name}");
        }
    }
    names.sort();
    names.dedup();
}

fn confirm_filter_replace(app: &AppHandle, path: &Path) -> bool {
    use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
    !path.exists() || app.dialog().message("游戏过滤目录已有同名文件。确认覆盖现有规则？")
        .title("确认覆盖过滤器")
        .buttons(MessageDialogButtons::OkCancel)
        .blocking_show()
}

fn write_filter_text(path: &Path, text: &str) -> Result<(), String> {
    use std::io::Write;
    let parent = path.parent().ok_or("无效的过滤器保存目录")?;
    let mut tmp = tempfile::NamedTempFile::new_in(parent).map_err(|e| format!("创建临时文件失败：{e}"))?;
    tmp.write_all(text.trim_start_matches('\u{feff}').as_bytes())
        .and_then(|_| tmp.as_file().sync_all()).map_err(|e| format!("写入过滤文件失败：{e}"))?;
    tmp.persist(path).map_err(|e| format!("保存过滤文件失败：{}", e.error))?;
    Ok(())
}

#[cfg(test)]
#[test]
fn filter_six_themes_install_together_in_temp_directory() {
    use poe2lab_engines::filter_engine::{FilterAppearanceConfig, FilterPresetId, MarketRates};
    let tmp = tempfile::tempdir().unwrap();
    let mut recordings = HashSet::new();
    for &theme in FilterThemeId::all() {
        let req = FilterCompileRequest {
            preset: FilterPresetId::SpeedFarm,
            appearance: FilterAppearanceConfig::from_theme(theme),
            rates: MarketRates::default(),
            custom_rules: Vec::new(),
        };
        let pack = &req.appearance.voice_pack_id;
        let mut compiled = compile_official_filter(&req);
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        scope_filter_voices(&mut compiled, pack);
        let copied = audio::deploy_referenced(&compiled.required_voice_files, tmp.path()).unwrap();
        if pack == "builtin" {
            assert_eq!(copied, 0);
            assert!(compiled.filter_text.contains("PlayAlertSound"));
        } else {
            assert_eq!(copied, compiled.required_voice_files.len());
            assert!(copied > 0 && copied < 112);
            let divine = format!("PoE2Lab_{pack}/poe2lab_divine.mp3");
            assert!(compiled.required_voice_files.contains(&divine));
            assert!(compiled.required_voice_files.contains(&format!("PoE2Lab_{pack}/poe2lab_mirror.mp3")));
            recordings.insert(fs::read(tmp.path().join(divine)).unwrap());
        }
        let path = tmp.path().join(format!("{}.filter", theme.id_str()));
        write_filter_text(&path, &compiled.filter_text).unwrap();
        let text = fs::read_to_string(&path).unwrap();
        assert_eq!(text, compiled.filter_text);
        let lint = lint_filter(&text, get_filter_catalog(), Some(tmp.path()));
        assert!(lint.valid && lint.warning_count == 0, "{:?}", lint.diagnostics);
    }
    assert_eq!(recordings.len(), 5);
}

fn build_preview_tiers(req: &FilterCompileRequest) -> Vec<Value> {
    let specs: [(FilterTierId, &str, &str, &str); 8] = [
        (FilterTierId::T0MirrorDivine, "T0 魔镜/神圣/终极", "Divine Orb · 神圣石", "poe2lab_divine.mp3"),
        (FilterTierId::T1HighDiv, "T1 高阶神圣/完美通货", "Perfect Jeweller's Orb · 完美工匠石", "poe2lab_perfect_jeweller.mp3"),
        (FilterTierId::T2Chaos, "T2 混沌/中高阶通货", "Chaos Orb · 混沌石", "poe2lab_chaos.mp3"),
        (FilterTierId::T3Exalt, "T3 崇高/常规通货", "Exalted Orb · 崇高石", "poe2lab_exalt.mp3"),
        (FilterTierId::Unique, "暗金/传奇装备", "Headhunter · 猎首", "poe2lab_unique_t0.mp3"),
        (FilterTierId::ExceptionalCraft, "卓越/高物等做装底材", "Gemini Bow (iLvl 82) · 双子弓", "poe2lab_base_82.mp3"),
        (FilterTierId::MapsTablets, "引路石/碑牌/日志", "Waystone (Tier 15) · T15 引路石", "poe2lab_waystone_t15.mp3"),
        (FilterTierId::LowMisc, "常规杂项/低阶掉落", "Scroll of Wisdom · 知识卷轴", ""),
    ];

    let default_map = default_tiers_for_theme(req.appearance.theme);

    specs
        .into_iter()
        .map(|(tier, label, sample, mp3)| {
            let pack = req.appearance.voice_pack_for_tier(tier);
            let ta = req
                .appearance
                .tiers
                .get(tier.key())
                .or_else(|| default_map.get(tier.key()))
                .cloned()
                .unwrap_or_else(|| default_map.values().next().unwrap().clone());
            let eff_fs = req.appearance.effective_font_size(tier, false);
            let eff_icon = req.appearance.effective_icon(tier).map(|(sz, col, shp)| {
                json!({ "size": sz, "color": col, "shape": shp })
            });
            let eff_beam = req.appearance.effective_beam(tier).map(|(col, temp)| {
                json!({ "color": col, "temp": temp })
            });
            let (voice_file, custom_file, builtin) = match req.appearance.effective_sound(tier) {
                TierSound::Voice(file) => {
                    let cue = if file.ends_with(".wav") { mp3.to_owned() } else { file };
                    (Some(cue), None, None)
                }
                TierSound::Custom(path) => (None, Some(path), None),
                TierSound::Builtin(id) => (None, None, Some(id)),
                TierSound::Silent => (None, None, None),
            };
            json!({
                "tier_id": tier.key(),
                "label": label,
                "sample_item": sample,
                "font_size": eff_fs,
                "text_color": ta.text_color,
                "border_color": ta.border_color,
                "bg_color": ta.bg_color,
                "minimap_icon": eff_icon,
                "beam": eff_beam,
                "sound_choice": ta.sound_choice,
                "sound_pack": voice_file.as_ref().map(|_| pack),
                "voice_cue": voice_file.as_deref().and_then(|file| file.strip_suffix(".mp3")),
                "voice_file": custom_file.clone().or_else(|| voice_file.as_ref().map(|file| format!("PoE2Lab_{pack}/{file}"))),
                "custom_sound_file": custom_file,
                "builtin_sound_id": builtin,
                "audition_available": custom_file.is_some() || voice_file.as_ref().is_some_and(|file| {
                    get_voice_pack_dir(pack).is_some_and(|dir| dir.join(file).is_file())
                }),
            })
        })
        .collect()
}

// ============================================================================
// Group A: Loot Filter & 5 Female Voice Packs Commands (10 commands)
// ============================================================================

pub fn filter_get_metadata_sync() -> Value {
    let manifest = get_voice_manifest();
    let catalog = get_filter_catalog();
    let engine_packs = list_voice_packs();

    // Merge real manifest pack details (5 female packs × 112 MP3s) with engine VoicePackMeta
    let manifest_packs = manifest
        .get("packs")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default();

    let voice_packs: Vec<Value> = if !manifest_packs.is_empty() {
        manifest_packs
            .into_iter()
            .map(|mut mp| {
                if let Some(obj) = mp.as_object_mut() {
                    let id = obj.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    if let Some(ep) = engine_packs.iter().find(|p| p.id == id) {
                        obj.entry("style_desc".to_string())
                            .or_insert_with(|| json!(ep.style_desc));
                    }
                    obj.insert(
                        "tier_files".to_string(),
                        json!({
                            "t0_mirror_divine": "poe2lab_divine.mp3",
                            "t1_high_div": "poe2lab_perfect_exalt.mp3",
                            "t2_chaos": "poe2lab_chaos.mp3",
                            "t3_exalt": "poe2lab_exalt.mp3",
                            "unique": "poe2lab_unique_t0.mp3",
                            "exceptional_craft": "poe2lab_base_82.mp3",
                            "maps_tablets": "poe2lab_waystone_t15.mp3"
                        }),
                    );
                }
                mp
            })
            .collect()
    } else {
        engine_packs
            .into_iter()
            .map(|p| serde_json::to_value(p).unwrap_or_else(|_| json!({})))
            .collect()
    };

    let mut default_tiers_by_theme = Map::new();
    for &theme in FilterThemeId::all() {
        default_tiers_by_theme.insert(
            theme.id_str().to_string(),
            serde_json::to_value(default_tiers_for_theme(theme)).unwrap_or_else(|_| json!({})),
        );
    }

    let tiers_meta = json!([
        { "id": "t0_mirror_divine", "label": "T0 魔镜 / 神圣 / 顶级大货", "default_cue": "poe2lab_divine" },
        { "id": "t1_high_div", "label": "T1 高阶神圣 / 完美通货", "default_cue": "poe2lab_perfect_exalt" },
        { "id": "t2_chaos", "label": "T2 混沌 / 中高阶通货", "default_cue": "poe2lab_chaos" },
        { "id": "t3_exalt", "label": "T3 崇高 / 基础通货", "default_cue": "poe2lab_exalt" },
        { "id": "unique", "label": "暗金 / 传奇装备", "default_cue": "poe2lab_unique_t0" },
        { "id": "exceptional_craft", "label": "卓越多孔 / 高物等底材", "default_cue": "poe2lab_base_82" },
        { "id": "maps_tablets", "label": "引路石 / 碑牌 / 秘藏日志", "default_cue": "poe2lab_waystone_t15" },
        { "id": "low_misc", "label": "常规低阶 / 杂项", "default_cue": null }
    ]);

    json!({
        "ok": true,
        "presets": list_filter_presets(),
        "themes": list_filter_themes(),
        "voice_packs": voice_packs,
        "voice_manifest": manifest,
        "icon_shapes": OFFICIAL_ICON_SHAPES,
        "effect_colors": OFFICIAL_EFFECT_COLORS,
        "box_presets": [
            { "id": "compact", "name": "紧凑小框", "delta": -4, "desc": "高密度速刷不挡视野" },
            { "id": "standard", "name": "标准默认", "delta": 0, "desc": "平衡辨识度与屏占比" },
            { "id": "comfort_large", "name": "舒适大框", "delta": 4, "desc": "大字框轻松点拾，护眼推荐" },
            { "id": "elder_xl", "name": "超大长辈/高反差模式", "delta": 10, "desc": "所有显示项 >=42 号超大字框" }
        ],
        "icon_strategies": [
            { "id": "all", "name": "全部显示图标" },
            { "id": "mid_high", "name": "仅中高价值显示" },
            { "id": "jackpot_only", "name": "仅大货 (T0/T1) 显示" },
            { "id": "none", "name": "全部关闭小地图图标" }
        ],
        "tiers": tiers_meta,
        "default_tiers_by_theme": default_tiers_by_theme,
        "catalog_class_count": catalog.class_en_to_cn.len(),
        "catalog_basetype_count": catalog.basetypes_lower.len()
    })
}

#[tauri::command]
pub async fn filter_get_metadata() -> Result<Value, String> {
    tokio::task::spawn_blocking(filter_get_metadata_sync)
        .await
        .map_err(|e| format!("读取过滤元数据线程异常：{e}"))
}

#[tauri::command]
pub async fn filter_get_studio_catalog() -> Result<Value, String> {
    tokio::task::spawn_blocking(|| -> Result<Value, String> {
        let manifest = get_voice_manifest();
        if let Some(p) = find_resource_file("filter_catalog.json") {
            if let Ok(raw) = fs::read_to_string(&p) {
                if let Ok(mut v) = serde_json::from_str::<Value>(&raw) {
                    if let Some(obj) = v.as_object_mut() {
                        obj.insert("ok".into(), json!(true));
                        obj.insert("voice_manifest".into(), manifest.clone());
                    }
                    return Ok(v);
                }
            }
        }
        Ok(json!({
            "ok": true,
            "classes": [],
            "en_to_cn_qq": {},
            "bases": [],
            "builtin_sounds": [],
            "default_sandbox_drops": [],
            "voice_manifest": manifest
        }))
    })
    .await
    .map_err(|e| format!("读取过滤工坊字典线程异常：{e}"))?
}

fn filter_volume(request: &mut FilterCompileRequest, boost: Option<f64>) {
    if let Some(db) = boost.filter(|db| db.is_finite() && db.abs() > 0.01) {
        let volume = &mut request.appearance.sound_volume;
        if *volume > 0 {
            let gain = 10.0_f64.powf(db.clamp(-12.0, 12.0) / 20.0);
            *volume = (*volume as f64 * gain).round().clamp(10.0, 300.0) as u16;
        }
    }
}

#[tauri::command]
pub async fn filter_compile_preview(
    state: State<'_, AppState>,
    mut request: FilterCompileRequest,
    volume_boost_db: Option<f64>,
) -> Result<Value, String> {
    let market = state.market.clone();
    let cfg = state.cfg.get();
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let snap = market.build_effective_snapshot(Some(&cfg.realm));
        filter_volume(&mut request, volume_boost_db);
        let preview = filter_session::compile(&mut request, &snap, &cfg.realm, &cfg.active_league(None))?;
        let compiled = preview.compiled;
        audio::check_referenced(&compiled.required_voice_files)?;
        let lint = lint_filter(&compiled.filter_text, get_filter_catalog(), None);
        let preview_tiers = build_preview_tiers(&request);
        Ok(json!({
            "compiled": compiled,
            "preview_token": preview.token,
            "market_status": preview.status,
            "protection": filter_session::protection(&request),
            "lint": lint,
            "preview_tiers": preview_tiers
        }))
    })
    .await
    .map_err(|e| format!("编译过滤预览线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_install_to_game(
    app: AppHandle,
    state: State<'_, AppState>,
    mut request: FilterCompileRequest,
    filename: Option<String>,
    install_voice_pack: Option<bool>,
    volume_boost_db: Option<f64>,
    preview_token: Option<String>,
) -> Result<Value, String> {
    let market = state.market.clone();
    let cfg_store = state.cfg.clone();
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let cfg = cfg_store.get();
        let league = cfg.active_league(None);
        let snap = market.build_effective_snapshot(Some(&cfg.realm));
        filter_volume(&mut request, volume_boost_db);
        let preview = filter_session::compile(&mut request, &snap, &cfg.realm, &league)?;
        if preview_token.as_ref() != Some(&preview.token) {
            return Err("过滤设置、区服或行情已变化，请重新模拟或预览后安装。".into());
        }
        let compiled = preview.compiled;
        let voice_pack_id = request.appearance.voice_pack_id.trim().to_string();

        let clean_text = compiled.filter_text.trim_start_matches('\u{feff}');
        let pre_lint = lint_filter(clean_text, get_filter_catalog(), None);
        if pre_lint.error_count > 0 {
            let err_summary: Vec<String> = pre_lint
                .diagnostics
                .iter()
                .filter(|d| matches!(d.severity, poe2lab_engines::filter_engine::LintSeverity::Error))
                .take(3)
                .map(|d| format!("第 {} 行: {}", d.line_no, d.message))
                .collect();
            return Ok(json!({
                "ok": false,
                "lint": pre_lint,
                "error": format!("过滤语法自检未通过（已拦截写入防游戏报错）：{}", err_summary.join("；")),
                "message": format!("过滤语法自检发现 {} 处错误，已中止写入：{}", pre_lint.error_count, err_summary.join("；"))
            }));
        }

        let docs_dir = resolve_poe2_docs_dir();
        fs::create_dir_all(&docs_dir)
            .map_err(|e| format!("无法创建 PoE2 过滤目录 {}：{e}", docs_dir.display()))?;

        let default_fname = format!(
            "PoE2Lab_{}_{}.filter",
            request.preset.id_str(),
            request.appearance.theme.id_str()
        );
        let clean_name = sanitize_filter_filename(filename.as_deref(), &default_fname);
        let clean_name = filter_session::filename(&clean_name, &cfg.realm, &league);
        let filter_path = docs_dir.join(&clean_name);
        if !confirm_filter_replace(&app, &filter_path) {
            return Ok(json!({ "ok": false, "cancelled": true, "message": "已保留原过滤器" }));
        }

        let current = cfg_store.get();
        if current.realm != cfg.realm || current.active_league(None) != league {
            return Err("区服或赛季已切换，请重新预览过滤器。".into());
        }
        let has_custom_sounds = compiled
            .required_voice_files
            .iter()
            .any(|f| f.starts_with("PoE2Lab_Custom/"));
        let voice_files_copied = if (install_voice_pack.unwrap_or(true) || has_custom_sounds)
            && !compiled.required_voice_files.is_empty()
        {
            audio::deploy_referenced(&compiled.required_voice_files, &docs_dir)?
        } else {
            0
        };
        write_filter_text(&filter_path, clean_text)?;

        let lint = lint_filter(clean_text, get_filter_catalog(), Some(&docs_dir));
        let cn_env = detect_cn_filter_env(&docs_dir);

        let _ = cfg_store.update_fn(|c| {
            c.filter_preset_id = request.preset.id_str().to_string();
            c.filter_theme_id = request.appearance.theme.id_str().to_string();
            c.filter_voice_pack = voice_pack_id.clone();
            c.filter_appearance = json!(request.appearance);
        });

        let msg = if voice_files_copied > 0 {
            format!(
                "已安装过滤 {} 并部署 {} 条女声语音文件，进游戏按 F6 或在设置中选择即可生效！",
                clean_name, voice_files_copied
            )
        } else {
            format!("已安装过滤 {}，进游戏按 F6 或在设置中选择即可生效！", clean_name)
        };

        Ok(json!({
            "ok": true,
            "filter_path": filter_path.to_string_lossy().into_owned(),
            "voice_pack_id": voice_pack_id,
            "voice_files_copied": voice_files_copied,
            "lint": lint,
            "cn_env": cn_env,
            "message": format!("{msg} {}", preview.status)
        }))
    })
    .await
    .map_err(|e| format!("安装过滤规则线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_import_external(
    file_path: String,
    options: Option<ImportUpgradeOptions>,
    entry: Option<usize>,
) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let bundle = poe2lab_engines::filter_engine::resolve_filter_path(Path::new(file_path.trim()), entry)?;
        if bundle.choices.len() > 1 && entry.is_none() {
            return Ok(json!({ "choices": bundle.choices }));
        }
        let opts = options.unwrap_or_default();
        let mut report = import_external_filter(bundle.text.as_bytes(), "Imported.filter", &opts)?;

        // If restyling applied a PoE2 Lab voice pack, remap `.wav` placeholders to real `.mp3` cues
        if let Some(appearance) = &opts.restyle_appearance {
            let mut dummy = CompiledFilterResult {
                preset: poe2lab_engines::filter_engine::FilterPresetId::EndgameMf5e,
                theme: FilterThemeId::ObsidianGold,
                filter_text: std::mem::take(&mut report.upgraded_filter_text),
                rule_count: report.total_rules,
                required_voice_files: Vec::new(),
                dynamic_cutoff_exalted: 0.0,
            };
            remap_compiled_voice_cues_to_mp3(&mut dummy);
            scope_filter_voices(&mut dummy, appearance.voice_pack_id.trim());
            let rules = poe2lab_engines::filter_engine::parse_filter_rules(&dummy.filter_text);
            for group in &mut report.tree_groups {
                for rule in &mut group.rules {
                    let block = rules.get(rule.index).ok_or("过滤器重新配色后规则数量异常")?;
                    rule.raw_block = block.raw_lines.join("\n") + "\n";
                }
            }
            report.upgraded_filter_text = dummy.filter_text;
        }
        let mut result = serde_json::to_value(report).map_err(|_| "整理导入规则失败")?;
        result["choices"] = json!(bundle.choices);
        result["bundled_count"] = json!(bundle.audio.len());
        result["missing_optional"] = json!(bundle.missing_optional);
        result["import_id"] = json!(filter_assets::remember(bundle));
        Ok(result)
    })
    .await
    .map_err(|e| format!("导入外部过滤线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_save_imported(
    app: AppHandle,
    state: State<'_, AppState>,
    filter_text: String,
    filename: String,
    voice_pack_id: Option<String>,
    export_only: Option<bool>,
    import_id: Option<u64>,
) -> Result<Value, String> {
    let cfg = state.cfg.get();
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        use tauri_plugin_dialog::DialogExt;
        let clean_text = filter_text.trim_start_matches('\u{feff}');
        let lint = lint_filter(clean_text, get_filter_catalog(), None);
        if !lint.valid {
            return Ok(json!({ "ok": false, "error": "语法检查未通过，请修改后再保存", "lint": lint }));
        }
        let clean_name = sanitize_filter_filename(Some(&filename), "PoE2Lab_Imported.filter");
        let filter_path = if export_only.unwrap_or(false) {
            let Some(file) = app.dialog().file().set_title("另存过滤器")
                .add_filter("掉落过滤器", &["filter"]).set_file_name(clean_name).blocking_save_file()
            else {
                return Ok(json!({ "ok": false, "cancelled": true }));
            };
            let path = file.into_path().map_err(|_| "请选择本地文件")?;
            if !path.extension().is_some_and(|ext| ext.eq_ignore_ascii_case("filter")) {
                return Err("文件扩展名应为 .filter".into());
            }
            path
        } else {
            let dir = resolve_poe2_docs_dir();
            fs::create_dir_all(&dir).map_err(|e| format!("创建过滤目录失败：{e}"))?;
            let path = dir.join(filter_session::filename(&clean_name, &cfg.realm, &cfg.active_league(None)));
            if !confirm_filter_replace(&app, &path) {
                return Ok(json!({ "ok": false, "cancelled": true }));
            }
            path
        };
        let docs_dir = filter_path.parent().ok_or("无效的过滤目录")?;
        let imported_audio_count = filter_assets::deploy(import_id, clean_text, &filter_path)?;
        // Re-read the *edited* rules: a pinned tier may be the only active
        // voice, and a disabled group must not deploy its old recordings.
        // User-imported `PoE2Lab_Custom/*` files referenced in the filter always deploy.
        let referenced_audio = audio::filter_references(clean_text);
        let to_deploy: Vec<String> = match voice_pack_id.as_deref() {
            Some("builtin" | "none" | "") => referenced_audio
                .into_iter()
                .filter(|p| p.starts_with("PoE2Lab_Custom/"))
                .collect(),
            Some(id) if !is_voice_pack(id) => return Err("未识别的语音包".into()),
            _ => referenced_audio,
        };
        let voice_files_copied = if to_deploy.is_empty() {
            0
        } else {
            audio::deploy_referenced(&to_deploy, docs_dir)?
        };
        write_filter_text(&filter_path, clean_text)?;
        let lint = lint_filter(clean_text, get_filter_catalog(), Some(docs_dir));
        Ok(json!({
            "ok": true,
            "filter_path": filter_path.to_string_lossy().into_owned(),
            "imported_audio_count": imported_audio_count,
            "voice_files_copied": voice_files_copied,
            "lint": lint
        }))
    })
    .await
    .map_err(|e| format!("保存导入过滤线程异常：{e}"))?
}

pub fn filter_lint_text_sync(filter_text: String) -> LintReport {
    lint_filter(&filter_text, get_filter_catalog(), None)
}

#[tauri::command]
pub async fn filter_lint_text(filter_text: String) -> Result<LintReport, String> {
    tokio::task::spawn_blocking(move || filter_lint_text_sync(filter_text))
        .await
        .map_err(|e| e.to_string())
}

pub fn filter_simulate_drop_sync(filter_text: String, item: SimulatedDropItem) -> DropSimulationResult {
    simulate_drop(&filter_text, &item)
}

#[tauri::command]
pub async fn filter_simulate_drop(
    filter_text: String,
    mut item: SimulatedDropItem,
    official: Option<bool>,
) -> Result<DropSimulationResult, String> {
    tokio::task::spawn_blocking(move || {
        if official.unwrap_or(false) {
            let cat = get_filter_catalog();
            // Keep explicit price tags in the simulated item; an exact Hide
            // must not accidentally match a modified in-game name.
            if let Some(name) = cat.canonical_base(&item.base_type) {
                item.base_type = name;
            }
            if let Some((class, _)) = cat.class_en_to_cn.iter().find(|(_, cn)| **cn == item.class) {
                item.class = class.to_owned();
            }
        }
        filter_simulate_drop_sync(filter_text, item)
    })
        .await
        .map_err(|e| e.to_string())
}

pub fn filter_audition_voice_cue_sync(pack_id: String, cue_id: String) -> Result<Value, String> {
    audio::audition(&pack_id, &cue_id)
}

#[tauri::command]
pub async fn filter_audition_voice_cue(pack_id: String, cue_id: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || filter_audition_voice_cue_sync(pack_id, cue_id))
        .await
        .map_err(|e| format!("语音试听线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_list_custom_sounds() -> Result<Value, String> {
    tokio::task::spawn_blocking(audio::list_custom_sounds)
        .await
        .map_err(|e| format!("读取自定义音效库线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_import_custom_sound(
    file_path: String,
    label: Option<String>,
) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || {
        audio::import_custom_sound(Path::new(file_path.trim()), label.as_deref())
    })
    .await
    .map_err(|e| format!("导入自定义音效线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_delete_custom_sound(filename: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || audio::delete_custom_sound(filename.trim()))
        .await
        .map_err(|e| format!("删除自定义音效线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_audition_custom_sound(filename: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || audio::audition_custom_sound(filename.trim()))
        .await
        .map_err(|e| format!("试听自定义音效线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_detect_cn_env() -> Result<CnFilterEnvReport, String> {
    tokio::task::spawn_blocking(|| detect_cn_filter_env(&resolve_poe2_docs_dir()))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn filter_migrate_wegame_trap(state: State<'_, AppState>) -> Result<Value, String> {
    if state.cfg.get().realm != "cn" {
        return Err("WeGame 过滤器迁移仅适用于国服，请先切换区服。".into());
    }
    tokio::task::spawn_blocking(|| -> Result<Value, String> {
        let docs_dir = resolve_poe2_docs_dir();
        let moved = migrate_cn_wegame_filters(&docs_dir)?;
        let moved_files: Vec<String> = moved
            .into_iter()
            .map(|p| p.to_string_lossy().into_owned())
            .collect();
        let msg = if moved_files.is_empty() {
            "WeGameFilters 目录中未发现需要迁移的过滤或音频文件。".to_string()
        } else {
            format!(
                "已将 {} 个过滤/音频文件复制到 PoE2 文档根目录，源文件已保留。",
                moved_files.len()
            )
        };
        Ok(json!({
            "ok": true,
            "moved_files": moved_files,
            "message": msg
        }))
    })
    .await
    .map_err(|e| format!("迁移目录线程异常：{e}"))?
}

// ============================================================================
// Group B: Custom Font, INI Performance & PoE2 1.0 VFX Commands (8 commands)
// ============================================================================

pub fn font_list_options_sync() -> Result<Value, String> {
    let val = FONT_OPTIONS_CACHE.get_or_init(|| {
        let chill_path = find_resource_file("fonts/ChillRoundM.ttf");
        let chill_metrics = chill_path
            .as_ref()
            .and_then(|p| fs::read(p).ok())
            .and_then(|b| parse_font_info(&b).ok());

        let builtin_presets = json!([
            {
                "id": "default",
                "name": "游戏原生默认字体",
                "description": "保留游戏或汉化方案的字体和字号。"
            },
            {
                "id": "cn_serif",
                "name": "国服经典宋体/黑体混排 (官方兼容)",
                "description": "国际服简体汉化的默认字体，以汉化方案中的选择为准。"
            }
        ]);

        let mut ofl_presets = Vec::new();
        if let Some(ref p) = chill_path {
            let size_bytes = fs::metadata(p).map(|m| m.len()).unwrap_or(0);
            ofl_presets.push(json!({
                "id": "chill_round_m",
                "name": "寒蝉半圆体 (ChillRoundM · SIL OFL 1.1)",
                "license": "SIL Open Font License 1.1 (100% 免费商用/内置)",
                "path": p.to_string_lossy().into_owned(),
                "size_bytes": size_bytes,
                "supports_dynamic_t2s_cmap": true,
                "metrics": chill_metrics,
                "description": "工具内置字体，仅用于字体体检和保存偏好。"
            }));
        }

        let system_fonts = enumerate_windows_fonts();
        json!({
            "ok": true,
            "builtin_presets": builtin_presets,
            "ofl_presets": ofl_presets,
            "system_fonts": system_fonts
        })
    });
    Ok(val.clone())
}

#[tauri::command]
pub async fn font_list_options() -> Result<Value, String> {
    tokio::task::spawn_blocking(font_list_options_sync)
        .await
        .map_err(|e| format!("读取字体列表线程异常：{e}"))?
}

pub fn font_inspect_file_sync(path: String) -> Result<Value, String> {
    let p = Path::new(path.trim());
    if !p.is_file() {
        return Err(format!("字体文件不存在：{path}"));
    }
    let bytes = fs::read(p).map_err(|e| format!("读取字体文件失败：{e}"))?;
    let metrics = parse_font_info(&bytes)?;
    Ok(json!({
        "ok": true,
        "path": path,
        "chat_icon_warning": metrics.oversized_chat_icon_warning,
        "recommended_line_spacing": metrics.recommended_item_popup_line_spacing as f32,
        "metrics": metrics
    }))
}

#[tauri::command]
pub async fn font_inspect_file(path: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || font_inspect_file_sync(path))
        .await
        .map_err(|e| format!("解析字体文件线程异常：{e}"))?
}

fn parse_ini_to_json(raw: &str) -> Value {
    let mut root = Map::new();
    let mut section = String::from("ROOT");
    for line in raw.lines() {
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') || t.starts_with(';') {
            continue;
        }
        if t.starts_with('[') && t.ends_with(']') && t.len() >= 2 {
            section = t[1..t.len() - 1].trim().to_ascii_uppercase();
            continue;
        }
        if let Some((k, v)) = t.split_once('=') {
            let sec_obj = root
                .entry(section.clone())
                .or_insert_with(|| Value::Object(Map::new()));
            if let Some(m) = sec_obj.as_object_mut() {
                m.insert(k.trim().to_string(), Value::String(v.trim().to_string()));
            }
        }
    }
    Value::Object(root)
}

#[tauri::command]
pub async fn ini_get_status() -> Result<Value, String> {
    tokio::task::spawn_blocking(|| {
        let docs_dir = resolve_poe2_docs_dir();
        let paths = detect_poe2_ini_paths(&docs_dir);
        let ini_paths: Vec<String> = paths
            .iter()
            .map(|p| p.to_string_lossy().into_owned())
            .collect();

        let current_values = paths
            .first()
            .and_then(|p| fs::read_to_string(p).ok())
            .map(|s| parse_ini_to_json(&s))
            .unwrap_or_else(|| json!({}));

        let has_backup = paths
            .iter()
            .any(|p| PathBuf::from(format!("{}.poe2lab.bak", p.display())).is_file());

        let presets = json!([
            {
                "id": "balanced",
                "name": "平衡流畅 (推荐)",
                "description": "开启动态粒子剔除2 + 隐藏已过滤地面物 + 144FPS 限帧，兼顾画质与稳帧。",
                "config": Poe2IniPerfConfig::from_preset(IniPerfPreset::Balanced)
            },
            {
                "id": "high_fps",
                "name": "高帧刷图模式",
                "description": "关闭高耗光照与屏幕空间特效 + 精简界面动画，裂隙/迷雾团战更丝滑。",
                "config": Poe2IniPerfConfig::from_preset(IniPerfPreset::HighFps)
            },
            {
                "id": "ultra_potato_juiced",
                "name": "极致满油清屏防卡死",
                "description": "全项性能拉满 + 60FPS 稳态锁帧，专为核显/老显卡/高油多人车队定制。",
                "config": Poe2IniPerfConfig::from_preset(IniPerfPreset::UltraPotatoJuiced)
            }
        ]);

        json!({
            "ok": true,
            "poe2_docs_dir": docs_dir.to_string_lossy().into_owned(),
            "ini_paths": ini_paths,
            "has_backup": has_backup,
            "presets": presets,
            "current_values": current_values
        })
    })
    .await
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn ini_apply_perf(config: Poe2IniPerfConfig) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let docs_dir = resolve_poe2_docs_dir();
        let paths = detect_poe2_ini_paths(&docs_dir);
        if paths.is_empty() {
            return Ok(json!({
                "ok": false,
                "reports": [],
                "message": format!("未在 {} 中检测到游戏 INI 配置文件，请先启动一次《流放之路 2》。", docs_dir.display())
            }));
        }
        let mut reports: Vec<IniPatchReport> = Vec::new();
        for p in &paths {
            reports.push(apply_poe2_ini_perf(p, &config)?);
        }
        Ok(json!({
            "ok": true,
            "reports": reports,
            "message": format!("已优化 {} 个 PoE2 配置文件（已自动创建 .poe2lab.bak 备份），重启游戏生效！", reports.len())
        }))
    })
    .await
    .map_err(|e| format!("INI 优化线程异常：{e}"))?
}

#[tauri::command]
pub async fn ini_restore_backup(ini_path: Option<String>) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let targets: Vec<PathBuf> = match ini_path.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            Some(p) => vec![PathBuf::from(p)],
            None => detect_poe2_ini_paths(&resolve_poe2_docs_dir()),
        };
        let mut restored_paths = Vec::new();
        for p in &targets {
            if restore_poe2_ini_backup(p)? {
                restored_paths.push(p.to_string_lossy().into_owned());
            }
        }
        let ok = !restored_paths.is_empty();
        let message = if ok {
            format!("已从 .poe2lab.bak 恢复 {} 个配置文件。", restored_paths.len())
        } else {
            "未找到可恢复的 .poe2lab.bak 备份文件。".to_string()
        };
        Ok(json!({
            "ok": ok,
            "restored_paths": restored_paths,
            "message": message
        }))
    })
    .await
    .map_err(|e| format!("INI 还原线程异常：{e}"))?
}

#[tauri::command]
pub fn vfx_get_presets() -> Value {
    json!({
        "ok": true,
        "bd_presets": list_vfx_bd_presets()
    })
}

#[tauri::command]
pub async fn vfx_apply_patch(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    config: VfxStagingConfig,
    plan_token: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先完全退出游戏后再应用特效精简补丁！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        let selected = VfxSelection::new(&config)?;
        emit_patch_progress(&app_bg, 5, "vfx_scan", "检查当前客户端的技能与环境目录…", "running");
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let (candidate_paths, protected) = vfx::scan(&client, &selected)?;
        let snap = PatchSnapshot::read_vfx(&client, &candidate_paths)?;
        let from_backup = snap.price || snap.zh || snap.vfx;
        let work_dir = make_temp_work_dir("vfx")?;
        let extract_dir = work_dir.path().join("extract");
        let stage_dir = work_dir.path().join("stage");

        emit_patch_progress(
            &app_bg,
            25,
            "vfx_extract",
            &format!("正在提取 {} 个原始特效文件...", candidate_paths.len()),
            "running",
        );
        let ext = client.extract(&extract_dir, &candidate_paths, !from_backup, |ev| {
            let pct = 25 + ((ev.percent as u16) * 25 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_extract", "提取特效资源…", "running");
        })?;
        let input = vfx::extracted(&ext, &extract_dir, &candidate_paths, from_backup)?;
        emit_patch_progress(&app_bg, 55, "vfx_compile", "分析粒子、附加效果及环境文件…", "running");
        let mut report = compile_vfx_staging(&input, &stage_dir, &config)?;
        report.skipped_unsafe += protected;
        let n = report.output_files.len();
        if let Some(preview) = vfx::preview(&client, &snap, &config, &report, plan_token.as_deref())? {
            emit_patch_progress(&app_bg, 100, "vfx_preview", "预检完成，尚未写入游戏。", "done");
            return Ok(preview);
        }
        emit_patch_progress(&app_bg, 72, "vfx_apply", &format!("正在写入 {n} 个独立特效资源…"), "running");
        let result = patch_guard::apply_stage(&client, &stage_dir, &snap.index, false, true, |ev| {
            let pct = 72 + ((ev.percent as u16) * 26 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_apply", "正在写入特效并校验…", "running");
        })?;
        let ok = vfx::applied(&result, &snap, &report.output_files);
        let message = if ok {
            format!("特效层已校验：粒子 {}、附加效果 {}、环境 {} 个文件。", report.processed_pet, report.processed_ao, report.processed_env)
        } else {
            vfx::failure(&result, "特效安装")
        };
        emit_patch_progress(&app_bg, 100, "vfx_done", &message, if ok { "done" } else { "error" });
        Ok(json!({ "ok": ok, "message": message }))
    })
    .await
    .map_err(|e| format!("VFX 任务线程异常：{e}"))?
}

#[tauri::command]
pub async fn vfx_restore_only(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先退出游戏后再还原特效！",
                proc_guard.matched_processes.join(", ")
            ));
        }
        emit_patch_progress(&app_bg, 15, "vfx_restore", "正在独立卸载 poe2lab/vfx_patch（保留物价与汉化补丁）...", "running");
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let snap = PatchSnapshot::read_vfx(&client, &[])?;
        patch_guard::ensure_closed(&client)?;
        let result = client.restore_vfx(&snap.index, |ev| {
            let pct = 15 + ((ev.percent as u16) * 80 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_restore", "正在还原特效…", "running");
        })?;
        let ok = vfx::restored(&result, &snap);
        let message = match (ok, snap.vfx) {
            (true, true) => "已独立卸载特效层并完成回读校验。".to_string(),
            (true, false) => "当前没有安装独立特效层，无需卸载。".to_string(),
            _ => vfx::failure(&result, "特效卸载"),
        };
        emit_patch_progress(&app_bg, 100, "vfx_restore_done", &message, if ok { "done" } else { "error" });
        Ok(json!({ "ok": ok, "message": message }))
    })
    .await
    .map_err(|e| format!("VFX 还原线程异常：{e}"))?
}

// ============================================================================
// Group C: Client Patch Workshop Commands (8 commands)
// ============================================================================

fn enrich_backups_with_timestamps(backup_dir: &Path) -> Vec<Value> {
    list_patch_backups(backup_dir)
        .into_iter()
        .map(|entry| {
            let modified_at = fs::metadata(&entry.path)
                .and_then(|m| m.modified())
                .ok()
                .map(|st| {
                    let dt: DateTime<Utc> = st.into();
                    dt.to_rfc3339()
                });
            json!({
                "name": entry.name,
                "path": entry.path,
                "size_bytes": entry.size_bytes,
                "file_count": entry.file_count,
                "modified_at": modified_at
            })
        })
        .collect()
}

/// Extracts actionable Chinese diagnostics (error_code, human message, recovery suggestion)
/// from a failed `poe2lab_bundle_tool.exe` invocation.
fn diagnose_bundle_tool_failure(
    res: &poe2lab_engines::patch_engine::BundleToolResult,
    stage_label: &str,
) -> (String, String, String) {
    let raw_err = res
        .parsed_json
        .as_ref()
        .and_then(|v| v.get("error").and_then(|e| e.as_str()))
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from)
        .or_else(|| {
            let sd = res.stderr.trim();
            if !sd.is_empty() {
                Some(sd.lines().rev().take(3).collect::<Vec<_>>().into_iter().rev().collect::<Vec<_>>().join(" | "))
            } else {
                let so = res.stdout.trim();
                if !so.is_empty() { Some(so.chars().take(260).collect()) } else { None }
            }
        })
        .unwrap_or_else(|| format!("exit={}", res.exit_code));

    let low = raw_err.to_lowercase();
    if low.contains("index_changed_after_extract") {
        return ("stale_plan".into(), "确认后游戏索引发生了变化，已停止写入。".into(), "请重新预检。".into());
    }
    if low.contains("os error 5") || low.contains("access is denied") || low.contains("拒绝访问") || low.contains("permission denied") {
        return (
            "permission_denied".to_string(),
            format!("{stage_label}失败：游戏目录权限不足。"),
            "游戏安装在系统保护目录（如 C:\\Program Files），请右键「以管理员身份运行」PoE2 Lab 后重试。".to_string(),
        );
    }
    if low.contains("被其他程序修改") || low.contains("冲突提醒") || low.contains("第三方") || low.contains("external_modified") {
        return (
            "third_party_conflict".to_string(),
            format!("{stage_label}被安全拦截：检测到客户端已安装其他第三方补丁或索引被外部修改。"),
            "请重新预检；若已有补丁缺少原版备份，请先验证游戏文件完整性。".to_string(),
        );
    }
    if low.contains("orig_index.bin") || low.contains("patch_state.json") || low.contains("原版备份") {
        return (
            "missing_backup_or_dirty_client".to_string(),
            format!("{stage_label}中止：检测到客户端残留历史补丁或第三方修改，且缺少干净的原版索引备份。"),
            "请先在 Steam / Epic / 官方启动器 / WeGame 中点击「验证游戏文件完整性」恢复原版客户端，再重新一键安装本补丁。".to_string(),
        );
    }
    if low.contains("no bundles2") || low.contains("content.ggpk") && low.contains("not found") || low.contains("neither bundles2") {
        return (
            "invalid_game_dir".to_string(),
            format!("{stage_label}失败：当前目录未找到 Bundles2/_.index.bin 或 Content.ggpk。"),
            "请确认选择的是《流放之路 2》实际游戏根目录（Steam / Epic / 官方 GGG / 腾讯 WeGame），不要错选外层文件夹或一代目录。".to_string(),
        );
    }
    if low.contains("oodle") || low.contains("truncated") || low.contains("decompress") || low.contains("corrupt") {
        return (
            "corrupt_or_third_party_bundle".to_string(),
            format!("{stage_label}失败：解包客户端资源异常，通常由第三方补丁损坏了部分资源包导致。"),
            "建议先在启动器中「验证游戏文件完整性」清理异常第三方补丁后再重新安装。".to_string(),
        );
    }
    (
        "bundle_tool_error".to_string(),
        format!("{stage_label}失败，请检查资源是否适用于当前客户端。"),
        "请确认已完全关闭游戏；若曾安装其他第三方补丁，建议先执行「无损还原」或在启动器验证完整性后重试。".to_string(),
    )
}

#[tauri::command]
pub async fn patch_inspect_game(
    state: State<'_, AppState>,
    game_dir: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let cls = classify_poe2_dir_detail(&resolved_dir);
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let res = client.inspect(false, |_| {})?;
        let backups = enrich_backups_with_timestamps(&client.backup_dir);
        let ins = res.parsed_json.as_ref().ok_or("体检未返回有效的客户端状态。")?;
        let tp_detected = patch_guard::has_external(ins);
        let ext_mod = ins["external_modified_after_patch"] == true;
        let game_upd = ins["game_updated_since_patch"] == true;
        let missing = ins["is_patched"] == true && (ins["has_backup"] != true ||
            !ins["orig_index_sha256"].as_str().is_some_and(|s| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit())));
        let layer_candidate = missing && cls.realm == "cn" && ins["client_kind"] == "bundles2"
            && ins["patch_protocol"] == 32 && ins["is_zh_patched"] != true;
        let (error_code, error_msg, suggestion) = if res.exit_code != 0 || ins["ok"] != true {
            let (c, e, s) = diagnose_bundle_tool_failure(&res, "客户端体检");
            (Some(c), Some(e), Some(s))
        } else if ins["interrupted"] == true || ins["has_layer"] == true {
            (Some("undo_required".into()), Some("检测到安装中断或独立叠加层。再次安装前请先撤销上次安装。".into()), None)
        } else if missing && !layer_candidate {
            (Some("missing_backup".into()), Some("已有补丁但缺少有效备份，请先验证游戏文件完整性。".into()), None)
        } else {
            (None, None, None)
        };

        let storage_cn = if cls.storage_mode == "ggpk" { "Content.ggpk" } else { "Bundles2" };
        let summary_msg = if let Some(ref e) = error_msg {
            e.clone()
        } else if layer_candidate {
            "国服独立索引缺少原版备份。兼容安装将先检查相关资源、另存现状，只叠加无冲突项。".into()
        } else if tp_detected || ext_mod {
            format!("{} ({}) 检测到外部补丁痕迹，安装前将再次检查资源冲突。", cls.launcher_label, storage_cn)
        } else if game_upd {
            format!("✅ {} ({}) 体检通过（检测到游戏已更新，建议重新一键安装同步补丁）。", cls.launcher_label, storage_cn)
        } else {
            let run_text = if proc_guard.running {
                "⚠ 游戏正在运行，请先关闭后再安装补丁"
            } else {
                "进程未运行，可安全写入"
            };
            format!(
                "✅ {} ({}) 体检通过（{} · 历史备份 {} 份）",
                cls.launcher_label,
                storage_cn,
                run_text,
                backups.len()
            )
        };

        Ok(json!({
            "ok": error_code.is_none(),
            "game_dir": resolved_dir,
            "realm": cls.realm,
            "client_type": cls.client_type,
            "launcher": cls.launcher,
            "launcher_label": cls.launcher_label,
            "storage_mode": cls.storage_mode,
            "poe2_running": proc_guard.running,
            "running_processes": proc_guard.matched_processes,
            "third_party_detected": tp_detected,
            "external_modified_after_patch": ext_mod,
            "game_updated_since_patch": game_upd,
            "error_code": error_code,
            "error": error_msg,
            "suggestion": suggestion,
            "message": summary_msg,
            "patched": ins["is_patched"],
            "is_zh_patched": ins["is_zh_patched"] == true,
            "is_price_patched": ins["is_price_patched"] == true,
            "is_vfx_patched": ins["is_vfx_patched"] == true,
            "zh_patched_count": ins["zh_patched_count"].as_u64().unwrap_or(0),
            "price_patched_count": ins["patched_files"].as_array().map(|a| a.len()).unwrap_or(0),
            "vfx_patched_count": ins["vfx_patched_count"].as_u64().unwrap_or(0),
            "has_zh_entries": ins["has_zh_entries"] == true,
            "zh_mode": ins["zh_mode"],
            "zh_slot": ins["zh_slot"],
            "zh_font": ins["zh_font"],
            "zh_keep_en_item_names": ins["zh_keep_en_item_names"] == true,
            "backup_ready": ins["has_backup"],
            "can_undo": ins["can_undo"] == true,
            "has_layer": ins["has_layer"] == true,
            "baseline": if ins["verified_base"] == true { "verified" } else if layer_candidate { "snapshot" } else { "unknown" },
            "backups": backups
        }))
    })
    .await
    .map_err(|e| format!("巡检客户端失败：{e}"))?
}

#[tauri::command]
pub fn patch_get_presets() -> Value {
    let presets = json!([
        {
            "id": "standard_full",
            "name": "全能标准版（汉化 + 动态5档物价 + 8碑牌隔离 + QOL 9件套 + 图标）",
            "description": "国际服简体汉化、5 档真彩色物价、装备词缀染色、航海符文图标、防坑红字与碑牌、引路石图标底价。",
            "config": get_patch_preset_config(PatchPresetBundle::StandardFull)
        },
        {
            "id": "zh_only",
            "name": "纯净简体汉化版（零改名 / 零物价标签）",
            "description": "仅将国际服官方繁体无缝转换为国服术语简体，不改任何物品名称，安装前检查与已有补丁的资源冲突。",
            "config": get_patch_preset_config(PatchPresetBundle::ZhOnly)
        },
        {
            "id": "cn_zero_rename_v3",
            "name": "国服零改名查价安全版 V3（推荐国服 WeGame）",
            "description": "保留底材名称，包含 8 碑牌独立词缀、装备词缀分类染色、航海符文图标、QOL 9 件套与碑牌、引路石图标底价。",
            "config": get_patch_preset_config(PatchPresetBundle::CnZeroRenameV3)
        },
        {
            "id": "custom",
            "name": "完全自定义工坊",
            "description": "自由勾选每一项 QOL、CSD 词缀染色模式、动态调色盘、自定义字体与图标风格。",
            "config": get_patch_preset_config(PatchPresetBundle::Custom)
        }
    ]);

    let islands: Vec<Value> = sailing_islands_catalog()
        .into_iter()
        .map(|(id, grade, label, digs)| {
            json!({ "id": id, "grade": grade, "label": label, "dig_sites": digs })
        })
        .collect();

    let commands: Vec<Value> = short_slash_commands()
        .into_iter()
        .map(|(orig, short)| json!({ "original": orig, "short": short }))
        .collect();

    json!({
        "ok": true,
        "presets": presets,
        "sailing_islands": islands,
        "short_commands": commands,
        "default_qol": QolPackConfig::default(),
        "default_csd": get_patch_preset_config(PatchPresetBundle::StandardFull).csd_config
    })
}

fn enforce_preset(cfg: &mut PatchBundleConfig, preset: PatchPresetBundle, realm: &str) -> Result<(), String> {
    if !matches!(realm, "global" | "cn") {
        return Err("请先确认游戏区服。".into());
    }
    match preset {
        PatchPresetBundle::CnZeroRenameV3 if realm != "cn" => return Err("国服专用方案仅适用于 WeGame 目录。".into()),
        PatchPresetBundle::ZhOnly if realm == "cn" => return Err("国服已内置简体中文，请选择国服零改名版。".into()),
        PatchPresetBundle::ZhOnly => *cfg = get_patch_preset_config(preset),
        PatchPresetBundle::StandardFull => {
            cfg.apply_zh_translation = realm != "cn";
            cfg.apply_price_labels = true;
            cfg.cn_zero_rename_v3 = false;
        }
        PatchPresetBundle::CnZeroRenameV3 => {
            cfg.apply_zh_translation = false;
            cfg.apply_price_labels = false;
            cfg.cn_zero_rename_v3 = true;
            if cfg.csd_config.mode == CsdColorMode::ColorAndTag {
                cfg.csd_config.mode = CsdColorMode::ValueOnly;
            }
        }
        PatchPresetBundle::Custom if realm == "cn" => cfg.apply_zh_translation = false,
        _ => {}
    }
    Ok(())
}

fn parse_preset_bundle(raw: Option<&str>) -> PatchPresetBundle {
    match raw.map(|s| s.trim().to_ascii_lowercase()).as_deref() {
        Some("zh_only") => PatchPresetBundle::ZhOnly,
        Some("cn_zero_rename_v3") => PatchPresetBundle::CnZeroRenameV3,
        Some("custom") => PatchPresetBundle::Custom,
        _ => PatchPresetBundle::StandardFull,
    }
}

// Fast refresh updates the *installed* scheme. A workshop draft or the last
// installation on the other realm must not silently enable/disable renaming.
fn refresh_zero_rename(meta: &Value, realm: &str) -> bool {
    if let Some(installed) = meta["zero_rename_by_realm"][realm].as_bool() {
        return installed;
    }
    if meta["realm"] == realm {
        if meta["preset"] == "CnZeroRenameV3" { return true; }
        if let Some(installed) = meta["zero_rename"].as_bool() { return installed; }
        if meta["preset"] == "StandardFull" { return false; }
    }
    realm == "cn"
}

fn receipt_by_realm(meta: &Value, realm: &str, receipt: Value) -> Value {
    let mut records = meta["icon_receipts_by_realm"].as_object().cloned().unwrap_or_default();
    records.insert(realm.to_owned(), receipt);
    Value::Object(records)
}

const RECEIPT_WARNING: &str = " 已写入，但极速刷价记录保存失败，请检查配置目录权限后重新安装方案。";

fn qol_targets(q: &QolPackConfig) -> Vec<&'static str> {
    [
        (q.enable_mappins_campaign_rewards, "mappins"),
        (q.enable_vaal_temple_rooms_medallions, "incursion2rooms"),
        (q.enable_vaal_temple_rooms_medallions, "incursion2medallions"),
        (q.enable_chaos_trial_ultimatum, "ultimatummodifiers"),
        (q.enable_high_value_chests, "chests"),
        (q.enable_sekhema_seven_blessings, "clientstrings2"),
        (q.enable_endgame_good_maps, "worldareas"),
        (q.enable_sailing_20_islands, "endgamemaps"),
        (q.enable_npc_tags_and_talk, "npcs"),
        (q.enable_npc_tags_and_talk, "npctalk"),
        (q.enable_short_commands_and_extras, "commands"),
        (q.enable_short_commands_and_extras, "blightcraftingitems"),
        (q.enable_short_commands_and_extras, "archnemesismods"),
    ].into_iter().filter_map(|(enabled, name)| enabled.then_some(name)).collect()
}

/// Detects the most plausible Name string column in a `.datc64` table (defaulting to `default_col`).
fn detect_dat_name_col(tbl: &Datc64Table, default_col: usize) -> usize {
    if tbl.row_count == 0 || tbl.row_len < 8 {
        return default_col;
    }
    let sample_n = tbl.row_count.min(120);
    let score_col = |off: usize| -> usize {
        if off + 8 > tbl.row_len {
            return 0;
        }
        let mut hits = 0usize;
        for r in 0..sample_n {
            if let Some(s) = tbl.read_string(r, off) {
                if !s.is_empty() && s.len() <= 96 && !s.starts_with("Metadata/") {
                    hits += 1;
                }
            }
        }
        hits
    };
    if score_col(default_col) >= (sample_n / 6).max(3) {
        return default_col;
    }
    let mut best_off = default_col;
    let mut best_score = 0usize;
    let mut off = 8usize;
    while off + 8 <= tbl.row_len.min(128) {
        let sc = score_col(off);
        if sc > best_score {
            best_score = sc;
            best_off = off;
        }
        off += 8;
    }
    best_off
}

/// Builds EN/ZH lowercase item name -> Exalted price map + raw values vector from effective market snapshot.
fn build_price_lookup_from_snapshot(
    items: &[Value],
    d2e: f64,
    d2c: f64,
) -> (HashMap<String, f64>, Vec<f64>) {
    let mut map: HashMap<String, f64> = HashMap::new();
    let mut vals: Vec<f64> = Vec::new();
    let mut suppressed = HashSet::new();
    let mut hidden_aliases = HashSet::new();
    for it in items {
        if it.get("suppressed").and_then(|v| v.as_bool()).unwrap_or(false) {
            for name in ["name_en", "name_cn"].iter().filter_map(|&k| it[k].as_str()) {
                suppressed.insert(name.trim().to_ascii_lowercase());
            }
            for alias in it["aliases"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                hidden_aliases.insert(alias.trim().to_ascii_lowercase());
            }
            continue;
        }
        let ex = it.get("exalted").and_then(|v| v.as_f64()).unwrap_or(0.0);
        if ex <= 0.0 || !ex.is_finite() {
            continue;
        }
        vals.push(ex);
        for key_field in ["name_en", "name_cn"] {
            if let Some(nm) = it.get(key_field).and_then(|v| v.as_str()) {
                let low = nm.trim().to_ascii_lowercase();
                if !low.is_empty() {
                    if it["price_source"] == "custom_item" {
                        map.insert(low, ex);
                    } else {
                        map.entry(low).or_insert(ex);
                    }
                }
            }
        }
    }
    // Aliases may fill a missing lookup, never override a primary name.
    suppressed.extend(hidden_aliases.into_iter().filter(|name| !map.contains_key(name)));
    for it in items {
        let Some(ex) = it["exalted"].as_f64().filter(|n| *n > 0.0) else { continue };
        if it["suppressed"] == true { continue; }
        for alias in it["aliases"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if !alias.trim().is_empty() {
                map.entry(alias.trim().to_ascii_lowercase()).or_insert(ex);
            }
        }
    }
    if d2e > 0.0 && d2e.is_finite() {
        for group in [["divine orb", "神圣石", "神聖石"].as_slice(), &["chaos orb", "混沌石"]] {
            if group.iter().any(|name| suppressed.contains(*name)) {
                suppressed.extend(group.iter().map(|s| s.to_string()));
            }
        }
        for name in ["divine orb", "神圣石", "神聖石"] {
            map.entry(name.into()).or_insert(d2e);
        }
        if d2c > 0.0 && d2c.is_finite() {
            let c2e = d2e / d2c;
            map.entry("chaos orb".into()).or_insert(c2e);
            map.entry("混沌石".into()).or_insert(c2e);
        }
    }
    map.retain(|k, _| !suppressed.contains(k));
    (map, vals)
}

fn parse_price_currency_config_from(new: &Value, saved: &Value, opts: &Value, cfg_ppo: &Value, base: PriceCurrencyConfig) -> PriceCurrencyConfig {
    let mut c = base;
    let get_v = |k: &str| new.get(k).or_else(|| opts.get(k))
        .or_else(|| saved.get(k)).or_else(|| cfg_ppo.get(k));
    if let Some(v) = get_v("enable_d").and_then(|v| v.as_bool()) {
        c.enable_d = v;
    }
    if let Some(v) = get_v("enable_c").and_then(|v| v.as_bool()) {
        c.enable_c = v;
    }
    if let Some(v) = get_v("enable_e").and_then(|v| v.as_bool()) {
        c.enable_e = v;
    }
    if let Some(v) = get_v("d_min_d").and_then(|v| v.as_f64()) {
        if v > 0.0 && v.is_finite() {
            c.d_min_d = v;
        }
    }
    if let Some(v) = get_v("c_min_c").and_then(|v| v.as_f64()) {
        if v > 0.0 && v.is_finite() {
            c.c_min_c = v;
        }
    }
    if let Some(v) = get_v("label_d").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        c.label_d = v.trim().to_string();
    }
    if let Some(v) = get_v("label_c").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        c.label_c = v.trim().to_string();
    }
    if let Some(v) = get_v("label_e").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        c.label_e = v.trim().to_string();
    }
    if let Some(v) = get_v("divine_show_in").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        c.divine_show_in = v.trim().to_string();
    }
    if let Some(v) = get_v("marker").and_then(Value::as_str) {
        c.marker = match v {
            "star" | "diamond" | "tier" => v.to_string(),
            "" => String::new(),
            _ => c.marker,
        };
    }
    if let Some(v) = new.get("style").or_else(|| opts.get("price_tag_style"))
        .or_else(|| opts.get("style")).or_else(|| saved.get("style"))
        .or_else(|| cfg_ppo.get("price_tag_style")).or_else(|| cfg_ppo.get("style"))
        .and_then(|v| v.as_str())
        .filter(|s| !s.trim().is_empty())
    {
        c.style = v.trim().to_string();
    }
    if let Some(v) = get_v("min_exalted").and_then(|v| v.as_f64()) {
        if v >= 0.0 && v.is_finite() {
            c.min_exalted = v;
        }
    }
    c
}

fn parse_price_currency_config(opts: &Value, cfg_ppo: &Value) -> PriceCurrencyConfig {
    let nested = |v: &Value| v.get("price_currency_config").or_else(|| v.get("price_currency_cfg")).cloned();
    let new = nested(opts).unwrap_or(Value::Null);
    let saved = nested(cfg_ppo).unwrap_or(Value::Null);
    parse_price_currency_config_from(&new, &saved, opts, cfg_ppo, PriceCurrencyConfig::default())
}

fn parse_unique_price_settings(
    opts: &Value,
    saved: &Value,
    base_cfg: &PriceCurrencyConfig,
    base_hide_1c: bool,
    base_thresholds: &PriceColorThresholds,
) -> (bool, PriceCurrencyConfig, bool, PriceColorThresholds) {
    let custom = opts
        .get("unique_price_custom")
        .or_else(|| saved.get("unique_price_custom"))
        .and_then(Value::as_bool)
        .unwrap_or(false);
    if !custom {
        return (false, base_cfg.clone(), base_hide_1c, base_thresholds.clone());
    }
    let u_new = opts
        .get("unique_price_currency_config")
        .cloned()
        .unwrap_or(Value::Null);
    let u_saved = saved
        .get("unique_price_currency_config")
        .cloned()
        .unwrap_or(Value::Null);
    let u_cfg = parse_price_currency_config_from(
        &u_new,
        &u_saved,
        &Value::Null,
        &Value::Null,
        base_cfg.clone(),
    );
    let u_hide_1c = opts
        .get("unique_hide_1c")
        .or_else(|| u_new.get("hide_1c"))
        .or_else(|| saved.get("unique_hide_1c"))
        .or_else(|| u_saved.get("hide_1c"))
        .and_then(Value::as_bool)
        .unwrap_or(base_hide_1c);
    let mut u_th = base_thresholds.clone();
    if let Some(color_raw) = opts
        .get("unique_price_color")
        .or_else(|| u_new.get("price_color"))
        .or_else(|| saved.get("unique_price_color"))
        .or_else(|| u_saved.get("price_color"))
        .and_then(Value::as_str)
    {
        let s = color_raw.trim();
        if s.eq_ignore_ascii_case("plain") {
            u_th.plain_text = true;
        } else if s.starts_with('#') && s.len() == 7 && s[1..].bytes().all(|b| b.is_ascii_hexdigit()) {
            u_th.plain_text = false;
            let upper = s.to_ascii_uppercase();
            for v in u_th.palette.values_mut() {
                *v = upper.clone();
            }
        }
    }
    (true, u_cfg, u_hide_1c, u_th)
}

struct PatchPrices {
    price_map: HashMap<String, f64>,
    thresholds: PriceColorThresholds,
    currency_cfg: PriceCurrencyConfig,
    hide_1c: bool,
    unique_price_custom: bool,
    unique_thresholds: PriceColorThresholds,
    unique_currency_cfg: PriceCurrencyConfig,
    unique_hide_1c: bool,
}

// All four consumers (names, unique words, icons, quick refresh) use the
// same realm snapshot, effective currency and display filters.
fn patch_prices(market: &crate::market_client::MarketUpdatedPayload, opts: &Value, saved: &Value) -> PatchPrices {
    let fresh = |it: &&Value| it["price_source"] == "custom_item" || it["suppressed"] == true
        || (!market.stale && it["stale"] != true && it["estimated"] != true);
    let rows: Vec<_> = market.items.iter().filter(fresh).cloned().collect();
    let (price_map, values) = build_price_lookup_from_snapshot(&rows,
        if market.stale && !market.is_custom_rate { 0. } else { market.d2e }, market.d2c);
    let palette: Option<BTreeMap<String, String>> = opts.get("price_palette")
        .or_else(|| saved.get("price_palette"))
        .and_then(|v| serde_json::from_value(v.clone()).ok());
    let mut thresholds = compute_price_color_thresholds(&values, market.d2e, market.d2c, palette.as_ref());
    thresholds.plain_text = opts.get("price_colors").or_else(|| saved.get("price_colors")) == Some(&Value::Bool(false));
    let currency_cfg = parse_price_currency_config(opts, saved);
    let hide_1c = opts.get("hide_1c").or_else(|| saved.get("hide_1c")).and_then(Value::as_bool).unwrap_or(false);
    let (unique_price_custom, unique_currency_cfg, unique_hide_1c, unique_thresholds) =
        parse_unique_price_settings(opts, saved, &currency_cfg, hide_1c, &thresholds);
    PatchPrices {
        price_map,
        thresholds,
        currency_cfg,
        hide_1c,
        unique_price_custom,
        unique_thresholds,
        unique_currency_cfg,
        unique_hide_1c,
    }
}

fn filter_note(cfg: &PriceCurrencyConfig, hide_1c: bool) -> String {
    let mut note = String::new();
    if cfg.min_exalted > 0.0 {
        note.push_str(&format!(" 已过滤低于 {}E 的物品，可用「全量」模板取消门槛。", cfg.min_exalted));
    }
    if hide_1c { note.push_str(" 已隐藏标价为 1C 的物品。"); }
    note
}

fn unique_filter_note(custom: bool, ucfg: &PriceCurrencyConfig, uhide_1c: bool) -> String {
    if !custom {
        return String::new();
    }
    let mut parts = Vec::new();
    if ucfg.min_exalted > 0.0 {
        parts.push(format!("门槛 ≥{}E", ucfg.min_exalted));
    }
    if uhide_1c {
        parts.push("隐藏 1C".into());
    }
    if parts.is_empty() {
        " 传奇物品已启用独立标价格式。".into()
    } else {
        format!(" 传奇物品独立标价（{}）。", parts.join(" · "))
    }
}

fn parse_custom_affix_rules(opts: &Value, cfg_ppo: &Value) -> Vec<CustomAffixCsdRule> {
    let raw = opts
        .get("custom_affix_rules")
        .or_else(|| cfg_ppo.get("custom_affix_rules"));
    let Some(arr) = raw.and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    arr.iter()
        .filter_map(|item| {
            if item.get("enabled").and_then(Value::as_bool) == Some(false) {
                return None;
            }
            let stat_id = item
                .get("stat_id")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .to_string();
            let keyword = item
                .get("keyword")
                .or_else(|| item.get("text"))
                .or_else(|| item.get("mod_family"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .to_string();
            if stat_id.is_empty() && keyword.is_empty() {
                return None;
            }
            let color_hex = item
                .get("color_hex")
                .or_else(|| item.get("color_id"))
                .and_then(|v| v.as_str())
                .unwrap_or("#E6B86A")
                .trim()
                .to_string();
            let badge = item
                .get("badge")
                .and_then(|v| v.as_str())
                .unwrap_or("★高价值·")
                .trim()
                .to_string();
            Some(CustomAffixCsdRule {
                stat_id,
                keyword,
                color_hex,
                badge,
                min_val: item.get("min_val").and_then(Value::as_f64).filter(|v| v.is_finite() && *v > 0.0),
            })
        })
        .collect()
}

fn configure_csd(csd: &mut CsdPatchConfig, opts: &Value, saved: &Value) {
    let preset_gear = csd.enable_gear_t1_t3;
    let nested = opts.get("csd_config").or_else(|| saved.get("csd_config"));
    if let Some(c) = nested.and_then(|v| serde_json::from_value(v.clone()).ok()) {
        *csd = c;
    }
    let setting = |key: &str| opts.get(key).or_else(|| saved.get(key));
    if let Some(mode) = setting("csd_mode").and_then(Value::as_str) {
        csd.mode = match mode {
            "color_and_tag" => CsdColorMode::ColorAndTag,
            "line_only" => CsdColorMode::LineOnly,
            _ => CsdColorMode::ValueOnly,
        };
    }
    if let Some(palette) = setting("csd_palette").and_then(Value::as_str) {
        csd.palette = palette.to_string();
    }
    if let Some(scheme) = setting("gear_color_scheme")
        .or_else(|| nested.and_then(|v| v.get("gear_color_scheme")))
        .and_then(Value::as_str)
    {
        csd.gear_color_scheme = match scheme {
            "category" => GearColorScheme::Category,
            _ => GearColorScheme::Tier,
        };
    }
    // The legacy key is merged into old profiles on load. It must not
    // override an explicit opt-out, including a nested workshop setting.
    let gear_switch = |v: &Value| {
        v.get("include_gear_t1_t3").and_then(Value::as_bool)
            .or_else(|| v.get("enable_gear_t1_t3").and_then(Value::as_bool))
            .or_else(|| v.get("csd_config")?.get("enable_gear_t1_t3")?.as_bool())
    };
    csd.enable_gear_t1_t3 = gear_switch(opts)
        .or_else(|| gear_switch(saved))
        .or_else(|| setting("include_affix_tiers").and_then(Value::as_bool))
        .unwrap_or(preset_gear);
    // Old profiles had one all-or-nothing hazard switch. New profiles can
    // select each family independently without enabling the other families.
    let legacy = setting("include_map_hazards").and_then(Value::as_bool);
    let switch = |key: &str, default: bool| {
        setting(key).and_then(Value::as_bool)
            .or_else(|| nested.and_then(|v| v.get(key)).and_then(Value::as_bool))
            .or(legacy).unwrap_or(default)
    };
    csd.enable_map_hazards = switch("enable_map_hazards", csd.enable_map_hazards);
    csd.enable_negative_red_alerts = switch("enable_negative_red_alerts", csd.enable_negative_red_alerts);
    csd.enable_foretold_bounty_alerts = switch("enable_foretold_bounty_alerts", csd.enable_foretold_bounty_alerts);
    csd.enable_reward_alerts = switch("enable_reward_alerts", csd.enable_reward_alerts);
    csd.enable_sanctum_expedition_chest_monster = switch("enable_sanctum_expedition_chest_monster",
        csd.enable_sanctum_expedition_chest_monster);
    if setting("custom_affix_rules").is_some() {
        csd.custom_affix_rules = parse_custom_affix_rules(opts, saved);
    } else {
        // Also strip disabled entries if inherited from nested csd_config
        if let Some(nested_rules) = nested.and_then(|v| v.get("custom_affix_rules")).and_then(Value::as_array) {
            let filtered = parse_custom_affix_rules(&json!({"custom_affix_rules": nested_rules}), &Value::Null);
            csd.custom_affix_rules = filtered;
        }
    }
    let custom_rules_enabled = opts
        .get("enable_custom_affix_rules")
        .and_then(Value::as_bool)
        .or_else(|| saved.get("enable_custom_affix_rules").and_then(Value::as_bool))
        .or_else(|| nested.and_then(|v| v.get("enable_custom_affix_rules")).and_then(Value::as_bool))
        .unwrap_or(true);
    if !custom_rules_enabled {
        csd.custom_affix_rules.clear();
    }
}

/// Parse per-kind references, keeping non-monetary grades separate from prices.
/// The live matrix is keyed by tablet kind first. Magic and rare medians
/// are independent; never fill the missing side with a derived amount.
fn parse_tablet_prices_map(val: &Value) -> HashMap<String, HashMap<String, TabletLabel>> {
    let mut out: HashMap<String, HashMap<String, TabletLabel>> = HashMap::new();
    let canonical_tablets = poe2lab_engines::patch_engine::TABLET_META_SPECS.map(|(_, key, _)| key);
    let canonical = |name: &str| {
        let trimmed = name.trim().strip_suffix(" Tablet").unwrap_or(name.trim());
        canonical_tablets.iter().find(|k| k.eq_ignore_ascii_case(trimmed)).copied()
    };
    for (name, bucket) in val["affix_prices"].as_object().into_iter().flatten() {
        let Some(kind) = canonical(name) else { continue };
        for (sid, row) in bucket.as_object().into_iter().flatten() {
            if sid.trim().is_empty() || row["stat_id"].as_str().is_some_and(|s| s != sid)
                || row["tablet_kind"].as_str().is_some_and(|s| canonical(s) != Some(kind)) {
                continue;
            }
            let side = |price: &str, count: &str| row[price].as_f64().filter(|n| n.is_finite() && *n > 0.0
                && row[count].as_u64().unwrap_or_default() > 0);
            let magic = side("magic_ex", "magic_count");
            let rare = side("rare_ex", "rare_count");
            let label = if matches!(row["source"].as_str(), Some("trade2_live" | "trade2_partial"))
                && row["stale"] != true && row["estimated"] != true && (magic.is_some() || rare.is_some())
            {
                TabletLabel::Range { magic, rare, low_sample: row["low_sample"] == true
                    || (magic.is_some() && row["magic_count"].as_u64().unwrap_or_default() < 5)
                    || (rare.is_some() && row["rare_count"].as_u64().unwrap_or_default() < 5) }
            } else {
                match row["tier"].as_str() {
                    Some("T0") => TabletLabel::Priority(0),
                    Some("T1") => TabletLabel::Priority(1),
                    Some("T2") => TabletLabel::Priority(2),
                    _ => continue,
                }
            };
            out.entry(kind.into()).or_default().insert(sid.clone(), label);
        }
    }
    out
}

fn metadata_price_key(id: &str) -> Option<String> {
    if let Some(raw) = id.strip_prefix("Metadata/Items/Maps/MapKeyTier") {
        let tier = raw.parse::<u8>().ok()?;
        return (1..=16).contains(&tier).then(|| format!("waystone (tier {tier})"));
    }
    TABLET_META_SPECS.iter().find(|(meta, _, _)| id == *meta)
        .map(|(_, _, key)| format!("{key} tablet"))
}

fn patch_base_item_types_prices(
    raw_loc: &[u8],
    raw_en_ref: Option<&[u8]>,
    price_map: &HashMap<String, f64>,
    thresholds: &PriceColorThresholds,
    currency_cfg: &PriceCurrencyConfig,
    hide_1c: bool,
    cn_zero_rename_v3: bool,
) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw_loc)?;
    // Never guess a write offset in this table: adjacent fields include the
    // item identifier and the tablet inheritance pointer.
    if cn_zero_rename_v3 {
        return Ok((raw_loc.to_vec(), 0));
    }
    if tbl.row_len < 48 { return Err("物品底材表结构不匹配，请检查客户端版本。".into()); }
    let name_col = 32;
    let en_tbl = raw_en_ref
        .and_then(|b| Datc64Table::parse(b).ok())
        .filter(|t| t.row_count == tbl.row_count && t.row_len >= 48);

    let mut priced_count = 0usize;
    for r in 0..tbl.row_count {
        let Some(orig_name) = tbl.read_string(r, name_col) else {
            continue;
        };
        if orig_name.is_empty() || orig_name.len() > 256 || orig_name.starts_with("Metadata/") {
            continue;
        }
        let clean_name = strip_price_tags_surgically(&orig_name);
        let en_name = en_tbl
            .as_ref()
            .and_then(|et| et.read_string(r, name_col))
            .map(|s| strip_price_tags_surgically(&s))
            .unwrap_or_default();

        // These 24 bases have a stable ID even with a translated/decorated
        // name. Never fall back from a hidden tier to another tier's label.
        let key = tbl.read_string(r, 0).as_deref().and_then(metadata_price_key);
        let ex_opt = match key {
            Some(key) => price_map.get(&key),
            None => price_map.get(&en_name.trim().to_ascii_lowercase())
                .or_else(|| price_map.get(&clean_name.trim().to_ascii_lowercase())),
        }.copied();

        let new_name = match ex_opt {
            Some(ex) if ex > 0.0 => format_item_price_name_v2(
                &clean_name,
                if en_name.is_empty() {
                    None
                } else {
                    Some(en_name.as_str())
                },
                ex,
                thresholds,
                currency_cfg,
                hide_1c,
                cn_zero_rename_v3,
            ),
            _ => clean_name,
        };

        if new_name != orig_name && tbl.write_string(r, name_col, &new_name) {
            priced_count += 1;
        }
    }
    Ok((tbl.to_bytes(), priced_count))
}

// Only the reviewed realm, league and exact price matrix may be written. The
// scheduler can refresh either realm while the confirmation dialog is open.
fn price_plan(
    market: &crate::market_client::MarketUpdatedPayload,
    tablets: &Value,
    realm: &str,
    active_league: &str,
    with_tablets: bool,
    summary: &mut String,
) -> Result<Value, String> {
    if market.realm != realm || !market.available || !market.d2e.is_finite() || !market.d2c.is_finite()
        || market.d2e <= 0.0 || market.d2c <= 0.0
    {
        return Err("当前区服缺少有效行情或汇率，已停止标价。请先刷新当前区服行情。".into());
    }
    if !market.league.eq_ignore_ascii_case(active_league) {
        return Err("当前赛季与行情赛季不一致，已停止标价。请核对赛季设置。".into());
    }
    let source = match (market.source.as_str(), market.source_mode.as_str()) {
        ("cn_live_api", _) => "国服行情接口（上游域名待核实）",
        ("poecurrency.top", "public") => "poecurrency.top 公开汇总（非校验接口）",
        ("poecurrency.top", "validated") => "poecurrency.top 校验行情",
        (s, _) => s,
    };
    let time = if market.updated_at.is_empty() { "时间未知" } else { &market.updated_at };
    summary.push_str(&format!("\n行情：{source} · {} · {time}。", market.league));
    if market.stale {
        summary.push_str("行情已过期，不使用失效的整件报价。");
    } else if market.cached_item_count > 0 {
        summary.push_str(&format!("已排除 {} 项标记为过期的行情。", market.cached_item_count));
    }
    if market.is_custom_rate { summary.push_str("当前使用自定义汇率。"); }
    if with_tablets {
        if tablets["realm"] != realm || tablets["league"] != market.league {
            return Err("碑牌行情与本服赛季不匹配。请刷新后重试。".into());
        }
        let labels = parse_tablet_prices_map(tablets);
        let count: usize = labels.values().map(HashMap::len).sum();
        if count == 0 {
            return Err("本区服未收到匹配的碑牌估价，已停止写入。请刷新行情或关闭独立碑牌功能。".into());
        }
        let priorities = labels.values().flat_map(|m| m.values())
            .filter(|v| matches!(v, TabletLabel::Priority(_))).count();
        if priorities > 0 {
            summary.push_str(&format!("\n{priorities} 项碑牌词缀缺少本服有效样本，只标注 T0–T2 收益档位。"));
        }
        if priorities < count {
            summary.push_str(&format!("\n收到 {} 项碑牌词缀参考价，魔法~稀有分别取样本中位数，单侧仅标该侧，* 表示样本不足 5。", count - priorities));
        }
        if tablets["stale"] == true && !market.stale { summary.push_str("碑牌估价来自旧缓存。"); }
    }
    Ok(json!([market.realm, market.source, market.league, market.updated_at, market.stale, market.d2e, market.d2c,
        market.items, with_tablets.then_some(tablets)]))
}

#[tauri::command]
pub async fn patch_apply_bundle(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    preset: Option<String>,
    options: Option<Value>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let cfg_snap = state.cfg.get();
    let dir_realm = validate_patch_target(&resolved_dir, &cfg_snap.realm)?.realm;
    let (market_snap, tablet_prices_json) = state.market.patch_snapshot(&dir_realm);
    let opts = options.unwrap_or_else(|| json!({}));
    let preset_enum = parse_preset_bundle(preset.as_deref());
    let app_bg = app.clone();
    let cfg_store = state.cfg.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先完全关闭游戏后再安装客户端补丁！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        let _guard = patch_lock()?;
        let cls = validate_patch_target(&resolved_dir, &cfg_snap.realm)?;
        let realm = cls.realm.clone();
        let mut bundle_cfg: PatchBundleConfig = get_patch_preset_config(preset_enum);
        let mut opts = opts;
        let token = opts.as_object_mut().and_then(|o| o.remove("plan_token"));
        // Some callers pass only the changed options. Keep the saved selection,
        // including an explicit empty list, when no icon settings were supplied.
        if let Some(options) = opts.as_object_mut() {
            for (key, value) in cfg_snap.price_patch_options.as_object().into_iter().flatten() {
                if key.starts_with("icon_") || matches!(key.as_str(), "include_waystones" | "include_tablets") {
                    options.entry(key).or_insert_with(|| value.clone());
                }
            }
        } else {
            return Err("补丁选项格式错误，请重新选择方案。".into());
        }
        // Apply caller JSON overrides onto PatchBundleConfig (supports both canonical & frontend UI keys)
        if let Some(v) = opts
            .get("apply_zh_translation")
            .or_else(|| opts.get("include_global_zh"))
            .and_then(|v| v.as_bool())
        {
            bundle_cfg.apply_zh_translation = v;
        }
        if let Some(v) = opts.get("apply_price_labels")
            .or_else(|| (preset_enum == PatchPresetBundle::Custom).then(|| &opts["custom_apply_price_labels"]))
            .and_then(|v| v.as_bool()) {
            bundle_cfg.apply_price_labels = v;
        }
        if let Some(v) = opts.get("cn_zero_rename_v3").and_then(|v| v.as_bool()) {
            bundle_cfg.cn_zero_rename_v3 = v;
        }
        if let Some(v) = opts
            .get("apply_tablet_isolation")
            .or_else(|| opts.get("tablet_isolated_mode"))
            .and_then(|v| v.as_bool())
        {
            bundle_cfg.apply_tablet_isolation = v;
        }
        if let Some(v) = opts
            .get("apply_icon_overhaul")
            .or_else(|| opts.get("include_icon_overhaul"))
            .or_else(|| cfg_snap.price_patch_options.get("apply_icon_overhaul"))
            .or_else(|| cfg_snap.price_patch_options.get("include_icon_overhaul"))
            .and_then(|v| v.as_bool())
        {
            bundle_cfg.apply_icon_overhaul = v;
        }
        if let Some(qol_val) = opts.get("qol_config").or_else(|| opts.get("qol_pack")) {
            if let Ok(q) = serde_json::from_value::<QolPackConfig>(qol_val.clone()) {
                bundle_cfg.qol_config = q;
            }
        }
        configure_csd(&mut bundle_cfg.csd_config, &opts, &cfg_snap.price_patch_options);
        let include_uniques = opts
            .get("include_uniques")
            .or_else(|| cfg_snap.price_patch_options.get("include_uniques"))
            .and_then(|v| v.as_bool())
            .unwrap_or(true);
        let unique_price_standalone = opts
            .get("unique_price_standalone")
            .or_else(|| cfg_snap.price_patch_options.get("unique_price_standalone"))
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let include_alt_colors = opts
            .get("include_alt_colors")
            .or_else(|| cfg_snap.price_patch_options.get("include_alt_colors"))
            .and_then(|v| v.as_bool())
            .unwrap_or(true);
        let include_minimap_boost = opts
            .get("include_minimap_boost")
            .or_else(|| cfg_snap.price_patch_options.get("include_minimap_boost"))
            .and_then(|v| v.as_bool())
            .unwrap_or(true);

        enforce_preset(&mut bundle_cfg, preset_enum, &realm)?;
        let apply_functional_patch = if preset_enum == PatchPresetBundle::ZhOnly {
            false
        } else {
            opts.get("apply_functional_patch")
                .and_then(|v| v.as_bool())
                .unwrap_or(true)
        };
        if !apply_functional_patch {
            bundle_cfg.apply_price_labels = false;
            bundle_cfg.apply_tablet_isolation = false;
            bundle_cfg.apply_icon_overhaul = false;
            bundle_cfg.qol_config = QolPackConfig {
                enable_mappins_campaign_rewards: false,
                enable_vaal_temple_rooms_medallions: false,
                enable_chaos_trial_ultimatum: false,
                enable_high_value_chests: false,
                enable_sekhema_seven_blessings: false,
                enable_endgame_good_maps: false,
                enable_sailing_20_islands: false,
                enable_npc_tags_and_talk: false,
                enable_short_commands_and_extras: false,
            };
            bundle_cfg.csd_config = CsdPatchConfig {
                enable_gear_t1_t3: false,
                enable_negative_red_alerts: false,
                enable_foretold_bounty_alerts: false,
                enable_map_hazards: false,
                enable_sanctum_expedition_chest_monster: false,
                enable_reward_alerts: false,
                custom_affix_rules: Vec::new(),
                ..bundle_cfg.csd_config
            };
        }
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);

        // Step 2: Determine required vanilla files to extract for Price / Tablet / QOL / CSD / Icons
        // ------------------------------------------------------------------
        let lang_sub = if realm == "cn" {
            "simplified chinese"
        } else {
            "traditional chinese"
        };

        let custom_font_cfg = opts.get("custom_font").cloned().unwrap_or_else(|| {
            serde_json::to_value(&cfg_snap.custom_font).unwrap_or_else(|_| json!({}))
        });
        let font_note = fonts::notice(&custom_font_cfg);
        let font_scale_enabled = opts
            .get("enable_font_scale")
            .or_else(|| cfg_snap.price_patch_options.get("enable_font_scale"))
            .and_then(Value::as_bool)
            .or_else(|| custom_font_cfg.get("scale_enabled").and_then(Value::as_bool))
            .unwrap_or(true);
        let font_scale_cfg = if apply_functional_patch
            && preset_enum != PatchPresetBundle::ZhOnly
            && font_scale_enabled
        {
            fonts::scale_config(&custom_font_cfg)
        } else {
            None
        };
        let ui_scale_probe_paths: Vec<&'static str> = if font_scale_cfg.is_some() {
            if realm == "cn" {
                vec![fonts::UISETTINGS_CN]
            } else {
                vec![fonts::UISETTINGS_TC, fonts::UISETTINGS_BASE]
            }
        } else {
            Vec::new()
        };

        let qol = &bundle_cfg.qol_config;
        let qol_tables = qol_targets(qol);
        let csd = &bundle_cfg.csd_config;
        let any_csd = apply_functional_patch && affix_install::enabled(csd);
        let alt_enabled = apply_functional_patch && include_alt_colors && preset_enum != PatchPresetBundle::ZhOnly;
        let minimap_enabled = apply_functional_patch && include_minimap_boost && preset_enum != PatchPresetBundle::ZhOnly;

        let mut req_vpaths: Vec<String> = Vec::new();
        let loc_baseitems_vp = format!("data/balance/{lang_sub}/baseitemtypes.datc64");
        let en_baseitems_vp = "data/balance/baseitemtypes.datc64".to_string();
        let loc_words_vp = format!("data/balance/{lang_sub}/words.datc64");
        let en_words_vp = "data/balance/words.datc64".to_string();
        let en_worldareas_vp = "data/balance/worldareas.datc64".to_string();
        let loc_endgamemaps_vp = format!("data/balance/{lang_sub}/endgamemaps.datc64");
        let loc_clientstrings_vp = format!("data/balance/{lang_sub}/clientstrings.datc64");
        let minimap_icons_vp = format!("data/balance/{lang_sub}/minimapicons.datc64");
        let minimap_fallback = "data/balance/minimapicons.datc64";

        let rename_enabled = apply_functional_patch && bundle_cfg.apply_price_labels && !bundle_cfg.cn_zero_rename_v3;
        // Unique names live in Words.datc64 (isolated from BaseItemTypes.datc64), so Custom workshop
        // or explicit standalone mode can price Uniques even when ordinary BaseItemTypes renaming is OFF!
        let unique_rename_enabled = apply_functional_patch
            && include_uniques
            && (rename_enabled || preset_enum == PatchPresetBundle::Custom || unique_price_standalone);

        if bundle_cfg.apply_price_labels || bundle_cfg.apply_tablet_isolation {
            req_vpaths.push(loc_baseitems_vp.clone());
            req_vpaths.push(en_baseitems_vp.clone());
        }
        if unique_rename_enabled {
            req_vpaths.push(loc_words_vp.clone());
            req_vpaths.push(en_words_vp.clone());
        }
        if bundle_cfg.apply_tablet_isolation {
            req_vpaths.push("data/statdescriptions/tablet_stat_descriptions.csd".to_string());
            req_vpaths.push("metadata/items/toweraugments/toweraugment.it".to_string());
        }
        if !qol_tables.is_empty() {
            for tbl_name in &qol_tables {
                req_vpaths.push(format!("data/balance/{lang_sub}/{tbl_name}.datc64"));
            }
            if qol.enable_sailing_20_islands {
                req_vpaths.push(en_worldareas_vp.clone());
            }
        }
        if alt_enabled {
            req_vpaths.push(loc_clientstrings_vp.clone());
        }
        if minimap_enabled {
            req_vpaths.push(minimap_icons_vp.clone());
            req_vpaths.push(minimap_fallback.into());
        }
        if any_csd {
            for &csd_name in CSD_FILES {
                req_vpaths.push(format!("data/statdescriptions/{csd_name}"));
            }
        }
        for &ui_vp in &ui_scale_probe_paths {
            req_vpaths.push(ui_vp.to_string());
        }
        let PatchPrices {
            price_map,
            thresholds,
            currency_cfg,
            hide_1c,
            unique_price_custom,
            unique_thresholds,
            unique_currency_cfg,
            unique_hide_1c,
        } = patch_prices(&market_snap, &opts, &cfg_snap.price_patch_options);
        let mut icons = if apply_functional_patch && bundle_cfg.apply_icon_overhaul { icons::plan(&opts)? } else { Vec::new() };
        let rune_plan = if apply_functional_patch {
            sailing_runes::Plan::new(preset_enum, &realm, &opts, &cfg_snap.price_patch_options)
        } else {
            sailing_runes::Plan::new(PatchPresetBundle::ZhOnly, &realm, &opts, &cfg_snap.price_patch_options)
        };
        req_vpaths.sort();
        req_vpaths.dedup();
        let mut planned = req_vpaths.clone();
        planned.extend(icons.iter().flat_map(icons::Target::paths));
        planned.extend(rune_plan.paths());

        // Plan first: even translation is a write and may remove a previous functional slot.
        // Only the explicitly requested, verified size-only UISettings path bypasses raw check.
        for path in &planned {
            if !ui_scale_probe_paths.iter().any(|p| p == path) {
                fonts::check_builtin_path(path)?;
            }
        }
        if planned.is_empty() && !bundle_cfg.apply_zh_translation {
            return Err(format!("请至少开启「汉化补丁」或「功能补丁」中的一项（或在工坊启用至少 1 个功能模块）。{font_note}"));
        }
        let mut zh = if bundle_cfg.apply_zh_translation {
            Some(translation::Plan::parse(&opts, &cfg_snap.price_patch_options)?)
        } else { None };
        let mut snap = PatchSnapshot::read_builtin(&client, &planned, zh.as_ref(), &realm, &opts["conflict_mode"])?;
        // Seamless auto-upgrade for legacy pre-v3.2.5 Global ZH installations that lack `zh_entries`:
        // Refresh the existing ZH slot in-place (keeping the client's exact installed mode/slot/font/keep_en!)
        // so `--from-zh-base` extraction and clean visual patch rebuilds work immediately with zero stale cache!
        let mut auto_upgraded_zh = false;
        if zh.is_none()
            && realm == "global"
            && snap.zh
            && !snap.has_zh_entries
            && !snap.external
            && !snap.layer
            && !snap.changed
            && !planned.is_empty()
        {
            let cur_zh_opts = json!({
                "global_zh_mode": if snap.zh_mode.is_empty() { "zh_cn_full" } else { snap.zh_mode.as_str() },
                "global_zh_slot": if snap.zh_slot.is_empty() { "native_zhtw" } else { snap.zh_slot.as_str() },
                "global_zh_font": if snap.zh_font.is_empty() { "cn_serif" } else { snap.zh_font.as_str() },
                "keep_en_item_names": snap.zh_keep_en_item_names,
            });
            if let Ok(upgrade_plan) = translation::Plan::parse(&cur_zh_opts, &Value::Null) {
                zh = Some(upgrade_plan);
                auto_upgraded_zh = true;
            }
        }
        let effective_apply_zh = zh.is_some();
        let ui_scale_vp: Option<&'static str> = font_scale_cfg
            .as_ref()
            .map(|_| fonts::target_uisettings_path(&realm, effective_apply_zh || snap.zh));
        if let Some(active_ui_vp) = ui_scale_vp {
            for &p in &ui_scale_probe_paths {
                if p != active_ui_vp {
                    req_vpaths.retain(|x| x != p);
                    planned.retain(|x| x != p);
                }
            }
        }
        let icon_count = icons.len();
        let conflicting_icons = icons.iter().filter(|i| i.paths().iter().any(|p| !snap.allowed(p))).count();
        let active_league = cfg_snap.active_league(Some(&realm));
        let issue = patch_guard::pricing_issue(&market_snap, &realm, &active_league, !price_map.is_empty());
        if let Some(reason) = issue {
            let mut priced: Vec<_> = req_vpaths.iter().filter(|p| {
                (unique_rename_enabled && p.ends_with("/words.datc64"))
                    || ((rename_enabled || bundle_cfg.apply_tablet_isolation) && p.ends_with("/baseitemtypes.datc64"))
                    || p.ends_with("/toweraugment.it") || p.ends_with("/tablet_stat_descriptions.csd")
            }).cloned().collect();
            if opts["icon_show_price"] != false {
                priced.extend(icons.iter().filter(|i| i.has_price_slot()).flat_map(icons::Target::paths));
            }
            snap.skip_prices(priced, reason, zh.is_some());
        } else if bundle_cfg.apply_tablet_isolation && parse_tablet_prices_map(&tablet_prices_json).is_empty() {
            let isolated = req_vpaths.iter().filter(|p| p.ends_with("/toweraugment.it")
                || p.ends_with("/tablet_stat_descriptions.csd")
                || (!rename_enabled && p.ends_with("/baseitemtypes.datc64"))).cloned();
            snap.skip_prices(isolated, "本服暂未收到碑牌词缀报价或收益档位", zh.is_some());
        }
        req_vpaths.retain(|p| snap.allowed(p));
        icons.retain(|i| i.paths().iter().all(|p| snap.allowed(p)));
        let offline_icons = icon_count - conflicting_icons - icons.len();
        // Analyse each texture and its streaming companion as a single unit
        // before computing the coverage, overwrite count or confirmation token.
        let icon_sources = if snap.blocked() {
            icons::Sources::default()
        } else {
            icons::preflight(&client, &mut icons, snap.layer)?
        };
        snap.exclude_icons(&icon_sources.excluded, zh.is_some());
        let rune_sources = if snap.blocked() {
            sailing_runes::Sources::default()
        } else {
            rune_plan.preflight(&client, snap.layer, |p| snap.allowed(p))?
        };
        // Missing optional HighQ files are not themselves a reason to block
        // a rebuild. Never lose previously installed files we cannot replace.
        if snap.installed.is_disjoint(&rune_sources.excluded) {
            snap.excluded.extend(rune_sources.excluded.iter().cloned());
        } else {
            snap.exclude_icons(&rune_sources.excluded, zh.is_some());
        }
        if !rune_sources.note.is_empty() {
            snap.skipped.push(rune_sources.note.clone());
        }
        let rune_summary = rune_sources.summary();
        planned.retain(|p| snap.allowed(p));
        let coverage = icons::attach_prices(&mut icons, opts["icon_show_price"] != false,
            &price_map, &thresholds, &currency_cfg, hide_1c);
        let rename = rename_enabled && snap.allowed(&loc_baseitems_vp);
        let unique_prices = unique_rename_enabled && snap.allowed(&loc_words_vp);
        let tablets = bundle_cfg.apply_tablet_isolation && snap.allowed(&loc_baseitems_vp)
            && snap.allowed(&en_baseitems_vp) && snap.allowed("metadata/items/toweraugments/toweraugment.it")
            && snap.allowed("data/statdescriptions/tablet_stat_descriptions.csd");
        let coverage = coverage.explain(&market_snap.items);
        let mut price_note = coverage.message();
        price_note.push_str(&icon_sources.notice());
        if conflicting_icons > 0 {
            price_note.push_str(&format!("{conflicting_icons} 组图标资源冲突，已整组跳过。"));
        }
        if offline_icons > 0 {
            price_note.push_str(&format!("{offline_icons} 组图标暂无有效行情，已保留现有图标。"));
        }
        if rename || coverage.requested > 0 { price_note.push_str(&filter_note(&currency_cfg, hide_1c)); }
        if unique_prices {
            if unique_price_custom {
                price_note.push_str(&unique_filter_note(unique_price_custom, &unique_currency_cfg, unique_hide_1c));
            } else if !rename && coverage.requested == 0 {
                price_note.push_str(&filter_note(&currency_cfg, hide_1c));
            }
        }
        let pre_tp_detected = snap.external;
        // Rebuild our owned `price_patch` slot cleanly whenever there are no third-party/imported
        // files and no skipped/excluded paths so EVERY Visual Patch Studio edit (palette, mode,
        // custom rules, sailing style, or disabling any module) takes 100% immediate effect on BOTH Global & CN!
        let merge = snap.price
            && !snap.layer
            && !snap.overwrite
            && !effective_apply_zh
            && (snap.external || !snap.excluded.is_empty());
        let resets_price = snap.price && !merge && !snap.layer;
        let resets_zh = snap.zh && effective_apply_zh;
        let mut targets = planned.clone();
        targets.retain(|p| p != &en_words_vp && p != &en_worldareas_vp
            && (p != &en_baseitems_vp || tablets)
            && (p != &loc_baseitems_vp || rename || tablets)
            && !p.ends_with("toweraugment.it") && !p.ends_with("/tablet_stat_descriptions.csd"));
        let overlaps = targets.iter().filter(|p| snap.installed.contains(*p)).count();
        let mut summary = format!("{}：", cls.launcher_label);
        if apply_functional_patch && preset_enum != PatchPresetBundle::ZhOnly {
            summary.push_str(&affix_install::selection(csd, alt_enabled));
            summary.push_str(&rune_summary);
        }
        if auto_upgraded_zh {
            summary.push_str(" 检测到旧版汉化索引，将无损同步升级汉化底座（补全 136 条遗漏词缀）后重载全部可视化功能修改。");
        }
        if snap.has_legacy_font() {
            summary.push_str(" 将从已校验的备份重建汉化，移除可能导致启动失败的旧版自选字体。");
        }
        if let (Some(cfg), Some(vp)) = (&font_scale_cfg, ui_scale_vp) {
            if snap.allowed(vp) {
                summary.push_str(&format!(
                    " 界面字号缩放：UI {}% · 悬浮窗 {}% · 四倍仓 {}% · 行距 {:.2}（纯数值安全缩放，不改字体注册）。",
                    (cfg.ui_scale * 100.0).round() as i32,
                    (cfg.tooltip_scale * 100.0).round() as i32,
                    (cfg.quad_stash_scale * 100.0).round() as i32,
                    cfg.line_spacing
                ));
            }
        }
        summary.push_str(font_note);
        if !targets.is_empty() {
            summary.push_str(&format!("有 {overlaps} 个候选文件与已装补丁重叠。"));
        }
        if !icons.is_empty() {
            let painted = icons.iter().filter(|icon| icon.painted()).count();
            summary.push_str(&format!(" 本次选中 {} 个物品图标，其中精绘底图 {painted} 个。", icons.len()));
        }
        summary.push_str(&price_note);
        if let Some(plan) = &zh {
            summary.push_str(plan.description());
            summary.push_str("国际服旧语言槽或错误语言项会先备份再迁移，其他语言保留。");
            if !planned.is_empty() {
                summary.push_str("汉化与功能包共用一次安装快照，后续失败时将尝试自动撤销。");
            }
        }
        if resets_price {
            summary.push_str(" 将重建整个功能补丁层，旧方案和已导入的本地补丁会被移除。请在安装完成后再导入需要的补丁。");
        } else if merge {
            summary.push_str(" 保留其他文件，同路径以本次生成的资源为准。");
        }
        let prices = if rename || unique_prices || coverage.requested > 0 || tablets {
            price_plan(&market_snap, &tablet_prices_json, &realm, &cfg_snap.active_league(Some(&realm)),
                tablets, &mut summary)?
        } else { Value::Null };
        let binding = json!(["builtin", preset_enum, opts, bundle_cfg, custom_font_cfg, cfg_snap.price_patch_options,
            prices, icon_sources.fingerprint, rune_sources.fingerprint]);
        let skip_count = snap.skipped.len();
        snap.skipped.extend(icon_sources.reasons.iter().cloned());
        if let Some(preview) = snap.confirm(&client, binding, token.as_ref().and_then(Value::as_str), patch_guard::Impact {
            files: targets.len(), overwrites: overlaps, replaces_slot: resets_price || resets_zh, translation: zh.is_some(), ..Default::default()
        }, &summary)? {
            return Ok(preview);
        }
        // Prepare the complete icon set before any translation or bundle write.
        let icon_files = icon_sources.render(&icons)?;
        if rune_sources.count() > 0 {
            emit_patch_progress(&app_bg, 6, "compile", "正在绘制并校验航海符文条与配方书…", "running");
        }
        let rune_files = rune_sources.render(&client)?;
        let mut icon_receipt = icons::receipt(&opts, &icons, &icon_files);
        // Refresh the installed selection, not a draft or another realm's switches.
        icon_receipt["tablet_labels"] = tablets.into();
        icon_receipt["unique_labels"] = unique_prices.into();
        let mut expected_index = snap.index.clone();
        let mut zh_result: Option<Value> = None;
        let mut pending = patch_guard::PendingTranslation { client: &client, index: None };
        let finish_translation = |result: &mut Option<Value>| -> Result<(), String> {
            if let Some(zh) = result {
                patch_guard::ensure_closed(&client)?;
                let count = sync_global_ini_language_for_slot(zh["slot"].as_str().ok_or("汉化语言槽缺失。")?)
                    .map_err(|_| "国际服语言配置迁移失败。请检查配置文件权限后重试。")?;
                zh["ini_migrated"] = count.into();
            }
            Ok(())
        };

        // ------------------------------------------------------------------
        // Step 1: Optional Global Simplified Chinese Translation
        // ------------------------------------------------------------------
        if let Some(plan) = &zh {
            patch_guard::ensure_closed(&client)?;
            validate_patch_target(&resolved_dir, "global")?;
            emit_patch_progress(&app_bg, 8, "apply_global_zh", "正在安装国际服汉化…", "running");
            let mut zh_args = plan.args(&snap.index);
            if snap.overwrite {
                zh_args.extend(["--conflict-mode".into(), "overwrite".into()]);
            }

            let res = client.run_subcommand("apply-global-zh", &zh_args, |ev| {
                let pct = 8 + ((ev.percent as u16) * 28 / 100) as u8;
                emit_patch_progress(&app_bg, pct, "apply_global_zh", "正在生成并校验汉化资源…", "running");
            })?;
            let ok = patch_guard::verified(&res);
            if ok {
                let report = res.parsed_json.as_ref().unwrap();
                pending.index = report["patched_index_sha256"].as_str().map(str::to_owned);
                if let Err(err) = plan.check_report(report, &cls.storage_mode) {
                    emit_patch_progress(&app_bg, 100, "error", &err, "error");
                    return Err(err);
                }
                expected_index = report["patched_index_sha256"].as_str().unwrap().to_owned();
                zh_result = Some(json!({"ok":true, "mode":report["mode"], "slot":report["slot"],
                    "font":report["font"], "files":report["zh_patched_count"]}));
            }
            if !ok {
                let (code, err_msg, sug) = diagnose_bundle_tool_failure(&res, "国际服汉化注入");
                emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
                return Ok(json!({
                    "ok": false,
                    "realm": realm,
                    "launcher_label": cls.launcher_label,
                    "third_party_detected": pre_tp_detected,
                    "zh_result": zh_result,
                    "error_code": code,
                    "error": err_msg,
                    "suggestion": sug,
                    "message": format!("{err_msg} {sug}")
                }));
            }
        }

        // If preset is ZhOnly with no staging mutations required, we're already done!
        if planned.is_empty() {
            finish_translation(&mut zh_result)?;
            pending.index = None;
            emit_patch_progress(&app_bg, 100, "done", "国际服汉化已完成并通过回读校验。", "done");
            return Ok(json!({
                "ok": true,
                "can_undo": true,
                "skipped": snap.skipped,
                "preset": format!("{:?}", preset_enum),
                "realm": realm,
                "zh_result": zh_result,
                "apply_result": null,
                "stats": {},
                "message": format!("国际服汉化已完成并通过回读校验。首次使用请在游戏语言设置中选择中文。{font_note}{price_note}")
            }));
        }

        let work_dir = make_temp_work_dir("patch")?;
        let extract_dir = work_dir.path().join("extract");
        let stage_dir = work_dir.path().join("stage");
        fs::create_dir_all(&stage_dir).map_err(|e| e.to_string())?;

        emit_patch_progress(
            &app_bg,
            38,
            "extract",
            &format!("正在从客户端提取 {} 个基准数据文件...", req_vpaths.len()),
            "running",
        );
        // Extract clean pristine base (or pristine ZH base on Global!) so previous functional
        // markup in `price_patch` NEVER blocks new visual edits (CSD mode/palette/custom rules/sailing style)!
        // Only read from live index when merging alongside third-party / external patches.
        let use_live = !snap.overwrite && (snap.external || snap.layer || !snap.merge_fields.is_empty());
        let use_zh_base = !use_live && (effective_apply_zh || snap.zh);
        if !req_vpaths.is_empty() {
            let ext_res = if use_zh_base {
                client.extract_from_zh_base(&extract_dir, &req_vpaths, |ev| {
                    let pct = 38 + ((ev.percent as u16) * 18 / 100) as u8;
                    emit_patch_progress(&app_bg, pct, "extract", "正在从汉化底座提取纯净数据…", "running");
                })?
            } else {
                client.extract(&extract_dir, &req_vpaths, use_live, |ev| {
                    let pct = 38 + ((ev.percent as u16) * 18 / 100) as u8;
                    emit_patch_progress(&app_bg, pct, "extract", "正在提取基准数据…", "running");
                })?
            };
            if ext_res.exit_code != 0 {
                let (code, err_msg, sug) = diagnose_bundle_tool_failure(&ext_res, "提取客户端原始数据");
                emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
                return Ok(json!({
                    "ok": false,
                    "realm": realm,
                    "launcher_label": cls.launcher_label,
                    "third_party_detected": pre_tp_detected,
                    "error_code": code,
                    "error": err_msg,
                    "suggestion": sug,
                    "message": format!("{err_msg} {sug}")
                }));
            }
        }

        let base_dir = work_dir.path().join("base");
        if !snap.merge_fields.is_empty() {
            let fields: Vec<_> = snap.merge_fields.iter().cloned().collect();
            let base_res = if snap.zh && snap.has_zh_entries {
                client.extract_from_zh_base(&base_dir, &fields, |_| {})?
            } else {
                client.extract(&base_dir, &fields, false, |_| {})?
            };
            if base_res.exit_code != 0 {
                return Err("提取原版基线失败，已停止合并。".into());
            }
        }
        let read_extracted = |vp: &str| -> Option<Vec<u8>> {
            if !snap.allowed(vp) { return None; }
            let dir = if snap.merge_fields.contains(vp) { &base_dir } else { &extract_dir };
            fs::read(dir.join(vp.replace('/', std::path::MAIN_SEPARATOR_STR))).ok()
        };
        let skipped_fields = std::cell::Cell::new(0usize);
        let skipped_files = std::cell::Cell::new(0usize);
        let write_staged = |vp: &str, bytes: &[u8]| -> Result<Option<patch_guard::MergeReport>, String> {
            if !snap.allowed(vp) { return Err("资源冲突，请重新分析补丁。".into()); }
            if !snap.merge_fields.contains(vp) {
                fonts::stage_builtin(&stage_dir, vp, bytes)?;
                return Ok(None);
            }
            let base = read_extracted(vp).ok_or("合并表缺少原版基线。")?;
            let live = fs::read(extract_dir.join(vp)).map_err(|_| "合并表缺少现有资源。")?;
            let (output, report) = patch_guard::merge_resource(vp, &base, &live, bytes)?;
            skipped_fields.set(skipped_fields.get() + report.skipped);
            if report.written == 0 {
                skipped_files.set(skipped_files.get() + 1);
            } else {
                fonts::stage_builtin(&stage_dir, vp, &output)?;
            }
            Ok(Some(report))
        };

        // ------------------------------------------------------------------
        // Step 3: Run Pure-Rust Patch Engines (Price + Uniques + Tablet + QOL + Ocean + AltColors + Minimap + CSD + DDS)
        // ------------------------------------------------------------------
        emit_patch_progress(&app_bg, 58, "compile", "正在执行纯 Rust 物价标价 / 暗金 / 8碑牌 / 装备词缀染色 / 航海20岛 / QOL 编译...", "running");

        let mut items_priced = 0usize;
        let mut uniques_priced = 0usize;
        let mut tablets_redirected = 0usize;
        let mut tablet_files_built = 0usize;
        let mut tablet_prices_matched = 0usize;
        let mut qol_rows_total = 0usize;
        let mut ocean_rumours_patched = 0usize;
        let mut ocean_note = String::new();
        let mut minimap_icons_patched = 0usize;
        let icons_stamped = icon_files.len() / 2;
        let mut staged_count = 0usize;

        // Never redirect an item to a private tablet resource when the template was missing.
        let tablet_template = tablets
            .then(|| read_extracted("data/statdescriptions/tablet_stat_descriptions.csd")).flatten()
            .filter(|raw| !raw.is_empty());

        // 3A. BaseItemTypes.datc64 (v2 equals_suffix / custom D/C/E Price labels + Tablet +40 redirection)
        if let Some(mut loc_bytes) = read_extracted(&loc_baseitems_vp) {
            let en_ref = read_extracted(&en_baseitems_vp);
            let mut touched = false;
            if rename {
                let (out_b, cnt) = patch_base_item_types_prices(
                    &loc_bytes,
                    en_ref.as_deref(),
                    &price_map,
                    &thresholds,
                    &currency_cfg,
                    hide_1c,
                    bundle_cfg.cn_zero_rename_v3,
                )?;
                loc_bytes = out_b;
                items_priced = cnt;
                touched = cnt > 0;
            }
            if tablet_template.is_some() {
                if let Ok((out_b, cnt)) = redirect_tablet_inherits_in_baseitems(&loc_bytes) {
                    loc_bytes = out_b;
                    tablets_redirected += cnt;
                    touched |= cnt > 0;
                }
                // Also redirect English baseitemtypes +40 (ZERO modification to English Name column!)
                if let Some(en_b) = en_ref {
                    if let Ok((en_redir, cnt)) = redirect_tablet_inherits_in_baseitems(&en_b) {
                        if cnt > 0 {
                            tablets_redirected += cnt;
                            write_staged(&en_baseitems_vp, &en_redir)?;
                            staged_count += 1;
                        }
                    }
                }
            }
            if touched {
                write_staged(&loc_baseitems_vp, &loc_bytes)?;
                staged_count += 1;
            }
        } else if rename || tablets {
            return Err("未读取到本服物品底材表，请检查游戏文件和语言设置。".into());
        }

        // 3A-2. Words.datc64 (Unique Item Ground Prices — supports standalone unique thresholds/format/color!)
        if unique_prices {
            let raw_words = read_extracted(&loc_words_vp).ok_or("未读取到本服暗金名称表，请检查游戏文件。")?;
            let en_words = read_extracted(&en_words_vp);
            let (out_w, cnt) = patch_words_datc64(
                &raw_words,
                en_words.as_deref(),
                &price_map,
                &unique_thresholds,
                &unique_currency_cfg,
                unique_hide_1c,
                false,
            )?;
            if cnt > 0 {
                write_staged(&loc_words_vp, &out_w)?;
                uniques_priced = cnt;
                staged_count += 1;
            }
        }

        // 3B. 8-Tablet Independent .it (cloned from vanilla PoE2 1.0 version 3 toweraugment.it) + Private .csd
        if tablets_redirected > 0 || (merge && snap.tablets) {
            if let Some(orig_tab_csd) = tablet_template {
                let orig_tab_it = read_extracted("metadata/items/toweraugments/toweraugment.it");
                let per_tab = parse_tablet_prices_map(&tablet_prices_json);
                let (tab_files, matched) = build_priced_tablet_resources(
                    &orig_tab_csd,
                    orig_tab_it.as_deref(),
                    &per_tab,
                    &thresholds,
                );
                tablet_prices_matched = matched;
                if matched == 0 {
                    return Err("碑牌描述与本区服的估价没有匹配项，已停止写入功能补丁。请核对版本或关闭独立碑牌。".into());
                }
                for (vp, bytes) in tab_files {
                    write_staged(&vp, &bytes)?;
                    tablet_files_built += 1;
                    staged_count += 1;
                }
            }
        }

        // 3C. QOL 9-Pack .datc64 + Exact 20 Ocean Rumors (EndgameMaps col 25 off=227)
        if !qol_tables.is_empty() {
            for tbl_name in qol_tables.into_iter().filter(|&name| name != "endgamemaps") {
                let vp = format!("data/balance/{lang_sub}/{tbl_name}.datc64");
                if let Some(raw) = read_extracted(&vp) {
                    if let Ok(parsed) = Datc64Table::parse(&raw) {
                        let text_col = detect_dat_name_col(&parsed, 8);
                        if let Ok((out_b, res)) =
                            apply_qol_datc64_patch(tbl_name, &raw, 0, text_col, qol)
                        {
                            if res.rows_patched > 0 {
                                write_staged(&vp, &out_b)?;
                                qol_rows_total += res.rows_patched;
                                staged_count += 1;
                            }
                        }
                    }
                }
            }
            // Exact v2 Sailing 20 Ocean Rumor clues -> Expedition dig-site direct reveal!
            if qol.enable_sailing_20_islands {
                if let (Some(em_raw), Some(wa_en_raw)) = (
                    read_extracted(&loc_endgamemaps_vp),
                    read_extracted(&en_worldareas_vp),
                ) {
                    let style = opts.get("sailing_style").or_else(|| cfg_snap.price_patch_options.get("sailing_style"))
                        .and_then(Value::as_str).unwrap_or("rating");
                    match patch_ocean_with_style(&em_raw, &wa_en_raw, style) {
                        Ok((out_em, cnt)) if cnt > 0 => {
                            let merge = write_staged(&loc_endgamemaps_vp, &out_em)?;
                            ocean_rumours_patched = merge.as_ref().map_or(cnt, |m| m.written);
                            qol_rows_total += ocean_rumours_patched;
                            staged_count += 1;
                            ocean_note = format!("航海传言更新 {ocean_rumours_patched} 条。");
                            if let Some(m) = merge {
                                let same = cnt.saturating_sub(m.written + m.skipped);
                                ocean_note.push_str(&format!("冲突保留 {} 条，已相同 {same} 条。", m.skipped));
                            }
                        }
                        Ok(_) => ocean_note = "航海传言无新增，可能已是所选样式或未匹配到地点。".into(),
                        Err(_) => ocean_note = "航海传言表格式异常，已跳过。".into(),
                    }
                } else {
                    ocean_note = "航海传言表缺失或冲突，已跳过。".into();
                }
            }
        }

        // 3C-4. MinimapIcons.datc64 Boss / Strongbox / Breach / Expedition Radius & Pointer Boost
        if minimap_enabled && snap.allowed(&minimap_icons_vp) {
            let active = if extract_dir.join(&minimap_icons_vp).is_file() { minimap_icons_vp.as_str() } else { minimap_fallback };
            if let Some(mm_raw) = read_extracted(active) {
                if let Ok((out_mm, cnt)) = patch_minimap_icons_boost(&mm_raw) {
                    if cnt > 0 {
                        write_staged(active, &out_mm)?;
                        minimap_icons_patched = cnt;
                        staged_count += 1;
                    }
                }
            }
        }

        // 3D. Report equipment rolls separately from alerts and both locales.
        let affixes = affix_install::compile(csd, alt_enabled.then_some(loc_clientstrings_vp.as_str()),
            |vp| snap.allowed(vp), &read_extracted, |vp, bytes| {
                let result = write_staged(vp, bytes)?;
                staged_count += 1;
                Ok(result)
            })?;

        // 3E. Stage the exact main + streaming textures reviewed in the plan.
        for (path, bytes) in icon_files.into_iter().chain(rune_files) {
            write_staged(&path, &bytes)?;
            staged_count += 1;
        }

        // 3F. Safe pure-numeric UISettings*.xml font size & line-spacing scaling.
        let mut font_xml_patched = 0usize;
        if let (Some(cfg), Some(vp)) = (&font_scale_cfg, ui_scale_vp) {
            if snap.allowed(vp) {
                if let Some(orig_xml) = read_extracted(vp) {
                    let report = fonts::apply_and_stage_scale(&stage_dir, vp, &orig_xml, cfg)?;
                    font_xml_patched = report.font_nodes_scaled + usize::from(report.line_spacing_updated);
                    if font_xml_patched > 0 {
                        staged_count += 1;
                    }
                }
            }
        }

        // ------------------------------------------------------------------
        // Step 4: Inject staged bundle into PoE2 client
        // ------------------------------------------------------------------
        staged_count = staged_count.saturating_sub(skipped_files.get());
        let mut apply_result: Option<Value> = None;
        let mut final_ok = true;
        let mut fail_code: Option<String> = None;
        let mut fail_error: Option<String> = None;
        let mut fail_suggestion: Option<String> = None;
        if staged_count > 0 {
            emit_patch_progress(
                &app_bg,
                75,
                "apply",
                &format!("正在向游戏写入 {} 个补丁文件（独立 poe2lab 槽位）...", staged_count),
                "running",
            );
            let res = patch_guard::apply_selected(&client, &stage_dir, &expected_index, merge, false,
                snap.apply_mode(zh.is_some()), zh.is_some(), |ev| {
                let pct = 75 + ((ev.percent as u16) * 23 / 100) as u8;
                emit_patch_progress(&app_bg, pct, "apply", "正在写入并回读校验补丁…", "running");
            })?;
            final_ok = patch_guard::verified(&res);
            if final_ok {
                pending.index = res.parsed_json.as_ref().and_then(|r| r["patched_index_sha256"].as_str()).map(str::to_owned);
                finish_translation(&mut zh_result)?;
                pending.index = None;
            } else {
                let (c, e, s) = diagnose_bundle_tool_failure(&res, "写入客户端补丁");
                fail_code = Some(c);
                fail_error = Some(e);
                fail_suggestion = Some(s);
            }
            apply_result = Some(json!({"ok":final_ok}));
        }


        let mut stats = json!({
            "staged_files": staged_count,
            "fields_skipped": skipped_fields.get(),
            "skipped": snap.skipped,
            "items_priced": items_priced,
            "uniques_priced": uniques_priced,
            "tablets_redirected": tablets_redirected,
            "tablet_files_built": tablet_files_built,
            "tablet_prices_matched": tablet_prices_matched,
            "qol_rows_patched": qol_rows_total,
            "ocean_rumours_patched": if final_ok { ocean_rumours_patched } else { 0 },
            "alt_colors_patched": affixes.alt,
            "alt_colors_conflicting": affixes.alt_conflicts,
            "alt_colors_unchanged": affixes.alt_unchanged,
            "minimap_icons_patched": minimap_icons_patched,
            "csd_lines_patched": affixes.lines,
            "gear_stats_patched": affixes.gear.len(),
            "gear_stats_conflicting": affixes.gear_conflicts,
            "gear_stats_unchanged": affixes.gear_unchanged,
            "custom_affix_lines_patched": affixes.custom_lines,
            "affix_notes": affixes.notes,
            "font_xml_patched": font_xml_patched,
            "custom_font_deferred": !font_note.is_empty(),
            "icons_stamped": icons_stamped,
            "icons_priced": coverage.priced,
            "icons_missing_price": coverage.missing,
            "icons_missing_keys": coverage.missing_keys,
            "icons_hidden": coverage.hidden,
            "icons_unmapped_quotes": coverage.unmapped,
            "icons_filtered": coverage.filtered,
            "icons_price_requested": coverage.requested,
            "icons_requested": icon_count,
            "icons_conflicting": conflicting_icons,
            "icons_skipped_no_feed": offline_icons,
            "icons_skipped_format": icon_sources.reasons.len(),
            "icon_format_notes": icon_sources.reasons,
            "icons_skipped": icon_count - icons_stamped
        });
        let rune_pairs = if final_ok { rune_sources.count() } else { 0 };
        stats["expedition_runes_patched"] = rune_pairs.into();
        stats["expedition_rune_headers_patched"] = rune_pairs.into();
        stats["expedition_rune_types"] = if final_ok { rune_sources.types() } else { 0 }.into();
        stats["expedition_rune_pairs_skipped"] = (rune_sources.excluded.len() / 2).into();

        if final_ok && staged_count > 0 {
            if cfg_store.update_fn(|c| {
                let zero_rename = !rename;
                let receipts = receipt_by_realm(&c.price_patch_last_meta, &realm, icon_receipt);
                let mut modes = json!({
                    "cn": refresh_zero_rename(&c.price_patch_last_meta, "cn"),
                    "global": refresh_zero_rename(&c.price_patch_last_meta, "global")
                });
                modes[&realm] = zero_rename.into();
                c.price_patch_last_meta = json!({
                    "updated_at": Utc::now().to_rfc3339(),
                    "realm": realm,
                    "launcher_label": cls.launcher_label,
                    "preset": format!("{:?}", preset_enum),
                    "zero_rename": zero_rename,
                    "zero_rename_by_realm": modes,
                    "icon_receipts_by_realm": receipts,
                    "stats": stats
                });
            }).is_err() { price_note.push_str(RECEIPT_WARNING); }
        } else if staged_count == 0 {
            final_ok = false;
            fail_error = Some(if zh_result.is_some() {
                "其他功能未匹配到可用资源，正在撤销本次汉化，请重新体检。".into()
            } else {
                "没有匹配到可写入的改动，未修改游戏。请检查所选功能和游戏版本。".into()
            });
        }
        let tp_note = if pre_tp_detected { "已按确认的方案写入，请在游戏内核对外部补丁效果。" } else { "" };
        let affix_note = affixes.notes.join("");
        if staged_count == 0 && !affix_note.is_empty() {
            fail_suggestion = Some(affix_note.clone());
        }
        if skipped_fields.get() > 0 { price_note.push_str(&format!("保留 {} 个已有冲突字段。", skipped_fields.get())); }
        price_note.push_str(&snap.skipped[..skip_count].join(""));
        let font_scale_note = if font_xml_patched > 0 {
            format!(" · 字号缩放 {} 项", font_xml_patched)
        } else {
            String::new()
        };
        let final_msg = if final_ok {
            format!(
                "{}补丁已写入。装备词缀染色 {} 种 · Alt 来源色 {} 项 · 自定义词缀 {} 行。{affix_note}\n{rune_summary}{ocean_note}底材 {} 条 · 暗金 {} 条 · 碑牌标记 {} 项 · 玩法 {} 条 · 小地图 {} 项 · 图标 {} 项{font_scale_note}。{font_note}{price_note}{tp_note}",
                cls.launcher_label,
                affixes.gear.len(),
                affixes.alt,
                affixes.custom_lines,
                items_priced,
                uniques_priced,
                tablet_prices_matched,
                qol_rows_total,
                minimap_icons_patched,
                icons_stamped
            )
        } else {
            format!(
                "{} {}",
                fail_error.as_deref().unwrap_or("补丁写入失败"),
                fail_suggestion.as_deref().unwrap_or("")
            )
        };

        emit_patch_progress(
            &app_bg,
            100,
            "done",
            &final_msg,
            if final_ok { "done" } else { "error" },
        );

        Ok(json!({
            "ok": final_ok,
            "can_undo": final_ok,
            "preset": format!("{:?}", preset_enum),
            "realm": realm,
            "launcher_label": cls.launcher_label,
            "third_party_detected": pre_tp_detected,
            "zh_result": zh_result,
            "apply_result": apply_result,
            "skipped": snap.skipped,
            "stats": stats,
            "error_code": fail_code,
            "error": fail_error,
            "suggestion": fail_suggestion,
            "message": final_msg
        }))
    })
    .await
    .map_err(|e| format!("补丁编译线程异常：{e}"))?
}

#[tauri::command]
pub async fn patch_sync_prices_only(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    plan_token: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let cfg_snap = state.cfg.get();
    let dir_realm = validate_patch_target(&resolved_dir, &cfg_snap.realm)?.realm;
    if plan_token.is_none() {
        emit_patch_progress(&app, 10, "market_sync", "正在核对本区服物价与碑牌行情…", "running");
        let sync = state.market.sync_market_for(Some(&app), false, Some(&dir_realm)).await?;
        if sync["ok"] != true {
            return Err(sync["error"].as_str().unwrap_or("刷新行情失败，未写入补丁。").into());
        }
    }
    let (market_snap, tablet_prices_json) = state.market.patch_snapshot(&dir_realm);
    let app_bg = app.clone();
    let cfg_store = state.cfg.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先关闭游戏再执行极速刷价！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        let realm = validate_patch_target(&resolved_dir, &cfg_snap.realm)?.realm;
        let lang_sub = if realm == "cn" {
            "simplified chinese"
        } else {
            "traditional chinese"
        };
        let loc_vp = format!("data/balance/{lang_sub}/baseitemtypes.datc64");
        let en_vp = "data/balance/baseitemtypes.datc64".to_string();
        let loc_words_vp = format!("data/balance/{lang_sub}/words.datc64");
        let en_words_vp = "data/balance/words.datc64".to_string();
        let tab_vp = "data/statdescriptions/tablet_stat_descriptions.csd".to_string();
        let tab_it_vp = "metadata/items/toweraugments/toweraugment.it".to_string();

        let ppo = &cfg_snap.price_patch_options;
        let record = &cfg_snap.price_patch_last_meta["icon_receipts_by_realm"][&realm];
        let include_uniques = record.get("unique_labels").or_else(|| ppo.get("include_uniques"))
            .and_then(|v| v.as_bool())
            .unwrap_or(true);
        let cn_zero_rename = refresh_zero_rename(&cfg_snap.price_patch_last_meta, &realm);
        let refresh_uniques = include_uniques
            && (!cn_zero_rename
                || record["unique_labels"] == true
                || ppo["unique_price_standalone"] == true);
        let PatchPrices {
            price_map,
            thresholds,
            currency_cfg,
            hide_1c,
            unique_price_custom,
            unique_thresholds,
            unique_currency_cfg,
            unique_hide_1c,
        } = patch_prices(&market_snap, &Value::Null, ppo);
        if let Some(reason) = patch_guard::pricing_issue(&market_snap, &realm,
            &cfg_snap.active_league(Some(&realm)), !price_map.is_empty()) {
            return Err(format!("{reason}，本次保留现有标价。请刷新本服行情或手动补价后重试。"));
        }

        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let mut snap = PatchSnapshot::read(&client, &[])?;
        if !snap.price {
            return Err("当前客户端尚未安装功能补丁，请先安装需要的标价或碑牌方案。".into());
        }
        let refresh_tablets = snap.tablets && record["tablet_labels"] != false;
        let mut icons = icons::refresh_targets(record, &snap.installed)?;
        let recorded_icons = icons.len();
        if snap.changed || icons.iter().flat_map(icons::Target::paths).any(|p| snap.imported.contains(&p)) {
            return Err("标价资源与已有修改重叠，请使用完整方案的「兼容安装」重新分析。".into());
        }
        let icon_sources = icons::preflight(&client, &mut icons, false)?;
        snap.skipped.extend(icon_sources.reasons.iter().cloned());
        let coverage = icons::attach_prices(&mut icons, true, &price_map, &thresholds, &currency_cfg, hide_1c);
        let coverage = coverage.explain(&market_snap.items);
        let mut price_note = coverage.message();
        if !icon_sources.reasons.is_empty() {
            price_note.push_str(&icon_sources.notice());
            price_note.push_str("跳过的图标仍可能显示旧价。");
        }
        if !cn_zero_rename || coverage.requested > 0 { price_note.push_str(&filter_note(&currency_cfg, hide_1c)); }
        if refresh_uniques && unique_price_custom {
            price_note.push_str(&unique_filter_note(unique_price_custom, &unique_currency_cfg, unique_hide_1c));
        }
        if record.is_null() {
            price_note.push_str(" 旧方案没有图标记录，本次跳过图标。首次使用图标底价请完整安装一次所选方案。");
        } else if record["icon_show_price"] == true
            && record["icon_selected"].as_array().is_some_and(|a| a.len() > recorded_icons) {
            price_note.push_str(" 部分图标缺少完整安装记录，已跳过；请重新安装所选方案。");
        }
        let mut ext_list = Vec::new();
        if !cn_zero_rename {
            ext_list.extend([loc_vp.clone(), en_vp.clone()]);
        }
        if refresh_uniques {
            ext_list.extend([loc_words_vp.clone(), en_words_vp.clone()]);
        }
        if refresh_tablets { ext_list.extend([tab_vp.clone(), tab_it_vp.clone()]); }
        let table_outputs = ext_list.len() / 2 + if refresh_tablets { 15 } else { 0 };
        let icon_outputs = icons.len() * 2;
        ext_list.extend(icons.iter().flat_map(icons::Target::paths));
        if ext_list.iter().any(|p| snap.imported.contains(p)) ||
            (refresh_tablets && snap.imported.iter().any(|p| p.contains("/poe2lab/"))) {
            return Err("标价资源与已有修改重叠，请使用完整方案的「兼容安装」重新分析。".into());
        }
        if ext_list.is_empty() {
            if !icon_sources.reasons.is_empty() {
                return Err(format!("没有可刷新的图标，未写入游戏。{price_note}"));
            }
            return Err("当前为零改名模式，暂无已安装的独立碑牌、传奇标价或图标底价。请先启用对应功能并完整安装一次所选方案。".into());
        }
        let mut summary = if cn_zero_rename { "零改名模式，保留普通物品原名。".to_string() }
            else { "将增量更新物品价格标签。".to_string() };
        if refresh_uniques { summary.push_str(" 包含传奇暗金标价。 "); }
        if refresh_tablets { summary.push_str(" 刷新独立碑牌词缀。"); }
        summary.push_str(&price_note);
        summary.push_str(" 其余补丁路径保留。");
        let overlaps = [&loc_vp, &loc_words_vp].into_iter()
            .filter(|p| ext_list.contains(p) && snap.installed.contains(*p)).count();
        let prices = price_plan(&market_snap, &tablet_prices_json, &realm, &cfg_snap.active_league(Some(&realm)),
            refresh_tablets, &mut summary)?;
        if let Some(preview) = snap.confirm(&client, json!(["prices", ppo, cn_zero_rename, refresh_tablets, record, ext_list, prices, icon_sources.fingerprint]),
            plan_token.as_deref(), patch_guard::Impact {
                files: table_outputs + icon_outputs,
                overwrites: overlaps + icon_outputs + if refresh_tablets { 16 } else { 0 }, ..Default::default()
            }, &summary)? { return Ok(preview); }
        let work_dir = make_temp_work_dir("price_sync")?;
        let extract_dir = work_dir.path().join("extract");
        let stage_dir = work_dir.path().join("stage");
        fs::create_dir_all(&stage_dir).map_err(|e| e.to_string())?;

        emit_patch_progress(&app_bg, 30, "extract", "正在提取标价表与已安装的图标资源…", "running");
        let ext_res = client.extract(&extract_dir, &ext_list, true, |_| {})?;
        if ext_res.exit_code != 0 {
            let (code, err_msg, sug) = diagnose_bundle_tool_failure(&ext_res, "极速刷价提取");
            emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
            return Ok(json!({
                "ok": false,
                "error_code": code,
                "error": err_msg,
                "suggestion": sug,
                "message": format!("{err_msg} {sug}")
            }));
        }

        // Verify BOTH live textures before rebuilding from the original. Never
        // paint on a previous amount, or replace an imported icon during sync.
        icons::verify_installed(record, &icons, &extract_dir)?;
        let icon_files = icon_sources.render(&icons)?;
        let mut updated_receipt = icons::receipt(record, &icons, &icon_files);
        updated_receipt["tablet_labels"] = refresh_tablets.into();
        updated_receipt["unique_labels"] = refresh_uniques.into();
        let stage = |path: &str, bytes: &[u8]| fonts::stage_builtin(&stage_dir, path, bytes);
        for (path, data) in icon_files {
            stage(&path, &data)?;
        }

        let mut items_priced = 0usize;
        let mut uniques_priced = 0usize;
        let mut tablets_built = 0usize;
        let mut tablet_prices_matched = 0usize;

        let loc_path = extract_dir.join(loc_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        let en_path = extract_dir.join(en_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        if !cn_zero_rename {
            let raw_loc = fs::read(&loc_path).map_err(|_| "读取本服物品底材表失败，未写入。")?;
            let en_ref = fs::read(&en_path).ok();
            let (out_b, cnt) = patch_base_item_types_prices(
                &raw_loc, en_ref.as_deref(), &price_map, &thresholds, &currency_cfg, hide_1c, false,
            )?;
            items_priced = cnt;
            if cnt > 0 { stage(&loc_vp, &out_b)?; }
        }

        if refresh_uniques {
            let lw_path = extract_dir.join(loc_words_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
            let ew_path = extract_dir.join(en_words_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
            let raw_w = fs::read(&lw_path).map_err(|_| "读取本服暗金名称表失败，未写入。")?;
            let en_w = fs::read(&ew_path).ok();
            let (out_w, cnt) = patch_words_datc64(
                &raw_w,
                en_w.as_deref(),
                &price_map,
                &unique_thresholds,
                &unique_currency_cfg,
                unique_hide_1c,
                false,
            )?;
            uniques_priced = cnt;
            if cnt > 0 { stage(&loc_words_vp, &out_w)?; }
        }

        let tab_path = extract_dir.join(tab_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        let tab_it_path = extract_dir.join(tab_it_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        if refresh_tablets {
            let raw_tab = fs::read(&tab_path).map_err(|_| "读取本服碑牌词缀表失败，未写入。")?;
            let orig_tab_it = fs::read(&tab_it_path).ok();
            let per_tab = parse_tablet_prices_map(&tablet_prices_json);
            let (files, matched) = build_priced_tablet_resources(
                &raw_tab,
                orig_tab_it.as_deref(),
                &per_tab,
                &thresholds,
            );
            tablet_prices_matched = matched;
            if matched == 0 {
                return Err("碑牌描述与本区服估价没有匹配项，未写入。请检查游戏与补丁版本。".into());
            }
            for (vp, bytes) in files {
                stage(&vp, &bytes)?;
                tablets_built += 1;
            }
        }

        if items_priced + uniques_priced + tablets_built + icons.len() == 0 {
            return Err("当前没有可刷新的标价或碑牌数据，未写入。".into());
        }
        emit_patch_progress(&app_bg, 65, "merge_apply", "正在增量合并最新物价…", "running");
        let res = patch_guard::apply_stage(&client, &stage_dir, &snap.index, true, false, |ev| {
            let pct = 65 + ((ev.percent as u16) * 33 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "merge_apply", "正在合并物价数据…", "running");
        })?;
        let ok = patch_guard::verified(&res);
        if ok && !icons.is_empty() && cfg_store.update_fn(|c| {
            let receipts = receipt_by_realm(&c.price_patch_last_meta, &realm, updated_receipt);
            c.price_patch_last_meta["icon_receipts_by_realm"] = receipts;
        }).is_err() { price_note.push_str(RECEIPT_WARNING); }
        let (fail_code, fail_error, fail_suggestion) = if ok {
            (None, None, None)
        } else {
            let (c, e, s) = diagnose_bundle_tool_failure(&res, "极速刷价写入");
            (Some(c), Some(e), Some(s))
        };
        let final_msg = if ok {
            format!(
                "极速增量刷价完成（{}）：已同步通货底材 {} 条 · 暗金 {} 条 · 碑牌标记 {} 项。{price_note}",
                if realm == "cn" { "腾讯国服" } else { "国际服" },
                items_priced,
                uniques_priced,
                tablet_prices_matched
            )
        } else {
            format!(
                "{} {}",
                fail_error.as_deref().unwrap_or("极速刷价失败（若尚未安装过完整补丁，请先点击「一键安装补丁」）"),
                fail_suggestion.as_deref().unwrap_or("")
            )
        };
        emit_patch_progress(
            &app_bg,
            100,
            "done",
            &final_msg,
            if ok { "done" } else { "error" },
        );

        Ok(json!({
            "ok": ok,
            "can_undo": ok,
            "realm": realm,
            "items_priced": items_priced,
            "uniques_priced": uniques_priced,
            "tablets_built": tablets_built,
            "icons_stamped": icons.len(),
            "icons_skipped_format": icon_sources.reasons.len(),
            "icon_format_notes": icon_sources.reasons,
            "icons_priced": coverage.priced,
            "icons_missing_price": coverage.missing,
            "icons_missing_keys": coverage.missing_keys,
            "icons_hidden": coverage.hidden,
            "icons_unmapped_quotes": coverage.unmapped,
            "icons_filtered": coverage.filtered,
            "icons_price_requested": coverage.requested,
            "tablet_prices_matched": tablet_prices_matched,
            "error_code": fail_code,
            "error": fail_error,
            "suggestion": fail_suggestion,
            "message": final_msg
        }))
    })
    .await
    .map_err(|e| format!("极速刷价线程异常：{e}"))?
}

#[tauri::command]
pub async fn patch_uninstall_slot(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    slot: String,
    with_price: Option<bool>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let slot_norm = slot.trim().to_ascii_lowercase();
    if !matches!(slot_norm.as_str(), "price" | "zh") {
        return Err("无效的卸载槽位参数，应为 price 或 zh。".into());
    }
    let with_price_flag = with_price.unwrap_or(false);
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先完全关闭游戏后再卸载补丁！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        let label = if slot_norm == "zh" { "国际服汉化补丁" } else { "功能补丁" };
        emit_patch_progress(&app_bg, 20, "restore", &format!("正在单独卸载{}…", label), "running");
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let cmd = if slot_norm == "zh" { "restore-zh" } else { "restore-price" };
        let mut args: Vec<String> = Vec::new();
        if slot_norm == "zh" && with_price_flag {
            args.push("--with-price".into());
        }
        let res = client.run_subcommand(cmd, &args, |ev| {
            let pct = 20 + ((ev.percent as u16) * 75 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "restore", &format!("正在卸载{}并校验索引…", label), "running");
        })?;
        let ok = res.exit_code == 0 && res.parsed_json.as_ref().is_some_and(|v| v["ok"] == true);
        let msg = if ok {
            res.parsed_json
                .as_ref()
                .and_then(|v| v["message"].as_str())
                .unwrap_or("补丁层卸载完成。")
                .to_string()
        } else {
            res.parsed_json
                .as_ref()
                .and_then(|v| v["error"].as_str())
                .map(|s| s.to_string())
                .unwrap_or_else(|| {
                    let (_, e, s) = diagnose_bundle_tool_failure(&res, &format!("卸载{}", label));
                    format!("{e} {s}")
                })
        };
        emit_patch_progress(&app_bg, 100, if ok { "done" } else { "error" }, &msg, if ok { "done" } else { "error" });
        Ok(json!({
            "ok": ok,
            "slot": slot_norm,
            "result": res.parsed_json,
            "message": msg,
            "error": if ok { Value::Null } else { json!(msg) }
        }))
    })
    .await
    .map_err(|e| format!("卸载补丁层线程异常：{e}"))?
}

#[tauri::command]
pub async fn patch_restore_game(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    logical_only: Option<bool>,
    undo_last: Option<bool>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let logical = logical_only.unwrap_or(false);
    let undo = undo_last.unwrap_or(false);
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先退出游戏后再还原客户端！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        emit_patch_progress(
            &app_bg,
            15,
            "restore",
            if undo { "正在验证并撤销上次安装…" } else if logical { "正在执行逻辑还原（无损保留游戏更新）..." } else { "正在执行完整还原客户端..." },
            "running",
        );
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let progress = |ev: poe2lab_engines::patch_engine::PatchProgressEvent| {
            let pct = 15 + ((ev.percent as u16) * 80 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "restore", "正在还原客户端资源…", "running");
        };
        let res = if undo { client.run_subcommand("undo", &[], progress)? } else { client.restore(logical, progress)? };
        let ok = res.exit_code == 0 && res.parsed_json.as_ref().is_some_and(|v| v["ok"] == true);
        let unchanged = res.parsed_json.as_ref().is_some_and(|v| v["already_original"] == true);
        let message = if !ok {
            "还原失败，请检查备份和游戏状态。"
        } else if res.parsed_json.as_ref().is_some_and(|v| v["undone"] == true) {
            "已撤销上次安装，资源已恢复到本次操作前的状态。"
        } else if unchanged {
            "当前未安装本工具的补丁，已清理旧记录。"
        } else if logical {
            "已完成逻辑还原。"
        } else {
            "已还原到安装前的备份。"
        };
        emit_patch_progress(
            &app_bg,
            100,
            "restore_done",
            message,
            if ok { "done" } else { "error" },
        );
        Ok(json!({
            "ok": ok,
            "logical_only": logical,
            "message": message
        }))
    })
    .await
    .map_err(|e| format!("还原线程异常：{e}"))?
}

fn existing_global_inis(dirs: impl IntoIterator<Item = PathBuf>) -> Vec<PathBuf> {
    use poe2lab_engines::patch_engine::GLOBAL_INI_NAME;
    let mut seen = HashSet::new();
    dirs.into_iter().filter_map(|dir| {
        if !dir.is_absolute() { return None; }
        let path = dir.join(GLOBAL_INI_NAME);
        if !path.is_file() || path.is_symlink() { return None; }
        let real = path.canonicalize().ok()?;
        let parent = real.parent()?;
        if !parent.file_name()?.eq_ignore_ascii_case("Path of Exile 2")
            || !parent.parent()?.file_name()?.eq_ignore_ascii_case("My Games")
            || !real.file_name()?.eq_ignore_ascii_case(GLOBAL_INI_NAME)
            || !seen.insert(real.to_string_lossy().to_lowercase())
        {
            return None;
        }
        Some(real)
    }).collect()
}

fn global_language_inis() -> Vec<PathBuf> {
    let mut dirs = vec![resolve_poe2_docs_dir()];
    let mut homes: Vec<PathBuf> = ["OneDrive", "OneDriveConsumer", "OneDriveCommercial"]
        .into_iter().filter_map(std::env::var_os).map(PathBuf::from).collect();
    if let Some(home) = std::env::var_os("USERPROFILE").map(PathBuf::from) {
        homes.push(home.join("OneDrive"));
        homes.push(home);
    }
    dirs.extend(homes.into_iter().map(|home|
        home.join("Documents").join("My Games").join("Path of Exile 2")));
    existing_global_inis(dirs)
}

/// Called with the patch lock held, and only after a verified global translation.
fn sync_global_ini_language_for_slot(slot: &str) -> Result<usize, String> {
    let mut count = 0;
    for path in global_language_inis() {
        count += usize::from(migrate_global_ini_language(&path, slot)?);
    }
    Ok(count)
}

#[tauri::command]
pub async fn patch_reset_game_language(state: State<'_, AppState>) -> Result<Value, String> {
    if state.cfg.get().realm != "global" {
        return Err("语言应急修复仅用于国际服，请先切换到国际服。".into());
    }
    tokio::task::spawn_blocking(|| -> Result<Value, String> {
        let _guard = patch_lock()?;
        if is_poe2_running(None).running {
            return Err("请先关闭游戏再重置国际服语言。".into());
        }
        let paths = global_language_inis();
        let mut updated_paths = Vec::new();
        for p in &paths {
            if reset_game_language_to_english(p)? {
                updated_paths.push(p.to_string_lossy().into_owned());
            }
        }
        let ok = !paths.is_empty();
        let message = if !ok {
            "未找到国际服配置文件，未修改任何设置。".to_string()
        } else if updated_paths.is_empty() {
            "国际服配置中没有需要重置的语言项。".to_string()
        } else {
            format!("已备份并重置 {} 个国际服配置的语言项为英文（en）。", updated_paths.len())
        };
        Ok(json!({
            "ok": ok,
            "updated_paths": updated_paths,
            "message": message
        }))
    })
    .await
    .map_err(|e| format!("重置语言配置线程异常：{e}"))?
}

#[tauri::command]
pub async fn patch_list_backups(
    state: State<'_, AppState>,
    game_dir: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let backup_dir = PathBuf::from(&resolved_dir).join(".poe2lab_price_backup");
        let backups = enrich_backups_with_timestamps(&backup_dir);
        Ok(json!({
            "ok": true,
            "backup_dir": backup_dir.to_string_lossy().into_owned(),
            "backups": backups
        }))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn patch_delete_backup(
    state: State<'_, AppState>,
    name: String,
    game_dir: Option<String>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let _guard = patch_lock()?;
        let backup_dir = PathBuf::from(&resolved_dir).join(".poe2lab_price_backup");
        let deleted = delete_patch_backup(&backup_dir, &name)?;
        Ok(json!({
            "ok": deleted,
            "name": name,
            "message": if deleted {
                format!("已安全清理备份条目：{name}")
            } else {
                format!("未找到备份条目：{name}")
            }
        }))
    })
    .await
    .map_err(|e| e.to_string())?
}

// ============================================================================
// Group D: Expedition (炸坟) Optimal Detonation & 33-Rune Optimizer (4 commands)
// ============================================================================

#[tauri::command]
pub fn expedition_get_catalogs() -> Value {
    let bd_avoid_presets = json!([
        { "id": "lightning_crit", "name": "电箭 / 电矛 / 暴击电伤", "tags": ["lightning", "crit", "leech"] },
        { "id": "cold_crit", "name": "冰彗星 / 冰法 / 暴击冰伤", "tags": ["cold", "crit", "ailment"] },
        { "id": "fire_minion", "name": "火伤 / 召唤爆尸 / 点燃", "tags": ["fire", "ailment"] },
        { "id": "chaos_poison", "name": "毒箭 / 混沌持续伤害", "tags": ["chaos", "ailment", "curse"] },
        { "id": "physical_melee", "name": "战士 / 物理近战 / 护甲", "tags": ["physical", "leech", "armour"] },
        { "id": "low_life_ci", "name": "低血 / CI 护盾防斩杀", "tags": ["cull_20", "corrupted_blood"] }
    ]);

    json!({
        "ok": true,
        "remnants": expedition_remnant_catalog(),
        "runes": expedition_33_runes_catalog(),
        "islands": poe2lab_engines::patch_engine::SAILING_ISLANDS.iter().map(|(id, grade, name, detail, digs)|
            json!({"id": id, "grade": grade, "name": name, "detail": detail, "digs": digs})).collect::<Vec<_>>(),
        "last_result": current_expedition_result(),
        "bd_avoid_presets": bd_avoid_presets
    })
}

#[tauri::command]
pub async fn expedition_analyze_board(
    app: AppHandle,
    state: State<'_, AppState>,
    request: ExpeditionBoardRequest,
    show_overlay: Option<bool>,
) -> Result<ExpeditionBoardPlan, String> {
    let plan = analyze_expedition_board(&request);
    if show_overlay.unwrap_or(false) {
        let payload = json!({
            "plan": &plan,
            "rune_report": null,
            "source": "board_analyze",
            "timestamp": Utc::now().to_rfc3339()
        });
        publish_expedition(&app, &state, &payload);
    }
    Ok(plan)
}

pub fn expedition_optimize_runes_sync(request: RuneAdvisorRequest) -> RuneAdvisorReport {
    optimize_expedition_runes(&request)
}

#[tauri::command]
pub async fn expedition_optimize_runes(
    request: RuneAdvisorRequest,
) -> Result<RuneAdvisorReport, String> {
    tokio::task::spawn_blocking(move || expedition_optimize_runes_sync(request))
        .await
        .map_err(|e| e.to_string())
}

fn parse_priority_mode(raw: Option<&str>) -> ExpeditionPriorityMode {
    match raw.map(|s| s.trim().to_ascii_lowercase()).as_deref() {
        Some("logbook_hunt") => ExpeditionPriorityMode::LogbookHunt,
        Some("safe_clear") => ExpeditionPriorityMode::SafeClear,
        _ => ExpeditionPriorityMode::MaxLoot,
    }
}

#[tauri::command]
pub async fn expedition_local_models() -> Result<Vec<String>, String> {
    crate::price_ai::installed(&crate::price_ai::client()?).await
}

// A window may be created after the event. Cache only the latest derived report,
// never the input text, recognized lines, clipboard or image, and only in memory.
static LAST_EXPEDITION: std::sync::Mutex<Option<(std::time::Instant, Value)>> =
    std::sync::Mutex::new(None);

fn current_expedition_result() -> Option<Value> {
    let mut saved = LAST_EXPEDITION.lock().ok()?;
    if saved.as_ref().is_some_and(|(start, _)| start.elapsed().as_secs() >= 600) {
        *saved = None;
    }
    saved.as_ref().map(|(_, report)| report.clone())
}

fn publish_expedition(app: &AppHandle, state: &AppState, result: &Value) {
    if let Ok(mut saved) = LAST_EXPEDITION.lock() {
        *saved = Some((std::time::Instant::now(), result.clone()));
    }
    let _ = state.hotkeys.show_overlay(app, "expedition_overlay", false);
    let _ = app.emit("expedition-result", result);
}

fn extract_vision_remnants_and_runes(resp: &Value) -> Result<(Vec<DetectedRemnantCard>, Vec<String>), String> {
    #[derive(serde::Deserialize)]
    struct VisionData {
        #[serde(default)]
        remnants: Vec<DetectedRemnantCard>,
        #[serde(default)]
        runes: Vec<String>,
    }
    let text = resp.pointer("/message/content").and_then(Value::as_str).unwrap_or_default();
    let data: VisionData = serde_json::from_str(text)
        .map_err(|_| "本机模型返回的词条格式异常，请核对模型或改用粘贴文本。")?;
    let mut cards = data.remnants;
    for (index, card) in cards.iter_mut().enumerate() {
        // Discard untrusted IDs/coordinates. No synthesized screen positions.
        card.id = format!("R{}", index + 1);
        card.x = 0; card.y = 0; card.w = 0; card.h = 0;
    }
    Ok((cards, data.runes))
}

fn expedition_model(prefer: Option<bool>, confirmed: Option<bool>, model: Option<String>) -> Result<Option<String>, String> {
    if !prefer.unwrap_or(false) { return Ok(None); }
    if confirmed != Some(true) { return Err("请先确认本次主屏截图。".into()); }
    model.filter(|m| !m.trim().is_empty()).map(Some).ok_or_else(|| "请先选择本机视觉模型。".into())
}

#[tauri::command]
pub async fn expedition_scan_screen(
    app: AppHandle,
    state: State<'_, AppState>,
    bd_avoid_tags: Option<Vec<String>>,
    priority_mode: Option<String>,
    prefer_ai: Option<bool>,
    fallback_text: Option<String>,
    model: Option<String>,
    confirmed: Option<bool>,
    island_id: Option<String>,
    logbook_dig_sites: Option<u8>,
    manual_runes: Option<Vec<String>>,
) -> Result<Value, String> {
    let avoid_tags = bd_avoid_tags.unwrap_or_else(|| state.cfg.get().expedition_bd_avoid.clone());
    let model = expedition_model(prefer_ai, confirmed, model)?;
    let (remnants, mut runes, mode) = if let Some(model) = model {
        let client = crate::price_ai::client()?;
        if !crate::price_ai::installed(&client).await?.contains(&model) {
            return Err("本机模型不可用，请重新选择并确认。".into());
        }
        let body = tokio::task::spawn_blocking(move || {
            let png = capture_screen_png_bytes(None)?;
            Ok::<_, String>(build_expedition_vision_payload(&png, &model))
        }).await.map_err(|_| "主屏截图任务失败。")??;
        let response = client.post(crate::price_ai::CHAT).json(&body).send().await
            .map_err(|_| "本机视觉模型未响应，请检查模型是否支持图片，或使用粘贴文本。")?;
        let (cards, runes) = extract_vision_remnants_and_runes(&crate::price_ai::read_json(response).await?)?;
        if cards.is_empty() && runes.is_empty() {
            return Err("本机模型未识别到遗迹或符文，请检查画面或粘贴文本。".into());
        }
        (cards, runes, "local_vision")
    } else {
        let text = fallback_text.unwrap_or_default();
        if text.chars().count() > 12000 { return Err("请分批粘贴，每次至多 12000 字。".into()); }
        let parsed = parse_expedition_ocr_text(&text);
        (parsed.remnant_cards, parsed.detected_rune_keys, "offline_text")
    };
    if runes.is_empty() { runes = manual_runes.unwrap_or_default(); }
    if remnants.is_empty() && runes.is_empty() { return Err("请粘贴遗迹词条或选择符文。".into()); }
    if remnants.len() > 64 || remnants.iter().any(|r| r.lines.len() > 32 || r.lines.iter().any(|t| t.len() > 2048))
        || runes.len() > 100 || runes.iter().any(|s| s.len() > 128) {
        return Err("识别内容过多，请分批分析。".into());
    }
    let mut plan = analyze_expedition_board(&ExpeditionBoardRequest {
        remnants,
        bd_avoid_tags: avoid_tags,
        priority_mode: parse_priority_mode(priority_mode.as_deref()),
    });
    if mode == "local_vision" { plan.warnings.insert(0, "本机识图可能遗漏或误读，请对照原画面。".into()); }
    let rune_report = optimize_expedition_runes(&RuneAdvisorRequest {
        runes, logbook_dig_sites, island_id,
    });
    let result = json!({
        "ok": true, "mode": mode, "plan": plan, "rune_report": rune_report,
        "timestamp": Utc::now().to_rfc3339(),
    });
    publish_expedition(&app, &state, &result);
    Ok(result)
}

// ============================================================================
// Group E: PoE2 1.0 Offline Affix Encyclopedia (`Ctrl+K`) Commands (4 commands)
// ============================================================================

#[derive(Debug, Deserialize)]
struct CompactAffixCategory {
    #[serde(default)]
    cat: String,
    #[serde(default)]
    slug: String,
    #[serde(default)]
    group: String,
    #[serde(default)]
    count: usize,
}

#[derive(Debug, Deserialize)]
struct CompactAffixMod {
    c: usize,
    a: usize,
    s: usize,
    #[serde(default)]
    cn: String,
    #[serde(default)]
    en: String,
    #[serde(default)]
    lv: u16,
    #[serde(default)]
    t: Value,
    #[serde(default)]
    tt: Value,
    #[serde(default)]
    n: String,
    #[serde(default = "default_compact_weight")]
    w: u32,
    #[serde(default)]
    tg: Vec<usize>,
    #[serde(default)]
    f: Vec<String>,
}

fn default_compact_weight() -> u32 {
    100
}

#[derive(Debug, Deserialize)]
struct CompactAffixCatalogFile {
    #[serde(default)]
    version: String,
    #[serde(default)]
    total: usize,
    #[serde(default)]
    affix_types: Vec<String>,
    #[serde(default)]
    categories: Vec<CompactAffixCategory>,
    #[serde(default)]
    sources: Vec<String>,
    #[serde(default)]
    tags: Vec<String>,
    #[serde(default)]
    mods: Vec<CompactAffixMod>,
}

fn infer_attr_from_slug(slug: &str, cat: &str) -> AttributeVariant {
    let s = format!("{slug} {cat}").to_ascii_lowercase();
    if s.contains("str_dex") {
        AttributeVariant::StrDex
    } else if s.contains("str_int") {
        AttributeVariant::StrInt
    } else if s.contains("dex_int") {
        AttributeVariant::DexInt
    } else if s.contains("_str") || s.contains("mace") || s.contains("tower_shield") {
        AttributeVariant::Str
    } else if s.contains("_dex") || s.contains("bow") || s.contains("quiver") || s.contains("spear") {
        AttributeVariant::Dex
    } else if s.contains("_int") || s.contains("wand") || s.contains("foci") || s.contains("focus") {
        AttributeVariant::Int
    } else {
        AttributeVariant::All
    }
}

fn map_compact_source(src_str: &str, affix_type: &str) -> AffixSource {
    if src_str.contains("精华") || src_str.to_ascii_lowercase().contains("essence") {
        AffixSource::Essence
    } else if src_str.contains("渎灵")
        || src_str.contains("亵渎")
        || src_str.contains("深渊")
        || src_str.contains("献祭")
        || affix_type == "desecrated"
    {
        AffixSource::Desecrated
    } else if src_str.contains("增幅")
        || src_str.contains("符文")
        || src_str.contains("灵核")
        || affix_type == "augment"
    {
        AffixSource::Rune
    } else {
        AffixSource::Base
    }
}

fn load_affix_catalog_state() -> AffixCatalogState {
    if let Some(path) = find_resource_file("poe2_affix_catalog.json") {
        if let Ok(raw) = fs::read_to_string(&path) {
            if let Ok(parsed) = serde_json::from_str::<CompactAffixCatalogFile>(&raw) {
                if !parsed.mods.is_empty() {
                    let mut records = Vec::with_capacity(parsed.mods.len());
                    for m in parsed.mods {
                        let cat_meta = parsed.categories.get(m.c);
                        let category_group = cat_meta.map(|c| c.group.clone()).unwrap_or_default();
                        let category = cat_meta.map(|c| c.cat.clone()).unwrap_or_default();
                        let category_slug = cat_meta.map(|c| c.slug.clone()).unwrap_or_default();
                        let affix_type = parsed
                            .affix_types
                            .get(m.a)
                            .cloned()
                            .unwrap_or_else(|| "prefix".to_string());
                        let src_raw = parsed
                            .sources
                            .get(m.s)
                            .map(String::as_str)
                            .unwrap_or("基础");
                        let source = map_compact_source(src_raw, &affix_type);
                        let tags: Vec<String> = m
                            .tg
                            .into_iter()
                            .filter_map(|idx| parsed.tags.get(idx).cloned())
                            .collect();
                        let text = if !m.cn.is_empty() { m.cn } else { m.en };
                        let mod_family = m
                            .f
                            .into_iter()
                            .next()
                            .filter(|s| !s.is_empty())
                            .unwrap_or_else(|| "General".to_string());

                        records.push(AffixRecord {
                            attribute_variant: infer_attr_from_slug(&category_slug, &category),
                            category_group,
                            category,
                            category_slug,
                            source,
                            affix_type,
                            name: m.n,
                            level: m.lv,
                            tier_rank: catalog_tier_rank(&m.t, &m.tt),
                            text,
                            mod_family,
                            weight: m.w.max(1),
                            tags,
                        });
                    }

                    let total = records.len();
                    let encyclopedia = AffixEncyclopedia::from_records(records);
                    let categories_json: Vec<Value> = parsed
                        .categories
                        .into_iter()
                        .map(|c| {
                            json!({
                                "cat": c.cat,
                                "slug": c.slug,
                                "group": c.group,
                                "count": c.count
                            })
                        })
                        .collect();

                    let all_res = encyclopedia.query(&AffixQuery::default());
                    let mut family_by_id = HashMap::with_capacity(all_res.families.len());
                    let mut family_by_mod_name = HashMap::with_capacity(all_res.families.len());
                    for fam in all_res.families {
                        family_by_mod_name
                            .entry(fam.mod_family.to_ascii_lowercase())
                            .or_insert_with(|| fam.family_id.clone());
                        family_by_id.insert(fam.family_id.clone(), fam);
                    }

                    return AffixCatalogState {
                        encyclopedia,
                        version: if parsed.version.is_empty() {
                            "1.0.0c".to_string()
                        } else {
                            parsed.version
                        },
                        total: parsed.total.max(total),
                        categories: Value::Array(categories_json),
                        sources: parsed.sources,
                        tags: parsed.tags,
                        family_by_id,
                        family_by_mod_name,
                    };
                }
            }
        }
    }

    // Fallback to built-in PoE2 1.0 core catalog
    let encyclopedia = AffixEncyclopedia::builtin();
    let all_res = encyclopedia.query(&AffixQuery::default());
    let cats: Vec<Value> = all_res
        .categories
        .iter()
        .map(|s| json!({ "cat": s, "slug": s, "group": "装备", "count": 0 }))
        .collect();
    let tags: Vec<String> = all_res.tag_facets.iter().map(|t| t.tag.clone()).collect();
    let mut family_by_id = HashMap::with_capacity(all_res.families.len());
    let mut family_by_mod_name = HashMap::with_capacity(all_res.families.len());
    for fam in all_res.families {
        family_by_mod_name
            .entry(fam.mod_family.to_ascii_lowercase())
            .or_insert_with(|| fam.family_id.clone());
        family_by_id.insert(fam.family_id.clone(), fam);
    }

    AffixCatalogState {
        total: encyclopedia.record_count(),
        encyclopedia,
        version: "1.0.0c-builtin".to_string(),
        categories: Value::Array(cats),
        sources: vec![
            "基础".into(),
            "精华".into(),
            "渎灵词缀".into(),
            "增幅器".into(),
        ],
        tags,
        family_by_id,
        family_by_mod_name,
    }
}

pub fn get_affix_state() -> &'static AffixCatalogState {
    AFFIX_STATE_CACHE.get_or_init(load_affix_catalog_state)
}

fn find_family_and_tier<'a>(
    st: &'a AffixCatalogState,
    mod_id: &str,
) -> Option<(&'a AffixFamilySummary, usize)> {
    let key = mod_id.trim();
    if let Some(f) = st.family_by_id.get(key) {
        return Some((f, 0));
    }
    // Support `<family_id>::<tier_idx>` suffix
    if let Some((prefix, tail)) = key.rsplit_once("::") {
        if let Ok(tidx) = tail.parse::<usize>() {
            if let Some(f) = st.family_by_id.get(prefix) {
                return Some((f, tidx));
            }
        }
    }
    let low = key.to_ascii_lowercase();
    if let Some(fid) = st.family_by_mod_name.get(&low) {
        if let Some(f) = st.family_by_id.get(fid) {
            return Some((f, 0));
        }
    }
    // Last resort: substring match on mod_family or tier name
    st.family_by_id
        .values()
        .find(|f| {
            f.mod_family.eq_ignore_ascii_case(key)
                || f.tiers.iter().any(|t| t.name == key)
        })
        .map(|f| (f, 0))
}

pub fn affix_get_metadata_sync() -> Value {
    let st = get_affix_state();
    let ilvl_brackets = json!([
        { "id": "all", "label": "全部物等" },
        { "id": "lv1_to45", "label": "iLvl 1–45 (剧情)" },
        { "id": "lv46_to65", "label": "iLvl 46–65 (异界初阶)" },
        { "id": "lv66_to75", "label": "iLvl 66–75 (中阶图)" },
        { "id": "lv76_to81", "label": "iLvl 76–81 (高阶做装)" },
        { "id": "lv82_plus", "label": "iLvl 82+ (终局 T1 毕业)" }
    ]);
    json!({
        "ok": true,
        "version": st.version,
        "total": st.total,
        "categories": st.categories,
        "sources": st.sources,
        "tags": st.tags,
        "ilvl_brackets": ilvl_brackets
    })
}

#[tauri::command]
pub async fn affix_get_metadata() -> Result<Value, String> {
    tokio::task::spawn_blocking(affix_get_metadata_sync)
        .await
        .map_err(|e| e.to_string())
}

pub fn affix_query_sync(query: AffixQuery) -> AffixQueryResponse {
    get_affix_state().encyclopedia.query(&query)
}

#[tauri::command]
pub async fn affix_query(query: AffixQuery) -> Result<AffixQueryResponse, String> {
    tokio::task::spawn_blocking(move || affix_query_sync(query))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn affix_export_market(
    app: AppHandle,
    mod_id: String,
) -> Result<MarketSearchExportPayload, String> {
    tokio::task::spawn_blocking(move || -> Result<MarketSearchExportPayload, String> {
        let st = get_affix_state();
        let (family, tier_idx) = find_family_and_tier(st, &mod_id)
            .ok_or_else(|| format!("未在词缀百科中找到条目：{mod_id}"))?;
        let payload = AffixEncyclopedia::export_to_market_search(family, tier_idx);
        let _ = app.emit("market-prefill", &payload);
        let _ = app.emit_to("market_overlay", "market-prefill", &payload);
        Ok(payload)
    })
    .await
    .map_err(|e| e.to_string())?
}

pub fn affix_export_color_sync(
    mod_id: String,
    color_hex: String,
) -> Result<CustomAffixColorExportPayload, String> {
    let st = get_affix_state();
    let (family, tier_idx) = find_family_and_tier(st, &mod_id)
        .ok_or_else(|| format!("未在词缀百科中找到条目：{mod_id}"))?;
    let min_ilvl = family
        .tiers
        .get(tier_idx)
        .map(|t| t.level)
        .unwrap_or(family.max_ilvl);
    Ok(AffixEncyclopedia::export_to_custom_affix_coloring(
        family,
        color_hex.trim(),
        min_ilvl,
    ))
}

#[tauri::command]
pub async fn affix_export_color(
    app: AppHandle,
    state: State<'_, AppState>,
    mod_id: String,
    color_hex: String,
) -> Result<Value, String> {
    let payload = tokio::task::spawn_blocking(move || affix_export_color_sync(mod_id, color_hex))
        .await
        .map_err(|e| e.to_string())??;

    let keyword = normalize_affix_keyword(&payload.display_label);
    if keyword.chars().count() < 2 {
        return Err("该词缀缺少可匹配的描述，请在补丁页手动指定关键词。".into());
    }

    let rule_entry = json!({
        "family_id": payload.mod_family,
        "label": payload.display_label,
        "keyword": keyword,
        "stat_id": "",
        "category": payload.category_slug,
        "color_hex": payload.color_id,
        "badge": "★高价值·",
        "min_ilvl": payload.min_tier_ilvl,
    });

    let updated_cfg = state.cfg.update_fn(|c| {
        if !c.price_patch_options.is_object() {
            c.price_patch_options = json!({});
        }
        if let Some(obj) = c.price_patch_options.as_object_mut() {
            let list = obj
                .entry("custom_affix_rules")
                .or_insert_with(|| json!([]))
                .as_array_mut();
            if let Some(arr) = list {
                let kw = rule_entry["keyword"].as_str().unwrap_or("");
                arr.retain(|x| {
                    let xk = x.get("keyword").and_then(|v| v.as_str()).unwrap_or("");
                    !x["stat_id"].as_str().unwrap_or("").is_empty() || normalize_affix_keyword(xk) != kw
                });
                arr.push(rule_entry.clone());
            }
        }
    })?;
    let _ = app.emit("config-updated", &updated_cfg);

    Ok(json!({
        "ok": true,
        "rule": rule_entry,
        "export": payload,
        "message": format!("已将「{}」加入补丁自定义词缀染色清单（{}），重打补丁即可生效！", rule_entry["label"].as_str().unwrap_or(""), rule_entry["color_hex"].as_str().unwrap_or(""))
    }))
}

// ============================================================================
// Pure-Rust Bridge Unit Tests (Track G)
// ============================================================================

#[cfg(test)]
mod tests {
    use super::*;
    use poe2lab_engines::filter_engine::{FilterAppearanceConfig, FilterPresetId, MarketRates};

    #[test]
    fn global_language_migration_skips_cn_and_backs_up_only_on_change() {
        let temp = tempfile::tempdir().unwrap();
        let root = temp.path().join("My Games");
        let dir = root.join("Path of Exile 2");
        let cn_dir = root.join("Path of Exile 2 TC");
        fs::create_dir_all(&dir).unwrap();
        fs::create_dir_all(&cn_dir).unwrap();
        let ini = dir.join("poe2_production_Config.ini");
        let tc = dir.join("poe2_production1_tc_Config.ini");
        let original = dir.join("poe2_production_Config.ini.poe2lab.language.orig.bak");
        let latest = dir.join("poe2_production_Config.ini.poe2lab.language.latest.bak");
        let raw = "\u{feff}[LANGUAGE]\nlanguage=ja-JP\n[UI]\nwidth=1920";
        let tw = raw.replace("ja-JP", "zh-TW");
        fs::write(&tc, raw).unwrap();
        fs::write(cn_dir.join("poe2_production_Config.ini"), raw).unwrap();
        assert!(!reset_game_language_to_english(&tc).unwrap());
        assert!(!migrate_global_ini_language(&tc, "native_zhtw").unwrap());
        assert!(!migrate_global_ini_language(&ini, "native_zhtw").unwrap());
        assert!(existing_global_inis([dir.clone(), cn_dir.clone()]).is_empty());
        fs::write(&ini, raw).unwrap();
        assert_eq!(existing_global_inis([dir.clone(), dir.clone(), cn_dir]).len(), 1);
        assert!(!migrate_global_ini_language(&ini, "ja_jp").unwrap());
        assert!(migrate_global_ini_language(&ini, "bad").is_err());
        assert!(!original.exists() && !latest.exists());
        assert!(migrate_global_ini_language(&ini, "native_zhtw").unwrap());
        assert_eq!(fs::read_to_string(&ini).unwrap(), tw);
        assert_eq!(fs::read_to_string(&original).unwrap(), raw);
        assert_eq!(fs::read_to_string(&latest).unwrap(), raw);
        assert!(reset_game_language_to_english(&ini).unwrap());
        assert_eq!(fs::read_to_string(&ini).unwrap(), raw.replace("ja-JP", "en"));
        assert_eq!(fs::read_to_string(&original).unwrap(), raw);
        assert_eq!(fs::read_to_string(&latest).unwrap(), tw);
        assert!(!reset_game_language_to_english(&ini).unwrap());
        assert_eq!(fs::read_to_string(&tc).unwrap(), raw);
        assert!(fs::read_dir(dir).unwrap().flatten().all(|e| !e.file_name().to_string_lossy().ends_with(".tmp")));
    }

    #[test]
    fn manual_prices_win_and_hidden_aliases_cannot_return_as_fallbacks() {
        let items = [
            json!({"name_cn":"法球","exalted":10,"aliases":["消耗品"]}),
            json!({"name_cn":"法球","exalted":7.5,"price_source":"custom_item"}),
            json!({"name_cn":"隐藏物品","suppressed":true,"aliases":["消耗品","法球"]}),
        ];
        let (prices, _) = build_price_lookup_from_snapshot(&items, 0.8, 0.4);
        assert_eq!(prices["法球"], 7.5);
        assert!(!prices.contains_key("消耗品"));
        assert_eq!(prices["混沌石"], 2.0);
    }

    #[test]
    fn gear_tint_respects_saved_opt_out_legacy_profiles_and_preset_modes() {
        use PatchPresetBundle::*;
        let setup = |preset, opts: Value, saved: Value| {
            let mut cfg = get_patch_preset_config(preset);
            configure_csd(&mut cfg.csd_config, &opts, &saved);
            let realm = if preset == CnZeroRenameV3 { "cn" } else { "global" };
            enforce_preset(&mut cfg, preset, realm).unwrap();
            cfg.csd_config
        };
        let empty = json!({});
        let legacy = json!({"include_affix_tiers": true});
        let on = json!({"include_gear_t1_t3": true, "csd_mode": "color_and_tag"});
        assert!(setup(StandardFull, json!({"csd_config":{"palette":"sunset"}}), empty.clone()).enable_gear_t1_t3);
        assert!(setup(Custom, empty.clone(), legacy.clone()).enable_gear_t1_t3);
        for disabled in [
            json!({"include_gear_t1_t3":false, "include_affix_tiers":true}),
            json!({"enable_gear_t1_t3":false, "include_affix_tiers":true}),
            json!({"csd_config":{"enable_gear_t1_t3":false}, "include_affix_tiers":true}),
            json!({"include_affix_tiers":false}),
        ] {
            assert!(!setup(StandardFull, empty.clone(), disabled.clone()).enable_gear_t1_t3);
            assert!(setup(Custom, on.clone(), disabled).enable_gear_t1_t3);
        }
        let cn = setup(CnZeroRenameV3, on.clone(), legacy.clone());
        assert!(cn.enable_gear_t1_t3 && cn.mode == CsdColorMode::ValueOnly);
        for preset in [Custom, CnZeroRenameV3, StandardFull] {
            for (value, mode) in [("value_only", CsdColorMode::ValueOnly), ("color_only", CsdColorMode::ValueOnly),
                ("line_only", CsdColorMode::LineOnly)] {
                assert_eq!(setup(preset, json!({"csd_mode": value}), empty.clone()).mode, mode);
            }
        }
        assert!(!setup(ZhOnly, on, legacy).enable_gear_t1_t3);
    }

    #[test]
    fn workshop_preserves_legacy_defaults_and_supports_selective_overrides() {
        let opts = json!({"include_map_hazards":false, "enable_reward_alerts":true,
            "csd_palette":"sunset", "custom_affix_rules":[],
            "csd_config":{"custom_affix_rules":[{"keyword":"最大生命"}]},
            "price_currency_config":{"marker":"tier","label_c":"混","style":"suffix"}});
        let mut csd = CsdPatchConfig::default();
        configure_csd(&mut csd, &opts, &Value::Null);
        assert!(csd.enable_reward_alerts && !csd.enable_map_hazards && !csd.enable_foretold_bounty_alerts);
        assert!(!csd.enable_negative_red_alerts && !csd.enable_sanctum_expedition_chest_monster);
        assert_eq!(csd.palette, "sunset");
        assert!(csd.custom_affix_rules.is_empty());
        let prices = parse_price_currency_config(&opts, &Value::Null);
        assert_eq!((prices.marker.as_str(), prices.label_c.as_str(), prices.style.as_str()), ("tier", "混", "suffix"));

        // Independent custom-affix master switch & per-rule enabled flag
        let rules = json!({
            "enable_custom_affix_rules": true,
            "custom_affix_rules": [
                {"keyword": "最大生命", "enabled": true},
                {"keyword": "移动速度", "enabled": false}
            ]
        });
        let mut csd_partial = CsdPatchConfig::default();
        configure_csd(&mut csd_partial, &rules, &Value::Null);
        assert_eq!(csd_partial.custom_affix_rules.len(), 1);
        assert_eq!(csd_partial.custom_affix_rules[0].keyword, "最大生命");

        let mut csd_off = CsdPatchConfig::default();
        configure_csd(
            &mut csd_off,
            &json!({"enable_custom_affix_rules": false, "gear_color_scheme": "category"}),
            &rules,
        );
        assert!(csd_off.custom_affix_rules.is_empty());
        assert_eq!(csd_off.gear_color_scheme, GearColorScheme::Category);

        let mut csd_tier = CsdPatchConfig::default();
        configure_csd(&mut csd_tier, &json!({"gear_color_scheme": "tier"}), &Value::Null);
        assert_eq!(csd_tier.gear_color_scheme, GearColorScheme::Tier);
    }

    #[test]
    fn compact_affix_catalog_keeps_original_ranks_after_level_filtering() {
        let res = affix_query_sync(AffixQuery {
            category: Some("Bows".into()),
            max_ilvl: Some(46),
            ..AffixQuery::default()
        });
        let physical = |side: &str| {
            res.families
                .iter()
                .find(|f| f.affix_type == side && f.mod_family == "LocalPhysicalDamagePercent")
                .unwrap()
        };
        let prefix = physical("prefix");
        assert_eq!(prefix.family_id, "Bows::prefix::LocalPhysicalDamagePercent");
        assert_eq!(
            prefix.tiers.iter().map(|t| t.tier_rank).collect::<Vec<_>>(),
            [4, 5, 6, 7, 8]
        );
        assert_eq!(physical("corrupted").tiers[0].tier_rank, 0);
    }

    #[test]
    fn affix_encyclopedia_loads_all_19940_compact_mods_and_exports() {
        let meta = affix_get_metadata_sync();
        assert_eq!(meta["ok"], true);
        let total = meta["total"].as_u64().unwrap_or(0);
        assert!(
            total >= 19000,
            "Expected >=19,000 real PoE2 1.0 mods loaded from poe2_affix_catalog.json, got {total}"
        );

        let res = affix_query_sync(AffixQuery {
            category: Some("Bows".into()),
            tags: vec!["物理".into()],
            ..AffixQuery::default()
        });
        assert!(res.total_matching_families >= 1);
        let first_fam = &res.families[0];

        let mkt = AffixEncyclopedia::export_to_market_search(first_fam, 0);
        assert_eq!(mkt.category_slug, "Bows");

        let clr = affix_export_color_sync(first_fam.family_id.clone(), "#FFD700".into()).unwrap();
        assert_eq!(clr.color_id, "#FFD700");
        assert_eq!(clr.category_slug, "Bows");
    }

    #[test]
    fn filter_metadata_compile_mp3_remap_and_voice_audition_work() {
        let meta = filter_get_metadata_sync();
        assert_eq!(meta["ok"], true);
        assert_eq!(meta["presets"].as_array().unwrap().len(), 8);
        assert_eq!(meta["themes"].as_array().unwrap().len(), 6);
        assert_eq!(meta["voice_packs"].as_array().unwrap().len(), 5);
        assert_eq!(meta["icon_shapes"].as_array().unwrap().len(), 12);

        // Compile and verify MP3 remapping matches bundled voice pack with ZERO errors & ZERO missing-sound warnings!
        let req = FilterCompileRequest {
            preset: FilterPresetId::EndgameMf5e,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates: MarketRates::default(),
            custom_rules: Vec::new(),
        };
        let mut compiled = compile_official_filter(&req);
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        assert!(compiled.filter_text.contains("poe2lab_divine.mp3"));
        assert!(!compiled.filter_text.contains(".wav"));

        let vp_dir = get_voice_pack_dir("xinglan_sweet").expect("xinglan_sweet dir must exist");
        let lint = lint_filter(&compiled.filter_text, get_filter_catalog(), Some(&vp_dir));
        assert!(lint.valid, "Expected 0 lint errors, got: {:?}", lint.diagnostics);
        assert_eq!(lint.warning_count, 0, "Expected 0 missing-sound warnings, got: {:?}", lint.diagnostics);

        // Audition real MP3 voice cue
        let aud = filter_audition_voice_cue_sync("xinglan_sweet".into(), "poe2lab_divine".into()).unwrap();
        assert_eq!(aud["ok"], true);
        assert_eq!(aud["mime"], "audio/mpeg");
        assert_eq!(aud["label_cn"], "神圣石");
        assert!(aud["data_url"].as_str().unwrap().starts_with("data:audio/mpeg;base64,"));
    }

    #[test]
    fn voice_pack_copy_installs_all_112_mp3s_cleanly() {
        let tmp = tempfile::tempdir().unwrap();
        let count = copy_voice_pack_mp3s("xinglan_sweet", tmp.path()).unwrap();
        assert_eq!(count, 112);
        assert!(tmp.path().join("poe2lab_divine.mp3").is_file());
        assert!(tmp.path().join("poe2lab_mirror.mp3").is_file());
        // Repeated deployment verifies existing clips and still reports 112.
        let count2 = copy_voice_pack_mp3s("xinglan_sweet", tmp.path()).unwrap();
        assert_eq!(count2, 112);
    }

    #[test]
    fn font_options_and_inspect_work_on_bundled_chillroundm() {
        let opts = font_list_options_sync().unwrap();
        assert_eq!(opts["ok"], true);
        let ofl = opts["ofl_presets"].as_array().unwrap();
        assert!(!ofl.is_empty());
        let chill_path = ofl[0]["path"].as_str().unwrap().to_string();

        let inspected = font_inspect_file_sync(chill_path).unwrap();
        assert_eq!(inspected["ok"], true);
        assert!(inspected["metrics"]["cjk_glyph_count"].as_u64().unwrap() > 5000);
    }

    #[test]
    fn expedition_text_never_selects_capture_and_model_reports_are_derived() {
        assert_eq!(expedition_model(None, None, None).unwrap(), None);
        assert_eq!(expedition_model(Some(false), Some(true), Some("local".into())).unwrap(), None);
        assert!(expedition_model(Some(true), None, Some("local".into())).is_err());
        assert!(expedition_model(Some(true), Some(true), None).is_err());
        assert_eq!(expedition_model(Some(true), Some(true), Some("local".into())).unwrap().as_deref(), Some("local"));
        let payload = json!({
            "remnants": [{"lines": ["怪物免疫火焰伤害"]}, {"id":"arbitrary", "lines":["复制符文怪物"], "x":100}],
            "runes": ["力量符文"],
        });
        let (cards, runes) = extract_vision_remnants_and_runes(&json!({"message":{"content":payload.to_string()}})).unwrap();
        assert_eq!(cards[0].id, "R1");
        assert_eq!(cards[1].id, "R2");
        assert_eq!(cards[1].x, 0);
        assert_eq!(runes, ["力量符文"]);
        assert!(extract_vision_remnants_and_runes(&json!({"message":{"content":"not a list"}})).is_err());
    }

    #[test]
    fn presets_and_expedition_catalogs_return_complete_payloads() {
        let vfx = vfx_get_presets();
        assert_eq!(vfx["bd_presets"].as_array().unwrap().len(), 16);

        let patch = patch_get_presets();
        assert_eq!(patch["presets"].as_array().unwrap().len(), 4);
        assert_eq!(patch["sailing_islands"].as_array().unwrap().len(), 20);
        assert_eq!(patch["short_commands"].as_array().unwrap().len(), 12);

        let exp = expedition_get_catalogs();
        assert_eq!(exp["islands"].as_array().unwrap().len(), 20);
        assert_eq!(exp["runes"].as_array().unwrap().len(), 33);
        assert!(exp["remnants"].as_array().unwrap().len() >= 20);
        assert!(!exp["bd_avoid_presets"].as_array().unwrap().is_empty());

        let rep = expedition_optimize_runes_sync(RuneAdvisorRequest {
            runes: vec!["强化".into(), "掉宝".into(), "升稀".into()],
            logbook_dig_sites: Some(5),
            island_id: Some("ExpeditionLogBook_Heath".into()),
        });
        assert_eq!(rep.overall_grade, "S");
    }

    #[test]
    fn sanitize_filename_blocks_traversal_and_adds_extension() {
        assert_eq!(
            sanitize_filter_filename(Some("../evil/my_filter"), "default.filter"),
            "__evil_my_filter.filter"
        );
        assert_eq!(
            sanitize_filter_filename(Some("PoE2Lab.filter"), "default.filter"),
            "PoE2Lab.filter"
        );
        assert_eq!(
            sanitize_filter_filename(None, "PoE2Lab_Official.filter"),
            "PoE2Lab_Official.filter"
        );
    }

    #[test]
    fn backup_enrichment_and_deletion_work() {
        let tmp = tempfile::tempdir().unwrap();
        let sub = tmp.path().join("bak_20261223");
        fs::create_dir_all(&sub).unwrap();
        fs::write(sub.join("_.index.bin"), b"test-index").unwrap();
        for protected in ["patch_state.json", "orig_index.bin"] {
            fs::write(tmp.path().join(protected), b"active").unwrap();
            assert!(delete_patch_backup(tmp.path(), protected).is_err());
            assert!(tmp.path().join(protected).is_file());
        }
        assert!(delete_patch_backup(tmp.path(), ".").is_err());
        assert!(delete_patch_backup(tmp.path(), "").is_err());

        let list = enrich_backups_with_timestamps(tmp.path());
        assert_eq!(list.len(), 1);
        assert_eq!(list[0]["name"], "bak_20261223");
        assert!(list[0]["modified_at"].as_str().is_some());

        assert!(delete_patch_backup(tmp.path(), "bak_20261223").unwrap());
        assert!(enrich_backups_with_timestamps(tmp.path()).is_empty());
    }

    #[test]
    fn presets_keep_invariants_with_stale_workshop_flags() {
        use PatchPresetBundle::*;
        let mut cfg = get_patch_preset_config(Custom);
        cfg.apply_zh_translation = false;
        cfg.cn_zero_rename_v3 = true;
        cfg.apply_price_labels = false;
        enforce_preset(&mut cfg, StandardFull, "global").unwrap();
        assert!(cfg.apply_zh_translation && cfg.apply_price_labels && !cfg.cn_zero_rename_v3);
        enforce_preset(&mut cfg, ZhOnly, "global").unwrap();
        assert!(cfg.apply_zh_translation && !cfg.apply_price_labels && !cfg.apply_icon_overhaul);
        assert!(qol_targets(&cfg.qol_config).is_empty());
        assert!(enforce_preset(&mut cfg, ZhOnly, "cn").is_err());
        assert!(enforce_preset(&mut cfg, ZhOnly, "unknown").is_err());
        assert!(enforce_preset(&mut cfg, CnZeroRenameV3, "global").is_err());
        let mut cfg = get_patch_preset_config(StandardFull);
        enforce_preset(&mut cfg, CnZeroRenameV3, "cn").unwrap();
        assert!(cfg.cn_zero_rename_v3 && !cfg.apply_price_labels && !cfg.apply_zh_translation);
        assert!(cfg.apply_icon_overhaul);
        cfg.qol_config.enable_npc_tags_and_talk = false;
        let targets = qol_targets(&cfg.qol_config);
        assert!(!targets.contains(&"npctalk") && !targets.contains(&"npcs"));
        assert!(targets.contains(&"chests"));
    }

    #[test]
    fn currency_settings_prefer_nested_values_and_read_legacy_configs() {
        let legacy = json!({"style": "prefix", "min_exalted": 1, "price_currency_cfg": {"label_e":"崇"}});
        let new = json!({"style": "prefix", "min_exalted": 1,
            "price_currency_config":{"style": "equals_suffix", "min_exalted": 8.5}});
        let merged = parse_price_currency_config(&new, &legacy);
        assert_eq!(merged.style, "equals_suffix");
        assert_eq!(merged.min_exalted, 8.5);
        assert_eq!(merged.label_e, "崇");
        let saved = parse_price_currency_config(&json!({}), &new);
        assert_eq!(saved.style, "equals_suffix");
        assert_eq!(saved.min_exalted, 8.5);
    }

    #[test]
    fn bundle_failure_messages_never_echo_source_names() {
        let result = poe2lab_engines::patch_engine::BundleToolResult {
            command: "inspect".into(), exit_code: 1,
            stdout: String::new(), stderr: "corrupt bundle: PRIVATE_ORIGIN".into(), parsed_json: None,
        };
        let (_, error, suggestion) = diagnose_bundle_tool_failure(&result, "体检");
        assert!(!format!("{error}{suggestion}").contains("PRIVATE_ORIGIN"));
    }

    #[test]
    fn lint_simulate_and_cn_trap_helpers_work_end_to_end() {
        let req = FilterCompileRequest {
            preset: FilterPresetId::EndgameMf5e,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates: MarketRates::default(),
            custom_rules: Vec::new(),
        };
        let mut compiled = compile_official_filter(&req);
        remap_compiled_voice_cues_to_mp3(&mut compiled);

        let lint = filter_lint_text_sync(compiled.filter_text.clone());
        assert!(lint.valid);
        assert_eq!(lint.error_count, 0);

        let sim = filter_simulate_drop_sync(
            compiled.filter_text.clone(),
            SimulatedDropItem {
                class: "Stackable Currency".into(),
                base_type: "Divine Orb".into(),
                rarity: "Normal".into(),
                item_level: 82,
                area_level: 82,
                drop_level: 1,
                quality: 0,
                sockets: 0,
                stack_size: 1,
                waystone_tier: 0,
                gem_level: 0,
                width: 1,
                height: 1,
                base_armour: 0,
                base_evasion: 0,
                base_energy_shield: 0,
                unidentified_item_tier: 0,
                identified: true,
                corrupted: false,
                twice_corrupted: false,
                mirrored: false,
                fractured: false,
                any_enchantment: false,
                is_vaal_unique: false,
                has_vaal_unique_mod: false,
                explicit_mods: Vec::new(),
            },
        );
        assert!(sim.matched);
        assert!(sim
            .alert_sound
            .as_deref()
            .unwrap_or("")
            .contains("poe2lab_divine.mp3"));

        // Verify WeGameFilters trap detection + migration in isolated temp docs dir
        let tmp = tempfile::tempdir().unwrap();
        let wg = tmp.path().join("WeGameFilters");
        fs::create_dir_all(&wg).unwrap();
        fs::write(wg.join("trapped.filter"), "\u{feff}Show\n    BaseType \"Divine Orb\"\n").unwrap();
        let env_before = detect_cn_filter_env(tmp.path());
        assert!(env_before.wegame_trap_detected);
        let migrated = migrate_cn_wegame_filters(tmp.path()).unwrap();
        assert_eq!(migrated.len(), 1);
        let written = fs::read(tmp.path().join("trapped.filter")).unwrap();
        assert!(!written.starts_with(&[0xEF, 0xBB, 0xBF]), "Migrated filter must be UTF-8 without BOM");
    }

    #[test]
    fn compiled_filter_drop_sounds_strictly_match_each_item_category() {
        use poe2lab_engines::filter_engine::{compile_filter_with_uniques, MarketRates};

        let mut rates = MarketRates {
            divine_to_exalted: 300.0,
            divine_to_chaos: 20.0,
            item_exalted_prices: HashMap::new(),
        };
        for (name, ex) in [
            ("Chaos Orb", 15.0),
            ("Exalted Orb", 1.0),
            ("Vaal Orb", 4.0),
            ("Orb of Alchemy", 1.2),
            ("Regal Orb", 1.1),
            ("Lesser Jeweller's Orb", 0.1),
            ("Greater Orb of Transmutation", 0.5),
            ("Scroll of Wisdom", 0.02),
            ("Breach Splinter", 0.5),
            ("Orb of Extraction", 50.0),
        ] {
            rates.item_exalted_prices.insert(name.into(), ex);
        }

        let req = FilterCompileRequest {
            preset: FilterPresetId::MidMaps,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates,
            custom_rules: Vec::new(),
        };
        let valuable_uniques = vec![
            "Heavy Belt".into(),
            "Stellar Amulet".into(),
            "Breach Tablet".into(),
            "Timeless Jewel".into(),
            "Ultimate Life Flask".into(),
        ];
        let mut compiled = compile_filter_with_uniques(&req, &valuable_uniques);
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        scope_filter_voices(&mut compiled, "xinglan_sweet");

        // Zero errors & zero missing-sound warnings against the real bundled voice pack!
        let vp_parent = get_voice_pack_dir("xinglan_sweet").unwrap();
        let tmp = tempfile::tempdir().unwrap();
        audio::deploy_referenced(&compiled.required_voice_files, tmp.path()).unwrap();
        let lint = lint_filter(&compiled.filter_text, get_filter_catalog(), Some(tmp.path()));
        assert!(lint.valid && lint.warning_count == 0, "vp={:?} diags={:?}", vp_parent, lint.diagnostics);

        let mk = |class: &str, base: &str, rarity: &str| SimulatedDropItem {
            class: class.into(),
            base_type: base.into(),
            rarity: rarity.into(),
            item_level: 82,
            area_level: 82,
            drop_level: 1,
            quality: 0,
            sockets: 0,
            stack_size: 1,
            waystone_tier: 0,
            gem_level: 0,
            width: 1,
            height: 1,
            base_armour: 0,
            base_evasion: 0,
            base_energy_shield: 0,
            unidentified_item_tier: 0,
            identified: true,
            corrupted: false,
            twice_corrupted: false,
            mirrored: false,
            fractured: false,
            any_enchantment: false,
            is_vaal_unique: false,
            has_vaal_unique_mod: false,
            explicit_mods: Vec::new(),
        };

        let check = |item: SimulatedDropItem, expected: &str| {
            let sim = simulate_drop(&compiled.filter_text, &item);
            let snd = sim.alert_sound.unwrap_or_default();
            assert!(
                snd.contains(expected),
                "drop {}/{} ({}) expected sound containing `{expected}`, got `{snd}` (rule={})",
                item.class, item.base_type, item.rarity, sim.final_rule_comment
            );
        };

        check(mk("Stackable Currency", "Mirror of Kalandra", "Normal"), "poe2lab_mirror.mp3");
        check(mk("Stackable Currency", "Divine Orb", "Normal"), "poe2lab_divine.mp3");
        check(mk("Stackable Currency", "Hinekora's Lock", "Normal"), "poe2lab_hinekora_lock.mp3");
        check(mk("Stackable Currency", "Origin Core", "Normal"), "poe2lab_boss_trophy.mp3");
        check(mk("Stackable Currency", "Aldur's Saga", "Normal"), "poe2lab_boss_trophy.mp3");
        check(mk("Stackable Currency", "Olroth's Saga", "Normal"), "poe2lab_boss_trophy.mp3");
        check(mk("Stackable Currency", "Orb of Annulment", "Normal"), "poe2lab_annul.mp3");
        check(mk("Stackable Currency", "Orb of Chance", "Normal"), "poe2lab_chance.mp3");
        check(mk("Stackable Currency", "Greater Chaos Orb", "Normal"), "poe2lab_greater_orb.mp3");
        check(mk("Stackable Currency", "Greater Jeweller's Orb", "Normal"), "poe2lab_greater_orb.mp3");
        check(mk("Stackable Currency", "Omen of Light", "Normal"), "poe2lab_omen_high.mp3");
        check(mk("Stackable Currency", "Sanguar Oil", "Normal"), "poe2lab_forgemark.mp3");
        check(mk("Stackable Currency", "Transcendent Alloy", "Normal"), "poe2lab_alloy_high.mp3");
        check(mk("Stackable Currency", "Orb of Extraction", "Normal"), "poe2lab_quality_currency.mp3");

        // Uniques split cleanly by equipment / tablet / jewel / flask
        check(mk("Belts", "Heavy Belt", "Unique"), "poe2lab_unique_high.mp3");
        check(mk("Amulets", "Stellar Amulet", "Unique"), "poe2lab_unique_high.mp3");
        check(mk("Tablet", "Breach Tablet", "Unique"), "poe2lab_tablet_unique.mp3");
        check(mk("Jewels", "Timeless Jewel", "Unique"), "poe2lab_jewel_unique.mp3");
        check(mk("Life Flasks", "Ultimate Life Flask", "Unique"), "poe2lab_unique_flask.mp3");
        check(mk("Rings", "Gold Ring", "Unique"), "poe2lab_unique_mid.mp3");

        // Waystones T16 vs T15
        let mut t16 = mk("Waystones", "Waystone (Tier 16)", "Normal");
        t16.waystone_tier = 16;
        check(t16, "poe2lab_waystone_t16.mp3");
        let mut t15 = mk("Waystones", "Waystone (Tier 15)", "Normal");
        t15.waystone_tier = 15;
        check(t15, "poe2lab_waystone_t15.mp3");

        // Gems Lv20 / Lv19 / Spirit / Support / Skill
        let mut g20 = mk("Uncut Skill Gems", "Uncut Skill Gem", "Normal");
        g20.item_level = 20;
        check(g20, "poe2lab_gem_20.mp3");
        let mut g19 = mk("Uncut Skill Gems", "Uncut Skill Gem", "Normal");
        g19.item_level = 19;
        check(g19, "poe2lab_gem_19.mp3");
        let mut g17_sp = mk("Uncut Spirit Gems", "Uncut Spirit Gem", "Normal");
        g17_sp.item_level = 17;
        check(g17_sp, "poe2lab_gem_spirit.mp3");

        // League classes, trials, socketables (no omen / soulcore leaks)
        check(mk("Tablet", "Delirium Tablet", "Normal"), "poe2lab_tablet.mp3");
        check(mk("Wombgifts", "Some Wombgift", "Normal"), "poe2lab_wombgift.mp3");
        check(mk("Map Fragments", "Simulacrum Splinter Fragment", "Normal"), "poe2lab_fragment.mp3");
        check(mk("Trial Coins", "Trial Coin", "Normal"), "poe2lab_barya.mp3");
        check(mk("Misc Map Items", "Inscribed Ultimatum", "Normal"), "poe2lab_ultimatum.mp3");
        check(mk("Misc Map Items", "Djinn Barya", "Normal"), "poe2lab_barya_high.mp3");
        check(mk("Augment", "Iron Rune", "Normal"), "poe2lab_rune.mp3");
        check(mk("Augment", "Soul Core of Zalatl", "Normal"), "poe2lab_soulcore_high.mp3");

        // Stackable low orbs (no "jewel" or "exalt" false alarms!)
        let mut ljo = mk("Stackable Currency", "Lesser Jeweller's Orb", "Normal");
        ljo.stack_size = 15;
        check(ljo, "poe2lab_quality_currency.mp3");
        let mut spl = mk("Stackable Currency", "Breach Splinter", "Normal");
        spl.stack_size = 4;
        check(spl, "poe2lab_splinter.mp3");
        let mut wis = mk("Stackable Currency", "Scroll of Wisdom", "Normal");
        wis.stack_size = 60;
        check(wis, "PlayAlertSound 4");

        // Rare jewellery, Unidentified Tier 3, Quality/Socket salvage
        check(mk("Rings", "Ruby Ring", "Rare"), "poe2lab_rare_t3.mp3");
        let mut unid3 = mk("Body Armours", "Some Armour", "Rare");
        unid3.identified = false;
        unid3.unidentified_item_tier = 3;
        check(unid3, "poe2lab_rare_t3.mp3");
        let mut qual = mk("Body Armours", "Some Armour", "Normal");
        qual.quality = 16;
        check(qual, "poe2lab_exceptional_qual.mp3");
        let mut sock = mk("Body Armours", "Some Armour", "Normal");
        sock.sockets = 2;
        check(sock, "poe2lab_exceptional_2s.mp3");
    }

    #[test]
    fn unique_price_settings_override_threshold_format_and_color_independently() {
        let base_cfg = parse_price_currency_config(&json!({"min_exalted": 1.0, "style": "equals_suffix"}), &Value::Null);
        let base_th = compute_price_color_thresholds(&[5.0, 20.0, 300.0, 3000.0], 300.0, 20.0, None);

        // Disabled -> inherits base seamlessly
        let (is_custom, u_cfg, u_hide, u_th) =
            parse_unique_price_settings(&json!({"unique_price_custom": false}), &Value::Null, &base_cfg, false, &base_th);
        assert!(!is_custom);
        assert_eq!(u_cfg.min_exalted, 1.0);
        assert!(!u_hide);
        assert_eq!(u_th.palette, base_th.palette);

        // Enabled -> overrides min_exalted, style, marker, hide_1c, and custom HEX color independently!
        let opts = json!({
            "unique_price_custom": true,
            "unique_hide_1c": true,
            "unique_price_color": "#ff9f43",
            "unique_price_currency_config": {
                "enable_d": true,
                "enable_c": true,
                "enable_e": false,
                "d_min_d": 0.5,
                "c_min_c": 2.0,
                "label_d": "神",
                "label_c": "混",
                "style": "prefix",
                "marker": "star",
                "min_exalted": 50.0
            }
        });
        let (is_custom, u_cfg, u_hide, u_th) =
            parse_unique_price_settings(&opts, &Value::Null, &base_cfg, false, &base_th);
        assert!(is_custom);
        assert_eq!(u_cfg.min_exalted, 50.0);
        assert_eq!(u_cfg.style, "prefix");
        assert_eq!(u_cfg.marker, "star");
        assert!(!u_cfg.enable_e);
        assert!(u_hide);
        assert!(u_th.palette.values().all(|c| c == "#FF9F43"));

        // Verify low-value unique (10E < 50E) stays untagged while high-value unique (600E = 2神) gets standalone format & color!
        let low_u = format_item_price_name_v2("漫游之履", Some("Wanderlust"), 10.0, &u_th, &u_cfg, u_hide, false);
        assert_eq!(low_u, "漫游之履");
        let high_u = format_item_price_name_v2("猎首", Some("Headhunter"), 600.0, &u_th, &u_cfg, u_hide, false);
        assert!(high_u.contains("[<rgb(255,159,67)>{★2神}] 猎首"), "got: {high_u}");
    }
}
