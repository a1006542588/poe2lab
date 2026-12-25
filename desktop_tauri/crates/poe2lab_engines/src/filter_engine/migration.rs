//! Flat WeGame filters only. Complex dependency graphs go through the importer.
use super::{decode_filter_text, imports, tokenize_filter_args, FILTER_TEXT_LIMIT};
use std::collections::BTreeMap;
use std::fs;
use std::io::{ErrorKind, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

const IMPORT: &str = "组合过滤器、嵌套音效或缺少依赖，请使用「选择文件导入」检查后另存。";
const LINK: &str = "过滤目录含链接、重解析点或非常规文件，已停止迁移。";
const MAX_BATCH: usize = 64 * 1024 * 1024;

fn ordinary(path: &Path, directory: bool) -> Result<bool, String> {
    match fs::symlink_metadata(path) {
        Ok(m) if imports::is_link(&m) => Err(LINK.into()),
        Ok(m) if (directory && m.is_dir()) || (!directory && m.is_file()) => Ok(true),
        Ok(_) => Err(LINK.into()),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(false),
        Err(_) => Err("读取过滤目录失败，请检查访问权限。".into()),
    }
}

fn filter_names(root: &Path) -> Result<Vec<String>, String> {
    let dir = root.join("WeGameFilters");
    if !ordinary(root, true)? || !ordinary(&dir, true)? {
        return Ok(vec![]);
    }
    let mut names = Vec::new();
    for entry in fs::read_dir(dir).map_err(|_| "读取 WeGameFilters 目录失败")? {
        let path = entry.map_err(|_| "读取过滤器路径失败")?.path();
        if path.extension().is_some_and(|ext| ext.eq_ignore_ascii_case("filter")) {
            let name = path.file_name().and_then(|n| n.to_str()).ok_or(IMPORT)?;
            if !imports::safe_audio_path(name) || names.len() >= 128 {
                return Err(IMPORT.into());
            }
            names.push(name.to_owned());
        }
    }
    names.sort();
    Ok(names)
}

type Plan = Vec<(PathBuf, Vec<u8>)>;

fn read(path: &Path, limit: usize) -> Result<Vec<u8>, String> {
    let file = fs::File::open(path).map_err(|_| "读取过滤器或音效失败")?;
    imports::read_limited(file, limit)
}

fn preflight(root: &Path, names: &[String]) -> Result<Plan, String> {
    let dir = root.join("WeGameFilters");
    let mut budget = MAX_BATCH;
    let mut files = Vec::new();
    let mut sounds = BTreeMap::<String, bool>::new();
    for name in names {
        let src = dir.join(name);
        if !ordinary(&src, false)? {
            return Err(IMPORT.into());
        }
        let text = decode_filter_text(&read(&src, FILTER_TEXT_LIMIT.min(budget))?)?;
        budget = budget.checked_sub(text.len()).ok_or("迁移内容超过 64 MiB，请分批导入")?;
        for line in text.lines() {
            let required = match line.split_whitespace().next() {
                Some("Import") => return Err(IMPORT.into()),
                Some("CustomAlertSound") => true,
                Some("CustomAlertSoundOptional") => false,
                _ => continue,
            };
            let args = tokenize_filter_args(line);
            let sound = args.get(1).ok_or(IMPORT)?;
            if sound.eq_ignore_ascii_case("None") {
                continue;
            }
            if sound.contains(['/', '\\']) || !imports::safe_audio_path(sound)
                || !matches!(sound.rsplit('.').next().unwrap_or("").to_ascii_lowercase().as_str(),
                    "wav" | "mp3" | "ogg")
            {
                return Err(IMPORT.into());
            }
            *sounds.entry(sound.clone()).or_default() |= required;
            if sounds.len() > 512 {
                return Err(IMPORT.into());
            }
        }
        files.push((root.join(name), text.into_bytes()));
    }

    let mut audio = Vec::new();
    for (sound, required) in sounds {
        let src = dir.join(&sound);
        if !ordinary(&src, false)? {
            if required {
                return Err(IMPORT.into());
            }
            continue;
        }
        let bytes = read(&src, budget.min(4 * 1024 * 1024))?;
        budget -= bytes.len();
        audio.push((root.join(sound), bytes));
    }
    let mut plan = Vec::new();
    // Do not expose a new filter until its audio has been safely placed.
    for (dst, data) in audio.into_iter().chain(files) {
        if ordinary(&dst, false)? {
            if fs::metadata(&dst).is_ok_and(|m| m.len() == data.len() as u64)
                && read(&dst, data.len())? == data
            {
                continue;
            }
            return Err("根目录有同名但内容不同的过滤器或音效，已保留原件。请使用导入功能另存。".into());
        }
        plan.push((dst, data));
    }
    Ok(plan)
}

pub(super) fn pending_filters(root: &Path) -> Vec<String> {
    let names = filter_names(root).unwrap_or_default();
    if preflight(root, &names).is_ok_and(|p| p.is_empty()) {
        vec![]
    } else {
        names
    }
}

fn publish(dst: &Path, bytes: &[u8]) -> Result<(), String> {
    // Same-directory, exclusive temp file. Unlike rename, hard_link never
    // replaces a competing file created between preflight and publication.
    static NEXT: AtomicU64 = AtomicU64::new(1);
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    let tmp = dst.with_file_name(format!(".poe2lab-{}-{id}.tmp", std::process::id()));
    let mut file = fs::File::create_new(&tmp).map_err(|_| "创建迁移临时文件失败")?;
    let written = file.write_all(bytes).and_then(|_| file.sync_all());
    drop(file);
    let result = written.and_then(|_| fs::hard_link(&tmp, dst));
    let _ = fs::remove_file(&tmp);
    result.map_err(|_| "目录发生变化或不支持无覆盖发布。已保留原件，请使用导入功能另存。".into())
}

pub fn migrate_cn_wegame_filters(root: &Path) -> Result<Vec<PathBuf>, String> {
    let plan = preflight(root, &filter_names(root)?)?;
    let mut copied = Vec::new();
    for (dst, bytes) in plan {
        publish(&dst, &bytes)?;
        copied.push(dst);
    }
    Ok(copied)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(run: impl FnOnce(&Path, &Path)) {
        static NEXT: AtomicU64 = AtomicU64::new(1);
        let root = std::env::temp_dir().join(format!(
            "poe2lab-migration-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        let src = root.join("WeGameFilters");
        fs::create_dir(&root).unwrap();
        fs::create_dir(&src).unwrap();
        run(&root, &src);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn utf16_and_referenced_audio_only_repeat_without_trap() {
        fixture(|root, src| {
            let text = "Show\n Class \"任务物品\"\n CustomAlertSound \"voice #1.wav\" 100\n";
            let raw: Vec<_> = format!("\u{feff}{text}").encode_utf16().flat_map(u16::to_le_bytes).collect();
            fs::write(src.join("a.filter"), &raw).unwrap();
            fs::write(src.join("voice #1.wav"), b"RIFF0000WAVE").unwrap();
            fs::write(src.join("unused.mp3"), b"unused").unwrap();
            assert_eq!(migrate_cn_wegame_filters(root).unwrap().len(), 2);
            assert_eq!(fs::read_to_string(root.join("a.filter")).unwrap(), text);
            assert_eq!(fs::read(src.join("a.filter")).unwrap(), raw);
            assert!(root.join("voice #1.wav").is_file());
            assert!(!root.join("unused.mp3").exists());
            assert!(pending_filters(root).is_empty());
            assert!(migrate_cn_wegame_filters(root).unwrap().is_empty());
        });
    }

    #[test]
    fn conflicts_and_missing_dependencies_stop_before_any_copy() {
        fixture(|root, src| {
            fs::write(src.join("a.filter"), "Show\n").unwrap();
            fs::write(root.join("b.filter"), "Hide\n").unwrap();
            fs::write(src.join("b.filter"), "Show\n").unwrap();
            assert!(migrate_cn_wegame_filters(root).is_err());
            assert!(!root.join("a.filter").exists());
            assert_eq!(fs::read_to_string(root.join("b.filter")).unwrap(), "Hide\n");
            fs::write(src.join("b.filter"), "Hide\n").unwrap();
            for invalid in [
                "Import \"b.filter\"\n",
                "Show\n CustomAlertSound \"missing.wav\"\n",
                "Show\n CustomAlertSoundOptional \"sub/clip.mp3\"\n",
            ] {
                fs::write(src.join("a.filter"), invalid).unwrap();
                assert!(migrate_cn_wegame_filters(root).is_err());
                assert!(!root.join("a.filter").exists());
            }
            fs::write(src.join("a.filter"), "Show\n CustomAlertSound \"clip.wav\"\n").unwrap();
            fs::write(src.join("clip.wav"), b"RIFF0000WAVE").unwrap();
            fs::write(root.join("clip.wav"), b"keep").unwrap();
            assert!(migrate_cn_wegame_filters(root).is_err());
            assert!(publish(&root.join("clip.wav"), b"replace").is_err());
            assert_eq!(fs::read(root.join("clip.wav")).unwrap(), b"keep");
            assert!(!root.join("a.filter").exists());
        });
    }

    #[cfg(unix)]
    #[test]
    fn symlinks_are_not_migration_targets() {
        fixture(|root, src| {
            fs::write(src.join("a.filter"), "Show\n").unwrap();
            std::os::unix::fs::symlink("missing", root.join("a.filter")).unwrap();
            assert!(migrate_cn_wegame_filters(root).is_err());
            assert!(!root.join("missing").exists());
        });
    }
}
