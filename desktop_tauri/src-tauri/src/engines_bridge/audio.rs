//! Local voice catalogue & user custom drop-sound library.
//! Preview and installation deliberately share the exact same lookup and validation,
//! including both the 5 bundled voice packs (`PoE2Lab_<pack>/...`) and user-imported
//! custom audio files (`PoE2Lab_Custom/<safe_name>.<mp3|wav|ogg>`).
use super::{find_resource_dir, get_voice_manifest};
use base64::Engine as _;
use poe2lab_engines::filter_engine::{
    is_valid_custom_sound_filename, is_voice_pack, voice_cue_filename,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

const MAX_CLIP_BYTES: u64 = 1024 * 1024;
const MAX_CUSTOM_CLIP_BYTES: u64 = 5 * 1024 * 1024;
const CUSTOM_SOUND_PREFIX: &str = "PoE2Lab_Custom/";
const CUSTOM_MANIFEST_FILE: &str = "manifest.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub(super) struct CustomSoundEntry {
    pub filename: String,
    pub label: String,
    pub ext: String,
    pub size_bytes: u64,
    pub voice_file: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
struct CustomSoundManifest {
    #[serde(default)]
    sounds: Vec<CustomSoundEntry>,
}

fn is_link(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return true;
        } // FILE_ATTRIBUTE_REPARSE_POINT
    }
    meta.is_symlink()
}

fn ordinary_dir(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|meta| meta.is_dir() && !is_link(&meta))
}

pub(super) fn get_voice_pack_dir(pack: &str) -> Option<PathBuf> {
    if !is_voice_pack(pack) {
        return None;
    }
    let path = find_resource_dir(&format!("voice_packs/{pack}"))?;
    (ordinary_dir(&path) && ordinary_dir(path.parent()?)).then_some(path)
}

/// Only IDs, manifest filenames, or the exact installed path for this pack.
/// Never pass the client-provided string to file APIs.
fn resolve_cue<'a>(pack: &str, raw: &'a str) -> Result<(&'a str, &'static str), String> {
    match pack {
        "builtin" | "" => return Err("游戏内置音效没有本地录音，请在游戏中试听".into()),
        "none" => return Err("当前已关闭提示音".into()),
        _ if !is_voice_pack(pack) => return Err("未识别的语音包".into()),
        _ => {}
    }
    let prefix = format!("PoE2Lab_{pack}/");
    let name = raw.strip_prefix(&prefix).unwrap_or(raw);
    let id = name
        .strip_suffix(".mp3")
        .or_else(|| name.strip_suffix(".MP3"))
        .unwrap_or(name);
    let file = voice_cue_filename(id).ok_or("请选择语音包中的有效语句")?;
    if raw != name && file != name {
        return Err("语音路径与所选语音包不匹配".into());
    }
    Ok((id, file))
}

fn read_clip(path: &Path) -> Result<Vec<u8>, String> {
    let meta = fs::symlink_metadata(path).map_err(|_| "所选语句缺少 MP3 文件")?;
    if is_link(&meta) || !meta.is_file() || meta.len() > MAX_CLIP_BYTES {
        return Err("不是有效的本地语音文件".into());
    }
    let mut bytes = Vec::with_capacity(meta.len() as usize);
    fs::File::open(path)
        .map_err(|_| "打开语音文件失败")?
        .take(MAX_CLIP_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "读取语音文件失败")?;
    // Skip the optional ID3v2 tag, whose size uses four 7-bit bytes.
    let offset = if bytes.starts_with(b"ID3") {
        let tag = bytes.get(6..10).ok_or("语音文件不完整")?;
        10 + tag
            .iter()
            .fold(0usize, |n, &b| (n << 7) | (b & 127) as usize)
    } else {
        0
    };
    if bytes.len() as u64 != meta.len()
        || bytes.len() < offset + 4
        || bytes[offset] != 0xff
        || bytes[offset + 1] & 0xe6 != 0xe2
    {
        return Err("语音文件缺失或格式错误".into());
    }
    Ok(bytes)
}

pub(super) fn audition(pack: &str, cue: &str) -> Result<Value, String> {
    let (id, file) = resolve_cue(pack, cue)?;
    let dir = get_voice_pack_dir(pack).ok_or("语音包尚未安装")?;
    let bytes = read_clip(&dir.join(file))?;
    let data = base64::engine::general_purpose::STANDARD.encode(&bytes);
    Ok(json!({
        "ok": true, "pack_id": pack, "cue_id": id, "file": file,
        "voice_file": format!("PoE2Lab_{pack}/{file}"),
        "mime": "audio/mpeg", "data_url": format!("data:audio/mpeg;base64,{data}"),
        "label_cn": get_voice_manifest()["cues"][id]["label_cn"].as_str().unwrap_or(id),
        "size_bytes": bytes.len()
    }))
}

