//! Resolve only the selected archive entry and its local dependency graph.
//! No extraction, external URLs, imports outside the root, or filesystem writes.
use super::*;
use sha2::{Digest, Sha256};

const MAX_CLIP: usize = 4 * 1024 * 1024;
const MAX_AUDIO: usize = 32 * 1024 * 1024;
const MAX_FILES: usize = 4096;
const MAX_INCLUDES: usize = 128;
const MAX_DEPTH: usize = 12;

#[derive(Default)]
pub struct FilterBundle {
    pub choices: Vec<String>,
    pub text: String,
    pub source_files: Vec<PathBuf>,
    pub audio: BTreeMap<String, Vec<u8>>,
    pub missing_optional: usize,
    pub entry_name: String,
    pub original_sounds: Vec<String>,
}

fn safe_relative(name: &str) -> Result<String, String> {
    let mut parts = vec![];
    for part in name.split(['/', '\\']) {
        if part == "." {
            continue;
        }
        let stem = part.split('.').next().unwrap_or("").to_ascii_uppercase();
        if part.trim().is_empty()
            || part == ".."
            || part.ends_with([' ', '.'])
            || part.contains([':', '*', '?', '"', '<', '>', '|'])
            || part.chars().any(char::is_control)
            || matches!(stem.as_str(), "AUX" | "CON" | "PRN" | "NUL")
            || (stem.starts_with("COM") || stem.starts_with("LPT"))
                && stem.len() == 4
                && stem.as_bytes()[3].is_ascii_digit()
        {
            return Err("引用越界或路径无效，只能引用同目录或子目录文件。".into());
        }
        parts.push(part);
    }
    if parts.is_empty() || parts.len() > 32 || name.len() > 512 {
        return Err("过滤器引用的路径过长或无效".into());
    }
    Ok(parts.join("/"))
}

pub(super) fn safe_audio_path(name: &str) -> bool {
    safe_relative(name).is_ok()
}

pub(super) fn read_limited(input: impl Read, limit: usize) -> Result<Vec<u8>, String> {
    let mut out = vec![];
    input
        .take(limit as u64 + 1)
        .read_to_end(&mut out)
        .map_err(|_| "读取过滤器依赖失败")?;
    if out.len() > limit {
        return Err("过滤文件或音效超过大小限制".into());
    }
    Ok(out)
}

pub(super) fn is_link(metadata: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if metadata.file_attributes() & 0x400 != 0 {
            return true;
        }
    }
    metadata.is_symlink()
}

enum Source<'a> {
    Local(PathBuf),
    Zip(zip::ZipArchive<Cursor<&'a [u8]>>, HashMap<String, usize>),
}

impl Source<'_> {
    fn read(&mut self, name: &str, limit: usize) -> Result<Option<Vec<u8>>, String> {
        match self {
            Self::Local(root) => {
                let mut path = root.clone();
                for part in name.split('/') {
                    path.push(part);
                    match fs::symlink_metadata(&path) {
                        Ok(meta) if is_link(&meta) => {
                            return Err("过滤器依赖含链接或重解析点".into())
                        }
                        Ok(_) => (),
                        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
                        Err(_) => return Err("读取过滤器依赖失败".into()),
                    }
                }
                let path = path.canonicalize().map_err(|_| "读取过滤器依赖失败")?;
                if !path.starts_with(root) || !path.is_file() {
                    return Err("过滤器依赖越界".into());
                }
                let file = fs::File::open(path).map_err(|_| "打开过滤器依赖失败")?;
                read_limited(file, limit).map(Some)
            }
            Self::Zip(zip, index) => {
                let Some(i) = index.get(&name.to_lowercase()) else {
                    return Ok(None);
                };
                let file = zip.by_index(*i).map_err(|_| "打开 ZIP 中的文件失败")?;
                if file.size() > limit as u64 {
                    return Err("ZIP 中的文件超过大小限制".into());
                }
                read_limited(file, limit).map(Some)
            }
        }
    }
}

