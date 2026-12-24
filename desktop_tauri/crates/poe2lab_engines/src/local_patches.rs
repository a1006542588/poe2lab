//! Read-only patch discovery. Only the catalog crosses IPC; archive member names,
//! source locations and payloads are never serialized. No archive is unpacked to disk.
use crate::font_vfx_engine::decode_utf16le_or_utf8;
use crate::patch_engine::Datc64Table;
use regex::Regex;
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File, Metadata};
use std::io::{BufReader, Read};
use std::path::{Path, PathBuf};
use std::sync::LazyLock;
use zip::ZipArchive;

const MIB: u64 = 1024 * 1024;
const MAX_MEMBER: u64 = 64 * MIB;
const MAX_SCAN: u64 = 768 * MIB;
const MAX_PLAN: u64 = 384 * MIB;
const MAX_ENTRIES: usize = 50_000;
const LIMIT: &str = "目录过大，请选择单个补丁目录。";
const INVALID: &str = "补丁资源损坏、结构异常或已更改，请重新扫描。";

#[derive(Debug, Serialize)]
pub struct LocalPatchPackage {
    pub id: String,
    pub label: String,
    pub kinds: Vec<String>,
    pub file_count: usize,
    pub bytes: u64,
}

#[derive(Default, Debug, Serialize)]
pub struct LocalPatchCatalog {
    pub packages: Vec<LocalPatchPackage>,
    pub skipped_bundles: usize,
    pub skipped_archives: usize,
    pub skipped_invalid: usize,
}

#[derive(Default)]
pub struct LocalPatchPlan {
    pub files: BTreeMap<String, Vec<u8>>,
    pub overwrites: Vec<String>,
    pub identical: usize,
    /// Roots containing Bundles2; only for extraction by the application's bundle tool.
    pub bundles: Vec<PathBuf>,
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Kind {
    Csd,
    Table,
    Ui,
    Icon,
    Bundle,
}

impl Kind {
    fn name(self) -> &'static str {
        match self {
            Self::Csd => "词缀描述",
            Self::Table => "数据表",
            Self::Ui => "界面字体",
            Self::Icon => "物品图标",
            Self::Bundle => "整包",
        }
    }
}

fn is_link(meta: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        // Includes junctions as well as symlinks.
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        meta.is_symlink()
    }
}

fn safe_component(name: &str) -> bool {
    let stem = name.split('.').next().unwrap_or_default().trim_end();
    !name.is_empty()
        && name.len() <= 160
        && !name.starts_with(['.', ' '])
        && !name.ends_with(['.', ' '])
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b" _-+().".contains(&b))
        && !matches!(stem, "con" | "prn" | "aux" | "nul")
        && !(stem.len() == 4
            && (stem.starts_with("com") || stem.starts_with("lpt"))
            && stem.as_bytes()[3].is_ascii_digit())
}

/// Return only a game-relative, normalized virtual path. Never join source names
/// or leading wrapper directories onto a staging directory.
fn resource(path: &str) -> Option<(&str, Kind, String)> {
    let lower = path.to_ascii_lowercase();
    let name = lower.rsplit('/').next()?;
    let (anchor, kind) = if name.ends_with(".csd") {
        ("data/statdescriptions/", Kind::Csd)
    } else if name.ends_with(".datc64") {
        ("data/balance/", Kind::Table)
    } else if (name == "uisettings.xml" || name.starts_with("uisettings."))
        && name.ends_with(".xml")
    {
        ("metadata/ui/", Kind::Ui)
    } else if name.ends_with(".dds") || name.ends_with(".dds.header") {
        ("art/2ditems/", Kind::Icon)
    } else {
        return None;
    };
    // Some exports start at `statdescriptions/` or `balance/` instead of `data/`.
    let (pos, vpath) = if let Some(pos) = lower.rfind(anchor) {
        (pos, lower[pos..].to_owned())
    } else {
        let short = anchor.strip_prefix("data/")?;
        let pos = lower.rfind(short)?;
        (pos, format!("data/{}", &lower[pos..]))
    };
    if (pos != 0 && lower.as_bytes()[pos - 1] != b'/')
        || vpath.len() > 320
        || !vpath.split('/').all(safe_component)
        || (kind == Kind::Ui && vpath[anchor.len()..].contains('/'))
    {
        return None;
    }
    Some((&path[..pos], kind, vpath))
}