/// Extract only our namespaced cues from real directives, never arbitrary
/// paths from comments, BaseType arguments or third-party audio references.
pub(super) fn filter_references(text: &str) -> Vec<String> {
    let mut refs = BTreeSet::new();
    for rule in poe2lab_engines::filter_engine::parse_filter_rules(text) {
        for (_, keyword, args) in rule.style_lines {
            if !matches!(
                keyword.as_str(),
                "CustomAlertSoundOptional" | "CustomAlertSound"
            ) {
                continue;
            }
            if let Some(name) = args
                .first()
                .filter(|s| s.starts_with("PoE2Lab_") && s.contains('/'))
            {
                refs.insert(name.to_owned());
            }
        }
    }
    refs.into_iter().collect()
}

fn custom_sound_store_dir() -> PathBuf {
    crate::config::get_data_dir().join("custom_filter_sounds")
}

fn mime_for_ext(ext: &str) -> &'static str {
    match ext {
        "wav" => "audio/wav",
        "ogg" => "audio/ogg",
        _ => "audio/mpeg",
    }
}

fn validate_audio_bytes(ext: &str, bytes: &[u8]) -> Result<(), String> {
    match ext {
        "mp3" => {
            let offset = if bytes.starts_with(b"ID3") {
                let tag = bytes.get(6..10).ok_or("MP3 文件不完整")?;
                10 + tag
                    .iter()
                    .fold(0usize, |n, &b| (n << 7) | (b & 127) as usize)
            } else {
                0
            };
            if bytes.len() < offset + 4
                || bytes[offset] != 0xff
                || bytes[offset + 1] & 0xe6 != 0xe2
            {
                return Err("不是有效的 MP3 音频文件".into());
            }
            Ok(())
        }
        "wav" => {
            if bytes.len() < 12 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
                return Err("不是有效的 WAV 音频文件".into());
            }
            Ok(())
        }
        "ogg" => {
            if bytes.len() < 4 || &bytes[0..4] != b"OggS" {
                return Err("不是有效的 OGG 音频文件".into());
            }
            Ok(())
        }
        _ => Err("仅支持 .mp3 / .wav / .ogg 格式的自定义掉落音效".into()),
    }
}

fn read_custom_clip_at(path: &Path, ext: &str) -> Result<Vec<u8>, String> {
    let meta = fs::symlink_metadata(path).map_err(|_| "未找到该自定义音效文件")?;
    if is_link(&meta) || !meta.is_file() || meta.len() == 0 || meta.len() > MAX_CUSTOM_CLIP_BYTES {
        return Err("自定义音效文件大小需在 1B ~ 5MB 之间，且不能为快捷方式/链接".into());
    }
    let mut bytes = Vec::with_capacity(meta.len() as usize);
    fs::File::open(path)
        .map_err(|_| "打开自定义音效文件失败")?
        .take(MAX_CUSTOM_CLIP_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "读取自定义音效文件失败")?;
    if bytes.len() as u64 != meta.len() {
        return Err("自定义音效文件读取长度不一致".into());
    }
    validate_audio_bytes(ext, &bytes)?;
    Ok(bytes)
}

fn sanitize_custom_filename(orig_name: &str, ext: &str, content_bytes: &[u8]) -> String {
    let raw_stem = orig_name
        .rsplit_once('.')
        .map(|(s, _)| s)
        .unwrap_or(orig_name);
    let mut slug = String::new();
    let mut last_under = false;
    for ch in raw_stem.chars() {
        let low = ch.to_ascii_lowercase();
        if low.is_ascii_alphanumeric() {
            slug.push(low);
            last_under = false;
        } else if !last_under && !slug.is_empty() {
            slug.push('_');
            last_under = true;
        }
        if slug.len() >= 36 {
            break;
        }
    }
    let slug = slug.trim_matches('_').to_string();
    let hash = format!("{:x}", Sha256::digest(content_bytes));
    let short_hash = &hash[..8];
    let stem = if slug.is_empty() || !slug.as_bytes()[0].is_ascii_alphanumeric() {
        format!("custom_{short_hash}")
    } else {
        format!("{slug}_{short_hash}")
    };
    format!("{stem}.{ext}")
}

