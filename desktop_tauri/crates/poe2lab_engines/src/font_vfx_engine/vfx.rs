//! Effect changes are scoped by the same catalog in the UI, index probe and compiler.
//! No fallback to the spells tree: that tree includes enemy effects and telegraphs.
use super::trim_ao_v3;
#[cfg(test)]
mod tests;
use serde::{Deserialize, Serialize};
use serde_json::value::RawValue;
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
    sync::OnceLock,
};

const SPELLS: &str = "metadata/effects/spells/";
const ENV: &str = "metadata/environmentsettings/";
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VfxBdSkillPreset {
    pub id: String,
    pub name: String,
    pub summary: String,
    pub target_path_prefixes: Vec<String>,
    pub recommended_density: f32,
}

pub fn list_vfx_bd_presets() -> &'static [VfxBdSkillPreset] {
    static LIST: OnceLock<Vec<VfxBdSkillPreset>> = OnceLock::new();
    LIST.get_or_init(|| {
        serde_json::from_str(include_str!("../../../../src/data/vfxPresets.json"))
            .expect("invalid embedded VFX catalog")
    })
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct AoTrimConfig {
    pub clear_particles: bool,
    pub clear_trails: bool,
    pub clear_lights: bool,
    pub clear_wind_events: bool,
    pub clear_screen_shake: bool,
    pub clear_effect_skin_mesh: bool,
}
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PetProcessMode {
    SmartCulling,
    Recommended,
    DensityScale(f32),
}
#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct EnvOptimizeConfig {
    pub disable_screenspace_fog: bool,
    pub disable_clouds: bool,
    pub disable_player_environment_ao: bool,
    pub disable_rain: bool,
    pub disable_directional_shadows: bool,
    pub disable_global_illumination: bool,
}
impl EnvOptimizeConfig {
    pub fn enabled(&self) -> bool {
        self.disable_screenspace_fog
            || self.disable_clouds
            || self.disable_player_environment_ao
            || self.disable_rain
            || self.disable_directional_shadows
            || self.disable_global_illumination
    }
}
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VfxStagingConfig {
    pub ao_config: AoTrimConfig,
    pub pet_mode: PetProcessMode,
    pub env_config: EnvOptimizeConfig,
    pub outline_preserving_ground_smoke: bool,
    pub enabled_bd_presets: Vec<String>,
}
impl Default for VfxStagingConfig {
    fn default() -> Self {
        Self {
            ao_config: AoTrimConfig {
                clear_screen_shake: true,
                clear_wind_events: true,
                ..Default::default()
            },
            pet_mode: PetProcessMode::SmartCulling,
            env_config: Default::default(),
            outline_preserving_ground_smoke: true,
            enabled_bd_presets: vec![],
        }
    }
}

/// Conservative veto, independent of the selected mode. This also applies to
/// the path references in AO blocks. A density floor is NOT a visibility guarantee.
pub fn protected_vfx_path(path: &str) -> bool {
    let path = path.replace('\\', "/").to_ascii_lowercase();
    [
        "monster",
        "boss",
        "enemy",
        "telegraph",
        "warning",
        "danger",
        "hazard",
        "indicator",
        "targeting",
        "marker",
        "reticle",
        "outline",
        "ground",
        "_grd",
        "/grd",
        "circle",
        "comboring",
        "radius",
        "_ring",
        "_area",
        "_zone",
        "areaofeffect",
        "aoe",
        "poison_cloud",
        "toxic_cloud",
        "caustic",
        "burning",
        "desecrat",
        "shocked",
        "chilled",
        "fissurepath",
        "oilspill",
        "beam",
        "projectile",
        "proj_",
        "_proj",
        "_head.",
        "body.",
        "_fow",
        "fogofwar",
        "cinematic",
        "_audio",
        "/audio",
        "/ui/",
        "/shared/",
        "/common/",
        "_boundary",
        "/traps/",
        "/pvp/",
    ]
    .iter()
    .any(|s| path.contains(s))
}