/// Labels are composed solely from known categories, never from directory or file names.
fn label(prefix: &str, kind: Kind, paths: &[String], sample: &str) -> String {
    let mut parts = Vec::new();
    let hint = prefix
        .trim_end_matches('/')
        .rsplit('/')
        .take(2)
        .collect::<Vec<_>>()
        .join("/");
    if matches!(kind, Kind::Bundle | Kind::Ui) {
        for realm in ["台服", "国服", "国际服"] {
            if hint.contains(realm) {
                parts.push(realm);
                break;
            }
        }
    }
    if matches!(kind, Kind::Bundle | Kind::Table) {
        for lang in ["简体", "繁体", "英文"] {
            if hint.contains(lang) {
                parts.push(lang);
                break;
            }
        }
    }
    if kind == Kind::Csd {
        if sample.contains("lang \"French\"") || sample.contains("lang \"Japanese\"") {
            parts.push("多语言");
        } else if sample.contains("lang \"Traditional Chinese\"")
            && sample.contains("lang \"Simplified Chinese\"")
        {
            parts.push("简繁中文");
        } else if sample.contains("lang \"Traditional Chinese\"") {
            parts.push("含繁中");
        } else if sample.contains("lang \"Simplified Chinese\"") {
            parts.push("含简中");
        }
    }
    if kind == Kind::Bundle && hint.contains("汉化") {
        parts.push("汉化");
    }
    if matches!(kind, Kind::Ui | Kind::Bundle) && hint.contains("原版字体") {
        parts.push("原版字体");
    }
    let has = |suffix: &str| paths.iter().any(|p| p.ends_with(suffix));
    parts.push(match kind {
        Kind::Csd if has("/map_stat_descriptions.csd") => "词缀与地图描述",
        Kind::Table if has("/mods.datc64") && has("/baseitemtypes.datc64") => "物品与词缀表",
        Kind::Table if has("/baseitemtypes.datc64") => "物品名称表",
        Kind::Table if has("/words.datc64") => "名称词库",
        _ => kind.name(),
    });
    parts.join(" · ")
}

type Files = BTreeMap<String, Vec<u8>>;
type Archive = ZipArchive<BufReader<File>>;

enum Source {
    File(PathBuf),
    Member(usize),
}

#[derive(Default)]
struct Groups(BTreeMap<(String, Kind), Vec<(String, Source, u64)>>);

impl Groups {
    fn add(&mut self, name: &str, source: Source, size: u64) {
        if let Some((prefix, kind, path)) = resource(name) {
            self.0
                .entry((prefix.into(), kind))
                .or_default()
                .push((path, source, size));
        }
    }
}

#[derive(Default)]
struct Scan<'a> {
    catalog: LocalPatchCatalog,
    selected: &'a [String],
    found: BTreeMap<String, Files>,
    bundles: BTreeMap<String, PathBuf>,
    entries: usize,
    scanned: u64,
    kept: u64,
}

fn limited_read(reader: impl Read, size: u64) -> Result<Vec<u8>, String> {
    let mut bytes = Vec::with_capacity(size as usize);
    reader
        .take(size + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| INVALID)?;
    if bytes.len() as u64 != size {
        return Err(INVALID.into());
    }
    Ok(bytes)
}

fn check_content(kind: Kind, path: &str, bytes: &[u8], sample: &mut String) -> bool {
    match kind {
        Kind::Table => {
            Datc64Table::parse(bytes).is_ok_and(|table| table.row_count == 0 || table.row_len > 0)
        }
        // Raw texture imports need only match the live header. Unlike procedural
        // stamping, they need not decode/re-encode BC7 and other GPU formats.
        Kind::Icon => {
            let offset = if path.ends_with(".header") { 28 } else { 0 };
            bytes.len() >= offset + 128 && &bytes[offset..offset + 4] == b"DDS "
        }
        Kind::Csd => {
            let text = decode_utf16le_or_utf8(&bytes[..bytes.len().min(8192)]);
            let text = text.trim_start();
            for lang in [
                "Traditional Chinese",
                "Simplified Chinese",
                "French",
                "Japanese",
            ] {
                let needle = format!("lang \"{lang}\"");
                if text.contains(&needle) && !sample.contains(&needle) {
                    sample.push_str(&needle);
                }
            }
            ["description", "include", "no_description", "//", "#"]
                .iter()
                .any(|word| text.starts_with(word))
        }
        Kind::Ui => {
            if bytes.len() > 4 * MIB as usize {
                return false;
            }
            let s = decode_utf16le_or_utf8(bytes);
            (s.contains("<Props") || s.contains("<UISettings"))
                && !s.contains("<!DOCTYPE")
                && !s.contains("<!ENTITY")
        }
        Kind::Bundle => false,
    }
}

