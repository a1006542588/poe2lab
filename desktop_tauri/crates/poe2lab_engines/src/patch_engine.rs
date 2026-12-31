//! Pure Rust PoE2 1.0 Client Patch & Procedural DDS Icon Orchestrator.
//!
//! 100% PoE2 Lab original clean-room implementation (zero third-party attribution):
//! - `poe2lab_bundle_tool.exe` subprocess orchestrator with streaming progress callbacks
//! - Dynamic 5-tier HEX truecolor price formatter + CN Zero-Rename V3 price-check-safe mode
//! - Pure Rust `.datc64` binary parser & surgical UTF-16LE writer (0xBB*8 + 4-byte double-null)
//! - 8-Tablet independent `.it` + private `.csd` isolation builder (`BaseItemTypes +40`)
//! - Full Gameplay QOL `.datc64` 9-Pack (each independently toggleable)
//! - Enhanced `.csd` Affix Engine (Value-Only `{0}` coloring, T1-T3 tiers, negative `#|-1` alerts,
//!   Foretold Bounty highlights, Sanctum/Monster/Expedition/Chest/Map CSDs, `CLR_CAUTION = <rgb(254,153,0)>`)
//! - Procedural RGBA8/BGRA8 & DXT5/BC3 `.dds` + `.dds.header` Icon Stamper (`image` + `ab_glyph`)
//! - Emergency Tools (Reset Game Language to English, Backup Manager, One-Click Preset Bundles).

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use image::{imageops::FilterType, Rgba, RgbaImage};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::LazyLock;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

use crate::font_vfx_engine::{decode_utf16le_or_utf8, encode_utf16le_bom_crlf};

mod gear_additional;
mod gear_catalog;
mod gear_style;

pub const DATC64_MAGIC: [u8; 8] = [0xBB; 8];
pub const CLR_LETHAL: &str = "brequelwarning";
pub const CLR_CAUTION: &str = "<rgb(254,153,0)>";
pub const CLR_PROFIT: &str = "questitem";
pub const CLR_SAFE: &str = "talismanmod";
pub const CLR_T0_GOLD: &str = "nemesismod";
pub const CLR_T1_PURPLE: &str = "archnemesismodchaospurple";
pub const CLR_T2_CYAN: &str = "divination";
// Previous numeric-only tint, for migrating installed Lab rows only.
const CLR_ROLL_NEUTRAL: &str = "rgb(193,201,218)";
pub const CLR_PREFIX: &str = "itemprefix";
pub const CLR_SUFFIX: &str = "itemsuffix";

// =========================================================================
// 1. Bundle Tool Subprocess Orchestrator (with Progress Callback)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PatchProgressEvent {
    pub stage: String,
    pub percent: u8,
    pub message: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BundleToolResult {
    pub command: String,
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub parsed_json: Option<Value>,
}

#[derive(Debug, Clone)]
pub struct BundleToolClient {
    pub exe_path: PathBuf,
    pub game_dir: PathBuf,
    pub backup_dir: PathBuf,
}

impl BundleToolClient {
    pub fn new(exe_path: PathBuf, game_dir: PathBuf, backup_dir: Option<PathBuf>) -> Self {
        let bdir = backup_dir.unwrap_or_else(|| game_dir.join(".poe2lab_price_backup"));
        Self {
            exe_path,
            game_dir,
            backup_dir: bdir,
        }
    }

    pub fn run_subcommand<F>(
        &self,
        subcommand: &str,
        extra_args: &[String],
        mut on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        if !self.exe_path.is_file() {
            return Err(format!(
                "poe2lab_bundle_tool.exe not found at {}",
                self.exe_path.display()
            ));
        }
        let mut args: Vec<String> = vec![
            subcommand.to_string(),
            "--game".to_string(),
            self.game_dir.to_string_lossy().into_owned(),
            "--backup-dir".to_string(),
            self.backup_dir.to_string_lossy().into_owned(),
        ];
        args.extend_from_slice(extra_args);

        on_progress(PatchProgressEvent {
            stage: subcommand.to_string(),
            percent: 5,
            message: format!("启动 bundle_tool: {}", subcommand),
        });

        let mut cmd = Command::new(&self.exe_path);
        cmd.args(&args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        {
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("Failed spawning poe2lab_bundle_tool: {}", e))?;

        // Drain stdout concurrently on a dedicated thread so a >4 KB JSON response
        // on stdout can NEVER fill the Windows OS pipe buffer and deadlock while reading stderr.
        let stdout_handle = child.stdout.take().map(|mut stdout| {
            std::thread::spawn(move || {
                use std::io::Read;
                let mut buf = String::new();
                let _ = stdout.read_to_string(&mut buf);
                buf
            })
        });

        let mut stderr_lines = Vec::new();
        if let Some(stderr) = child.stderr.take() {
            let reader = BufReader::new(stderr);
            let mut pct: u8 = 15;
            for line in reader.lines().map_while(Result::ok) {
                pct = pct.saturating_add(5).min(90);
                on_progress(PatchProgressEvent {
                    stage: subcommand.to_string(),
                    percent: pct,
                    message: line.clone(),
                });
                stderr_lines.push(line);
            }
        }

        let stdout_str = stdout_handle
            .and_then(|h| h.join().ok())
            .unwrap_or_default();

        let status = child
            .wait()
            .map_err(|e| format!("Failed waiting for poe2lab_bundle_tool: {}", e))?;
        let code = status.code().unwrap_or(-1);
        let parsed_json = serde_json::from_str::<Value>(stdout_str.trim()).ok();

        on_progress(PatchProgressEvent {
            stage: subcommand.to_string(),
            percent: 100,
            message: format!("完成 {} (exit={})", subcommand, code),
        });

        Ok(BundleToolResult {
            command: subcommand.to_string(),
            exit_code: code,
            stdout: stdout_str,
            stderr: stderr_lines.join("\n"),
            parsed_json,
        })
    }

    pub fn inspect<F>(&self, fast: bool, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let args = if fast {
            vec!["--fast".to_string()]
        } else {
            vec![]
        };
        self.run_subcommand("inspect", &args, on_progress)
    }

    pub fn extract<F>(
        &self,
        out_dir: &Path,
        paths: &[String],
        from_live: bool,
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        self.extract_ext(out_dir, paths, from_live, false, on_progress)
    }

    pub fn extract_from_zh_base<F>(
        &self,
        out_dir: &Path,
        paths: &[String],
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        self.extract_ext(out_dir, paths, false, true, on_progress)
    }

    fn extract_ext<F>(
        &self,
        out_dir: &Path,
        paths: &[String],
        from_live: bool,
        from_zh_base: bool,
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        fs::create_dir_all(out_dir).map_err(|e| format!("Create out_dir failed: {}", e))?;
        let pf = out_dir.join("_poe2lab_paths.json");
        let json = serde_json::to_string(paths).map_err(|e| e.to_string())?;
        fs::write(&pf, json.as_bytes()).map_err(|e| e.to_string())?;
        let mut args = vec![
            "--out".into(),
            out_dir.to_string_lossy().into_owned(),
            "--paths-file".into(),
            pf.to_string_lossy().into_owned(),
            "--skip-missing-bundles".into(),
        ];
        if from_live {
            args.push("--from-live".into());
        } else if from_zh_base {
            args.push("--from-zh-base".into());
        }
        self.run_subcommand("extract", &args, on_progress)
    }

    pub fn apply<F>(
        &self,
        stage_dir: &Path,
        merge: bool,
        preserve_zh: bool,
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        self.apply_with_conflict(stage_dir, merge, preserve_zh, None, on_progress)
    }

    pub fn apply_with_conflict<F>(
        &self,
        stage_dir: &Path,
        merge: bool,
        preserve_zh: bool,
        conflict_mode: Option<&str>,
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let mut args = vec![
            "--stage-dir".into(),
            stage_dir.to_string_lossy().into_owned(),
        ];
        if merge {
            args.push("--merge".into());
        }
        if preserve_zh {
            args.push("--preserve-zh".into());
        }
        if let Some(cm) = conflict_mode.map(str::trim).filter(|s| !s.is_empty()) {
            args.push("--conflict-mode".into());
            args.push(cm.to_string());
        }
        self.run_subcommand("apply", &args, on_progress)
    }

    pub fn apply_global_zh<F>(
        &self,
        mode: &str,
        glossary: Option<&Path>,
        on_progress: F,
    ) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let mut args = vec!["--mode".into(), mode.to_string()];
        if let Some(g) = glossary {
            args.push("--glossary".into());
            args.push(g.to_string_lossy().into_owned());
        }
        self.run_subcommand("apply-global-zh", &args, on_progress)
    }

    pub fn apply_vfx<F>(&self, stage_dir: &Path, index: &str, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let args = vec![
            "--stage-dir".into(),
            stage_dir.to_string_lossy().into_owned(),
            "--expected-index-sha".into(),
            index.into(),
        ];
        self.run_subcommand("apply-vfx", &args, on_progress)
    }

    pub fn restore<F>(&self, logical: bool, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let args = if logical {
            vec!["--logical".into()]
        } else {
            vec![]
        };
        self.run_subcommand("restore", &args, on_progress)
    }

    pub fn restore_vfx<F>(&self, index: &str, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        self.run_subcommand("restore-vfx", &["--expected-index-sha".into(), index.into()], on_progress)
    }

    pub fn list_paths<F>(&self, prefix: Option<&str>, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let args = match prefix {
            Some(p) => vec!["--prefix".into(), p.to_string()],
            None => vec![],
        };
        self.run_subcommand("list-paths", &args, on_progress)
    }
}

// =========================================================================
// 2. Dynamic 5-Tier HEX Truecolor Price Formatter & Surgical Tag Stripper
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PriceTier {
    Low,
    Chaos,
    HighChaos,
    Divine,
    TopDivine,
}

impl PriceTier {
    pub fn key(self) -> &'static str {
        match self {
            Self::Low => "low",
            Self::Chaos => "chaos",
            Self::HighChaos => "high_chaos",
            Self::Divine => "divine",
            Self::TopDivine => "top_divine",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PriceColorThresholds {
    #[serde(default)]
    pub plain_text: bool,
    pub t0_divine: f64,
    pub high_c_chaos: f64,
    pub divine_exalted: f64,
    pub chaos_exalted: f64,
    pub source: String,
    /// Per-tier color override: `"auto"` or `"#RRGGBB"`.
    pub palette: BTreeMap<String, String>,
}

impl Default for PriceColorThresholds {
    fn default() -> Self {
        let mut palette = BTreeMap::new();
        for k in ["low", "chaos", "high_chaos", "divine", "top_divine"] {
            palette.insert(k.to_string(), "auto".to_string());
        }
        Self {
            plain_text: false,
            t0_divine: 10.0,
            high_c_chaos: 10.0,
            divine_exalted: 180.0,
            chaos_exalted: 3.0,
            source: "default".into(),
            palette,
        }
    }
}

fn log_percentile(vals: &[f64], q: f64) -> f64 {
    let mut ordered: Vec<f64> = vals
        .iter()
        .copied()
        .filter(|v| *v > 0.0 && v.is_finite())
        .collect();
    if ordered.is_empty() {
        return 0.0;
    }
    ordered.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let pos = (ordered.len() - 1) as f64 * q;
    let lo = pos.floor() as usize;
    let hi = (lo + 1).min(ordered.len() - 1);
    let frac = pos - lo as f64;
    (ordered[lo].ln() * (1.0 - frac) + ordered[hi].ln() * frac).exp()
}

pub fn compute_price_color_thresholds(
    exalted_values: &[f64],
    d2e: f64,
    d2c: f64,
    palette_override: Option<&BTreeMap<String, String>>,
) -> PriceColorThresholds {
    // Never silently raise a valid early-season exchange rate to a fixed floor.
    let de = if d2e.is_finite() && d2e > 0.0 { d2e } else { 0.0 };
    let dc = if d2c.is_finite() && d2c > 0.0 { d2c } else { 0.0 };
    let ce = if dc > 0.0 { de / dc } else { 0.0 };

    let mut d_vals = Vec::new();
    let mut c_vals = Vec::new();
    for &v in exalted_values {
        if v <= 0.0 || !v.is_finite() || de <= 0.0 || ce <= 0.0 {
            continue;
        }
        let dv = v / de;
        let cv = v / ce;
        if dv >= 1.0 {
            d_vals.push(dv);
        } else if cv >= 1.0 {
            c_vals.push(cv);
        }
    }

    let d_core: Vec<f64> = d_vals.iter().copied().filter(|&v| v <= 200.0).collect();
    let d_src = if d_core.is_empty() { &d_vals } else { &d_core };
    let mut used_market = false;
    let t0_divine = if d_src.len() >= 8 {
        used_market = true;
        log_percentile(d_src, 0.85).max(3.0)
    } else if d_src.len() >= 2 {
        used_market = true;
        (log_percentile(d_src, 0.50) * 1.5).clamp(3.0, 25.0)
    } else {
        (de.sqrt() * 0.8).clamp(3.0, 25.0)
    };

    let high_c_chaos = if dc > 1.0 {
        let geo_c = dc.sqrt();
        let cap_c = dc * 0.85;
        if c_vals.len() >= 8 {
            used_market = true;
            log_percentile(&c_vals, 0.80).max(geo_c).min(cap_c)
        } else {
            (dc * 0.25).max(geo_c).min(cap_c)
        }
    } else {
        10.0
    };

    let mut palette = PriceColorThresholds::default().palette;
    if let Some(ov) = palette_override {
        for (k, v) in ov {
            if palette.contains_key(k) {
                let s = v.trim();
                if s.eq_ignore_ascii_case("auto") || parse_hex6(s).is_some() {
                    palette.insert(k.clone(), s.to_ascii_uppercase());
                }
            }
        }
    }

    PriceColorThresholds {
        plain_text: false,
        t0_divine: (t0_divine * 100.0).round() / 100.0,
        high_c_chaos: (high_c_chaos * 100.0).round() / 100.0,
        divine_exalted: de,
        chaos_exalted: ce,
        source: if used_market {
            "dynamic-market+rates".into()
        } else {
            "dynamic-rates".into()
        },
        palette,
    }
}

fn parse_hex6(s: &str) -> Option<(u8, u8, u8)> {
    let hex = s.trim().strip_prefix('#').unwrap_or(s.trim());
    if hex.len() != 6 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let r = u8::from_str_radix(&hex[0..2], 16).ok()?;
    let g = u8::from_str_radix(&hex[2..4], 16).ok()?;
    let b = u8::from_str_radix(&hex[4..6], 16).ok()?;
    Some((r, g, b))
}

pub fn classify_price_tier(ex_val: f64, th: &PriceColorThresholds) -> PriceTier {
    if ex_val <= 0.0 || !ex_val.is_finite() || th.divine_exalted <= 0.0 || th.chaos_exalted <= 0.0 {
        return PriceTier::Low;
    }
    let dv = ex_val / th.divine_exalted;
    let cv = ex_val / th.chaos_exalted;
    if dv >= 0.995 {
        if dv >= th.t0_divine {
            PriceTier::TopDivine
        } else {
            PriceTier::Divine
        }
    } else if cv >= 0.995 && th.chaos_exalted > 1.01 {
        if cv >= th.high_c_chaos {
            PriceTier::HighChaos
        } else {
            PriceTier::Chaos
        }
    } else {
        PriceTier::Low
    }
}

/// Formats price text using PoE2 native `<tag>{...}` (DAT) or `<tag>{{...}}` (CSD),
/// supporting `<rgb(r,g,b)>` custom HEX truecolor and `<fire>{<gradient:rare>{...}}` top-divine gradient!
pub fn style_price_text(
    price_text: &str,
    tier: PriceTier,
    th: &PriceColorThresholds,
    csd: bool,
) -> String {
    let clean = price_text.trim();
    if th.plain_text {
        return clean.to_owned();
    }
    if clean.is_empty() {
        return String::new();
    }
    let custom_spec = th
        .palette
        .get(tier.key())
        .map(|s| s.as_str())
        .unwrap_or("auto");

    let mut tags: Vec<String> = if !custom_spec.eq_ignore_ascii_case("auto") {
        if let Some((r, g, b)) = parse_hex6(custom_spec) {
            vec![format!("rgb({},{},{})", r, g, b)]
        } else {
            native_tier_tags(tier)
        }
    } else {
        native_tier_tags(tier)
    };

    if csd && matches!(tier, PriceTier::Divine | PriceTier::TopDivine) {
        tags.insert(0, "b".to_string());
    }
    if tags.is_empty() {
        return clean.to_string();
    }
    let (op, cl) = if csd { ("{{", "}}") } else { ("{", "}") };
    let mut out = clean.to_string();
    for tag in tags.iter().rev() {
        out = format!("<{}>{}{}{}", tag, op, out, cl);
    }
    out
}

fn native_tier_tags(tier: PriceTier) -> Vec<String> {
    match tier {
        PriceTier::Low => vec![],
        PriceTier::Chaos => vec!["cold".into()],
        PriceTier::HighChaos => vec!["prophecy".into()],
        PriceTier::Divine => vec!["rare".into()],
        PriceTier::TopDivine => vec!["fire".into(), "gradient:rare".into()],
    }
}

/// User-customizable D / C / E unit ladder & label style (restores full v2 price formatting!).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PriceCurrencyConfig {
    #[serde(default = "default_true")]
    pub enable_d: bool,
    #[serde(default = "default_true")]
    pub enable_c: bool,
    #[serde(default = "default_true")]
    pub enable_e: bool,
    #[serde(default = "default_d_min")]
    pub d_min_d: f64,
    #[serde(default = "default_c_min")]
    pub c_min_c: f64,
    #[serde(default = "default_lbl_d")]
    pub label_d: String,
    #[serde(default = "default_lbl_c")]
    pub label_c: String,
    #[serde(default = "default_lbl_e")]
    pub label_e: String,
    /// `"auto"` | `"e"` | `"c"` | `"d"` — how Divine Orb itself displays today's live rate!
    #[serde(default = "default_div_show")]
    pub divine_show_in: String,
    /// `"equals_suffix"` (`名=价`) | `"prefix"` (`[价] 名`) | `"suffix"` (`名 [价]`) | `"markup"` (`[价|名]`)
    #[serde(default = "default_tag_style")]
    pub style: String,
    /// Closed set: every supported marker can also be removed on a later refresh.
    #[serde(default)]
    pub marker: String,
    #[serde(default = "default_min_ex")]
    pub min_exalted: f64,
}

fn default_true() -> bool { true }
fn default_d_min() -> f64 { 1.0 }
fn default_c_min() -> f64 { 3.0 }
fn default_lbl_d() -> String { "D".into() }
fn default_lbl_c() -> String { "C".into() }
fn default_lbl_e() -> String { "E".into() }
fn default_div_show() -> String { "auto".into() }
fn default_tag_style() -> String { "equals_suffix".into() }
fn default_min_ex() -> f64 { 0.0 }

impl Default for PriceCurrencyConfig {
    fn default() -> Self {
        Self {
            enable_d: true,
            enable_c: true,
            enable_e: true,
            d_min_d: 1.0,
            c_min_c: 3.0,
            label_d: "D".into(),
            label_c: "C".into(),
            label_e: "E".into(),
            divine_show_in: "auto".into(),
            style: "equals_suffix".into(),
            marker: String::new(),
            min_exalted: default_min_ex(),
        }
    }
}

fn format_unit_amount(val: f64, unit: &str) -> String {
    if val <= 0.0 || !val.is_finite() {
        return String::new();
    }
    // Preserve user quotes such as 2.5C and 12.75D instead of rounding them
    // to the nearest whole orb. Never show a positive quote as zero.
    if val < 0.005 {
        return format!("<0.01{unit}");
    }
    let rounded = (val * 100.0).round() / 100.0;
    format!("{rounded}{unit}")
}

/// The same unstyled quote for a shared base texture and its item name.
/// A missing quote or an explicit display filter must never become a "0E" badge.
pub fn base_price_label(
    ex_val: f64, th: &PriceColorThresholds, cfg: &PriceCurrencyConfig, hide_1c: bool,
) -> Option<String> {
    let de = th.divine_exalted;
    let ce = th.chaos_exalted;
    if ![ex_val, de, ce].iter().all(|n| n.is_finite() && *n > 0.0)
        || ex_val < cfg.min_exalted.max(0.0)
    {
        return None;
    }
    let unit = |s: &str, fallback: &str| {
        if s.trim().is_empty() { fallback.to_string() } else { s.trim().to_string() }
    };
    let dv = ex_val / de;
    let cv = ex_val / ce;
    let label = if (cfg.enable_d && dv >= cfg.d_min_d.max(0.01)) || (!cfg.enable_c && !cfg.enable_e) {
        format_unit_amount(dv, &unit(&cfg.label_d, "D"))
    } else if cfg.enable_c && (cv >= cfg.c_min_c.max(0.1) || !cfg.enable_e) {
        let lc = unit(&cfg.label_c, "C");
        let label = format_unit_amount(cv, &lc);
        if hide_1c && label == format!("1{lc}") { return None; }
        label
    } else {
        format_unit_amount(ex_val, &unit(&cfg.label_e, "E"))
    };
    (!label.is_empty()).then_some(label)
}

/// Formats an item's price tag using user-configured D/C/E thresholds + Divine Orb self-rate display.
pub fn format_item_price_name_v2(
    orig_name: &str,
    en_name_opt: Option<&str>,
    ex_val: f64,
    th: &PriceColorThresholds,
    cfg: &PriceCurrencyConfig,
    hide_1c: bool,
    cn_zero_rename_v3: bool,
) -> String {
    if cn_zero_rename_v3 || orig_name.is_empty()
        || !th.divine_exalted.is_finite() || th.divine_exalted <= 0.0
        || !th.chaos_exalted.is_finite() || th.chaos_exalted <= 0.0
    {
        return orig_name.to_string();
    }
    let clean = strip_price_tags_surgically(orig_name);
    let trimmed = clean.trim_end_matches([' ', '\t', '\r', '\n']);
    let trailing = &clean[trimmed.len()..];
    if trimmed.is_empty() {
        return orig_name.to_string();
    }
    // Explicitly hiding a previous quote is an edit, unlike zero-rename mode.
    if ex_val <= 0.0 || !ex_val.is_finite() {
        return clean;
    }

    let de = th.divine_exalted;
    let ce = th.chaos_exalted;
    let d2c = de / ce;
    let is_divine_orb = trimmed == "神圣石"
        || trimmed == "神聖石"
        || trimmed.eq_ignore_ascii_case("Divine Orb")
        || en_name_opt
            .map(|e| e.trim().eq_ignore_ascii_case("Divine Orb"))
            .unwrap_or(false);

    let ld = if cfg.label_d.trim().is_empty() { "D" } else { cfg.label_d.trim() };
    let lc = if cfg.label_c.trim().is_empty() { "C" } else { cfg.label_c.trim() };
    let le = if cfg.label_e.trim().is_empty() { "E" } else { cfg.label_e.trim() };

    let plain_label = if is_divine_orb {
        match cfg.divine_show_in.to_ascii_lowercase().as_str() {
            "d" => format!("1{ld}"),
            "c" => format_unit_amount(d2c, lc),
            "e" => format_unit_amount(de, le),
            _ => {
                if cfg.enable_e {
                    format_unit_amount(de, le)
                } else if cfg.enable_c {
                    format_unit_amount(d2c, lc)
                } else {
                    format!("1{ld}")
                }
            }
        }
    } else {
        let Some(amount) = base_price_label(ex_val, th, cfg, hide_1c) else { return clean };
        amount
    };

    if plain_label.is_empty() {
        return clean;
    }

    let tier = if is_divine_orb {
        PriceTier::Divine
    } else {
        classify_price_tier(ex_val, th)
    };
    let marker = match cfg.marker.as_str() {
        "star" => "★",
        "diamond" => "◆",
        "tier" if !is_divine_orb && ex_val / de >= 10.0 => "★",
        "tier" if is_divine_orb || ex_val / de >= 1.0 => "◆",
        _ => "",
    };
    let styled = style_price_text(&format!("{marker}{plain_label}"), tier, th, false);

    match cfg.style.to_ascii_lowercase().as_str() {
        "prefix" => format!("[{styled}] {trimmed}{trailing}"),
        "suffix" => format!("{trimmed} [{styled}]{trailing}"),
        "markup" if !trimmed.contains('[') && !trimmed.contains(']') && !trimmed.contains('|') => {
            format!("[{styled}|{trimmed}]{trailing}")
        }
        _ => format!("{trimmed}={styled}{trailing}"),
    }
}

/// Formats compact `[价|名]` link name (falls back to `名=价` if original name already contains brackets/pipes).
/// Respects `hide_1c` (`=1C` suppression) and `cn_zero_rename_v3` (price-check-safe no-rename mode)!
pub fn format_item_price_name(
    orig_name: &str,
    ex_val: f64,
    th: &PriceColorThresholds,
    compact_link: bool,
    hide_1c: bool,
    cn_zero_rename_v3: bool,
) -> String {
    if cn_zero_rename_v3 || orig_name.is_empty() || ex_val <= 0.0 || !ex_val.is_finite()
        || th.divine_exalted <= 0.0 || th.chaos_exalted <= 0.0
    {
        return orig_name.to_string();
    }
    let dv = ex_val / th.divine_exalted;
    let cv = ex_val / th.chaos_exalted;
    let plain_label = if dv >= 0.995 {
        if dv >= 10.0 {
            format!("{:.0}D", dv)
        } else {
            format!("{:.1}D", dv)
        }
    } else if cv >= 0.995 && th.chaos_exalted > 1.01 {
        let c_round = cv.round() as i64;
        if hide_1c && c_round == 1 {
            return orig_name.to_string();
        }
        format!("{}C", c_round)
    } else if ex_val >= 1.0 {
        format!("{:.0}E", ex_val)
    } else {
        return orig_name.to_string();
    };

    let tier = classify_price_tier(ex_val, th);
    let styled = style_price_text(&plain_label, tier, th, false);
    let trimmed = orig_name.trim_end_matches([' ', '\t', '\r', '\n']);
    let trailing = &orig_name[trimmed.len()..];
    if compact_link && !trimmed.contains('[') && !trimmed.contains(']') && !trimmed.contains('|') {
        format!("[{}|{}]{}", styled, trimmed, trailing)
    } else {
        format!("{}={}{}", trimmed, styled, trailing)
    }
}

/// Surgical price tag stripper: removes `[价|名]`, `=价`, `[价]` while 100% preserving
/// `[L1]`, `◆`, `★`, `[丰富宝箱]`, and trailing whitespace/newlines!
pub fn strip_price_tags_surgically(text: &str) -> String {
    // A full apply passes through here twice per item. Compiling the same four
    // expressions per call made rebuilding large tables look like a hang.
    if !text.contains(['=', '[']) {
        return text.to_string();
    }
    let body = text.trim_end_matches([' ', '\t', '\r', '\n']);
    let trailing = &text[body.len()..];
    let mut s = body.to_string();

    static PRICE_PATTERNS: LazyLock<[Regex; 4]> = LazyLock::new(|| {
        let price_atom = r"[★◆]?(?:<)?[0-9]+(?:\.[0-9]+)?(?:~[0-9]+(?:\.[0-9]+)?)?(?:[CDEcde]|DIV|EX|神|混|崇|魔镜)\*?";
        let tag = r"<[A-Za-z][A-Za-z0-9_:,()+\-\s]*>";
        let styled_atom = format!(
            r"(?:{0}|{1}\{{{0}\}}|{1}\{{{1}\{{{0}\}}\}}|{1}\{{{1}\{{{1}\{{{0}\}}\}}\}})",
            price_atom, tag
        );
        [
            Regex::new(&format!(r"^\[{}\|(.+)\]$", styled_atom)).unwrap(),
            Regex::new(&format!(r"\s*={}$", styled_atom)).unwrap(),
            Regex::new(&format!(r"^\[{}\]\s*", styled_atom)).unwrap(),
            Regex::new(&format!(r"\s*\[{}\]$", styled_atom)).unwrap(),
        ]
    });
    let [re_link, re_eq, re_pre, re_suf] = &*PRICE_PATTERNS;

    for _ in 0..4 {
        let prev = s.clone();
        if let Some(caps) = re_link.captures(&s) {
            s = caps[1].trim_end().to_string();
        }
        s = re_eq.replace(&s, "").trim_end().to_string();
        s = re_pre.replace(&s, "").to_string();
        s = re_suf.replace(&s, "").trim_end().to_string();
        if s == prev {
            break;
        }
    }
    format!("{}{}", s, trailing)
}

// =========================================================================
// 3. Pure Rust `.datc64` Binary Parser & Surgical Writer
// =========================================================================

#[derive(Debug, Clone)]
pub struct Datc64Table {
    pub row_count: usize,
    pub row_len: usize,
    pub fixed_rows: Vec<u8>,
    pub var_data: Vec<u8>,
    appended_cache: HashMap<String, u64>,
}

impl Datc64Table {
    pub fn parse(raw: &[u8]) -> Result<Self, String> {
        if raw.len() < 12 {
            return Err(format!("datc64 too short ({} bytes)", raw.len()));
        }
        let row_count = u32::from_le_bytes([raw[0], raw[1], raw[2], raw[3]]) as usize;
        let magic_pos = if row_count == 0 {
            find_subslice(raw, &DATC64_MAGIC, 4)
                .ok_or_else(|| "datc64 missing 0xBB*8 separator".to_string())?
        } else {
            let mut pos = 4usize;
            let mut found = None;
            while let Some(idx) = find_subslice(raw, &DATC64_MAGIC, pos) {
                if idx > 4 && (idx - 4) % row_count == 0 {
                    found = Some(idx);
                    break;
                }
                pos = idx + 1;
            }
            found.ok_or_else(|| "datc64 0xBB*8 separator aligned to row_count not found".to_string())?
        };

        let row_len = if row_count == 0 {
            0
        } else {
            (magic_pos - 4) / row_count
        };
        Ok(Self {
            row_count,
            row_len,
            fixed_rows: raw[4..magic_pos].to_vec(),
            var_data: raw[magic_pos..].to_vec(),
            appended_cache: HashMap::new(),
        })
    }