#[derive(Default)]
struct Resolver {
    bundle: FilterBundle,
    visiting: HashSet<String>,
    loaded_sounds: HashMap<String, Option<String>>,
    sound_bytes: usize,
    filter_bytes: usize,
    includes: usize,
}

impl Resolver {
    fn sound(&mut self, source: &mut Source<'_>, path: String) -> Result<Option<String>, String> {
        if let Some(known) = self.loaded_sounds.get(&path) {
            return Ok(known.clone());
        }
        if self.loaded_sounds.len() >= 512 {
            return Err("过滤器引用的音效超过 512 个".into());
        }
        let ext = path.rsplit('.').next().unwrap_or("").to_ascii_lowercase();
        if !matches!(ext.as_str(), "mp3" | "wav" | "ogg") {
            return Ok(None);
        }
        let Some(bytes) = source.read(&path, MAX_CLIP)? else {
            self.loaded_sounds.insert(path, None);
            return Ok(None);
        };
        self.sound_bytes += bytes.len();
        if self.sound_bytes > MAX_AUDIO {
            return Err("导入音效合计超过 32 MiB".into());
        }
        // Some existing packs put WAVE containers under .mp3 names. Give the
        // immutable copy its actual container suffix; don't transcode the audio.
        let ext = if bytes.starts_with(b"RIFF") && bytes.get(8..12) == Some(b"WAVE") {
            "wav"
        } else if bytes.starts_with(b"OggS") {
            "ogg"
        } else if bytes.starts_with(b"ID3")
            || bytes.first() == Some(&255) && bytes.get(1).is_some_and(|b| b & 0xe0 == 0xe0)
        {
            "mp3"
        } else {
            return Err("音效格式无效，请检查引用文件。".into());
        };
        // Never use an untrusted path as an output filename. Same-named cues from
        // two archives can coexist and do not overwrite the original directory.
        let target = format!("PoE2LabImport/{:x}.{ext}", Sha256::digest(&bytes));
        self.bundle.audio.insert(target.clone(), bytes);
        self.bundle
            .original_sounds
            .push(path.rsplit('/').next().unwrap_or("").to_string());
        self.loaded_sounds.insert(path, Some(target.clone()));
        Ok(Some(target))
    }

    fn expand(
        &mut self,
        source: &mut Source<'_>,
        name: &str,
        optional: bool,
    ) -> Result<(), String> {
        self.includes += 1;
        if self.visiting.len() >= MAX_DEPTH || self.includes > MAX_INCLUDES {
            return Err("Import 超过 12 层或 128 次引用限制".into());
        }
        let key = name.to_lowercase();
        if !key.ends_with(".filter") {
            return Err("Import 仅支持 .filter 文件".into());
        }
        if !self.visiting.insert(key.clone()) {
            return Err("检测到循环 Import 引用".into());
        }
        let Some(bytes) = source.read(name, FILTER_TEXT_LIMIT)? else {
            if optional {
                self.visiting.remove(&key);
                self.bundle.missing_optional += 1;
                return Ok(());
            }
            return Err("缺少必需的 .filter 文件".into());
        };
        if let Source::Local(root) = source {
            self.bundle.source_files.push(root.join(name));
        }
        self.filter_bytes += bytes.len();
        if self.filter_bytes > FILTER_TEXT_LIMIT {
            return Err("Import 合计超过 16 MiB".into());
        }
        let text = decode_filter_text(&bytes)?;
        let parent = name
            .rsplit_once('/')
            .map_or("", |(dir, _)| &name[..=dir.len()]);
        for (i, line) in text.lines().enumerate() {
            let first = line.split_whitespace().next().unwrap_or("");
            if first == "Import" {
                let tokens = tokenize_filter_args(line);
                if !(tokens.len() == 2 || tokens.len() == 3 && tokens[2] == "Optional") {
                    return Err(format!("第 {} 行 Import 格式无效", i + 1));
                }
                let path = format!("{parent}{}", safe_relative(&tokens[1])?);
                self.expand(source, &path, tokens.len() == 3)
                    .map_err(|e| format!("第 {} 行 Import：{e}", i + 1))?;
                continue;
            }
            if matches!(first, "CustomAlertSound" | "CustomAlertSoundOptional") {
                let tokens = tokenize_filter_args(line);
                if let Some(file) = tokens.get(1).filter(|s| !s.eq_ignore_ascii_case("None")) {
                    let path = format!("{parent}{}", safe_relative(file)?);
                    if let Some(target) = self.sound(source, path)? {
                        let suffix = tokens[2..].join(" ");
                        self.bundle
                            .text
                            .push_str(&format!("    {first} \"{target}\" {suffix}\n"));
                        continue;
                    }
                }
            }
            self.bundle.text.push_str(line);
            self.bundle.text.push('\n');
        }
        self.visiting.remove(&key);
        Ok(())
    }
}

