//! Tauri v2 Engine Bridge — Exposes all 5 Pure-Rust PoE2 Lab 1.0 Domain Engines
//! (`filter_engine`, `font_vfx_engine`, `patch_engine`, `expedition_advisor`, `affix_encyclopedia`)
//! over clean camelCase Tauri IPC commands with streaming `"patch-progress"` & `"expedition-result"` events.

use crate::config::{find_resource_file, APP_NAME};
use crate::game_detect::{
    classify_poe2_dir_detail, classify_poe2_dir_realm, detect_poe2_installations, is_poe2_running,
};
use crate::AppState;
use base64::Engine as _;
use chrono::{DateTime, Utc};
use poe2lab_engines::affix_encyclopedia::{
    AffixEncyclopedia, AffixFamilySummary, AffixQuery, AffixQueryResponse, AffixRecord,
    AffixSource, AttributeVariant, CustomAffixColorExportPayload, MarketSearchExportPayload,
};
use poe2lab_engines::expedition_advisor::{
    analyze_expedition_board, build_expedition_vision_payload, capture_screen_png_bytes,
    expedition_33_runes_catalog, expedition_remnant_catalog, optimize_expedition_runes,
    parse_expedition_ocr_text, DetectedRemnantCard, ExpeditionBoardPlan, ExpeditionBoardRequest,
    ExpeditionPriorityMode, RuneAdvisorReport, RuneAdvisorRequest,
};
use poe2lab_engines::filter_engine::{
    compile_official_filter, default_tiers_for_theme, detect_cn_filter_env,
    import_external_filter, lint_filter, list_filter_presets, list_filter_themes,
    list_voice_packs, migrate_cn_wegame_filters, simulate_drop, CnFilterEnvReport,
    CompiledFilterResult, DropSimulationResult, FilterCatalog, FilterCompileRequest,
    FilterThemeId, FilterTierId, ImportUpgradeOptions, ImportedFilterReport, LintReport,
    SimulatedDropItem, OFFICIAL_EFFECT_COLORS, OFFICIAL_ICON_SHAPES,
};
use poe2lab_engines::font_vfx_engine::{
    apply_poe2_ini_perf, builtin_poe2_t2s_char_map, compile_vfx_staging, detect_poe2_ini_paths,
    enumerate_windows_fonts, is_vfx_path_safe, list_vfx_bd_presets,
    load_t2s_char_map_from_glossary, parse_font_info, patch_uisettings_xml,
    remap_ttf_traditional_to_simplified, restore_poe2_ini_backup, IniPatchReport, IniPerfPreset,
    Poe2IniPerfConfig, UiSettingsFontPatchConfig, VfxStagingConfig,
};
use poe2lab_engines::patch_engine::{
    apply_qol_datc64_patch, build_isolated_tablet_resources, compute_price_color_thresholds,
    delete_patch_backup, format_item_price_name, get_patch_preset_config, list_patch_backups,
    patch_csd_content, redirect_tablet_inherits_in_baseitems, reset_game_language_to_english,
    sailing_islands_catalog, short_slash_commands, stamp_icon_dds_and_header,
    strip_price_tags_surgically, BundleToolClient, CsdColorMode, CsdPatchConfig, Datc64Table,
    PatchBundleConfig, PatchPresetBundle, PriceColorThresholds, ProceduralStampKind,
    ProceduralStampSpec, QolPackConfig,
};
use regex::Regex;
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Emitter, State};

// ============================================================================
// Lazily-Cached Domain Assets (FilterCatalog, VoiceManifest, AffixEncyclopedia)
// ============================================================================

static FILTER_CATALOG_CACHE: OnceLock<FilterCatalog> = OnceLock::new();
static VOICE_MANIFEST_CACHE: OnceLock<Value> = OnceLock::new();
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

    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    candidates.push(manifest_dir.join("resources").join(rel_dir));
    candidates.push(manifest_dir.join(rel_dir));

    if let Some(repo_root) = manifest_dir.parent().and_then(|p| p.parent()) {
        candidates.push(repo_root.join("overlay_desktop").join("assets").join(rel_dir));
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

fn get_voice_manifest() -> &'static Value {
    VOICE_MANIFEST_CACHE.get_or_init(|| {
        find_resource_file("voice_packs/voice_packs_manifest.json")
            .and_then(|p| fs::read_to_string(p).ok())
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .unwrap_or_else(|| json!({ "schema_version": 1, "packs": [], "cues": {} }))
    })
}

fn get_voice_pack_dir(pack_id: &str) -> Option<PathBuf> {
    let clean = sanitize_single_segment(pack_id)?;
    find_resource_dir(&format!("voice_packs/{clean}"))
}

fn sanitize_single_segment(raw: &str) -> Option<String> {
    let s = raw.trim();
    if s.is_empty()
        || s.contains("..")
        || s.contains('/')
        || s.contains('\\')
        || s.contains(':')
    {
        return None;
    }
    Some(s.to_string())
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
    if let Some(raw) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
        if Path::new(raw).is_dir() {
            return Ok(raw.to_string());
        }
        return Err(format!("指定的游戏目录不存在：{raw}"));
    }
    let c = state.cfg.get();
    let realm_pref = if c.realm == "cn" {
        [
            c.poe2_game_dir_cn.as_str(),
            c.poe2_game_dir.as_str(),
            c.poe2_game_dir_global.as_str(),
        ]
    } else {
        [
            c.poe2_game_dir_global.as_str(),
            c.poe2_game_dir.as_str(),
            c.poe2_game_dir_cn.as_str(),
        ]
    };
    for cand in realm_pref {
        let s = cand.trim();
        if !s.is_empty() && Path::new(s).is_dir() {
            return Ok(s.to_string());
        }
    }
    let detected = detect_poe2_installations(&[]);
    if let Some(inst) = detected.iter().find(|i| i.realm == c.realm) {
        return Ok(inst.path.clone());
    }
    if let Some(first) = detected.into_iter().next() {
        return Ok(first.path);
    }
    Err("未检测到《流放之路 2》游戏目录，请先在设置或工坊中手动选择游戏安装目录。".to_string())
}

fn get_bundle_tool_exe() -> Result<PathBuf, String> {
    find_resource_file("poe2lab_bundle_tool.exe")
        .ok_or_else(|| "缺少核心组件 poe2lab_bundle_tool.exe，请检查安装包资源完整性。".to_string())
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

fn make_temp_work_dir(prefix: &str) -> Result<PathBuf, String> {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0);
    let pid = std::process::id();
    let dir = std::env::temp_dir().join(format!("poe2lab_{prefix}_{pid}_{ts}"));
    fs::create_dir_all(&dir).map_err(|e| format!("创建临时工作目录失败：{e}"))?;
    Ok(dir)
}

// ============================================================================
// Voice Pack MP3 Cue Mapper (aligns compiler output with all 112 bundled MP3s)
// ============================================================================

/// Selects the most accurate flat ASCII `poe2lab_*.mp3` filename from the 112-cue voice pack
/// based on rule context (comment + BaseType/Class lines) and fallback tier tag (`t0`..`map`).
fn pick_mp3_cue_for_rule(block_text: &str, fallback_tier_short: &str) -> &'static str {
    let low = block_text.to_ascii_lowercase();
    if low.contains("divine orb") {
        return "poe2lab_divine.mp3";
    }
    if low.contains("mirror of kalandra") || low.contains("mirror shard") {
        return "poe2lab_mirror.mp3";
    }
    if low.contains("hinekora's lock") {
        return "poe2lab_hinekora_lock.mp3";
    }
    if low.contains("perfect jeweller") {
        return "poe2lab_perfect_jeweller.mp3";
    }
    if low.contains("perfect chaos") {
        return "poe2lab_perfect_chaos.mp3";
    }
    if low.contains("perfect exalted") {
        return "poe2lab_perfect_exalt.mp3";
    }
    if low.contains("fracturing orb") {
        return "poe2lab_fracture.mp3";
    }
    if low.contains("orb of annulment") {
        return "poe2lab_annul.mp3";
    }
    if low.contains("chaos orb") {
        return "poe2lab_chaos.mp3";
    }
    if low.contains("exalted orb") {
        return "poe2lab_exalt.mp3";
    }
    if low.contains("vaal orb") {
        return "poe2lab_vaal.mp3";
    }
    if low.contains("orb of chance") {
        return "poe2lab_chance.mp3";
    }
    if low.contains("orb of alchemy") {
        return "poe2lab_alchemy.mp3";
    }
    if low.contains("regal orb") {
        return "poe2lab_regal.mp3";
    }
    if low.contains("gemcutter") {
        return "poe2lab_gcp.mp3";
    }
    if low.contains("twicecorrupted") && low.contains("unique") {
        return "poe2lab_double_corrupt_unique.mp3";
    }
    if low.contains("twicecorrupted") {
        return "poe2lab_double_corrupt.mp3";
    }
    if low.contains("isvaalunique") || low.contains("hasvaaluniquemod") {
        return "poe2lab_vaal_unique.mp3";
    }
    if low.contains("forgemark") || low.contains("sanguar") {
        return if fallback_tier_short == "t0" {
            "poe2lab_forgemark_t0.mp3"
        } else {
            "poe2lab_forgemark.mp3"
        };
    }
    if low.contains("omen") {
        return match fallback_tier_short {
            "t0" => "poe2lab_omen_t0.mp3",
            "t1" => "poe2lab_omen_high.mp3",
            _ => "poe2lab_omen.mp3",
        };
    }
    if low.contains("waystone") {
        if low.contains("tier >= 16") || low.contains("tier 16") || low.contains("t16") {
            return "poe2lab_waystone_t16.mp3";
        }
        if low.contains("tier >= 15") || low.contains("tier 15") || low.contains("t15") {
            return "poe2lab_waystone_t15.mp3";
        }
        return "poe2lab_waystone_high.mp3";
    }
    if low.contains("logbook") {
        return "poe2lab_logbook.mp3";
    }
    if low.contains("tablet") {
        return if low.contains("unique") {
            "poe2lab_tablet_unique.mp3"
        } else {
            "poe2lab_tablet_high.mp3"
        };
    }
    if low.contains("pinnacle") || low.contains("reliquary") || low.contains("audience with the king") {
        return "poe2lab_pinnacle_key.mp3";
    }
    if low.contains("lineage") {
        return "poe2lab_lineage_high.mp3";
    }
    if low.contains("catalyst") {
        return "poe2lab_catalyst_high.mp3";
    }
    if low.contains("wombgift") {
        return "poe2lab_wombgift.mp3";
    }
    if low.contains("alloy") {
        return "poe2lab_alloy_high.mp3";
    }
    if low.contains("essence") {
        return if low.contains("perfect") {
            "poe2lab_essence_perfect.mp3"
        } else {
            "poe2lab_essence_greater.mp3"
        };
    }
    if low.contains("soul core") {
        return "poe2lab_soulcore_high.mp3";
    }
    if low.contains("liquid ") || low.contains("emotion") {
        return "poe2lab_emotion_high.mp3";
    }
    if low.contains("jewel") {
        return if low.contains("unique") {
            "poe2lab_jewel_unique.mp3"
        } else {
            "poe2lab_jewel_high.mp3"
        };
    }
    if low.contains("unidentifieditemtier >= 5") {
        return "poe2lab_rare_t5.mp3";
    }
    if low.contains("unidentifieditemtier >= 4") {
        return "poe2lab_rare_t4.mp3";
    }
    if low.contains("fractureditem") {
        return "poe2lab_base_fractured.mp3";
    }
    if low.contains("quest items") {
        return "poe2lab_quest.mp3";
    }

    match fallback_tier_short {
        "t0" => "poe2lab_divine.mp3",
        "t1" => "poe2lab_perfect_exalt.mp3",
        "t2" => "poe2lab_chaos.mp3",
        "t3" => "poe2lab_exalt.mp3",
        "unique" => "poe2lab_unique_high.mp3",
        "craft" => "poe2lab_base_82.mp3",
        "map" => "poe2lab_waystone_t15.mp3",
        _ => "poe2lab_exalt.mp3",
    }
}