    pub fn build_synthetic(row_len: usize, row_count: usize) -> Self {
        let mut var_data = DATC64_MAGIC.to_vec();
        var_data.extend_from_slice(&[0u8; 4]);
        Self {
            row_count,
            row_len,
            fixed_rows: vec![0u8; row_len * row_count],
            var_data,
            appended_cache: HashMap::new(),
        }
    }

    // Offsets are relative to a single row. A stale schema must never
    // silently read or overwrite the next row's ID.
    fn field_offset(&self, row: usize, col_off: usize) -> Option<usize> {
        if row >= self.row_count || col_off.checked_add(8)? > self.row_len {
            return None;
        }
        let base = row.checked_mul(self.row_len)?.checked_add(col_off)?;
        (base.checked_add(8)? <= self.fixed_rows.len()).then_some(base)
    }

    pub fn get_u64(&self, row: usize, col_off: usize) -> Option<u64> {
        let base = self.field_offset(row, col_off)?;
        Some(u64::from_le_bytes(self.fixed_rows[base..base + 8].try_into().ok()?))
    }

    pub fn set_u64(&mut self, row: usize, col_off: usize, val: u64) -> bool {
        let Some(base) = self.field_offset(row, col_off) else {
            return false;
        };
        self.fixed_rows[base..base + 8].copy_from_slice(&val.to_le_bytes());
        true
    }

    pub fn read_utf16_at(&self, var_offset: u64) -> Option<String> {
        let off = usize::try_from(var_offset).ok()?;
        if off < 8 || off.checked_add(2)? > self.var_data.len() {
            return None;
        }
        let mut cur = off;
        let limit = (off + 4096).min(self.var_data.len());
        let mut units = Vec::new();
        while cur + 1 < limit {
            let u = u16::from_le_bytes([self.var_data[cur], self.var_data[cur + 1]]);
            if u == 0 {
                return String::from_utf16(&units).ok();
            }
            units.push(u);
            cur += 2;
        }
        None
    }

    pub fn read_string(&self, row: usize, col_off: usize) -> Option<String> {
        self.read_utf16_at(self.get_u64(row, col_off)?)
    }

    pub fn write_string(&mut self, row: usize, col_off: usize, text: &str) -> bool {
        if self.field_offset(row, col_off).is_none() || text.contains('\0') {
            return false;
        }
        let off = self.append_or_reuse_string(text);
        self.set_u64(row, col_off, off)
    }

    pub fn append_or_reuse_string(&mut self, text: &str) -> u64 {
        if let Some(&cached) = self.appended_cache.get(text) {
            return cached;
        }
        if self.var_data.len() % 2 == 1 {
            self.var_data.push(0);
        }
        if self.var_data.len() >= 4
            && &self.var_data[self.var_data.len() - 4..] != &[0, 0, 0, 0]
        {
            self.var_data.extend_from_slice(&[0, 0, 0, 0]);
        }
        let off = self.var_data.len() as u64;
        for u in text.encode_utf16() {
            self.var_data.extend_from_slice(&u.to_le_bytes());
        }
        // PoE2 native .datc64 strings require 4-byte double-null terminator!
        self.var_data.extend_from_slice(&[0, 0, 0, 0]);
        self.appended_cache.insert(text.to_string(), off);
        off
    }

    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(4 + self.fixed_rows.len() + self.var_data.len());
        out.extend_from_slice(&(self.row_count as u32).to_le_bytes());
        out.extend_from_slice(&self.fixed_rows);
        out.extend_from_slice(&self.var_data);
        out
    }
}

fn find_subslice(haystack: &[u8], needle: &[u8], start: usize) -> Option<usize> {
    if needle.is_empty() || start + needle.len() > haystack.len() {
        return None;
    }
    haystack[start..]
        .windows(needle.len())
        .position(|w| w == needle)
        .map(|p| start + p)
}

// =========================================================================
// 4. 8-Tablet Independent `.it` + Private `.csd` Builder (`BaseItemTypes +40`)
// =========================================================================

pub const TABLET_META_SPECS: [(&str, &str, &str); 8] = [
    ("Metadata/Items/TowerAugment/BreachAugment", "Breach", "breach"),
    ("Metadata/Items/TowerAugment/ExpeditionAugment", "Expedition", "expedition"),
    ("Metadata/Items/TowerAugment/DeliriumAugment", "Delirium", "delirium"),
    ("Metadata/Items/TowerAugment/RitualAugment", "Ritual", "ritual"),
    ("Metadata/Items/TowerAugment/GenericAugment", "Irradiated", "irradiated"),
    ("Metadata/Items/TowerAugment/MapBossAugment", "Overseer", "overseer"),
    ("Metadata/Items/TowerAugment/AbyssAugment", "Abyss", "abyss"),
    ("Metadata/Items/TowerAugment/IncursionAugment", "Temple", "temple"),
];

pub const ORIGINAL_TABLET_INHERITS: &str = "Metadata/Items/TowerAugments/TowerAugment";
pub const POE2LAB_TABLET_INHERITS_PREFIX: &str = "Metadata/Items/TowerAugments/PoE2Lab/";

/// Redirects the 8 Precursor Tablets' `InheritsFrom` (`+40`) pointers in `BaseItemTypes.datc64`
/// to `Metadata/Items/TowerAugments/PoE2Lab/{kind}` without touching the `Name` column!
pub fn redirect_tablet_inherits_in_baseitems(raw: &[u8]) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw)?;
    if tbl.row_len < 48 {
        return Err("BaseItemTypes row_len < 48".into());
    }
    let mut changed = 0usize;
    for r in 0..tbl.row_count {
        let Some(rid) = tbl.read_string(r, 0) else {
            continue;
        };
        if let Some(&(_, _, kind)) = TABLET_META_SPECS.iter().find(|(id, _, _)| *id == rid) {
            let target = format!("{}{}", POE2LAB_TABLET_INHERITS_PREFIX, kind);
            if tbl.read_string(r, 40).as_deref() == Some(ORIGINAL_TABLET_INHERITS)
                && tbl.write_string(r, 40, &target)
            {
                changed += 1;
            }
        }
    }
    Ok((tbl.to_bytes(), changed))
}

/// Restores the 8 Precursor Tablets' `InheritsFrom` (`+40`) pointers back to official `TowerAugment`.
pub fn clean_tablet_inherits_in_baseitems(raw: &[u8]) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw)?;
    if tbl.row_len < 48 {
        return Err("BaseItemTypes row_len < 48".into());
    }
    let mut changed = 0usize;
    for r in 0..tbl.row_count {
        let Some(rid) = tbl.read_string(r, 0) else {
            continue;
        };
        if TABLET_META_SPECS.iter().any(|(id, _, _)| *id == rid) {
            if let Some(cur) = tbl.read_string(r, 40) {
                if cur.starts_with(POE2LAB_TABLET_INHERITS_PREFIX) {
                    tbl.write_string(r, 40, ORIGINAL_TABLET_INHERITS);
                    changed += 1;
                }
            }
        }
    }
    Ok((tbl.to_bytes(), changed))
}

pub const ORIGINAL_TABLET_IT_VPATH: &str = "metadata/items/toweraugments/toweraugment.it";

/// Fallback PoE2 1.0 `version 3` template matching vanilla `metadata/items/toweraugments/toweraugment.it`.
const FALLBACK_TABLET_IT_V3_TEMPLATE: &str = concat!(
    "version 3\r\n",
    "abstract\r\n",
    "extends \"Metadata/Items/Item\"\r\n",
    "\r\n",
    "Base\r\n",
    "{\r\n",
    "\tdescription_text = \"ItemDescriptionPrecursorTablet\"\r\n",
    "\ttag = \"tower_augment\"\r\n",
    "}\r\n",
    "\r\n",
    "LocalStats\r\n",
    "{\r\n",
    "}\r\n",
    "\r\n",
    "Mods\r\n",
    "{\r\n",
    "\tstat_description_list = \"Data/StatDescriptions/tablet_stat_descriptions.csd\"\r\n",
    "\tenable_rarity = \"normal\"\r\n",
    "\tenable_rarity = \"magic\"\r\n",
    "\tenable_rarity = \"rare\"\r\n",
    "\tenable_rarity = \"unique\"\r\n",
    "}\r\n",
);

/// Builds 8 independent `.it` templates + 8 private `.csd` files with per-tablet live prices.
///
/// Clones the game client's OWN vanilla `metadata/items/toweraugments/toweraugment.it`
/// (`version 3` + `abstract` + full `Base`/`LocalStats`/`Mods`) and only swaps `stat_description_list`,
/// preventing PoE2 1.0's `"Version 2 type files are no longer supported!"` crash forever.
pub fn build_isolated_tablet_resources(
    orig_tablet_csd_bytes: &[u8],
    orig_tablet_it_bytes: Option<&[u8]>,
    per_tablet_stat_prices: &HashMap<String, HashMap<String, f64>>,
    thresholds: &PriceColorThresholds,
) -> BTreeMap<String, Vec<u8>> {
    build_priced_tablet_resources(orig_tablet_csd_bytes, orig_tablet_it_bytes,
        per_tablet_stat_prices, thresholds).0
}

#[derive(Debug, PartialEq, Clone, Copy)]
pub enum TabletLabel {
    Reference(f64),
    Range { magic: Option<f64>, rare: Option<f64>, low_sample: bool },
    Priority(u8),
}

impl From<f64> for TabletLabel {
    fn from(value: f64) -> Self {
        Self::Reference(value)
    }
}

/// Count distinct (tablet, stat) pairs that actually received a Chinese tag.
/// A generated pair of .it/.csd files alone is not evidence of a price match.
pub fn build_priced_tablet_resources<T: Copy + Into<TabletLabel>>(
    orig_tablet_csd_bytes: &[u8],
    orig_tablet_it_bytes: Option<&[u8]>,
    per_tablet_stat_prices: &HashMap<String, HashMap<String, T>>,
    thresholds: &PriceColorThresholds,
) -> (BTreeMap<String, Vec<u8>>, usize) {
    let orig_csd_text = decode_utf16le_or_utf8(orig_tablet_csd_bytes);
    let base_it_text = orig_tablet_it_bytes
        .map(decode_utf16le_or_utf8)
        .filter(|s| {
            let low = s.to_ascii_lowercase();
            low.contains("version 3") && low.contains("tablet_stat_descriptions.csd")
        })
        .unwrap_or_else(|| FALLBACK_TABLET_IT_V3_TEMPLATE.to_string());
    let re_csd_ref = Regex::new(r"(?i)data/statdescriptions/tablet_stat_descriptions\.csd").unwrap();
    let mut out: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    let mut matched = 0;

    for &(_meta, canonical, kind) in &TABLET_META_SPECS {
        let csd_vpath = format!(
            "data/statdescriptions/poe2lab/{}_tablet_stat_descriptions.csd",
            kind
        );
        let csd_display_ref = format!(
            "Data/StatDescriptions/PoE2Lab/{}_tablet_stat_descriptions.csd",
            kind
        );
        let it_vpath = format!("metadata/items/toweraugments/poe2lab/{}.it", kind);

        let it_content = re_csd_ref
            .replace(&base_it_text, csd_display_ref.as_str())
            .into_owned();
        out.insert(it_vpath, encode_utf16le_bom_crlf(&it_content));

        let quotes = per_tablet_stat_prices
            .get(canonical)
            .or_else(|| per_tablet_stat_prices.get(kind));

        let (patched_csd, count) = match quotes {
            Some(qmap) => inject_tablet_prices_into_csd(&orig_csd_text, qmap, thresholds),
            None => (orig_csd_text.clone(), 0),
        };
        matched += count;
        out.insert(csd_vpath, encode_utf16le_bom_crlf(&patched_csd));
    }

    (out, matched)
}

// A resource copied from an earlier install may already contain our suffix.
// Only strip complete labels at the end, never arbitrary CSD colour spans,
// placeholders, links or text mentioning price units in the description.
fn without_tablet_label(mut body: &str) -> &str {
    static LABEL: std::sync::LazyLock<Regex> = std::sync::LazyLock::new(|| {
        Regex::new(r"^(?:T[0-2]·收益|约[魔稀]?<?\d+(?:\.\d+)?[DCE](?:~<?\d+(?:\.\d+)?[DCE])?\*?)$").unwrap()
    });
    static OPEN: std::sync::LazyLock<Regex> = std::sync::LazyLock::new(|| {
        Regex::new(r"^<(?:b|cold|prophecy|rare|fire|gradient:rare|rgb\(\d{1,3},\d{1,3},\d{1,3}\))>\{\{").unwrap()
    });
    while let Some((prefix, mut suffix)) = body.rsplit_once(' ') {
        for _ in 0..3 {
            let Some(open) = OPEN.find(suffix) else { break };
            let Some(inner) = suffix[open.end()..].strip_suffix("}}") else { return body };
            suffix = inner;
        }
        if !LABEL.is_match(suffix) || prefix.trim().is_empty() {
            break;
        }
        body = prefix;
    }
    body
}

fn inject_tablet_prices_into_csd<T: Copy + Into<TabletLabel>>(
    csd_text: &str,
    stat_prices_ex: &HashMap<String, T>,
    th: &PriceColorThresholds,
) -> (String, usize) {
    let mut out_lines: Vec<String> = Vec::new();
    let mut active_price: Option<(&str, String)> = None;
    let mut matched = std::collections::HashSet::new();
    let mut in_zh_lang = false;
    let re_line = Regex::new(r#"^(\s*)([#\d|+\-. ]+?)\s+"([^"\r\n]*)"(.*)$"#).unwrap();
    let re_inner_link = Regex::new(r"\[([^\[\]|]+)(?:\|([^\[\]|]+))?\]").unwrap();

    for line in csd_text.lines() {
        let trim = line.trim();
        if trim == "description" {
            active_price = None;
            in_zh_lang = false;
            out_lines.push(line.to_string());
            continue;
        }
        if trim.starts_with("lang ") {
            in_zh_lang = trim.contains("Simplified Chinese") || trim.contains("Traditional Chinese");
            out_lines.push(line.to_string());
            continue;
        }
        if active_price.is_none() && !in_zh_lang {
            for tok in trim.split_whitespace() {
                if let Some(&tag) = stat_prices_ex.get(tok) {
                    let ex = match tag.into() {
                        TabletLabel::Priority(n) => {
                            let tier = match n {
                                0 => PriceTier::TopDivine,
                                1 => PriceTier::Divine,
                                2 => PriceTier::HighChaos,
                                _ => continue,
                            };
                            active_price = Some((tok, style_price_text(&format!("T{n}·收益"), tier, th, true)));
                            break;
                        }
                        TabletLabel::Range { magic, rare, low_sample } => {
                            let valid = |n: &f64| n.is_finite() && *n > 0.0;
                            let (magic, rare) = (magic.filter(valid), rare.filter(valid));
                            let Some(basis) = magic.or(rare) else { continue };
                            let amount = |n: f64| {
                                if th.divine_exalted > 0.0 && n >= th.divine_exalted {
                                    format_unit_amount(n / th.divine_exalted, "D")
                                } else {
                                    format_unit_amount(n, "E")
                                }
                            };
                            // The sides are ordered by rarity, not by amount.
                            let label = match (magic, rare) {
                                (Some(m), Some(r)) => format!("{}~{}", amount(m), amount(r)),
                                (Some(m), _) => format!("魔{}", amount(m)),
                                (_, Some(r)) => format!("稀{}", amount(r)),
                                _ => continue,
                            };
                            let star = if low_sample { "*" } else { "" };
                            active_price = Some((tok, style_price_text(&format!("约{label}{star}"),
                                classify_price_tier(basis, th), th, true)));
                            break;
                        }
                        TabletLabel::Reference(ex) => ex,
                    };
                    if ex.is_finite() && ex > 0.0 && th.divine_exalted > 0.0 && th.chaos_exalted > 0.0 {
                        let dv = ex / th.divine_exalted;
                        let cv = ex / th.chaos_exalted;
                        let lbl = if dv >= 0.995 {
                            format!("{:.1}D", dv)
                        } else if cv >= 0.995 {
                            format!("{:.0}C", cv)
                        } else {
                            format_unit_amount(ex, "E")
                        };
                        let tier = classify_price_tier(ex, th);
                        active_price = Some((tok, style_price_text(&format!("约{lbl}"), tier, th, true)));
                        break;
                    }
                }
            }
        }
        if in_zh_lang {
            if let Some((stat, ref styled_p)) = active_price {
                if let Some(caps) = re_line.captures(line) {
                    let rng = &caps[2];
                    let body = without_tablet_label(&caps[3]);
                    let tail = &caps[4];
                    // Never price negative/reduced lines (`#|-1` or `negate 1`)
                    if rng.contains("#|-1") || tail.to_ascii_lowercase().contains("negate 1") {
                        out_lines.push(line.to_string());
                        continue;
                    }
                    // Flatten inner `[Key|Display]` glossary links so outer `[price|text]` NEVER nests `[`
                    let flat = re_inner_link
                        .replace_all(body, |c: &regex::Captures| {
                            c.get(2)
                                .or_else(|| c.get(1))
                                .map(|m| m.as_str().to_string())
                                .unwrap_or_default()
                        })
                        .replace(']', "");
                    if !flat.is_empty() {
                        matched.insert(stat);
                        out_lines.push(format!(
                            "{}{} \"{} {}\"{}",
                            &caps[1], rng, flat, styled_p, tail
                        ));
                        continue;
                    }
                }
            }
        }
        out_lines.push(line.to_string());
    }
    (out_lines.join("\r\n") + "\r\n", matched.len())
}

// =========================================================================
// 5. Full Gameplay QOL `.datc64` 9-Pack (Clean-Room Surgical Patcher)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct QolPackConfig {
    pub enable_mappins_campaign_rewards: bool,
    pub enable_vaal_temple_rooms_medallions: bool,
    pub enable_chaos_trial_ultimatum: bool,
    pub enable_high_value_chests: bool,
    pub enable_sekhema_seven_blessings: bool,
    pub enable_endgame_good_maps: bool,
    pub enable_sailing_20_islands: bool,
    pub enable_npc_tags_and_talk: bool,
    pub enable_short_commands_and_extras: bool,
}