fn anonymous_entry(index: usize, name: &str) -> String {
    let lower = name.to_ascii_lowercase();
    let code = [
        "uber strict",
        "uber-strict",
        "very strict",
        "very-strict",
        "semi-strict",
        "strict",
        "regular",
        "soft",
        "leveling",
        "endgame",
        "开荒",
        "速刷",
        "严格",
        "宽松",
        "通用",
        "10e",
        "5e",
    ]
    .into_iter()
    .find(|s| lower.contains(s))
    .unwrap_or("过滤器");
    format!("档位 {} · {code}", index + 1)
}

pub(super) fn resolve_zip(bytes: &[u8], selection: Option<usize>) -> Result<FilterBundle, String> {
    let mut zip = zip::ZipArchive::new(Cursor::new(bytes)).map_err(|_| "ZIP 格式无效")?;
    if zip.len() > MAX_FILES {
        return Err("压缩包条目超过 4096 个".into());
    }
    let mut entries = vec![];
    let mut index = HashMap::new();
    for i in 0..zip.len() {
        let file = zip.by_index_raw(i).map_err(|_| "ZIP 条目无效")?;
        if file.is_dir() {
            continue;
        }
        let name = safe_relative(file.name())?;
        let key = name.to_lowercase();
        if key.ends_with(".filter") {
            entries.push(name);
        }
        if index.insert(key, i).is_some() {
            return Err("ZIP 含重名路径，请先整理文件".into());
        }
    }
    if entries.is_empty() {
        return Err("ZIP 内没有 .filter 文件".into());
    }
    let mut resolver = Resolver::default();
    resolver.bundle.choices = entries
        .iter()
        .enumerate()
        .map(|(i, name)| anonymous_entry(i, name))
        .collect();
    if entries.len() > 1 && selection.is_none() {
        return Ok(resolver.bundle);
    }
    let name = entries
        .get(selection.unwrap_or_default())
        .ok_or("请选择有效的 ZIP 档位")?;
    resolver.bundle.entry_name = name.rsplit('/').next().unwrap_or("").into();
    resolver.expand(&mut Source::Zip(zip, index), name, false)?;
    Ok(resolver.bundle)
}