impl Scan<'_> {
    fn register(
        &mut self,
        id: String,
        kind: Kind,
        label: String,
        file_count: usize,
        bytes: u64,
    ) -> bool {
        if self.catalog.packages.iter().any(|p| p.id == id) {
            return false;
        }
        let selected = self.selected.contains(&id);
        self.catalog.packages.push(LocalPatchPackage {
            id,
            label,
            kinds: vec![kind.name().to_string()],
            file_count,
            bytes,
        });
        selected
    }

    fn groups(&mut self, groups: Groups, mut zip: Option<&mut Archive>) -> Result<(), String> {
        for ((prefix, kind), mut members) in groups.0 {
            // Reject unrelated layouts without inflating or hashing every package
            // again for each preview and commit. The full digest still binds bytes.
            members.sort_unstable_by(|a, b| a.0.cmp(&b.0));
            let mut layout = Sha256::new();
            for (path, _, len) in &members {
                layout.update(path.as_bytes());
                layout.update([0]);
                layout.update(len.to_le_bytes());
            }
            let layout_id = format!("{:x}", layout.finalize());
            let hint = &layout_id[..16];
            if !self.selected.is_empty()
                && !self
                    .selected
                    .iter()
                    .any(|id| id.starts_with(hint) && !self.found.contains_key(id))
            {
                continue;
            }
            let mut files = Files::new();
            let mut size = 0;
            let mut sample = String::new();
            for (path, source, len) in members {
                if len == 0 || len > MAX_MEMBER || files.contains_key(&path) {
                    files.clear();
                    break;
                }
                self.scanned += len;
                size += len;
                if self.scanned > MAX_SCAN || size > MAX_PLAN {
                    return Err(LIMIT.into());
                }
                let bytes = match source {
                    Source::File(path) => {
                        let meta = fs::symlink_metadata(&path).map_err(|_| INVALID)?;
                        if is_link(&meta) || !meta.is_file() {
                            return Err(INVALID.into());
                        }
                        limited_read(File::open(path).map_err(|_| INVALID)?, len)?
                    }
                    Source::Member(i) => {
                        let entry = zip
                            .as_mut()
                            .ok_or(INVALID)?
                            .by_index(i)
                            .map_err(|_| INVALID)?;
                        limited_read(entry, len)?
                    }
                };
                if !check_content(kind, &path, &bytes, &mut sample) {
                    files.clear();
                    break;
                }
                files.insert(path, bytes);
            }
            if files.is_empty() {
                self.catalog.skipped_invalid += 1;
                continue;
            }
            // Include both virtual paths and bytes. The same exact patch in a ZIP and a
            // folder is shown once. A changed selection cannot be applied using its old ID.
            let mut hash = Sha256::new();
            for (path, data) in &files {
                hash.update(path.as_bytes());
                hash.update([0]);
                hash.update((data.len() as u64).to_le_bytes());
                hash.update(data);
            }
            let id = format!("{hint}-{:x}", hash.finalize());
            let paths = files.keys().cloned().collect::<Vec<_>>();
            if self.register(
                id.clone(),
                kind,
                label(&prefix, kind, &paths, &sample),
                files.len(),
                size,
            ) {
                self.kept += size;
                if self.kept > MAX_PLAN {
                    return Err(LIMIT.into());
                }
                self.found.insert(id, files);
            }
        }
        Ok(())
    }

    fn archive(&mut self, path: &Path) -> Result<(), String> {
        let file = File::open(path).map_err(|_| INVALID)?;
        if file.metadata().map_err(|_| INVALID)?.len() > 256 * MIB {
            return Err(INVALID.into());
        }
        let mut zip = ZipArchive::new(BufReader::new(file)).map_err(|_| INVALID)?;
        if zip.len() > MAX_ENTRIES.saturating_sub(self.entries) {
            return Err(LIMIT.into());
        }
        self.entries += zip.len();
        let mut groups = Groups::default();
        // Inspect the central directory first; most archives in mixed collections
        // contain no game resources, so avoid seeking to every audio/script entry.
        let mut candidates = Vec::new();
        for (i, name) in zip.file_names().enumerate() {
            let name = name.replace('\\', "/");
            if name.contains([':', '\0'])
                || name.starts_with('/')
                || name.split('/').any(|s| matches!(s, "." | ".."))
            {
                return Err(INVALID.into());
            }
            if resource(&name).is_some() {
                candidates.push((i, name));
            }
        }
        for (i, name) in candidates {
            let entry = zip.by_index_raw(i).map_err(|_| INVALID)?;
            if entry.is_symlink() || entry.encrypted() {
                return Err(INVALID.into());
            }
            if entry.is_file() {
                groups.add(&name, Source::Member(i), entry.size());
            }
        }
        if groups.0.is_empty() {
            return Err(INVALID.into());
        }
        self.groups(groups, Some(&mut zip))
    }

    fn bundle(&mut self, dir: &Path) -> Result<(), String> {
        let root = dir.parent().ok_or(INVALID)?;
        // A restoration snapshot also has an index and a bundle, but it is not
        // an installable feature. Some archives add a wrapper directory.
        if root
            .ancestors()
            .take(2)
            .filter_map(Path::file_name)
            .any(|s| {
                let s = s.to_string_lossy();
                ["还原包", "恢复包", "回滚包"]
                    .iter()
                    .any(|tag| s.contains(tag))
            })
        {
            return Err(INVALID.into());
        }
        let mut metadata = BTreeMap::new();
        let mut bytes = 0;
        for item in fs::read_dir(dir).map_err(|_| INVALID)? {
            let entry = item.map_err(|_| INVALID)?;
            let meta = fs::symlink_metadata(entry.path()).map_err(|_| INVALID)?;
            let name = entry.file_name().to_string_lossy().to_ascii_lowercase();
            if !meta.is_file()
                || is_link(&meta)
                || !safe_component(&name)
                || (name != "_.index.bin" && !name.ends_with(".bundle.bin"))
                || name == "shared.bundle.bin"
                || meta.len() == 0
                || meta.len() > 512 * MIB
                || metadata.len() >= 32
            {
                return Err(INVALID.into());
            }
            bytes += meta.len();
            metadata.insert(name, (meta.len(), meta.modified().ok()));
        }
        if metadata.len() < 2 || !metadata.contains_key("_.index.bin") || bytes > 1024 * MIB {
            return Err(INVALID.into());
        }
        // Bundle payloads can be several GiB in aggregate. Discovery only inspects
        // their metadata; extraction and validation occur on the chosen pack.
        let prefix = root.to_string_lossy().replace('\\', "/");
        let digest = Sha256::digest(format!("{prefix}/{metadata:?}"));
        let id = format!("bundle-{digest:x}");
        let title = label(&prefix, Kind::Bundle, &[], "");
        if self.register(id.clone(), Kind::Bundle, title, metadata.len(), bytes) {
            self.bundles.insert(id, root.to_owned());
        }
        Ok(())
    }

    fn walk(
        &mut self,
        dir: &Path,
        depth: usize,
        groups: &mut Groups,
        archives: &mut Vec<PathBuf>,
    ) -> Result<(), String> {
        if depth > 24 {
            return Err(LIMIT.into());
        }
        if dir
            .file_name()
            .is_some_and(|s| s.eq_ignore_ascii_case("Bundles2"))
        {
            if self.bundle(dir).is_err() {
                self.catalog.skipped_bundles += 1;
            }
            return Ok(());
        }
        for item in fs::read_dir(dir).map_err(|_| "读取补丁目录失败。")? {
            self.entries += 1;
            if self.entries > MAX_ENTRIES {
                return Err(LIMIT.into());
            }
            let entry = item.map_err(|_| INVALID)?;
            let path = entry.path();
            let meta = entry.metadata().map_err(|_| INVALID)?;
            if is_link(&meta) {
                continue;
            }
            if meta.is_dir() {
                self.walk(&path, depth + 1, groups, archives)?;
            } else if meta.is_file() {
                let name = path.to_string_lossy().replace('\\', "/");
                match path
                    .extension()
                    .and_then(|s| s.to_str())
                    .unwrap_or("")
                    .to_ascii_lowercase()
                    .as_str()
                {
                    "zip" => archives.push(path),
                    "rar" | "7z" => self.catalog.skipped_archives += 1,
                    "csd" | "datc64" | "xml" | "dds" | "header" => {
                        groups.add(&name, Source::File(path), meta.len())
                    }
                    _ => {}
                }
            }
        }
        Ok(())
    }

    fn run(&mut self, root: &Path) -> Result<(), String> {
        let meta = fs::symlink_metadata(root).map_err(|_| "请选择可读取的本地补丁目录。")?;
        if is_link(&meta) {
            return Err("请选择真实目录，跳过目录链接。".into());
        }
        let mut groups = Groups::default();
        let mut archives = Vec::new();
        if meta.is_dir() {
            self.walk(root, 0, &mut groups, &mut archives)?;
        } else if meta.is_file()
            && root
                .extension()
                .is_some_and(|s| s.eq_ignore_ascii_case("zip"))
        {
            archives.push(root.to_owned());
        } else {
            return Err("请选择本地补丁目录或 ZIP 文件。".into());
        }
        if !self.bundles.is_empty() {
            return Ok(());
        }
        self.groups(groups, None)?;
        archives.sort();
        for path in archives {
            if !self.selected.is_empty() && self.selected.len() == self.found.len() {
                return Ok(());
            }
            if let Err(error) = self.archive(&path) {
                if error == LIMIT {
                    return Err(error);
                }
                self.catalog.skipped_archives += 1;
            }
        }
        let packages = &mut self.catalog.packages;
        packages.sort_by(|a, b| (&a.label, a.bytes, &a.id).cmp(&(&b.label, b.bytes, &b.id)));
        for (i, package) in packages.iter_mut().enumerate() {
            package.label.push_str(&format!(" {:02}", i + 1));
        }
        Ok(())
    }
}