pub fn is_vfx_path_safe(path: &str) -> bool {
    let path = path.replace('\\', "/").to_ascii_lowercase();
    if path.len() > 400
        || path.split('/').any(|s| {
            s.is_empty()
                || s.starts_with('.')
                || s.ends_with(['.', ' '])
                || s.trim() != s
                || s.chars().any(|c| c.is_control() || ":*?\"<>|,".contains(c))
                || matches!(s.split('.').next(), Some("nul" | "con" | "aux" | "prn"))
                || (s.starts_with("com") || s.starts_with("lpt"))
                    && s.split('.')
                        .next()
                        .is_some_and(|p| p.len() == 4 && p.as_bytes()[3].is_ascii_digit())
        })
    {
        return false;
    }
    (path.starts_with(ENV) && path.ends_with(".env")
        || path.starts_with(SPELLS) && (path.ends_with(".pet") || path.ends_with(".ao")))
        && !protected_vfx_path(&path)
}

pub struct VfxSelection {
    groups: Vec<&'static VfxBdSkillPreset>,
    env: bool,
}
impl VfxSelection {
    pub fn new(cfg: &VfxStagingConfig) -> Result<Self, String> {
        if cfg.ao_config.clear_particles
            || cfg.ao_config.clear_effect_skin_mesh
            || !cfg.outline_preserving_ground_smoke
        {
            return Err("特效保护选项已更新，请重新选择方案。".into());
        }
        if matches!(cfg.pet_mode,PetProcessMode::DensityScale(s) if !(0.10..=1.).contains(&s)) {
            return Err("粒子密度应为 10%–100%。".into());
        }
        let ids: BTreeSet<_> = cfg.enabled_bd_presets.iter().collect();
        let groups: Vec<_> = list_vfx_bd_presets()
            .iter()
            .filter(|p| ids.contains(&p.id))
            .collect();
        if groups.len() != cfg.enabled_bd_presets.len() {
            return Err("技能组不存在或重复，请重新选择。".into());
        }
        let env = cfg.env_config.enabled();
        if groups.is_empty() && !env {
            return Err("请至少选择一个技能组或一项环境设置。".into());
        }
        Ok(Self { groups, env })
    }
    pub fn prefixes(&self) -> Vec<&str> {
        let mut prefixes: Vec<_> = self
            .groups
            .iter()
            .flat_map(|p| p.target_path_prefixes.iter().map(String::as_str))
            .collect();
        if self.env {
            prefixes.push(ENV);
        }
        prefixes
    }
    fn group(&self, path: &str) -> Option<&VfxBdSkillPreset> {
        self.groups
            .iter()
            .copied()
            .find(|g| g.target_path_prefixes.iter().any(|p| path.starts_with(p)))
    }
    pub fn allows(&self, normalized: &str) -> bool {
        is_vfx_path_safe(normalized)
            && (if normalized.starts_with(ENV) {
                self.env
            } else {
                self.group(normalized).is_some()
            })
    }
}

#[derive(Debug, Clone, Copy)]
struct Encoding {
    wide: bool,
    bom: bool,
}
impl Encoding {
    fn read(raw: &[u8]) -> Option<(Self, String)> {
        let wide = raw.starts_with(&[255, 254]) || (raw.len() >= 4 && raw[1] == 0 && raw[3] == 0);
        let (text, bom) = if wide {
            let body = raw.strip_prefix(&[255, 254]).unwrap_or(raw);
            if body.len() % 2 != 0 {
                return None;
            }
            (
                String::from_utf16(
                    &body
                        .chunks_exact(2)
                        .map(|c| u16::from_le_bytes([c[0], c[1]]))
                        .collect::<Vec<_>>(),
                )
                .ok()?,
                body.len() != raw.len(),
            )
        } else {
            let body = raw.strip_prefix(&[239, 187, 191]).unwrap_or(raw);
            (
                String::from_utf8(body.to_vec()).ok()?,
                body.len() != raw.len(),
            )
        };
        (!text.contains('\0')).then_some((Self { wide, bom }, text))
    }
    fn write(self, text: &str) -> Vec<u8> {
        if self.wide {
            let mut out = if self.bom { vec![255, 254] } else { vec![] };
            out.extend(text.encode_utf16().flat_map(u16::to_le_bytes));
            out
        } else {
            let mut out = if self.bom {
                vec![239, 187, 191]
            } else {
                vec![]
            };
            out.extend_from_slice(text.as_bytes());
            out
        }
    }
}