fn load_custom_manifest(store_dir: &Path) -> CustomSoundManifest {
    let mut manifest: CustomSoundManifest = fs::read_to_string(store_dir.join(CUSTOM_MANIFEST_FILE))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    let mut seen = BTreeSet::new();
    manifest.sounds.retain(|e| {
        if !is_valid_custom_sound_filename(&e.filename) || !seen.insert(e.filename.clone()) {
            return false;
        }
        store_dir.join(&e.filename).is_file()
    });
    // Also discover any valid files placed directly in store_dir not yet in manifest.
    if let Ok(entries) = fs::read_dir(store_dir) {
        for ent in entries.flatten() {
            let p = ent.path();
            if !p.is_file() {
                continue;
            }
            let Some(fname) = p.file_name().and_then(|n| n.to_str()) else {
                continue;
            };
            if !is_valid_custom_sound_filename(fname) || !seen.insert(fname.to_owned()) {
                continue;
            }
            let ext = fname.rsplit_once('.').map(|(_, e)| e).unwrap_or("mp3");
            let size = ent.metadata().map(|m| m.len()).unwrap_or(0);
            manifest.sounds.push(CustomSoundEntry {
                filename: fname.to_owned(),
                label: fname.to_owned(),
                ext: ext.to_owned(),
                size_bytes: size,
                voice_file: format!("{CUSTOM_SOUND_PREFIX}{fname}"),
            });
        }
    }
    manifest.sounds.sort_by(|a, b| a.label.cmp(&b.label).then(a.filename.cmp(&b.filename)));
    manifest
}

fn save_custom_manifest(store_dir: &Path, manifest: &CustomSoundManifest) -> Result<(), String> {
    fs::create_dir_all(store_dir).map_err(|e| format!("创建自定义音效目录失败：{e}"))?;
    let body = serde_json::to_string_pretty(manifest).map_err(|e| e.to_string())?;
    let mut tmp = tempfile::NamedTempFile::new_in(store_dir).map_err(|_| "创建清单临时文件失败")?;
    tmp.write_all(body.as_bytes()).map_err(|_| "写入音效清单失败")?;
    tmp.persist(store_dir.join(CUSTOM_MANIFEST_FILE))
        .map_err(|_| "保存音效清单失败")?;
    Ok(())
}

pub(super) fn list_custom_sounds_in(store_dir: &Path) -> Result<Value, String> {
    let manifest = load_custom_manifest(store_dir);
    Ok(json!({
        "ok": true,
        "store_dir": store_dir.to_string_lossy(),
        "sounds": manifest.sounds,
    }))
}

pub(super) fn list_custom_sounds() -> Result<Value, String> {
    list_custom_sounds_in(&custom_sound_store_dir())
}

pub(super) fn import_custom_sound_in(
    store_dir: &Path,
    src_path: &Path,
    label_override: Option<&str>,
) -> Result<Value, String> {
    let ext = src_path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .ok_or("请选择 .mp3 / .wav / .ogg 音频文件")?;
    if !matches!(ext.as_str(), "mp3" | "wav" | "ogg") {
        return Err("仅支持 .mp3 / .wav / .ogg 格式的自定义掉落音效".into());
    }
    let bytes = read_custom_clip_at(src_path, &ext)?;
    let orig_name = src_path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("custom_sound");
    let filename = sanitize_custom_filename(orig_name, &ext, &bytes);
    if !is_valid_custom_sound_filename(&filename) {
        return Err("无法生成合法的自定义音效文件名".into());
    }
    let display_label = label_override
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(orig_name)
        .chars()
        .take(64)
        .collect::<String>();

    fs::create_dir_all(store_dir).map_err(|e| format!("创建自定义音效目录失败：{e}"))?;
    if !ordinary_dir(store_dir) {
        return Err("自定义音效目录不能为符号链接".into());
    }
    let target = store_dir.join(&filename);
    let mut tmp = tempfile::NamedTempFile::new_in(store_dir).map_err(|_| "创建音效临时文件失败")?;
    tmp.write_all(&bytes).map_err(|_| "写入自定义音效失败")?;
    tmp.persist(&target).map_err(|_| "保存自定义音效失败")?;
    if read_custom_clip_at(&target, &ext)? != bytes {
        return Err("自定义音效回读校验失败".into());
    }

    let entry = CustomSoundEntry {
        filename: filename.clone(),
        label: display_label,
        ext,
        size_bytes: bytes.len() as u64,
        voice_file: format!("{CUSTOM_SOUND_PREFIX}{filename}"),
    };
    let mut manifest = load_custom_manifest(store_dir);
    manifest.sounds.retain(|s| s.filename != entry.filename);
    manifest.sounds.push(entry.clone());
    manifest.sounds.sort_by(|a, b| a.label.cmp(&b.label).then(a.filename.cmp(&b.filename)));
    save_custom_manifest(store_dir, &manifest)?;

    Ok(json!({
        "ok": true,
        "sound": entry,
        "sounds": manifest.sounds,
    }))
}

pub(super) fn import_custom_sound(src_path: &Path, label_override: Option<&str>) -> Result<Value, String> {
    import_custom_sound_in(&custom_sound_store_dir(), src_path, label_override)
}