impl Default for QolPackConfig {
    fn default() -> Self {
        Self {
            enable_mappins_campaign_rewards: true,
            enable_vaal_temple_rooms_medallions: true,
            enable_chaos_trial_ultimatum: true,
            enable_high_value_chests: true,
            enable_sekhema_seven_blessings: true,
            enable_endgame_good_maps: true,
            enable_sailing_20_islands: true,
            enable_npc_tags_and_talk: true,
            enable_short_commands_and_extras: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct QolPatchResult {
    pub table_name: String,
    pub rows_patched: usize,
}

/// Keys are WorldAreas.Id, never localized text or a fixed EndgameMaps row number.
/// Dig counts describe the guide's upper estimate, not the player's actual board.
pub const SAILING_ISLANDS: [(&str, &str, &str, &str, u8); 20] = [
    ("ExpeditionLogBook_Heath", "S", "天陨荒原", "挖坟·铭刻栏位", 6),
    ("ExpeditionLogBook_Tundra", "A", "凛风悬崖", "挖坟·瓦尔遗物", 5),
    ("ExpeditionLogBook_Basin", "A", "死水盆地", "挖坟·油井", 5),
    ("ExpeditionLogBook_Peninsula", "A", "乱石半岛", "挖坟·流亡者", 5),
    ("ExpeditionLogBook_Tropical", "A", "笼葱海岛", "挖坟·卡鲁雕塑", 5),
    ("ExpeditionLogBook_Digsite", "B", "掘尸遗迹", "挖坟·海域", 4),
    ("ExpeditionLogBook_Atoll", "B", "贫瘠环礁", "挖坟·保险箱", 4),
    ("ExpeditionLogBook_Wastes", "B", "焦灼小岛", "挖坟·冈姆", 4),
    ("ExpeditionLogBook_Prairie", "B", "牧野荒原", "挖坟·阿兹莫里", 4),
    ("ExpeditionLogBook_Reef", "B", "褪色浅滩", "挖坟·宝箱", 4),
    ("ExpeditionLogBook_Gully", "B", "脱落沟壑", "挖坟·掘虫", 4),
    ("ExpeditionSubArea_OlrothBoss", "C", "无名之岛", "首领·欧罗什", 0),
    ("ExpeditionSubArea_UhtredBoss", "C", "静谧神庙", "首领·乌崔德", 0),
    ("ExpeditionSubArea_VoranaBoss", "C", "恸哭悬崖", "首领·沃拉娜", 0),
    ("ExpeditionSubArea_MedvedBoss", "C", "蔓生丛林", "首领·梅德维德", 0),
    ("MapUniqueMerchant03_Raft", "商人", "顿悟时刻", "商人·暗金", 0),
    ("MapUniqueUntaintedParadise", "经验", "纯净乐园", "经验·冲级", 0),
    ("MapUniqueCastaway", "金币", "颠沛领域", "金币·收益", 0),
    ("MapUniqueLake", "传奇", "千裂泽", "传奇·复制", 0),
    ("MapUberBoss_JadeCitadel", "首领", "青玉群岛", "首领·城塞", 0),
];

fn island_label(grade: &str, name: &str, detail: &str, style: &str) -> String {
    let color = match grade {
        "S" | "商人" | "金币" => CLR_T0_GOLD,
        "A" | "传奇" => CLR_T1_PURPLE,
        "C" | "首领" => CLR_LETHAL,
        _ => CLR_T2_CYAN,
    };
    let rating = if grade.len() == 1 { format!("{grade}级") } else { grade.into() };
    let text = match style {
        "compact" => name.to_owned(),
        "detail" if grade.len() == 1 => format!("【{rating}·{detail}】{name}"),
        "detail" => format!("【{detail}】{name}"),
        _ => format!("【{rating}】{name}"),
    };
    format!("<{color}>{{{text}}}")
}

pub fn sailing_islands_catalog() -> Vec<(&'static str, &'static str, String, u8)> {
    SAILING_ISLANDS.iter().map(|&(id, grade, name, detail, digs)|
        (id, grade, island_label(grade, name, detail, "rating"), digs)).collect()
}

/// 12 short slash commands for `commands.datc64`.
pub fn short_slash_commands() -> [(&'static str, &'static str); 12] {
    [
        ("hideout", "h"),
        ("global", "1"),
        ("trade", "2"),
        ("deaths", "d"),
        ("passives", "p"),
        ("invite", "inv"),
        ("guild", "g"),
        ("tradewith", "t"),
        ("remaining", "xp"),
        ("reloaditemfilter", "r"),
        ("exit", "exit"),
        ("oos", "o"),
    ]
}

/// Clean-room surgical `.datc64` patcher for any of the 9 Gameplay QOL modules.
/// Matches row ID/name strings dynamically across string columns (`id_col`, `text_col`) so it never breaks on schema offsets!
pub fn apply_qol_datc64_patch(
    table_key: &str,
    raw_bytes: &[u8],
    id_col: usize,
    text_col: usize,
    cfg: &QolPackConfig,
) -> Result<(Vec<u8>, QolPatchResult), String> {
    let key = table_key.to_ascii_lowercase();
    let enabled = match key.as_str() {
        "mappins" => cfg.enable_mappins_campaign_rewards,
        "incursion2rooms" | "incursion2roomperlevel" | "incursion2medallions" => {
            cfg.enable_vaal_temple_rooms_medallions
        }
        "ultimatummodifiers" => cfg.enable_chaos_trial_ultimatum,
        "chests" => cfg.enable_high_value_chests,
        "clientstrings2" => cfg.enable_sekhema_seven_blessings,
        "worldareas" => cfg.enable_endgame_good_maps,
        "endgamemaps" => cfg.enable_sailing_20_islands,
        "npcs" | "npctalk" => cfg.enable_npc_tags_and_talk,
        "commands" | "blightcraftingitems" | "archnemesismods" => {
            cfg.enable_short_commands_and_extras
        }
        _ => false,
    };
    if !enabled {
        return Ok((
            raw_bytes.to_vec(),
            QolPatchResult {
                table_name: key,
                rows_patched: 0,
            },
        ));
    }

    let mut tbl = Datc64Table::parse(raw_bytes)?;
    let mut patched = 0usize;

    for r in 0..tbl.row_count {
        let rid = tbl.read_string(r, id_col).unwrap_or_default();
        let Some(cur_text) = tbl.read_string(r, text_col) else {
            continue;
        };
        // Do not turn a missing/invalid text pointer into a string or
        // repeatedly wrap existing (including imported) markup.
        if cur_text.trim().is_empty() || cur_text.contains(">{") || id_col == text_col {
            continue;
        }
        let maybe_new: Option<String> = match key.as_str() {
            "mappins" => match_mappin_reward(&rid, &cur_text),
            "incursion2rooms" | "incursion2roomperlevel" => match_vaal_room(&rid, &cur_text),
            "incursion2medallions" => match_vaal_medallion(&rid, &cur_text),
            "ultimatummodifiers" => match_ultimatum_mod(&rid, &cur_text),
            "chests" => match_high_value_chest(&rid, &cur_text),
            "clientstrings2" => match_sekhema_blessing(&rid, &cur_text),
            "worldareas" => match_good_endgame_map(&rid, &cur_text),
            "endgamemaps" => sailing_islands_catalog()
                .into_iter()
                .find(|(id, _, _, _)| *id == rid)
                .map(|(_, _, label, _)| label.to_string()),
            "npcs" => match_npc_function_tag(&rid, &cur_text),
            "npctalk" => match_npc_talk_color(&rid, &cur_text),
            "commands" => short_slash_commands()
                .iter()
                .find(|(orig, _)| orig.eq_ignore_ascii_case(&rid) || orig.eq_ignore_ascii_case(&cur_text))
                .map(|(_, short)| (*short).to_string()),
            "blightcraftingitems" => match_liquid_emotion_level(&rid, &cur_text),
            "archnemesismods" => {
                if rid.contains("Amanamu") || cur_text.contains("阿曼纳姆") || cur_text.contains("Amanamu") {
                    Some(format!("<brequelwarning>{{☠禁回复·{}}}", cur_text))
                } else {
                    None
                }
            }
            _ => None,
        };
        if let Some(new_val) = maybe_new {
            if new_val != cur_text && tbl.write_string(r, text_col, &new_val) {
                patched += 1;
            }
        }
    }

    Ok((
        tbl.to_bytes(),
        QolPatchResult {
            table_name: key,
            rows_patched: patched,
        },
    ))
}

fn match_mappin_reward(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    let tag = if low.contains("clearfell") || low.contains("beira") {
        "<nemesismod>{[+10%冰抗]}"
    } else if low.contains("freythorn") || low.contains("kinginthemists") {
        "<nemesismod>{[+30精魂]}"
    } else if low.contains("ogham") && low.contains("manor") {
        "<nemesismod>{[+2天赋点]}"
    } else if low.contains("keth") || low.contains("kabala") {
        "<nemesismod>{[+2天赋点]}"
    } else if low.contains("deshar") || low.contains("spires") {
        "<nemesismod>{[+10%电抗]}"
    } else if low.contains("venom") || low.contains("crypt") {
        "<nemesismod>{[三选一永久药剂]}"
    } else if low.contains("azaka") || low.contains("bog") {
        "<nemesismod>{[+30精魂]}"
    } else if low.contains("jiquani") || low.contains("machinarium") {
        "<nemesismod>{[+10%火抗]}"
    } else if low.contains("utzaal") || low.contains("aggorat") {
        "<nemesismod>{[+2天赋点]}"
    } else {
        return None;
    };
    if cur.contains("[+") {
        None
    } else {
        Some(format!("{} {}", cur, tag))
    }
}

fn match_vaal_room(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    if low.contains("corruption") || low.contains("doublecorrupt") || low.contains("treasury") || low.contains("gem") {
        Some(format!("<nemesismod>{{★高价值·{}}}", cur))
    } else if low.contains("stabil") || low.contains("nexus") || low.contains("architect") {
        Some(format!("<archnemesismodchaospurple>{{◆防坍塌·{}}}", cur))
    } else {
        None
    }
}

fn match_vaal_medallion(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    let effect = if low.contains("upgrade") {
        "房间升阶"
    } else if low.contains("stabil") {
        "锁定防坍塌"
    } else if low.contains("double") {
        "双倍奖励"
    } else if low.contains("corrupt") {
        "双瓦强化"
    } else if low.contains("currency") {
        "通货房间"
    } else if low.contains("unique") {
        "暗金祭坛"
    } else if low.contains("gem") {
        "宝石双瓦"
    } else if low.contains("boss") || low.contains("atziri") {
        "首领增伤掉宝"
    } else {
        return None;
    };
    Some(format!("<nemesismod>{{[{}]}} {}", effect, cur))
}

fn match_ultimatum_mod(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    if low.contains("ruin") || low.contains("petrif") || low.contains("impending") || low.contains("blood_globule") {
        Some(format!("<brequelwarning>{{☠致命·{}}}", cur))
    } else if low.contains("no_regen") || low.contains("less_def") || low.contains("no_flask") || low.contains("chaos_res") {
        Some(format!("<archnemesismodchaospurple>{{⚠破BD·{}}}", cur))
    } else {
        None
    }
}

fn match_high_value_chest(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    if low.contains("spectrum") || low.contains("timelost") || low.contains("royal") {
        Some(format!("<nemesismod>{{★必开珠宝箱·{}}}", cur))
    } else if low.contains("abyss") && low.contains("trove") {
        Some(format!("<questitem>{{★深渊宝匣·{}}}", cur))
    } else if low.contains("clasped") || low.contains("breachhand") {
        Some(format!("<archnemesismodchaospurple>{{◆裂隙魔手·{}}}", cur))
    } else if low.contains("expedition") {
        Some(format!("<divination>{{◆先祖宝箱·{}}}", cur))
    } else {
        None
    }
}

fn match_sekhema_blessing(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    if !low.contains("sekhema") && !low.contains("sanctum") && !low.contains("blessing") {
        return None;
    }
    let hint = if low.contains("hare") || low.contains("speed") {
        "移速+40%"
    } else if low.contains("merchant") || low.contains("discount") {
        "商人5折"
    } else if low.contains("water") || low.contains("sacred") {
        "双倍圣水"
    } else if low.contains("damage") || low.contains("lion") {
        "伤害+50%"
    } else if low.contains("honour") || low.contains("shield") {
        "荣誉护盾"
    } else if low.contains("relic") || low.contains("boon") {
        "额外恩惠"
    } else {
        "丝克玛祝福"
    };
    Some(format!("<nemesismod>{{[{}]}} {}", hint, cur))
}

fn match_good_endgame_map(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    if low.contains("savannah") || low.contains("sandspit") || low.contains("steppe") || low.contains("creek") {
        Some(format!("<nemesismod>{{[★好图]}} {}", cur))
    } else if low.contains("rustbowl") || low.contains("blooming") || low.contains("oasis") {
        Some(format!("<questitem>{{[☆爽图]}} {}", cur))
    } else {
        None
    }
}

fn match_npc_function_tag(rid: &str, cur: &str) -> Option<String> {
    let low = rid.to_ascii_lowercase();
    let tag = if low.contains("hooded") || low.contains("sin") {
        "[鉴定/洗点]"
    } else if low.contains("ange") || low.contains("alva") {
        "[通货交易所]"
    } else if low.contains("doryani") {
        "[异界/地图]"
    } else if low.contains("dannig") || low.contains("tujen") || low.contains("rog") || low.contains("gwennen") {
        "[先祖炸坟]"
    } else {
        return None;
    };
    if cur.contains(tag) {
        None
    } else {
        Some(format!("{} <divination>{{{}}}", cur, tag))
    }
}

fn match_npc_talk_color(_rid: &str, cur: &str) -> Option<String> {
    if cur.contains("通货交易") || cur.contains("Currency Exchange") {
        Some(format!("<nemesismod>{{{}}}", cur))
    } else if cur.contains("鉴定") || cur.contains("Identify") {
        Some(format!("<questitem>{{{}}}", cur))
    } else if cur.contains("重置天赋") || cur.contains("Refund Passives") {
        Some(format!("<divination>{{{}}}", cur))
    } else {
        None
    }
}

fn match_liquid_emotion_level(rid: &str, cur: &str) -> Option<String> {
    static EMOTION: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"DistilledEmotion(\d+)").unwrap());
    if let Some(caps) = EMOTION.captures(rid) {
        let lvl = &caps[1];
        if !cur.contains(&format!("[L{}]", lvl)) {
            return Some(format!("[L{}] {}", lvl, cur));
        }
    }
    None
}

// =========================================================================
// 6. Enhanced `.csd` Affix Engine (Value-Only `{0}`, T1-T3, Negative `#|-1`, 15 ForetoldBounty)
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CsdColorMode {
    /// Colors text AND prepends concise badges (☠/⚠/★).
    ColorAndTag,
    /// Preserve every visible word, including the original item name.
    LineOnly,
    /// Tint only the numeric format expressions on equipment.
    #[serde(alias = "color_only")]
    ValueOnly,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CustomAffixCsdRule {
    #[serde(default)]
    pub stat_id: String,
    #[serde(default)]
    pub keyword: String,
    #[serde(default = "default_custom_hex")]
    pub color_hex: String,
    #[serde(default)]
    pub min_val: Option<f64>,
    #[serde(default)]
    pub badge: String,
}

fn default_custom_hex() -> String {
    "#FFC800".into()
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GearColorScheme {
    /// Colour equipment modifiers strictly by numeric roll tier (T1 Gold / T2 Purple / T3 Cyan
    /// using the selected palette + optional high-roll badge; low rolls stay clean).
    #[default]
    Tier,
    /// Colour every equipment modifier by its semantic attribute category (physical/fire/cold/
    /// lightning/chaos/life/mana/speed/crit/skill/defence/resistance/attribute/minion/spell/attack)
    /// without T-tier range splitting or tier badges.
    Category,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct CsdPatchConfig {
    pub mode: CsdColorMode,
    pub palette: String,
    #[serde(default)]
    pub gear_color_scheme: GearColorScheme,
    pub enable_gear_t1_t3: bool,
    pub enable_negative_red_alerts: bool,
    pub enable_foretold_bounty_alerts: bool,
    pub enable_map_hazards: bool,
    pub enable_sanctum_expedition_chest_monster: bool,
    pub enable_reward_alerts: bool,
    #[serde(default)]
    pub custom_affix_rules: Vec<CustomAffixCsdRule>,
}

impl Default for CsdPatchConfig {
    fn default() -> Self {
        Self {
            mode: CsdColorMode::ColorAndTag,
            palette: "native".into(),
            gear_color_scheme: GearColorScheme::Tier,
            enable_gear_t1_t3: false,
            enable_negative_red_alerts: true,
            enable_foretold_bounty_alerts: true,
            enable_map_hazards: true,
            enable_sanctum_expedition_chest_monster: true,
            enable_reward_alerts: true,
            custom_affix_rules: Vec::new(),
        }
    }
}

/// Watchlist only: no static stat ID can guarantee a live market price.
pub const FORETOLD_BOUNTY_HIGH_IDS: [&str; 15] = [
    "foretold_bounty_divine_orb",
    "foretold_bounty_mirror_shard",
    "foretold_bounty_perfect_jeweller",
    "foretold_bounty_fracturing_orb",
    "foretold_bounty_hinekora_lock",
    "foretold_bounty_omen_whittling",
    "foretold_bounty_omen_light",
    "foretold_bounty_omen_erasure",
    "foretold_bounty_pinnacle_key",
    "foretold_bounty_reliquary_key",
    "foretold_bounty_aldur_saga",
    "foretold_bounty_sanguar_oil",
    "foretold_bounty_unique_jewel",
    "foretold_bounty_lineage_support",
    "foretold_bounty_vaal_temple_orb",
];

fn wrap_csd_color(color_spec: &str, inner: &str) -> String {
    if color_spec.starts_with('<') && color_spec.ends_with('>') {
        format!("{}{{{{{}}}}}", color_spec, inner)
    } else {
        format!("<{}>{{{{{}}}}}", color_spec, inner)
    }
}

impl CsdPatchConfig {
    fn color<'a>(&self, native: &'a str) -> &'a str {
        let colors = match self.palette.as_str() {
            // T1, T2, T3, lethal, caution, profit. Custom rule colors always win.
            "aurora" => ["rgb(118,255,200)", "rgb(88,191,255)", "rgb(188,164,255)",
                         "rgb(255,82,127)", "rgb(255,180,74)", "rgb(255,235,112)"],
            "sunset" => ["rgb(255,210,84)", "rgb(255,144,112)", "rgb(231,170,255)",
                         "rgb(255,62,62)", "rgb(255,157,50)", "rgb(107,255,186)"],
            "contrast" => ["rgb(255,255,80)", "rgb(80,220,255)", "rgb(245,245,245)",
                           "rgb(255,91,154)", "rgb(255,168,0)", "rgb(118,240,255)"],
            _ => return native,
        };
        match native {
            CLR_T0_GOLD => colors[0],
            CLR_T1_PURPLE => colors[1],
            CLR_T2_CYAN => colors[2],
            CLR_LETHAL => colors[3],
            CLR_CAUTION => colors[4],
            CLR_PROFIT => colors[5],
            _ => native,
        }
    }
}

/// Match the visible text, not category prefixes, numeric rolls, glossary IDs or
/// formatting tokens. Also repairs the old "[category] keyword" export on read.
pub fn normalize_affix_keyword(text: &str) -> String {
    static LABEL: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^\s*\[[^\[\]|]+\]\s+").unwrap());
    static GLOSSARY: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\[[^\[\]|]+\|([^\[\]|]+)\]").unwrap());
    static PLACEHOLDER: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\{[^{}]*\}").unwrap());
    let label = LABEL.replace(text, "");
    let visible = GLOSSARY.replace_all(&label, "$1");
    let normalized: String = PLACEHOLDER.replace_all(&visible, "").chars().filter(|c| c.is_alphabetic())
        .flat_map(char::to_lowercase).collect();
    // The workshop and older translations say 最大生命; WeGame says 生命上限.
    normalized.replace("最大生命", "生命上限").replace("最大魔力", "魔力上限")
}

fn colorize_placeholder_only(text: &str, color_spec: &str) -> String {
    // Signed/typed and implicit placeholders are common in life, resistance
    // and attribute descriptions. Preserve the complete format expression.
    static VALUE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"\{[0-9]*(?::[+\-.0-9dfg%]+)?\}").unwrap()
    });
    VALUE.replace_all(text, |caps: &regex::Captures| {
        wrap_csd_color(color_spec, &caps[0])
    })
    .into_owned()
}

/// Visual roll bands for common equipment stats. These thresholds are not
/// modifier tiers: a single stat can be shared by several slots and sources.
fn gear_affix_split_rule(stat_id: &str) -> Option<(&'static str, Vec<(&'static str, &'static str, &'static str)>)> {
    let s = stat_id.trim();
    match s {
        "base_movement_velocity_+%" => Some(("1|#", vec![("35|#", CLR_T0_GOLD, "T1移速"), ("30|34", CLR_T1_PURPLE, "T2移速"), ("25|29", CLR_T2_CYAN, "T3移速"), ("1|24", "", "")])),
        "base_fire_damage_resistance_%" => Some(("#", vec![("41|#", CLR_T0_GOLD, "T1火抗"), ("36|40", CLR_T1_PURPLE, "T2火抗"), ("31|35", CLR_T2_CYAN, "T3火抗"), ("#|30", "", "")])),
        "base_cold_damage_resistance_%" => Some(("#", vec![("41|#", CLR_T0_GOLD, "T1冰抗"), ("36|40", CLR_T1_PURPLE, "T2冰抗"), ("31|35", CLR_T2_CYAN, "T3冰抗"), ("#|30", "", "")])),
        "base_lightning_damage_resistance_%" => Some(("#", vec![("41|#", CLR_T0_GOLD, "T1电抗"), ("36|40", CLR_T1_PURPLE, "T2电抗"), ("31|35", CLR_T2_CYAN, "T3电抗"), ("#|30", "", "")])),
        "base_chaos_damage_resistance_%" => Some(("#", vec![("24|#", CLR_T0_GOLD, "T1混抗"), ("20|23", CLR_T1_PURPLE, "T2混抗"), ("16|19", CLR_T2_CYAN, "T3混抗"), ("#|15", "", "")])),
        "base_resist_all_elements_%" => Some(("#", vec![("17|#", CLR_T0_GOLD, "T1全抗"), ("15|16", CLR_T1_PURPLE, "T2全抗"), ("12|14", CLR_T2_CYAN, "T3全抗"), ("#|11", "", "")])),
        "all_skill_gem_level_+" => Some(("#", vec![("3|#", CLR_T0_GOLD, "T1全技"), ("2", CLR_T1_PURPLE, "T2全技"), ("1", CLR_T2_CYAN, "核心+1"), ("#|0", "", "")])),
        "additional_strength" => Some(("#", vec![("30|#", CLR_T0_GOLD, "T1力量"), ("24|29", CLR_T1_PURPLE, "T2力量"), ("#|23", "", "")])),
        "additional_dexterity" => Some(("#", vec![("30|#", CLR_T0_GOLD, "T1敏捷"), ("24|29", CLR_T1_PURPLE, "T2敏捷"), ("#|23", "", "")])),
        "additional_intelligence" => Some(("#", vec![("30|#", CLR_T0_GOLD, "T1智慧"), ("24|29", CLR_T1_PURPLE, "T2智慧"), ("#|23", "", "")])),
        "additional_all_attributes" => Some(("#", vec![("15|#", CLR_T0_GOLD, "T1全属"), ("11|14", CLR_T1_PURPLE, "T2全属"), ("#|10", "", "")])),
        "base_spirit" | "base_spirit_from_equipment" => Some(("#", vec![("51|#", CLR_T0_GOLD, "顶精魂"), ("43|50", CLR_T1_PURPLE, "高精魂"), ("35|42", CLR_T2_CYAN, "优精魂"), ("#|34", "", "")])),
        "base_maximum_life" => Some(("#", vec![("200|#", CLR_T0_GOLD, "顶生命"), ("140|199", CLR_T1_PURPLE, "高生命"), ("100|139", CLR_T2_CYAN, "优生命"), ("#|99", "", "")])),
        "base_maximum_mana" => Some(("#", vec![("165|#", CLR_T0_GOLD, "顶魔力"), ("125|164", CLR_T1_PURPLE, "高魔力"), ("105|124", CLR_T2_CYAN, "优魔力"), ("#|104", "", "")])),
        "base_item_found_rarity_+%" => Some(("1|#", vec![("25|#", CLR_T0_GOLD, "顶稀有"), ("15|24", CLR_T1_PURPLE, "T1稀有"), ("11|14", CLR_T2_CYAN, "T2稀有"), ("1|10", "", "")])),
        "local_physical_damage_+%" => Some(("1|# 0", vec![("170|# 0", CLR_T0_GOLD, "顶物伤"), ("135|169 0", CLR_T1_PURPLE, "高物伤"), ("100|134 0", CLR_T2_CYAN, "优物伤"), ("1|99 0", "", "")])),
        "local_energy_shield_+%" => Some(("1|#", vec![("100|#", CLR_T0_GOLD, "顶护盾%"), ("75|99", CLR_T1_PURPLE, "高护盾%"), ("55|74", CLR_T2_CYAN, "优护盾%"), ("1|54", "", "")])),
        "local_evasion_rating_+%" => Some(("1|#", vec![("100|#", CLR_T0_GOLD, "顶闪避%"), ("75|99", CLR_T1_PURPLE, "高闪避%"), ("55|74", CLR_T2_CYAN, "优闪避%"), ("1|54", "", "")])),
        "local_physical_damage_reduction_rating_+%" => Some(("1|#", vec![("100|#", CLR_T0_GOLD, "顶护甲%"), ("75|99", CLR_T1_PURPLE, "高护甲%"), ("55|74", CLR_T2_CYAN, "优护甲%"), ("1|54", "", "")])),
        "local_attack_speed_+%" | "attack_speed_+%" => Some(("1|#", vec![("23|#", CLR_T0_GOLD, "顶攻速"), ("17|22", CLR_T1_PURPLE, "高攻速"), ("14|16", CLR_T2_CYAN, "优攻速"), ("1|13", "", "")])),
        "base_cast_speed_+%" => Some(("1|#", vec![("25|#", CLR_T0_GOLD, "顶施法"), ("20|24", CLR_T1_PURPLE, "高施法"), ("17|19", CLR_T2_CYAN, "优施法"), ("1|16", "", "")])),
        "local_critical_strike_chance_+%" | "critical_strike_chance_+%" => Some(("1|#", vec![("55|#", CLR_T0_GOLD, "顶暴击"), ("35|54", CLR_T1_PURPLE, "高暴击"), ("25|34", CLR_T2_CYAN, "优暴击"), ("1|24", "", "")])),
        "base_critical_strike_multiplier_+" => Some(("1|#", vec![("35|#", CLR_T0_GOLD, "顶暴伤"), ("25|34", CLR_T1_PURPLE, "高暴伤"), ("1|24", "", "")])),
        "spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1法术级"), ("3", CLR_T1_PURPLE, "T2法术级"), ("2", CLR_T2_CYAN, "优法术级"), ("#|1", "", "")])),
        "lightning_spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1电法级"), ("3", CLR_T1_PURPLE, "T2电法级"), ("2", CLR_T2_CYAN, "优电法级"), ("#|1", "", "")])),
        "fire_spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1火法级"), ("3", CLR_T1_PURPLE, "T2火法级"), ("2", CLR_T2_CYAN, "优火法级"), ("#|1", "", "")])),
        "cold_spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1冰法级"), ("3", CLR_T1_PURPLE, "T2冰法级"), ("2", CLR_T2_CYAN, "优冰法级"), ("#|1", "", "")])),
        "chaos_spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1混法级"), ("3", CLR_T1_PURPLE, "T2混法级"), ("2", CLR_T2_CYAN, "优混法级"), ("#|1", "", "")])),
        "physical_spell_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1物法级"), ("3", CLR_T1_PURPLE, "T2物法级"), ("2", CLR_T2_CYAN, "优物法级"), ("#|1", "", "")])),
        "projectile_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1投射级"), ("3", CLR_T1_PURPLE, "T2投射级"), ("2", CLR_T2_CYAN, "优投射级"), ("#|1", "", "")])),
        "melee_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1近战级"), ("3", CLR_T1_PURPLE, "T2近战级"), ("2", CLR_T2_CYAN, "优近战级"), ("#|1", "", "")])),
        "minion_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1召唤级"), ("3", CLR_T1_PURPLE, "T2召唤级"), ("2", CLR_T2_CYAN, "优召唤级"), ("#|1", "", "")])),
        "bow_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1弓技能"), ("3", CLR_T1_PURPLE, "T2弓技能"), ("2", CLR_T2_CYAN, "优弓技能"), ("#|1", "", "")])),
        "crossbow_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1弩技能"), ("3", CLR_T1_PURPLE, "T2弩技能"), ("2", CLR_T2_CYAN, "优弩技能"), ("#|1", "", "")])),
        "attack_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1攻击级"), ("3", CLR_T1_PURPLE, "T2攻击级"), ("2", CLR_T2_CYAN, "优攻击级"), ("#|1", "", "")])),
        "elemental_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1元素级"), ("3", CLR_T1_PURPLE, "T2元素级"), ("2", CLR_T2_CYAN, "优元素级"), ("#|1", "", "")])),
        "lightning_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1闪电级"), ("3", CLR_T1_PURPLE, "T2闪电级"), ("2", CLR_T2_CYAN, "优闪电级"), ("#|1", "", "")])),
        "fire_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1火焰级"), ("3", CLR_T1_PURPLE, "T2火焰级"), ("2", CLR_T2_CYAN, "优火焰级"), ("#|1", "", "")])),
        "cold_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1冰冷级"), ("3", CLR_T1_PURPLE, "T2冰冷级"), ("2", CLR_T2_CYAN, "优冰冷级"), ("#|1", "", "")])),
        "chaos_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1混沌级"), ("3", CLR_T1_PURPLE, "T2混沌级"), ("2", CLR_T2_CYAN, "优混沌级"), ("#|1", "", "")])),
        "physical_skill_gem_level_+" => Some(("#", vec![("4|#", CLR_T0_GOLD, "T1物理级"), ("3", CLR_T1_PURPLE, "T2物理级"), ("2", CLR_T2_CYAN, "优物理级"), ("#|1", "", "")])),
        _ => gear_additional::additional_gear_bands(s),
    }
}

