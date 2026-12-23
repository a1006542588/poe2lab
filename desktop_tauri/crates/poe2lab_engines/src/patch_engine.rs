//! Pure Rust PoE2 1.0 Client Patch & Procedural DDS Icon Orchestrator.
//!
//! 100% PoE2 Lab original clean-room implementation (zero third-party attribution):
//! - `poe2lab_bundle_tool.exe` subprocess orchestrator with streaming progress callbacks
//! - Dynamic 5-tier HEX truecolor price formatter + CN Zero-Rename V3 price-check-safe mode
//! - Pure Rust `.datc64` binary parser & surgical UTF-16LE writer (0xBB*8 + 4-byte double-null)
//! - 8-Tablet independent `.it` + private `.csd` isolation builder (`BaseItemTypes +40`)
//! - Full Gameplay QOL `.datc64` 9-Pack (each independently toggleable)
//! - Enhanced `.csd` Affix Engine (Value-Only `{0}` coloring, T1-T3 tiers, negative `#|-1` alerts,
//!   15 `ForetoldBounty` ≥1D alerts, Sanctum/Monster/Expedition/Chest/Map CSDs, `CLR_CAUTION = <rgb(254,153,0)>`)
//! - Procedural RGBA8 & DXT5/BC3 `.dds` + `.dds.header` Icon Stamper (`image` + `ab_glyph`)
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

#[cfg(windows)]
use std::os::windows::process::CommandExt;

use crate::font_vfx_engine::{decode_utf16le_or_utf8, encode_utf16le_bom_crlf};

