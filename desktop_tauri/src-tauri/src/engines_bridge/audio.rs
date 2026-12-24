//! Local voice catalogue. Preview and installation deliberately share the
//! exact same lookup, including when only part of a pack is present on disk.
use super::{find_resource_dir, get_voice_manifest};
use base64::Engine as _;
use poe2lab_engines::filter_engine::{is_voice_pack, voice_cue_filename};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

const MAX_CLIP_BYTES: u64 = 1024 * 1024;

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

type Clip = (&'static str, Vec<u8>);

// Validate all names first, then all recordings, before creating directories.
// Paths in the plan are reconstructed from trusted pack and clip identifiers.
fn load_referenced(paths: &[String]) -> Result<BTreeMap<&str, Vec<Clip>>, String> {
    let mut groups: BTreeMap<&str, BTreeSet<&'static str>> = BTreeMap::new();
    for path in paths {
        let (pack, _) = path
            .strip_prefix("PoE2Lab_")
            .and_then(|s| s.split_once('/'))
            .ok_or("不是工作台的语音文件")?;
        let (_, filename) = resolve_cue(pack, path)?;
        groups.entry(pack).or_default().insert(filename);
    }
    let mut loaded = BTreeMap::new();
    for (pack, filenames) in groups {
        let src = get_voice_pack_dir(pack).ok_or("未找到语音包资源目录")?;
        let mut clips = Vec::with_capacity(filenames.len());
        for file in filenames {
            clips.push((file, read_clip(&src.join(file))?));
        }
        loaded.insert(pack, clips);
    }
    Ok(loaded)
}

pub(super) fn check_referenced(paths: &[String]) -> Result<(), String> {
    load_referenced(paths).map(|_| ())
}

pub(super) fn deploy_referenced(paths: &[String], dir: &Path) -> Result<usize, String> {
    let groups = load_referenced(paths)?;
    let mut count = 0;
    for (pack, clips) in groups {
        count += write_clips(&dir.join(format!("PoE2Lab_{pack}")), &clips)?;
    }
    Ok(count)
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
    let groups = load_referenced(&paths)?;
    write_clips(dest, groups.get(pack).ok_or("语音目录为空")?)
}

fn write_clips(dest: &Path, clips: &[Clip]) -> Result<usize, String> {
    fs::create_dir_all(dest).map_err(|_| "创建语音目录失败")?;
    if !ordinary_dir(dest) {
        return Err("请选择常规本地语音目录".into());
    }
    for (file, source) in clips {
        let path = dest.join(file);
        if read_clip(&path).is_ok_and(|current| current == *source) {
            continue;
        }
        let mut tmp = tempfile::NamedTempFile::new_in(dest).map_err(|_| "创建语音临时文件失败")?;
        tmp.write_all(source).map_err(|_| "写入语音文件失败")?;
        tmp.persist(&path).map_err(|_| "保存语音文件失败")?;
        if read_clip(&path)? != *source {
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
}