fn expedition_or_chest_simple_rule(fname_low: &str, stat_id: &str) -> Option<(&'static str, &'static str)> {
    if fname_low.contains("expedition_relic") {
        let (kind, badge) = crate::expedition_advisor::remnant_stat_badge(stat_id)?;
        let color = match kind {
            "lethal" => CLR_LETHAL,
            "build" => CLR_T1_PURPLE,
            "caution" => CLR_CAUTION,
            "premium" => CLR_T0_GOLD,
            "profit" => CLR_PROFIT,
            _ => return None,
        };
        return Some((color, badge));
    }
    if fname_low.contains("chest_stat") {
        return match stat_id {
            "chest_display_freeze" => Some((CLR_LETHAL, "☠开箱冰冻·")),
            "chest_display_ice_nova" => Some((CLR_LETHAL, "☠冰霜新星·")),
            "strongbox_rares_are_bloodbound" => Some((CLR_CAUTION, "⚠鲜血绑定·")),
            "chest_item_quantity_+%" | "chest_item_quantity_+%_final_from_mod" => Some((CLR_PROFIT, "★箱数量·")),
            "chest_item_rarity_+%" | "chest_item_rarity_+%_final_from_mod" => Some((CLR_PROFIT, "★箱稀有度·")),
            "chest_drop_additional_unqiue_items" => Some((CLR_T0_GOLD, "★必掉暗金·")),
            "strongbox_can_reopen_X_times" => Some((CLR_T0_GOLD, "★可重开·")),
            _ => None,
        };
    }
    None
}

fn endgame_alert(sid: &str, negative: bool) -> Option<(&'static str, &'static str)> {
    // Some map stats live in the common stat_descriptions file. Avoid fuzzy
    // matching player equipment stats such as a *player's* critical strike.
    match sid {
        "map_player_no_regeneration" => Some((CLR_LETHAL, "☠禁回复·")),
        "map_monsters_cannot_be_leeched_from" => Some((CLR_LETHAL, "☠禁偷取·")),
        "map_monsters_reflect_%_physical_damage" | "map_monsters_reflect_%_elemental_damage" =>
            Some((CLR_LETHAL, "☠反伤·")),
        "map_additional_player_maximum_resistances_%" if negative => Some((CLR_LETHAL, "☠减最大抗·")),
        "map_player_armour_evasion_energy_shield_are_zero" => Some((CLR_LETHAL, "☠防御归零·")),
        "sanctum_maximum_honour_is_1" | "sanctum_cannot_restore_honour" |
        "sanctum_incoming_damage_bypasses_damage_absorption" => Some((CLR_LETHAL, "☠荣誉·")),
        "sanctum_hide_room_all" | "sanctum_prevent_boons" => Some((CLR_CAUTION, "⚠试炼·")),
        "map_monster_damage_+%_final_from_deadly_atlas" | "map_monsters_damage_+%" |
        "map_boss_damage_+%" | "map_monster_attack_cast_and_movement_speed_+%" if !negative =>
            Some((CLR_CAUTION, "⚠增伤速·")),
        "map_sanctum_relic_drop_chance_+%" | "map_lycia2_duplicate_up_to_x_deferred_rewards" |
        "sanctum_merchant_additional_options" | "sanctum_map_reveal_extra_room_each_floor" if !negative =>
            Some((CLR_PROFIT, "★试炼·")),
        "map_ritual_omen_chance_+%" | "map_ritual_additional_reward_rerolls" |
        "map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_cost_no_tribute" if !negative =>
            Some((CLR_PROFIT, "★祭祀·")),
        "expedition_monsters_logbook_chance_+%" | "map_expedition_elite_marker_count_+%" |
        "map_expedition_twinned_elites_surpassing_chance_%" if !negative => Some((CLR_PROFIT, "★探险·")),
        "map_delirium_splinter_stack_size_+%" | "map_breach_fruit_currency_chance_+%" |
        "map_essence_greater_essence_+%" | "map_essence_%_chance_double_corrupted" |
        "map_number_of_rare_packs_+%" | "map_num_extra_strongboxes" |
        "map_chance_for_4_additional_abysses_%" if !negative => Some((CLR_PROFIT, "★收益·")),
        _ => None,
    }
}

fn format_csd_desc(desc: &str, col: &str, badge: &str, mode: CsdColorMode) -> String {
    match mode {
        CsdColorMode::LineOnly => wrap_csd_color(col, desc),
        CsdColorMode::ValueOnly => {
            if desc.contains('{') {
                colorize_placeholder_only(desc, col)
            } else {
                wrap_csd_color(col, desc)
            }
        }
        CsdColorMode::ColorAndTag => {
            if badge.is_empty() {
                wrap_csd_color(col, desc)
            } else {
                wrap_csd_color(col, &format!("{}{}", badge, desc))
            }
        }
    }
}

/// Equipment custom rules preserve PoE2's native Fractured (破溃) / Desecrated / Crafted
/// text colour under `ValueOnly` and `ColorAndTag` by colouring only the optional badge
/// and numeric placeholders while leaving description words unwrapped.
fn format_gear_custom_desc(desc: &str, col: &str, badge: &str, mode: CsdColorMode) -> String {
    match mode {
        CsdColorMode::LineOnly => wrap_csd_color(col, desc),
        CsdColorMode::ValueOnly => {
            if desc.contains('{') {
                colorize_placeholder_only(desc, col)
            } else {
                desc.to_owned()
            }
        }
        CsdColorMode::ColorAndTag => {
            let body = if desc.contains('{') {
                colorize_placeholder_only(desc, col)
            } else {
                desc.to_owned()
            };
            if badge.is_empty() {
                body
            } else {
                format!("{}{}", wrap_csd_color(col, badge), body)
            }
        }
    }
}

/// Split just the first numeric selector, retaining any further stat selectors.
/// Returning None leaves the original row intact (below threshold / unknown format).
fn csd_min_ranges(range: &str, min: f64, tail: &str) -> Option<(String, Option<String>)> {
    let scale = if tail.contains("divide_by_one_hundred") {
        100.0
    } else if tail.contains("per_minute_to_per_second") {
        60.0
    } else {
        1.0
    };
    let scaled = (min * scale).ceil();
    if !scaled.is_finite() || scaled > i32::MAX as f64 {
        return None;
    }
    let threshold = (scaled as i32).max(1);
    let first = range.split_whitespace().next()?;
    let suffix = &range[first.len()..];
    let (lo, hi) = match first.split_once('|') {
        Some(pair) => pair,
        None => (first, first),
    };
    let low = if lo == "#" { i32::MIN } else { lo.parse().ok()? };
    let high = if hi == "#" { i32::MAX } else { hi.parse().ok()? };
    if high < threshold || low > high {
        return None;
    }
    if low >= threshold {
        return Some((range.into(), None));
    }
    Some((
        format!("{threshold}|{hi}{suffix}"),
        Some(format!("{lo}|{}{suffix}", threshold - 1)),
    ))
}

/// Some clients already split `#` into a positive selector and a negative
/// selector, or finer positive ranges. Only subdivide the existing interval.
fn gear_band_intersection(range: &str, target: &str, band: &str) -> Option<String> {
    if range == target {
        return Some(band.into());
    }
    fn selector(s: &str) -> (&str, &str) { s.split_once(' ').unwrap_or((s, "")) }
    let (range, suffix) = selector(range);
    let (target, expected_suffix) = selector(target);
    let (band, band_suffix) = selector(band);
    if !matches!(target, "#" | "1|#") || suffix != expected_suffix || suffix != band_suffix {
        return None;
    }
    fn bounds(s: &str) -> Option<(i32, i32)> {
        let (lo, hi) = s.split_once('|').unwrap_or((s, s));
        let low = if lo == "#" { i32::MIN } else { lo.parse().ok()? };
        let high = if hi == "#" { i32::MAX } else { hi.parse().ok()? };
        Some((low, high))
    }
    let (from, to) = bounds(range)?;
    if (target == "1|#" && from < 1) || from > to || to <= 0 {
        return None;
    }
    let (a, b) = bounds(band)?;
    let (lo, hi) = (a.max(from), b.min(to));
    if lo > hi { return None; }
    let mut result = if lo == hi { lo.to_string() } else if hi == i32::MAX {
        format!("{lo}|#")
    } else if lo == i32::MIN {
        format!("#|{hi}")
    } else {
        format!("{lo}|{hi}")
    };
    if !suffix.is_empty() {
        result.push(' ');
        result.push_str(suffix);
    }
    Some(result)
}

type GearBand = (&'static str, &'static str, &'static str);

// Only undo an exact legacy Lab full-line badge for this stat, selector and
// colour. Keep other imported colours (and current numeric wraps) untouched.
fn legacy_gear_text<'a>(desc: &'a str, range: &str, bands: &[GearBand]) -> Option<&'a str> {
    let (_, color, label) = bands.iter().find(|(r, color, _)| *r == range && !color.is_empty())?;
    let body = desc.strip_prefix(&format!("<{color}>{{{{[{label}] "))?.strip_suffix("}}")?;
    (!body.contains(['<', '>']) && body.contains('{')).then_some(body)
}

fn gear_rows(
    _id: &str, range: &str, desc: &str, target: &str, bands: &[GearBand], cfg: &CsdPatchConfig,
) -> Vec<(String, String)> {
    let mut rows = Vec::new();
    for &(band, color, badge) in bands {
        let Some(selector) = gear_band_intersection(range, target, band) else { continue };
        if color.is_empty() {
            // In Tier mode, leave low-tier rolls clean/uncolored so high T1-T3 rolls pop out clearly.
            rows.push((selector, desc.to_owned()));
            continue;
        }
        rows.push((selector, gear_style::paint(desc, cfg.color(color), badge, cfg.mode)));
    }
    rows
}

/// Per-description edits, keyed by the same one-based block ordinal as
/// compatibility merging. Count a gear identity once across both locales.
#[derive(Default, Debug)]
pub struct CsdBlockEdits {
    pub lines: usize,
    pub gear_stat: Option<String>,
    pub custom_lines: usize,
}

/// Patches any PoE2 1.0 `.csd` file using full block-structured subsection parsing so splitting `1|#`
/// into T1/T2/T3 sub-ranges ALWAYS updates the exact language subsection count header!
pub fn patch_csd_content(
    csd_filename: &str,
    raw_bytes: &[u8],
    cfg: &CsdPatchConfig,
) -> (Vec<u8>, usize) {
    let (bytes, edits) = patch_csd_with_edits(csd_filename, raw_bytes, cfg);
    (bytes, edits.values().map(|block| block.lines).sum())
}

pub fn patch_csd_with_edits(
    csd_filename: &str,
    raw_bytes: &[u8],
    cfg: &CsdPatchConfig,
) -> (Vec<u8>, BTreeMap<usize, CsdBlockEdits>) {
    let mut edits = BTreeMap::new();
    let mut ordinal = 0;
    let bom = raw_bytes.starts_with(&[0xff, 0xfe]);
    let was_u16 = bom || (raw_bytes.len() >= 4 && raw_bytes[1] == 0 && raw_bytes[3] == 0);
    let text = decode_utf16le_or_utf8(raw_bytes);
    if (was_u16 && raw_bytes.len() % 2 != 0) || text.contains('\u{fffd}') {
        return (raw_bytes.to_vec(), edits);
    }
    let fname_low = csd_filename.to_ascii_lowercase();
    // Expedition remnants reuse movement/attack/cast speed IDs for monsters.
    // Their numbers are not equipment rolls, even when the stat ID is identical.
    let gear_file = cfg.enable_gear_t1_t3
        && fname_low.rsplit(['/', '\\']).next() == Some("stat_descriptions.csd");
    let keyword_rules: Vec<_> = cfg.custom_affix_rules.iter()
        .filter(|cr| cr.stat_id.is_empty())
        .map(|cr| (normalize_affix_keyword(&cr.keyword), cr))
        .filter(|(keyword, _)| keyword.chars().count() >= 2)
        .collect();
    static ENTRY: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r#"^(\s*)([#\d|+\-. \t]+?)\s+"((?:\\.|[^"\\\r\n])*)"(.*)$"#).unwrap()
    });
    let eol = if text.contains("\r\n") { "\r\n" } else { "\n" };
    let lines: Vec<&str> = text.lines().collect();
    let n = lines.len();

    let mut out_lines: Vec<String> = Vec::with_capacity(n + 64);
    let mut i = 0usize;

    while i < n {
        if lines[i].trim() != "description" {
            out_lines.push(lines[i].to_string());
            i += 1;
            continue;
        }
        // Capture full description block [block_start .. block_end)
        ordinal += 1;
        let mut edit = CsdBlockEdits::default();
        let block_start = i;
        i += 1;
        while i < n {
            let st = lines[i].trim();
            if st == "description" || st.starts_with("no_description ") || st.starts_with("include ") {
                break;
            }
            i += 1;
        }
        let block = &lines[block_start..i];
        let mut stat_idx: Option<usize> = None;
        for (k, &bl) in block.iter().enumerate().skip(1) {
            if !bl.trim().is_empty() {
                stat_idx = Some(k);
                break;
            }
        }
        let Some(s_idx) = stat_idx else {
            out_lines.extend(block.iter().map(|s| s.to_string()));
            continue;
        };
        let toks: Vec<&str> = block[s_idx].split_whitespace().collect();
        if toks.len() < 2 || toks[0].parse::<usize>().ok() != Some(toks.len() - 1) {
            out_lines.extend(block.iter().map(|s| s.to_string()));
            continue;
        }
        let block_sids = &toks[1..];

        // Resolve matching gear T1-T3 split rule, custom affix color rule, or simple alert rule
        let gear_split = if gear_file && (block_sids.len() == 1 ||
            block_sids == ["local_physical_damage_+%", "local_weapon_no_physical_damage"]) {
            gear_affix_split_rule(block_sids[0])
        } else {
            None
        };
        let damage_pair = gear_file && gear_style::damage_pair(block_sids);
        let stat_rule = cfg.custom_affix_rules.iter().find(|cr| {
            !cr.stat_id.is_empty() && block_sids.iter().any(|s| s.eq_ignore_ascii_case(&cr.stat_id))
        });

        out_lines.extend(block[..=s_idx].iter().map(|s| s.to_string()));
        // With localized sections, keep the fallback English and other translations
        // unmodified. Single-language files without a lang header remain supported.
        let zh_lang = |s: &str| {
            matches!(s.strip_prefix("lang").map(str::trim), Some("\"Traditional Chinese\"" | "\"Simplified Chinese\""))
        };
        let has_zh = block.iter().any(|line| zh_lang(line.trim()));
        let mut target_lang = !has_zh;
        let mut k = s_idx + 1;
        while k < block.len() {
            let cur = block[k];
            let cst = cur.trim();
            if cst.starts_with("lang ") || cst.starts_with("lang\t") {
                target_lang = !has_zh || zh_lang(cst);
                out_lines.push(cur.to_string());
                k += 1;
                continue;
            }
            if let Ok(expected_cnt) = cst.parse::<usize>() {
                let cnt_indent = &cur[..cur.len() - cur.trim_start().len()];
                k += 1;
                let mut sub_entries: Vec<&str> = Vec::new();
                while k < block.len() {
                    let ns = block[k].trim();
                    if ns.starts_with("lang ") || ns.starts_with("lang\t") || ns.is_empty() {
                        break;
                    }
                    sub_entries.push(block[k]);
                    k += 1;
                }
                if target_lang && sub_entries.len() == expected_cnt && expected_cnt > 0 {
                    let mut new_sub: Vec<String> = Vec::with_capacity(sub_entries.len() + 4);
                    // Before whole-line colouring the zero-rename preset wrote
                    // numeric tags without badges. Only migrate these when the
                    // same language section also has the old grey roll.
                    let old_numeric_section = gear_split.is_some()
                        && sub_entries.iter().any(|row| row.contains("<rgb(193,201,218)>{{{"));
                    for &entry in &sub_entries {
                        let Some(caps) = ENTRY.captures(entry) else {
                            new_sub.push(entry.to_string());
                            continue;
                        };
                        let indent = &caps[1];
                        let range_spec = caps[2].trim();
                        let mut rt_norm = range_spec.split_whitespace().collect::<Vec<_>>().join(" ");
                        let original = &caps[3];
                        let tail = &caps[4];
                        let tail_low = tail.to_ascii_lowercase();
                        let negative = tail_low.split_whitespace().zip(tail_low.split_whitespace().skip(1))
                            .any(|pair| pair == ("negate", "1"))
                            || rt_norm.split_whitespace().next()
                                .and_then(|r| r.rsplit('|').next()?.parse::<i32>().ok())
                                .is_some_and(|hi| hi < 0);
                        let reduction = negative && block_sids.len() == 1
                            && gear_style::beneficial_reduction(block_sids[0]);
                        // Keep imported markup and our own previous edits intact;
                        // nesting a second color around a format expression can
                        // break parsing or duplicate tier badges on every update.
                        let mut migrated = None;
                        let desc = if original.contains(">{") {
                            let bands = gear_split.as_ref().map(|(_, b)| b.as_slice()).unwrap_or_default();
                            // Check legacy single-tag `[T1xxx] ` format FIRST so `previous_numbers`'s
                            // generic whole-line unwrapper doesn't leave an old `[T1xxx] ` prefix behind.
                            let legacy = legacy_gear_text(original, &rt_norm, bands);
                            migrated = if legacy.is_none() && gear_file {
                                gear_style::previous_numbers(
                                    block_sids[0], original, &rt_norm, bands, damage_pair, reduction, old_numeric_section, cfg,
                                )
                            } else {
                                None
                            };
                            let Some(body) = legacy.or(migrated.as_deref()) else {
                                new_sub.push(entry.to_string());
                                continue;
                            };
                            body
                        } else { original };
                        if desc.is_empty() {
                            new_sub.push(entry.to_string());
                            continue;
                        }
                        // 0) Custom user affix highlight rule (highest priority!)
                        let custom_rule = stat_rule.or_else(|| {
                            if keyword_rules.is_empty() { return None; }
                            let visible = normalize_affix_keyword(desc);
                            keyword_rules.iter().filter(|(keyword, _)| visible.contains(keyword))
                                .max_by_key(|(keyword, _)| keyword.len()).map(|(_, cr)| *cr)
                        });
                        let mut remaining = None;
                        if let Some(cr) = custom_rule {
                            if !negative || reduction || (cr.badge.starts_with('☠') && cr.min_val.is_none()) {
                                let col_spec = if let Some((r, g, b)) = parse_hex6(&cr.color_hex) {
                                    format!("rgb({r},{g},{b})")
                                } else {
                                    CLR_T0_GOLD.to_string()
                                };
                                let badge = cr.badge.replace(['"', '\\', '\r', '\n', '{', '}', '|', '<', '>'], "");
                                let is_common_stat_file = fname_low.rsplit(['/', '\\']).next() == Some("stat_descriptions.csd");
                                let new_d = if is_common_stat_file {
                                    format_gear_custom_desc(desc, &col_spec, &badge, cfg.mode)
                                } else {
                                    format_csd_desc(desc, &col_spec, &badge, cfg.mode)
                                };
                                if new_d != original {
                                    let ranges = if let Some(min) = cr.min_val {
                                        if reduction {
                                            gear_style::reduction_ranges(&rt_norm, min, &tail_low)
                                        } else {
                                            csd_min_ranges(&rt_norm, min, &tail_low)
                                        }
                                    } else {
                                        Some((range_spec.into(), None))
                                    };
                                    if let Some((selected, remainder)) = ranges {
                                        new_sub.push(format!("{indent}{selected} \"{new_d}\"{tail}"));
                                        edit.lines += 1;
                                        edit.custom_lines += 1;
                                        let Some(rest) = remainder else { continue };
                                        // A custom threshold only owns the selected interval.
                                        // Run the remaining values through normal roll bands.
                                        remaining = Some(format!("{indent}{rest} \"{desc}\"{tail}"));
                                        rt_norm = rest;
                                    }
                                }
                            }
                        }
                        let entry = remaining.as_deref().unwrap_or(entry);
                        let range_spec = if remaining.is_some() { rt_norm.as_str() } else { range_spec };

                        // 1) A negative selector alone is not a danger signal.
                        if cfg.enable_negative_red_alerts && negative
                            && gear_style::harmful_reduction(block_sids[0]) {
                            let badge = if block_sids.contains(&"map_additional_player_maximum_resistances_%") {
                                "☠减最大抗·"
                            } else {
                                "☠"
                            };
                            let new_d = format_csd_desc(desc, cfg.color(CLR_LETHAL), badge, cfg.mode);
                            if new_d != desc {
                                new_sub.push(format!("{indent}{range_spec} \"{new_d}\"{tail}"));
                                edit.lines += 1;
                                continue;
                            }
                        }

                        // 2) Bounty watchlist (not a market estimate)
                        if cfg.enable_foretold_bounty_alerts
                            && block_sids.iter().any(|sid| FORETOLD_BOUNTY_HIGH_IDS.iter().any(|b| b.eq_ignore_ascii_case(sid)))
                        {
                            let new_d = format_csd_desc(desc, cfg.color(CLR_PROFIT), "★悬赏·", cfg.mode);
                            if new_d != desc {
                                new_sub.push(format!("{indent}{range_spec} \"{new_d}\"{tail}"));
                                edit.lines += 1;
                                continue;
                            }
                        }

                        // 3) Common item descriptions:
                        // - Tier mode: split banded stats into T1/T2/T3 roll tiers; low rolls stay clean.
                        // - Category mode: color every equipment stat by its semantic category with no tier badges.
                        if gear_file {
                            let mut parts = match cfg.gear_color_scheme {
                                GearColorScheme::Tier => {
                                    if let Some((target, ref bands)) = gear_split {
                                        if negative {
                                            Vec::new()
                                        } else {
                                            gear_rows(block_sids[0], &rt_norm, desc, target, bands, cfg)
                                        }
                                    } else {
                                        Vec::new()
                                    }
                                }
                                GearColorScheme::Category => gear_style::category_rows(
                                    block_sids,
                                    &rt_norm,
                                    desc,
                                    negative,
                                    damage_pair,
                                    gear_split.is_some(),
                                    cfg.mode,
                                ),
                            };
                            if parts.is_empty() && migrated.is_some() && desc != original {
                                parts.push((range_spec.to_owned(), desc.to_owned()));
                            }
                            let changed = parts
                                .iter()
                                .filter(|(_, value)| value != original && (value != desc || migrated.is_some()))
                                .count();
                            if changed > 0 {
                                edit.gear_stat.get_or_insert_with(|| block_sids[0].to_owned());
                                edit.lines += changed;
                                for (selector, text) in parts {
                                    new_sub.push(format!("{indent}{selector} \"{text}\"{tail}"));
                                }
                                continue;
                            }
                        }

                        // 4) Shared expedition rules and strongboxes
                        if cfg.enable_sanctum_expedition_chest_monster || cfg.enable_reward_alerts || cfg.enable_map_hazards {
                            let alert = block_sids.iter().filter_map(|sid| {
                                expedition_or_chest_simple_rule(&fname_low, sid)
                                    .or_else(|| endgame_alert(sid, negative))
                                    .filter(|(_, badge)| {
                                        if badge.starts_with('★') {
                                            cfg.enable_reward_alerts && !negative
                                        } else if fname_low.contains("expedition_relic") || fname_low.contains("chest_stat")
                                            || fname_low.contains("sanctum_relic") || sid.starts_with("sanctum_")
                                        {
                                            cfg.enable_sanctum_expedition_chest_monster
                                        } else {
                                            cfg.enable_map_hazards
                                        }
                                    })
                            }).min_by_key(|(_, badge)| match badge.chars().next() {
                                Some('☠') => 0, Some('⚠') => 1, _ => 2,
                            });
                            if let Some((col, bdg)) = alert {
                                let new_d = format_csd_desc(desc, cfg.color(col), bdg, cfg.mode);
                                if new_d != desc {
                                    new_sub.push(format!("{indent}{range_spec} \"{new_d}\"{tail}"));
                                    edit.lines += 1;
                                    continue;
                                }
                            }
                        }

                        // 5) Map / Sanctum / Monster CSD hazard & profit alerts
                        let map_file = fname_low.contains("map_stat");
                        let other_file = fname_low.contains("expedition_relic")
                            || fname_low.contains("sanctum_relic")
                            || fname_low.contains("monster_stat")
                            || fname_low.contains("chest_stat");
                        if !negative && (map_file || other_file) {
                            let mut target_color: Option<(&str, &str)> = None;
                            for &sid_raw in block_sids {
                                let sid = sid_raw.to_ascii_lowercase();
                                if sid.contains("reflect")
                                    || sid.contains("no_regeneration")
                                    || sid.contains("immune_to_")
                                    || sid.contains("cannot_be_leeched")
                                    || sid.contains("cull")
                                    || sid.contains("freeze")
                                {
                                    target_color = Some((CLR_LETHAL, "☠"));
                                    break;
                                } else if sid.contains("monsters_damage")
                                    || sid.contains("critical_strike")
                                    || sid.contains("penetrate")
                                    || sid.contains("additional_number_of_proj")
                                    || sid.contains("attack_cast_and_movement_speed")
                                {
                                    target_color = Some((CLR_CAUTION, "⚠"));
                                    break;
                                } else if sid.contains("quantity") || sid.contains("rarity") || sid.contains("pack_size") {
                                    target_color = Some((CLR_PROFIT, "★"));
                                    break;
                                }
                            }
                            if let Some((col, bdg)) = target_color.filter(|(col, _)| {
                                if *col == CLR_PROFIT { cfg.enable_reward_alerts }
                                else if map_file { cfg.enable_map_hazards }
                                else { cfg.enable_sanctum_expedition_chest_monster }
                            }) {
                                let new_d = format_csd_desc(desc, cfg.color(col), bdg, cfg.mode);
                                if new_d != desc {
                                    new_sub.push(format!("{indent}{range_spec} \"{new_d}\"{tail}"));
                                    edit.lines += 1;
                                    continue;
                                }
                            }
                        }

                        new_sub.push(entry.to_string());
                    }
                    if expected_cnt == new_sub.len() {
                        out_lines.push(cur.to_string());
                    } else {
                        out_lines.push(format!("{cnt_indent}{}", new_sub.len()));
                    }
                    out_lines.extend(new_sub);
                } else {
                    out_lines.push(cur.to_string());
                    out_lines.extend(sub_entries.iter().map(|s| s.to_string()));
                }
                continue;
            }
            out_lines.push(cur.to_string());
            k += 1;
        }
        if edit.lines > 0 {
            edits.insert(ordinal, edit);
        }
    }

    if edits.is_empty() {
        return (raw_bytes.to_vec(), edits);
    }
    let mut joined = out_lines.join(eol);
    if text.ends_with('\n') {
        joined.push_str(eol);
    }
    let mut bytes = Vec::with_capacity(raw_bytes.len());
    if was_u16 {
        if bom {
            bytes.extend_from_slice(&[0xff, 0xfe]);
        }
        bytes.extend(joined.encode_utf16().flat_map(u16::to_le_bytes));
    } else {
        if raw_bytes.starts_with(&[0xef, 0xbb, 0xbf]) {
            bytes.extend_from_slice(&[0xef, 0xbb, 0xbf]);
        }
        bytes.extend_from_slice(joined.as_bytes());
    }
    (bytes, edits)
}