pub(super) fn delete_custom_sound_in(store_dir: &Path, raw_name: &str) -> Result<Value, String> {
    let fname = raw_name.strip_prefix(CUSTOM_SOUND_PREFIX).unwrap_or(raw_name);
    if !is_valid_custom_sound_filename(fname) {
        return Err("无效的自定义音效文件名".into());
    }
    let target = store_dir.join(fname);
    if target.is_file() {
        fs::remove_file(&target).map_err(|e| format!("删除自定义音效失败：{e}"))?;
    }
    let mut manifest = load_custom_manifest(store_dir);
    manifest.sounds.retain(|s| s.filename != fname);
    save_custom_manifest(store_dir, &manifest)?;
    Ok(json!({
        "ok": true,
        "deleted": fname,
        "sounds": manifest.sounds,
    }))
}

pub(super) fn delete_custom_sound(raw_name: &str) -> Result<Value, String> {
    delete_custom_sound_in(&custom_sound_store_dir(), raw_name)
}

pub(super) fn audition_custom_sound_in(store_dir: &Path, raw_name: &str) -> Result<Value, String> {
    let fname = raw_name.strip_prefix(CUSTOM_SOUND_PREFIX).unwrap_or(raw_name);
    if !is_valid_custom_sound_filename(fname) {
        return Err("无效的自定义音效名称".into());
    }
    let ext = fname.rsplit_once('.').map(|(_, e)| e).unwrap_or("mp3");
    let bytes = read_custom_clip_at(&store_dir.join(fname), ext)?;
    let mime = mime_for_ext(ext);
    let data = base64::engine::general_purpose::STANDARD.encode(&bytes);
    let manifest = load_custom_manifest(store_dir);
    let label = manifest
        .sounds
        .iter()
        .find(|s| s.filename == fname)
        .map(|s| s.label.clone())
        .unwrap_or_else(|| fname.to_owned());
    Ok(json!({
        "ok": true,
        "filename": fname,
        "label": label,
        "voice_file": format!("{CUSTOM_SOUND_PREFIX}{fname}"),
        "mime": mime,
        "data_url": format!("data:{mime};base64,{data}"),
        "size_bytes": bytes.len(),
    }))
}

pub(super) fn audition_custom_sound(raw_name: &str) -> Result<Value, String> {
    audition_custom_sound_in(&custom_sound_store_dir(), raw_name)
}

type OwnedClip = (String, String, Vec<u8>); // (filename, ext, bytes)

// Validate all names first, then all recordings, before creating directories.
// Paths in the plan are reconstructed from trusted pack/custom identifiers.
fn load_referenced_with_custom_dir(
    paths: &[String],
    custom_dir: &Path,
) -> Result<(BTreeMap<String, Vec<OwnedClip>>, usize), String> {
    let mut pack_groups: BTreeMap<String, BTreeSet<&'static str>> = BTreeMap::new();
    let mut custom_files: BTreeSet<String> = BTreeSet::new();

    for path in paths {
        if let Some(fname) = path.strip_prefix(CUSTOM_SOUND_PREFIX) {
            if !is_valid_custom_sound_filename(fname) {
                return Err(format!("自定义音效路径不合法：{path}"));
            }
            custom_files.insert(fname.to_owned());
            continue;
        }
        let (pack, _) = path
            .strip_prefix("PoE2Lab_")
            .and_then(|s| s.split_once('/'))
            .ok_or("不是工作台的语音文件")?;
        let (_, filename) = resolve_cue(pack, path)?;
        pack_groups.entry(pack.to_owned()).or_default().insert(filename);
    }

    let mut loaded: BTreeMap<String, Vec<OwnedClip>> = BTreeMap::new();
    let mut total = 0usize;

    for (pack, filenames) in pack_groups {
        let src = get_voice_pack_dir(&pack).ok_or("未找到语音包资源目录")?;
        let mut clips = Vec::with_capacity(filenames.len());
        for file in filenames {
            clips.push((file.to_owned(), "mp3".to_owned(), read_clip(&src.join(file))?));
        }
        total += clips.len();
        loaded.insert(format!("PoE2Lab_{pack}"), clips);
    }

    if !custom_files.is_empty() {
        let mut clips = Vec::with_capacity(custom_files.len());
        for fname in custom_files {
            let ext = fname
                .rsplit_once('.')
                .map(|(_, e)| e.to_owned())
                .unwrap_or_else(|| "mp3".to_owned());
            let bytes = read_custom_clip_at(&custom_dir.join(&fname), &ext)
                .map_err(|_| format!("自定义音效「{fname}」未找到或已损坏，请重新导入。"))?;
            clips.push((fname, ext, bytes));
        }
        total += clips.len();
        loaded.insert("PoE2Lab_Custom".to_owned(), clips);
    }

    Ok((loaded, total))
}

