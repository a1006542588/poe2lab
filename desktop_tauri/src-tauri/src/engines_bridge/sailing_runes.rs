//! Remnant bar and runeword tome are UI textures. They are not island
//! rumours, inventory stamps or price-refresh targets.
use super::{expedition_33_runes_catalog, find_resource_file, BundleToolClient, PatchPresetBundle};
use poe2lab_engines::patch_engine::{check_rune_dds_pair, runes::RuneRenderer};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{collections::BTreeSet, fs, path::Path};

const ROOT: &str = "art/textures/interface/2d/2dart/uiimages/ingame/expedition";
const ATLAS: &[u8] = include_bytes!("../../resources/icons/expedition_runes_banana.png");

fn renderer() -> Result<RuneRenderer, String> {
    let font = find_resource_file("fonts/ChillRoundM.ttf")
        .and_then(|p| fs::read(p).ok())
        .ok_or("缺少航海符文标签字体，请完整解压工具包。")?;
    RuneRenderer::new(ATLAS, &font)
}

struct Target {
    key: String,
    main: String,
}

impl Target {
    fn paths(&self) -> [String; 2] {
        [self.main.clone(), format!("{}.header", self.main)]
    }
}

pub(super) struct Plan {
    targets: Vec<Target>,
    classic: bool,
    traditional: bool,
}

impl Plan {
    pub fn new(preset: PatchPresetBundle, realm: &str, opts: &Value, saved: &Value) -> Self {
        let option = |k: &str| opts.get(k).filter(|v| !v.is_null()).unwrap_or(&saved[k]);
        let mut targets = Vec::new();
        if preset != PatchPresetBundle::ZhOnly && option("include_expedition_runes") != false {
            for rune in expedition_33_runes_catalog() {
                let kind = if rune.is_rare { "rarerune" } else { "rune" };
                for surface in ["remnant", "tome"] {
                    for scale in ["", "4k/"] {
                        targets.push(Target {
                            main: format!(
                                "{ROOT}/{surface}/{scale}{surface}{kind}{}.dds",
                                rune.key
                            ),
                            key: rune.key.clone(),
                        });
                    }
                }
            }
        }
        Self {
            targets,
            classic: option("expedition_rune_style") == "classic_overlay",
            traditional: realm == "global" && option("global_zh_mode") == "zh_tw_official",
        }
    }

    pub fn paths(&self) -> impl Iterator<Item = String> + '_ {
        self.targets.iter().flat_map(Target::paths)
    }

    pub fn preflight(
        self,
        client: &BundleToolClient,
        layer: bool,
        allowed: impl Fn(&str) -> bool,
    ) -> Result<Sources, String> {
        if self.targets.is_empty() {
            return Ok(Sources::default());
        }
        // The paired writer does not permit expedition UI textures in the
        // snapshot-only mode used for an unverified CN index.
        if layer {
            return Ok(Sources {
                excluded: self.paths().collect(),
                note: "独立叠加模式缺少可信原版，已跳过航海符文图标。".into(),
                ..Default::default()
            });
        }
        let tmp = tempfile::tempdir().map_err(|_| "创建航海符文预检目录失败。")?;
        let paths: Vec<_> = self
            .targets
            .iter()
            .map(Target::paths)
            .filter(|pair| pair.iter().all(|p| allowed(p)))
            .flatten()
            .collect();
        if !paths.is_empty() {
            let result = client.extract(tmp.path(), &paths, false, |_| {})?;
            if result.exit_code != 0 || !result.parsed_json.is_some_and(|v| v["ok"] == true) {
                return Err(
                    "读取航海符文原图失败，请检查客户端，或在工坊关闭航海符文图标。".into(),
                );
            }
        }
        self.check(tmp.path(), allowed)
    }

    fn check(self, root: &Path, allowed: impl Fn(&str) -> bool) -> Result<Sources, String> {
        let mut result = Sources {
            classic: self.classic,
            traditional: self.traditional,
            ..Default::default()
        };
        let mut fingerprint = Sha256::new();
        let (mut conflict, mut missing, mut incompatible) = (0, 0, 0);
        for target in self.targets {
            let paths = target.paths();
            if !paths.iter().all(|p| allowed(p)) {
                conflict += 1;
                result.excluded.extend(paths);
                continue;
            }
            let read = |p: &str| -> Result<Option<Vec<u8>>, String> {
                let file = root.join(p);
                match fs::metadata(&file) {
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
                    Ok(m) if m.is_file() && m.len() <= 384 * 1024 => fs::read(file)
                        .map(Some)
                        .map_err(|_| "读取航海符文副本失败。".into()),
                    _ => Err("航海符文文件异常，请检查游戏资源或关闭航海符文图标。".into()),
                }
            };
            let (Some(main), Some(header)) = (read(&paths[0])?, read(&paths[1])?) else {
                // HighQ is optional. Never stage the other half of a missing pair.
                missing += 1;
                result.excluded.extend(paths);
                continue;
            };
            let Ok(size) = check_rune_dds_pair(&main, &header) else {
                incompatible += 1;
                result.excluded.extend(paths);
                continue;
            };
            fingerprint.update(target.main.as_bytes());
            fingerprint.update(Sha256::digest(&main));
            fingerprint.update(Sha256::digest(&header));
            result.pairs.push(Pair {
                target,
                main,
                header,
                size,
            });
        }
        result.fingerprint = format!("{:x}", fingerprint.finalize());
        if !result.excluded.is_empty() {
            result.note = format!("航海符文按主图与缩略图成对跳过：冲突 {conflict} 对，缺包或缺图 {missing} 对，格式不匹配 {incompatible} 对。");
        }
        Ok(result)
    }
}