/// Patches PoE2 1.0 `Words.datc64` (Unique item names, col 48 localized / col 4 key, Wordlist==6) with live prices!
pub fn patch_words_datc64(
    raw_loc: &[u8],
    raw_en_ref: Option<&[u8]>,
    price_map: &HashMap<String, f64>,
    thresholds: &PriceColorThresholds,
    currency_cfg: &PriceCurrencyConfig,
    hide_1c: bool,
    cn_zero_rename_v3: bool,
) -> Result<(Vec<u8>, usize), String> {
    if cn_zero_rename_v3 {
        return Ok((raw_loc.to_vec(), 0));
    }
    let mut tbl = Datc64Table::parse(raw_loc)?;
    // +4 is the lookup key, not a safe fallback for a missing localized
    // column. Skip incompatible schemas instead of rewriting identifiers.
    if tbl.row_len < 56 {
        return Ok((raw_loc.to_vec(), 0));
    }
    let text_off = 48;
    let en_tbl = raw_en_ref
        .and_then(|b| Datc64Table::parse(b).ok())
        .filter(|t| t.row_count == tbl.row_count);
    let en_text_off = en_tbl.as_ref().map(|t| if t.row_len >= 56 { 48 } else { 4 }).unwrap_or(4);

    let mut patched = 0usize;
    for r in 0..tbl.row_count {
        let base = r * tbl.row_len;
        if tbl.fixed_rows[base..base + 4] != 6u32.to_le_bytes() {
            continue;
        }
        let Some(orig) = tbl.read_string(r, text_off) else {
            continue;
        };
        if orig.is_empty() || orig.len() > 512 {
            continue;
        }
        let clean = strip_price_tags_surgically(&orig);
        if clean.is_empty() || clean.chars().count() > 80 {
            continue;
        }
        let en_name = en_tbl
            .as_ref()
            .and_then(|et| et.read_string(r, en_text_off)
                .filter(|s| !s.trim().is_empty())
                .or_else(|| et.read_string(r, 4)))
            .map(|s| strip_price_tags_surgically(&s))
            .unwrap_or_default();

        let ex_opt = (!en_name.is_empty())
            .then(|| price_map.get(&en_name.trim().to_ascii_lowercase()).copied())
            .flatten()
            .or_else(|| price_map.get(&clean.trim().to_ascii_lowercase()).copied());

        // A suppressed/missing quote must not leave a prior season's label behind.
        let new_name = match ex_opt {
            Some(ex) if ex.is_finite() && ex > 0.0 => format_item_price_name_v2(
                &clean,
                if en_name.is_empty() { None } else { Some(en_name.as_str()) },
                ex,
                thresholds,
                currency_cfg,
                hide_1c,
                false,
            ),
            _ => clean,
        };
        if new_name != orig && tbl.write_string(r, text_off, &new_name) {
            patched += 1;
        }
    }
    Ok((tbl.to_bytes(), patched))
}

/// Patches PoE2 1.0 `EndgameMaps.datc64` Ocean Rumour clues (col 25 / off=227) using `WorldAreas.datc64` row index,
/// turning cryptic sea rumours into direct Expedition dig-site / BOSS / Unique map labels!
pub fn patch_endgame_maps_ocean_rumours(
    raw_endgame_maps: &[u8],
    raw_world_areas: &[u8],
) -> Result<(Vec<u8>, usize), String> {
    patch_ocean_with_style(raw_endgame_maps, raw_world_areas, "rating")
}

pub fn patch_ocean_with_style(raw_endgame_maps: &[u8], raw_world_areas: &[u8], style: &str) -> Result<(Vec<u8>, usize), String> {
    let wa_tbl = Datc64Table::parse(raw_world_areas)?;
    let mut em_tbl = Datc64Table::parse(raw_endgame_maps)?;
    if wa_tbl.row_count == 0 || em_tbl.row_count == 0 || em_tbl.row_len < 16 {
        return Ok((raw_endgame_maps.to_vec(), 0));
    }

    let mut wa_id_by_row: HashMap<usize, String> = HashMap::new();
    for r in 0..wa_tbl.row_count {
        if let Some(id) = wa_tbl.read_string(r, 0) {
            if !id.is_empty() {
                wa_id_by_row.insert(r, id);
            }
        }
    }

    let catalog: HashMap<&str, String> = SAILING_ISLANDS.iter()
        .map(|&(id, grade, name, detail, _)| (id, island_label(grade, name, detail, style)))
        .collect();

    let mut ocean_rows: Vec<(usize, &str)> = Vec::new();
    for r in 0..em_tbl.row_count {
        if let Some(widx_u) = em_tbl.get_u64(r, 0) {
            let widx = widx_u as usize;
            if let Some(wid) = wa_id_by_row.get(&widx) {
                if let Some(lbl) = catalog.get(wid.as_str()) {
                    ocean_rows.push((r, lbl));
                }
            }
        }
    }
    if ocean_rows.is_empty() {
        return Ok((raw_endgame_maps.to_vec(), 0));
    }

    // Verify calibrated PoE2 1.0 off=227 first, else scan for sparse string column populated ONLY on ocean rows
    let ocean_set: std::collections::HashSet<usize> = ocean_rows.iter().map(|(r, _)| *r).collect();
    let col_score = |off: usize| -> (usize, usize) {
        let mut o_ok = 0usize;
        let mut non_o = 0usize;
        for r in 0..em_tbl.row_count {
            if let Some(s) = em_tbl.read_string(r, off) {
                if !s.trim().is_empty() && s.len() <= 160 {
                    if ocean_set.contains(&r) {
                        o_ok += 1;
                    } else {
                        non_o += 1;
                    }
                }
            }
        }
        (o_ok, non_o)
    };

    let mut clue_off: Option<usize> = None;
    if 227 + 8 <= em_tbl.row_len {
        let (o_ok, non_o) = col_score(227);
        if o_ok >= (ocean_rows.len() / 2).max(2) && non_o <= 8 {
            clue_off = Some(227);
        }
    }
    if clue_off.is_none() {
        let mut best_off = None;
        let mut best_sc = -1i64;
        for off in 8..=em_tbl.row_len.saturating_sub(8) {
            let (o_ok, non_o) = col_score(off);
            if o_ok >= (ocean_rows.len() / 2).max(2) && non_o <= 8 {
                let sc = (o_ok as i64) * 10 - (non_o as i64);
                if sc > best_sc {
                    best_sc = sc;
                    best_off = Some(off);
                }
            }
        }
        clue_off = best_off;
    }

    let Some(target_off) = clue_off else {
        return Ok((raw_endgame_maps.to_vec(), 0));
    };

    let mut patched = 0usize;
    for (r, label) in ocean_rows {
        let Some(cur) = em_tbl.read_string(r, target_off) else {
            continue;
        };
        if !cur.trim().is_empty() && cur != label && em_tbl.write_string(r, target_off, label) {
            patched += 1;
        }
    }
    Ok((em_tbl.to_bytes(), patched))
}

/// Use the same source colours as the trade overlays. Only native header
/// identities are evidence of origin, never the roll or the item's status.
pub fn patch_client_strings_alt_colors(raw: &[u8]) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw)?;
    if tbl.row_len < 16 {
        return Err("词缀来源表结构与当前版本不符。".into());
    }
    let palette: HashMap<&str, &str> = serde_json::from_str(include_str!("affix_colors.json"))
        .map_err(|e| format!("词缀来源色板解析失败：{e}"))?;
    let mut patched = 0usize;
    for r in 0..tbl.row_count {
        let Some(k) = tbl.read_string(r, 0) else {
            continue;
        };
        let Some(header) = k.strip_prefix("ModDescriptionLine") else { continue };
        let source = match header {
            "Prefix" => "prefix",
            "Suffix" => "suffix",
            "Crafted" | "CraftedPrefix" | "CraftedSuffix" => "crafted",
            "Fractured" | "FracturedPrefix" | "FracturedSuffix" => "fractured",
            "Desecrated" => "desecrated",
            "CorruptedImplicit" => "corrupted",
            "Rune" | "Augment" => "rune",
            // Tier/Rank strings are shared templates. The game only resolves
            // {0} at runtime: painting the template gold would imply every roll is T1.
            _ => continue,
        };
        let Some(raw_val) = tbl.read_string(r, 8) else { continue };
        let (red, green, blue) = palette.get(source).and_then(|hex| parse_hex6(hex))
            .ok_or_else(|| format!("词缀来源颜色无效：{source}"))?;
        let col = format!("rgb({red},{green},{blue})");
        // Wrapper lines (Fractured / Desecrated / Crafted) embed ModDescriptionLinePrefix/Suffix
        // into `{0}`, which already carries its own colour tag. Keep `{0}` outside our tag so
        // PoE2's rich-text parser never sees broken nested `<rgb(...)>{{...<rgb(...)>{{...}}}}`!
        let wraps_colored_child = matches!(
            header,
            "Fractured" | "FracturedPrefix" | "FracturedSuffix" | "Desecrated" | "Crafted" | "CraftedPrefix" | "CraftedSuffix"
        );
        // Only unwrap known old Lab templates. Imported tags, nested markup,
        // different colours and already escaped templates are not ours to edit.
        let owned_unwrapped: String;
        let val = match (header, raw_val.as_str()) {
            ("Prefix", "<itemprefix>{前缀 \"{0}\"}") => "前缀 \"{0}\"",
            ("Suffix", "<itemsuffix>{后缀 \"{0}\"}") => "后缀 \"{0}\"",
            ("Fractured", "<fractured>{已破裂 {0}}") => "已破裂 {0}",
            ("Desecrated", "<archnemesismodchaospurple>{已亵渎 {0}}") => "已亵渎 {0}",
            ("CorruptedImplicit", "<brequelwarning>{腐化附魔}") => "腐化附魔",
            (_, text) if text.contains('<') => {
                // Handle previous single-braced `<col>{...{0}...}`, double-braced `<col>{{...{0}...}}`,
                // and already-upgraded non-nested `<col>{{label}} {0}` templates cleanly.
                let prefix_dbl = format!("<{col}>{{{{");
                let prefix_sgl = format!("<{col}>{{");
                if let Some(inner) = text
                    .strip_prefix(&prefix_dbl)
                    .and_then(|t| t.strip_suffix("}}"))
                    .filter(|t| t.contains("{0}") && !t.replace("{0}", "").contains(['{', '}', '<', '>']))
                {
                    inner
                } else if let Some(inner) = text
                    .strip_prefix(&prefix_sgl)
                    .and_then(|t| t.strip_suffix('}'))
                    .filter(|t| t.contains("{0}") && !t.replace("{0}", "").contains(['{', '}', '<', '>']))
                {
                    inner
                } else if wraps_colored_child {
                    if let Some(inner) = text
                        .strip_prefix(&prefix_dbl)
                        .and_then(|t| t.strip_suffix("}} {0}"))
                        .filter(|t| !t.is_empty() && !t.contains(['{', '}', '<', '>']))
                    {
                        owned_unwrapped = format!("{inner} {{0}}");
                        owned_unwrapped.as_str()
                    } else {
                        continue;
                    }
                } else {
                    continue;
                }
            }
            (_, text) if text.trim().is_empty() => continue,
            (_, text) => text,
        };
        // Some translations use a bare placeholder for the crafted/fractured sides.
        let side = match (header, val.trim()) {
            ("CraftedPrefix", "{0}") => "工艺前缀 ",
            ("CraftedSuffix", "{0}") => "工艺后缀 ",
            ("FracturedPrefix", "{0}") => "破溃前缀 ",
            ("FracturedSuffix", "{0}") => "破溃后缀 ",
            _ => "",
        };
        let combined = format!("{side}{val}");
        // ClientStrings formats dynamic lines before parsing colour markup.
        // Literal outer braces must survive that pass; static lines skip it.
        let styled = if wraps_colored_child {
            if let Some(label_part) = combined.strip_suffix("{0}").map(str::trim_end).filter(|s| !s.is_empty()) {
                format!("{} {{0}}", wrap_csd_color(&col, label_part))
            } else if combined.contains("{0}") || combined.contains("{1}") {
                wrap_csd_color(&col, &combined)
            } else {
                format!("<{col}>{{{combined}}}")
            }
        } else if combined.contains("{0}") || combined.contains("{1}") {
            wrap_csd_color(&col, &combined)
        } else {
            format!("<{col}>{{{combined}}}")
        };
        if styled == raw_val {
            continue;
        }
        if tbl.write_string(r, 8, &styled) {
            patched += 1;
        }
    }
    Ok((tbl.to_bytes(), patched))
}

/// Patches `MinimapIcons.datc64` icon radius & pointer distance for high-value targets (100% compliant — NEVER touches ShowInFogOfWar!).
pub fn patch_minimap_icons_boost(raw: &[u8]) -> Result<(Vec<u8>, usize), String> {
    let mut tbl = Datc64Table::parse(raw)?;
    if tbl.row_len < 20 {
        return Ok((raw.to_vec(), 0));
    }
    let targets: [(&str, i32, i32, i32); 13] = [
        ("RareMonsterAlive", 3, 4, 650),
        ("UniqueMonsterAlive", 3, 4, 750),
        ("RogueExile", 3, 4, 700),
        ("Breach", 3, 4, 650),
        ("RitualRune", 3, 4, 650),
        ("Essence", 3, 4, 650),
        ("Shrine", 3, 3, 550),
        ("ShrineActive", 3, 3, 550),
        ("Strongbox", 3, 4, 650),
        ("Abyss", 3, 4, 650),
        ("AbyssPitActive", 3, 4, 650),
        ("AbyssChestActive", 3, 4, 650),
        ("ExpeditionDetonator", 3, 4, 650),
    ];
    let mut patched = 0usize;
    for r in 0..tbl.row_count {
        let Some(id) = tbl.read_string(r, 0) else {
            continue;
        };
        let hit = targets
            .iter()
            .find(|(k, _, _, _)| *k == id)
            .map(|&(_, a, b, c)| (a, b, c))
            .or_else(|| {
                if id.starts_with("UniqueStrongbox") {
                    Some((3, 4, 750))
                } else if id.starts_with("LootFilterLarge") {
                    Some((3, 4, 650))
                } else {
                    None
                }
            });
        if let Some((min_mini, min_large, min_ptr)) = hit {
            let base = r * tbl.row_len;
            if base + 20 <= tbl.fixed_rows.len() {
                let mut changed = false;
                for (off, floor_v) in [(8usize, min_mini), (12usize, min_large)] {
                    let cur = i32::from_le_bytes(tbl.fixed_rows[base + off..base + off + 4].try_into().unwrap());
                    if cur >= 0 && cur < floor_v {
                        tbl.fixed_rows[base + off..base + off + 4].copy_from_slice(&floor_v.to_le_bytes());
                        changed = true;
                    }
                }
                if tbl.row_len >= 24 {
                    let cur_p = i32::from_le_bytes(tbl.fixed_rows[base + 20..base + 24].try_into().unwrap());
                    if cur_p > 0 && cur_p < min_ptr {
                        tbl.fixed_rows[base + 20..base + 24].copy_from_slice(&min_ptr.to_le_bytes());
                        changed = true;
                    }
                }
                if changed {
                    patched += 1;
                }
            }
        }
    }
    Ok((tbl.to_bytes(), patched))
}

// =========================================================================
// 7. Procedural `.dds` + `.dds.header` Icon Stamper (RGBA8/BGRA8 + DXT5/BC3 + ab_glyph)
// =========================================================================