pub(super) fn check_referenced(paths: &[String]) -> Result<(), String> {
    load_referenced_with_custom_dir(paths, &custom_sound_store_dir()).map(|_| ())
}

pub(super) fn deploy_referenced_with_custom_dir(
    paths: &[String],
    dest_root: &Path,
    custom_dir: &Path,
) -> Result<usize, String> {
    let (groups, _) = load_referenced_with_custom_dir(paths, custom_dir)?;
    let mut count = 0;
    for (subdir, clips) in groups {
        count += write_owned_clips(&dest_root.join(&subdir), &clips)?;
    }
    Ok(count)
}

pub(super) fn deploy_referenced(paths: &[String], dir: &Path) -> Result<usize, String> {
    deploy_referenced_with_custom_dir(paths, dir, &custom_sound_store_dir())
}

/// Full-pack verification is only for the catalogue tests. Normal deployment
/// copies only active phrases and never deletes files used by other presets.
#[cfg(test)]
pub(super) fn copy_voice_pack_mp3s(pack: &str, dest: &Path) -> Result<usize, String> {
    if matches!(pack, "" | "none" | "builtin") {
        return Ok(0);
    }
    let cues = get_voice_manifest()["cues"]
        .as_object()
        .ok_or("语音目录缺失")?;
    let paths: Vec<_> = cues
        .keys()
        .map(|id| format!("PoE2Lab_{pack}/{id}.mp3"))
        .collect();
    let (groups, _) = load_referenced_with_custom_dir(&paths, &custom_sound_store_dir())?;
    let subdir = format!("PoE2Lab_{pack}");
    write_owned_clips(dest, groups.get(&subdir).ok_or("语音目录为空")?)
}

fn write_owned_clips(dest: &Path, clips: &[OwnedClip]) -> Result<usize, String> {
    fs::create_dir_all(dest).map_err(|_| "创建语音目录失败")?;
    if !ordinary_dir(dest) {
        return Err("请选择常规本地语音目录".into());
    }
    for (file, ext, source) in clips {
        let path = dest.join(file);
        let matches_existing = if ext == "mp3" && source.len() as u64 <= MAX_CLIP_BYTES {
            read_clip(&path).is_ok_and(|current| current == *source)
        } else {
            read_custom_clip_at(&path, ext).is_ok_and(|current| current == *source)
        };
        if matches_existing {
            continue;
        }
        let mut tmp = tempfile::NamedTempFile::new_in(dest).map_err(|_| "创建语音临时文件失败")?;
        tmp.write_all(source).map_err(|_| "写入语音文件失败")?;
        tmp.persist(&path).map_err(|_| "保存语音文件失败")?;
        let verified = read_custom_clip_at(&path, ext)?;
        if verified != *source {
            return Err("语音文件回读校验失败，请检查安装目录".into());
        }
    }
    Ok(clips.len())
}

#[cfg(test)]
mod tests {
    use super::super::{
        build_preview_tiers, remap_compiled_voice_cues_to_mp3, scope_filter_voices,
    };
    use super::*;
    use poe2lab_engines::filter_engine::{
        compile_official_filter, import_external_filter, parse_filter_rules, simulate_drop,
        CompiledFilterResult, FilterAppearanceConfig, FilterCompileRequest, FilterPresetId,
        FilterThemeId, ImportUpgradeOptions, MarketRates,
    };

    #[test]
    fn audition_requires_pack_and_cue_allowlists() {
        for (pack, cue) in [
            ("builtin", "poe2lab_divine"),
            ("none", "poe2lab_divine"),
            ("unknown", "poe2lab_divine"),
            ("../xinglan_sweet", "poe2lab_divine"),
            ("xinglan_sweet", "poe2lab_not_a_cue"),
            ("xinglan_sweet", "../poe2lab_divine.mp3"),
            ("xinglan_sweet", r"D:\poe2lab_divine.mp3"),
            ("xinglan_sweet", "poe2lab_divine.mp3.mp3"),
            ("xinglan_sweet", "PoE2Lab_nuomi_cute/poe2lab_divine.mp3"),
            (
                "xinglan_sweet",
                "PoE2Lab_xinglan_sweet/../poe2lab_divine.mp3",
            ),
        ] {
            assert!(audition(pack, cue).is_err());
        }
    }