// Borrow the exact numeric tokens. Re-serializing an entire emitter would
// round unrelated floats and rewrite material expressions and line endings.
#[derive(Deserialize)]
struct GpuFile<'a> {
    #[serde(borrow)]
    gpu_emitters: Vec<Emitter<'a>>,
}
#[derive(Deserialize)]
struct Emitter<'a> {
    culling_prio: Option<&'a str>,
    culling_tag: Option<&'a str>,
    count_type: Option<&'a str>,
    use_pps: Option<bool>,
    is_persistent: Option<bool>,
    lock_to_screen: Option<bool>,
    #[serde(borrow)]
    particles_count: Option<&'a RawValue>,
    #[serde(borrow)]
    particles_count_min: Option<&'a RawValue>,
    #[serde(borrow)]
    particles_count_max: Option<&'a RawValue>,
}
fn parse_gpu(text: &str) -> Option<GpuFile<'_>> {
    // Nonzero second lines introduce legacy CPU blocks. Do not modify mixed files.
    let mut parts = text.splitn(3, '\n');
    if !matches!(parts.next()?.trim(), "version 4" | "version 5") || parts.next()?.trim() != "0" {
        return None;
    }
    serde_json::from_str(parts.next()?).ok()
}
fn scale_gpu(text: &str, mode: PetProcessMode, recommended: f32) -> Option<(String, usize)> {
    let gpu = parse_gpu(text)?;
    let mut edits = Vec::new();
    let mut edited = 0;
    for e in gpu.gpu_emitters {
        if e.culling_prio != Some("Cosmetic")
            || e.culling_tag != Some("Misc")
            || e.use_pps == Some(true)
            || e.is_persistent == Some(true)
            || e.lock_to_screen == Some(true)
        {
            continue;
        }
        let count = |raw: &RawValue| raw.get().parse::<u32>().ok();
        let fields = match (
            e.count_type,
            e.particles_count,
            e.particles_count_min,
            e.particles_count_max,
        ) {
            (None | Some("Fixed"), Some(n), None, None) => vec![n],
            // Some v4/v5 emitters omit the default count type and still
            // explicitly declare both range endpoints (e.g. lightning rods).
            (None | Some("Random"), None, Some(a), Some(b)) if count(a)? <= count(b)? => {
                vec![a, b]
            }
            _ => continue,
        };
        let peak = count(fields.last()?)?;
        let scale = match mode {
            PetProcessMode::SmartCulling if peak < 12 => continue,
            PetProcessMode::SmartCulling => 0.6,
            PetProcessMode::Recommended => recommended,
            PetProcessMode::DensityScale(s) => s,
        };
        let before = edits.len();
        for raw in fields {
            let value = count(raw)?;
            if value <= 1 {
                continue;
            }
            let new = ((value as f64 * f64::from(scale)).round() as u32).clamp(1, value);
            if new != value {
                let token = raw.get();
                let from = (token.as_ptr() as usize).checked_sub(text.as_ptr() as usize)?;
                let span = from..from.checked_add(token.len())?;
                if text.get(span.clone())? != token {
                    return None;
                }
                edits.push((span, new.to_string()));
            }
        }
        if edits.len() != before {
            edited += 1;
        }
    }
    edits.sort_by_key(|(s, _)| s.start);
    let mut out = text.to_owned();
    for (span, n) in edits.into_iter().rev() {
        out.replace_range(span, &n);
    }
    Some((out, edited))
}

// `player_environment_ao` is an animated object, not ambient occlusion.
// Some zones attach other objects here; never clear an arbitrary attachment.
fn is_weather_attachment(value: &str) -> bool {
    let path = value.replace('\\', "/").to_ascii_lowercase();
    path.starts_with("metadata/effects/weather_attachments/")
        && path.ends_with(".ao")
        && !path.contains("..")
        && !protected_vfx_path(&path)
}