pub const WAYSTONE_SAFE_MAX_X1: [u32; 16] = [
    62, 62, 62, 62, 62, 62, 53, 43, 62, 62, 62, 53, 43, 41, 50, 41,
];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ProceduralStampKind {
    Waystone,
    RegularTablet,
    UniqueTablet,
    UncutGem,
    ExpeditionRune,
    Omen,
    LiquidEmotion,
    SekhemaCoin,
    TempleOrb,
    AbyssBoneEye,
    Essence,
    LineageSupport,
    RuneOrSoulCore,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProceduralStampSpec {
    pub kind: ProceduralStampKind,
    pub top_label: String,
    pub bottom_left_badge: String,
    pub accent_rgb: [u8; 3],
    pub bg_rgb: [u8; 3],
    pub waystone_tier: Option<u8>,
}

mod dds;
pub mod runes;
pub use dds::{check_icon_dds_pair, check_rune_dds_pair, parse_dds_header, DdsHeaderInfo, DdsPixelFormat, IconDdsError};

/// Builds a fresh DX10 RGBA8 (`DXGI_FORMAT_R8G8B8A8_UNORM = 28`) DDS binary + optional `.dds.header` tail.
pub fn encode_rgba8_dds(img: &RgbaImage, mip_count: u32) -> (Vec<u8>, Vec<Vec<u8>>) {
    let w = img.width();
    let h = img.height();
    let mips_n = mip_count.max(1);
    let mut header = vec![0u8; 148];
    header[0..4].copy_from_slice(b"DDS ");
    header[4..8].copy_from_slice(&124u32.to_le_bytes());
    header[8..12].copy_from_slice(&0x0002_100Fu32.to_le_bytes()); // CAPS|HEIGHT|WIDTH|PIXELFORMAT|MIPMAPCOUNT|PITCH
    header[12..16].copy_from_slice(&h.to_le_bytes());
    header[16..20].copy_from_slice(&w.to_le_bytes());
    header[20..24].copy_from_slice(&(w * 4).to_le_bytes());
    header[28..32].copy_from_slice(&mips_n.to_le_bytes());
    header[76..80].copy_from_slice(&32u32.to_le_bytes()); // ddspf.dwSize
    header[80..84].copy_from_slice(&0x4u32.to_le_bytes()); // DDPF_FOURCC
    header[84..88].copy_from_slice(b"DX10");
    header[108..112].copy_from_slice(&0x0040_1008u32.to_le_bytes()); // COMPLEX|TEXTURE|MIPMAP
    header[128..132].copy_from_slice(&28u32.to_le_bytes()); // DXGI_FORMAT_R8G8B8A8_UNORM
    header[132..136].copy_from_slice(&3u32.to_le_bytes()); // TEXTURE2D
    header[140..144].copy_from_slice(&1u32.to_le_bytes()); // arraySize

    let mut mips = Vec::with_capacity(mips_n as usize);
    let mut cur_w = w;
    let mut cur_h = h;
    for level in 0..mips_n {
        let resized = if level == 0 {
            img.clone()
        } else {
            image::imageops::resize(img, cur_w, cur_h, FilterType::Triangle)
        };
        let mut premul = Vec::with_capacity((cur_w * cur_h * 4) as usize);
        for px in resized.pixels() {
            let a = px[3] as u16;
            premul.push(((px[0] as u16 * a + 127) / 255) as u8);
            premul.push(((px[1] as u16 * a + 127) / 255) as u8);
            premul.push(((px[2] as u16 * a + 127) / 255) as u8);
            premul.push(px[3]);
        }
        mips.push(premul);
        cur_w = (cur_w / 2).max(1);
        cur_h = (cur_h / 2).max(1);
    }

    let mut out = header;
    for m in &mips {
        out.extend_from_slice(m);
    }
    (out, mips)
}

/// Encodes an RGBA image into DXT5 (BC3) block-compressed mip chain (16 bytes per 4x4 block).
pub fn encode_dxt5_mip_level(img: &RgbaImage) -> Vec<u8> {
    let w = img.width() as usize;
    let h = img.height() as usize;
    let bx_count = (w + 3) / 4;
    let by_count = (h + 3) / 4;
    let mut out = Vec::with_capacity(bx_count * by_count * 16);

    for by in 0..by_count {
        for bx in 0..bx_count {
            let mut block = [[0u8; 4]; 16];
            let mut a_min = 255u8;
            let mut a_max = 0u8;
            let mut c_min = [255u8; 3];
            let mut c_max = [0u8; 3];
            for py in 0..4 {
                for px in 0..4 {
                    let sx = (bx * 4 + px).min(w - 1) as u32;
                    let sy = (by * 4 + py).min(h - 1) as u32;
                    let p = img.get_pixel(sx, sy).0;
                    block[py * 4 + px] = p;
                    a_min = a_min.min(p[3]);
                    a_max = a_max.max(p[3]);
                    for ch in 0..3 {
                        c_min[ch] = c_min[ch].min(p[ch]);
                        c_max[ch] = c_max[ch].max(p[ch]);
                    }
                }
            }
            // 8 bytes DXT5 alpha block
            out.push(a_max);
            out.push(a_min);
            let mut alpha_bits: u64 = 0;
            let a_span = (a_max as i32 - a_min as i32).max(1);
            for (idx, p) in block.iter().enumerate() {
                let code: u64 = if a_max == a_min {
                    0
                } else {
                    let norm = ((p[3] as i32 - a_min as i32) * 7 + a_span / 2) / a_span;
                    match norm.clamp(0, 7) {
                        7 => 0,
                        0 => 1,
                        v => (8 - v) as u64,
                    }
                };
                alpha_bits |= (code & 0x7) << (idx * 3);
            }
            out.extend_from_slice(&alpha_bits.to_le_bytes()[0..6]);

            // 8 bytes DXT1 color block (RGB565 endpoints + 2-bit indices)
            let rgb565 = |c: [u8; 3]| -> u16 {
                (((c[0] as u16) >> 3) << 11) | (((c[1] as u16) >> 2) << 5) | ((c[2] as u16) >> 3)
            };
            let mut c0 = rgb565(c_max);
            let mut c1 = rgb565(c_min);
            if c0 < c1 {
                std::mem::swap(&mut c0, &mut c1);
            }
            out.extend_from_slice(&c0.to_le_bytes());
            out.extend_from_slice(&c1.to_le_bytes());

            let unpack565 = |v: u16| -> [i32; 3] {
                [
                    (((v >> 11) & 31) as i32) * 255 / 31,
                    (((v >> 5) & 63) as i32) * 255 / 63,
                    ((v & 31) as i32) * 255 / 31,
                ]
            };
            let p0 = unpack565(c0);
            let p1 = unpack565(c1);
            let palette = [
                p0,
                p1,
                [(2 * p0[0] + p1[0]) / 3, (2 * p0[1] + p1[1]) / 3, (2 * p0[2] + p1[2]) / 3],
                [(p0[0] + 2 * p1[0]) / 3, (p0[1] + 2 * p1[1]) / 3, (p0[2] + 2 * p1[2]) / 3],
            ];
            let mut c_indices: u32 = 0;
            for (idx, px) in block.iter().enumerate() {
                let mut best = 0u32;
                let mut best_d = i32::MAX;
                for (pi, pal) in palette.iter().enumerate() {
                    let dr = px[0] as i32 - pal[0];
                    let dg = px[1] as i32 - pal[1];
                    let db = px[2] as i32 - pal[2];
                    let d = dr * dr + dg * dg + db * db;
                    if d < best_d {
                        best_d = d;
                        best = pi as u32;
                    }
                }
                c_indices |= best << (idx * 2);
            }
            out.extend_from_slice(&c_indices.to_le_bytes());
        }
    }
    out
}

/// Renders a crisp procedural icon stamp (supports Waystones, Tablets, Uncut Gems, 33 Expedition Runes,
/// Omens, Liquid Emotions L1-L10, Sekhema Coins F1-F4, Temple Orbs, Abyss Bones/Eyes, Essences, Lineage Supports, Runes/Soul Cores).
pub fn render_procedural_icon_stamp(
    base_img: Option<&RgbaImage>,
    width: u32,
    height: u32,
    spec: &ProceduralStampSpec,
    font_bytes: Option<&[u8]>,
) -> RgbaImage {
    let w = width.max(32);
    let h = height.max(32);
    let mut canvas = match base_img {
        Some(im) if im.dimensions() == (w, h) => im.clone(),
        Some(im) => image::imageops::resize(im, w, h, FilterType::Lanczos3),
        None => {
            let mut bg = RgbaImage::from_pixel(w, h, Rgba([spec.bg_rgb[0], spec.bg_rgb[1], spec.bg_rgb[2], 245]));
            // Draw crisp 2px accent border
            let border = Rgba([spec.accent_rgb[0], spec.accent_rgb[1], spec.accent_rgb[2], 255]);
            for x in 0..w {
                for dy in 0..2 {
                    bg.put_pixel(x, dy, border);
                    bg.put_pixel(x, h - 1 - dy, border);
                }
            }
            for y in 0..h {
                for dx in 0..2 {
                    bg.put_pixel(dx, y, border);
                    bg.put_pixel(w - 1 - dx, y, border);
                }
            }
            bg
        }
    };

    // Top banner pill
    if !spec.top_label.is_empty() {
        let banner_h = (h as f32 * 0.28).round().max(16.0) as u32;
        fill_rect_alpha(
            &mut canvas,
            2,
            2,
            w.saturating_sub(4),
            banner_h,
            [spec.bg_rgb[0] / 2, spec.bg_rgb[1] / 2, spec.bg_rgb[2] / 2, 215],
        );
        draw_text_ab_glyph(
            &mut canvas,
            &spec.top_label,
            4,
            3,
            w.saturating_sub(8),
            (banner_h as f32 * 0.85).max(12.0),
            [spec.accent_rgb[0], spec.accent_rgb[1], spec.accent_rgb[2], 255],
            font_bytes,
        );
    }

    // Bottom-left price/tier capsule (strictly obeys WAYSTONE_SAFE_MAX_X1 when waystone_tier is set!)
    if !spec.bottom_left_badge.is_empty() {
        let max_x1 = spec
            .waystone_tier
            .and_then(|t| WAYSTONE_SAFE_MAX_X1.get(t.saturating_sub(1) as usize).copied())
            .map(|x| (x * w) / 108)
            .unwrap_or((w * 56) / 108);
        let cap_h = (h as f32 * 0.28).round().max(16.0) as u32;
        let cap_y = h.saturating_sub(cap_h + 2);
        fill_rect_alpha(&mut canvas, 2, cap_y, max_x1.saturating_sub(2), cap_h, [10, 8, 16, 225]);
        draw_text_ab_glyph(
            &mut canvas,
            &spec.bottom_left_badge,
            4,
            cap_y + 1,
            max_x1.saturating_sub(5),
            (cap_h as f32 * 0.82).max(11.0),
            [spec.accent_rgb[0], spec.accent_rgb[1], spec.accent_rgb[2], 255],
            font_bytes,
        );
    }

    canvas
}

fn fill_rect_alpha(img: &mut RgbaImage, x0: u32, y0: u32, rw: u32, rh: u32, col: [u8; 4]) {
    let x1 = (x0 + rw).min(img.width());
    let y1 = (y0 + rh).min(img.height());
    let sa = col[3] as f32 / 255.0;
    for y in y0..y1 {
        for x in x0..x1 {
            let dst = img.get_pixel(x, y).0;
            let r = (col[0] as f32 * sa + dst[0] as f32 * (1.0 - sa)) as u8;
            let g = (col[1] as f32 * sa + dst[1] as f32 * (1.0 - sa)) as u8;
            let b = (col[2] as f32 * sa + dst[2] as f32 * (1.0 - sa)) as u8;
            let a = (col[3] as f32 + dst[3] as f32 * (1.0 - sa)).round() as u8;
            img.put_pixel(x, y, Rgba([r, g, b, a]));
        }
    }
}

fn draw_text_ab_glyph(
    img: &mut RgbaImage,
    text: &str,
    x0: u32,
    y0: u32,
    max_width: u32,
    px_size: f32,
    color: [u8; 4],
    font_bytes: Option<&[u8]>,
) {
    let Some(bytes) = font_bytes else {
        return;
    };
    let Ok(font) = FontRef::try_from_slice(bytes) else {
        return;
    };
    let desired = font.as_scaled(PxScale::from(px_size));
    let width: f32 = text.chars().map(|c| desired.h_advance(desired.glyph_id(c))).sum();
    // The narrowest T16 badge has just 36 px. Condense long decimals slightly
    // before shrinking their height; keep both slots centered after fitting.
    let fit = (max_width as f32 / width.max(1.0)).min(1.0);
    let scale = PxScale { x: px_size * fit, y: px_size * (fit * 1.25).min(1.0) };
    let scaled = font.as_scaled(scale);
    let mut pen_x = x0 as f32 + (max_width as f32 - width * fit) * 0.5;
    let baseline = y0 as f32 + (px_size - scale.y) * 0.5 + scaled.ascent();

    for ch in text.chars() {
        let gid = scaled.glyph_id(ch);
        let glyph = gid.with_scale_and_position(scale, ab_glyph::point(pen_x, baseline));
        if let Some(outline) = font.outline_glyph(glyph) {
            let bb = outline.px_bounds();
            outline.draw(|gx, gy, cov| {
                let px = bb.min.x as i32 + gx as i32;
                let py = bb.min.y as i32 + gy as i32;
                if px >= x0 as i32 && py >= 0 && (px as u32) < img.width().min(x0 + max_width) && (py as u32) < img.height() {
                    let alpha = (cov * (color[3] as f32 / 255.0)).clamp(0.0, 1.0);
                    let dst = img.get_pixel(px as u32, py as u32).0;
                    let r = (color[0] as f32 * alpha + dst[0] as f32 * (1.0 - alpha)) as u8;
                    let g = (color[1] as f32 * alpha + dst[1] as f32 * (1.0 - alpha)) as u8;
                    let b = (color[2] as f32 * alpha + dst[2] as f32 * (1.0 - alpha)) as u8;
                    let a = (alpha * 255.0 + dst[3] as f32 * (1.0 - alpha)).round() as u8;
                    img.put_pixel(px as u32, py as u32, Rgba([r, g, b, a]));
                }
            });
        }
        pen_x += scaled.h_advance(gid);
    }
}

/// Stamps a `.dds` + optional `.dds.header`, preserving the format of each.
pub fn stamp_icon_dds_and_header(
    orig_dds: &[u8],
    orig_hdr: Option<&[u8]>,
    spec: &ProceduralStampSpec,
    font_bytes: Option<&[u8]>,
) -> Result<(Vec<u8>, Option<Vec<u8>>), String> {
    stamp_icon_with_art(orig_dds, orig_hdr, spec, font_bytes, None)
}

/// A selected bundled PNG replaces only the artwork. Keep the source DDS
/// layout, compression, mip chain and streaming companion.
pub fn stamp_icon_with_art(
    orig_dds: &[u8],
    orig_hdr: Option<&[u8]>,
    spec: &ProceduralStampSpec,
    font_bytes: Option<&[u8]>,
    artwork: Option<&[u8]>,
) -> Result<(Vec<u8>, Option<Vec<u8>>), String> {
    let (info, companion) = dds::checked_layout(orig_dds, orig_hdr).map_err(|e| e.to_string())?;
    let (w, h) = (info.width, info.height);
    if !spec.top_label.is_empty() || !spec.bottom_left_badge.is_empty() {
        let font = font_bytes.and_then(|b| FontRef::try_from_slice(b).ok())
            .ok_or("Icon label font unavailable")?;
        if spec.top_label.chars().chain(spec.bottom_left_badge.chars()).any(|c| font.glyph_id(c).0 == 0) {
            return Err("Icon label glyph unavailable".into());
        }
    }
    // PoE's RGBA8 mip data is already premultiplied. Work directly in that
    // space rather than multiplying the source alpha a second time.
    let base = match info.format {
        DdsPixelFormat::Rgba8UnormDx10 | DdsPixelFormat::Rgba8Legacy | DdsPixelFormat::Bgra8 => {
            let mut pixels = orig_dds[info.header_len..info.header_len + (w * h * 4) as usize].to_vec();
            info.format.swap_red_blue_if_bgra(&mut pixels);
            RgbaImage::from_raw(w, h, pixels).ok_or("Invalid RGBA8 DDS")?
        }
        DdsPixelFormat::Dxt5Bc3 => image::load_from_memory_with_format(orig_dds, image::ImageFormat::Dds)
            .map_err(|_| "Unsupported or truncated DXT5 icon")?
            .into_rgba8(),
    };
    let mut painted;
    let source = if let Some(png) = artwork {
        painted = image::load_from_memory_with_format(png, image::ImageFormat::Png)
            .map_err(|_| "Invalid bundled icon")?.into_rgba8();
        if painted.dimensions() != (108, 108) {
            return Err("Invalid bundled icon size".into());
        }
        for pixel in painted.pixels_mut() {
            let alpha = u16::from(pixel[3]);
            for channel in &mut pixel.0[..3] {
                *channel = ((u16::from(*channel) * alpha + 127) / 255) as u8;
            }
        }
        &painted
    } else {
        &base
    };
    let stamped = render_procedural_icon_stamp(Some(source), w, h, spec, font_bytes);
    let mut new_dds = orig_dds[..info.header_len].to_vec();
    // The 28-byte game prefix and embedded DDS header are both immutable.
    // A BGRA or BC3 main image can have a different RGBA thumbnail format.
    let mut new_hdr = orig_hdr.zip(companion)
        .map(|(raw, tail)| raw[..dds::GAME_PREFIX + tail.header_len].to_vec());
    for level in 0..info.mip_count {
        let resized;
        let im = if level == 0 {
            &stamped
        } else {
            resized = image::imageops::resize(&stamped, (w >> level).max(1), (h >> level).max(1), FilterType::Triangle);
            &resized
        };
        match info.format {
            DdsPixelFormat::Rgba8UnormDx10 | DdsPixelFormat::Rgba8Legacy | DdsPixelFormat::Bgra8 => {
                info.format.append_pixels(&mut new_dds, im.as_raw());
            }
            DdsPixelFormat::Dxt5Bc3 => {
                let mut blocks = encode_dxt5_mip_level(im);
                if level == 0 {
                    // Don't incur another lossy compression pass on untouched artwork.
                    let source = orig_dds.get(info.header_len..info.header_len + blocks.len())
                        .ok_or("Truncated DXT5 icon")?;
                    for (i, block) in blocks.chunks_exact_mut(16).enumerate() {
                        let x = i as u32 % w.div_ceil(4) * 4;
                        let y = i as u32 / w.div_ceil(4) * 4;
                        if (y..(y + 4).min(h)).all(|py| {
                            (x..(x + 4).min(w)).all(|px| im.get_pixel(px, py) == base.get_pixel(px, py))
                        }) {
                            block.copy_from_slice(&source[i * 16..i * 16 + 16]);
                        }
                    }
                }
                new_dds.extend_from_slice(&blocks);
            }
        }
        if let (Some(tail), Some(updated)) = (companion, new_hdr.as_mut()) {
            if level >= info.mip_count - tail.mip_count {
                if tail.format == DdsPixelFormat::Dxt5Bc3 {
                    // checked_layout requires a BC3 main for a BC3 companion.
                    let n = info.mip_len(level);
                    updated.extend_from_slice(&new_dds[new_dds.len() - n..]);
                } else {
                    tail.format.append_pixels(updated, im.as_raw());
                }
            }
        }
    }
    if new_dds.len() != orig_dds.len() {
        return Err(format!(
            "DDS byte length mismatch (expected {}, got {})",
            orig_dds.len(),
            new_dds.len()
        ));
    }

    if new_hdr.as_ref().map(Vec::len) != orig_hdr.map(<[u8]>::len) {
        return Err("DDS companion size mismatch".into());
    }

    Ok((new_dds, new_hdr))
}

// =========================================================================
// 8. Emergency Tools & One-Click Preset Bundles
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PatchPresetBundle {
    StandardFull,
    ZhOnly,
    CnZeroRenameV3,
    Custom,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PatchBundleConfig {
    pub preset: PatchPresetBundle,
    pub apply_zh_translation: bool,
    pub apply_price_labels: bool,
    pub cn_zero_rename_v3: bool,
    pub apply_tablet_isolation: bool,
    pub apply_icon_overhaul: bool,
    pub csd_config: CsdPatchConfig,
    pub qol_config: QolPackConfig,
}

pub fn get_patch_preset_config(preset: PatchPresetBundle) -> PatchBundleConfig {
    match preset {
        PatchPresetBundle::StandardFull => PatchBundleConfig {
            preset,
            apply_zh_translation: true,
            apply_price_labels: true,
            cn_zero_rename_v3: false,
            apply_tablet_isolation: true,
            apply_icon_overhaul: true,
            csd_config: CsdPatchConfig { enable_gear_t1_t3: true, ..Default::default() },
            qol_config: QolPackConfig::default(),
        },
        PatchPresetBundle::ZhOnly => PatchBundleConfig {
            preset,
            apply_zh_translation: true,
            apply_price_labels: false,
            cn_zero_rename_v3: true,
            apply_tablet_isolation: false,
            apply_icon_overhaul: false,
            csd_config: CsdPatchConfig {
                mode: CsdColorMode::ValueOnly,
                palette: "native".into(),
                gear_color_scheme: GearColorScheme::Tier,
                enable_gear_t1_t3: false,
                enable_negative_red_alerts: false,
                enable_foretold_bounty_alerts: false,
                enable_map_hazards: false,
                enable_sanctum_expedition_chest_monster: false,
                enable_reward_alerts: false,
                custom_affix_rules: Vec::new(),
            },
            qol_config: QolPackConfig {
                enable_mappins_campaign_rewards: false,
                enable_vaal_temple_rooms_medallions: false,
                enable_chaos_trial_ultimatum: false,
                enable_high_value_chests: false,
                enable_sekhema_seven_blessings: false,
                enable_endgame_good_maps: false,
                enable_sailing_20_islands: false,
                enable_npc_tags_and_talk: false,
                enable_short_commands_and_extras: false,
            },
        },
        PatchPresetBundle::CnZeroRenameV3 => PatchBundleConfig {
            preset,
            apply_zh_translation: false,
            apply_price_labels: false,
            cn_zero_rename_v3: true,
            apply_tablet_isolation: true,
            apply_icon_overhaul: true,
            csd_config: CsdPatchConfig {
                mode: CsdColorMode::ValueOnly,
                enable_gear_t1_t3: true,
                ..CsdPatchConfig::default()
            },
            qol_config: QolPackConfig::default(),
        },
        PatchPresetBundle::Custom => PatchBundleConfig {
            preset,
            ..get_patch_preset_config(PatchPresetBundle::StandardFull)
        },
    }
}

pub const GLOBAL_INI_NAME: &str = "poe2_production_Config.ini";

/// A user-requested reset is distinct from automatic slot migration. The game
/// expects the code `en`, not the display label `English`.
pub fn reset_game_language_to_english(ini_path: &Path) -> Result<bool, String> {
    update_global_ini_language(ini_path, "en")
}

pub fn migrate_global_ini_language(ini_path: &Path, slot: &str) -> Result<bool, String> {
    let target = match slot {
        "native_zhtw" => "zh-TW",
        "ja_jp" => "ja-JP",
        _ => return Err("未知国际服语言槽位，保留原配置。".into()),
    };
    update_global_ini_language(ini_path, target)
}

fn rewrite_language_text(text: &str, target: &str) -> String {
    let mut language_section = true;
    let mut result = String::with_capacity(text.len());
    for line in text.split_inclusive(['\r', '\n']) {
        let body = line.split([';', '#']).next().unwrap_or("").trim();
        if body.starts_with('[') {
            language_section = body.strip_prefix('[').and_then(|s| s.strip_suffix(']'))
                .is_some_and(|v| v.trim().eq_ignore_ascii_case("language"));
        }
        let change = body.split_once('=').and_then(|(key, value)| {
            if !language_section { return None; }
            let key = key.trim();
            let value = value.trim();
            let raw = value.strip_prefix('"').and_then(|v| v.strip_suffix('"'))
                .or_else(|| value.strip_prefix('\'').and_then(|v| v.strip_suffix('\''))).unwrap_or(value);
            if raw.is_empty() || raw.eq_ignore_ascii_case(target) { return None; }
            let old = raw.to_ascii_lowercase().replace('_', "-");
            let invalid = matches!(old.as_str(), "zh-cn" | "zh-hans" | "zh-hans-cn" | "simplified chinese" | "简体中文");
            let replace = if key.eq_ignore_ascii_case("language") {
                target == "en" || invalid || (target == "ja-JP" && old == "zh-tw")
                    || (target == "zh-TW" && old == "ja-jp")
            } else {
                // Never migrate a user's chat language to the display slot.
                target == "en" && key.eq_ignore_ascii_case("chat_language") && invalid
            };
            if !replace { return None; }
            let value_start = line.find('=')? + 1;
            let start = value_start + line[value_start..].find(raw)?;
            Some((start, start + raw.len()))
        });
        if let Some((start, end)) = change {
            result.push_str(&line[..start]);
            result.push_str(target);
            result.push_str(&line[end..]);
        } else {
            result.push_str(line);
        }
    }
    result
}

fn rewrite_language_bytes(bytes: &[u8], target: &str) -> Result<Vec<u8>, String> {
    const ENCODING_ERROR: &str = "国际服 INI 编码异常，保留原配置。";
    let encoding = match bytes {
        [0xff, 0xfe, ..] => Some((true, 2)),
        [0xfe, 0xff, ..] => Some((false, 2)),
        [_, 0, _, 0, ..] => Some((true, 0)),
        [0, _, 0, _, ..] => Some((false, 0)),
        _ => None,
    };
    if let Some((little, bom)) = encoding {
        if bytes.len() % 2 != 0 { return Err(ENCODING_ERROR.into()); }
        let words: Vec<u16> = bytes[bom..].chunks_exact(2).map(|b| {
            if little { u16::from_le_bytes([b[0], b[1]]) } else { u16::from_be_bytes([b[0], b[1]]) }
        }).collect();
        let text = String::from_utf16(&words).map_err(|_| ENCODING_ERROR)?;
        if text.contains('\0') { return Err(ENCODING_ERROR.into()); }
        let mut result = bytes[..bom].to_vec();
        for word in rewrite_language_text(&text, target).encode_utf16() {
            result.extend(if little { word.to_le_bytes() } else { word.to_be_bytes() });
        }
        return Ok(result);
    }
    let bom = if bytes.starts_with(&[0xef, 0xbb, 0xbf]) { 3 } else { 0 };
    let text = std::str::from_utf8(&bytes[bom..]).map_err(|_| ENCODING_ERROR)?;
    if text.contains('\0') { return Err(ENCODING_ERROR.into()); }
    let mut result = bytes[..bom].to_vec();
    result.extend_from_slice(rewrite_language_text(text, target).as_bytes());
    Ok(result)
}

/// Never truncate a live file. The temporary file is created exclusively next
/// to the INI, flushed, then replaced by one same-volume rename.
fn write_ini_bytes(path: &Path, bytes: &[u8], replace: bool) -> std::io::Result<()> {
    use std::io::Write;
    let temp = if replace {
        path.with_extension(format!("{}.{}.tmp", path.extension().unwrap_or_default().to_string_lossy(), std::process::id()))
    } else {
        path.to_owned()
    };
    let mut file = fs::OpenOptions::new().create_new(true).write(true).open(&temp)?;
    let written = file.write_all(bytes).and_then(|_| file.sync_all());
    drop(file);
    let result = written.and_then(|_| if replace { fs::rename(&temp, path) } else { Ok(()) });
    if result.is_err() { let _ = fs::remove_file(&temp); }
    result
}

fn update_global_ini_language(path: &Path, target: &str) -> Result<bool, String> {
    if !path.file_name().is_some_and(|s| s.eq_ignore_ascii_case(GLOBAL_INI_NAME))
        || !path.is_file() || !is_regular_backup_entry(path)
    {
        return Ok(false);
    }
    let raw = fs::read(path).map_err(|e| format!("读取国际服 INI 失败：{e}"))?;
    let next = rewrite_language_bytes(&raw, target)?;
    if next == raw { return Ok(false); }
    let original = path.with_extension("ini.poe2lab.language.orig.bak");
    let latest = path.with_extension("ini.poe2lab.language.latest.bak");
    for backup in [&original, &latest] {
        if backup.exists() && (!backup.is_file() || !is_regular_backup_entry(backup)) {
            return Err("语言备份路径异常，保留原配置。".into());
        }
    }
    if !original.exists() {
        write_ini_bytes(&original, &raw, false).map_err(|e| format!("备份原始语言配置失败：{e}"))?;
    }
    write_ini_bytes(&latest, &raw, true).map_err(|e| format!("备份当前语言配置失败：{e}"))?;
    if !fs::read(path).is_ok_and(|current| current == raw) {
        return Err("国际服 INI 已被其他程序修改，请关闭游戏后重试。".into());
    }
    write_ini_bytes(path, &next, true).map_err(|e| format!("写入国际服语言配置失败：{e}"))?;
    Ok(true)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PatchBackupEntry {
    pub name: String,
    pub path: String,
    pub size_bytes: u64,
    pub file_count: usize,
}

fn dir_size_and_count(path: &Path) -> (u64, usize) {
    if !is_regular_backup_entry(path) {
        return (0, 0);
    }
    if path.is_file() {
        return (fs::metadata(path).map(|m| m.len()).unwrap_or(0), 1);
    }
    let mut total_size = 0u64;
    let mut total_files = 0usize;
    if let Ok(rd) = fs::read_dir(path) {
        for ent in rd.flatten() {
            let (s, c) = dir_size_and_count(&ent.path());
            total_size += s;
            total_files += c;
        }
    }
    (total_size, total_files)
}

fn is_regular_backup_entry(path: &Path) -> bool {
    let Ok(meta) = fs::symlink_metadata(path) else { return false };
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 { return false; }
    }
    !meta.is_symlink()
}

// orig_index.bin + patch_state.json are the live restore point, not two
// independently deletable "history" entries.
fn historical_backup(root: &Path, name: &str) -> bool {
    if !is_regular_backup_entry(root)
        || !(name.starts_with("bak_") || name.starts_with("backup_"))
        || !name.bytes().all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
    {
        return false;
    }
    let dir = root.join(name);
    is_regular_backup_entry(&dir) && dir.is_dir()
}

pub fn list_patch_backups(backup_root: &Path) -> Vec<PatchBackupEntry> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(backup_root) {
        for ent in rd.flatten() {
            let p = ent.path();
            if !historical_backup(backup_root, &ent.file_name().to_string_lossy()) {
                continue;
            }
            let (sz, cnt) = dir_size_and_count(&p);
            out.push(PatchBackupEntry {
                name: ent.file_name().to_string_lossy().into_owned(),
                path: p.to_string_lossy().into_owned(),
                size_bytes: sz,
                file_count: cnt,
            });
        }
    }
    out.sort_by(|a, b| a.name.cmp(&b.name));
    out
}

pub fn delete_patch_backup(backup_root: &Path, entry_name: &str) -> Result<bool, String> {
    if !historical_backup(backup_root, entry_name) {
        return Err("仅可清理历史备份目录，当前还原所需的文件已受保护。".into());
    }
    let target = backup_root.join(entry_name);
    fs::remove_dir_all(&target).map_err(|e| format!("清理历史备份失败：{e}"))?;
    Ok(true)
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[ignore = "Set POE2LAB_PATCH_SAMPLES to a local collection of loose assets"]
    fn local_asset_roundtrip() {
        let mut roots = vec![PathBuf::from(std::env::var_os("POE2LAB_PATCH_SAMPLES").unwrap())];
        let mut tables = 0;
        let mut descriptions = 0;
        let mut changed = 0;
        let cfg = get_patch_preset_config(PatchPresetBundle::StandardFull).csd_config;
        while let Some(root) = roots.pop() {
            for item in fs::read_dir(root).unwrap() {
                let item = item.unwrap();
                let kind = item.file_type().unwrap();
                let path = item.path();
                if kind.is_dir() {
                    roots.push(path);
                } else if kind.is_file() {
                    let name = item.file_name().to_string_lossy().to_ascii_lowercase();
                    if name.ends_with(".datc64") {
                        let raw = fs::read(path).unwrap();
                        let table = Datc64Table::parse(&raw).unwrap();
                        assert!(table.to_bytes() == raw);
                        tables += 1;
                    } else if name.ends_with(".csd") {
                        let raw = fs::read(path).unwrap();
                        let (out, count) = patch_csd_content(&name, &raw, &cfg);
                        if count > 0 {
                            let (second, hits) = patch_csd_content(&name, &out, &cfg);
                            assert!(hits == 0 && second == out);
                            changed += 1;
                        } else {
                            assert!(out == raw);
                        }
                        descriptions += 1;
                    }
                }
            }
        }
        assert!(descriptions + tables > 0);
        println!("Tables: {tables}, CSD: {descriptions}, modified CSD in memory: {changed}");
    }

    #[test]
    fn invalid_dat_offsets_cannot_reach_the_next_row_or_grow_the_table() {
        let mut table = Datc64Table::build_synthetic(20, 2);
        table.write_string(0, 0, "RareMonsterAlive");
        table.write_string(1, 0, "Other");
        let raw = table.to_bytes();
        assert_eq!(table.read_utf16_at(u64::MAX), None);
        assert_eq!(table.get_u64(0, 13), None);
        assert_eq!(table.get_u64(usize::MAX, usize::MAX), None);
        assert!(!table.set_u64(0, 20, 0));
        assert!(!table.write_string(0, 13, "overlap"));
        assert_eq!(table.to_bytes(), raw);
        let (out, _) = patch_minimap_icons_boost(&raw).unwrap();
        let parsed = Datc64Table::parse(&out).unwrap();
        assert_eq!(parsed.read_string(1, 0).as_deref(), Some("Other"));
        let mut invalid = u32::MAX.to_le_bytes().to_vec();
        invalid.extend_from_slice(&DATC64_MAGIC);
        assert!(Datc64Table::parse(&invalid).is_err());
    }

    #[test]
    fn partial_qol_options_and_reapplication_preserve_existing_content() {
        let cfg: QolPackConfig = serde_json::from_str(r#"{"enable_high_value_chests":false}"#).unwrap();
        assert!(!cfg.enable_high_value_chests);
        assert!(cfg.enable_vaal_temple_rooms_medallions);
        assert_eq!(get_patch_preset_config(PatchPresetBundle::Custom).preset, PatchPresetBundle::Custom);
        let mut table = Datc64Table::build_synthetic(16, 3);
        for row in 0..3 {
            table.write_string(row, 0, "Treasury");
        }
        table.write_string(0, 8, "宝库");
        table.write_string(1, 8, "<rare>{宝库}");
        table.set_u64(2, 8, u64::MAX);
        let (out, report) = apply_qol_datc64_patch("incursion2rooms", &table.to_bytes(), 0, 8, &cfg).unwrap();
        assert_eq!(report.rows_patched, 1);
        let parsed = Datc64Table::parse(&out).unwrap();
        assert_eq!(parsed.read_string(1, 8).as_deref(), Some("<rare>{宝库}"));
        assert_eq!(parsed.get_u64(2, 8), Some(u64::MAX));
        let (again, report) = apply_qol_datc64_patch("incursion2rooms", &out, 0, 8, &cfg).unwrap();
        assert_eq!(report.rows_patched, 0);
        assert_eq!(again, out);
    }

    #[test]
    fn tablet_updates_do_not_replace_external_inheritance() {
        let mut table = Datc64Table::build_synthetic(48, 1);
        table.write_string(0, 0, TABLET_META_SPECS[0].0);
        table.write_string(0, 40, "Metadata/Items/CustomTablet");
        let raw = table.to_bytes();
        assert_eq!(redirect_tablet_inherits_in_baseitems(&raw).unwrap(), (raw.clone(), 0));
        assert_eq!(clean_tablet_inherits_in_baseitems(&raw).unwrap(), (raw, 0));
    }

    #[test]
    fn csd_preserves_typed_placeholders_languages_and_existing_colors() {
        let sample = concat!(
            "\u{feff}description\n",
            "\t1 base_maximum_life\n",
            "\t1\n\t\t# \"{0:+d} Life\"\n",
            "\tlang \"Simplified Chinese\"\n",
            "\t1\n\t\t# \"{0:+d} 最大生命\"\n",
            "\tlang \"Traditional Chinese\"\n",
            "\t1\n\t\t# \"<rare>{{{0:+d} 最大生命}}\"",
        );
        let cfg = CsdPatchConfig { mode: CsdColorMode::ValueOnly, enable_gear_t1_t3: true, ..Default::default() };
        let (out, count) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), &cfg);
        assert_eq!(count, 3);
        let text = std::str::from_utf8(&out).unwrap();
        assert!(text.starts_with("\u{feff}description\n"));
        assert!(text.contains("\n\t1\n\t\t# \"{0:+d} Life\"\n"));
        assert!(text.contains("\n\t4\n\t\t200|# \"<nemesismod>{{{0:+d}}} 最大生命\""));
        assert!(text.contains("\n\t\t#|99 \"{0:+d} 最大生命\""));
        assert!(text.ends_with("\n\t1\n\t\t# \"<rare>{{{0:+d} 最大生命}}\""));
        assert_eq!(patch_csd_content("stat_descriptions.csd", &out, &cfg), (out, 0));
        for value in ["{}", "{:+d}", "{0:d}", "{1}", "{2:+d}"] {
            assert_eq!(colorize_placeholder_only(value, "rare"), wrap_csd_color("rare", value));
        }
    }

    #[test]
    fn gear_badges_and_whole_lines_share_the_palette_and_preserve_glossary_links() {
        let sample = concat!(
            "description\n 1 base_item_found_rarity_+%\n",
            " 1\n 1|# \"{0}% increased [ItemRarity|Rarity of Items] found\"\n",
            " lang \"Simplified Chinese\"\n 1\n 1|# \"[ItemRarity|物品稀有度]提高 {0}%\"\n",
            " lang \"Traditional Chinese\"\n 1\n 15|19 \"[ItemRarity|物品稀有度]提高 {0}%\"\n",
            "description\n 1 base_movement_velocity_+%\n 1\n 25|29 \"移动速度提高 {0:+d}%\"\n",
        );
        for (palette, mid, low) in [
            ("native", CLR_T1_PURPLE, CLR_T2_CYAN),
            ("aurora", "rgb(88,191,255)", "rgb(188,164,255)"),
            ("sunset", "rgb(255,144,112)", "rgb(231,170,255)"),
            ("contrast", "rgb(80,220,255)", "rgb(245,245,245)"),
        ] {
            let mut cfg = get_patch_preset_config(PatchPresetBundle::StandardFull).csd_config;
            cfg.palette = palette.into();
            let patch = |raw: &[u8]| patch_csd_content("stat_descriptions.csd", raw, &cfg);
            let (out, n) = patch(sample.as_bytes());
            assert_eq!(n, 5, "{palette}");
            let text = std::str::from_utf8(&out).unwrap();
            assert!(text.contains(" 1|# \"{0}% increased [ItemRarity|Rarity of Items] found\""));
            assert!(text.contains(" 1|10 \"[ItemRarity|物品稀有度]提高 {0}%\""));
            assert_eq!(text.matches(&format!(
                "<{mid}>{{{{[高稀有]}}}} [ItemRarity|物品稀有度]提高 <{mid}>{{{{{{0}}}}}}%"
            )).count(), 2, "{text}");
            assert!(text.contains(&format!(
                "<{low}>{{{{[良移速]}}}} 移动速度提高 <{low}>{{{{{{0:+d}}}}}}%"
            )));
            assert!(!text.contains("[T1") && !text.contains("工艺"));
            assert_eq!(patch(&out), (out, 0));
        }
    }

    #[test]
    fn shared_monster_stats_do_not_get_equipment_badges() {
        let cfg = get_patch_preset_config(PatchPresetBundle::StandardFull).csd_config;
        let sample = b"description\n 1 base_movement_velocity_+%\n 1\n 1|# \"Movement Speed {0}%\"\n";
        for file in ["expedition_relic_stat_descriptions.csd", "monster_stat_descriptions.csd", "map_stat_descriptions.csd"] {
            assert_eq!(patch_csd_content(file, sample, &cfg), (sample.to_vec(), 0));
        }
        let (_, count) = patch_csd_content("Data/StatDescriptions/Stat_Descriptions.csd", sample, &cfg);
        assert_eq!(count, 3);
    }

    #[test]
    fn legacy_lab_rolls_migrate_without_stripping_imported_markup_or_other_stats() {
        let sample = concat!(
            "description\n 1 base_fire_damage_resistance_%\n 3\n",
            " 41|# \"<nemesismod>{{[T1火抗] [Resistances|火焰抗性] {0:+d}%}}\"\n",
            " 36|40 \"<rare>{{[T2火抗] 已有样式 {0:+d}%}}\"\n",
            " #|35 \"[Resistances|火焰抗性] {0:+d}%\"\n",
            "description\n 2 base_maximum_life unrelated\n 1\n # # \"{0} 和 {1}\"\n",
            "description\n 2 local_minimum_added_fire_damage local_maximum_added_cold_damage\n",
            " 1\n # # \"{0} - {1}\"\n",
        );
        let cfg = get_patch_preset_config(PatchPresetBundle::StandardFull).csd_config;
        let (out, n) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), &cfg);
        let text = std::str::from_utf8(&out).unwrap();
        assert_eq!(n, 2);
        assert!(text.contains("41|# \"<nemesismod>{{[高火抗]}} [Resistances|火焰抗性] <nemesismod>{{{0:+d}}}%\""));
        assert!(text.contains("36|40 \"<rare>{{[T2火抗] 已有样式 {0:+d}%}}\""));
        assert!(text.contains("31|35 \"<divination>{{[良火抗]}} [Resistances|火焰抗性] <divination>{{{0:+d}}}%\""));
        assert!(text.contains(" # # \"{0} 和 {1}\"") && text.contains(" # # \"{0} - {1}\""));
        assert_eq!(patch_csd_content("stat_descriptions.csd", &out, &cfg), (out, 0));
    }

    #[test]
    fn workshop_life_keyword_matches_wegame_and_keeps_rolls_below_custom_cutoff() {
        let sample = "description\n 1 base_maximum_life\n 1\n # \"{0:+d} 生命上限\"\n";
        let cfg: CsdPatchConfig = serde_json::from_str(r##"{
            "enable_gear_t1_t3": true,
            "custom_affix_rules":[{"keyword":"最大生命","color_hex":"#123456","min_val":155}]
        }"##).unwrap();
        let (out, edits) = patch_csd_with_edits("stat_descriptions.csd", sample.as_bytes(), &cfg);
        assert_eq!(edits[&1].custom_lines, 1);
        assert_eq!(edits[&1].gear_stat.as_deref(), Some("base_maximum_life"));
        let text = std::str::from_utf8(&out).unwrap();
        assert!(text.contains("155|# \"<rgb(18,52,86)>{{{0:+d}}} 生命上限\""));
        assert!(text.contains("140|154 \"<archnemesismodchaospurple>{{[高生命]}} <archnemesismodchaospurple>{{{0:+d}}} 生命上限\""));
        assert!(text.contains("#|99 \"{0:+d} 生命上限\""));
        assert_eq!(patch_csd_content("stat_descriptions.csd", &out, &cfg), (out, 0));
    }

    #[test]
    fn alt_colours_distinguish_sources_and_preserve_existing_markup_and_placeholders() {
        let headers = [
            ("Prefix", "前缀 {0}", "rgb(139,196,255)"),
            ("Suffix", "后缀 {0}", "rgb(135,230,162)"),
            ("CraftedPrefix", "{0}", "rgb(143,233,255)"),
            ("CraftedSuffix", "{0}", "rgb(143,233,255)"),
            ("Crafted", "已工艺 {0}", "rgb(143,233,255)"),
            ("Fractured", "已破裂 {0}", "rgb(255,208,104)"),
            ("Desecrated", "已亵渎 {0}", "rgb(219,161,255)"),
            ("CorruptedImplicit", "腐化附魔", "rgb(255,131,136)"),
            ("Rune", "符文", "rgb(85,222,207)"),
            ("Augment", "增幅器", "rgb(85,222,207)"),
            ("Tier", " (阶层：{0})", ""),
            ("TierLevel", " (阶级: {0}, 等级: {1})", ""),
            ("Rank", " (Rank: {0})", ""),
            ("RankLevel", " (Rank: {0}, Level: {1})", ""),
            ("Implicit", "固定词缀", ""),
            ("EnchantmentImplicit", "附魔", ""),
            ("Suffix", " <rare>{后缀 {0}}", ""),
            ("Prefix", "前缀 <rare>{{0}}", ""),
        ];
        let mut tbl = Datc64Table::build_synthetic(16, headers.len());
        for (i, (key, value, _)) in headers.iter().enumerate() {
            tbl.write_string(i, 0, &format!("ModDescriptionLine{key}"));
            tbl.write_string(i, 8, value);
        }
        let (bytes, count) = patch_client_strings_alt_colors(&tbl.to_bytes()).unwrap();
        assert_eq!(count, 10);
        let result = Datc64Table::parse(&bytes).unwrap();
        for (i, (key, value, color)) in headers.into_iter().enumerate() {
            let expected = match key {
                "CraftedPrefix" => "工艺前缀 {0}",
                "CraftedSuffix" => "工艺后缀 {0}",
                _ => value,
            };
            let wraps_child = matches!(
                key,
                "Fractured" | "Desecrated" | "Crafted" | "CraftedPrefix" | "CraftedSuffix"
            );
            let target = if color.is_empty() {
                expected.to_owned()
            } else if wraps_child {
                let label = expected.strip_suffix(" {0}").unwrap();
                format!("<{color}>{{{{{label}}}}} {{0}}")
            } else if value.contains("{0}") {
                format!("<{color}>{{{{{expected}}}}}")
            } else {
                format!("<{color}>{{{expected}}}")
            };
            assert_eq!(result.read_string(i, 8).unwrap(), target, "{key}");
        }
        assert_eq!(patch_client_strings_alt_colors(&bytes).unwrap(), (bytes, 0));
    }

    #[test]
    fn no_gear_origin_from_overlap_and_remnant_risk_precedes_reward() {
        let cfg = CsdPatchConfig::default();
        let sample = "description\n 1 base_item_found_rarity_+%\n lang \"Simplified Chinese\"\n 1\n 15|19 \"物品稀有度提高 {0}%\"\n";
        let (out, count) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), &cfg);
        assert_eq!(count, 0);
        assert_eq!(out, sample.as_bytes());
        for (key, _) in crate::expedition_advisor::SPECIAL_REMNANTS {
            let name = "expedition_relic_special_stat_descriptions.csd";
            let text = format!("description\n 1 {key}\n lang \"Simplified Chinese\"\n 1\n # \"特殊效果\"\n");
            let (out, count) = patch_csd_content(name, text.as_bytes(), &cfg);
            assert_eq!(count, 1, "{key}");
            assert!(decode_utf16le_or_utf8(&out).contains("★特殊"));
            let both = text.replace(&format!("1 {key}"), &format!("2 {key} physical_immunity"));
            let (out, _) = patch_csd_content(name, both.as_bytes(), &cfg);
            assert!(decode_utf16le_or_utf8(&out).contains("免疫物理"));
        }
    }

    #[test]
    fn real_medians_keep_one_sided_quotes_and_low_sample_marker() {
        let csd = "description\n 1 map_quantity\n lang \"Simplified Chinese\"\n 1\n # \"物品数量提高 {0}%\"\n";
        let th = PriceColorThresholds { plain_text: true, divine_exalted: 100., ..Default::default() };
        for (magic, rare, low_sample, label) in [
            (Some(120.), Some(250.), true, "约1.2D~2.5D*"),
            (Some(35.), None, true, "约魔35E*"),
            (None, Some(80.), false, "约稀80E"),
            (Some(80.), Some(35.), false, "约80E~35E"),
        ] {
            let map = HashMap::from([("map_quantity".into(), TabletLabel::Range { magic, rare, low_sample })]);
            let (patched, count) = inject_tablet_prices_into_csd(csd, &map, &th);
            assert_eq!(count, 1);
            assert!(patched.contains(&format!("物品数量提高 {{0}}% {label}\"")), "{patched}");
            assert_eq!(inject_tablet_prices_into_csd(&patched, &map, &th).0, patched);
        }
    }

    #[test]
    fn tablet_repricing_replaces_only_our_complete_suffix() {
        let text = "description\n 1 map_quantity\n lang \"Traditional Chinese\"\n 1\n # \"<rare>{{{0}}} 物品數量\"\n";
        let mut quotes = HashMap::from([("map_quantity".into(), TabletLabel::Priority(0))]);
        let mut th = PriceColorThresholds::default();
        let first = inject_tablet_prices_into_csd(text, &quotes, &th).0;
        assert!(first.contains("T0·收益"));
        assert_eq!(inject_tablet_prices_into_csd(&first, &quotes, &th).0, first);
        th.plain_text = true;
        quotes.insert("map_quantity".into(), TabletLabel::Range {
            magic: Some(35.), rare: None, low_sample: true,
        });
        let next = inject_tablet_prices_into_csd(&first, &quotes, &th).0;
        assert!(next.contains("\"<rare>{{{0}}} 物品數量 约魔35E*\""));
        assert!(!next.contains("收益"));
        assert_eq!(without_tablet_label("数量 +{0}% 约3.0D T1·收益"), "数量 +{0}%");
        for original in ["原文 30E", "数量 <rare>{{约3.0D}", "价格 约3.0D 之后", "原文 <rare>{{T1}}"] {
            assert_eq!(without_tablet_label(original), original);
        }
    }

    #[test]
    #[ignore = "POE2LAB_RESOURCE_COPIES: directory with price-icons-check/ and font-regression/"]
    fn dual_realm_rumours_and_crafted_headers_from_offline_copies() {
        let root = std::path::PathBuf::from(std::env::var_os("POE2LAB_RESOURCE_COPIES").unwrap());
        let localized = root.join("font-regression/stable-84/data/balance/traditional chinese");
        let world = fs::read(localized.join("worldareas.datc64")).unwrap();
        let areas = Datc64Table::parse(&world).unwrap();
        for (realm, lang) in [("cn", "simplified chinese"), ("global", "traditional chinese")] {
            let maps = fs::read(root.join(format!("price-icons-check/{realm}/data/balance/{lang}/endgamemaps.datc64"))).unwrap();
            for style in ["compact", "rating", "detail"] {
                let (out, n) = patch_ocean_with_style(&maps, &world, style).unwrap();
                assert_eq!(n, 20, "{realm} {style}");
                let rows = Datc64Table::parse(&out).unwrap();
                let mut hits = std::collections::HashSet::new();
                for r in 0..rows.row_count {
                    let Some(id) = rows.get_u64(r, 0).filter(|id| *id < areas.row_count as u64)
                        .and_then(|idx| areas.read_string(idx as usize, 0)) else { continue };
                    if let Some((_, _, place, _, _)) = SAILING_ISLANDS.iter().find(|x| x.0 == id) {
                        let text = rows.read_string(r, 227).unwrap();
                        assert!(text.contains(place) && !text.contains("<size:"), "{id}: {text}");
                        hits.insert(id);
                    }
                }
                assert_eq!(hits.len(), 20);
                let (twice, extra) = patch_ocean_with_style(&out, &world, style).unwrap();
                assert!(extra == 0 && twice == out);
                println!("{realm} {style}: 20/20, repeat changes {extra}");
            }
        }
        let input = fs::read(localized.join("clientstrings.datc64")).unwrap();
        let original = Datc64Table::parse(&input).unwrap();
        let (out, n) = patch_client_strings_alt_colors(&input).unwrap();
        let tbl = Datc64Table::parse(&out).unwrap();
        for key in ["Tier", "TierLevel", "Rank", "RankLevel"] {
            let k = format!("ModDescriptionLine{key}");
            let r = (0..tbl.row_count).find(|r| tbl.read_string(*r, 0).as_deref() == Some(&k)).unwrap();
            assert_eq!(tbl.read_string(r, 8), original.read_string(r, 8), "{k}");
        }
        for (key, label) in [("Crafted", "工艺"), ("CraftedPrefix", "工艺前缀"), ("CraftedSuffix", "工艺后缀")] {
            let k = format!("ModDescriptionLine{key}");
            let r = (0..tbl.row_count).find(|r| tbl.read_string(*r, 0).as_deref() == Some(&k)).unwrap();
            let text = tbl.read_string(r, 8).unwrap();
            assert!(text.contains(label) && text.contains("rgb(143,233,255)") && text.matches("{0}").count() == 1, "{k}: {text}");
        }
        let (twice, extra) = patch_client_strings_alt_colors(&out).unwrap();
        assert!(extra == 0 && twice == out);
        println!("Alt headers changed {n}, repeat changes {extra}");
    }

    #[test]
    fn csd_custom_thresholds_split_only_the_matched_interval_and_keep_selectors() {
        let sample = concat!(
            "description\n\t2 custom_stat other\n\t2\n",
            "\t\t1|49 0 \"{0:+d} 增益\" divide_by_one_hundred 1\n",
            "\t\t50|# 0 \"{0:+d} 增益\" divide_by_one_hundred 1\n",
        );
        let cfg: CsdPatchConfig = serde_json::from_str(
            r#"{"custom_affix_rules":[{"stat_id":"custom_stat","min_val":0.75,"badge":"好\"}\n"}]}"#,
        ).unwrap();
        let raw: Vec<u8> = sample.encode_utf16().flat_map(u16::to_le_bytes).collect();
        let (out, count) = patch_csd_content("stat_descriptions.csd", &raw, &cfg);
        assert_eq!(count, 1);
        assert!(!out.starts_with(&[0xff, 0xfe]));
        let text = decode_utf16le_or_utf8(&out);
        assert!(text.contains("\n\t3\n\t\t1|49 0 \"{0:+d} 增益\""));
        assert!(text.contains("75|# 0 \"<rgb(255,200,0)>{{好}}<rgb(255,200,0)>{{{0:+d}}} 增益\" divide_by_one_hundred 1"));
        assert!(text.contains("50|74 0 \"{0:+d} 增益\" divide_by_one_hundred 1"));
        assert_eq!(patch_csd_content("stat_descriptions.csd", &out, &cfg), (out, 0));
    }

    #[test]
    fn custom_keywords_match_visible_lines_and_preserve_gear_intervals() {
        let sample = concat!(
            "description\n 1 base_fire_damage_resistance_%\n 2\n",
            " 1|# \"{0:+d}%[Resistances|火焰抗性]\"\n",
            " #|-1 \"其他 {0}%\" negate 1\n",
            "description\n 1 base_maximum_life\n 1\n 125|151 \"{0:+d}最大生命\"\n",
        );
        let cfg: CsdPatchConfig = serde_json::from_str(r##"{
            "palette": "aurora", "enable_gear_t1_t3": true, "enable_negative_red_alerts": false,
            "custom_affix_rules": [{"keyword":"[戒指] +(35—40)% 火焰抗性", "badge":"★高价值·",
                                    "color_hex":"#123456", "min_val":38}]
        }"##).unwrap();
        let (out, hits) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), &cfg);
        let text = decode_utf16le_or_utf8(&out);
        assert_eq!(hits, 5);
        assert!(text.contains("38|# \"<rgb(18,52,86)>{{★高价值·}}<rgb(18,52,86)>{{{0:+d}}}%[Resistances|火焰抗性]\""));
        assert!(text.contains("36|37 \"<rgb(88,191,255)>{{[优火抗]}}"));
        assert!(text.contains("31|35 \"<rgb(188,164,255)>{{[良火抗]}}"));
        assert!(text.contains("1|30 \"{0:+d}%[Resistances|火焰抗性]\""));
        assert!(text.contains("140|151 \"<rgb(88,191,255)>"));
        assert!(text.contains("125|139 \"<rgb(188,164,255)>"));
        assert_eq!(patch_csd_content("stat_descriptions.csd", &out, &cfg), (out, 0));
    }

    #[test]
    fn map_danger_trial_and_rewards_are_independent_in_common_csd() {
        let sample = concat!(
            "description\n 1 map_player_no_regeneration\n 1\n # \"禁止回复\"\n",
            "description\n 1 map_ritual_omen_chance_+%\n 1\n 1|# \"预兆 {0}\"\n",
            "description\n 1 sanctum_cannot_restore_honour\n 1\n # \"荣誉\"\n",
            "description\n 1 map_additional_player_maximum_resistances_%\n 2\n",
            " #|-1 \"最大抗性 {0}%\" negate 1\n 1|# \"最大抗性 {0}%\"\n",
        );
        let mut cfg = CsdPatchConfig { palette: "contrast".into(), enable_negative_red_alerts: false,
            enable_sanctum_expedition_chest_monster: false, enable_reward_alerts: false, ..Default::default() };
        let patch = |cfg: &CsdPatchConfig| {
            let (out, hits) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), cfg);
            (decode_utf16le_or_utf8(&out), hits)
        };
        let (text, hits) = patch(&cfg);
        assert_eq!(hits, 2);
        assert!(text.contains("<rgb(255,91,154)>{{☠禁回复·") && text.contains("☠减最大抗·"));
        cfg.enable_map_hazards = false;
        cfg.enable_reward_alerts = true;
        let (text, hits) = patch(&cfg);
        assert_eq!(hits, 1);
        assert!(text.contains("★祭祀·"));
        cfg.enable_reward_alerts = false;
        cfg.enable_sanctum_expedition_chest_monster = true;
        let (text, hits) = patch(&cfg);
        assert_eq!(hits, 1);
        assert!(text.contains("☠荣誉·"));
    }

    #[test]
    fn prices_and_badges_share_filters_and_clear_stale_amounts() {
        let th = compute_price_color_thresholds(&[], 8.0, 4.0, None);
        let cfg = PriceCurrencyConfig {
            label_c: "混".into(), c_min_c: 1.0, marker: "star".into(), ..Default::default()
        };
        let original = "◆[L1] 试样 \r\n";
        let mut name = original.to_owned();
        for (ex, label) in [(102.0, "12.75D"), (5.0, "2.5混"), (1.5, "1.5E"), (0.001, "<0.01E")] {
            assert_eq!(base_price_label(ex, &th, &cfg, true).as_deref(), Some(label));
            name = format_item_price_name_v2(&name, None, ex, &th, &cfg, true, false);
            assert!(name.contains(label));
            assert_eq!(strip_price_tags_surgically(&name), original);
            assert_eq!(format_item_price_name_v2(&name, None, ex, &th, &cfg, true, false), name);
        }
        for ex in [0.0, -1.0, f64::NAN, 2.0] {
            assert_eq!(base_price_label(ex, &th, &cfg, true), None);
            assert_eq!(format_item_price_name_v2(&name, None, ex, &th, &cfg, true, false), original);
            assert_eq!(format_item_price_name_v2(&name, None, ex, &th, &cfg, true, true), name);
        }
        let cfg = PriceCurrencyConfig { min_exalted: 5.0, ..cfg };
        assert_eq!(base_price_label(4.99, &th, &cfg, false), None);
        assert_eq!(format_item_price_name_v2(&name, None, 4.99, &th, &cfg, false, false), original);
        assert_eq!(base_price_label(5.0, &th, &cfg, false).as_deref(), Some("2.5混"));
    }

    #[test]
    fn words_reprice_is_idempotent_and_preserves_keys_on_hide() {
        let th = compute_price_color_thresholds(&[], 8.0, 4.0, None);
        let cfg = PriceCurrencyConfig { enable_e: false, style: "prefix".into(), ..Default::default() };
        let mut loc = Datc64Table::build_synthetic(56, 2);
        loc.fixed_rows[..4].copy_from_slice(&6u32.to_le_bytes());
        loc.write_string(0, 4, "InternalId");
        loc.write_string(0, 48, "◆试样\r\n");
        loc.write_string(1, 48, "普通词=2D");
        let mut en = Datc64Table::build_synthetic(56, 2);
        en.fixed_rows[..4].copy_from_slice(&6u32.to_le_bytes());
        en.write_string(0, 4, "English Key");
        en.write_string(0, 48, " ");
        let en = en.to_bytes();
        let run = |raw: &[u8], price: Option<f64>, zero_rename| {
            let mut map = HashMap::new();
            if let Some(ex) = price { map.insert("english key".into(), ex); }
            patch_words_datc64(raw, Some(&en), &map, &th, &cfg, true, zero_rename).unwrap()
        };
        let (initial, n) = run(&loc.to_bytes(), Some(102.0), false);
        assert_eq!(n, 1);
        assert_eq!(run(&initial, Some(102.0), false), (initial.clone(), 0));
        let (updated, n) = run(&initial, Some(5.0), false);
        assert_eq!(n, 1);
        let name = Datc64Table::parse(&updated).unwrap().read_string(0, 48).unwrap();
        assert!(name.contains("2.5C") && !name.contains("12.75D"));
        assert_eq!(run(&updated, None, true), (updated.clone(), 0));
        for hidden in [None, Some(0.0), Some(2.0)] {
            let (unpriced, n) = run(&updated, hidden, false);
            assert_eq!(n, 1);
            let tbl = Datc64Table::parse(&unpriced).unwrap();
            assert_eq!(tbl.read_string(0, 4).as_deref(), Some("InternalId"));
            assert_eq!(tbl.read_string(0, 48).as_deref(), Some("◆试样\r\n"));
            assert_eq!(tbl.read_string(1, 48).as_deref(), Some("普通词=2D"));
            assert_eq!(run(&unpriced, hidden, false), (unpriced.clone(), 0));
        }
    }

    #[test]
    fn labels_refresh_across_markers_styles_and_early_season_rates() {
        let th = compute_price_color_thresholds(&[], 8.0, 4.0, None);
        let original = "◆测试★\n";
        let mut current = original.to_string();
        for (style, marker, expected) in [
            ("prefix", "tier", "◆2D"), ("suffix", "star", "★2D"),
            ("markup", "diamond", "◆2D"), ("equals_suffix", "", "2D"),
        ] {
            let cfg = PriceCurrencyConfig { style: style.into(), marker: marker.into(), ..Default::default() };
            current = format_item_price_name_v2(&current, None, 16.0, &th, &cfg, false, false);
            assert!(current.contains(expected));
            assert_eq!(strip_price_tags_surgically(&current), original);
        }
        let cfg = PriceCurrencyConfig { enable_e: false, ..Default::default() };
        assert_eq!(format_item_price_name_v2("甲", None, 2.0, &th, &cfg, true, false), "甲");
        assert!(format_item_price_name_v2("甲", None, 2.6, &th, &cfg, true, false).contains("1.3C"));
        assert!(format_item_price_name_v2("甲", None, 5.0, &th, &cfg, true, false).contains("2.5C"));
        assert!(format_item_price_name_v2("甲", None, 102.0, &th, &cfg, true, false).contains("12.75D"));
        assert_eq!(format_item_price_name_v2("甲", None, 16.0, &th, &cfg, false, true), "甲");
        let bad = compute_price_color_thresholds(&[], 0.0, 4.0, None);
        assert_eq!(format_item_price_name_v2("甲", None, 16.0, &bad, &cfg, false, false), "甲");
    }

    #[test]
    fn five_tier_price_engine_and_surgical_stripper_and_zero_rename_mode() {
        let th = compute_price_color_thresholds(&[5.0, 20.0, 180.0, 900.0, 3600.0], 180.0, 60.0, None);
        let top = style_price_text("20D", PriceTier::TopDivine, &th, false);
        assert_eq!(top, "<fire>{<gradient:rare>{20D}}");

        // Custom HEX truecolor
        let mut pal = BTreeMap::new();
        pal.insert("divine".into(), "#FFD700".into());
        let th_hex = compute_price_color_thresholds(&[], 180.0, 60.0, Some(&pal));
        assert_eq!(
            style_price_text("2.5D", PriceTier::Divine, &th_hex, false),
            "<rgb(255,215,0)>{2.5D}"
        );

        // Compact `[价|名]` & hide 1C & CN Zero-Rename V3
        let link = format_item_price_name("猎首", 3600.0, &th, true, true, false);
        assert!(link.starts_with('[') && link.ends_with("|猎首]"));
        assert_eq!(format_item_price_name("混沌石", 3.0, &th, true, true, false), "混沌石");
        assert_eq!(format_item_price_name("神圣石", 180.0, &th, true, false, true), "神圣石");

        // Surgical tag stripper preserves `[L1]` and `◆`!
        let stripped = strip_price_tags_surgically("[<rare>{2.5D}|◆[L1] 液化恐惧]\n");
        assert_eq!(stripped, "◆[L1] 液化恐惧\n");
    }

    #[test]
    fn datc64_qol_9_pack_and_tablet_isolation_roundtrip() {
        // Test 8-tablet InheritsFrom (+40) isolation
        let mut base = Datc64Table::build_synthetic(48, 2);
        base.write_string(0, 0, "Metadata/Items/TowerAugment/BreachAugment");
        base.write_string(0, 40, ORIGINAL_TABLET_INHERITS);
        base.write_string(1, 0, "Metadata/Items/Currency/DivineOrb");
        base.write_string(1, 40, "Metadata/Items/Currency/AbstractCurrency");
        let raw = base.to_bytes();

        let (redirected, cnt) = redirect_tablet_inherits_in_baseitems(&raw).unwrap();
        assert_eq!(cnt, 1);
        let t2 = Datc64Table::parse(&redirected).unwrap();
        assert_eq!(
            t2.read_string(0, 40).as_deref(),
            Some("Metadata/Items/TowerAugments/PoE2Lab/breach")
        );
        let (cleaned, c_cnt) = clean_tablet_inherits_in_baseitems(&redirected).unwrap();
        assert_eq!(c_cnt, 1);
        let t3 = Datc64Table::parse(&cleaned).unwrap();
        assert_eq!(t3.read_string(0, 40).as_deref(), Some(ORIGINAL_TABLET_INHERITS));

        // Test QOL 9-pack on sailing islands (`endgamemaps`)
        let mut em = Datc64Table::build_synthetic(16, 2);
        em.write_string(0, 0, "ExpeditionLogBook_Heath");
        em.write_string(0, 8, "Moor of Fallen Skies");
        em.write_string(1, 0, "ExpeditionSubArea_OlrothBoss");
        em.write_string(1, 8, "Obscure Island");
        let (patched_em, res) = apply_qol_datc64_patch(
            "endgamemaps",
            &em.to_bytes(),
            0,
            8,
            &QolPackConfig::default(),
        )
        .unwrap();
        assert_eq!(res.rows_patched, 2);
        let parsed_em = Datc64Table::parse(&patched_em).unwrap();
        let s0 = parsed_em.read_string(0, 8).unwrap();
        assert!(!s0.contains("<size:") && s0.contains("S级"));
        assert_eq!(sailing_islands_catalog().len(), 20);
        assert_eq!(short_slash_commands().len(), 12);
    }

    #[test]
    fn csd_value_only_negative_and_foretold_bounty_and_caution_rgb() {
        let sample_csd = "description\r\n\t1 map_monsters_damage_+%\r\n\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t# \"怪物伤害提高 {0}%\"\r\ndescription\r\n\t1 foretold_bounty_divine_orb\r\n\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t# \"预言悬赏：神圣石\"\r\ndescription\r\n\t1 player_max_res\r\n\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t#|-1 \"最大抗性 {0}%\"\r\n";
        let raw_u16 = encode_utf16le_bom_crlf(sample_csd);
        let cfg = CsdPatchConfig {
            mode: CsdColorMode::ValueOnly,
            ..CsdPatchConfig::default()
        };
        let (out, cnt) = patch_csd_content("map_stat_descriptions.csd", &raw_u16, &cfg);
        assert_eq!(cnt, 3);
        let txt = decode_utf16le_or_utf8(&out);
        assert!(txt.contains("<rgb(254,153,0)>{{{0}}}"));
        assert!(!txt.contains("⚠")); // Value-only mode adds ZERO words!
        assert!(txt.contains("<questitem>{{预言悬赏：神圣石}}"));
        assert!(txt.contains("<brequelwarning>{{{0}}}"));
    }

    #[test]
    fn icon_108_renders_prices_in_either_slot_without_crossing_tier() {
        let font = fs::read(Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../src-tauri/resources/fonts/ChillRoundM.ttf")).unwrap();
        let base = RgbaImage::from_pixel(108, 108, Rgba([20, 20, 30, 255]));
        for (top, badge) in [("12.75D", "16"), ("T16", "12.75D")] {
            let spec = ProceduralStampSpec {
                kind: ProceduralStampKind::Waystone, waystone_tier: Some(16),
                top_label: top.into(), bottom_left_badge: badge.into(),
                accent_rgb: [255, 215, 0], bg_rgb: [40, 12, 16],
            };
            let img = render_procedural_icon_stamp(Some(&base), 108, 108, &spec, Some(&font));
            let mut top_ink = 0;
            let mut badge_ink = 0;
            for (x, y, pixel) in img.enumerate_pixels() {
                if (2..32).contains(&y) && (2..106).contains(&x) {
                    if pixel[0] > 100 && (38..70).contains(&x) { top_ink += 1; }
                } else if (76..106).contains(&y) && (2..WAYSTONE_SAFE_MAX_X1[15]).contains(&x) {
                    if pixel[0] > 100 && (85..98).contains(&y) { badge_ink += 1; }
                } else {
                    assert_eq!(pixel, base.get_pixel(x, y));
                }
            }
            assert!(top_ink > 15 && badge_ink > 15, "{top}/{badge}: {top_ink}/{badge_ink}");
        }
    }

    #[test]
    fn procedural_dds_and_header_stamper_matches_exact_bytes() {
        let mut img = RgbaImage::from_pixel(108, 108, Rgba([20, 20, 30, 255]));
        img.put_pixel(54, 54, Rgba([210, 170, 90, 132]));
        let (orig_dds, mips) = encode_rgba8_dds(&img, 7);
        assert_eq!(orig_dds.len(), 62_244); // Exact PoE2 108x108 RGBA8 7-mip byte size!

        // Build matching 156-byte + 5-tail-mip `.dds.header` (mips 2..6 = 27x27..1x1)
        let mut orig_hdr = vec![0u8; 28];
        orig_hdr.extend_from_slice(&orig_dds[..128]);
        orig_hdr[40..44].copy_from_slice(&27u32.to_le_bytes());
        orig_hdr[44..48].copy_from_slice(&27u32.to_le_bytes());
        orig_hdr[48..52].copy_from_slice(&108u32.to_le_bytes());
        orig_hdr[56..60].copy_from_slice(&5u32.to_le_bytes());
        for (i, value) in [0x41u32, 0, 32, 0xff, 0xff00, 0xff0000, 0xff000000].into_iter().enumerate() {
            orig_hdr[108 + 4*i..112 + 4*i].copy_from_slice(&value.to_le_bytes());
        }
        for m in &mips[2..] {
            orig_hdr.extend_from_slice(m);
        }

        let spec = ProceduralStampSpec {
            kind: ProceduralStampKind::Waystone,
            top_label: "T16".into(),
            bottom_left_badge: "22E".into(),
            accent_rgb: [255, 215, 0],
            bg_rgb: [40, 12, 16],
            waystone_tier: Some(16),
        };
        let font_path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../src-tauri/resources/fonts/ChillRoundM.ttf");
        let font_bytes = fs::read(&font_path).ok();
        let (new_dds, new_hdr) =
            stamp_icon_dds_and_header(&orig_dds, Some(&orig_hdr), &spec, font_bytes.as_deref())
                .unwrap();
        assert_eq!(new_dds.len(), orig_dds.len());
        let center = 148 + (54 * 108 + 54) * 4;
        assert_eq!(&new_dds[center..center + 4], &orig_dds[center..center + 4]);
        assert!(new_dds != orig_dds);
        let new_hdr = new_hdr.unwrap();
        assert_eq!(new_hdr.len(), orig_hdr.len());
        let tail_start = 148 + mips[0].len() + mips[1].len();
        assert!(&new_hdr[156..] == &new_dds[tail_start..]);

        // DX10 companions have an additional 20 bytes after the legacy header.
        let mut dx10_hdr = vec![0u8; 28];
        dx10_hdr.extend_from_slice(&orig_dds[..148]);
        dx10_hdr[40..44].copy_from_slice(&27u32.to_le_bytes());
        dx10_hdr[44..48].copy_from_slice(&27u32.to_le_bytes());
        dx10_hdr[48..52].copy_from_slice(&108u32.to_le_bytes());
        dx10_hdr[56..60].copy_from_slice(&5u32.to_le_bytes());
        dx10_hdr.extend_from_slice(&orig_hdr[156..]);
        let (_, dx10_out) = stamp_icon_dds_and_header(
            &orig_dds, Some(&dx10_hdr), &spec, font_bytes.as_deref(),
        ).unwrap();
        let dx10_out = dx10_out.unwrap();
        assert_eq!(&dx10_out[..176], &dx10_hdr[..176]);
        assert!(&dx10_out[176..] == &new_dds[tail_start..]);
        dx10_hdr.pop();
        assert!(stamp_icon_dds_and_header(&orig_dds, Some(&dx10_hdr), &spec, font_bytes.as_deref()).is_err());
        assert!(stamp_icon_dds_and_header(&orig_dds, None, &spec, None).is_err());

        // Verify DXT5 encoder produces exact 4x4 block size
        let dxt5 = encode_dxt5_mip_level(&RgbaImage::from_pixel(64, 64, Rgba([200, 120, 40, 255])));
        assert_eq!(dxt5.len(), (64 / 4) * (64 / 4) * 16);
        let mut compressed = orig_dds[..128].to_vec();
        compressed[12..16].copy_from_slice(&64u32.to_le_bytes());
        compressed[16..20].copy_from_slice(&64u32.to_le_bytes());
        compressed[28..32].copy_from_slice(&1u32.to_le_bytes());
        compressed[84..88].copy_from_slice(b"DXT5");
        compressed.extend_from_slice(&dxt5);
        let (patched, _) = stamp_icon_dds_and_header(&compressed, None, &spec, font_bytes.as_deref()).unwrap();
        assert!(patched != compressed);
        assert_eq!(&patched[128 + 8 * 256..128 + 9 * 256], &compressed[128 + 8 * 256..128 + 9 * 256]);
        compressed[84..88].copy_from_slice(b"DXT1");
        assert!(parse_dds_header(&compressed).is_err());
    }

    #[test]
    fn language_slot_sync_preserves_sections_comments_other_languages_and_encoding() {
        let input = concat!(
            "language = \"ja_JP\" ; 说明\r\n",
            "[General]\nlanguage=zh-CN\n# language=ja-JP\n",
            "[ Language ] ; comment\r\n Language = 'zh-Hans-CN' # test\r",
            "chat_language=zh-CN\r\nlanguage=fr\r\nlanguage=en\nlanguage=zh-TW",
        );
        let expected = input.replace("\"ja_JP\"", "\"zh-TW\"").replace("'zh-Hans-CN'", "'zh-TW'");
        for value in ["", "\u{feff}"] {
            let source = format!("{value}{input}");
            let want = format!("{value}{expected}");
            for enc in [0, 1, 2] {
                let encode = |s: &str| match enc {
                    0 => s.as_bytes().to_vec(),
                    1 => s.encode_utf16().flat_map(u16::to_le_bytes).collect(),
                    _ => s.encode_utf16().flat_map(u16::to_be_bytes).collect(),
                };
                let result = rewrite_language_bytes(&encode(&source), "zh-TW").unwrap();
                assert_eq!(result, encode(&want));
                assert_eq!(rewrite_language_bytes(&result, "zh-TW").unwrap(), result);
            }
        }
        let chat = "[LANGUAGE]\nlanguage=zh-TW\nchat_language=zh-CN\n[UI]\nlanguage=zh-CN";
        assert_eq!(rewrite_language_text(chat, "ja-JP"), chat.replace("zh-TW", "ja-JP"));
        assert_eq!(rewrite_language_text(chat, "en"),
            "[LANGUAGE]\nlanguage=en\nchat_language=en\n[UI]\nlanguage=zh-CN");
        let valid_chat = "[LANGUAGE]\nchat_language=ja-JP\n;language=ru\n[Graphics]\nlanguage=zh-CN";
        assert_eq!(rewrite_language_text(valid_chat, "en"), valid_chat);
        assert!(rewrite_language_bytes(&[0xff, 0xfe, 1], "en").is_err());
        assert!(rewrite_language_bytes(&[0xff, 0xec, 1], "en").is_err());
    }

    #[test]
    fn isolated_8_tablet_resources_and_emergency_tools_and_presets() {
        let orig_csd = encode_utf16le_bom_crlf(
            "description\r\n\t1 tablet_item_quantity_+%\r\n\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t# \"物品数量提高 {0}%\"\r\n",
        );
        let mut quotes = HashMap::new();
        let mut breach_q = HashMap::new();
        breach_q.insert("tablet_item_quantity_+%".to_string(), 540.0); // 3D
        quotes.insert("Breach".to_string(), breach_q);

        let th = PriceColorThresholds::default();
        let res = build_isolated_tablet_resources(&orig_csd, None, &quotes, &th);
        assert_eq!(res.len(), 16); // 8 .it + 8 private .csd!
        for &(_, _, kind) in &TABLET_META_SPECS {
            let it_txt = decode_utf16le_or_utf8(
                res.get(&format!("metadata/items/toweraugments/poe2lab/{kind}.it"))
                    .unwrap(),
            );
            assert!(it_txt.starts_with("version 3"), "PoE2 1.0 requires version 3 .it files!");
            assert!(!it_txt.contains("version 2"), "Never emit deprecated version 2 .it!");
            assert!(it_txt.contains("abstract"));
            assert!(it_txt.contains(&format!("{kind}_tablet_stat_descriptions.csd")));
        }
        let breach_csd = decode_utf16le_or_utf8(
            res.get("data/statdescriptions/poe2lab/breach_tablet_stat_descriptions.csd")
                .unwrap(),
        );
        assert!(breach_csd.contains("3.0D"));

        // Emergency language reset + Backup manager + Presets
        let tmp = std::env::temp_dir().join("poe2lab_test_patch_emerg");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("backup_v1")).unwrap();
        fs::write(tmp.join("backup_v1").join("_.index.bin"), b"12345678").unwrap();
        let ini_p = tmp.join("poe2_production_Config.ini");
        fs::write(&ini_p, "[LANGUAGE]\r\nlanguage=Traditional Chinese\r\n").unwrap();

        assert!(reset_game_language_to_english(&ini_p).unwrap());
        let ini_after = fs::read_to_string(&ini_p).unwrap();
        assert!(ini_after.contains("language=en"));

        let backups = list_patch_backups(&tmp);
        assert!(backups.iter().any(|b| b.name == "backup_v1" && b.size_bytes == 8));
        assert!(delete_patch_backup(&tmp, "backup_v1").unwrap());
        assert!(!tmp.join("backup_v1").exists());
        let _ = fs::remove_dir_all(&tmp);

        let cn_v3 = get_patch_preset_config(PatchPresetBundle::CnZeroRenameV3);
        assert!(cn_v3.cn_zero_rename_v3);
        assert_eq!(cn_v3.csd_config.mode, CsdColorMode::ValueOnly);
    }

    #[test]
    fn v2_gear_affix_t1_t3_range_split_updates_subsection_count_and_custom_rules() {
        let sample_csd = concat!(
            "description\r\n",
            "\t1 base_movement_velocity_+%\r\n",
            "\tlang \"Simplified Chinese\"\r\n",
            "\t1\r\n",
            "\t\t1|# \"移动速度提高 {0}%\"\r\n",
            "description\r\n",
            "\t1 base_maximum_life\r\n",
            "\tlang \"Simplified Chinese\"\r\n",
            "\t1\r\n",
            "\t\t1|# \"+{0} 最大生命\"\r\n",
        );
        let raw_u16 = encode_utf16le_bom_crlf(sample_csd);
        let cfg = CsdPatchConfig {
            mode: CsdColorMode::ValueOnly,
            enable_gear_t1_t3: true,
            custom_affix_rules: vec![CustomAffixCsdRule {
                stat_id: "".into(),
                keyword: "最大生命".into(),
                color_hex: "#FF00AA".into(),
                badge: "★血量".into(),
                min_val: None,
            }],
            ..CsdPatchConfig::default()
        };
        let (out, cnt) = patch_csd_content("stat_descriptions.csd", &raw_u16, &cfg);
        assert!(cnt >= 4, "expected T1/T2/T3 split + custom rule, got {cnt}");
        let txt = decode_utf16le_or_utf8(&out);
        // Subsection count for movement speed MUST be rewritten from 1 -> 4!
        assert!(txt.contains("\t4\r\n"), "subsection count must update from 1 to 4:\n{txt}");
        assert!(txt.contains("35|# \"移动速度提高 <nemesismod>{{{0}}}%\""), "T1 35% gold missing:\n{txt}");
        assert!(txt.contains("30|34 \"移动速度提高 <archnemesismodchaospurple>{{{0}}}%\""), "T2 30-34% purple missing:\n{txt}");
        assert!(txt.contains("25|29 \"移动速度提高 <divination>{{{0}}}%\""), "T3 25-29% cyan missing:\n{txt}");
        assert!(txt.contains("1|24 \"移动速度提高 {0}%\""), "remainder 1|24 band missing:\n{txt}");
        // Custom rule overrides base_maximum_life with custom RGB!
        assert!(txt.contains("<rgb(255,0,170)>{{{0}}}"), "custom affix color missing:\n{txt}");
    }

    #[test]
    fn v2_price_currency_config_divine_self_rate_and_words_clientstrings_minimap() {
        let th = compute_price_color_thresholds(&[5.0, 26.0, 495.0, 4950.0], 495.0, 18.76, None);
        let cfg = PriceCurrencyConfig::default(); // equals_suffix!
        // Divine Orb shows live CN self-rate 495E in equals_suffix (NEVER hidden behind [..|..])!
        let div_lbl = format_item_price_name_v2("神圣石", Some("Divine Orb"), 495.0, &th, &cfg, false, false);
        assert!(div_lbl.starts_with("神圣石="), "expected equals_suffix, got {div_lbl}");
        assert!(div_lbl.contains("495E"), "Divine Orb must display live E rate, got {div_lbl}");
        assert!(!div_lbl.contains('|'), "equals_suffix must NOT use hidden hyperlink |: {div_lbl}");

        // Custom Chinese labels + prefix style
        let custom_cfg = PriceCurrencyConfig {
            d_min_d: 1.0,
            c_min_c: 2.0,
            label_d: "神".into(),
            label_c: "混".into(),
            label_e: "崇".into(),
            style: "prefix".into(),
            ..PriceCurrencyConfig::default()
        };
        let hi_lbl = format_item_price_name_v2("消减预兆", Some("Omen of Whittling"), 1485.0, &th, &custom_cfg, false, false);
        assert!(hi_lbl.contains("3神") && hi_lbl.ends_with("消减预兆"), "got {hi_lbl}");

        // Words.datc64 unique pricing (wordlist=6 at col 0, text at col 48)
        let mut wt = Datc64Table::build_synthetic(64, 2);
        wt.fixed_rows[0..4].copy_from_slice(&6u32.to_le_bytes());
        wt.write_string(0, 48, "猎首");
        wt.fixed_rows[64..68].copy_from_slice(&1u32.to_le_bytes()); // non-unique wordlist=1 ignored
        wt.write_string(1, 48, "前缀词");
        let mut wt_en = Datc64Table::build_synthetic(64, 2);
        wt_en.fixed_rows[0..4].copy_from_slice(&6u32.to_le_bytes());
        wt_en.write_string(0, 48, "Headhunter");
        let mut pmap = HashMap::new();
        pmap.insert("headhunter".into(), 24750.0); // 50D
        pmap.insert("前缀词".into(), 24750.0); // even a matching name must not edit other wordlists
        let (out_w, wcnt) = patch_words_datc64(&wt.to_bytes(), Some(&wt_en.to_bytes()), &pmap, &th, &cfg, false, false).unwrap();
        assert_eq!(wcnt, 1);
        let parsed_w = Datc64Table::parse(&out_w).unwrap();
        let hh = parsed_w.read_string(0, 48).unwrap();
        assert!(hh.starts_with("猎首=") && hh.contains("50D"), "got {hh}");

        // ClientStrings.datc64 Alt-Inspect colors
        let mut cs = Datc64Table::build_synthetic(16, 2);
        cs.write_string(0, 0, "ModDescriptionLinePrefix");
        cs.write_string(0, 8, "前缀词缀");
        cs.write_string(1, 0, "ModDescriptionLineTier");
        cs.write_string(1, 8, "阶级");
        let (out_cs, cscnt) = patch_client_strings_alt_colors(&cs.to_bytes()).unwrap();
        assert_eq!(cscnt, 1);
        let pcs = Datc64Table::parse(&out_cs).unwrap();
        assert_eq!(pcs.read_string(0, 8).unwrap(), "<rgb(139,196,255)>{前缀词缀}");
        assert_eq!(pcs.read_string(1, 8).unwrap(), "阶级");

        // MinimapIcons.datc64 boost
        let mut mm = Datc64Table::build_synthetic(24, 1);
        mm.write_string(0, 0, "UniqueMonsterAlive");
        mm.fixed_rows[8..12].copy_from_slice(&1i32.to_le_bytes());
        mm.fixed_rows[12..16].copy_from_slice(&1i32.to_le_bytes());
        mm.fixed_rows[20..24].copy_from_slice(&300i32.to_le_bytes());
        let (out_mm, mcnt) = patch_minimap_icons_boost(&mm.to_bytes()).unwrap();
        assert_eq!(mcnt, 1);
        let pmm = Datc64Table::parse(&out_mm).unwrap();
        assert_eq!(i32::from_le_bytes(pmm.fixed_rows[8..12].try_into().unwrap()), 3);
        assert_eq!(i32::from_le_bytes(pmm.fixed_rows[20..24].try_into().unwrap()), 750);
    }
}