struct Pair {
    target: Target,
    main: Vec<u8>,
    header: Vec<u8>,
    size: u32,
}

#[derive(Default)]
pub(super) struct Sources {
    pairs: Vec<Pair>,
    classic: bool,
    traditional: bool,
    pub excluded: BTreeSet<String>,
    pub fingerprint: String,
    pub note: String,
}

impl Sources {
    pub fn count(&self) -> usize {
        self.pairs.len()
    }

    pub fn types(&self) -> usize {
        self.pairs
            .iter()
            .map(|p| &p.target.key)
            .collect::<BTreeSet<_>>()
            .len()
    }

    pub fn summary(&self) -> String {
        if self.pairs.is_empty() {
            return if self.excluded.is_empty() {
                String::new()
            } else {
                "航海符文无可用图标。".into()
            };
        }
        let style = if self.classic {
            "原版符文"
        } else {
            "精绘徽记"
        };
        let bar = self
            .pairs
            .iter()
            .filter(|p| p.target.main.contains("/remnant/"))
            .count();
        let tome = self.count() - bar;
        let hd = self
            .pairs
            .iter()
            .filter(|p| p.target.main.contains("/4k/"))
            .count();
        format!(
            "航海符文 {} 种 · {style} + 中文：符文条 {bar} 对，配方书 {tome} 对（含 4K {hd} 对）。",
            self.types()
        )
    }