pub fn scan_local_patches(root: &Path) -> Result<LocalPatchCatalog, String> {
    let mut scan = Scan::default();
    scan.run(root)?;
    Ok(scan.catalog)
}

/// User selection order is significant: the last package wins, but callers must
/// obtain explicit confirmation for `overwrites` before writing anything.
pub fn resolve_local_patches(root: &Path, ids: &[String]) -> Result<LocalPatchPlan, String> {
    if ids.is_empty() || ids.len() > 64 || ids.iter().collect::<BTreeSet<_>>().len() != ids.len() {
        return Err("请选择 1 至 64 个不同的补丁。".into());
    }
    if ids.len() > 1 && ids.iter().any(|id| id.starts_with("bundle-")) {
        return Err("整包须单独选择，请勿与其他补丁混选。".into());
    }
    let mut scan = Scan {
        selected: ids,
        ..Scan::default()
    };
    scan.run(root)?;
    let mut plan = LocalPatchPlan::default();
    let mut conflicts = BTreeSet::new();
    for id in ids {
        if let Some(path) = scan.bundles.remove(id) {
            plan.bundles.push(path);
            continue;
        }
        for (path, data) in scan.found.remove(id).ok_or(INVALID)? {
            if let Some(previous) = plan.files.get(&path) {
                if previous == &data {
                    plan.identical += 1;
                    continue;
                }
                conflicts.insert(path.clone());
            }
            plan.files.insert(path, data);
        }
    }
    plan.overwrites = conflicts.into_iter().collect();
    Ok(plan)
}

