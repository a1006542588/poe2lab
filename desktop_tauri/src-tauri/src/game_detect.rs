//! Game installation auto-discovery, realm classification, Win32 process guard,
//! CN client version reader, and real-time `Client.txt` log watcher.
//!
//! CRITICAL BUG FIX (Wish #2 / #11):
//! - `classify_poe2_dir_realm` NEVER treats `Bundles2/HighQ` as a CN indicator!
//!   Global Steam/Epic/Standalone clients also contain `Bundles2/HighQ`.
//! - Uses unambiguous CN markers vs unambiguous Global markers.

use chrono::{Local, NaiveDateTime, TimeZone};
use once_cell::sync::Lazy;
use regex::Regex;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::fs::{self, File};
use std::io::{Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, RwLock};
use std::time::{SystemTime, UNIX_EPOCH};

// ============================================================================
// Realm Classification (ZERO `Bundles2/HighQ` bug!)
// ============================================================================

/// Unambiguous Tencent WeGame CN client files/directories (NEVER present on Global Steam/Epic/Standalone).
const CN_UNAMBIGUOUS_ENTRIES: &[&str] = &[
    "AntiCheatExpert",
    "TCLS",
    "WeGameLauncher.exe",
    "WeGameLauncher",
    "rail_api64.dll",
    "wegame.ini",
    "Tenio",
    "TQM64",
    "rail_files",
    "rail_user_data",
    "qbclient64",
    "gamelet",
    "WeGame",
    "poe2_helper_sdk.dll",
    "MSDKCore.dll",
    "QQOpenSDK.dll",
    "wxlogin.dll",
    "SSOPlatform.dll",
    "GbSpy64.dll",
    "GameBabyConfig64.dat",
    "rail_game_identify.json",
    "tgp_game_info.ini",
    "ACE-BASE",
    "PathOfExile_x64_KG.exe",
];

/// Unambiguous CN Bundles2 subdirectories (explicitly EXCLUDES `HighQ`!).
/// Note: `Simplified Chinese` is checked ONLY AFTER strict Global launcher files
/// (`steam_api64.dll`, `EOSSDK-Win64-Shipping.dll`, `Content.ggpk`, etc.) so a Global
/// client with a third-party Chinese translation patch is NEVER misclassified as CN!
const CN_STRICT_BUNDLES2_SUBDIRS: &[&str] = &["Tencent", "WeGame"];

/// Strict Global platform launcher files (NEVER present in Tencent WeGame CN installs).
const GLOBAL_STRICT_PLATFORM_FILES: &[&str] = &[
    "steam_api64.dll",
    "PathOfExileSteam.exe",
    "PathOfExile_x64Steam.exe",
    "PathOfExileEGS.exe",
    "PathOfExile_x64EGS.exe",
    "PathOfExileEpic.exe",
    "PathOfExile_x64Epic.exe",
    "EOSSDK-Win64-Shipping.dll",
    "Content.ggpk",
    "PackCheck.exe",
];

/// Fallback Global exe files (also present on CN, so checked only after CN checks).
const GLOBAL_FALLBACK_FILES: &[&str] = &[
    "PathOfExile.exe",
    "PathOfExile_x64.exe",
];

/// Detailed client classification result distinguishing Official Standalone (GGG),
/// Steam, Epic, and Tencent CN WeGame cleanly.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClientDirClassification {
    pub path: String,
    pub realm: String,          // "global" | "cn" | "unknown"
    pub client_type: String,    // "official" | "steam" | "epic" | "wegame" | "unknown"
    pub launcher: String,       // "官方客户端 (GGG)" | "Steam" | "Epic" | "WeGame" | "Unknown"
    pub launcher_label: String, // e.g. "国际服 · 官方独立端 (GGG)" / "国际服 · Steam" / "国际服 · Epic" / "腾讯国服 · WeGame"
    pub storage_mode: String,   // "ggpk" | "bundles2" | "unknown"
    pub cn_version: Option<String>,
}

/// Returns `"cn"`, `"global"`, or `"unknown"` for a PoE2 installation directory.
///
/// Guarantees:
/// - Never misclassifies Global Steam/Epic/Standalone installs that contain `Bundles2/HighQ`.
/// - Never misclassifies Global Steam/Epic/Standalone installs that contain a 3rd-party `Bundles2/Simplified Chinese` folder.
/// - Never misclassifies Global installs located under Chinese folder names (e.g. `D:\流放之路2\`).
pub fn classify_poe2_dir_realm(game_dir: &str) -> &'static str {
    let raw = game_dir.trim();
    if raw.is_empty() {
        return "unknown";
    }
    let p = Path::new(raw);

    // Priority 1: Real on-disk file fingerprints
    if p.is_dir() {
        // 1A: Unambiguous Tencent WeGame CN client files/directories (NEVER on Global)
        if p.join("logs").join("Client_CN.txt").is_file() {
            return "cn";
        }
        for marker in CN_UNAMBIGUOUS_ENTRIES {
            if p.join(marker).exists() {
                return "cn";
            }
        }
        let b2 = p.join("Bundles2");
        if b2.is_dir() {
            for cn_sub in CN_STRICT_BUNDLES2_SUBDIRS {
                if b2.join(cn_sub).exists() {
                    return "cn";
                }
            }
            if let Ok(entries) = fs::read_dir(p) {
                for ent in entries.flatten() {
                    let nm = ent.file_name().to_string_lossy().to_lowercase();
                    if nm.contains("rail_user_data")
                        || nm.contains("rail_api")
                        || nm.contains("wegame")
                        || nm.contains("tgp_game")
                        || nm.contains("tenprotect")
                        || nm.contains("anticheatexpert")
                        || nm.contains("tenio")
                    {
                        return "cn";
                    }
                }
            }
        }

        // 1B: Strict Global platform markers (Steam / Epic / GGG Standalone Content.ggpk + PackCheck)
        // Checked BEFORE `Bundles2/Simplified Chinese` so 3rd-party zh patches on Steam/Epic NEVER flip realm to CN!
        if p.join(".egstore").is_dir() {
            return "global";
        }
        for gfile in GLOBAL_STRICT_PLATFORM_FILES {
            if p.join(gfile).is_file() {
                return "global";
            }
        }

        // 1C: Path-based WeGame markers or Bundles2/Simplified Chinese (only if NOT Steam/Epic/GGPK)
        let low_existing = raw.replace('/', "\\").to_lowercase();
        if low_existing.contains("wegame")
            || low_existing.contains("rail_apps")
            || low_existing.contains("\\tgp\\")
            || low_existing.contains("2002052")
            || low_existing.contains("2002320")
            || low_existing.contains("腾讯游戏")
        {
            return "cn";
        }
        if b2.join("Simplified Chinese").exists() {
            return "cn";
        }

        // 1D: Fallback Global executables / loose Bundles2
        for gfile in GLOBAL_FALLBACK_FILES {
            if p.join(gfile).is_file() {
                return "global";
            }
        }
        if b2.join("_.index.bin").is_file() {
            return "global";
        }
    }

    // Priority 2: Platform launcher path heuristics (when dir doesn't exist or lacks files)
    let low = raw.replace('/', "\\").to_lowercase();
    if low.contains("steamapps")
        || low.contains("\\steam\\")
        || low.contains("epic games")
        || low.contains("grinding gear games")
    {
        return "global";
    }
    if low.contains("wegame")
        || low.contains("rail_apps")
        || low.contains("\\tgp\\")
        || low.contains("2002052")
        || low.contains("2002320")
        || low.contains("腾讯游戏")
        || low.contains("client_cn.txt")
    {
        return "cn";
    }
    if low.contains("steam") || low.contains("epic") {
        return "global";
    }
    "unknown"
}

pub fn classify_poe2_dir_detail(game_dir: &str) -> ClientDirClassification {
    let realm = classify_poe2_dir_realm(game_dir).to_string();
    let p = Path::new(game_dir.trim());
    let (client_type, launcher, launcher_label) = infer_launcher_details(p, &realm);
    let storage_mode = if p.join("Bundles2/_.index.bin").is_file() {
        "bundles2".to_string()
    } else if p.join("Content.ggpk").is_file() {
        "ggpk".to_string()
    } else if p.join("Bundles2").is_dir() {
        "bundles2".to_string()
    } else {
        "unknown".to_string()
    };
    let cn_version = if realm == "cn" {
        read_cn_client_version(game_dir)
    } else {
        None
    };
    ClientDirClassification {
        path: game_dir.trim().to_string(),
        realm,
        client_type,
        launcher,
        launcher_label,
        storage_mode,
        cn_version,
    }
}

/// Discovery can use directory-name hints to suggest candidates. Never use
/// those hints alone, a language folder, or just an index from a patch pack
/// to authorize a write to a game installation.
pub(crate) fn validate_patch_target(path: &str, selected: &str) -> Result<ClientDirClassification, String> {
    let dir = Path::new(path.trim());
    if is_likely_poe1_path(path) || !dir.is_dir() {
        return Err("请指定《流放之路 2》的安装根目录。".into());
    }
    let loose = dir.join("Bundles2/_.index.bin").is_file();
    let packed = dir.join("Content.ggpk").is_file();
    if loose == packed {
        return Err(if loose {
            "同时发现两个游戏索引，请核对实际使用的客户端目录，已停止写入。"
        } else {
            "缺少有效的游戏索引，请选择包含 Content.ggpk 或 Bundles2 索引的安装根目录。"
        }.into());
    }
    let info = classify_poe2_dir_detail(path);
    if info.realm != selected || !matches!(selected, "global" | "cn") {
        return Err(format!("所选区服与目录识别结果（{}）不符，请重新选择区服或目录。", info.launcher_label));
    }
    let steam = steam_client(dir);
    let epic = epic_client(dir);
    let has_exe = GLOBAL_FALLBACK_FILES.iter().chain(GLOBAL_STRICT_PLATFORM_FILES.iter())
        .filter(|n| n.starts_with("PathOfExile"))
        .any(|name| dir.join(name).is_file()) || dir.join("PathOfExile_x64_KG.exe").is_file();
    let tencent = CN_UNAMBIGUOUS_ENTRIES.iter().any(|name| dir.join(name).exists())
        || CN_STRICT_BUNDLES2_SUBDIRS.iter().any(|name| dir.join("Bundles2").join(name).exists());
    let supported = match info.client_type.as_str() {
        "official" => packed && !steam && !epic && !tencent,
        "steam" => steam && !epic && !tencent,
        "epic" => epic && !steam && !tencent,
        "wegame" => tencent && !steam && !epic && !packed,
        _ => false,
    };
    if !has_exe || !supported {
        return Err("缺少启动程序、渠道特征不足或相互冲突，已停止写入。请核对独立端、Steam、Epic 或 WeGame 目录。".into());
    }
    Ok(info)
}