    #[test]
    fn preview_compile_and_pack_switch_keep_selected_tier_cues() {
        let mut req = FilterCompileRequest {
            preset: FilterPresetId::SpeedFarm,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates: MarketRates::default(),
            custom_rules: vec![],
        };
        req.appearance
            .tiers
            .get_mut("t0_mirror_divine")
            .unwrap()
            .sound_choice = "poe2lab_salvage".into();
        req.appearance
            .tiers
            .get_mut("t2_chaos")
            .unwrap()
            .sound_choice = "none".into();
        let builtin = req.appearance.tiers.get_mut("t3_exalt").unwrap();
        builtin.sound_choice = "builtin".into();
        builtin.builtin_sound_id = Some(9);
        for pack in ["xinglan_sweet", "nuomi_cute"] {
            req.appearance.voice_pack_id = pack.into();
            let mut compiled = compile_official_filter(&req);
            remap_compiled_voice_cues_to_mp3(&mut compiled);
            scope_filter_voices(&mut compiled, pack);
            let expected = format!("PoE2Lab_{pack}/poe2lab_salvage.mp3");
            assert!(compiled.required_voice_files.contains(&expected));
            assert!(compiled.required_voice_files.len() > 1);
            assert!(compiled
                .required_voice_files
                .iter()
                .all(|f| f.starts_with(&format!("PoE2Lab_{pack}/"))));
            assert!(!compiled.filter_text.contains(".wav"));
            let rules = parse_filter_rules(&compiled.filter_text);
            for name in ["Divine Orb", "Mirror of Kalandra"] {
                let rule = rules
                    .iter()
                    .find(|rule| {
                        rule.conditions
                            .iter()
                            .any(|c| c.tokens.iter().any(|s| s == name))
                    })
                    .unwrap();
                assert!(rule.raw_lines.join("\n").contains(&expected));
            }
            let preview = build_preview_tiers(&req);
            assert_eq!(preview[0]["voice_file"], expected);
            assert_eq!(preview[0]["voice_cue"], "poe2lab_salvage");
            assert_eq!(preview[0]["audition_available"], true);
            assert!(preview[2]["voice_file"].is_null() && preview[2]["builtin_sound_id"].is_null());
            assert_eq!(preview[3]["builtin_sound_id"], 9);
            assert_eq!(preview[3]["audition_available"], false);
        }
        req.appearance.sound_volume = 0;
        assert!(build_preview_tiers(&req)
            .iter()
            .all(|t| t["voice_file"].is_null() && t["builtin_sound_id"].is_null()));
        let compiled = compile_official_filter(&req);
        assert!(
            compiled.required_voice_files.is_empty()
                && !compiled.filter_text.contains("AlertSound")
        );
    }

    #[test]
    fn mixed_voices_scope_preview_compile_and_simulate_without_collisions() {
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        cfg.tiers.get_mut("t0_mirror_divine").unwrap().sound_choice = "poe2lab_salvage".into();
        cfg.tiers.get_mut("t1_high_div").unwrap().sound_pack = "feiyue_mature".into();
        let chaos = cfg.tiers.get_mut("t2_chaos").unwrap();
        chaos.sound_pack = "nuomi_cute".into();
        chaos.sound_choice = "poe2lab_salvage".into();
        let req = FilterCompileRequest {
            preset: FilterPresetId::Campaign,
            appearance: cfg,
            rates: MarketRates::default(),
            custom_rules: vec![],
        };
        let mut compiled = compile_official_filter(&req);
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        scope_filter_voices(&mut compiled, "xinglan_sweet");
        let preview = build_preview_tiers(&req);
        assert_eq!(preview[0]["sound_pack"], "xinglan_sweet");
        assert_eq!(preview[1]["sound_pack"], "feiyue_mature");
        assert_eq!(preview[2]["sound_pack"], "nuomi_cute");
        assert!(compiled
            .required_voice_files
            .iter()
            .any(|s| s.starts_with("PoE2Lab_feiyue_mature/")));
        assert!(!compiled.filter_text.contains(".wav"));
        assert_eq!(
            compiled.required_voice_files,
            filter_references(&compiled.filter_text)
        );
        check_referenced(&compiled.required_voice_files).unwrap();
        for (tier, name) in [(0, "Divine Orb"), (2, "Chaos Orb")] {
            let item = serde_json::from_value(json!({
                "base_type": name, "class": "Stackable Currency", "rarity": "Normal"
            }))
            .unwrap();
            let hit = simulate_drop(&compiled.filter_text, &item);
            let expected = preview[tier]["voice_file"].as_str().unwrap();
            assert!(expected.ends_with("/poe2lab_salvage.mp3"));
            assert!(hit.alert_sound.unwrap().contains(expected));
        }
    }