/// Reject references to extra system fonts or asset paths. Missing font resources
/// should be installed through the dedicated font workflow, not assumed present.
pub fn validate_ui_fonts(candidate: &[u8], live: &[u8]) -> Result<(), String> {
    static REFS: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r#"(?i)\b(typeface|value)\s*=\s*["']([^"']+)["']"#).unwrap());
    let refs = |raw: &[u8]| {
        let text = decode_utf16le_or_utf8(raw);
        REFS.captures_iter(&text)
            .filter_map(|m| {
                let value = m[2].trim().replace('\\', "/").to_lowercase();
                let is_face = m[1].eq_ignore_ascii_case("typeface");
                (is_face
                    || value.ends_with(".ttf")
                    || value.ends_with(".otf")
                    || value.ends_with(".ttc"))
                .then_some((is_face, value))
            })
            .collect::<BTreeSet<_>>()
    };
    if !refs(candidate).is_subset(&refs(live)) {
        return Err(
            "界面补丁引用了客户端未配置的字体。请取消该界面包，使用自定义字体入口。".into(),
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use zip::{write::SimpleFileOptions, ZipWriter};

    struct Fixture(PathBuf);
    impl Fixture {
        fn new() -> Self {
            static N: AtomicUsize = AtomicUsize::new(0);
            let root = std::env::temp_dir().join(format!(
                "poe2lab-scan-{}-{}",
                std::process::id(),
                N.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&root).unwrap();
            Self(root)
        }
        fn file(&self, name: &str, bytes: &[u8]) {
            let path = self.0.join(name);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, bytes).unwrap();
        }
        fn zip(&self, name: &str, members: &[(&str, &[u8])]) {
            let mut zip = ZipWriter::new(File::create(self.0.join(name)).unwrap());
            for (name, data) in members {
                zip.start_file(*name, SimpleFileOptions::default()).unwrap();
                zip.write_all(data).unwrap();
            }
            zip.finish().unwrap();
        }
    }
    impl Drop for Fixture {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn anonymous_scan_deduplicates_and_resolves_selected_order() {
        let tmp = Fixture::new();
        tmp.file(
            "PrivateAuthor/data/statdescriptions/Common.csd",
            b"description\nsame",
        );
        tmp.file(
            "PrivateAuthor/data/statdescriptions/ITEM.csd",
            b"description\none",
        );
        tmp.file("PrivateAuthor/data/statdescriptions/hidden.exe", b"MZ");
        tmp.zip(
            "duplicate.zip",
            &[
                (
                    "wrapper/Data/StatDescriptions/common.csd",
                    b"description\nsame",
                ),
                (
                    "wrapper/Data/StatDescriptions/item.csd",
                    b"description\none",
                ),
            ],
        );
        tmp.zip(
            "second.zip",
            &[
                (
                    r"Other\Data\StatDescriptions\common.csd",
                    b"description\nsame",
                ),
                (
                    r"Other\Data\StatDescriptions\item.csd",
                    b"description\nsecond",
                ),
                (
                    r"Other\Data\StatDescriptions\another.csd",
                    b"description\nnew",
                ),
            ],
        );
        let catalog = scan_local_patches(&tmp.0).unwrap();
        let json = serde_json::to_string(&catalog).unwrap();
        assert!(!json.contains("PrivateAuthor") && !json.contains("second.zip"));
        assert_eq!(catalog.packages.len(), 2);
        let nested = tmp.0.join("PrivateAuthor/data/statdescriptions");
        let ids: Vec<_> = catalog.packages.iter().map(|p| p.id.clone()).collect();
        assert_eq!(scan_local_patches(&nested).unwrap().packages[0].id, ids[0]);
        let plan = resolve_local_patches(&tmp.0, &ids).unwrap();
        assert_eq!(plan.identical, 1);
        assert_eq!(plan.files.len(), 3);
        let path = "data/statdescriptions/item.csd";
        assert_eq!(plan.overwrites, [path]);
        assert_eq!(plan.files[path], b"description\nsecond");
        let reverse: Vec<_> = ids.iter().cloned().rev().collect();
        assert_eq!(
            resolve_local_patches(&tmp.0, &reverse).unwrap().files[path],
            b"description\none"
        );
        tmp.file(
            "PrivateAuthor/data/statdescriptions/ITEM.csd",
            b"description\ntwo",
        );
        assert!(resolve_local_patches(&nested, &ids[..1]).is_err());
    }

    #[test]
    fn rejects_traversal_reserved_names_invalid_payloads_and_duplicate_paths() {
        let tmp = Fixture::new();
        tmp.zip(
            "bad.zip",
            &[("../Data/Statdescriptions/a.csd", b"description\none")],
        );
        tmp.zip(
            "absolute.zip",
            &[(r"C:\Data\Statdescriptions\a.csd", b"description\none")],
        );
        tmp.zip(
            "reserved.zip",
            &[("Data/Statdescriptions/NUL.csd", b"description\none")],
        );
        tmp.zip(
            "dupe.zip",
            &[
                ("Data/Statdescriptions/a.csd", b"description\none"),
                ("Data/Statdescriptions/A.csd", b"description\ntwo"),
            ],
        );
        tmp.file("Data/StatDescriptions/a.csd", b"MZ");
        tmp.file("Data/Balance/a.datc64", b"bad table");
        tmp.file("metadata/ui/uisettings.xml", b"<!DOCTYPE x><Props/>");
        tmp.file("Bundles2/_.index.bin", b"index");
        let result = scan_local_patches(&tmp.0).unwrap();
        assert!(result.packages.is_empty());
        assert_eq!(result.skipped_archives, 3);
        assert_eq!(result.skipped_invalid, 4);
        assert_eq!(result.skipped_bundles, 1);
        assert!(resolve_local_patches(&tmp.0, &[]).is_err());
        assert!(resolve_local_patches(&tmp.0, &["../".into()]).is_err());
    }

    #[test]
    fn bundled_resources_are_isolated_and_never_staged_as_raw_index() {
        let tmp = Fixture::new();
        tmp.file("国服/Bundles2/_.index.bin", b"index");
        tmp.file("国服/Bundles2/patch.bundle.bin", b"bundle");
        tmp.file("国服/data/statdescriptions/a.csd", b"description");
        tmp.file("还原包/Wrapper/Bundles2/_.index.bin", b"index");
        tmp.file("还原包/Wrapper/Bundles2/patch.bundle.bin", b"bundle");
        let catalog = scan_local_patches(&tmp.0).unwrap();
        assert_eq!(catalog.packages.len(), 2);
        assert_eq!(catalog.skipped_bundles, 1);
        let mut ids = Vec::new();
        for package in catalog.packages {
            if package.kinds[0] == "整包" {
                let plan =
                    resolve_local_patches(&tmp.0, std::slice::from_ref(&package.id)).unwrap();
                assert!(plan.files.is_empty());
                assert_eq!(plan.bundles, [tmp.0.join("国服")]);
            }
            ids.push(package.id);
        }
        assert!(resolve_local_patches(&tmp.0, &ids).is_err());
    }

    #[test]
    fn additional_typefaces_and_missing_font_files_are_not_assumed_present() {
        let live = br#"<Props><Font typeface="Base" value="art/2dart/fonts/base.ttf"/></Props>"#;
        let same =
            br#"<Props><Font value='Art/2DArt/Fonts/Base.ttf' typeface='base' size='16'/></Props>"#;
        assert!(validate_ui_fonts(same, live).is_ok());
        assert!(validate_ui_fonts(br#"<Props><Font typeface="Private"/></Props>"#, live).is_err());
        assert!(validate_ui_fonts(br#"<Props><Font value="missing.ttf"/></Props>"#, live).is_err());
    }

    #[test]
    #[ignore = "read-only local fixture: set POE2LAB_PATCH_FIXTURE_DIR"]
    fn local_collection_summary() {
        let root = PathBuf::from(
            std::env::var_os("POE2LAB_PATCH_FIXTURE_DIR").expect("set fixture directory"),
        );
        let catalog = scan_local_patches(&root).unwrap();
        let mut kinds = BTreeMap::new();
        let mut langs = BTreeMap::new();
        for p in &catalog.packages {
            let stats = kinds.entry(p.kinds[0].as_str()).or_insert((0usize, 0usize));
            stats.0 += 1;
            stats.1 += p.file_count;
            for tag in [
                "多语言",
                "简繁中文",
                "简体",
                "繁体",
                "含繁中",
                "含简中",
                "英文",
                "国际服",
                "国服",
                "台服",
            ] {
                if p.label.contains(tag) {
                    *langs.entry(tag).or_insert(0usize) += 1;
                }
            }
        }
        println!("可选包 {}；资源类型（包数, 文件数）{kinds:?}；语言/区服标签 {langs:?}；跳过整包 {}、归档 {}、异常组 {}",
            catalog.packages.len(), catalog.skipped_bundles, catalog.skipped_archives, catalog.skipped_invalid);
        assert!(!catalog.packages.is_empty());
    }
}