pub fn classify_client_txt_realm(path_str: &str) -> &'static str {
    let raw = path_str.trim();
    if raw.is_empty() {
        return "unknown";
    }
    let p = Path::new(raw);
    if p.file_name()
        .and_then(|s| s.to_str())
        .map(|s| s.eq_ignore_ascii_case("client_cn.txt"))
        .unwrap_or(false)
    {
        return "cn";
    }
    if let Some(parent) = p.parent() {
        let gdir = if parent
            .file_name()
            .and_then(|s| s.to_str())
            .map(|s| s.eq_ignore_ascii_case("logs"))
            .unwrap_or(false)
        {
            parent.parent().unwrap_or(parent)
        } else {
            parent
        };
        let det = classify_poe2_dir_realm(&gdir.to_string_lossy());
        if det != "unknown" {
            return det;
        }
    }
    classify_poe2_dir_realm(raw)
}

pub fn is_likely_poe1_path(path_str: &str) -> bool {
    let low = path_str.replace('/', "\\").to_lowercase();
    if low.is_empty() {
        return false;
    }
    if low.contains("path of exile 2")
        || low.contains("pathofexile2")
        || low.contains("poe2")
        || low.contains("poe 2")
        || low.contains("降临")
        || low.contains("降臨")
        || low.contains("流放之路2")
        || low.contains("流放之路 2")
        || low.contains("流放2")
    {
        return false;
    }
    let low_t = format!("{}\\", low.trim_end_matches('\\'));
    low_t.contains("(511)")
        || low_t.contains("\\path of exile\\")
        || low_t.contains("\\流放之路\\")
        || low_t.contains("\\流放之路(")
}

/// Reads Tencent CN client version from `<dir>\TCLS\mmog_data.xml` `<Version>...</Version>`.
pub fn read_cn_client_version(dir: &str) -> Option<String> {
    let xml_path = Path::new(dir).join("TCLS").join("mmog_data.xml");
    let raw = fs::read_to_string(xml_path).ok()?;
    static VER_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"(?is)<\s*Version\s*>\s*([^<\r\n]+?)\s*<\s*/\s*Version\s*>").unwrap());
    VER_RE
        .captures(&raw)
        .and_then(|c| c.get(1))
        .map(|m| m.as_str().trim().to_string())
        .filter(|s| !s.is_empty())
}

// ============================================================================
// Win32 Process Guard (`CreateToolhelp32Snapshot` + exact exe path match)
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProcessGuardStatus {
    pub running: bool,
    pub matched_processes: Vec<String>,
    pub target_dir: Option<String>,
}

#[cfg(windows)]
fn normalize_win_path_prefix(p: &str) -> String {
    let abs = fs::canonicalize(p)
        .map(|pb| pb.to_string_lossy().to_string())
        .unwrap_or_else(|_| p.to_string());
    let cleaned = abs
        .strip_prefix(r"\\?\")
        .unwrap_or(&abs)
        .replace('/', "\\")
        .to_lowercase();
    let trimmed = cleaned.trim_end_matches('\\');
    format!("{trimmed}\\")
}

#[cfg(windows)]
fn query_process_alive_and_path(pid: u32) -> Option<(bool, String)> {
    use windows::core::PWSTR;
    use windows::Win32::Foundation::{CloseHandle, STILL_ACTIVE};
    use windows::Win32::System::Threading::{
        GetExitCodeProcess, OpenProcess, QueryFullProcessImageNameW,
        PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION,
    };

    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid).ok()?;
        let mut exit_code: u32 = STILL_ACTIVE.0 as u32;
        let still_alive = if GetExitCodeProcess(handle, &mut exit_code).is_ok() {
            exit_code == STILL_ACTIVE.0 as u32
        } else {
            true
        };
        let mut img_path = String::new();
        if still_alive {
            let mut buf = [0u16; 1024];
            let mut sz = buf.len() as u32;
            if QueryFullProcessImageNameW(handle, PROCESS_NAME_WIN32, PWSTR(buf.as_mut_ptr()), &mut sz).is_ok()
                && sz > 0
            {
                img_path = String::from_utf16_lossy(&buf[..sz as usize]);
            }
        }
        let _ = CloseHandle(handle);
        Some((still_alive, img_path))
    }
}

#[cfg(windows)]
pub fn is_poe2_running(target_dir: Option<&str>) -> ProcessGuardStatus {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W,
        TH32CS_SNAPPROCESS,
    };

    let target_norm = target_dir
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(normalize_win_path_prefix);

    let mut hits: Vec<String> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();

    unsafe {
        if let Ok(snap) = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) {
            let mut pe = PROCESSENTRY32W {
                dwSize: std::mem::size_of::<PROCESSENTRY32W>() as u32,
                ..Default::default()
            };
            if Process32FirstW(snap, &mut pe).is_ok() {
                loop {
                    let nul = pe.szExeFile.iter().position(|&c| c == 0).unwrap_or(pe.szExeFile.len());
                    let name = String::from_utf16_lossy(&pe.szExeFile[..nul]).trim().to_string();
                    let low = name.to_lowercase();

                    if !low.is_empty()
                        && !low.contains("poe2lab")
                        && !low.contains("poe2_zh_patcher")
                        && !low.contains("poe2_price")
                    {
                        let is_dedicated = low.contains("pathofexile")
                            || low.starts_with("poe2client")
                            || low.starts_with("poe2.exe")
                            || low.starts_with("poe2-");
                        let is_client = low == "client.exe";

                        if is_dedicated || (is_client && target_norm.is_some()) {
                            let (still_alive, img_path) =
                                query_process_alive_and_path(pe.th32ProcessID)
                                    .unwrap_or((true, String::new()));

                            if still_alive {
                                let matched = match (&target_norm, img_path.is_empty()) {
                                    (Some(prefix), false) => {
                                        let norm_img = normalize_win_path_prefix(&img_path);
                                        norm_img.starts_with(prefix)
                                    }
                                    // ACE blocked OpenProcess on a PathOfExile* process: conservatively block writes
                                    (Some(_), true) => is_dedicated,
                                    (None, _) => is_dedicated,
                                };
                                if matched && seen.insert(name.clone()) {
                                    hits.push(name);
                                }
                            }
                        }
                    }

                    if Process32NextW(snap, &mut pe).is_err() {
                        break;
                    }
                }
            }
            let _ = CloseHandle(snap);
        }
    }

    hits.sort();
    ProcessGuardStatus {
        running: !hits.is_empty(),
        matched_processes: hits,
        target_dir: target_dir.map(|s| s.to_string()),
    }
}

#[cfg(not(windows))]
pub fn is_poe2_running(target_dir: Option<&str>) -> ProcessGuardStatus {
    ProcessGuardStatus {
        running: false,
        matched_processes: Vec::new(),
        target_dir: target_dir.map(|s| s.to_string()),
    }
}