    /// Use the already paired BC7 executable. No command here reads or writes
    /// the game; only validated pairs leave this private scratch directory.
    pub fn render(&self, client: &BundleToolClient) -> Result<Vec<(String, Vec<u8>)>, String> {
        if self.pairs.is_empty() {
            return Ok(Vec::new());
        }
        let tmp = tempfile::tempdir().map_err(|_| "创建航海符文绘制目录失败。")?;
        let file = |i: usize, ext: &str| tmp.path().join(format!("{i}.{ext}"));
        let io = |_| "航海符文临时文件读写失败，请检查磁盘空间。".to_string();
        let run = |cmd: &str, entries: Vec<Value>| -> Result<Value, String> {
            let path = tmp.path().join(format!("{cmd}.json"));
            fs::write(&path, Value::Array(entries).to_string()).map_err(io)?;
            let res = client.run_subcommand(
                cmd,
                &["--manifest".into(), path.to_string_lossy().into_owned()],
                |_| {},
            )?;
            res.parsed_json
                .filter(|v| res.exit_code == 0 && v["ok"] == true)
                .ok_or(
                    "航海符文 BC7 处理失败，未写入游戏。请检查配套组件或在工坊关闭航海符文图标。"
                        .into(),
                )
        };
        let renderer = renderer()?;
        let mut decode = Vec::new();
        for (i, pair) in self.pairs.iter().enumerate() {
            fs::write(file(i, "dds"), &pair.main).map_err(io)?;
            fs::write(file(i, "dds.header"), &pair.header).map_err(io)?;
            if self.classic {
                decode.push(
                    json!({"in_dds":file(i,"dds"), "out_rgba":file(i,"original"), "straight":true}),
                );
            }
        }
        if self.classic && run("decode-bc7-batch", decode)?["decoded_count"] != self.count() {
            return Err("航海符文原图解码不完整，未写入游戏。".into());
        }
        let mut encode = Vec::with_capacity(self.count());
        for (i, pair) in self.pairs.iter().enumerate() {
            let original = self
                .classic
                .then(|| fs::read(file(i, "original")))
                .transpose()
                .map_err(io)?;
            let rgba = renderer.render(
                &pair.target.key,
                pair.size,
                pair.size,
                original.as_deref(),
                self.traditional,
            )?;
            fs::write(file(i, "rgba"), rgba).map_err(io)?;
            encode.push(json!({
                "orig_dds":file(i,"dds"), "orig_hdr":file(i,"dds.header"), "rgba_path":file(i,"rgba"),
                "width":pair.size,"height":pair.size,"premultiply":true,
                "out_dds":file(i,"out.dds"),"out_hdr":file(i,"out.dds.header")
            }));
        }
        let report = run("encode-bc7-batch", encode)?;
        if report["encoded_count"] != self.count() || report["headers_encoded"] != self.count() {
            return Err("航海符文主图或缩略图编码不完整，未写入游戏。".into());
        }
        let mut files = Vec::with_capacity(self.count() * 2);
        for (i, pair) in self.pairs.iter().enumerate() {
            let main = fs::read(file(i, "out.dds")).map_err(io)?;
            let header = fs::read(file(i, "out.dds.header")).map_err(io)?;
            if check_rune_dds_pair(&main, &header) != Ok(pair.size)
                || main[..148] != pair.main[..148]
                || header[..156] != pair.header[..156]
            {
                return Err("航海符文编码后资源布局发生变化，未写入游戏。".into());
            }
            let [p, h] = pair.target.paths();
            files.extend([(p, main), (h, header)]);
        }
        Ok(files)
    }
}

pub(crate) fn rune_art_check() -> Result<usize, String> {
    let plan = Plan::new(
        PatchPresetBundle::CnZeroRenameV3,
        "cn",
        &Value::Null,
        &Value::Null,
    );
    let renderer = renderer()?;
    let mut keys = BTreeSet::new();
    for t in &plan.targets {
        if keys.insert(&t.key) {
            renderer.render(&t.key, 60, 60, None, false)?;
        }
    }
    if plan.paths().collect::<BTreeSet<_>>().len() != 264 || keys.len() != 33 {
        return Err("航海符文资源表不完整".into());
    }
    Ok(keys.len())
}

#[cfg(test)]
mod tests {
    use super::super::get_bundle_tool_exe;
    use super::*;
    use PatchPresetBundle::{CnZeroRenameV3, Custom, StandardFull, ZhOnly};

