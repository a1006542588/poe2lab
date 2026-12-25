//! Short-lived immutable import sessions. The editor only receives an ID;
//! it never provides source paths or bytes to deploy to the destination.
use super::*;
use poe2lab_engines::filter_engine::{parse_filter_rules, FilterBundle};
use std::collections::{BTreeSet, VecDeque};
use std::io::Write;
use std::sync::{
    atomic::{AtomicU64, Ordering},
    Arc, Mutex,
};

struct Import {
    sources: Vec<PathBuf>,
    audio: BTreeMap<String, Vec<u8>>,
}

static NEXT_ID: AtomicU64 = AtomicU64::new(1);
static IMPORTS: Mutex<VecDeque<(u64, Arc<Import>)>> = Mutex::new(VecDeque::new());

pub(super) fn remember(bundle: FilterBundle) -> u64 {
    let id = NEXT_ID.fetch_add(1, Ordering::Relaxed);
    let mut recent = IMPORTS.lock().unwrap_or_else(|e| e.into_inner());
    recent.push_back((
        id,
        Arc::new(Import {
            sources: bundle.source_files,
            audio: bundle.audio,
        }),
    ));
    while recent.len() > 2 {
        recent.pop_front();
    }
    id
}

fn ordinary(path: &Path, directory: bool) -> bool {
    let Ok(meta) = fs::symlink_metadata(path) else {
        return false;
    };
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return false;
        }
    }
    !meta.is_symlink()
        && if directory {
            meta.is_dir()
        } else {
            meta.is_file()
        }
}

pub(super) fn deploy(id: Option<u64>, text: &str, output: &Path) -> Result<usize, String> {
    let session = if let Some(id) = id {
        let recent = IMPORTS.lock().unwrap_or_else(|e| e.into_inner());
        let import = recent
            .iter()
            .find(|(key, _)| *key == id)
            .ok_or("过滤器导入已过期，请重新选择文件")?;
        Some(import.1.clone())
    } else {
        None
    };
    if let Some(import) = &session {
        if let Ok(path) = output.canonicalize() {
            if import.sources.iter().any(|src| {
                src.canonicalize().is_ok_and(|src| {
                    src.to_string_lossy()
                        .eq_ignore_ascii_case(&path.to_string_lossy())
                })
            }) {
                return Err("请另存为新的 .filter 文件，保留原过滤器和引用文件。".into());
            }
        }
    }
    let mut refs = BTreeSet::new();
    for rule in parse_filter_rules(text) {
        for (_, kw, args) in rule.style_lines {
            if matches!(kw.as_str(), "CustomAlertSound" | "CustomAlertSoundOptional") {
                if let Some(name) = args.first().filter(|s| s.starts_with("PoE2LabImport/")) {
                    refs.insert(name.clone());
                }
            }
        }
    }
    if refs.is_empty() {
        return Ok(0);
    }
    let session = session.ok_or("缺少外部音效来源，请重新选择原文件")?;
    let mut files = Vec::new();
    for reference in refs {
        let (key, bytes) = session
            .audio
            .get_key_value(&reference)
            .ok_or("修改后的音效不属于已选档位")?;
        let name = key
            .strip_prefix("PoE2LabImport/")
            .ok_or("导入音效名称异常")?;
        files.push((name, bytes));
    }
    let root = output.parent().ok_or("无效的过滤目录")?;
    if !ordinary(root, true) {
        return Err("请选择常规过滤目录".into());
    }
    let dir = root.join("PoE2LabImport");
    if !dir.exists() {
        fs::create_dir(&dir).map_err(|_| "创建导入音效目录失败")?;
    }
    if !ordinary(&dir, true) {
        return Err("导入音效目录含链接或重解析点".into());
    }
    for (name, bytes) in &files {
        let target = dir.join(name);
        if !target.exists() {
            let mut temp =
                tempfile::NamedTempFile::new_in(&dir).map_err(|_| "创建音效临时文件失败")?;
            temp.write_all(bytes).map_err(|_| "写入外部音效失败")?;
            temp.persist_noclobber(&target)
                .map_err(|_| "保存外部音效失败")?;
        }
        if !ordinary(&target, false)
            || !fs::metadata(&target).is_ok_and(|m| m.len() == bytes.len() as u64)
            || !fs::read(&target).is_ok_and(|v| v == **bytes)
        {
            return Err("同名音效不存在或内容不符，已保留原文件".into());
        }
    }
    Ok(files.len())
}

#[cfg(test)]
#[test]
fn import_keeps_original_and_only_saves_active_local_audio() {
    let dir = tempfile::tempdir().unwrap();
    let src = dir.path().join("a.filter");
    let out = dir.path().join("b.filter");
    fs::write(
        &src,
        "Import \"x.filter\"\nShow\n CustomAlertSound \"second.wav\"\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("x.filter"),
        "Show\n CustomAlertSound \"first.wav\"\n Continue\n",
    )
    .unwrap();
    for name in ["first.wav", "second.wav"] {
        fs::write(dir.path().join(name), format!("RIFF0000WAVE{name}")).unwrap();
    }
    let bundle = poe2lab_engines::filter_engine::resolve_filter_path(&src, None).unwrap();
    assert_eq!(bundle.audio.len(), 2);
    let text = parse_filter_rules(&bundle.text)[0].raw_lines.join("\n");
    let id = Some(remember(bundle));
    assert!(deploy(id, &text, &src).is_err());
    assert!(deploy(id, &text, &dir.path().join("x.filter")).is_err());
    assert!(deploy(
        id,
        "Show\n CustomAlertSound \"PoE2LabImport/missing.wav\"",
        &out
    )
    .is_err());
    assert_eq!(deploy(id, &text, &out).unwrap(), 1);
    assert_eq!(deploy(id, &text, &out).unwrap(), 1);
    assert_eq!(
        fs::read_dir(dir.path().join("PoE2LabImport"))
            .unwrap()
            .count(),
        1
    );
}