#[cfg(windows)]
fn detect_running_poe2_dirs() -> Vec<PathBuf> {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W,
        TH32CS_SNAPPROCESS,
    };

    let mut out = Vec::new();
    let mut seen = HashSet::new();
    unsafe {
        if let Ok(snap) = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) {
            let mut pe = PROCESSENTRY32W {
                dwSize: std::mem::size_of::<PROCESSENTRY32W>() as u32,
                ..Default::default()
            };
            if Process32FirstW(snap, &mut pe).is_ok() {
                loop {
                    let nul = pe.szExeFile.iter().position(|&c| c == 0).unwrap_or(pe.szExeFile.len());
                    let low = String::from_utf16_lossy(&pe.szExeFile[..nul]).to_lowercase();
                    if (low.contains("pathofexile") || low.contains("poe2"))
                        && !low.contains("poe2lab")
                        && !low.contains("patcher")
                    {
                        if let Some((true, img)) = query_process_alive_and_path(pe.th32ProcessID) {
                            if !img.is_empty() {
                                if let Some(parent) = Path::new(&img).parent() {
                                    for cand in [Some(parent), parent.parent()].into_iter().flatten() {
                                        let s = cand.to_string_lossy().to_string();
                                        if !is_likely_poe1_path(&s) && seen.insert(s.to_lowercase()) {
                                            out.push(cand.to_path_buf());
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if Process32NextW(snap, &mut pe).is_err() {
                        break;
                    }
                }
            }
            let _ = CloseHandle(snap);
        }
    }
    out
}

#[cfg(not(windows))]
fn detect_running_poe2_dirs() -> Vec<PathBuf> {
    Vec::new()
}

// ============================================================================
// Auto-Discovery (Processes + Registry + Steam VDF + Epic + Drives)
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GameInstallation {
    pub path: String,
    pub realm: String,
    pub client_type: String,
    pub launcher: String,
    pub launcher_label: String,
    pub storage_mode: String,
    pub client_txt: Option<String>,
    pub cn_version: Option<String>,
    pub has_bundles2: bool,
}

fn is_valid_poe2_game_dir(dir: &Path) -> bool {
    if !dir.is_dir() {
        return false;
    }
    let s = dir.to_string_lossy();
    if is_likely_poe1_path(&s) {
        return false;
    }
    if dir.join("Bundles2").join("_.index.bin").is_file() || dir.join("Bundles2").is_dir() {
        return true;
    }
    if dir.join("Content.ggpk").is_file() {
        return true;
    }
    if let Ok(rd) = fs::read_dir(dir) {
        for ent in rd.flatten() {
            let nm = ent.file_name().to_string_lossy().to_lowercase();
            if nm.ends_with(".exe")
                && !nm.contains("poe2lab")
                && !nm.contains("patcher")
                && (nm.contains("pathofexile") || nm.starts_with("poe2"))
            {
                return true;
            }
        }
    }
    false
}

fn find_client_txt_in_dir(dir: &Path) -> Option<PathBuf> {
    for rel in [
        Path::new("logs").join("Client.txt"),
        Path::new("Logs").join("Client.txt"),
        Path::new("logs").join("Client_CN.txt"),
        Path::new("logs").join("KakaoClient.txt"),
        Path::new("Client").join("logs").join("Client.txt"),
        Path::new("x64").join("logs").join("Client.txt"),
        PathBuf::from("Client.txt"),
    ] {
        let cand = dir.join(rel);
        if cand.is_file() {
            return Some(cand);
        }
    }
    None
}

fn steam_client(dir: &Path) -> bool {
    dir.join("steam_api64.dll").is_file()
        || dir.join("PathOfExileSteam.exe").is_file()
        || dir.join("PathOfExile_x64Steam.exe").is_file()
}

fn epic_client(dir: &Path) -> bool {
    dir.join("EOSSDK-Win64-Shipping.dll").is_file()
        || dir.join("PathOfExileEGS.exe").is_file()
        || dir.join("PathOfExile_x64EGS.exe").is_file()
        || dir.join("PathOfExileEpic.exe").is_file()
        || dir.join("PathOfExile_x64Epic.exe").is_file()
        || dir.join(".egstore").is_dir()
}

fn infer_launcher_details(dir: &Path, realm: &str) -> (String, String, String) {
    if realm == "cn" {
        return (
            "wegame".to_string(),
            "WeGame".to_string(),
            "腾讯国服 · WeGame".to_string(),
        );
    }
    if steam_client(dir) {
        return (
            "steam".to_string(),
            "Steam".to_string(),
            "国际服 · Steam".to_string(),
        );
    }
    if epic_client(dir) {
        return (
            "epic".to_string(),
            "Epic".to_string(),
            "国际服 · Epic".to_string(),
        );
    }
    if dir.join("Content.ggpk").is_file() || dir.join("PackCheck.exe").is_file() {
        return (
            "official".to_string(),
            "官方独立端 (GGG)".to_string(),
            "国际服 · 官方独立端 (GGG)".to_string(),
        );
    }
    let low = dir.to_string_lossy().to_lowercase();
    if low.contains("steam") {
        (
            "steam".to_string(),
            "Steam".to_string(),
            "国际服 · Steam".to_string(),
        )
    } else if low.contains("epic") || low.contains("egs") {
        (
            "epic".to_string(),
            "Epic".to_string(),
            "国际服 · Epic".to_string(),
        )
    } else if realm == "global" {
        (
            "official".to_string(),
            "官方独立端 (GGG)".to_string(),
            "国际服 · 官方独立端 (GGG)".to_string(),
        )
    } else {
        (
            "unknown".to_string(),
            "未知客户端".to_string(),
            "未识别客户端类型".to_string(),
        )
    }
}

fn scan_epic_manifests() -> Vec<PathBuf> {
    let mut out = Vec::new();
    let base = PathBuf::from(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests");
    if let Ok(rd) = fs::read_dir(&base) {
        for ent in rd.flatten() {
            let p = ent.path();
            if p.extension().and_then(|e| e.to_str()).map(|e| e.eq_ignore_ascii_case("item")).unwrap_or(false) {
                if let Ok(raw) = fs::read_to_string(&p) {
                    if let Ok(v) = serde_json::from_str::<serde_json::Value>(&raw) {
                        let dn = v.get("DisplayName").and_then(|x| x.as_str()).unwrap_or("").to_lowercase();
                        let app = v.get("AppName").and_then(|x| x.as_str()).unwrap_or("").to_lowercase();
                        let loc = v.get("InstallLocation").and_then(|x| x.as_str()).unwrap_or("").trim();
                        if !loc.is_empty()
                            && (dn.contains("path of exile 2")
                                || dn.contains("pathofexile2")
                                || app.contains("poe2")
                                || loc.to_lowercase().contains("pathofexile2")
                                || loc.to_lowercase().contains("path of exile 2"))
                        {
                            out.push(PathBuf::from(loc));
                        }
                    }
                }
            }
        }
    }
    out
}

#[cfg(windows)]
fn registry_poe2_roots() -> (Vec<PathBuf>, Vec<PathBuf>) {
    use winreg::enums::*;
    use winreg::RegKey;

    let mut game_roots = Vec::new();
    let mut steam_vdfs = Vec::new();

    let direct_queries: &[(winreg::HKEY, &str, &[&str])] = &[
        (
            HKEY_CURRENT_USER,
            r"Software\GrindingGearGames\Path of Exile 2",
            &["InstallLocation", "InstallDir", "Path"],
        ),
        (
            HKEY_LOCAL_MACHINE,
            r"SOFTWARE\GrindingGearGames\Path of Exile 2",
            &["InstallLocation", "InstallDir", "Path"],
        ),
        (
            HKEY_CURRENT_USER,
            r"Software\Tencent\WeGame",
            &["InstallPath", "RailAppsPath", "GameInstallPath"],
        ),
        (
            HKEY_LOCAL_MACHINE,
            r"SOFTWARE\WOW6432Node\Tencent\WeGame",
            &["InstallPath", "RailAppsPath"],
        ),
    ];

    for (hive, sub, vals) in direct_queries {
        if let Ok(key) = RegKey::predef(*hive).open_subkey(sub) {
            for vn in *vals {
                if let Ok(v) = key.get_value::<String, _>(vn) {
                    let clean = v.trim().trim_matches('"');
                    if !clean.is_empty() {
                        let bp = PathBuf::from(clean);
                        game_roots.push(bp.clone());
                        game_roots.push(bp.join("rail_apps"));
                        if let Some(p) = bp.parent() {
                            game_roots.push(p.join("WeGameApps").join("rail_apps"));
                        }
                    }
                }
            }
        }
    }

    // Steam paths from registry
    for (hive, sub, vn) in [
        (HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ] {
        if let Ok(key) = RegKey::predef(hive).open_subkey(sub) {
            if let Ok(sp) = key.get_value::<String, _>(vn) {
                let p_steam = PathBuf::from(sp.trim().replace('/', "\\"));
                steam_vdfs.push(p_steam.join("steamapps").join("libraryfolders.vdf"));
                game_roots.push(p_steam.join("steamapps").join("common").join("Path of Exile 2"));
            }
        }
    }

    // Standard Windows Uninstall registry entries
    for (hive, sub) in [
        (HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ] {
        if let Ok(uninstall) = RegKey::predef(hive).open_subkey(sub) {
            for name in uninstall.enum_keys().flatten() {
                if let Ok(sk) = uninstall.open_subkey(&name) {
                    let dn = sk.get_value::<String, _>("DisplayName").unwrap_or_default().to_lowercase();
                    if dn.contains("path of exile 2")
                        || dn.contains("流放之路：降临")
                        || dn.contains("流放之路降临")
                        || dn.contains("流放之路2")
                    {
                        for k in ["InstallLocation", "InstallPath"] {
                            if let Ok(loc) = sk.get_value::<String, _>(k) {
                                let clean = loc.trim().trim_matches('"');
                                if !clean.is_empty() {
                                    game_roots.push(PathBuf::from(clean));
                                    break;
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    (game_roots, steam_vdfs)
}

#[cfg(not(windows))]
fn registry_poe2_roots() -> (Vec<PathBuf>, Vec<PathBuf>) {
    (Vec::new(), Vec::new())
}

fn parse_steam_library_vdf(vdf_path: &Path) -> Vec<PathBuf> {
    let mut libs = Vec::new();
    let Ok(txt) = fs::read_to_string(vdf_path) else {
        return libs;
    };
    static PATH_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r#""path"\s+"([^"]+)""#).unwrap());
    for cap in PATH_RE.captures_iter(&txt) {
        if let Some(m) = cap.get(1) {
            let p = m.as_str().replace("\\\\", "\\");
            libs.push(PathBuf::from(p).join("steamapps").join("common").join("Path of Exile 2"));
        }
    }
    libs
}

/// Auto-discover all PoE2 installations across processes, registry, Steam VDF, Epic Games, WeGame, and drive roots.
pub fn detect_poe2_installations(extra_dirs: &[String]) -> Vec<GameInstallation> {
    let mut candidate_dirs: Vec<PathBuf> = Vec::new();

    // 1) Configured & running dirs first
    for d in extra_dirs {
        let t = d.trim();
        if !t.is_empty() {
            candidate_dirs.push(PathBuf::from(t));
        }
    }
    candidate_dirs.extend(detect_running_poe2_dirs());

    // 2) Registry, Epic Launcher Manifests & Steam VDF
    let (reg_roots, mut vdfs) = registry_poe2_roots();
    candidate_dirs.extend(scan_epic_manifests());
    vdfs.push(PathBuf::from(r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"));
    vdfs.push(PathBuf::from(r"C:\Program Files\Steam\steamapps\libraryfolders.vdf"));

    for rr in reg_roots {
        candidate_dirs.push(rr.clone());
        if rr.is_dir() {
            if let Ok(rd) = fs::read_dir(&rr) {
                for ch in rd.flatten() {
                    if ch.path().is_dir() {
                        candidate_dirs.push(ch.path());
                    }
                }
            }
        }
    }

    // 3) Drive roots C:\..Z:\
    let common_rels = [
        r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2",
        r"Program Files\Steam\steamapps\common\Path of Exile 2",
        r"SteamLibrary\steamapps\common\Path of Exile 2",
        r"Steam\steamapps\common\Path of Exile 2",
        r"Games\SteamLibrary\steamapps\common\Path of Exile 2",
        r"Games\Path of Exile 2",
        r"Game\Path of Exile 2",
        r"Path of Exile 2",
        r"PoE2",
        r"Program Files (x86)\Grinding Gear Games\Path of Exile 2",
        r"Program Files\Grinding Gear Games\Path of Exile 2",
        r"Grinding Gear Games\Path of Exile 2",
        // Epic Games: check both `PathOfExile2` (official EGS folder) and `Path of Exile 2`
        r"Program Files\Epic Games\PathOfExile2",
        r"Program Files (x86)\Epic Games\PathOfExile2",
        r"Epic Games\PathOfExile2",
        r"Games\Epic Games\PathOfExile2",
        r"Program Files\Epic Games\Path of Exile 2",
        r"Epic Games\Path of Exile 2",
        // WeGame CN
        r"WeGameApps\rail_apps\流放之路：降临",
        r"WeGameApps\rail_apps\流放之路降临",
        r"WeGameApps\rail_apps\流放之路2",
        r"WeGameApps\rail_apps\Path of Exile 2",
        r"Program Files (x86)\WeGameApps\rail_apps\流放之路：降临",
        r"Tencent\WeGameApps\rail_apps\流放之路：降临",
        r"腾讯游戏\流放之路：降临",
        r"流放之路：降临",
    ];
    let scan_parents = [
        r"Program Files (x86)\Grinding Gear Games",
        r"Program Files\Grinding Gear Games",
        r"Grinding Gear Games",
        r"Program Files\Epic Games",
        r"Program Files (x86)\Epic Games",
        r"WeGameApps\rail_apps",
        r"WeGame\rail_apps",
        r"TGP\rail_apps",
        r"Program Files (x86)\WeGameApps\rail_apps",
        r"Program Files\WeGameApps\rail_apps",
        r"Tencent\WeGameApps\rail_apps",
        r"Games\WeGameApps\rail_apps",
        r"Epic Games",
        r"Games",
        r"Game",
        r"腾讯游戏",
    ];

    for ch in b'C'..=b'Z' {
        let drv = PathBuf::from(format!("{}:\\", ch as char));
        if !drv.exists() {
            continue;
        }
        for vrel in [
            r"Steam\steamapps\libraryfolders.vdf",
            r"Games\Steam\steamapps\libraryfolders.vdf",
            r"SteamLibrary\libraryfolders.vdf",
        ] {
            let vp = drv.join(vrel);
            if vp.is_file() {
                vdfs.push(vp);
            }
        }
        for rel in common_rels {
            candidate_dirs.push(drv.join(rel));
        }
        for prel in scan_parents {
            let pdir = drv.join(prel);
            if pdir.is_dir() {
                if let Ok(rd) = fs::read_dir(&pdir) {
                    for ent in rd.flatten() {
                        if ent.path().is_dir() {
                            candidate_dirs.push(ent.path());
                        }
                    }
                }
            }
        }
    }

    for vdf in vdfs {
        if vdf.is_file() {
            candidate_dirs.extend(parse_steam_library_vdf(&vdf));
        }
    }

    let mut results = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();

    for cand in candidate_dirs {
        // Auto-check nested `PathOfExile2\Bundles2` if user pointed to Epic Games root
        let resolved_dir = if !is_valid_poe2_game_dir(&cand) && cand.join("PathOfExile2").join("Bundles2").is_dir() {
            cand.join("PathOfExile2")
        } else {
            cand
        };

        if !is_valid_poe2_game_dir(&resolved_dir) {
            continue;
        }
        let canon = fs::canonicalize(&resolved_dir)
            .map(|p| {
                let s = p.to_string_lossy().to_string();
                s.strip_prefix(r"\\?\").unwrap_or(&s).to_string()
            })
            .unwrap_or_else(|_| resolved_dir.to_string_lossy().to_string());
        let key = canon.to_lowercase();
        if !seen.insert(key) {
            continue;
        }
        let realm = classify_poe2_dir_realm(&canon).to_string();
        let client_txt = find_client_txt_in_dir(Path::new(&canon))
            .map(|p| p.to_string_lossy().to_string());
        let cn_version = if realm == "cn" {
            read_cn_client_version(&canon)
        } else {
            None
        };
        let has_bundles2 = Path::new(&canon).join("Bundles2").join("_.index.bin").is_file()
            || Path::new(&canon).join("Bundles2").is_dir();
        let storage_mode = if Path::new(&canon).join("Bundles2/_.index.bin").is_file() {
            "bundles2".to_string()
        } else if Path::new(&canon).join("Content.ggpk").is_file() {
            "ggpk".to_string()
        } else if has_bundles2 {
            "bundles2".to_string()
        } else {
            "unknown".to_string()
        };
        let (client_type, launcher, launcher_label) = infer_launcher_details(Path::new(&canon), &realm);

        results.push(GameInstallation {
            path: canon,
            realm,
            client_type,
            launcher,
            launcher_label,
            storage_mode,
            client_txt,
            cn_version,
            has_bundles2,
        });
    }

    results
}

pub fn detect_client_txt_paths(extra_dirs: &[String], prefer_realm: Option<&str>) -> Vec<String> {
    let installs = detect_poe2_installations(extra_dirs);
    let mut paths: Vec<String> = installs
        .into_iter()
        .filter_map(|i| i.client_txt)
        .collect();

    let mut dedup = HashSet::new();
    paths.retain(|p| dedup.insert(p.to_lowercase()));

    let pref = prefer_realm.unwrap_or("").trim().to_lowercase();
    paths.sort_by(|a, b| {
        let rank = |sp: &str| -> i32 {
            if pref == "cn" || pref == "global" {
                let r = classify_client_txt_realm(sp);
                if r == pref { 0 } else if r == "unknown" { 1 } else { 2 }
            } else {
                0
            }
        };
        let mtime = |sp: &str| -> u64 {
            fs::metadata(sp)
                .and_then(|m| m.modified())
                .and_then(|t| t.duration_since(UNIX_EPOCH).map_err(|_| std::io::Error::other("time")))
                .map(|d| d.as_secs())
                .unwrap_or(0)
        };
        rank(a).cmp(&rank(b)).then_with(|| mtime(b).cmp(&mtime(a)))
    });
    paths
}

// ============================================================================
// PoE2 1.0.0c Maps, Hideouts & Campaign Zones
// ============================================================================

const NON_MAP_HINTS: &[&str] = &[
    "hideout", "藏身处", "藏身處",
    "clearfell encampment", "清风营地", "清風營地",
    "ardura caravan", "阿杜拉商队", "阿杜拉商隊",
    "ziggurat encampment", "金字塔营地", "金字塔營地",
    "ziggurat refuge", "金字塔避难所", "金字塔避難所",
    "高塔避难所", "高塔避難所",
    "kingsmarch", "金司马区", "金司馬區",
    "the rogue harbour", "登录", "character selection", "角色选择",
    "trial of the sekhemas", "the temple of chaos",
    "town", "encampment", "refuge", "caravan", "hub",
    "oriath docks", "overseer's tower",
];

static MAP_EN_TO_CN: Lazy<HashMap<&'static str, &'static str>> = Lazy::new(|| {
    HashMap::from([
        // Hideouts (including 3 new 1.0.0c hideouts!)
        ("limestone hideout", "石灰岩藏身处"),
        ("canal hideout", "运河藏身处"),
        ("shrine hideout", "神殿藏身处"),
        ("felled hideout", "伐木藏身处"),
        ("dreadnought hideout", "无畏舰藏身处"),
        ("oriath hideout", "奥瑞亚藏身处"),
        ("karui shores hideout", "卡鲁海岸藏身处"),
        ("sunken cathedral hideout", "沉没大教堂藏身处"),
        ("alpine hideout", "高山藏身处"),
        ("arboreal hideout", "林木藏身处"),
        ("backstreet hideout", "暗巷藏身处"),
        // Towns & Hubs
        ("ziggurat refuge", "金字塔避难所"),
        ("ziggurat encampment", "金字塔营地"),
        ("clearfell encampment", "清风营地"),
        ("ardura caravan", "阿杜拉商队"),
        ("kingsmarch", "金司马区"),
        ("the rogue harbour", "盗贼港湾"),
        // Citadels / Pinnacle Bosses / Trials
        ("copper citadel", "青铜要塞（首领）"),
        ("iron citadel", "钢铁要塞（首领）"),
        ("stone citadel", "岩石要塞（首领）"),
        ("the burning monolith", "炽燃巨石（仲裁者）"),
        ("twisted domain", "扭曲领域（裂隙领主）"),
        ("crux of nothingness", "虚无核心（迷雾之王）"),
        ("simulacrum", "拟像裂隙"),
        ("trial of the sekhemas", "丝克玛试炼"),
        ("the trial of chaos", "混沌试炼"),
        ("the temple of chaos", "混沌神殿"),
        ("moment of zen", "禅意时刻"),
        ("untainted paradise", "纯净乐园"),
        ("vaults of kamasa", "卡玛萨宝库"),
        ("castaway", "荒岛遗民"),
        // Towers
        ("lost towers", "失落高塔"),
        ("swamp tower", "沼泽高塔"),
        ("bluff", "峭壁高塔"),
        ("mesa", "平顶高塔"),
        ("alpine ridge", "高山脊高塔"),
        ("sinking spire", "沉没尖塔"),
        // 1.0.0c — 10 New Act 5 Endgame Maps
        ("oriath square", "奥瑞亚广场"),
        ("the ruined square", "残破广场"),
        ("ruined square", "残破广场"),
        ("the ossuary", "藏骨堂"),
        ("ossuary", "藏骨堂"),
        ("the reliquary", "圣物厅"),
        ("reliquary", "圣物厅"),
        ("control blocks", "监禁区"),
        ("the torched courts", "焦焚庭院"),
        ("torched courts", "焦焚庭院"),
        ("chamber of innocence", "圣洁大堂"),
        ("cathedral rooftop", "大教堂屋顶"),
        ("the slave pens", "奴隶监牢"),
        ("slave pens", "奴隶监牢"),
        ("templar courts", "圣堂庭院"),
        // Core PoE2 1.0 Endgame Atlas Maps
        ("blooming field", "繁花原野"),
        ("savannah", "热带草原"),
        ("steppe", "大草原"),
        ("sandspit", "沙洲"),
        ("oasis", "绿洲"),
        ("crypt", "地穴"),
        ("augury", "占卜之地"),
        ("mire", "泥沼"),
        ("slick", "油泥之地"),
        ("willow", "柳林"),
        ("creek", "溪谷"),
        ("decay", "腐朽之地"),
        ("sump", "污沼"),
        ("sun temple", "太阳神殿"),
        ("forge", "熔炉"),
        ("channel", "水道"),
        ("seepage", "渗水坑"),
        ("ravine", "峡谷"),
        ("steaming springs", "蒸汽温泉"),
        ("rustbowl", "锈蚀盆地"),
        ("vaal factory", "瓦尔工厂"),
        ("vaal foundry", "瓦尔铸造厂"),
        ("vaal city", "瓦尔之城"),
        ("fortress", "要塞"),
        ("crimson shores", "猩红海岸"),
        ("sulphuric caverns", "硫磺洞窟"),
        ("hidden grotto", "隐秘石窟"),
        ("backwash", "回流湿地"),
        ("bloodwood", "血木林"),
        ("rupture", "裂口"),
        ("headland", "海角"),
        ("hive", "虫巢"),
        ("abomination", "憎恶之地"),
        ("abyss", "深渊裂谷"),
        ("acropolis", "卫城"),
        ("arid lake", "干涸湖泊"),
        ("atoll", "环礁"),
        ("barrows", "古冢"),
        ("bastille", "堡垒"),
        ("beach", "海滩"),
        ("burial bog", "葬泥沼泽"),
        ("canyon", "大峡谷"),
        ("caverns", "幽暗洞穴"),
        ("cenotes", "天然井"),
        ("cliffside", "崖壁"),
        ("colosseum", "竞技场"),
        ("conduit", "魔力导管"),
        ("crater", "陨石坑"),
        ("creekside", "溪畔"),
        ("deserted", "荒芜之地"),
        ("derelict mansion", "废弃庄园"),
        ("dunes", "沙丘"),
        ("estuary", "河口"),
        ("excavation", "挖掘场"),
        ("fields", "原野"),
        ("flooded mine", "淹水矿井"),
        ("forest", "密林"),
        ("fractured lake", "破裂之湖"),
        ("fungal hollow", "菌丝洞穴"),
        ("gardens", "花园"),
        ("glacier", "冰川"),
        ("graveyard", "墓地"),
        ("grimhaven", "阴森避风港"),
        ("grotto", "岩窟"),
        ("haunted mansion", "闹鬼庄园"),
        ("highland", "高地"),
        ("iceberg", "冰山"),
        ("infested valley", "虫害山谷"),
        ("jungle valley", "丛林山谷"),
        ("karst", "喀斯特溶洞"),
        ("lair", "兽穴"),
        ("marsh", "湿地"),
        ("mausoleum", "陵墓"),
        ("mineshaft", "矿道"),
        ("molten vault", "熔岩宝库"),
        ("necropolis", "冥城"),
        ("orchard", "果园"),
        ("outpost", "前哨站"),
        ("overgrown", "蔓生遗迹"),
        ("peninsula", "半岛"),
        ("plateau", "高原"),
        ("promenade", "林荫道"),
        ("quarry", "采石场"),
        ("ramparts", "城墙"),
        ("reef", "暗礁"),
        ("ruins", "废墟"),
        ("sanctuary", "圣殿"),
        ("scrublands", "灌木荒原"),
        ("sewers", "下水道"),
        ("shore", "海岸"),
        ("shrine", "神祠"),
        ("silo", "筒仓"),
        ("spider lair", "蜘蛛巢穴"),
        ("strand", "海滨"),
        ("stronghold", "据点"),
        ("submerged passage", "水下通道"),
        ("summit", "山巅"),
        ("temple", "神庙"),
        ("thicket", "荆棘丛"),
        ("tomb", "古墓"),
        ("tower", "高塔"),
        ("trench", "战壕"),
        ("tundra", "冻土"),
        ("undercity", "地下城"),
        ("vaalsanctum", "瓦尔圣所"),
        ("wasteland", "荒原"),
        ("waterways", "水路"),
        ("wetlands", "湿地荒原"),
        ("woodland", "林地"),
        // Campaign towns & internal PoE2 area codes
        ("g1_town", "清风营地"),
        ("g1 town", "清风营地"),
        ("g2_town", "阿杜拉商队"),
        ("g2 town", "阿杜拉商队"),
        ("g3_town", "金字塔营地"),
        ("g3 town", "金字塔营地"),
        ("g4_town", "金司马区"),
        ("g4 town", "金司马区"),
        ("g5_town", "奥瑞亚港口"),
        ("g5 town", "奥瑞亚港口"),
        ("endgame_town", "异界庇护所"),
        ("endgame town", "异界庇护所"),
        ("g1_1", "河岸"),
        // Campaign zones (Act 1-5)
        ("clearfell", "清风旷野"),
        ("mud burrow", "泥潭巢穴"),
        ("grelwood", "格雷林"),
        ("red vale", "赤红山谷"),
        ("grim tangle", "阴森荆棘"),
        ("cemetery of the eternals", "永恒墓地"),
        ("hunting grounds", "狩猎场"),
        ("freythorn", "弗雷荆棘"),
        ("ogham farmland", "奥格姆农田"),
        ("ogham village", "奥格姆村庄"),
        ("ogham manor", "奥格姆庄园"),
        ("vastiri outskirts", "瓦斯提里郊区"),
        ("mawduun quarry", "莫顿采石场"),
        ("mawdun quarry", "莫顿采石场"),
        ("traitor's passage", "叛徒通道"),
        ("halani gates", "哈拉尼之门"),
        ("keth", "凯斯"),
        ("the lost city", "失落之城"),
        ("deshar", "德沙尔"),
        ("the dreadnought", "无畏舰"),
        ("sandswept marsh", "风沙沼泽"),
        ("jungle ruins", "丛林遗迹"),
        ("infested barrens", "虫害荒地"),
        ("the drowned city", "沉没之城"),
        ("utzaal", "乌扎尔"),
        ("aggorat", "阿戈拉特"),
        ("the black chambers", "漆黑密室"),
        ("whakapanu island", "鲸骨岛"),
        ("eye of hinekora", "希内克拉之眼"),
        ("holten", "霍尔滕"),
        ("khari bazaar", "卡里集市"),
        ("kriar village", "克里亚村"),
    ])
});

pub fn is_hideout_or_town(zone: &str) -> bool {
    let low = zone.trim().to_lowercase();
    if low.is_empty() {
        return true;
    }
    NON_MAP_HINTS.iter().any(|h| low.contains(h))
}

pub fn translate_zone_to_cn(raw_zone: &str) -> String {
    let s = raw_zone.trim();
    if s.is_empty() || s.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
        return s.to_string();
    }
    static CODE_PREF_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"^(?:Map|Endgame|Tower|Atlas|G\d+_\d+_?)").unwrap());
    static CAMEL_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"([a-z])([A-Z])").unwrap());

    let cleaned = CODE_PREF_RE.replace(s, "").replace('_', " ");
    let cleaned = CAMEL_RE.replace_all(&cleaned, "$1 $2").trim().to_string();
    let s_low = s.to_lowercase();
    let c_low = cleaned.to_lowercase();

    if let Some(&cn) = MAP_EN_TO_CN.get(s_low.as_str()).or_else(|| MAP_EN_TO_CN.get(c_low.as_str())) {
        return cn.to_string();
    }
    let no_the = c_low.strip_prefix("the ").unwrap_or(&c_low).trim();
    if let Some(&cn) = MAP_EN_TO_CN.get(no_the) {
        return cn.to_string();
    }
    if c_low.contains("hideout") {
        return "藏身处".to_string();
    }
    if c_low.contains("citadel") {
        return format!("异界要塞 ({cleaned})");
    }
    if c_low.contains("tower") {
        return format!("异界高塔 ({cleaned})");
    }
    if cleaned.is_empty() { s.to_string() } else { cleaned }
}

pub fn area_level_to_tier(area_lvl: u32) -> u32 {
    if area_lvl < 65 { 0 } else { (area_lvl - 64).clamp(1, 16) }
}

// ============================================================================
// Client.txt Real-Time Parser & Tailer
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MapRunRecord {
    pub zone: String,
    pub zone_cn: String,
    pub tier: u32,
    pub start_time: String,
    pub start_ts: f64,
    pub last_ts: f64,
    pub duration_sec: u64,
    pub portals: u32,
    pub deaths: u32,
    pub whispers: u32,
    pub area_level: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActiveMapRun {
    pub zone: String,
    pub zone_cn: String,
    pub tier: u32,
    pub start_time: String,
    pub start_ts: f64,
    pub elapsed_sec: u64,
    pub deaths: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WhisperEvent {
    pub id: String,
    pub time: String,
    pub ts: f64,
    pub sender: String,
    pub message: String,
    pub is_trade: bool,
    pub direction: String, // "sell" (incoming) | "buy" (outgoing)
    pub item: Option<String>,
    pub price_amount: Option<f64>,
    pub price_currency: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct LogSnapshot {
    pub watching: bool,
    pub path: String,
    pub detected_paths: Vec<String>,
    pub current_zone: String,
    pub zone_start_ts: f64,
    pub in_map: bool,
    pub active_run: Option<ActiveMapRun>,
    pub run_count: usize,
    pub total_map_sec: u64,
    pub avg_sec: u64,
    pub fast_sec: u64,
    pub maps_per_hour: f64,
    pub hideout_sec: u64,
    pub hideout_pct: u32,
    pub total_deaths: u32,
    pub detected_character: String,
    pub trade_whisper_count: usize,
    pub div_per_hour: f64,
    pub net_div: f64,
    pub recent_runs: Vec<MapRunRecord>,
    pub recent_whispers: Vec<WhisperEvent>,
}

static LOG_LINE_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"^\u{feff}?(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[[^\]]+\]\s*(.*)$").unwrap()
});
static ENTERED_EN_RE: Lazy<Regex> =
    Lazy::new(|| Regex::new(r"(?i)[:：]\s*You have entered\s+(.+?)[.。]?\s*$").unwrap());
static ENTERED_CN_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?:[:：]\s*)?(?:你已进入|你已進入|你进入了|你已經進入|你已经进入|已进入|已進入|进入区域|進入區域)\s*[:：]?\s*(.+?)[.。]?\s*$").unwrap()
});
static GEN_AREA_RE: Lazy<Regex> =
    Lazy::new(|| Regex::new(r#"(?i)Generating\s+level\s+(\d+)\s+area\s+"([^"]+)""#).unwrap());
static DEATH_RE: Lazy<Regex> =
    Lazy::new(|| Regex::new(r"(?i)(has been slain|已被击杀|被击杀了|被殺死了|阵亡了|你死亡了)").unwrap());
static CHAR_SELF_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)[:：]\s*([^\s:：<>]{2,32})\s*(?:has been slain|is now level\s+\d+|已被击杀|被击杀了|被殺死了|现在达到了\s*\d+\s*级|已达到\s*\d+\s*级)").unwrap()
});
static WHISPER_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)@(From|To|来自|來自|发给|發給|发送给|發送給|给|給|向)\s+(?:<[^>]+>\s*)?([^:：]+)[:：]\s*(.+)$").unwrap()
});
static TRADE_EN_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)like\s+to\s+buy\s+your\s+(.+?)\s+(?:listed\s+for|for\s+my)\s+([\d.,]+)\s+([A-Za-z][A-Za-z' ]{0,24})").unwrap()
});
static TRADE_CN_RE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?:想购买|想購買|想买|想買).*?(?:标价|標價|定价|定價)\s*([\d.,]+)\s*([A-Za-z\u{4e00}-\u{9fff}]+?)\s*的\s*([^(\n（]+)").unwrap()
});

fn parse_trade_fields(body: &str) -> (bool, Option<String>, Option<f64>, Option<String>) {
    if let Some(c) = TRADE_EN_RE.captures(body) {
        let item = c.get(1).map(|m| m.as_str().trim().to_string());
        let amt = c.get(2).and_then(|m| m.as_str().replace(',', "").parse::<f64>().ok());
        let cur = c.get(3).map(|m| m.as_str().trim().to_string());
        return (true, item, amt, cur);
    }
    if let Some(c) = TRADE_CN_RE.captures(body) {
        let amt = c.get(1).and_then(|m| m.as_str().replace(',', "").parse::<f64>().ok());
        let cur = c.get(2).map(|m| m.as_str().trim().to_string());
        let item = c.get(3).map(|m| m.as_str().trim().to_string());
        return (true, item, amt, cur);
    }
    let low = body.to_lowercase();
    let is_trade = low.contains("would like to buy")
        || low.contains("wtb ")
        || low.contains("listed for")
        || low.contains("我想买")
        || low.contains("我想购买")
        || low.contains("标价")
        || low.contains("神圣")
        || low.contains("崇高");
    (is_trade, None, None, None)
}

pub fn parse_log_lines(
    lines: &[&str],
    now_ts: Option<f64>,
    d2e: f64,
    cost_per_map_ex: f64,
    est_loot_per_map_ex: f64,
) -> LogSnapshot {
    let now = now_ts.unwrap_or_else(|| {
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_secs_f64())
            .unwrap_or(0.0)
    });

    let mut runs: Vec<MapRunRecord> = Vec::new();
    let mut whispers: Vec<WhisperEvent> = Vec::new();
    let mut cur_zone = String::new();
    let mut cur_zone_start = 0.0_f64;
    let mut cur_map: Option<MapRunRecord> = None;
    let mut hideout_sec = 0.0_f64;
    let mut total_deaths = 0_u32;
    let mut detected_char = String::new();

    let mut pending_area_lvl = 0_u32;
    let mut pending_area_ts = 0.0_f64;

    let has_chat_enter = lines
        .iter()
        .any(|ln| ENTERED_EN_RE.is_match(ln) || ENTERED_CN_RE.is_match(ln));

    let close_map = |cm: &mut Option<MapRunRecord>, end_ts: f64, runs_vec: &mut Vec<MapRunRecord>| {
        if let Some(mut rec) = cm.take() {
            let dur = (end_ts - rec.start_ts).max(1.0) as u64;
            if dur <= 3600 {
                rec.duration_sec = dur;
                runs_vec.push(rec);
            }
        }
    };

    let record_zone = |zone: &str,
                       ts: f64,
                       ts_str: &str,
                       area_lvl: u32,
                       cur_zone: &mut String,
                       cur_zone_start: &mut f64,
                       cur_map: &mut Option<MapRunRecord>,
                       hideout_sec: &mut f64,
                       runs_vec: &mut Vec<MapRunRecord>| {
        if !cur_zone.is_empty() && *cur_zone_start > 0.0 && is_hideout_or_town(cur_zone) {
            let gap = (ts - *cur_zone_start).max(0.0);
            if gap <= 1800.0 {
                *hideout_sec += gap;
            }
        }

        if is_hideout_or_town(zone) {
            if let Some(ref cm) = cur_map {
                if (ts - cm.last_ts) > 600.0 {
                    let lt = cm.last_ts;
                    close_map(cur_map, lt, runs_vec);
                }
            }
        } else {
            let zone_cn = translate_zone_to_cn(zone);
            let tier_n = area_level_to_tier(area_lvl);
            let disp_zone = if area_lvl >= 65 && !zone_cn.contains("Lv.") {
                format!("{zone_cn} (T{tier_n}·Lv.{area_lvl})")
            } else {
                zone_cn.clone()
            };

            let same_open_map = cur_map.as_ref().map(|cm| {
                (cm.zone == disp_zone || cm.zone_cn == zone_cn) && (ts - cm.last_ts) <= 600.0
            }).unwrap_or(false);

            if same_open_map {
                if let Some(cm) = cur_map.as_mut() {
                    cm.portals += 1;
                    cm.last_ts = ts;
                }
            } else {
                close_map(cur_map, ts, runs_vec);
                let start_hhmmss = ts_str.get(ts_str.len().saturating_sub(8)..).unwrap_or("").to_string();
                *cur_map = Some(MapRunRecord {
                    zone: disp_zone,
                    zone_cn,
                    tier: tier_n,
                    start_time: start_hhmmss,
                    start_ts: ts,
                    last_ts: ts,
                    duration_sec: 0,
                    portals: 1,
                    deaths: 0,
                    whispers: 0,
                    area_level: area_lvl,
                });
            }
        }
        *cur_zone = translate_zone_to_cn(zone);
        *cur_zone_start = ts;
    };

    for raw in lines {
        let Some(caps) = LOG_LINE_RE.captures(raw.trim()) else {
            continue;
        };
        let ts_str = caps.get(1).map(|m| m.as_str()).unwrap_or("");
        let msg = caps.get(2).map(|m| m.as_str()).unwrap_or("");
        let Ok(dt) = NaiveDateTime::parse_from_str(ts_str, "%Y/%m/%d %H:%M:%S") else {
            continue;
        };
        // CRITICAL FIX: Client.txt timestamps are written in LOCAL system time (e.g. UTC+8),
        // NOT UTC! Using `and_utc()` shifted `start_ts` +8h into the future, causing elapsed_sec = 0 always!
        let ts = Local
            .from_local_datetime(&dt)
            .earliest()
            .or_else(|| Local.from_local_datetime(&dt).latest())
            .map(|ldt| ldt.timestamp() as f64)
            .unwrap_or_else(|| dt.and_utc().timestamp() as f64);

        if let Some(gc) = GEN_AREA_RE.captures(msg) {
            pending_area_lvl = gc.get(1).and_then(|m| m.as_str().parse().ok()).unwrap_or(0);
            let code = gc.get(2).map(|m| m.as_str().trim()).unwrap_or("");
            pending_area_ts = ts;
            if !has_chat_enter && !code.is_empty() {
                record_zone(
                    code,
                    ts,
                    ts_str,
                    pending_area_lvl,
                    &mut cur_zone,
                    &mut cur_zone_start,
                    &mut cur_map,
                    &mut hideout_sec,
                    &mut runs,
                );
            }
            continue;
        }

        if let Some(wc) = WHISPER_RE.captures(msg) {
            let tag = wc.get(1).map(|m| m.as_str().to_lowercase()).unwrap_or_default();
            let outgoing = matches!(tag.as_str(), "to" | "发给" | "發給" | "发送给" | "發送給" | "给" | "給" | "向");
            let sender = wc.get(2).map(|m| m.as_str().trim().to_string()).unwrap_or_default();
            let body = wc.get(3).map(|m| m.as_str().trim().to_string()).unwrap_or_default();
            let (is_trade, item, price_amount, price_currency) = parse_trade_fields(&body);
            let mut hasher = Sha256::new();
            hasher.update(format!("{}|{}|{}", ts as i64, sender, body).as_bytes());
            let id = format!("w_{:x}", hasher.finalize())[..14].to_string();
            let time_s = ts_str.get(ts_str.len().saturating_sub(8)..).unwrap_or("").to_string();

            if !outgoing && is_trade {
                if let Some(cm) = cur_map.as_mut() {
                    cm.whispers += 1;
                }
            }
            whispers.push(WhisperEvent {
                id,
                time: time_s,
                ts,
                sender,
                message: body.chars().take(180).collect(),
                is_trade,
                direction: if outgoing { "buy".to_string() } else { "sell".to_string() },
                item,
                price_amount,
                price_currency,
            });
            continue;
        }

        if let Some(cc) = CHAR_SELF_RE.captures(msg) {
            if let Some(m) = cc.get(1) {
                let c = m.as_str().trim();
                let cl = c.to_lowercase();
                if !c.is_empty() && !cl.starts_with("you") && !c.starts_with('你') && !cl.starts_with("the") {
                    detected_char = c.to_string();
                }
            }
        }

        if DEATH_RE.is_match(msg) {
            total_deaths += 1;
            if let Some(cm) = cur_map.as_mut() {
                cm.deaths += 1;
            }
            continue;
        }

        if let Some(ec) = ENTERED_EN_RE.captures(msg).or_else(|| ENTERED_CN_RE.captures(msg)) {
            if let Some(m) = ec.get(1) {
                let zone = m.as_str().trim().trim_start_matches([':', '：', ' ']).trim_end_matches(['.', '。']);
                let lvl = if (ts - pending_area_ts).abs() <= 25.0 { pending_area_lvl } else { 0 };
                record_zone(
                    zone,
                    ts,
                    ts_str,
                    lvl,
                    &mut cur_zone,
                    &mut cur_zone_start,
                    &mut cur_map,
                    &mut hideout_sec,
                    &mut runs,
                );
            }
        }
    }

    let mut active_run = None;
    if let Some(ref cm) = cur_map {
        let elapsed = (now - cm.start_ts).max(0.0) as u64;
        if !is_hideout_or_town(&cur_zone) && elapsed <= 3600 {
            active_run = Some(ActiveMapRun {
                zone: cm.zone.clone(),
                zone_cn: cm.zone_cn.clone(),
                tier: cm.tier,
                start_time: cm.start_time.clone(),
                start_ts: cm.start_ts,
                elapsed_sec: elapsed,
                deaths: cm.deaths,
            });
        } else {
            let end_ts = cm.last_ts + 30.0;
            close_map(&mut cur_map, end_ts, &mut runs);
        }
    }

    let total_map_sec: u64 = runs.iter().map(|r| r.duration_sec).sum();
    let run_count = runs.len();
    let avg_sec = if run_count > 0 { total_map_sec / run_count as u64 } else { 0 };
    let fast_sec = runs.iter().map(|r| r.duration_sec).min().unwrap_or(0);
    let total_active = total_map_sec as f64 + hideout_sec;
    let hideout_pct = if total_active > 0.0 {
        ((hideout_sec / total_active) * 100.0).round() as u32
    } else {
        0
    };
    let maps_per_hour = if total_active >= 60.0 {
        ((run_count as f64 / (total_active / 3600.0)) * 10.0).round() / 10.0
    } else {
        run_count as f64
    };

    let d2e_safe = d2e.max(1.0);
    let net_ex_per_map = (est_loot_per_map_ex - cost_per_map_ex).max(0.0);
    let net_div = ((run_count as f64 * net_ex_per_map) / d2e_safe * 100.0).round() / 100.0;
    let div_per_hour = if total_active >= 60.0 {
        ((net_div / (total_active / 3600.0)) * 100.0).round() / 100.0
    } else {
        0.0
    };

    let trade_whisper_count = whispers.iter().filter(|w| w.is_trade).count();
    let recent_runs: Vec<MapRunRecord> = runs.into_iter().rev().take(40).collect();
    let recent_whispers: Vec<WhisperEvent> = whispers.into_iter().rev().take(20).collect();

    LogSnapshot {
        watching: false,
        path: String::new(),
        detected_paths: Vec::new(),
        current_zone: if cur_zone.is_empty() { "等待进入游戏区域".to_string() } else { cur_zone },
        zone_start_ts: cur_zone_start,
        in_map: active_run.is_some(),
        active_run,
        run_count,
        total_map_sec,
        avg_sec,
        fast_sec,
        maps_per_hour,
        hideout_sec: hideout_sec as u64,
        hideout_pct,
        total_deaths,
        detected_character: detected_char,
        trade_whisper_count,
        div_per_hour,
        net_div,
        recent_runs,
        recent_whispers,
    }
}

#[derive(Clone)]
pub struct ClientLogWatcher {
    path: Arc<RwLock<String>>,
    snapshot: Arc<RwLock<LogSnapshot>>,
    running: Arc<AtomicBool>,
}

impl ClientLogWatcher {
    pub fn new() -> Self {
        Self {
            path: Arc::new(RwLock::new(String::new())),
            snapshot: Arc::new(RwLock::new(LogSnapshot::default())),
            running: Arc::new(AtomicBool::new(false)),
        }
    }

    pub fn set_path(&self, new_path: String) -> LogSnapshot {
        {
            let mut g = self.path.write().unwrap_or_else(|e| e.into_inner());
            *g = new_path.trim().to_string();
        }
        self.poll_once(180.0, 6.0, 28.0).0
    }

    pub fn get_snapshot(&self) -> LogSnapshot {
        let mut snap = self.snapshot.read().unwrap_or_else(|e| e.into_inner()).clone();
        if let Some(ref mut ar) = snap.active_run {
            let now = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map(|d| d.as_secs_f64())
                .unwrap_or(ar.start_ts);
            ar.elapsed_sec = (now - ar.start_ts).max(0.0) as u64;
        }
        snap
    }

    /// Reads the tail 1.5MB of `Client.txt` and returns `(snapshot, newly_arrived_trade_whispers)`.
    pub fn poll_once(&self, d2e: f64, cost_per_map_ex: f64, loot_per_map_ex: f64) -> (LogSnapshot, Vec<WhisperEvent>) {
        let cur_path = self.path.read().unwrap_or_else(|e| e.into_inner()).clone();
        let p = Path::new(&cur_path);
        if cur_path.is_empty() || !p.is_file() {
            let mut empty = LogSnapshot::default();
            empty.current_zone = "等待配置或自动发现 Client.txt".to_string();
            empty.path = cur_path;
            *self.snapshot.write().unwrap_or_else(|e| e.into_inner()) = empty.clone();
            return (empty, Vec::new());
        }

        let tail_bytes: u64 = 1_500_000;
        let Ok(mut f) = File::open(p) else {
            return (self.get_snapshot(), Vec::new());
        };
        let len = f.metadata().map(|m| m.len()).unwrap_or(0);
        if len > tail_bytes {
            let _ = f.seek(SeekFrom::Start(len - tail_bytes));
        }
        let mut buf = Vec::new();
        if f.read_to_end(&mut buf).is_err() {
            return (self.get_snapshot(), Vec::new());
        }
        let raw = String::from_utf8_lossy(&buf);
        let mut lines: Vec<&str> = raw.lines().collect();
        if len > tail_bytes && !lines.is_empty() {
            lines.remove(0); // Drop partial first line
        }

        let mut next = parse_log_lines(&lines, None, d2e, cost_per_map_ex, loot_per_map_ex);
        next.watching = true;
        next.path = cur_path;

        let prev_ids: HashSet<String> = {
            let guard = self.snapshot.read().unwrap_or_else(|e| e.into_inner());
            guard.recent_whispers.iter().map(|w| w.id.clone()).collect()
        };
        let was_initialized = !prev_ids.is_empty();
        let new_trades: Vec<WhisperEvent> = if was_initialized {
            next.recent_whispers
                .iter()
                .filter(|w| w.is_trade && !prev_ids.contains(&w.id))
                .cloned()
                .collect()
        } else {
            Vec::new()
        };

        *self.snapshot.write().unwrap_or_else(|e| e.into_inner()) = next.clone();
        (next, new_trades)
    }

    pub fn start_background<F, W>(&self, initial_path: String, on_snapshot: F, on_trade: W)
    where
        F: Fn(LogSnapshot) + Send + Sync + 'static,
        W: Fn(WhisperEvent) + Send + Sync + 'static,
    {
        if !initial_path.trim().is_empty() {
            let mut g = self.path.write().unwrap_or_else(|e| e.into_inner());
            *g = initial_path.trim().to_string();
        }
        if self.running.swap(true, Ordering::AcqRel) {
            return;
        }
        let watcher = self.clone();
        std::thread::Builder::new()
            .name("poe2-client-log-tailer".to_string())
            .spawn(move || {
                let mut last_sig: (String, u64, u64) = (String::new(), 0, 0);
                while watcher.running.load(Ordering::Acquire) {
                    let cur = watcher.path.read().unwrap_or_else(|e| e.into_inner()).clone();
                    if !cur.is_empty() {
                        if let Ok(md) = fs::metadata(&cur) {
                            let sz = md.len();
                            let mt = md
                                .modified()
                                .and_then(|t| t.duration_since(UNIX_EPOCH).map_err(|_| std::io::Error::other("t")))
                                .map(|d| d.as_secs())
                                .unwrap_or(0);
                            let sig = (cur.clone(), sz, mt);
                            if sig != last_sig {
                                last_sig = sig;
                                let (snap, trades) = watcher.poll_once(180.0, 6.0, 28.0);
                                on_snapshot(snap);
                                for tw in trades {
                                    on_trade(tw);
                                }
                            }
                        }
                    }
                    std::thread::sleep(std::time::Duration::from_millis(1200));
                }
            })
            .ok();
    }

    pub fn stop(&self) {
        self.running.store(false, Ordering::Release);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn patch_target_requires_matching_platform_executable_and_index() {
        for (channel, exe, marker, realm) in [
            ("official", "PathOfExile_x64.exe", "PackCheck.exe", "global"),
            ("steam", "PathOfExile_x64Steam.exe", "steam_api64.dll", "global"),
            ("epic", "PathOfExile_x64EGS.exe", "EOSSDK-Win64-Shipping.dll", "global"),
            ("wegame", "PathOfExile_x64.exe", "rail_api64.dll", "cn"),
        ] {
            let temp = tempdir().unwrap();
            let dir = temp.path();
            let path = dir.to_string_lossy();
            fs::create_dir_all(dir.join("Bundles2/Simplified Chinese")).unwrap();
            fs::create_dir_all(dir.join("Bundles2/HighQ")).unwrap();
            fs::write(dir.join(marker), b"marker").unwrap();
            let (index, other) = if channel == "official" {
                ("Content.ggpk", "Bundles2/_.index.bin")
            } else {
                ("Bundles2/_.index.bin", "Content.ggpk")
            };
            fs::write(dir.join(index), b"index").unwrap();
            assert!(validate_patch_target(&path, realm).is_err());
            fs::write(dir.join(exe), b"exe").unwrap();
            let info = validate_patch_target(&path, realm).unwrap();
            assert_eq!(info.client_type, channel);
            assert!(validate_patch_target(&path, if realm == "cn" { "global" } else { "cn" }).is_err());
            fs::write(dir.join(other), b"index").unwrap();
            assert!(validate_patch_target(&path, realm).is_err());
        }
    }

    #[test]
    fn patch_target_rejects_folder_hints_and_mixed_platform_files() {
        let tmp = tempdir().unwrap();
        let dir = tmp.path().join("SteamApps/Path of Exile 2");
        let path = dir.to_string_lossy();
        fs::create_dir_all(dir.join("Bundles2")).unwrap();
        fs::write(dir.join("Bundles2/_.index.bin"), b"idx").unwrap();
        fs::write(dir.join("PathOfExile.exe"), b"exe").unwrap();
        assert!(validate_patch_target(&path, "global").is_err());
        fs::write(dir.join("steam_api64.dll"), b"dll").unwrap();
        fs::create_dir(dir.join(".egstore")).unwrap();
        assert!(validate_patch_target(&path, "global").is_err());
        fs::create_dir(dir.join("TCLS")).unwrap();
        assert!(validate_patch_target(&path, "cn").is_err());
        assert!(validate_patch_target(&path, "global").is_err());
    }

    #[test]
    fn classify_steam_with_bundles2_highq_is_global() {
        let dir = tempdir().unwrap();
        let root = dir.path().join("流放之路2_Steam测试");
        fs::create_dir_all(root.join("Bundles2").join("HighQ")).unwrap();
        fs::write(root.join("Bundles2").join("_.index.bin"), b"idx").unwrap();
        fs::write(root.join("steam_api64.dll"), b"dll").unwrap();
        fs::write(root.join("PathOfExileSteam.exe"), b"exe").unwrap();

        assert_eq!(classify_poe2_dir_realm(&root.to_string_lossy()), "global");
    }

    #[test]
    fn classify_chinese_dir_with_only_bundles2_highq_is_global() {
        let dir = tempdir().unwrap();
        let root = dir.path().join("流放之路2");
        fs::create_dir_all(root.join("Bundles2").join("HighQ")).unwrap();
        fs::write(root.join("Bundles2").join("_.index.bin"), b"idx").unwrap();

        // Wish #2 / #11 regression test: Bundles2/HighQ MUST NEVER trigger CN classification!
        assert_eq!(classify_poe2_dir_realm(&root.to_string_lossy()), "global");
    }

    #[test]
    fn classify_epic_with_highq_is_global() {
        let dir = tempdir().unwrap();
        let root = dir.path().join("Epic Games").join("PathOfExile2");
        fs::create_dir_all(root.join("Bundles2").join("HighQ")).unwrap();
        fs::write(root.join("PathOfExileEGS.exe"), b"exe").unwrap();
        fs::write(root.join("EOSSDK-Win64-Shipping.dll"), b"dll").unwrap();

        assert_eq!(classify_poe2_dir_realm(&root.to_string_lossy()), "global");
    }

    #[test]
    fn classify_cn_markers_are_cn() {
        let dir = tempdir().unwrap();
        let root = dir.path().join("PoE2_CN");
        fs::create_dir_all(root.join("TCLS")).unwrap();
        fs::create_dir_all(root.join("Bundles2").join("HighQ")).unwrap();
        fs::write(root.join("rail_api64.dll"), b"dll").unwrap();

        assert_eq!(classify_poe2_dir_realm(&root.to_string_lossy()), "cn");

        let dir2 = tempdir().unwrap();
        let root2 = dir2.path().join("PoE2_CN_Log");
        fs::create_dir_all(root2.join("logs")).unwrap();
        fs::write(root2.join("logs").join("Client_CN.txt"), b"log").unwrap();
        assert_eq!(classify_poe2_dir_realm(&root2.to_string_lossy()), "cn");
    }

    #[test]
    fn read_cn_client_version_from_mmog_data_xml() {
        let dir = tempdir().unwrap();
        fs::create_dir_all(dir.path().join("TCLS")).unwrap();
        fs::write(
            dir.path().join("TCLS").join("mmog_data.xml"),
            r#"<?xml version="1.0" encoding="utf-8"?><MmoData><Version>1.0.0.48</Version></MmoData>"#,
        )
        .unwrap();

        assert_eq!(
            read_cn_client_version(&dir.path().to_string_lossy()).as_deref(),
            Some("1.0.0.48")
        );
    }

    #[test]
    fn classify_global_with_third_party_simplified_chinese_is_still_global() {
        let dir = tempdir().unwrap();
        let root = dir.path().join("Path of Exile 2 Steam");
        fs::create_dir_all(root.join("Bundles2").join("Simplified Chinese")).unwrap();
        fs::write(root.join("Bundles2").join("_.index.bin"), b"idx").unwrap();
        fs::write(root.join("steam_api64.dll"), b"dll").unwrap();
        let detail = classify_poe2_dir_detail(&root.to_string_lossy());
        assert_eq!(detail.realm, "global");
        assert_eq!(detail.client_type, "steam");

        let dir_ggg = tempdir().unwrap();
        let root_ggg = dir_ggg.path().join("官方客户端");
        fs::create_dir_all(&root_ggg).unwrap();
        fs::write(root_ggg.join("Content.ggpk"), b"ggpk").unwrap();
        fs::write(root_ggg.join("PackCheck.exe"), b"exe").unwrap();
        let d_ggg = classify_poe2_dir_detail(&root_ggg.to_string_lossy());
        assert_eq!(d_ggg.realm, "global");
        assert_eq!(d_ggg.client_type, "official");
        assert_eq!(d_ggg.storage_mode, "ggpk");
    }

    #[test]
    fn parse_log_lines_handles_act5_maps_hideouts_deaths_whispers() {
        let sample = vec![
            r#"2026/12/20 20:00:00 100 1a [INFO Client 1] : You have entered Oriath Hideout."#,
            r#"2026/12/20 20:00:30 130 1a [INFO Client 1] Generating level 79 area "MapOriathSquare""#,
            r#"2026/12/20 20:00:32 132 1a [INFO Client 1] : You have entered Oriath Square."#,
            r#"2026/12/20 20:02:10 230 1a [INFO Client 1] : ExileAlpha has been slain."#,
            r#"2026/12/20 20:03:00 280 1a [INFO Client 1] @From TraderBob: Hi, I would like to buy your Omen of Whittling listed for 4 divine in Conquerors"#,
            r#"2026/12/20 20:04:00 340 1a [INFO Client 1] : You have entered Sunken Cathedral Hideout."#,
            r#"2026/12/20 20:04:30 370 1a [INFO Client 1] : 你已进入 圣洁大堂。"#,
            r#"2026/12/20 20:07:30 550 1a [INFO Client 1] : You have entered Karui Shores Hideout."#,
        ];

        let end_local = Local
            .from_local_datetime(&NaiveDateTime::parse_from_str("2026/12/20 20:08:20", "%Y/%m/%d %H:%M:%S").unwrap())
            .earliest()
            .unwrap()
            .timestamp() as f64;
        let snap = parse_log_lines(&sample, Some(end_local), 180.0, 5.0, 35.0);
        assert_eq!(snap.current_zone, "卡鲁海岸藏身处");
        assert!(!snap.in_map);
        assert_eq!(snap.total_deaths, 1);
        assert_eq!(snap.detected_character, "ExileAlpha");
        assert_eq!(snap.trade_whisper_count, 1);
        assert_eq!(snap.run_count, 2);
        assert!(snap.total_map_sec > 200);
        assert_eq!(snap.recent_runs[1].zone_cn, "奥瑞亚广场");
        assert_eq!(snap.recent_runs[1].tier, 15);
        assert!(snap.net_div > 0.0);

        // Verify live in-map elapsed_sec ticks properly in local timezone!
        let active_sample = vec![
            r#"2026/12/20 20:00:00 100 1a [INFO Client 1] Generating level 79 area "MapOriathSquare""#,
            r#"2026/12/20 20:00:02 102 1a [INFO Client 1] : You have entered Oriath Square."#,
        ];
        let after_95s = Local
            .from_local_datetime(&NaiveDateTime::parse_from_str("2026/12/20 20:01:37", "%Y/%m/%d %H:%M:%S").unwrap())
            .earliest()
            .unwrap()
            .timestamp() as f64;
        let snap_live = parse_log_lines(&active_sample, Some(after_95s), 180.0, 5.0, 35.0);
        assert!(snap_live.in_map);
        assert_eq!(snap_live.active_run.as_ref().unwrap().elapsed_sec, 95);
    }
}