    #[test]
    fn imported_mix_installs_only_live_cues_and_preserves_previous_presets() {
        let mut cfg = FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold);
        for (tier, pack) in [
            ("t0_mirror_divine", "nuomi_cute"),
            ("t2_chaos", "feiyue_mature"),
        ] {
            let style = cfg.tiers.get_mut(tier).unwrap();
            style.sound_pack = pack.into();
            style.sound_choice = "poe2lab_salvage".into();
        }
        cfg.tiers.get_mut("t3_exalt").unwrap().sound_pack = "shuangyu_anchor".into();
        let opts = ImportUpgradeOptions {
            restyle_appearance: Some(cfg),
            ..Default::default()
        };
        let report = import_external_filter(
            b"Show\n BaseType \"Divine Orb\"\nShow\n BaseType \"Chaos Orb\"\nShow\n BaseType \"Exalted Orb\"\n",
            "sample.filter", &opts,
        ).unwrap();
        let mut compiled = CompiledFilterResult {
            preset: FilterPresetId::Campaign,
            theme: FilterThemeId::ObsidianGold,
            filter_text: report.upgraded_filter_text,
            rule_count: report.total_rules,
            required_voice_files: vec![],
            dynamic_cutoff_exalted: 0.0,
        };
        remap_compiled_voice_cues_to_mp3(&mut compiled);
        scope_filter_voices(&mut compiled, "xinglan_sweet");
        let tmp = tempfile::tempdir().unwrap();
        let active = filter_references(&compiled.filter_text);
        assert_eq!(active.len(), 3);
        assert_eq!(deploy_referenced(&active, tmp.path()).unwrap(), 3);
        let first = tmp.path().join("PoE2Lab_nuomi_cute/poe2lab_salvage.mp3");
        let other = tmp.path().join("PoE2Lab_feiyue_mature/poe2lab_salvage.mp3");
        assert_ne!(fs::read(&first).unwrap(), fs::read(&other).unwrap());
        assert!(tmp
            .path()
            .join("PoE2Lab_shuangyu_anchor/poe2lab_exalt.mp3")
            .is_file());
        assert!(!tmp.path().join("PoE2Lab_xinglan_sweet").exists());
        assert!(!tmp
            .path()
            .join("PoE2Lab_nuomi_cute/poe2lab_divine.mp3")
            .exists());