/// Rewrites placeholder `poe2lab_v_<pack>_<tier>.wav` sound directives emitted by `compile_official_filter`
/// to real bundled flat-ASCII `poe2lab_*.mp3` cues and updates `required_voice_files`.
fn remap_compiled_voice_cues_to_mp3(compiled: &mut CompiledFilterResult) {
    let re_wav = Regex::new(
        r#"^(\s*CustomAlertSoundOptional\s+)"poe2lab_v_[a-z0-9_]+_(t0|t1|t2|t3|unique|craft|map|low)\.wav"(\s+\d+.*)$"#,
    )
    .unwrap();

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
                let tier_short = &caps[2];
                let mp3 = pick_mp3_cue_for_rule(&joined, tier_short);
                used.insert(mp3.to_string());
                *line = format!("{}\"{}\"{}", &caps[1], mp3, &caps[3]);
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

/// Copies all 112 flat-ASCII `poe2lab_*.mp3` files for `pack_id` into `dest_dir`.
/// Uses a `.poe2lab_voice_pack` marker so reinstalling the exact same voice pack skips
/// redundant 112-file Windows Defender scans (completes in ~1ms instead of 5–15s).
fn copy_voice_pack_mp3s(pack_id: &str, dest_dir: &Path) -> Result<usize, String> {
    let vp = pack_id.trim();
    if vp.is_empty() || vp.eq_ignore_ascii_case("builtin") || vp.eq_ignore_ascii_case("none") {
        return Ok(0);
    }
    let src_dir = get_voice_pack_dir(vp)
        .ok_or_else(|| format!("未找到语音包资源目录：{vp}"))?;
    fs::create_dir_all(dest_dir)
        .map_err(|e| format!("无法创建过滤安装目录 {}：{e}", dest_dir.display()))?;

    let marker_path = dest_dir.join(".poe2lab_voice_pack");
    if let Ok(marker_txt) = fs::read_to_string(&marker_path) {
        if let Some((saved_pack, saved_cnt_str)) = marker_txt.trim().split_once(':') {
            if saved_pack == vp {
                if let Ok(saved_cnt) = saved_cnt_str.parse::<usize>() {
                    if saved_cnt >= 100
                        && dest_dir.join("poe2lab_divine.mp3").is_file()
                        && dest_dir.join("poe2lab_mirror.mp3").is_file()
                        && dest_dir.join("poe2lab_exalt.mp3").is_file()
                    {
                        return Ok(saved_cnt);
                    }
                }
            }
        }
    }

    let mut copied = 0usize;
    let rd = fs::read_dir(&src_dir)
        .map_err(|e| format!("读取语音包目录失败 {}：{e}", src_dir.display()))?;
    for ent in rd.flatten() {
        let src = ent.path();
        if !src.is_file() {
            continue;
        }
        let is_mp3 = src
            .extension()
            .and_then(|e| e.to_str())
            .map(|e| e.eq_ignore_ascii_case("mp3"))
            .unwrap_or(false);
        if !is_mp3 {
            continue;
        }
        if let Some(fname) = src.file_name() {
            let dst = dest_dir.join(fname);
            fs::copy(&src, &dst)
                .map_err(|e| format!("复制语音文件 {} 失败：{e}", dst.display()))?;
            copied += 1;
        }
    }
    let _ = fs::write(&marker_path, format!("{vp}:{copied}"));
    Ok(copied)
}

fn enrich_filter_request_with_market_snap(
    snap: &crate::market_client::MarketUpdatedPayload,
    req: &mut FilterCompileRequest,
) {
    if req.rates.divine_to_exalted <= 0.0 {
        req.rates.divine_to_exalted = snap.d2e.max(20.0);
    }
    if req.rates.divine_to_chaos <= 0.0 {
        req.rates.divine_to_chaos = snap.d2c.max(1.0);
    }
    if req.rates.item_exalted_prices.is_empty() {
        for it in &snap.items {
            if let (Some(en), Some(ex)) = (
                it.get("name_en").and_then(|v| v.as_str()),
                it.get("exalted").and_then(|v| v.as_f64()),
            ) {
                if !en.is_empty() && ex > 0.0 && ex.is_finite() {
                    req.rates.item_exalted_prices.insert(en.to_string(), ex);
                }
            }
        }
    }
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
    let voice_on = {
        let vp = req.appearance.voice_pack_id.trim();
        !vp.is_empty() && !vp.eq_ignore_ascii_case("builtin") && !vp.eq_ignore_ascii_case("none")
    };

    specs
        .into_iter()
        .map(|(tier, label, sample, mp3)| {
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
                "voice_cue": if voice_on && !mp3.is_empty() { Some(mp3.trim_end_matches(".mp3")) } else { None },
                "voice_file": if voice_on && !mp3.is_empty() { Some(mp3) } else { None },
                "builtin_sound_id": ta.builtin_sound_id,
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
pub async fn filter_compile_preview(
    state: State<'_, AppState>,
    mut request: FilterCompileRequest,
) -> Result<Value, String> {
    let market = state.market.clone();
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let snap = market.build_effective_snapshot(None);
        enrich_filter_request_with_market_snap(&snap, &mut request);
        let mut compiled = compile_official_filter(&request);
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        let sound_dir = get_voice_pack_dir(&request.appearance.voice_pack_id);
        let lint = lint_filter(&compiled.filter_text, get_filter_catalog(), sound_dir.as_deref());
        let preview_tiers = build_preview_tiers(&request);
        Ok(json!({
            "compiled": compiled,
            "lint": lint,
            "preview_tiers": preview_tiers
        }))
    })
    .await
    .map_err(|e| format!("编译过滤预览线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_install_to_game(
    state: State<'_, AppState>,
    mut request: FilterCompileRequest,
    filename: Option<String>,
    install_voice_pack: Option<bool>,
    volume_boost_db: Option<f64>,
) -> Result<Value, String> {
    let market = state.market.clone();
    let cfg_store = state.cfg.clone();
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let snap = market.build_effective_snapshot(None);
        enrich_filter_request_with_market_snap(&snap, &mut request);
        if let Some(db) = volume_boost_db {
            if db.is_finite() && db.abs() > 0.01 {
                let gain = 10.0_f64.powf(db.clamp(-12.0, 12.0) / 20.0);
                let scaled = (request.appearance.sound_volume as f64 * gain).round().clamp(10.0, 300.0);
                request.appearance.sound_volume = scaled as u16;
            }
        }

        let mut compiled = compile_official_filter(&request);
        remap_compiled_voice_cues_to_mp3(&mut compiled);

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
        let filter_path = docs_dir.join(&clean_name);

        // Strictly UTF-8 WITHOUT BOM
        fs::write(&filter_path, clean_text.as_bytes())
            .map_err(|e| format!("写入过滤文件失败 {}：{e}", filter_path.display()))?;

        let voice_pack_id = request.appearance.voice_pack_id.trim().to_string();
        let voice_files_copied = if install_voice_pack.unwrap_or(true) {
            copy_voice_pack_mp3s(&voice_pack_id, &docs_dir)?
        } else {
            0
        };

        let lint = lint_filter(clean_text, get_filter_catalog(), Some(&docs_dir));
        let cn_env = detect_cn_filter_env(&docs_dir);

        let _ = cfg_store.update_fn(|c| {
            c.filter_preset_id = request.preset.id_str().to_string();
            c.filter_theme_id = request.appearance.theme.id_str().to_string();
            c.filter_voice_pack = voice_pack_id.clone();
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
            "message": msg
        }))
    })
    .await
    .map_err(|e| format!("安装过滤规则线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_import_external(
    file_path: String,
    options: Option<ImportUpgradeOptions>,
) -> Result<ImportedFilterReport, String> {
    tokio::task::spawn_blocking(move || -> Result<ImportedFilterReport, String> {
        let path = Path::new(file_path.trim());
        if !path.is_file() {
            return Err(format!("找不到要导入的过滤文件：{}", file_path));
        }
        let bytes = fs::read(path).map_err(|e| format!("读取过滤文件失败：{e}"))?;
        let source_name = path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("imported.filter");
        let opts = options.unwrap_or_default();
        let mut report = import_external_filter(&bytes, source_name, &opts)?;

        // If restyling applied a PoE2 Lab voice pack, remap `.wav` placeholders to real `.mp3` cues
        if opts.restyle_appearance.is_some() {
            let mut dummy = CompiledFilterResult {
                preset: poe2lab_engines::filter_engine::FilterPresetId::EndgameMf5e,
                theme: FilterThemeId::ObsidianGold,
                filter_text: std::mem::take(&mut report.upgraded_filter_text),
                rule_count: report.total_rules,
                required_voice_files: Vec::new(),
                dynamic_cutoff_exalted: 0.0,
            };
            remap_compiled_voice_cues_to_mp3(&mut dummy);
            report.upgraded_filter_text = dummy.filter_text;
        }
        Ok(report)
    })
    .await
    .map_err(|e| format!("导入外部过滤线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_save_imported(
    filter_text: String,
    filename: String,
    voice_pack_id: Option<String>,
) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let docs_dir = resolve_poe2_docs_dir();
        fs::create_dir_all(&docs_dir)
            .map_err(|e| format!("无法创建 PoE2 过滤目录 {}：{e}", docs_dir.display()))?;
        let clean_name = sanitize_filter_filename(Some(&filename), "PoE2Lab_Imported.filter");
        let filter_path = docs_dir.join(&clean_name);
        let clean_text = filter_text.trim_start_matches('\u{feff}');
        fs::write(&filter_path, clean_text.as_bytes())
            .map_err(|e| format!("保存导入过滤失败：{e}"))?;

        let voice_files_copied = if let Some(ref vp) = voice_pack_id {
            copy_voice_pack_mp3s(vp, &docs_dir)?
        } else {
            0
        };
        let lint = lint_filter(clean_text, get_filter_catalog(), Some(&docs_dir));
        Ok(json!({
            "ok": true,
            "filter_path": filter_path.to_string_lossy().into_owned(),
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
    item: SimulatedDropItem,
) -> Result<DropSimulationResult, String> {
    tokio::task::spawn_blocking(move || filter_simulate_drop_sync(filter_text, item))
        .await
        .map_err(|e| e.to_string())
}

pub fn filter_audition_voice_cue_sync(pack_id: String, cue_id: String) -> Result<Value, String> {
    let clean_pack = sanitize_single_segment(&pack_id)
        .ok_or_else(|| format!("非法语音包名称：{pack_id}"))?;
    let raw_cue = cue_id
        .trim()
        .strip_suffix(".mp3")
        .or_else(|| cue_id.trim().strip_suffix(".MP3"))
        .unwrap_or(cue_id.trim());
    let clean_cue = sanitize_single_segment(raw_cue)
        .ok_or_else(|| format!("非法语音条目名称：{cue_id}"))?;

    let rel_path = format!("voice_packs/{clean_pack}/{clean_cue}.mp3");
    let mp3_path = find_resource_file(&rel_path)
        .ok_or_else(|| format!("未找到试听音频文件：{rel_path}"))?;
    let bytes = fs::read(&mp3_path).map_err(|e| format!("读取音频失败：{e}"))?;
    let b64 = base64::engine::general_purpose::STANDARD.encode(&bytes);

    let manifest = get_voice_manifest();
    let label_cn = manifest
        .get("cues")
        .and_then(|c| c.get(&clean_cue))
        .and_then(|entry| entry.get("label_cn"))
        .and_then(|v| v.as_str())
        .unwrap_or(&clean_cue)
        .to_string();

    Ok(json!({
        "ok": true,
        "pack_id": clean_pack,
        "cue_id": clean_cue,
        "mime": "audio/mpeg",
        "data_url": format!("data:audio/mpeg;base64,{b64}"),
        "label_cn": label_cn,
        "size_bytes": bytes.len()
    }))
}

#[tauri::command]
pub async fn filter_audition_voice_cue(pack_id: String, cue_id: String) -> Result<Value, String> {
    tokio::task::spawn_blocking(move || filter_audition_voice_cue_sync(pack_id, cue_id))
        .await
        .map_err(|e| format!("语音试听线程异常：{e}"))?
}

#[tauri::command]
pub async fn filter_detect_cn_env() -> Result<CnFilterEnvReport, String> {
    tokio::task::spawn_blocking(|| detect_cn_filter_env(&resolve_poe2_docs_dir()))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn filter_migrate_wegame_trap() -> Result<Value, String> {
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
                "已成功将 {} 个过滤/音频文件迁移至 PoE2 文档根目录（UTF-8 无 BOM）。",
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
                "description": "保持《流放之路 2》原始客户端字体与字号，零修改。"
            },
            {
                "id": "cn_serif",
                "name": "国服经典宋体/黑体混排 (官方兼容)",
                "description": "使用国际服汉化内置简体字库方案，兼容所有标点与词缀图标。"
            }
        ]);

        let mut ofl_presets = Vec::new();
        if let Some(ref p) = chill_path {
            let size_bytes = fs::metadata(p).map(|m| m.len()).unwrap_or(0);
            ofl_presets.push(json!({
                "id": "chill_round_m",
                "name": "寒蝉全圆体 (ChillRoundM · SIL OFL 1.1)",
                "license": "SIL Open Font License 1.1 (100% 免费商用/内置)",
                "path": p.to_string_lossy().into_owned(),
                "size_bytes": size_bytes,
                "supports_dynamic_t2s_cmap": true,
                "metrics": chill_metrics,
                "description": "圆润清晰高可读性简体中文字体，已内置于客户端，支持一键动态 cmap 繁转简。"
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

fn collect_extracted_files_recursive(
    root: &Path,
    cur: &Path,
    out: &mut BTreeMap<String, Vec<u8>>,
) {
    let Ok(rd) = fs::read_dir(cur) else {
        return;
    };
    for ent in rd.flatten() {
        let p = ent.path();
        if p.is_dir() {
            collect_extracted_files_recursive(root, &p, out);
        } else if p.is_file() {
            if let Ok(rel) = p.strip_prefix(root) {
                let vpath = rel.to_string_lossy().replace('\\', "/").to_ascii_lowercase();
                if vpath.starts_with("_poe2lab_") {
                    continue;
                }
                if let Ok(bytes) = fs::read(&p) {
                    out.insert(vpath, bytes);
                }
            }
        }
    }
}

#[tauri::command]
pub async fn vfx_apply_patch(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    config: VfxStagingConfig,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先完全退出游戏后再应用特效精简补丁！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        emit_patch_progress(&app_bg, 5, "vfx_scan", "扫描可安全精简的 .ao / .pet / .env 特效路径...", "running");
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);

        // Determine target prefixes from selected BD presets (plus environment settings if enabled)
        let bd_presets = list_vfx_bd_presets();
        let mut prefixes: Vec<String> = if config.enabled_bd_presets.is_empty() {
            vec!["metadata/effects/spells/".to_string()]
        } else {
            bd_presets
                .into_iter()
                .filter(|p| config.enabled_bd_presets.contains(&p.id))
                .flat_map(|p| p.target_path_prefixes)
                .collect()
        };
        let env_any = config.env_config.disable_screenspace_fog
            || config.env_config.disable_clouds
            || config.env_config.disable_player_environment_ao
            || config.env_config.disable_rain
            || config.env_config.disable_directional_shadows
            || config.env_config.disable_global_illumination;
        if env_any {
            prefixes.push("metadata/environmentsettings/".to_string());
        }
        prefixes.sort();
        prefixes.dedup();

        let mut candidate_paths: Vec<String> = Vec::new();
        for pfx in &prefixes {
            let res = client.list_paths(Some(pfx), |_| {})?;
            if let Some(arr) = res
                .parsed_json
                .as_ref()
                .and_then(|v| v.get("paths"))
                .and_then(|v| v.as_array())
            {
                for item in arr {
                    if let Some(vp) = item.as_str() {
                        let low = vp.replace('\\', "/").to_ascii_lowercase();
                        if is_vfx_path_safe(&low)
                            && (low.ends_with(".ao") || low.ends_with(".pet") || low.ends_with(".env"))
                        {
                            candidate_paths.push(low);
                        }
                    }
                }
            }
        }
        candidate_paths.sort();
        candidate_paths.dedup();
        if candidate_paths.len() > 2500 {
            candidate_paths.truncate(2500);
        }

        if candidate_paths.is_empty() {
            emit_patch_progress(&app_bg, 100, "vfx_done", "未在客户端索引中匹配到目标特效路径。", "done");
            return Ok(json!({
                "ok": false,
                "error": "未匹配到符合条件的技能/环境特效路径，请检查游戏目录或勾选对应 BD 技能预设。"
            }));
        }

        let work_dir = make_temp_work_dir("vfx")?;
        let extract_dir = work_dir.join("extract");
        let stage_dir = work_dir.join("stage");

        emit_patch_progress(
            &app_bg,
            25,
            "vfx_extract",
            &format!("正在提取 {} 个原始特效文件...", candidate_paths.len()),
            "running",
        );
        let _ext_res = client.extract(&extract_dir, &candidate_paths, false, |ev| {
            let pct = 25 + ((ev.percent as u16) * 25 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_extract", &ev.message, "running");
        })?;

        emit_patch_progress(&app_bg, 55, "vfx_compile", "纯 Rust AST 引擎正在安全编译特效文件...", "running");
        let mut extracted_map = BTreeMap::new();
        collect_extracted_files_recursive(&extract_dir, &extract_dir, &mut extracted_map);

        let staging_report = compile_vfx_staging(&extracted_map, &stage_dir, &config)?;
        if staging_report.output_files.is_empty() {
            let _ = fs::remove_dir_all(&work_dir);
            emit_patch_progress(&app_bg, 100, "vfx_done", "无需写入新特效改动。", "done");
            return Ok(json!({
                "ok": true,
                "staging_report": staging_report,
                "bundle_result": null,
                "message": "提取的特效文件均已满足条件或无须修改。"
            }));
        }

        emit_patch_progress(
            &app_bg,
            72,
            "vfx_apply",
            &format!("正在注入 {} 个精简特效到独立 poe2lab/vfx_patch 槽位...", staging_report.output_files.len()),
            "running",
        );
        let bundle_result = client.apply_vfx(&stage_dir, |ev| {
            let pct = 72 + ((ev.percent as u16) * 26 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_apply", &ev.message, "running");
        })?;

        let _ = fs::remove_dir_all(&work_dir);
        let ok = bundle_result.exit_code == 0;
        emit_patch_progress(
            &app_bg,
            100,
            "vfx_done",
            if ok { "PoE2 1.0 技能/环境特效精简完成！" } else { "特效注入返回错误，请查看日志。" },
            if ok { "done" } else { "error" },
        );

        Ok(json!({
            "ok": ok,
            "staging_report": staging_report,
            "bundle_result": bundle_result
        }))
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
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先退出游戏后再还原特效！",
                proc_guard.matched_processes.join(", ")
            ));
        }
        emit_patch_progress(&app_bg, 15, "vfx_restore", "正在独立卸载 poe2lab/vfx_patch（保留物价与汉化补丁）...", "running");
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let bundle_result = client.restore_vfx(|ev| {
            let pct = 15 + ((ev.percent as u16) * 80 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "vfx_restore", &ev.message, "running");
        })?;
        let ok = bundle_result.exit_code == 0;
        emit_patch_progress(
            &app_bg,
            100,
            "vfx_restore_done",
            if ok { "已独立还原全部游戏特效！" } else { "还原特效失败" },
            if ok { "done" } else { "error" },
        );
        Ok(json!({
            "ok": ok,
            "bundle_result": bundle_result
        }))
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
    if low.contains("os error 5") || low.contains("access is denied") || low.contains("拒绝访问") || low.contains("permission denied") {
        return (
            "permission_denied".to_string(),
            format!("{stage_label}失败：游戏目录权限不足（{raw_err}）。"),
            "游戏安装在系统保护目录（如 C:\\Program Files），请右键「以管理员身份运行」PoE2 Lab 后重试。".to_string(),
        );
    }
    if low.contains("被其他程序修改") || low.contains("冲突提醒") || low.contains("第三方") || low.contains("external_modified") {
        return (
            "third_party_conflict".to_string(),
            format!("{stage_label}被安全拦截：检测到客户端已安装其他第三方补丁或索引被外部修改（{raw_err}）。"),
            "可选择「兼容叠加安装」（保留其他补丁非冲突项）或「彻底覆盖重建」（先还原原版再纯净安装）；若无原版备份请先验证游戏文件完整性。".to_string(),
        );
    }
    if low.contains("orig_index.bin") || low.contains("patch_state.json") || low.contains("原版备份") {
        return (
            "missing_backup_or_dirty_client".to_string(),
            format!("{stage_label}中止：检测到客户端残留历史补丁或第三方修改，且缺少干净的原版索引备份（{raw_err}）。"),
            "请先在 Steam / Epic / 官方启动器 / WeGame 中点击「验证游戏文件完整性」恢复原版客户端，再重新一键安装本补丁。".to_string(),
        );
    }
    if low.contains("no bundles2") || low.contains("content.ggpk") && low.contains("not found") || low.contains("neither bundles2") {
        return (
            "invalid_game_dir".to_string(),
            format!("{stage_label}失败：当前目录未找到 Bundles2/_.index.bin 或 Content.ggpk（{raw_err}）。"),
            "请确认选择的是《流放之路 2》实际游戏根目录（Steam / Epic / 官方 GGG / 腾讯 WeGame），不要错选外层文件夹或一代目录。".to_string(),
        );
    }
    if low.contains("oodle") || low.contains("truncated") || low.contains("decompress") || low.contains("corrupt") {
        return (
            "corrupt_or_third_party_bundle".to_string(),
            format!("{stage_label}失败：解包客户端资源异常，通常由第三方补丁损坏了部分资源包导致（{raw_err}）。"),
            "建议先在启动器中「验证游戏文件完整性」清理异常第三方补丁后再重新安装。".to_string(),
        );
    }
    (
        "bundle_tool_error".to_string(),
        format!("{stage_label}失败：{raw_err}"),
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
        let res = client.inspect(true, |_| {})?;
        let backups = enrich_backups_with_timestamps(&client.backup_dir);
        let ins = res.parsed_json.as_ref();
        let tp_detected = ins.and_then(|v| v.get("third_party_detected")).and_then(|v| v.as_bool()).unwrap_or(false);
        let ext_mod = ins.and_then(|v| v.get("external_modified_after_patch")).and_then(|v| v.as_bool()).unwrap_or(false);
        let game_upd = ins.and_then(|v| v.get("game_updated_since_patch")).and_then(|v| v.as_bool()).unwrap_or(false);
        let tp_bundles: Vec<String> = ins
            .and_then(|v| v.get("third_party_bundles"))
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default();
        let tp_backups: Vec<String> = ins
            .and_then(|v| v.get("third_party_backups"))
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default();

        let (error_code, error_msg, suggestion) = if res.exit_code != 0 {
            let (c, e, s) = diagnose_bundle_tool_failure(&res, "客户端体检");
            (Some(c), Some(e), Some(s))
        } else {
            (None, None, None)
        };

        let storage_cn = if cls.storage_mode == "ggpk" { "Content.ggpk" } else { "Bundles2" };
        let summary_msg = if let Some(ref e) = error_msg {
            e.clone()
        } else if tp_detected || ext_mod {
            let mut details = Vec::new();
            if !tp_bundles.is_empty() {
                details.push(format!("第三方资源包: {}", tp_bundles.iter().take(4).cloned().collect::<Vec<_>>().join(", ")));
            }
            if !tp_backups.is_empty() {
                details.push(format!("第三方备份: {}", tp_backups.iter().take(3).cloned().collect::<Vec<_>>().join(", ")));
            }
            if ext_mod {
                details.push("索引在安装本补丁后被外部修改".to_string());
            }
            format!(
                "⚠ {} ({}) 检测到第三方补丁（{}）。安装时支持选择「兼容叠加」或「纯净覆盖」。",
                cls.launcher_label,
                storage_cn,
                if details.is_empty() { "外部修改".to_string() } else { details.join(" · ") }
            )
        } else if game_upd {
            format!("✅ {} ({}) 体检通过（检测到游戏已更新，建议重新一键安装同步补丁）。", cls.launcher_label, storage_cn)
        } else {
            let run_text = if proc_guard.running {
                "⚠ 游戏正在运行，请先关闭后再安装补丁"
            } else {
                "进程未运行，可安全写入"
            };
            format!(
                "✅ {} ({}) 体检通过（{} · 备份 {} 份）",
                cls.launcher_label,
                storage_cn,
                run_text,
                backups.len()
            )
        };

        Ok(json!({
            "ok": res.exit_code == 0,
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
            "third_party_bundles": tp_bundles,
            "third_party_backups": tp_backups,
            "game_updated_since_patch": game_upd,
            "error_code": error_code,
            "error": error_msg,
            "suggestion": suggestion,
            "message": summary_msg,
            "inspect": res.parsed_json,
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
            "description": "国际服玩家首选！一站式集成纯简体汉化、实时 5 档真彩色物价、独立碑牌词缀、防坑红字与香蕉图标。",
            "config": get_patch_preset_config(PatchPresetBundle::StandardFull)
        },
        {
            "id": "zh_only",
            "name": "纯净简体汉化版（零改名 / 零物价标签）",
            "description": "仅将国际服官方繁体无缝转换为国服术语简体，不改任何物品名称，100% 兼容任意第三方过滤与查价工具。",
            "config": get_patch_preset_config(PatchPresetBundle::ZhOnly)
        },
        {
            "id": "cn_zero_rename_v3",
            "name": "国服零改名查价安全版 V3（推荐国服 WeGame）",
            "description": "绝不修改底材名称（杜绝影响国服市集查价与过滤），专注 8 碑牌独立词缀、词缀数值染色、QOL 9件套与香蕉图标。",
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
        "default_csd": CsdPatchConfig::default()
    })
}

fn parse_preset_bundle(raw: Option<&str>) -> PatchPresetBundle {
    match raw.map(|s| s.trim().to_ascii_lowercase()).as_deref() {
        Some("zh_only") => PatchPresetBundle::ZhOnly,
        Some("cn_zero_rename_v3") => PatchPresetBundle::CnZeroRenameV3,
        Some("custom") => PatchPresetBundle::Custom,
        _ => PatchPresetBundle::StandardFull,
    }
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
) -> (HashMap<String, f64>, Vec<f64>) {
    let mut map: HashMap<String, f64> = HashMap::new();
    let mut vals: Vec<f64> = Vec::new();
    for it in items {
        if it.get("suppressed").and_then(|v| v.as_bool()).unwrap_or(false) {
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
                    map.entry(low).or_insert(ex);
                }
            }
        }
    }
    (map, vals)
}

/// Parses `/api/workshop/tablet_prices` JSON into `per_tablet_stat_prices[canonical][stat_id] = ex_val`.
/// Supports BOTH legacy `{ tablets / by_tablet / data: { tablet: { stat_id: ex } } }` AND live 1.0 `{ affix_prices: { stat_id: { ex / exalted / tablets } } }`!
fn parse_tablet_prices_map(val: &Value) -> HashMap<String, HashMap<String, f64>> {
    let mut out: HashMap<String, HashMap<String, f64>> = HashMap::new();
    let canonical_tablets = [
        "Breach Tablet",
        "Ritual Tablet",
        "Delirium Tablet",
        "Expedition Tablet",
        "Overseer Tablet",
        "Irradiated Tablet",
        "Abyss Tablet",
        "Temple Tablet",
    ];
    if let Some(aff_obj) = val.get("affix_prices").and_then(|v| v.as_object()) {
        for (stat_id, info) in aff_obj {
            let ex = info
                .as_f64()
                .or_else(|| info.get("exalted").and_then(|x| x.as_f64()))
                .or_else(|| info.get("ex").and_then(|x| x.as_f64()))
                .or_else(|| info.get("price_ex").and_then(|x| x.as_f64()))
                .unwrap_or(0.0);
            if ex <= 0.0 || !ex.is_finite() {
                continue;
            }
            if let Some(per_tab) = info.get("by_tablet").and_then(|x| x.as_object()) {
                for (tab_k, tv) in per_tab {
                    let tex = tv.as_f64().or_else(|| tv.get("ex").and_then(|x| x.as_f64())).unwrap_or(ex);
                    if tex > 0.0 && tex.is_finite() {
                        out.entry(tab_k.clone()).or_default().insert(stat_id.clone(), tex);
                    }
                }
            } else if let Some(tab_arr) = info.get("tablets").and_then(|x| x.as_array()) {
                for t in tab_arr.iter().filter_map(|x| x.as_str()) {
                    out.entry(t.to_string()).or_default().insert(stat_id.clone(), ex);
                }
            } else {
                for t in canonical_tablets {
                    out.entry(t.to_string()).or_default().insert(stat_id.clone(), ex);
                }
            }
        }
        if !out.is_empty() {
            return out;
        }
    }
    let src = val
        .get("tablets")
        .or_else(|| val.get("by_tablet"))
        .or_else(|| val.get("data"))
        .unwrap_or(val);
    if let Some(obj) = src.as_object() {
        for (tablet_name, mods_val) in obj {
            let mut inner: HashMap<String, f64> = HashMap::new();
            if let Some(mobj) = mods_val.as_object() {
                for (stat_id, price_v) in mobj {
                    let ex = price_v
                        .as_f64()
                        .or_else(|| price_v.get("exalted").and_then(|x| x.as_f64()))
                        .or_else(|| price_v.get("ex").and_then(|x| x.as_f64()))
                        .unwrap_or(0.0);
                    if ex > 0.0 && ex.is_finite() {
                        inner.insert(stat_id.clone(), ex);
                    }
                }
            } else if let Some(arr) = mods_val.as_array() {
                for row in arr {
                    let sid = row
                        .get("stat_id")
                        .or_else(|| row.get("id"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let ex = row
                        .get("exalted")
                        .or_else(|| row.get("ex"))
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.0);
                    if !sid.is_empty() && ex > 0.0 && ex.is_finite() {
                        inner.insert(sid.to_string(), ex);
                    }
                }
            }
            if !inner.is_empty() {
                out.insert(tablet_name.clone(), inner);
            }
        }
    }
    out
}

fn patch_base_item_types_prices(
    raw_loc: &[u8],
    raw_en_ref: Option<&[u8]>,
    price_map: &HashMap<String, f64>,
    thresholds: &PriceColorThresholds,
    compact_link: bool,
    hide_1c: bool,
    cn_zero_rename_v3: bool,
) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw_loc)?;
    let name_col = detect_dat_name_col(&tbl, 32);
    let en_tbl = raw_en_ref
        .and_then(|b| Datc64Table::parse(b).ok())
        .filter(|t| t.row_count == tbl.row_count);
    let en_name_col = en_tbl
        .as_ref()
        .map(|t| detect_dat_name_col(t, 32))
        .unwrap_or(32);

    let mut priced_count = 0usize;
    for r in 0..tbl.row_count {
        let Some(orig_name) = tbl.read_string(r, name_col) else {
            continue;
        };
        if orig_name.is_empty() || orig_name.len() > 96 {
            continue;
        }
        let clean_name = strip_price_tags_surgically(&orig_name);
        let en_name = en_tbl
            .as_ref()
            .and_then(|et| et.read_string(r, en_name_col))
            .map(|s| strip_price_tags_surgically(&s))
            .unwrap_or_default();

        let ex_opt = price_map
            .get(&en_name.to_ascii_lowercase())
            .or_else(|| price_map.get(&clean_name.to_ascii_lowercase()))
            .copied();

        let new_name = match ex_opt {
            Some(ex) if ex > 0.0 => format_item_price_name(
                &clean_name,
                ex,
                thresholds,
                compact_link,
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
    let market_snap = state.market.build_effective_snapshot(None);
    let tablet_prices_json = state.market.get_tablet_prices();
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

        let cls = classify_poe2_dir_detail(&resolved_dir);
        let realm = cls.realm.clone();
        let mut bundle_cfg: PatchBundleConfig = get_patch_preset_config(preset_enum);
        let conflict_mode = opts
            .get("conflict_mode")
            .and_then(|v| v.as_str())
            .map(str::trim)
            .filter(|s| matches!(*s, "update" | "overwrite"))
            .map(String::from);

        // Apply caller JSON overrides onto PatchBundleConfig (supports both canonical & frontend UI keys)
        if let Some(v) = opts
            .get("apply_zh_translation")
            .or_else(|| opts.get("include_global_zh"))
            .and_then(|v| v.as_bool())
        {
            bundle_cfg.apply_zh_translation = v;
        }
        if let Some(v) = opts.get("apply_price_labels").and_then(|v| v.as_bool()) {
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
            .and_then(|v| v.as_bool())
        {
            bundle_cfg.apply_icon_overhaul = v;
        }
        if let Some(qol_val) = opts.get("qol_config").or_else(|| opts.get("qol_pack")) {
            if let Ok(q) = serde_json::from_value::<QolPackConfig>(qol_val.clone()) {
                bundle_cfg.qol_config = q;
            }
        }
        if let Some(csd_val) = opts.get("csd_config") {
            if let Ok(c) = serde_json::from_value::<CsdPatchConfig>(csd_val.clone()) {
                bundle_cfg.csd_config = c;
            }
        } else if let Some(mode_str) = opts.get("csd_mode").and_then(|v| v.as_str()) {
            bundle_cfg.csd_config.mode = if mode_str == "color_and_tag" {
                CsdColorMode::ColorAndTag
            } else {
                CsdColorMode::ValueOnly
            };
            if let Some(mh) = opts.get("include_map_hazards").and_then(|v| v.as_bool()) {
                bundle_cfg.csd_config.enable_map_hazards = mh;
                bundle_cfg.csd_config.enable_foretold_bounty_alerts = mh;
            }
        }

        // Guard realm mismatch: Tencent CN client is already native Simplified Chinese
        if realm == "cn" && bundle_cfg.apply_zh_translation {
            let force_zh = opts.get("force_zh_on_cn").and_then(|v| v.as_bool()).unwrap_or(false);
            if !force_zh {
                bundle_cfg.apply_zh_translation = false;
            }
        }

        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);

        // ------------------------------------------------------------------
        // Step 0: Fast pre-flight inspect (catches 3rd-party patches, bad paths & missing backups cleanly!)
        // ------------------------------------------------------------------
        emit_patch_progress(&app_bg, 4, "inspect", "正在预检游戏目录结构与第三方补丁状态...", "running");
        let pre_ins = client.inspect(true, |_| {})?;
        if pre_ins.exit_code != 0 {
            let (code, err_msg, sug) = diagnose_bundle_tool_failure(&pre_ins, "游戏目录预检");
            emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
            return Ok(json!({
                "ok": false,
                "realm": realm,
                "launcher_label": cls.launcher_label,
                "error_code": code,
                "error": err_msg,
                "suggestion": sug,
                "message": format!("{err_msg} {sug}")
            }));
        }
        let ins_json = pre_ins.parsed_json.as_ref();
        let pre_tp_detected = ins_json.and_then(|v| v.get("third_party_detected")).and_then(|v| v.as_bool()).unwrap_or(false);
        let pre_ext_mod = ins_json.and_then(|v| v.get("external_modified_after_patch")).and_then(|v| v.as_bool()).unwrap_or(false);
        let pre_tp_bundles: Vec<String> = ins_json
            .and_then(|v| v.get("third_party_bundles"))
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default();
        let pre_tp_backups: Vec<String> = ins_json
            .and_then(|v| v.get("third_party_backups"))
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default();

        if pre_ext_mod && conflict_mode.is_none() {
            let mut detail_parts = Vec::new();
            if !pre_tp_bundles.is_empty() {
                detail_parts.push(format!("第三方包: {}", pre_tp_bundles.iter().take(4).cloned().collect::<Vec<_>>().join(", ")));
            }
            if !pre_tp_backups.is_empty() {
                detail_parts.push(format!("外部备份: {}", pre_tp_backups.iter().take(3).cloned().collect::<Vec<_>>().join(", ")));
            }
            let detail_s = if detail_parts.is_empty() {
                "检测到客户端索引被其他补丁工具修改".to_string()
            } else {
                detail_parts.join(" · ")
            };
            let msg = format!(
                "检测到已安装其他第三方补丁（{detail_s}）！请选择「兼容叠加安装」保留原有第三方补丁，或选择「纯净覆盖安装」重建干净索引。"
            );
            emit_patch_progress(&app_bg, 100, "conflict", &msg, "error");
            return Ok(json!({
                "ok": false,
                "conflict_required": true,
                "third_party_detected": true,
                "external_modified_after_patch": true,
                "third_party_bundles": pre_tp_bundles,
                "third_party_backups": pre_tp_backups,
                "realm": realm,
                "launcher_label": cls.launcher_label,
                "error_code": "third_party_conflict",
                "error": msg,
                "suggestion": "点击「兼容叠加安装」可尝试与第三方补丁共存；如仍报错请点击「纯净覆盖安装」或在启动器验证文件完整性。",
                "message": msg
            }));
        }

        let mut zh_result: Option<Value> = None;

        // ------------------------------------------------------------------
        // Step 1: Optional Global Simplified Chinese Translation
        // ------------------------------------------------------------------
        if bundle_cfg.apply_zh_translation {
            emit_patch_progress(&app_bg, 8, "apply_global_zh", "正在执行国际服纯简体汉化注入...", "running");
            let zh_mode = opts
                .get("global_zh_mode")
                .and_then(|v| v.as_str())
                .unwrap_or("zh_cn_full");
            let zh_slot = opts
                .get("global_zh_slot")
                .and_then(|v| v.as_str())
                .unwrap_or("native_zhtw");
            let zh_font = opts
                .get("global_zh_font")
                .and_then(|v| v.as_str())
                .unwrap_or("cn_serif");
            let keep_en_item_names = opts
                .get("keep_en_item_names")
                .or_else(|| opts.get("preserve_base_names"))
                .and_then(|v| v.as_bool())
                .unwrap_or(false);

            let mut zh_args = vec![
                "--mode".to_string(),
                zh_mode.to_string(),
                "--slot".to_string(),
                zh_slot.to_string(),
                "--font".to_string(),
                zh_font.to_string(),
                "--skip-missing-bundles".to_string(),
            ];
            if let Some(ref cm) = conflict_mode {
                zh_args.push("--conflict-mode".to_string());
                zh_args.push(cm.clone());
            }
            if let Some(glossary) = find_resource_file("poe2_t2s_glossary.json") {
                zh_args.push("--glossary".to_string());
                zh_args.push(glossary.to_string_lossy().into_owned());
            }
            if keep_en_item_names {
                zh_args.push("--keep-en-item-names".to_string());
            }

            let res = client.run_subcommand("apply-global-zh", &zh_args, |ev| {
                let pct = 8 + ((ev.percent as u16) * 28 / 100) as u8;
                emit_patch_progress(&app_bg, pct, "apply_global_zh", &ev.message, "running");
            })?;
            let ok = res.exit_code == 0;
            zh_result = Some(serde_json::to_value(&res).unwrap_or_else(|_| json!({})));
            if !ok {
                let (code, err_msg, sug) = diagnose_bundle_tool_failure(&res, "国际服汉化注入");
                emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
                return Ok(json!({
                    "ok": false,
                    "realm": realm,
                    "launcher_label": cls.launcher_label,
                    "third_party_detected": pre_tp_detected,
                    "third_party_bundles": pre_tp_bundles,
                    "zh_result": zh_result,
                    "error_code": code,
                    "error": err_msg,
                    "suggestion": sug,
                    "message": format!("{err_msg} {sug}")
                }));
            }
        }

        // ------------------------------------------------------------------
        // Step 2: Determine required vanilla files to extract for Price / Tablet / QOL / CSD / Font / Icons
        // ------------------------------------------------------------------
        let lang_sub = if realm == "cn" {
            "simplified chinese"
        } else {
            "traditional chinese"
        };

        let custom_font_cfg = opts.get("custom_font").cloned().unwrap_or_else(|| {
            serde_json::to_value(&cfg_snap.custom_font).unwrap_or_else(|_| json!({}))
        });
        let custom_font_mode = custom_font_cfg
            .get("mode")
            .and_then(|v| v.as_str())
            .unwrap_or("default");
        let enable_custom_font = custom_font_mode != "default" && !custom_font_mode.is_empty();

        let qol = &bundle_cfg.qol_config;
        let any_qol = qol.enable_mappins_campaign_rewards
            || qol.enable_vaal_temple_rooms_medallions
            || qol.enable_chaos_trial_ultimatum
            || qol.enable_high_value_chests
            || qol.enable_sekhema_seven_blessings
            || qol.enable_endgame_good_maps
            || qol.enable_sailing_20_islands
            || qol.enable_npc_tags_and_talk
            || qol.enable_short_commands_and_extras;

        let csd = &bundle_cfg.csd_config;
        let any_csd = csd.enable_gear_t1_t3
            || csd.enable_negative_red_alerts
            || csd.enable_foretold_bounty_alerts
            || csd.enable_map_hazards
            || csd.enable_sanctum_expedition_chest_monster;

        let mut req_vpaths: Vec<String> = Vec::new();
        let loc_baseitems_vp = format!("data/balance/{lang_sub}/baseitemtypes.datc64");
        let en_baseitems_vp = "data/balance/baseitemtypes.datc64".to_string();

        if bundle_cfg.apply_price_labels || bundle_cfg.apply_tablet_isolation {
            req_vpaths.push(loc_baseitems_vp.clone());
            req_vpaths.push(en_baseitems_vp.clone());
        }
        if bundle_cfg.apply_tablet_isolation {
            req_vpaths.push("data/statdescriptions/tablet_stat_descriptions.csd".to_string());
            req_vpaths.push("metadata/items/toweraugments/toweraugment.it".to_string());
        }
        if any_qol {
            for tbl_name in [
                "mappins",
                "incursion2rooms",
                "incursion2medallions",
                "ultimatummodifiers",
                "chests",
                "clientstrings2",
                "worldareas",
                "endgamemaps",
                "npcs",
                "npctalk",
                "commands",
                "blightcraftingitems",
                "archnemesismods",
            ] {
                req_vpaths.push(format!("data/balance/{lang_sub}/{tbl_name}.datc64"));
            }
        }
        if any_csd {
            for csd_name in [
                "stat_descriptions.csd",
                "map_stat_descriptions.csd",
                "sanctum_relic_stat_descriptions.csd",
                "monster_stat_descriptions.csd",
                "expedition_relic_stat_descriptions.csd",
                "chest_stat_descriptions.csd",
            ] {
                req_vpaths.push(format!("data/statdescriptions/{csd_name}"));
            }
        }
        if enable_custom_font {
            req_vpaths.push("metadata/ui/uisettings.xml".to_string());
            req_vpaths.push("metadata/ui/uisettings.tencent.xml".to_string());
            req_vpaths.push("metadata/ui/uisettings.traditional chinese.xml".to_string());
        }
        if bundle_cfg.apply_icon_overhaul {
            for icon_vp in [
                "art/2ditems/maps/endgamemaps/waystone15.dds",
                "art/2ditems/maps/endgamemaps/waystone15.dds.header",
                "art/2ditems/maps/endgamemaps/waystone16.dds",
                "art/2ditems/maps/endgamemaps/waystone16.dds.header",
            ] {
                req_vpaths.push(icon_vp.to_string());
            }
        }
        req_vpaths.sort();
        req_vpaths.dedup();

        // If preset is ZhOnly with no staging mutations required, we're already done!
        if req_vpaths.is_empty() {
            emit_patch_progress(&app_bg, 100, "done", "纯净简体汉化已完成！", "done");
            return Ok(json!({
                "ok": true,
                "preset": format!("{:?}", preset_enum),
                "realm": realm,
                "zh_result": zh_result,
                "apply_result": null,
                "stats": {},
                "message": "纯净简体汉化补丁安装完成！"
            }));
        }

        let work_dir = make_temp_work_dir("patch")?;
        let extract_dir = work_dir.join("extract");
        let stage_dir = work_dir.join("stage");
        fs::create_dir_all(&stage_dir).map_err(|e| e.to_string())?;

        emit_patch_progress(
            &app_bg,
            38,
            "extract",
            &format!("正在从客户端提取 {} 个基准数据文件...", req_vpaths.len()),
            "running",
        );
        // Extract from live when zh translation was just applied OR in compatible update mode so we layer on top!
        let from_live = bundle_cfg.apply_zh_translation || conflict_mode.as_deref() == Some("update");
        let ext_res = client.extract(&extract_dir, &req_vpaths, from_live, |ev| {
            let pct = 38 + ((ev.percent as u16) * 18 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "extract", &ev.message, "running");
        })?;
        if ext_res.exit_code != 0 {
            let _ = fs::remove_dir_all(&work_dir);
            let (code, err_msg, sug) = diagnose_bundle_tool_failure(&ext_res, "提取客户端原始数据");
            emit_patch_progress(&app_bg, 100, "error", &err_msg, "error");
            return Ok(json!({
                "ok": false,
                "realm": realm,
                "launcher_label": cls.launcher_label,
                "third_party_detected": pre_tp_detected,
                "third_party_bundles": pre_tp_bundles,
                "error_code": code,
                "error": err_msg,
                "suggestion": sug,
                "message": format!("{err_msg} {sug}")
            }));
        }

        let read_extracted = |vp: &str| -> Option<Vec<u8>> {
            let p = extract_dir.join(vp.replace('/', std::path::MAIN_SEPARATOR_STR));
            fs::read(p).ok()
        };
        let write_staged = |vp: &str, bytes: &[u8]| -> Result<(), String> {
            let p = stage_dir.join(vp.replace('/', std::path::MAIN_SEPARATOR_STR));
            if let Some(parent) = p.parent() {
                fs::create_dir_all(parent).map_err(|e| e.to_string())?;
            }
            fs::write(p, bytes).map_err(|e| e.to_string())
        };

        // ------------------------------------------------------------------
        // Step 3: Run Pure-Rust Patch Engines (Price + Tablet + QOL + CSD + Font + DDS)
        // ------------------------------------------------------------------
        emit_patch_progress(&app_bg, 58, "compile", "正在执行纯 Rust 物价染色 / 8碑牌隔离 / QOL 9件套 / 字体编译...", "running");

        let (price_map, exalted_vals) = build_price_lookup_from_snapshot(&market_snap.items);
        let palette_ov: Option<BTreeMap<String, String>> = opts
            .get("price_palette")
            .and_then(|v| serde_json::from_value(v.clone()).ok());
        let thresholds = compute_price_color_thresholds(
            &exalted_vals,
            market_snap.d2e,
            market_snap.d2c,
            palette_ov.as_ref(),
        );
        let compact_link = opts.get("compact_link").and_then(|v| v.as_bool()).unwrap_or(true);
        let hide_1c = opts.get("hide_1c").and_then(|v| v.as_bool()).unwrap_or(false);

        let mut items_priced = 0usize;
        let mut tablets_redirected = 0usize;
        let mut tablet_files_built = 0usize;
        let mut qol_rows_total = 0usize;
        let mut csd_lines_total = 0usize;
        let mut font_xml_patched = 0usize;
        let mut icons_stamped = 0usize;
        let mut staged_count = 0usize;

        // 3A. BaseItemTypes.datc64 (Price labels + Tablet +40 redirection)
        if let Some(mut loc_bytes) = read_extracted(&loc_baseitems_vp) {
            let en_ref = read_extracted(&en_baseitems_vp);
            let mut touched = false;
            if bundle_cfg.apply_price_labels && !bundle_cfg.cn_zero_rename_v3 {
                if let Ok((out_b, cnt)) = patch_base_item_types_prices(
                    &loc_bytes,
                    en_ref.as_deref(),
                    &price_map,
                    &thresholds,
                    compact_link,
                    hide_1c,
                    bundle_cfg.cn_zero_rename_v3,
                ) {
                    loc_bytes = out_b;
                    items_priced = cnt;
                    touched = true;
                }
            }
            if bundle_cfg.apply_tablet_isolation {
                if let Ok((out_b, cnt)) = redirect_tablet_inherits_in_baseitems(&loc_bytes) {
                    loc_bytes = out_b;
                    tablets_redirected += cnt;
                    touched = true;
                }
                // Also redirect English baseitemtypes +40 (ZERO modification to English Name column!)
                if let Some(en_b) = en_ref {
                    if let Ok((en_redir, cnt)) = redirect_tablet_inherits_in_baseitems(&en_b) {
                        if cnt > 0 {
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
        }

        // 3B. 8-Tablet Independent .it (cloned from vanilla PoE2 1.0 version 3 toweraugment.it) + Private .csd
        if bundle_cfg.apply_tablet_isolation {
            if let Some(orig_tab_csd) =
                read_extracted("data/statdescriptions/tablet_stat_descriptions.csd")
            {
                let orig_tab_it = read_extracted("metadata/items/toweraugments/toweraugment.it");
                let per_tab = parse_tablet_prices_map(&tablet_prices_json);
                let tab_files = build_isolated_tablet_resources(
                    &orig_tab_csd,
                    orig_tab_it.as_deref(),
                    &per_tab,
                    &thresholds,
                );
                for (vp, bytes) in tab_files {
                    write_staged(&vp, &bytes)?;
                    tablet_files_built += 1;
                    staged_count += 1;
                }
            }
        }

        // 3C. QOL 9-Pack .datc64
        if any_qol {
            for tbl_name in [
                "mappins",
                "incursion2rooms",
                "incursion2medallions",
                "ultimatummodifiers",
                "chests",
                "clientstrings2",
                "worldareas",
                "endgamemaps",
                "npcs",
                "npctalk",
                "commands",
                "blightcraftingitems",
                "archnemesismods",
            ] {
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
        }

        // 3D. Enhanced .csd Affix Upgrades
        if any_csd {
            for csd_name in [
                "stat_descriptions.csd",
                "map_stat_descriptions.csd",
                "sanctum_relic_stat_descriptions.csd",
                "monster_stat_descriptions.csd",
                "expedition_relic_stat_descriptions.csd",
                "chest_stat_descriptions.csd",
            ] {
                let vp = format!("data/statdescriptions/{csd_name}");
                if let Some(raw) = read_extracted(&vp) {
                    let (out_b, cnt) = patch_csd_content(csd_name, &raw, csd);
                    if cnt > 0 {
                        write_staged(&vp, &out_b)?;
                        csd_lines_total += cnt;
                        staged_count += 1;
                    }
                }
            }
        }

        // 3E. Custom Font XML + Optional Dynamic cmap T->S TTF Remapper
        if enable_custom_font {
            let local_p = custom_font_cfg
                .get("local_path")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim();
            let font_path = if !local_p.is_empty() && Path::new(local_p).is_file() {
                Some(PathBuf::from(local_p))
            } else {
                find_resource_file("fonts/ChillRoundM.ttf")
            };
            if let Some(fp) = font_path {
                if let Ok(mut font_bytes) = fs::read(&fp) {
                    let pseudo_sc = custom_font_cfg
                        .get("pseudo_sc")
                        .and_then(|v| v.as_bool())
                        .unwrap_or(false);
                    if pseudo_sc {
                        let t2s = find_resource_file("poe2_t2s_glossary.json")
                            .and_then(|gp| load_t2s_char_map_from_glossary(&gp).ok())
                            .unwrap_or_else(builtin_poe2_t2s_char_map);
                        if let Ok((remapped, _rep)) =
                            remap_ttf_traditional_to_simplified(&font_bytes, &t2s)
                        {
                            font_bytes = remapped;
                        }
                    }
                    let font_vpath = "art/2dart/fonts/poe2lab_custom.ttf";
                    write_staged(font_vpath, &font_bytes)?;
                    staged_count += 1;

                    let ui_cfg = UiSettingsFontPatchConfig {
                        installed_font_id: "PoE2LabCustomFont".to_string(),
                        font_vpath: "Art/2DArt/Fonts/poe2lab_custom.ttf".to_string(),
                        typeface_name: "PoE2LabCustomFont".to_string(),
                        ui_scale: custom_font_cfg
                            .get("ui_scale")
                            .and_then(|v| v.as_f64())
                            .unwrap_or(1.0) as f32,
                        tooltip_scale: custom_font_cfg
                            .get("tooltip_scale")
                            .and_then(|v| v.as_f64())
                            .unwrap_or(1.0) as f32,
                        quad_stash_scale: custom_font_cfg
                            .get("quad_stash_scale")
                            .and_then(|v| v.as_f64())
                            .unwrap_or(1.0) as f32,
                        line_spacing: custom_font_cfg
                            .get("line_spacing")
                            .and_then(|v| v.as_f64())
                            .map(|v| {
                                if (0.5..=2.5).contains(&v) {
                                    ((v - 1.0) * 10.0).round() as i32
                                } else {
                                    v.round() as i32
                                }
                            })
                            .unwrap_or(0),
                    };
                    for xml_vp in [
                        "metadata/ui/uisettings.xml",
                        "metadata/ui/uisettings.tencent.xml",
                        "metadata/ui/uisettings.traditional chinese.xml",
                    ] {
                        if let Some(raw_xml) = read_extracted(xml_vp) {
                            if let Ok((patched_xml, _rep)) =
                                patch_uisettings_xml(&raw_xml, &ui_cfg)
                            {
                                write_staged(xml_vp, &patched_xml)?;
                                font_xml_patched += 1;
                                staged_count += 1;
                            }
                        }
                    }
                }
            }
        }

        // 3F. Procedural DDS + DDS.header Icon Stamping (Waystones T15/T16)
        if bundle_cfg.apply_icon_overhaul {
            let font_bytes = find_resource_file("fonts/ChillRoundM.ttf")
                .and_then(|p| fs::read(p).ok());
            for (tier, dds_vp, hdr_vp, accent) in [
                (
                    15u8,
                    "art/2ditems/maps/endgamemaps/waystone15.dds",
                    "art/2ditems/maps/endgamemaps/waystone15.dds.header",
                    [255, 80, 80],
                ),
                (
                    16u8,
                    "art/2ditems/maps/endgamemaps/waystone16.dds",
                    "art/2ditems/maps/endgamemaps/waystone16.dds.header",
                    [255, 215, 0],
                ),
            ] {
                if let Some(orig_dds) = read_extracted(dds_vp) {
                    let orig_hdr = read_extracted(hdr_vp);
                    let spec = ProceduralStampSpec {
                        kind: ProceduralStampKind::Waystone,
                        top_label: format!("T{tier}"),
                        bottom_left_badge: format!("T{tier}"),
                        accent_rgb: accent,
                        bg_rgb: [20, 16, 28],
                        waystone_tier: Some(tier),
                    };
                    if let Ok((new_dds, new_hdr)) = stamp_icon_dds_and_header(
                        &orig_dds,
                        orig_hdr.as_deref(),
                        &spec,
                        font_bytes.as_deref(),
                    ) {
                        write_staged(dds_vp, &new_dds)?;
                        if let Some(nh) = new_hdr {
                            write_staged(hdr_vp, &nh)?;
                        }
                        icons_stamped += 1;
                        staged_count += 1;
                    }
                }
            }
        }

        // ------------------------------------------------------------------
        // Step 4: Inject staged bundle into PoE2 client
        // ------------------------------------------------------------------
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
            let res = client.apply_with_conflict(
                &stage_dir,
                false,
                true,
                conflict_mode.as_deref(),
                |ev| {
                    let pct = 75 + ((ev.percent as u16) * 23 / 100) as u8;
                    emit_patch_progress(&app_bg, pct, "apply", &ev.message, "running");
                },
            )?;
            final_ok = res.exit_code == 0;
            if !final_ok {
                let (c, e, s) = diagnose_bundle_tool_failure(&res, "写入客户端补丁");
                fail_code = Some(c);
                fail_error = Some(e);
                fail_suggestion = Some(s);
            }
            apply_result = Some(serde_json::to_value(&res).unwrap_or_else(|_| json!({})));
        }

        let _ = fs::remove_dir_all(&work_dir);

        let stats = json!({
            "staged_files": staged_count,
            "items_priced": items_priced,
            "tablets_redirected": tablets_redirected,
            "tablet_files_built": tablet_files_built,
            "qol_rows_patched": qol_rows_total,
            "csd_lines_patched": csd_lines_total,
            "font_xml_patched": font_xml_patched,
            "icons_stamped": icons_stamped
        });

        let _ = cfg_store.update_fn(|c| {
            c.price_patch_last_meta = json!({
                "updated_at": Utc::now().to_rfc3339(),
                "realm": realm,
                "launcher_label": cls.launcher_label,
                "preset": format!("{:?}", preset_enum),
                "stats": stats
            });
        });

        let tp_note = if pre_tp_detected {
            "（已自动兼容检测到的第三方补丁，如进游戏有异常可点「无损还原原版」）"
        } else {
            ""
        };
        let final_msg = if final_ok {
            format!(
                "{}补丁安装成功（物价 {} 条 · 碑牌 {} 文件 · QOL {} 条 · 词缀 {} 行）。{}",
                cls.launcher_label, items_priced, tablet_files_built, qol_rows_total, csd_lines_total, tp_note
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
            "preset": format!("{:?}", preset_enum),
            "realm": realm,
            "launcher_label": cls.launcher_label,
            "third_party_detected": pre_tp_detected,
            "third_party_bundles": pre_tp_bundles,
            "third_party_backups": pre_tp_backups,
            "zh_result": zh_result,
            "apply_result": apply_result,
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
) -> Result<Value, String> {
    emit_patch_progress(&app, 10, "market_sync", "正在刷新最新实时物价与碑牌行情...", "running");
    let _ = state.market.sync_market(Some(&app), false).await;

    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let market_snap = state.market.build_effective_snapshot(None);
    let tablet_prices_json = state.market.get_tablet_prices();
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
        let proc_guard = is_poe2_running(Some(&resolved_dir));
        if proc_guard.running {
            return Err(format!(
                "检测到《流放之路 2》正在运行（{}），请先关闭游戏再执行极速刷价！",
                proc_guard.matched_processes.join(", ")
            ));
        }

        let realm = classify_poe2_dir_realm(&resolved_dir).to_string();
        let lang_sub = if realm == "cn" {
            "simplified chinese"
        } else {
            "traditional chinese"
        };
        let loc_vp = format!("data/balance/{lang_sub}/baseitemtypes.datc64");
        let en_vp = "data/balance/baseitemtypes.datc64".to_string();
        let tab_vp = "data/statdescriptions/tablet_stat_descriptions.csd".to_string();
        let tab_it_vp = "metadata/items/toweraugments/toweraugment.it".to_string();

        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let work_dir = make_temp_work_dir("price_sync")?;
        let extract_dir = work_dir.join("extract");
        let stage_dir = work_dir.join("stage");
        fs::create_dir_all(&stage_dir).map_err(|e| e.to_string())?;

        emit_patch_progress(&app_bg, 30, "extract", "极速提取物价基准表与碑牌描述...", "running");
        let ext_res = client.extract(
            &extract_dir,
            &[loc_vp.clone(), en_vp.clone(), tab_vp.clone(), tab_it_vp.clone()],
            true,
            |_| {},
        )?;
        if ext_res.exit_code != 0 {
            let _ = fs::remove_dir_all(&work_dir);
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

        let (price_map, exalted_vals) = build_price_lookup_from_snapshot(&market_snap.items);
        let thresholds = compute_price_color_thresholds(
            &exalted_vals,
            market_snap.d2e,
            market_snap.d2c,
            None,
        );

        let mut items_priced = 0usize;
        let mut tablets_built = 0usize;

        let loc_path = extract_dir.join(loc_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        let en_path = extract_dir.join(en_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        if let Ok(raw_loc) = fs::read(&loc_path) {
            let en_ref = fs::read(&en_path).ok();
            let (out_b, cnt) = patch_base_item_types_prices(
                &raw_loc,
                en_ref.as_deref(),
                &price_map,
                &thresholds,
                true,
                false,
                false,
            )?;
            items_priced = cnt;
            let dst = stage_dir.join(loc_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
            if let Some(p) = dst.parent() {
                fs::create_dir_all(p).map_err(|e| e.to_string())?;
            }
            fs::write(&dst, &out_b).map_err(|e| e.to_string())?;
        }

        let tab_path = extract_dir.join(tab_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        let tab_it_path = extract_dir.join(tab_it_vp.replace('/', std::path::MAIN_SEPARATOR_STR));
        if let Ok(raw_tab) = fs::read(&tab_path) {
            let orig_tab_it = fs::read(&tab_it_path).ok();
            let per_tab = parse_tablet_prices_map(&tablet_prices_json);
            let files = build_isolated_tablet_resources(
                &raw_tab,
                orig_tab_it.as_deref(),
                &per_tab,
                &thresholds,
            );
            for (vp, bytes) in files {
                let dst = stage_dir.join(vp.replace('/', std::path::MAIN_SEPARATOR_STR));
                if let Some(p) = dst.parent() {
                    fs::create_dir_all(p).map_err(|e| e.to_string())?;
                }
                fs::write(&dst, &bytes).map_err(|e| e.to_string())?;
                tablets_built += 1;
            }
        }

        emit_patch_progress(&app_bg, 65, "merge_apply", "正在增量合并最新物价（完整保留 QOL/字体/图标）...", "running");
        let res = client.apply(&stage_dir, true, true, |ev| {
            let pct = 65 + ((ev.percent as u16) * 33 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "merge_apply", &ev.message, "running");
        })?;
        let _ = fs::remove_dir_all(&work_dir);

        let ok = res.exit_code == 0;
        let (fail_code, fail_error, fail_suggestion) = if ok {
            (None, None, None)
        } else {
            let (c, e, s) = diagnose_bundle_tool_failure(&res, "极速刷价写入");
            (Some(c), Some(e), Some(s))
        };
        let final_msg = if ok {
            format!("极速增量刷价完成：已同步 {} 条最新物价与 {} 份碑牌描述！", items_priced, tablets_built)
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
            "items_priced": items_priced,
            "tablets_built": tablets_built,
            "bundle_result": res,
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
pub async fn patch_restore_game(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: Option<String>,
    logical_only: Option<bool>,
) -> Result<Value, String> {
    let resolved_dir = resolve_game_dir(&state, game_dir.as_deref())?;
    let exe_path = get_bundle_tool_exe()?;
    let logical = logical_only.unwrap_or(false);
    let app_bg = app.clone();

    tokio::task::spawn_blocking(move || -> Result<Value, String> {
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
            if logical { "正在执行逻辑还原（无损保留游戏更新）..." } else { "正在执行完整还原客户端..." },
            "running",
        );
        let client = BundleToolClient::new(exe_path, PathBuf::from(&resolved_dir), None);
        let res = client.restore(logical, |ev| {
            let pct = 15 + ((ev.percent as u16) * 80 / 100) as u8;
            emit_patch_progress(&app_bg, pct, "restore", &ev.message, "running");
        })?;
        let ok = res.exit_code == 0;
        emit_patch_progress(
            &app_bg,
            100,
            "restore_done",
            if ok { "客户端已安全还原！" } else { "还原遇到错误" },
            if ok { "done" } else { "error" },
        );
        Ok(json!({
            "ok": ok,
            "logical_only": logical,
            "bundle_result": res
        }))
    })
    .await
    .map_err(|e| format!("还原线程异常：{e}"))?
}

#[tauri::command]
pub async fn patch_reset_game_language() -> Result<Value, String> {
    tokio::task::spawn_blocking(|| -> Result<Value, String> {
        let docs_dir = resolve_poe2_docs_dir();
        let paths = detect_poe2_ini_paths(&docs_dir);
        let mut updated_paths = Vec::new();
        for p in &paths {
            if reset_game_language_to_english(p)? {
                updated_paths.push(p.to_string_lossy().into_owned());
            }
        }
        let ok = !updated_paths.is_empty();
        let message = if ok {
            format!(
                "已将 {} 个配置文件重置为 language=English，可彻底修复「Failed to set language」启动闪退！",
                updated_paths.len()
            )
        } else {
            "未在 PoE2 文档目录中找到配置文件。".to_string()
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
        let _ = state.hotkeys.show_overlay(&app, "expedition_overlay", false);
        let payload = json!({
            "plan": &plan,
            "rune_report": null,
            "source": "board_analyze",
            "timestamp": Utc::now().to_rfc3339()
        });
        let _ = app.emit("expedition-result", &payload);
        let _ = app.emit_to("expedition_overlay", "expedition-result", &payload);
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

fn extract_vision_remnants_and_runes(resp: &Value) -> (Vec<DetectedRemnantCard>, Vec<String>) {
    // Handle direct `{ remnants, runes }`, nested `{ data: { remnants, runes } }`,
    // or OpenAI/Gemini `{ choices: [{ message: { content: "{...}" } }] }`
    let content_json: Value = if resp.get("remnants").is_some() {
        resp.clone()
    } else if let Some(data) = resp.get("data").filter(|d| d.get("remnants").is_some()) {
        data.clone()
    } else if let Some(s) = resp
        .pointer("/choices/0/message/content")
        .or_else(|| resp.get("content"))
        .and_then(|v| v.as_str())
    {
        let trimmed = s
            .trim()
            .trim_start_matches("```json")
            .trim_start_matches("```")
            .trim_end_matches("```")
            .trim();
        serde_json::from_str::<Value>(trimmed).unwrap_or_else(|_| json!({}))
    } else {
        json!({})
    };

    let remnants: Vec<DetectedRemnantCard> = content_json
        .get("remnants")
        .and_then(|v| serde_json::from_value(v.clone()).ok())
        .unwrap_or_default();
    let runes: Vec<String> = content_json
        .get("runes")
        .and_then(|v| serde_json::from_value(v.clone()).ok())
        .unwrap_or_default();
    (remnants, runes)
}

#[tauri::command]
pub async fn expedition_scan_screen(
    app: AppHandle,
    state: State<'_, AppState>,
    bd_avoid_tags: Option<Vec<String>>,
    priority_mode: Option<String>,
    prefer_ai: Option<bool>,
    fallback_text: Option<String>,
) -> Result<Value, String> {
    let cfg = state.cfg.get();
    let avoid_tags = bd_avoid_tags.unwrap_or_else(|| cfg.expedition_bd_avoid.clone());
    let mode_enum = parse_priority_mode(priority_mode.as_deref());
    let want_ai = prefer_ai.unwrap_or(true);

    // 1) Pure Rust Win32 GDI screen capture in blocking pool
    let png_res = tokio::task::spawn_blocking(|| capture_screen_png_bytes(None))
        .await
        .map_err(|e| format!("截屏线程异常：{e}"))?;

    let mut remnants: Vec<DetectedRemnantCard> = Vec::new();
    let mut detected_runes: Vec<String> = Vec::new();
    let mut scan_mode = "offline_guidance";
    let mut guidance = String::new();
    let mut screenshot_bytes = 0usize;

    if let Ok(png_bytes) = png_res {
        screenshot_bytes = png_bytes.len();
        let token = cfg.auth_token.trim().to_string();
        if want_ai && !token.is_empty() {
            let vision_payload =
                build_expedition_vision_payload(&png_bytes, &avoid_tags, "gemini-2.5-flash");
            let url = format!(
                "{}/api/workshop/vision/scan",
                cfg.server_url.trim_end_matches('/')
            );
            let resp = state
                .auth
                .http()
                .post(&url)
                .header(reqwest::header::AUTHORIZATION, format!("Bearer {token}"))
                .header(reqwest::header::ACCEPT, "application/json")
                .json(&json!({
                    "scene": "expedition",
                    "bd_avoid_tags": avoid_tags,
                    "vision_payload": vision_payload
                }))
                .send()
                .await;

            match resp {
                Ok(r) if r.status().is_success() => {
                    if let Ok(body) = r.json::<Value>().await {
                        let (r_cards, r_runes) = extract_vision_remnants_and_runes(&body);
                        if !r_cards.is_empty() || !r_runes.is_empty() {
                            remnants = r_cards;
                            detected_runes = r_runes;
                            scan_mode = "cloud_vision_ai";
                        } else {
                            guidance = "云端视觉暂未识别到清晰遗物词条，可拉近镜头或粘贴词条文本进行离线分析。".to_string();
                        }
                    }
                }
                Ok(r) => {
                    guidance = format!(
                        "云端视觉接口返回状态 {}，已自动切换至本地离线分析模式。",
                        r.status().as_u16()
                    );
                }
                Err(_) => {
                    guidance = "云端视觉服务暂不可达，已切换至本地离线解析模式。".to_string();
                }
            }
        } else if want_ai && token.is_empty() {
            guidance = "当前未登录流放实验室账号，可登录开启 AI 一键全屏视觉识别，或直接在下方勾选/粘贴遗物词条离线计算！".to_string();
        }
    } else {
        guidance = "未能捕获游戏画面（请确保游戏为无边框窗口化），可直接使用离线文本/勾选分析。".to_string();
    }

    // 2) Offline text fallback (caller-provided or clipboard text)
    if remnants.is_empty() && detected_runes.is_empty() {
        let offline_src = fallback_text.filter(|s| !s.trim().is_empty()).or_else(|| {
            arboard::Clipboard::new()
                .ok()
                .and_then(|mut cb| cb.get_text().ok())
                .filter(|txt| {
                    txt.contains("免疫")
                        || txt.contains("宝箱")
                        || txt.contains("符文")
                        || txt.contains("日志")
                        || txt.to_ascii_lowercase().contains("runic")
                        || txt.to_ascii_lowercase().contains("immune to")
                })
        });
        if let Some(txt) = offline_src {
            let parsed = parse_expedition_ocr_text(&txt);
            remnants = parsed.remnant_cards;
            detected_runes = parsed.detected_rune_keys;
            if !remnants.is_empty() || !detected_runes.is_empty() {
                scan_mode = "offline_text";
                guidance = "已通过本地纯 Rust 离线解析器完成遗物与符文识别！".to_string();
            }
        }
    }

    let plan = analyze_expedition_board(&ExpeditionBoardRequest {
        remnants,
        bd_avoid_tags: avoid_tags,
        priority_mode: mode_enum,
    });
    let rune_report = optimize_expedition_runes(&RuneAdvisorRequest {
        runes: detected_runes.clone(),
        logbook_dig_sites: None,
        island_id: None,
    });

    // Open transparent expedition overlay & broadcast result
    let _ = state.hotkeys.show_overlay(&app, "expedition_overlay", false);
    let result_payload = json!({
        "ok": true,
        "mode": scan_mode,
        "screenshot_bytes": screenshot_bytes,
        "plan": plan,
        "rune_report": rune_report,
        "detected_runes": detected_runes,
        "guidance": guidance,
        "timestamp": Utc::now().to_rfc3339()
    });
    let _ = app.emit("expedition-result", &result_payload);
    let _ = app.emit_to("expedition_overlay", "expedition-result", &result_payload);

    Ok(result_payload)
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
    mod_id: String,
    color_hex: String,
) -> Result<CustomAffixColorExportPayload, String> {
    tokio::task::spawn_blocking(move || affix_export_color_sync(mod_id, color_hex))
        .await
        .map_err(|e| e.to_string())?
}

// ============================================================================
// Pure-Rust Bridge Unit Tests (Track G)
// ============================================================================

#[cfg(test)]
mod tests {
    use super::*;
    use poe2lab_engines::filter_engine::{FilterAppearanceConfig, FilterPresetId, MarketRates};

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
        // Second call hits marker cache cleanly and still reports 112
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
    fn presets_and_expedition_catalogs_return_complete_payloads() {
        let vfx = vfx_get_presets();
        assert_eq!(vfx["bd_presets"].as_array().unwrap().len(), 8);

        let patch = patch_get_presets();
        assert_eq!(patch["presets"].as_array().unwrap().len(), 4);
        assert_eq!(patch["sailing_islands"].as_array().unwrap().len(), 20);
        assert_eq!(patch["short_commands"].as_array().unwrap().len(), 12);

        let exp = expedition_get_catalogs();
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

        let list = enrich_backups_with_timestamps(tmp.path());
        assert_eq!(list.len(), 1);
        assert_eq!(list[0]["name"], "bak_20261223");
        assert!(list[0]["modified_at"].as_str().is_some());

        assert!(delete_patch_backup(tmp.path(), "bak_20261223").unwrap());
        assert!(enrich_backups_with_timestamps(tmp.path()).is_empty());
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
}