    #[test]
    fn rune_selection_is_independent_of_prices_icons_and_rumours() {
        let opts = json!({"include_icon_overhaul":false, "icon_selected":[],
            "include_ocean_rumours":false, "global_zh_mode":"zh_tw_official"});
        let old =
            json!({"include_expedition_runes":false,"expedition_rune_style":"classic_overlay"});
        for preset in [StandardFull, CnZeroRenameV3, Custom] {
            let plan = Plan::new(preset, "cn", &opts, &Value::Null);
            let paths: BTreeSet<_> = plan.paths().collect();
            assert!(!plan.traditional && !plan.classic);
            assert_eq!(paths.len(), 264);
            assert_eq!(paths.iter().filter(|p| p.contains("rarerune")).count(), 80);
            assert!(paths.contains(&format!("{ROOT}/remnant/remnantrarerunepower.dds")));
            assert!(paths.contains(&format!("{ROOT}/tome/4k/tomeruneopulent.dds.header")));
            assert!(Plan::new(preset, "cn", &opts, &old).targets.is_empty());
        }
        let on = json!({"include_expedition_runes":true,"global_zh_mode":"zh_tw_official"});
        assert!(Plan::new(ZhOnly, "global", &on, &old).targets.is_empty());
        let active = Plan::new(StandardFull, "global", &on, &old);
        assert!(active.classic && active.traditional && active.targets.len() == 132);
        let client = BundleToolClient::new("unused".into(), "unused".into(), None);
        let layer = active.preflight(&client, true, |_| true).unwrap();
        assert!(layer.render(&client).unwrap().is_empty());
        assert!(layer.note.contains("独立叠加") && layer.excluded.len() == 264);
    }

    fn fixture() -> (Vec<u8>, Vec<u8>) {
        fn fields(raw: &mut [u8], entries: &[(usize, u32)]) {
            raw[..4].copy_from_slice(b"DDS ");
            for &(off, n) in entries {
                raw[off..off + 4].copy_from_slice(&n.to_le_bytes());
            }
        }
        let mut main = vec![0; 6580];
        fields(
            &mut main,
            &[
                (4, 124),
                (8, 0x21007),
                (12, 68),
                (16, 68),
                (28, 7),
                (76, 32),
                (80, 4),
                (84, u32::from_le_bytes(*b"DX10")),
                (128, 98),
                (132, 3),
                (140, 1),
            ],
        );
        let mut thumb = vec![0; 1652];
        for (off, n) in [3u32, 68, 68, 7, 213, 1624, 6580].into_iter().enumerate() {
            thumb[off * 4..off * 4 + 4].copy_from_slice(&n.to_le_bytes());
        }
        fields(
            &mut thumb[28..],
            &[
                (4, 124),
                (8, 0x2100f),
                (12, 17),
                (16, 17),
                (20, 68),
                (28, 5),
                (76, 32),
                (80, 0x41),
                (88, 32),
                (92, 255),
                (96, 65280),
                (100, 16711680),
                (104, 4278190080),
            ],
        );
        (main, thumb)
    }

    #[test]
    fn missing_highq_conflict_and_bad_header_skip_only_the_affected_pairs() {
        let tmp = tempfile::tempdir().unwrap();
        let plan = || {
            let mut p = Plan::new(Custom, "cn", &Value::Null, &Value::Null);
            p.targets.truncate(4);
            p
        };
        let paths = plan().targets.iter().map(Target::paths).collect::<Vec<_>>();
        let (main, header) = fixture();
        assert_eq!(check_rune_dds_pair(&main, &header), Ok(68));
        assert!(check_rune_dds_pair(&main[..6579], &header).is_err());
        for [p, h] in &paths {
            fs::create_dir_all(tmp.path().join(p).parent().unwrap()).unwrap();
            fs::write(tmp.path().join(p), &main).unwrap();
            fs::write(tmp.path().join(h), &header).unwrap();
        }
        fs::remove_file(tmp.path().join(&paths[1][1])).unwrap();
        let mut bad = header.clone();
        bad[24] ^= 1;
        fs::write(tmp.path().join(&paths[3][1]), bad).unwrap();
        let check = || {
            plan()
                .check(tmp.path(), |path| path != paths[2][1])
                .unwrap()
        };
        let sources = check();
        assert_eq!(
            sources.excluded,
            paths[1..].iter().flatten().cloned().collect()
        );
        assert_eq!((sources.count(), sources.types()), (1, 1));
        assert!(sources
            .note
            .contains("冲突 1 对，缺包或缺图 1 对，格式不匹配 1 对"));
        let mut changed = main;
        changed[160] ^= 1;
        fs::write(tmp.path().join(&paths[0][0]), changed).unwrap();
        assert_ne!(sources.fingerprint, check().fingerprint);
        // Test the shipped codec (including a full classic decode/re-encode)
        // without using a game, client index or any user configuration.
        let client = BundleToolClient::new(get_bundle_tool_exe().unwrap(), tmp.path().into(), None);
        let output = sources.render(&client).unwrap();
        assert_eq!(output.len(), 2);
        for (name, bytes) in &output {
            assert!(paths[0].contains(name));
            fs::write(tmp.path().join(name), bytes).unwrap();
        }
        let mut classic = check();
        classic.classic = true;
        let again = classic.render(&client).unwrap();
        assert_eq!(again.len(), 2);
        assert!(again != output);
        assert_eq!(check_rune_dds_pair(&again[0].1, &again[1].1), Ok(68));
    }