        // Saving the filtered-down rules does not remove an earlier preset's files.
        let only_first =
            "Show\n CustomAlertSoundOptional \"PoE2Lab_nuomi_cute/poe2lab_salvage.mp3\" 100\n";
        let edited = format!("{only_first}{only_first}# CustomAlertSoundOptional \"PoE2Lab_fake/f.mp3\" 10\nShow\n CustomAlertSoundOptional \"third/clip.mp3\" 100\n");
        let remaining = filter_references(&edited);
        assert_eq!(deploy_referenced(&remaining, tmp.path()).unwrap(), 1);
        assert!(other.is_file());
        assert!(!tmp.path().join("third").exists());
        let invalid = vec![
            "PoE2Lab_xinglan_sweet/poe2lab_divine.mp3".to_string(),
            "PoE2Lab_nuomi_cute/../poe2lab_mirror.mp3".to_string(),
        ];
        assert!(deploy_referenced(&invalid, tmp.path()).is_err());
        assert!(!tmp.path().join("PoE2Lab_xinglan_sweet").exists());
    }

    #[test]
    fn audition_matches_all_560_installed_files_and_restores_damaged_clip() {
        let tmp = tempfile::tempdir().unwrap();
        let manifest = get_voice_manifest();
        let mut count = 0;
        let mut unique = std::collections::HashSet::new();
        for pack in manifest["packs"].as_array().unwrap() {
            let pack = pack["id"].as_str().unwrap();
            let dir = tmp.path().join(format!("PoE2Lab_{pack}"));
            assert_eq!(copy_voice_pack_mp3s(pack, &dir).unwrap(), 112);
            for cue in manifest["cues"].as_object().unwrap().keys() {
                let rel = format!("PoE2Lab_{pack}/{cue}.mp3");
                let result = audition(pack, &rel).unwrap();
                let payload = result["data_url"]
                    .as_str()
                    .unwrap()
                    .strip_prefix("data:audio/mpeg;base64,")
                    .unwrap();
                let bytes = base64::engine::general_purpose::STANDARD
                    .decode(payload)
                    .unwrap();
                assert_eq!(result["cue_id"], cue.as_str());
                assert_eq!(result["voice_file"], rel);
                assert_eq!(fs::read(tmp.path().join(&rel)).unwrap(), bytes);
                if cue == "poe2lab_salvage" {
                    unique.insert(bytes);
                }
                count += 1;
            }
        }
        assert_eq!((count, unique.len()), (560, 5));
        let dir = tmp.path().join("PoE2Lab_xinglan_sweet");
        let path = dir.join("poe2lab_salvage.mp3");
        let expected = fs::read(&path).unwrap();
        fs::write(&path, b"invalid").unwrap();
        copy_voice_pack_mp3s("xinglan_sweet", &dir).unwrap();
        assert_eq!(fs::read(&path).unwrap(), expected);
    }

    #[test]
    fn custom_sound_import_list_audition_deploy_and_security_guards() {
        let store = tempfile::tempdir().unwrap();
        let src_dir = tempfile::tempdir().unwrap();
        let game_docs = tempfile::tempdir().unwrap();

        // Valid minimal WAV & OGG & MP3 buffers
        let wav_path = src_dir.path().join("出神圣大货.wav");
        let wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00data\x00\x00\x00\x00".to_vec();
        fs::write(&wav_path, &wav_bytes).unwrap();

        let ogg_path = src_dir.path().join("My Alert!.ogg");
        let ogg_bytes = b"OggS\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00fakeoggpayload".to_vec();
        fs::write(&ogg_path, &ogg_bytes).unwrap();

        // Invalid extension & invalid magic bytes must fail closed
        let fake_exe = src_dir.path().join("bad.exe");
        fs::write(&fake_exe, b"MZfake").unwrap();
        assert!(import_custom_sound_in(store.path(), &fake_exe, None).is_err());

        let fake_wav = src_dir.path().join("corrupt.wav");
        fs::write(&fake_wav, b"NOT_A_WAV_FILE_AT_ALL").unwrap();
        assert!(import_custom_sound_in(store.path(), &fake_wav, None).is_err());

        // Import Chinese-named WAV and space-named OGG
        let imp1 = import_custom_sound_in(store.path(), &wav_path, None).unwrap();
        let fname1 = imp1["sound"]["filename"].as_str().unwrap().to_owned();
        let vfile1 = imp1["sound"]["voice_file"].as_str().unwrap().to_owned();
        assert!(is_valid_custom_sound_filename(&fname1));
        assert!(vfile1.starts_with("PoE2Lab_Custom/"));
        assert_eq!(imp1["sound"]["label"], "出神圣大货.wav");

        let imp2 = import_custom_sound_in(store.path(), &ogg_path, Some("自定义金光")).unwrap();
        let fname2 = imp2["sound"]["filename"].as_str().unwrap().to_owned();
        let vfile2 = imp2["sound"]["voice_file"].as_str().unwrap().to_owned();
        assert!(fname2.starts_with("my_alert_") && fname2.ends_with(".ogg"));
        assert_eq!(imp2["sound"]["label"], "自定义金光");

        // List returns both
        let listed = list_custom_sounds_in(store.path()).unwrap();
        assert_eq!(listed["sounds"].as_array().unwrap().len(), 2);

        // Audition returns valid data URL matching original bytes
        let aud = audition_custom_sound_in(store.path(), &vfile1).unwrap();
        assert_eq!(aud["mime"], "audio/wav");
        let b64 = aud["data_url"]
            .as_str()
            .unwrap()
            .strip_prefix("data:audio/wav;base64,")
            .unwrap();
        assert_eq!(base64::engine::general_purpose::STANDARD.decode(b64).unwrap(), wav_bytes);

        // Path traversal rejected in audition, delete, and deploy
        for bad in ["../a.wav", "PoE2Lab_Custom/../a.wav", "a/b.mp3", "bad space.mp3", "test.txt"] {
            assert!(audition_custom_sound_in(store.path(), bad).is_err());
            assert!(delete_custom_sound_in(store.path(), bad).is_err());
        }
        assert!(deploy_referenced_with_custom_dir(
            &["PoE2Lab_Custom/../evil.wav".into()],
            game_docs.path(),
            store.path()
        )
        .is_err());

        // Filter reference extraction + deployment into PoE2Lab_Custom/
        let filter_txt = format!(
            "Show\n    BaseType == \"Divine Orb\"\n    CustomAlertSoundOptional \"{vfile1}\" 260\n\nShow\n    BaseType == \"Mirror of Kalandra\"\n    CustomAlertSound \"{vfile2}\" 300\n"
        );
        let refs = filter_references(&filter_txt);
        assert_eq!(refs.len(), 2);
        assert_eq!(
            deploy_referenced_with_custom_dir(&refs, game_docs.path(), store.path()).unwrap(),
            2
        );
        assert_eq!(fs::read(game_docs.path().join(&vfile1)).unwrap(), wav_bytes);
        assert_eq!(fs::read(game_docs.path().join(&vfile2)).unwrap(), ogg_bytes);

        // Delete removes file and updates manifest
        let del = delete_custom_sound_in(store.path(), &fname1).unwrap();
        assert_eq!(del["sounds"].as_array().unwrap().len(), 1);
        assert!(!store.path().join(&fname1).exists());
    }
}