// Change only declared weather settings. Preserve unknown fields and full
// precision in unrelated camera, audio and lighting values via RawValue.
fn environment(text: &str, cfg: &EnvOptimizeConfig) -> Option<(String, usize)> {
    let mut root: BTreeMap<String, &RawValue> = serde_json::from_str(text).ok()?;
    let mut changes = 0;
    for (enabled, key) in [
        (cfg.disable_screenspace_fog, "screenspace_fog"),
        (cfg.disable_clouds, "clouds"),
        (cfg.disable_rain, "rain"),
        (cfg.disable_global_illumination, "global_illumination"),
    ] {
        if enabled && root.get(key).is_some_and(|v| v.get().starts_with('{')) {
            root.remove(key);
            changes += 1;
        }
    }
    let mut edited = Vec::new();
    for (enabled, key, child) in [
        (
            cfg.disable_player_environment_ao,
            "area",
            "player_environment_ao",
        ),
        (
            cfg.disable_directional_shadows,
            "directional_light",
            "shadows_enabled",
        ),
    ] {
        if !enabled {
            continue;
        }
        let Some(raw) = root.get(key) else { continue };
        let mut sub: BTreeMap<String, &RawValue> = serde_json::from_str(raw.get()).ok()?;
        if key == "area" {
            let weather = sub
                .get(child)
                .and_then(|v| serde_json::from_str::<String>(v.get()).ok())
                .is_some_and(|v| is_weather_attachment(&v));
            if !weather {
                continue;
            }
            sub.remove(child);
        } else if sub.get(child).is_some_and(|v| v.get() == "true") {
            sub.insert(child.into(), serde_json::from_str("false").ok()?);
        } else {
            continue;
        }
        edited.push((key, serde_json::value::to_raw_value(&sub).ok()?));
        changes += 1;
    }
    if changes == 0 {
        return Some((text.into(), 0));
    }
    for (key, val) in &edited {
        root.insert((*key).into(), val);
    }
    Some((serde_json::to_string(&root).ok()?, changes))
}

#[derive(Debug, Default, Serialize)]
pub struct VfxStagingReport {
    pub processed_ao: usize,
    pub processed_pet: usize,
    pub processed_env: usize,
    pub emitters: usize,
    pub skipped_unsafe: usize,
    pub unsupported: usize,
    pub unchanged: usize,
    pub per_group: BTreeMap<String, usize>,
    pub output_files: Vec<String>,
    pub content_sha256: String,
}

/// Always compile from a verified baseline, never the previous VFX output.
pub fn compile_vfx_staging(
    extracted_files: &BTreeMap<String, Vec<u8>>,
    out_stage_dir: &Path,
    cfg: &VfxStagingConfig,
) -> Result<VfxStagingReport, String> {
    let selected = VfxSelection::new(cfg)?;
    let mut report = VfxStagingReport::default();
    for p in &selected.groups {
        report.per_group.insert(p.name.clone(), 0);
    }
    let mut hash = Sha256::new();
    let mut outputs = BTreeSet::new();
    for (vpath, raw) in extracted_files {
        let norm = vpath.replace('\\', "/").to_ascii_lowercase();
        if !selected.allows(&norm) {
            report.skipped_unsafe += 1;
            continue;
        }
        if !outputs.insert(norm.clone()) {
            return Err("特效资源路径重复，请重新预检。".into());
        }
        let Some((enc, text)) = Encoding::read(raw) else {
            report.unsupported += 1;
            continue;
        };
        let group = selected.group(&norm);
        let result = if let Some(g) = group {
            if norm.ends_with(".ao") {
                trim_ao_v3(&norm, &text, &cfg.ao_config).ok()
            } else {
                scale_gpu(&text, cfg.pet_mode, g.recommended_density)
            }
        } else {
            environment(&text, &cfg.env_config)
        };
        let Some((out, n)) = result else {
            report.unsupported += 1;
            continue;
        };
        if n == 0 || text == out {
            report.unchanged += 1;
            continue;
        }
        if let Some(g) = group {
            *report.per_group.entry(g.name.clone()).or_default() += 1;
            if norm.ends_with(".pet") {
                report.processed_pet += 1;
                report.emitters += n;
            } else {
                report.processed_ao += 1;
            }
        } else {
            report.processed_env += 1;
        }
        let bytes = enc.write(&out);
        hash.update(Sha256::digest(norm.as_bytes()));
        hash.update(Sha256::digest(raw));
        hash.update(Sha256::digest(&bytes));
        let dst = out_stage_dir.join(&norm);
        fs::create_dir_all(dst.parent().ok_or("特效暂存目录无效")?).map_err(|e| e.to_string())?;
        fs::write(&dst, &bytes).map_err(|e| format!("特效暂存写入失败：{e}"))?;
        report.output_files.push(norm);
    }
    report.content_sha256 = format!("{:x}", hash.finalize());
    Ok(report)
}