pub fn resolve_filter_path(path: &Path, selection: Option<usize>) -> Result<FilterBundle, String> {
    let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("");
    let meta = fs::symlink_metadata(path).map_err(|_| "请选择有效的过滤文件")?;
    if is_link(&meta) || !meta.is_file() {
        return Err("请选择常规文件".into());
    }
    if ext.eq_ignore_ascii_case("zip") {
        let limit = 256 * 1024 * 1024;
        if meta.len() > limit {
            return Err("过滤压缩包过大，请先解压。".into());
        }
        let bytes = read_limited(
            fs::File::open(path).map_err(|_| "打开压缩包失败")?,
            limit as usize,
        )?;
        return resolve_zip(&bytes, selection);
    }
    if !ext.eq_ignore_ascii_case("filter") {
        return Err("请选择 .filter 或 .zip 文件".into());
    }
    let root = path
        .parent()
        .ok_or("无效的过滤目录")?
        .canonicalize()
        .map_err(|_| "打开过滤目录失败")?;
    let name = safe_relative(
        path.file_name()
            .and_then(|s| s.to_str())
            .ok_or("无效的过滤文件")?,
    )?;
    let mut resolver = Resolver::default();
    resolver.bundle.entry_name = name.clone();
    resolver.expand(&mut Source::Local(root), &name, false)?;
    Ok(resolver.bundle)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn archive(entries: &[(&str, &[u8])]) -> Vec<u8> {
        let mut zip = zip::ZipWriter::new(Cursor::new(Vec::new()));
        for (name, bytes) in entries {
            zip.start_file(*name, zip::write::SimpleFileOptions::default())
                .unwrap();
            zip.write_all(bytes).unwrap();
        }
        zip.finish().unwrap().into_inner()
    }

    #[test]
    fn choose_entry_expand_in_place_and_preserve_continue() {
        let bytes = archive(&[
            ("A.filter", b"Hide\n"),
            ("pack/strict.filter", b"Show\n Class \"Rings\"\n Continue\nImport \"rules/part.filter\"\nImport \"absent.filter\" Optional\nHide\n"),
            ("pack/rules/part.filter", b"Show\n BaseType == \"Breach Ring\"\n CustomAlertSound \"Voice #1.mp3\" 88\n"),
            ("pack/rules/Voice #1.mp3", b"RIFF0000WAVE"),
        ]);
        let menu = resolve_zip(&bytes, None).unwrap();
        assert!(menu.text.is_empty());
        assert_eq!(menu.choices.len(), 3);
        assert!(menu.choices[1].contains("strict") && !menu.choices[1].contains("pack"));
        let bundle = resolve_zip(&bytes, Some(1)).unwrap();
        assert_eq!(bundle.missing_optional, 1);
        assert_eq!(bundle.audio.len(), 1);
        assert!(bundle.audio.keys().next().unwrap().ends_with(".wav"));
        assert!(!bundle.text.contains("Voice"));
        let opts = ImportUpgradeOptions {
            compat_price_patch: false,
            ..Default::default()
        };
        let report = import_external_filter(bundle.text.as_bytes(), "x.filter", &opts).unwrap();
        assert_eq!(report.total_rules, 3);
        let item = serde_json::from_value(
            serde_json::json!({"class":"Rings","base_type":"Breach Ring","rarity":"Magic"}),
        )
        .unwrap();
        let result = simulate_drop(&report.upgraded_filter_text, &item);
        assert_eq!(result.matched_rule_indices, vec![0, 1]);
        assert!(result.alert_sound.unwrap().contains("PoE2LabImport/"));
    }

    #[test]
    fn reject_cycles_missing_dependencies_and_paths_outside_the_selected_package() {
        for input in [
            "Import \"./A.filter\"",
            "Import \"b.filter\"",
            "Import \"../a.filter\" Optional",
            "Import \"C:/secrets.filter\"",
            "Import \"https://example.org/a.filter\"",
            "Show\n CustomAlertSoundOptional \"../clip.wav\"",
        ] {
            let bytes = archive(&[("a.filter", input.as_bytes())]);
            assert!(resolve_zip(&bytes, None).is_err(), "{input}");
        }
        assert!(resolve_zip(&archive(&[("../x.filter", b"Hide")]), None).is_err());
        let chain = (0..=MAX_DEPTH)
            .map(|i| (format!("{i}.filter"), format!("Import \"{}.filter\"", i + 1)))
            .collect::<Vec<_>>();
        let chain = chain.iter().map(|(n, body)| (n.as_str(), body.as_bytes())).collect::<Vec<_>>();
        assert!(resolve_zip(&archive(&chain), Some(0)).err().unwrap().contains("12 层"));
        let huge_audio = vec![0; MAX_CLIP + 1];
        let oversized = archive(&[
            ("test.filter", b"Show\n CustomAlertSound \"sound.mp3\""),
            ("sound.mp3", &huge_audio),
        ]);
        assert!(resolve_zip(&oversized, None).err().unwrap().contains("大小限制"));
        assert!(
            !lint_filter(
                "Show\n CustomAlertSound \"//host/path/file.mp3\"",
                &FilterCatalog::builtin(),
                None
            )
            .valid
        );
    }
}