    #[test]
    #[ignore = "POE2LAB_RUNE_FIXTURE: root of extracted cn/ and global/ assets, not game directories"]
    fn render_runes_from_both_offline_clients() {
        let root = std::path::PathBuf::from(std::env::var_os("POE2LAB_RUNE_FIXTURE").unwrap());
        let temp = tempfile::tempdir().unwrap();
        let client =
            BundleToolClient::new(get_bundle_tool_exe().unwrap(), temp.path().into(), None);
        for (realm, preset) in [("cn", CnZeroRenameV3), ("global", StandardFull)] {
            let source = root.join(realm);
            for style in ["banana_art", "classic_overlay"] {
                let opts = json!({"expedition_rune_style":style,"global_zh_mode":"zh_tw_official"});
                let inputs = Plan::new(preset, realm, &opts, &Value::Null)
                    .check(&source, |_| true)
                    .unwrap();
                assert!(inputs.excluded.is_empty(), "{}", inputs.note);
                assert_eq!((inputs.types(), inputs.count()), (33, 132));
                let files = inputs.render(&client).unwrap();
                assert_eq!(files.len(), 264);
                let stage = temp.path().join(realm).join(style);
                let mut outputs = BTreeSet::new();
                for (path, data) in files {
                    let before = fs::read(source.join(&path)).unwrap();
                    assert_eq!(data.len(), before.len());
                    assert!(data != before, "{path}");
                    assert!(outputs.insert(path.clone()));
                    super::super::fonts::stage_builtin(&stage, &path, &data).unwrap();
                }
                let checked = Plan::new(preset, realm, &opts, &Value::Null)
                    .check(&stage, |_| true)
                    .unwrap();
                assert_eq!(checked.count(), 132);
                assert_ne!(checked.fingerprint, inputs.fingerprint);
                assert_eq!(
                    inputs.fingerprint,
                    Plan::new(preset, realm, &opts, &Value::Null)
                        .check(&source, |_| true)
                        .unwrap()
                        .fingerprint
                );
                // Optionally decode our own generated art for offline visual review.
                if let Some(export) = std::env::var_os("POE2LAB_RUNE_PREVIEW") {
                    if realm == "cn" && style == "banana_art" {
                        let dir = std::path::PathBuf::from(export);
                        fs::create_dir(&dir).unwrap();
                        let entries: Vec<_> = inputs.pairs.iter()
                            .filter(|p|p.target.main.contains("/remnant/4k/"))
                            .map(|p|json!({"in_dds":stage.join(&p.target.main),
                                "out_rgba":dir.join(format!("{}.rgba",p.target.key)),"straight":true})).collect();
                        let manifest = temp.path().join("preview.json");
                        fs::write(&manifest, json!(entries).to_string()).unwrap();
                        let result = client
                            .run_subcommand(
                                "decode-bc7-batch",
                                &["--manifest".into(), manifest.to_string_lossy().into_owned()],
                                |_| {},
                            )
                            .unwrap();
                        assert_eq!(result.parsed_json.unwrap()["decoded_count"], 33);
                    }
                }
                println!(
                    "{realm} {style}: {} · 264/264 files verified",
                    checked.summary()
                );
            }
        }
    }
}