pub const DATC64_MAGIC: [u8; 8] = [0xBB; 8];
pub const CLR_LETHAL: &str = "brequelwarning";
pub const CLR_CAUTION: &str = "<rgb(254,153,0)>";
pub const CLR_PROFIT: &str = "questitem";
pub const CLR_SAFE: &str = "talismanmod";
pub const CLR_T0_GOLD: &str = "nemesismod";
pub const CLR_T1_PURPLE: &str = "archnemesismodchaospurple";
pub const CLR_T2_CYAN: &str = "divination";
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

    pub fn apply_vfx<F>(&self, stage_dir: &Path, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        let args = vec![
            "--stage-dir".into(),
            stage_dir.to_string_lossy().into_owned(),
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

    pub fn restore_vfx<F>(&self, on_progress: F) -> Result<BundleToolResult, String>
    where
        F: FnMut(PatchProgressEvent),
    {
        self.run_subcommand("restore-vfx", &[], on_progress)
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
    let de = d2e.max(20.0);
    let dc = d2c.max(1.0);
    let ce = de / dc;

    let mut d_vals = Vec::new();
    let mut c_vals = Vec::new();
    for &v in exalted_values {
        if v <= 0.0 || !v.is_finite() {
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
        t0_divine: (t0_divine * 100.0).round() / 100.0,
        high_c_chaos: (high_c_chaos * 100.0).round() / 100.0,
        divine_exalted: (de * 100.0).round() / 100.0,
        chaos_exalted: (ce * 10000.0).round() / 10000.0,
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
    if ex_val <= 0.0 || !ex_val.is_finite() {
        return PriceTier::Low;
    }
    let dv = ex_val / th.divine_exalted.max(20.0);
    let cv = ex_val / th.chaos_exalted.max(0.01);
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
    if cn_zero_rename_v3 || orig_name.is_empty() || ex_val <= 0.0 {
        return orig_name.to_string();
    }
    let dv = ex_val / th.divine_exalted.max(20.0);
    let cv = ex_val / th.chaos_exalted.max(0.01);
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
    if text.is_empty() {
        return String::new();
    }
    let body = text.trim_end_matches([' ', '\t', '\r', '\n']);
    let trailing = &text[body.len()..];
    let mut s = body.to_string();

    let price_atom = r"(?:<)?[0-9]+(?:\.[0-9]+)?(?:~[0-9]+(?:\.[0-9]+)?)?(?:[CDEcde]|DIV|EX|神|混|崇|魔镜)\*?";
    let tag = r"<[A-Za-z][A-Za-z0-9_:,()+\-\s]*>";
    let styled_atom = format!(
        r"(?:{0}|{1}\{{{0}\}}|{1}\{{{1}\{{{0}\}}\}}|{1}\{{{1}\{{{1}\{{{0}\}}\}}\}})",
        price_atom, tag
    );
    let re_link = Regex::new(&format!(r"^\[{}\|(.+)\]$", styled_atom)).unwrap();
    let re_eq = Regex::new(&format!(r"\s*={}$", styled_atom)).unwrap();
    let re_pre = Regex::new(&format!(r"^\[{}\]\s*", styled_atom)).unwrap();
    let re_suf = Regex::new(&format!(r"\s*\[{}\]$", styled_atom)).unwrap();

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
                if (idx - 4) % row_count == 0 {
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

    pub fn get_u64(&self, row: usize, col_off: usize) -> Option<u64> {
        let base = row * self.row_len + col_off;
        if base + 8 > self.fixed_rows.len() {
            return None;
        }
        Some(u64::from_le_bytes(
            self.fixed_rows[base..base + 8].try_into().ok()?,
        ))
    }

    pub fn set_u64(&mut self, row: usize, col_off: usize, val: u64) -> bool {
        let base = row * self.row_len + col_off;
        if base + 8 > self.fixed_rows.len() {
            return false;
        }
        self.fixed_rows[base..base + 8].copy_from_slice(&val.to_le_bytes());
        true
    }

    pub fn read_utf16_at(&self, var_offset: u64) -> Option<String> {
        let off = var_offset as usize;
        if off < 8 || off + 2 > self.var_data.len() {
            return None;
        }
        let mut cur = off;
        let limit = (off + 4096).min(self.var_data.len());
        let mut units = Vec::new();
        while cur + 1 < limit {
            let u = u16::from_le_bytes([self.var_data[cur], self.var_data[cur + 1]]);
            if u == 0 {
                return Some(String::from_utf16_lossy(&units));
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
            if tbl.write_string(r, 40, &target) {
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
                if cur != ORIGINAL_TABLET_INHERITS {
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

        let mut patched_csd = orig_csd_text.clone();
        if let Some(qmap) = quotes {
            patched_csd = inject_tablet_prices_into_csd(&orig_csd_text, qmap, thresholds);
        }
        out.insert(csd_vpath, encode_utf16le_bom_crlf(&patched_csd));
    }

    out
}

fn inject_tablet_prices_into_csd(
    csd_text: &str,
    stat_prices_ex: &HashMap<String, f64>,
    th: &PriceColorThresholds,
) -> String {
    let mut out_lines: Vec<String> = Vec::new();
    let mut active_price: Option<String> = None;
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
                if let Some(&ex) = stat_prices_ex.get(tok) {
                    if ex > 0.0 {
                        let dv = ex / th.divine_exalted.max(20.0);
                        let cv = ex / th.chaos_exalted.max(0.01);
                        let lbl = if dv >= 0.995 {
                            format!("{:.1}D", dv)
                        } else if cv >= 0.995 {
                            format!("{:.0}C", cv)
                        } else {
                            format!("{:.0}E", ex)
                        };
                        let tier = classify_price_tier(ex, th);
                        active_price = Some(style_price_text(&lbl, tier, th, true));
                        break;
                    }
                }
            }
        }
        if in_zh_lang {
            if let Some(ref styled_p) = active_price {
                if let Some(caps) = re_line.captures(line) {
                    let rng = &caps[2];
                    let body = &caps[3];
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
                    if !flat.is_empty() && !flat.contains('[') && !flat.contains('|') {
                        out_lines.push(format!(
                            "{}{} \"[{}|{}]\"{}",
                            &caps[1], rng, styled_p, flat, tail
                        ));
                        continue;
                    }
                }
            }
        }
        out_lines.push(line.to_string());
    }
    out_lines.join("\r\n") + "\r\n"
}

// =========================================================================
// 5. Full Gameplay QOL `.datc64` 9-Pack (Clean-Room Surgical Patcher)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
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

/// Returns the 20 PoE2 1.0 sailing islands with `<size:26>` + S/A/B/C rating + dig counts.
pub fn sailing_islands_catalog() -> Vec<(&'static str, &'static str, &'static str, u8)> {
    vec![
        ("ExpeditionLogBook_Heath", "S", "<size:26>{<nemesismod>{★【S级·挖坟4-6坑·必掉奥杜尔】天陨荒原}}", 6),
        ("ExpeditionLogBook_Tundra", "A", "<size:26>{<archnemesismodchaospurple>{◆【A级·挖坟4-5坑·瓦尔遗物】凛风悬崖}}", 5),
        ("ExpeditionLogBook_Basin", "A", "<size:26>{<archnemesismodchaospurple>{◆【A级·挖坟4-5坑·油井大爆】死水盆地}}", 5),
        ("ExpeditionLogBook_Peninsula", "A", "<size:26>{<archnemesismodchaospurple>{◆【A级·挖坟3-5坑·高稀流亡】乱石半岛}}", 5),
        ("ExpeditionLogBook_Tropical", "A", "<size:26>{<archnemesismodchaospurple>{◆【A级·挖坟3-5坑·卡鲁雕塑】笼葱海岛}}", 5),
        ("ExpeditionLogBook_Digsite", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·照亮海域】掘尸遗迹}}", 4),
        ("ExpeditionLogBook_Atoll", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·多保险箱】贫瘠环礁}}", 4),
        ("ExpeditionLogBook_Wastes", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·硫酸冈姆】焦灼小岛}}", 4),
        ("ExpeditionLogBook_Prairie", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·阿兹鬼灵】牧野荒原}}", 4),
        ("ExpeditionLogBook_Reef", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·蛤蜊宝箱】褪色浅滩}}", 4),
        ("ExpeditionLogBook_Gully", "B", "<size:26>{<divination>{◆【B级·挖坟3-4坑·效能掘虫】脱落沟壑}}", 4),
        ("ExpeditionSubArea_OlrothBoss", "C", "<size:26>{<brequelwarning>{☠【C级·BOSS·欧罗什·0坑】无名之岛}}", 0),
        ("ExpeditionSubArea_UhtredBoss", "C", "<size:26>{<brequelwarning>{☠【C级·BOSS·乌崔德·0坑】静谧神庙}}", 0),
        ("ExpeditionSubArea_VoranaBoss", "C", "<size:26>{<brequelwarning>{☠【C级·BOSS·沃拉娜·0坑】恸哭悬崖}}", 0),
        ("ExpeditionSubArea_MedvedBoss", "C", "<size:26>{<brequelwarning>{☠【C级·BOSS·梅德维德·0坑】蔓生丛林}}", 0),
        ("ExpeditionSubArea_MerchantIsle", "B", "<size:26>{<questitem>{✦【B级·商船补给·2坑】卡古兰商港}}", 2),
        ("ExpeditionSubArea_RunicAtoll", "A", "<size:26>{<archnemesismodchaospurple>{◆【A级·符文祭坛·4坑】符文环礁}}", 4),
        ("ExpeditionSubArea_SunkenVault", "A", "<size:26>{<nemesismod>{★【A级·沉没宝库·4坑】深海遗库}}", 4),
        ("ExpeditionSubArea_StormCove", "B", "<size:26>{<divination>{◆【B级·风暴海湾·3坑】雷霆浅湾}}", 3),
        ("ExpeditionSubArea_CursedReef", "C", "<size:26>{<brequelwarning>{⚠【C级·诅咒暗礁·2坑】幽暗礁群}}", 2),
    ]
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
        let cur_text = tbl.read_string(r, text_col).unwrap_or_default();
        if rid.is_empty() && cur_text.is_empty() {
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
    let re = Regex::new(r"DistilledEmotion(\d+)").unwrap();
    if let Some(caps) = re.captures(rid) {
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
    /// Value-Only `{0}` coloring: ZERO added words — 100% compatible with any trade tool / PoB!
    ValueOnly,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CsdPatchConfig {
    pub mode: CsdColorMode,
    pub enable_gear_t1_t3: bool,
    pub enable_negative_red_alerts: bool,
    pub enable_foretold_bounty_alerts: bool,
    pub enable_map_hazards: bool,
    pub enable_sanctum_expedition_chest_monster: bool,
}

impl Default for CsdPatchConfig {
    fn default() -> Self {
        Self {
            mode: CsdColorMode::ColorAndTag,
            enable_gear_t1_t3: true,
            enable_negative_red_alerts: true,
            enable_foretold_bounty_alerts: true,
            enable_map_hazards: true,
            enable_sanctum_expedition_chest_monster: true,
        }
    }
}

/// 15 `ForetoldBounty` ≥1D high-value bounty stat IDs flagged in lethal red so players never skip them!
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

fn colorize_placeholder_only(text: &str, color_spec: &str) -> String {
    let re = Regex::new(r"\{(\d+)\}").unwrap();
    re.replace_all(text, |caps: &regex::Captures| {
        wrap_csd_color(color_spec, &format!("{{{}}}", &caps[1]))
    })
    .into_owned()
}

/// Patches any PoE2 1.0 `.csd` file (`stat_descriptions`, `map_stat_descriptions`,
/// `sanctum_relic_stat_descriptions`, `monster_stat_descriptions`,
/// `expedition_relic_stat_descriptions`, `chest_stat_descriptions`) preserving UTF-16LE BOM!
pub fn patch_csd_content(
    csd_filename: &str,
    raw_bytes: &[u8],
    cfg: &CsdPatchConfig,
) -> (Vec<u8>, usize) {
    let was_u16 = raw_bytes.len() >= 2 && raw_bytes[0] == 0xFF && raw_bytes[1] == 0xFE;
    let text = decode_utf16le_or_utf8(raw_bytes);
    let fname_low = csd_filename.to_ascii_lowercase();
    let re_line = Regex::new(r#"^(\s*)([#\d|+\-. ]+?)\s+"([^"\r\n]*)"(.*)$"#).unwrap();

    let mut out_lines: Vec<String> = Vec::new();
    let mut current_stat_id = String::new();
    let mut in_zh = false;
    let mut patched = 0usize;

    for line in text.lines() {
        let trim = line.trim();
        if trim == "description" {
            current_stat_id.clear();
            in_zh = false;
            out_lines.push(line.to_string());
            continue;
        }
        if trim.starts_with("lang ") {
            in_zh = trim.contains("Simplified Chinese") || trim.contains("Traditional Chinese");
            out_lines.push(line.to_string());
            continue;
        }
        if current_stat_id.is_empty() && !in_zh && !trim.starts_with('"') {
            let parts: Vec<&str> = trim.split_whitespace().collect();
            if parts.len() >= 2 && parts[0].parse::<u32>().is_ok() {
                current_stat_id = parts[1].to_string();
            }
        }

        if let Some(caps) = re_line.captures(line) {
            let indent = &caps[1];
            let range_spec = caps[2].trim();
            let desc = &caps[3];
            let tail = &caps[4];

            let mut target_color: Option<(&str, &str)> = None;

            // 1) Negative value `#|-1` red alerts
            if cfg.enable_negative_red_alerts && range_spec.contains("#|-1") {
                target_color = Some((CLR_LETHAL, "☠"));
            }
            // 2) 15 ForetoldBounty >= 1D red alerts
            else if cfg.enable_foretold_bounty_alerts
                && FORETOLD_BOUNTY_HIGH_IDS
                    .iter()
                    .any(|&b| b.eq_ignore_ascii_case(&current_stat_id))
            {
                target_color = Some((CLR_LETHAL, "★≥1D·"));
            }
            // 3) Map / Expedition / Sanctum / Monster / Chest CSD alerts
            else if cfg.enable_map_hazards
                && (fname_low.contains("map_stat")
                    || fname_low.contains("expedition_relic")
                    || fname_low.contains("sanctum_relic")
                    || fname_low.contains("monster_stat")
                    || fname_low.contains("chest_stat"))
            {
                let sid = current_stat_id.to_ascii_lowercase();
                if sid.contains("reflect")
                    || sid.contains("no_regeneration")
                    || sid.contains("immune_to_")
                    || sid.contains("cannot_be_leeched")
                    || sid.contains("cull")
                    || sid.contains("freeze")
                {
                    target_color = Some((CLR_LETHAL, "☠"));
                } else if sid.contains("monsters_damage")
                    || sid.contains("critical_strike")
                    || sid.contains("penetrate")
                    || sid.contains("additional_number_of_proj")
                    || sid.contains("attack_cast_and_movement_speed")
                {
                    target_color = Some((CLR_CAUTION, "⚠"));
                } else if sid.contains("quantity") || sid.contains("rarity") || sid.contains("pack_size") {
                    target_color = Some((CLR_PROFIT, "★"));
                }
            }
            // 4) Gear T1-T3 tier coloring (e.g. Movement Speed, Max Life, +Skills)
            else if cfg.enable_gear_t1_t3 && !current_stat_id.is_empty() {
                let sid = current_stat_id.to_ascii_lowercase();
                if sid.contains("movement_velocity")
                    || sid.contains("base_maximum_life")
                    || sid.contains("all_skill_gem_level")
                    || sid.contains("spirit")
                {
                    if let Some(min_bound) = parse_range_min(range_spec) {
                        if min_bound >= 30 {
                            target_color = Some((CLR_T0_GOLD, ""));
                        } else if min_bound >= 20 {
                            target_color = Some((CLR_T1_PURPLE, ""));
                        } else if min_bound >= 10 {
                            target_color = Some((CLR_T2_CYAN, ""));
                        }
                    } else {
                        target_color = Some((CLR_T0_GOLD, ""));
                    }
                }
            }

            if let Some((col, badge)) = target_color {
                let new_desc = match cfg.mode {
                    CsdColorMode::ValueOnly => {
                        // ZERO added words — only wraps `{0}` / `{1}` placeholders!
                        if desc.contains('{') {
                            colorize_placeholder_only(desc, col)
                        } else {
                            wrap_csd_color(col, desc)
                        }
                    }
                    CsdColorMode::ColorAndTag => {
                        wrap_csd_color(col, &format!("{}{}", badge, desc))
                    }
                };
                if new_desc != desc {
                    out_lines.push(format!("{}{} \"{}\"{}", indent, range_spec, new_desc, tail));
                    patched += 1;
                    continue;
                }
            }
        }
        out_lines.push(line.to_string());
    }

    let joined = out_lines.join("\r\n") + "\r\n";
    let bytes = if was_u16 {
        encode_utf16le_bom_crlf(&joined)
    } else {
        joined.into_bytes()
    };
    (bytes, patched)
}

fn parse_range_min(spec: &str) -> Option<i32> {
    let first = spec.split('|').next()?.trim();
    if first == "#" {
        return None;
    }
    first.parse::<i32>().ok()
}

// =========================================================================
// 7. Procedural `.dds` + `.dds.header` Icon Stamper (RGBA8 + DXT5/BC3 + ab_glyph)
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

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DdsPixelFormat {
    Rgba8UnormDx10,
    Dxt5Bc3,
}

#[derive(Debug, Clone, Copy)]
pub struct DdsHeaderInfo {
    pub width: u32,
    pub height: u32,
    pub mip_count: u32,
    pub header_len: usize,
    pub format: DdsPixelFormat,
}

pub fn parse_dds_header(raw: &[u8]) -> Result<DdsHeaderInfo, String> {
    if raw.len() < 128 || &raw[0..4] != b"DDS " {
        return Err("Invalid DDS magic".into());
    }
    let height = u32::from_le_bytes(raw[12..16].try_into().unwrap());
    let width = u32::from_le_bytes(raw[16..20].try_into().unwrap());
    let mip_count = u32::from_le_bytes(raw[28..32].try_into().unwrap()).max(1);
    let fourcc = &raw[84..88];
    if fourcc == b"DX10" {
        if raw.len() < 148 {
            return Err("Truncated DX10 DDS header".into());
        }
        let dxgi_fmt = u32::from_le_bytes(raw[128..132].try_into().unwrap());
        let format = match dxgi_fmt {
            28 | 29 => DdsPixelFormat::Rgba8UnormDx10,
            77 | 78 => DdsPixelFormat::Dxt5Bc3,
            _ => return Err(format!("Unsupported DXGI format {}", dxgi_fmt)),
        };
        Ok(DdsHeaderInfo {
            width,
            height,
            mip_count,
            header_len: 148,
            format,
        })
    } else if fourcc == b"DXT5" {
        Ok(DdsHeaderInfo {
            width,
            height,
            mip_count,
            header_len: 128,
            format: DdsPixelFormat::Dxt5Bc3,
        })
    } else {
        Ok(DdsHeaderInfo {
            width,
            height,
            mip_count,
            header_len: 128,
            format: DdsPixelFormat::Rgba8UnormDx10,
        })
    }
}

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
            (banner_h as f32 * 0.85).max(12.0),
            [255, 245, 210, 255],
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
        fill_rect_alpha(&mut canvas, 2, cap_y, max_x1.max(20), cap_h, [10, 8, 16, 225]);
        draw_text_ab_glyph(
            &mut canvas,
            &spec.bottom_left_badge,
            4,
            cap_y + 1,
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
            let a = (col[3] as u16 + dst[3] as u16).min(255) as u8;
            img.put_pixel(x, y, Rgba([r, g, b, a]));
        }
    }
}

fn draw_text_ab_glyph(
    img: &mut RgbaImage,
    text: &str,
    x0: u32,
    y0: u32,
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
    let scale = PxScale::from(px_size);
    let scaled = font.as_scaled(scale);
    let mut pen_x = x0 as f32;
    let baseline = y0 as f32 + scaled.ascent();

    for ch in text.chars() {
        let gid = scaled.glyph_id(ch);
        let glyph = gid.with_scale_and_position(scale, ab_glyph::point(pen_x, baseline));
        if let Some(outline) = font.outline_glyph(glyph) {
            let bb = outline.px_bounds();
            outline.draw(|gx, gy, cov| {
                let px = bb.min.x as i32 + gx as i32;
                let py = bb.min.y as i32 + gy as i32;
                if px >= 0 && py >= 0 && (px as u32) < img.width() && (py as u32) < img.height() {
                    let alpha = (cov * (color[3] as f32 / 255.0)).clamp(0.0, 1.0);
                    let dst = img.get_pixel(px as u32, py as u32).0;
                    let r = (color[0] as f32 * alpha + dst[0] as f32 * (1.0 - alpha)) as u8;
                    let g = (color[1] as f32 * alpha + dst[1] as f32 * (1.0 - alpha)) as u8;
                    let b = (color[2] as f32 * alpha + dst[2] as f32 * (1.0 - alpha)) as u8;
                    let a = ((alpha * 255.0) as u16 + dst[3] as u16).min(255) as u8;
                    img.put_pixel(px as u32, py as u32, Rgba([r, g, b, a]));
                }
            });
        }
        pen_x += scaled.h_advance(gid);
    }
}

/// Stamps a `.dds` + optional `.dds.header` matching exact original byte dimensions & pixel format (RGBA8 or DXT5)!
pub fn stamp_icon_dds_and_header(
    orig_dds: &[u8],
    orig_hdr: Option<&[u8]>,
    spec: &ProceduralStampSpec,
    font_bytes: Option<&[u8]>,
) -> Result<(Vec<u8>, Option<Vec<u8>>), String> {
    let info = parse_dds_header(orig_dds)?;
    let stamped = render_procedural_icon_stamp(None, info.width, info.height, spec, font_bytes);

    let mips: Vec<Vec<u8>> = match info.format {
        DdsPixelFormat::Rgba8UnormDx10 => {
            let (_full, m) = encode_rgba8_dds(&stamped, info.mip_count);
            m
        }
        DdsPixelFormat::Dxt5Bc3 => {
            let mut out_mips = Vec::with_capacity(info.mip_count as usize);
            let mut cw = info.width;
            let mut ch = info.height;
            for lvl in 0..info.mip_count {
                let im = if lvl == 0 {
                    stamped.clone()
                } else {
                    image::imageops::resize(&stamped, cw, ch, FilterType::Triangle)
                };
                out_mips.push(encode_dxt5_mip_level(&im));
                cw = (cw / 2).max(1);
                ch = (ch / 2).max(1);
            }
            out_mips
        }
    };

    let mut new_dds = orig_dds[..info.header_len].to_vec();
    for m in &mips {
        new_dds.extend_from_slice(m);
    }
    if new_dds.len() != orig_dds.len() {
        return Err(format!(
            "DDS byte length mismatch (expected {}, got {})",
            orig_dds.len(),
            new_dds.len()
        ));
    }

    let mut new_hdr: Option<Vec<u8>> = None;
    if let Some(hdr) = orig_hdr {
        if hdr.len() > 156 && &hdr[28..32] == b"DDS " {
            let hdr_mips = u32::from_le_bytes(hdr[56..60].try_into().unwrap()).max(1) as usize;
            if hdr_mips <= mips.len() {
                let tail: Vec<u8> = mips[mips.len() - hdr_mips..]
                    .iter()
                    .flat_map(|v| v.iter().copied())
                    .collect();
                if 156 + tail.len() == hdr.len() {
                    let mut hbuf = hdr[..156].to_vec();
                    hbuf.extend_from_slice(&tail);
                    new_hdr = Some(hbuf);
                }
            }
        }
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
            csd_config: CsdPatchConfig::default(),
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
                enable_gear_t1_t3: false,
                enable_negative_red_alerts: false,
                enable_foretold_bounty_alerts: false,
                enable_map_hazards: false,
                enable_sanctum_expedition_chest_monster: false,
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
                ..CsdPatchConfig::default()
            },
            qol_config: QolPackConfig::default(),
        },
        PatchPresetBundle::Custom => get_patch_preset_config(PatchPresetBundle::StandardFull),
    }
}

/// Emergency repair: resets `language=English` in PoE2 INI to fix `Failed to set language` startup crash!
pub fn reset_game_language_to_english(ini_path: &Path) -> Result<bool, String> {
    let raw = fs::read_to_string(ini_path)
        .map_err(|e| format!("Failed reading INI {}: {}", ini_path.display(), e))?;
    let mut found = false;
    let mut out_lines: Vec<String> = Vec::new();
    let mut in_language_sec = false;

    for line in raw.lines() {
        let trim = line.trim();
        if trim.starts_with('[') && trim.ends_with(']') {
            in_language_sec = trim.eq_ignore_ascii_case("[LANGUAGE]");
            out_lines.push(line.to_string());
            continue;
        }
        if let Some((k, _)) = trim.split_once('=') {
            if k.trim().eq_ignore_ascii_case("language") {
                out_lines.push("language=English".to_string());
                found = true;
                continue;
            }
        }
        out_lines.push(line.to_string());
    }
    if !found {
        if !in_language_sec {
            out_lines.push(String::new());
            out_lines.push("[LANGUAGE]".to_string());
        }
        out_lines.push("language=English".to_string());
    }
    fs::write(ini_path, (out_lines.join("\r\n") + "\r\n").as_bytes())
        .map_err(|e| format!("Failed writing INI: {}", e))?;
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

pub fn list_patch_backups(backup_root: &Path) -> Vec<PatchBackupEntry> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(backup_root) {
        for ent in rd.flatten() {
            let p = ent.path();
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
    if entry_name.contains("..") || entry_name.contains('/') || entry_name.contains('\\') {
        return Err("Invalid backup entry name".into());
    }
    let target = backup_root.join(entry_name);
    if !target.exists() {
        return Ok(false);
    }
    if target.is_dir() {
        fs::remove_dir_all(&target).map_err(|e| format!("Failed deleting backup dir: {}", e))?;
    } else {
        fs::remove_file(&target).map_err(|e| format!("Failed deleting backup file: {}", e))?;
    }
    Ok(true)
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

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
        assert!(s0.contains("<size:26>") && s0.contains("S级"));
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
        assert!(txt.contains("<brequelwarning>{{预言悬赏：神圣石}}"));
        assert!(txt.contains("<brequelwarning>{{{0}}}"));
    }

    #[test]
    fn procedural_dds_and_header_stamper_matches_exact_bytes() {
        let img = RgbaImage::from_pixel(108, 108, Rgba([20, 20, 30, 255]));
        let (orig_dds, mips) = encode_rgba8_dds(&img, 7);
        assert_eq!(orig_dds.len(), 62_244); // Exact PoE2 108x108 RGBA8 7-mip byte size!

        // Build matching 156-byte + 5-tail-mip `.dds.header` (mips 2..6 = 27x27..1x1)
        let mut orig_hdr = vec![0u8; 156];
        orig_hdr[28..32].copy_from_slice(b"DDS ");
        orig_hdr[56..60].copy_from_slice(&5u32.to_le_bytes());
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
        assert_eq!(new_hdr.unwrap().len(), orig_hdr.len());

        // Verify DXT5 encoder produces exact 4x4 block size
        let dxt5 = encode_dxt5_mip_level(&RgbaImage::from_pixel(64, 64, Rgba([200, 120, 40, 255])));
        assert_eq!(dxt5.len(), (64 / 4) * (64 / 4) * 16);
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
        assert!(ini_after.contains("language=English"));

        let backups = list_patch_backups(&tmp);
        assert!(backups.iter().any(|b| b.name == "backup_v1" && b.size_bytes == 8));
        assert!(delete_patch_backup(&tmp, "backup_v1").unwrap());
        assert!(!tmp.join("backup_v1").exists());
        let _ = fs::remove_dir_all(&tmp);

        let cn_v3 = get_patch_preset_config(PatchPresetBundle::CnZeroRenameV3);
        assert!(cn_v3.cn_zero_rename_v3);
        assert_eq!(cn_v3.csd_config.mode, CsdColorMode::ValueOnly);
    }
}
