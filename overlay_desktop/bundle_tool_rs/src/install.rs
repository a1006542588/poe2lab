//! 3.2: one immutable pre-operation snapshot, independent of orig_index.bin.
//! The journal never accepts a target filename from JSON or from a bundle.
use super::*;
use serde_json::{json, Value};
use std::io;
pub(super) mod vfx_restore;

pub(super) const LAYER: &str = "poe2lab/compatible_layer";
const UNDO: &str = "undo32.json";
const PENDING: &str = "applying32.json";
const SLOTS: [&str; 4] = [
    CUSTOM_BUNDLE_REL_BUNDLES2,
    ZH_BUNDLE_REL_BUNDLES2,
    VFX_BUNDLE_REL_BUNDLES2,
    LAYER,
];

fn kind(client: &ClientKind) -> &'static str {
    match client {
        ClientKind::Bundles2(_) => "bundles2",
        ClientKind::Ggpk(_) => "ggpk",
    }
}

fn slot_path(b2: &Path, slot: &str) -> PathBuf {
    b2.join(format!("{slot}.bundle.bin"))
}

fn check_regular(path: &Path) -> Result<bool, String> {
    match fs::symlink_metadata(path) {
        Ok(meta) if meta.is_file() && !meta.is_symlink() => Ok(true),
        Ok(_) => Err("补丁文件路径异常，已停止写入。".into()),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(e.to_string()),
    }
}

fn checked_dir(path: &Path) -> Result<(), String> {
    if path.exists() && (!path.is_dir() || path.is_symlink()) {
        return Err("补丁目录不是普通目录。".into());
    }
    fs::create_dir_all(path).map_err(|e| e.to_string())
}

fn digest(path: &Path, offset: u64) -> Result<String, String> {
    let mut file = File::open(path).map_err(|e| e.to_string())?;
    file.seek(SeekFrom::Start(offset))
        .map_err(|e| e.to_string())?;
    let mut sha = Sha256::new();
    io::copy(&mut file, &mut sha).map_err(|e| e.to_string())?;
    Ok(format!("{:x}", sha.finalize()))
}

fn write_json(path: &Path, record: &Record) -> Result<(), String> {
    atomic_write_file(
        path,
        &serde_json::to_vec(record).map_err(|e| e.to_string())?,
    )
}

#[derive(Clone, Copy)]
pub(super) enum Rewind {
    Original,
    Localized,
}

/// The temporary root can be neither the pre-install nor the final index.
/// Authorize exactly one such root, only in the pending journal.
#[derive(Serialize, Deserialize)]
struct ResetAnchor {
    previous_root: u64,
    root: u64,
    len: u64,
    index_sha: String,
    proof: String,
}

fn hash_range(file: &mut File, start: u64, len: u64, sha: &mut Sha256) -> Result<(), String> {
    file.seek(SeekFrom::Start(start))
        .map_err(|e| e.to_string())?;
    sha.update(start.to_le_bytes());
    sha.update(len.to_le_bytes());
    if io::copy(&mut file.take(len), sha).map_err(|e| e.to_string())? != len {
        return Err("GGPK 锚点数据被截断。".into());
    }
    Ok(())
}

fn verify_tail_start(g: &mut GgpkArchive, start: u64) -> Result<(), String> {
    let first = g.read_file_meta(start)?;
    if ![
        LEGACY_CUSTOM_BUNDLE_REL_GGPK,
        LEGACY_ZH_BUNDLE_REL_GGPK,
        LEGACY_VFX_BUNDLE_REL_GGPK,
    ]
    .iter()
    .any(|slot| first.name == format!("{slot}.bundle.bin"))
        || first.data_offset.saturating_add(first.data_len)
            > g.file.metadata().map_err(|e| e.to_string())?.len()
    {
        return Err("GGPK 尾部边界不属于已知补丁槽。".into());
    }
    Ok(())
}

impl ResetAnchor {
    /// Do not trust record header hashes as evidence of actual bytes. Bind
    /// the directory records, index, original boundary and retained ZH tail.
    /// Only the eight-byte live root pointer may change in the header.
    fn fingerprint(&self, g: &mut GgpkArchive, rec: &Record) -> Result<String, String> {
        let tail_start = rec.tail_start;
        let ptr = g.root_entry_ptr_offset;
        if tail_start < ptr + 8
            || self.len < tail_start
            || self.len > g.file.metadata().map_err(|e| e.to_string())?.len()
            || self.root < ptr + 8
            || self.root >= self.len
        {
            return Err("GGPK 临时回退范围异常。".into());
        }
        let mut sha = Sha256::new();
        sha.update(self.previous_root.to_le_bytes());
        sha.update(tail_start.to_le_bytes());
        sha.update(rec.root.to_le_bytes());
        sha.update(rec.tail_hash.as_bytes());
        sha.update(rec.before.as_bytes());
        sha.update(rec.intermediate.as_bytes());
        sha.update(rec.after.as_bytes());
        sha.update(self.index_sha.as_bytes());
        hash_range(&mut g.file, 0, ptr, &mut sha)?;
        let edge = (ptr + 8).max(tail_start.saturating_sub(65536));
        hash_range(&mut g.file, ptr + 8, (edge - ptr - 8).min(65536), &mut sha)?;
        hash_range(&mut g.file, edge, self.len - edge, &mut sha)?;
        let root = g.read_dir(self.root)?;
        let (_, _, b2) = g
            .find_child_in_dir(&root, "Bundles2")?
            .ok_or("缺少 Bundles2 目录。")?;
        let b2 = g.read_dir(b2)?;
        let (_, _, idx) = g
            .find_child_in_dir(&b2, "_.index.bin")?
            .ok_or("缺少 GGPK 锚点索引。")?;
        let idx = g.read_file_meta(idx)?;
        let (_, _, content) = g
            .find_child_in_dir(&b2, "Content")?
            .ok_or("缺少 Content 目录。")?;
        let content = g.read_dir(content)?;
        for dir in [&root, &b2, &content] {
            if dir.offset < ptr + 8
                || dir.offset.saturating_add(dir.length as u64) > self.len
                || dir
                    .entries
                    .iter()
                    .any(|e| e.offset < ptr + 8 || e.offset >= self.len)
            {
                return Err("GGPK 目录指向临时回退范围之外。".into());
            }
            hash_range(&mut g.file, dir.offset, dir.length as u64, &mut sha)?;
        }
        if idx.data_offset.saturating_add(idx.data_len) > self.len {
            return Err("GGPK 锚点索引越界。".into());
        }
        hash_range(&mut g.file, idx.offset, idx.length as u64, &mut sha)?;
        Ok(format!("{:x}", sha.finalize()))
    }

    fn prepare(
        path: &Path,
        backup: &Path,
        before: &str,
        rec: &Record,
        kind: Rewind,
    ) -> Result<Self, String> {
        let tail_start = rec.tail_start;
        let m = load_manifest(backup).ok_or("缺少 GGPK 回退清单。")?;
        let mut g = GgpkArchive::open(path, false)?;
        if m.client_kind != "ggpk"
            || m.patched_index_sha256 != before
            || m.ggpk_orig_file_size != tail_start
            || digest(&backup.join("orig_index.bin"), 0)? != m.orig_index_sha256
        {
            return Err("GGPK 回退清单与本次安装不匹配。".into());
        }
        check_ggpk_anchor(&mut g, &m)?;
        verify_tail_start(&mut g, tail_start)?;
        let (root, len) = match kind {
            Rewind::Original => (m.ggpk_orig_root_offset, tail_start),
            Rewind::Localized => (m.ggpk_zh_base_root_offset, m.ggpk_zh_base_file_size),
        };
        let mut anchor = Self {
            previous_root: g.root_dir_offset,
            root,
            len,
            index_sha: String::new(),
            proof: String::new(),
        };
        g.root_dir_offset = root; // read-only view; no on-disk pointer change yet
        let idx = g
            .find_file_path("Bundles2/_.index.bin")?
            .ok_or("GGPK 回退索引缺失。")?;
        if idx.data_len > 1024 * 1024 * 1024 || idx.data_offset.saturating_add(idx.data_len) > len {
            return Err("GGPK 回退索引大小异常。".into());
        }
        let bytes = g.read_file_bytes(&idx)?;
        anchor.index_sha = sha256_hex(&bytes);
        match kind {
            Rewind::Original => {
                if anchor.index_sha != m.orig_index_sha256 || index_has_any_custom_bundle(&bytes)? {
                    return Err("GGPK 原始索引与备份不匹配。".into());
                }
            }
            Rewind::Localized => {
                // Older manifests have no digest. Require the complete ZH
                // inventory and its payload in either format.
                if !m.ggpk_zh_base_index_sha256.is_empty()
                    && m.ggpk_zh_base_index_sha256 != anchor.index_sha
                {
                    return Err("GGPK 汉化锚点索引摘要与补丁清单不匹配。".into());
                }
                let dir = g.read_dir(root)?;
                let scan = scan_index_for_paths(bytes, &m.zh_patched_files)?;
                let mut slots = scan
                    .bundles
                    .iter()
                    .enumerate()
                    .filter(|(_, b)| is_any_custom_bundle(&b.name));
                let (slot, b) = slots.next().ok_or("缺少汉化槽。")?;
                if !is_zh_bundle(&b.name)
                    || slots.next().is_some()
                    || m.zh_patched_files.is_empty()
                    || root < tail_start
                    || root.saturating_add(dir.length as u64) != len
                    || m.zh_patched_files.iter().any(|p| {
                        !scan
                            .matched
                            .get(&hash_vpath_with_algo(p, scan.use_murmur))
                            .is_some_and(|f| {
                                f.bundle_index as usize == slot
                                    && f.offset
                                        .checked_add(f.size)
                                        .is_some_and(|end| end <= b.uncompressed_size)
                            })
                    })
                {
                    return Err("GGPK 汉化回退索引与补丁清单不匹配。".into());
                }
                let zh = g
                    .find_file_path(&format!("Bundles2/{}.bundle.bin", b.name))?
                    .ok_or("缺少汉化资源。")?;
                if zh.offset < tail_start || zh.data_offset.saturating_add(zh.data_len) > len {
                    return Err("GGPK 汉化资源越界。".into());
                }
                g.file
                    .seek(SeekFrom::Start(zh.data_offset))
                    .map_err(|e| e.to_string())?;
                let mut sha = Sha256::new();
                if io::copy(&mut (&mut g.file).take(zh.data_len), &mut sha)
                    .map_err(|e| e.to_string())?
                    != zh.data_len
                    || sha.finalize()[..] != zh.hash
                {
                    return Err("GGPK 汉化资源校验失败。".into());
                }
            }
        }
        anchor.proof = anchor.fingerprint(&mut g, rec)?;
        Ok(anchor)
    }
}

#[derive(Serialize, Deserialize)]
struct Record {
    bank: bool,
    client: String,
    before: String,
    after: String,
    #[serde(default)]
    intermediate: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    reset: Option<ResetAnchor>,
    // File order is fixed by Record::targets. None means the file did not exist.
    saved: Vec<Option<String>>,
    current: Vec<Option<String>>,
    root: u64,
    tail_start: u64,
    tail_hash: String,
    current_tail_hash: String,
}

impl Record {
    fn read(path: &Path) -> Result<Self, String> {
        let raw = fs::read(path).map_err(|_| "未找到安装前快照。")?;
        serde_json::from_slice(&raw).map_err(|_| "安装前快照记录损坏。".into())
    }

    fn dir(&self, backup: &Path) -> PathBuf {
        backup.join(if self.bank { "undo32-b" } else { "undo32-a" })
    }

    fn targets(client: &ClientKind, backup: &Path) -> Vec<PathBuf> {
        let mut files = vec![
            backup.join("orig_index.bin"),
            backup.join("patch_state.json"),
        ];
        if let ClientKind::Bundles2(b2) = client {
            files.extend(SLOTS.iter().map(|name| slot_path(b2, name)));
            // Switch the index last, after all referenced resources are present.
            files.push(b2.join("_.index.bin"));
        }
        files
    }

    fn fingerprint(client: &ClientKind, backup: &Path) -> Result<Vec<Option<String>>, String> {
        Self::targets(client, backup)
            .iter()
            .map(|path| {
                if check_regular(path)? {
                    digest(path, 0).map(Some)
                } else {
                    Ok(None)
                }
            })
            .collect()
    }

    fn check_current(&self, client: &ClientKind, backup: &Path) -> Result<(), String> {
        if self.client != kind(client)
            || self.after != sha256_hex(&read_current_index_bytes(client)?)
            || Self::fingerprint(client, backup)? != self.current
        {
            return Err("安装后索引、备份或资源已变化，已停止撤销。".into());
        }
        if let ClientKind::Ggpk(p) = client {
            if digest(p, self.tail_start)? != self.current_tail_hash {
                return Err("安装后 GGPK 内容已变化，已停止撤销。".into());
            }
        }
        Ok(())
    }

    fn matches_interruption(&self, client: &ClientKind, sha: &str) -> Result<bool, String> {
        if self.client != kind(client) || sha.is_empty() {
            return Ok(false);
        }
        let prior = if self.intermediate.is_empty() {
            &self.before
        } else {
            &self.intermediate
        };
        let Some(anchor) = &self.reset else {
            return Ok(sha == self.before || sha == self.intermediate || sha == self.after);
        };
        let ClientKind::Ggpk(path) = client else {
            return Ok(false);
        };
        let mut g = GgpkArchive::open(path, false)?;
        if anchor.fingerprint(&mut g, self)? != anchor.proof {
            return Ok(false);
        }
        if g.root_dir_offset == anchor.root {
            // Accept both a pointer switch before truncation and a partial
            // append after truncation, but only with the recorded index.
            return Ok(sha == anchor.index_sha);
        }
        if g.root_dir_offset == anchor.previous_root && sha == prior {
            return Ok(true);
        }
        let active = g.read_dir(g.root_dir_offset)?;
        Ok(sha == self.after
            && g.root_dir_offset >= anchor.len
            && active.offset.saturating_add(active.length as u64)
                == g.file.metadata().map_err(|e| e.to_string())?.len())
    }

    fn restore(&self, client: &ClientKind, backup: &Path) -> Result<(), String> {
        let dir = self.dir(backup);
        let files = Self::targets(client, backup);
        if self.client != kind(client)
            || files.len() != self.saved.len()
            || backup.is_symlink()
            || dir.is_symlink()
        {
            return Err("撤销记录与客户端不匹配。".into());
        }
        // Verify every snapshot file before changing even the first live file.
        for (i, hash) in self.saved.iter().enumerate() {
            if let Some(hash) = hash {
                let path = dir.join(i.to_string());
                if !check_regular(&path)? || digest(&path, 0)? != *hash {
                    return Err("安装前快照校验失败。".into());
                }
            }
        }
        if let ClientKind::Ggpk(path) = client {
            let tail = dir.join("tail");
            if self.root < 20
                || self.tail_start < 20
                || !check_regular(&tail)?
                || self.root
                    >= self
                        .tail_start
                        .saturating_add(fs::metadata(&tail).map_err(|e| e.to_string())?.len())
                || self.tail_start > fs::metadata(path).map_err(|e| e.to_string())?.len()
                || digest(&tail, 0)? != self.tail_hash
            {
                return Err("GGPK 回退锚点或尾部快照失效。".into());
            }
            let mut ggpk = GgpkArchive::open(path, true)?;
            let mut src = File::open(tail).map_err(|e| e.to_string())?;
            ggpk.file
                .seek(SeekFrom::Start(self.tail_start))
                .map_err(|e| e.to_string())?;
            let len = io::copy(&mut src, &mut ggpk.file).map_err(|e| e.to_string())?;
            ggpk.file
                .set_len(self.tail_start + len)
                .map_err(|e| e.to_string())?;
            ggpk.file.sync_all().map_err(|e| e.to_string())?;
            ggpk.update_root_pointer(self.root)?;
        } else if let ClientKind::Bundles2(b2) = client {
            if b2.join("poe2lab").is_symlink()
                || self.saved.last() != Some(&Some(self.before.clone()))
            {
                return Err("撤销索引或目录不匹配。".into());
            }
        }
        for (i, path) in files.iter().enumerate() {
            if self.saved[i].is_some() {
                atomic_write_file(
                    path,
                    &fs::read(dir.join(i.to_string())).map_err(|e| e.to_string())?,
                )?;
            }
        }
        if sha256_hex(&read_current_index_bytes(client)?) != self.before {
            return Err("撤销后索引回读校验失败。".into());
        }
        for (i, path) in files.iter().enumerate() {
            if self.saved[i].is_none() && check_regular(path)? {
                fs::remove_file(path).map_err(|e| e.to_string())?;
            }
        }
        if Self::fingerprint(client, backup)? != self.saved {
            return Err("撤销后补丁资源回读校验失败。".into());
        }
        Ok(())
    }
}

pub(super) fn can_undo(client: &ClientKind, backup: &Path, sha: &str) -> bool {
    let pending = backup.join(PENDING);
    if pending.exists() {
        return Record::read(&pending)
            .and_then(|r| r.matches_interruption(client, sha))
            .unwrap_or(false);
    }
    Record::read(&backup.join(UNDO)).is_ok_and(|r| r.client == kind(client) && r.after == sha)
}

pub(super) fn undo(
    client: &ClientKind,
    backup: &Path,
    expected: Option<&str>,
) -> Result<Value, String> {
    let pending = backup.join(PENDING);
    let interrupted = pending.exists();
    let file = if interrupted {
        pending
    } else {
        backup.join(UNDO)
    };
    let rec = Record::read(&file)?;
    let current = sha256_hex(&read_current_index_bytes(client)?);
    if expected.is_some_and(|s| s != current) {
        return Err("撤销前客户端索引已变化，请重新体检。".into());
    }
    if interrupted {
        if !rec.matches_interruption(client, &current)? {
            return Err("中断后客户端索引已变化，停止回滚。".into());
        }
    } else {
        rec.check_current(client, backup)?;
    }
    rec.restore(client, backup)?;
    fs::remove_file(file).map_err(|e| e.to_string())?;
    Ok(json!({"ok": true, "undone": true, "verified_readback": true, "index_sha256": rec.before}))
}

/// Armed after all preconditions and staging succeed, before the first mutation.
/// Keep a separate bank while preparing a new journal so a disk-full error
/// cannot destroy the previous undo point.
pub(super) struct Journal<'a> {
    client: &'a ClientKind,
    backup: &'a Path,
    rec: Record,
    armed: bool,
}

impl<'a> Journal<'a> {
    pub fn begin(
        client: &'a ClientKind,
        backup: &'a Path,
        before: &str,
        after: &str,
        join: bool,
        rewind: Option<Rewind>,
    ) -> Result<Self, String> {
        checked_dir(backup)?;
        if backup.join(PENDING).exists() {
            return Err("上次安装中断，请在体检中先撤销上次安装。".into());
        }
        if let ClientKind::Bundles2(b2) = client {
            if b2.join("poe2lab").is_symlink() {
                return Err("补丁槽不是普通目录。".into());
            }
        }
        let last = Record::read(&backup.join(UNDO));
        let mut rec = if join {
            let mut rec = last?;
            rec.check_current(client, backup)?;
            rec.intermediate = rec.after;
            rec.after = after.into();
            rec
        } else {
            let mut rec = Record {
                bank: !last.is_ok_and(|r| r.bank),
                client: kind(client).into(),
                before: before.into(),
                after: after.into(),
                intermediate: String::new(),
                reset: None,
                saved: vec![],
                current: vec![],
                root: 0,
                tail_start: 0,
                tail_hash: String::new(),
                current_tail_hash: String::new(),
            };
            let dir = rec.dir(backup);
            checked_dir(&dir)?;
            for (i, path) in Record::targets(client, backup).iter().enumerate() {
                let saved = dir.join(i.to_string());
                if check_regular(path)? {
                    let data = fs::read(path).map_err(|e| e.to_string())?;
                    atomic_write_file(&saved, &data)?;
                    let hash = sha256_hex(&data);
                    if digest(&saved, 0)? != hash {
                        return Err("快照磁盘回读失败。".into());
                    }
                    rec.saved.push(Some(hash));
                } else {
                    if check_regular(&saved)? {
                        fs::remove_file(saved).map_err(|e| e.to_string())?;
                    }
                    rec.saved.push(None);
                }
            }
            if let ClientKind::Ggpk(path) = client {
                let mut ggpk = GgpkArchive::open(path, false)?;
                rec.root = ggpk.root_dir_offset;
                let len = ggpk.file.metadata().map_err(|e| e.to_string())?.len();
                rec.tail_start = len;
                if let Some(m) =
                    load_manifest(backup).filter(|m| !m.patched_index_sha256.is_empty())
                {
                    if index_has_any_custom_bundle(&read_current_index_bytes(client)?)? {
                        check_ggpk_anchor(&mut ggpk, &m)?;
                        verify_tail_start(&mut ggpk, m.ggpk_orig_file_size)?;
                        rec.tail_start = m.ggpk_orig_file_size;
                    }
                }
                let tail = dir.join("tail");
                if check_regular(&tail)? {
                    fs::remove_file(&tail).map_err(|e| e.to_string())?;
                }
                let mut out = File::create_new(&tail).map_err(|e| e.to_string())?;
                ggpk.file
                    .seek(SeekFrom::Start(rec.tail_start))
                    .map_err(|e| e.to_string())?;
                io::copy(&mut ggpk.file, &mut out).map_err(|e| e.to_string())?;
                out.sync_all().map_err(|e| e.to_string())?;
                rec.tail_hash = digest(&tail, 0)?;
                if digest(path, rec.tail_start)? != rec.tail_hash {
                    return Err("GGPK 快照回读失败。".into());
                }
            }
            rec
        };
        rec.reset = match (client, rewind) {
            (ClientKind::Ggpk(path), Some(kind)) => {
                Some(ResetAnchor::prepare(path, backup, before, &rec, kind)?)
            }
            _ => None,
        };
        if sha256_hex(&read_current_index_bytes(client)?) != before {
            return Err("[index_changed_after_extract] 建立回退快照期间索引已变化。".into());
        }
        write_json(&backup.join(PENDING), &rec)?;
        let journal = Self {
            client,
            backup,
            rec,
            armed: true,
        };
        if let (ClientKind::Ggpk(path), Some(anchor)) = (client, &journal.rec.reset) {
            reset_ggpk_to_original(path, anchor.root, anchor.len)?;
        }
        Ok(journal)
    }

    pub fn commit(mut self) -> Result<(), String> {
        if sha256_hex(&read_current_index_bytes(self.client)?) != self.rec.after {
            return Err("写入后索引校验失败。".into());
        }
        self.rec.current = Record::fingerprint(self.client, self.backup)?;
        if let ClientKind::Ggpk(p) = self.client {
            self.rec.current_tail_hash = digest(p, self.rec.tail_start)?;
        }
        self.rec.reset = None;
        write_json(&self.backup.join(UNDO), &self.rec)?;
        fs::remove_file(self.backup.join(PENDING)).map_err(|e| e.to_string())?;
        self.armed = false;
        Ok(())
    }
}

impl Drop for Journal<'_> {
    fn drop(&mut self) {
        if !self.armed {
            return;
        }
        match self.rec.restore(self.client, self.backup) {
            Ok(()) => {
                let _ = fs::remove_file(self.backup.join(PENDING));
            }
            Err(err) => eprintln!("撤销未完成，请保留安装前快照重新体检：{err}"),
        }
    }
}

fn check_ggpk_anchor(ggpk: &mut GgpkArchive, m: &BackupManifest) -> Result<(), String> {
    let len = ggpk.file.metadata().map_err(|e| e.to_string())?.len();
    if m.ggpk_orig_root_offset < 20
        || m.ggpk_orig_root_offset >= m.ggpk_orig_file_size
        || m.ggpk_orig_file_size > len
    {
        return Err("GGPK 原版锚点缺失或已变化。".into());
    }
    let h = ggpk.read_tree_hashes_at(m.ggpk_orig_root_offset)?;
    if let Some(old) = GgpkOrigHashes::from_manifest(m) {
        if h.root_hash != old.root_hash
            || h.b2_hash != old.b2_hash
            || h.idx_hash != old.idx_hash
            || h.content_hash != old.content_hash
        {
            return Err("GGPK 原版目录与备份不匹配。".into());
        }
    }
    Ok(())
}

/// Compare the original ordered bundle inventory, not just the manifest's SHA:
/// an index and manifest copied together from a different build must not be
/// accepted as an overwrite source. An external layer may have been appended.
pub(super) fn baseline(
    client: &ClientKind,
    backup: &Path,
    live: &[BundleRec],
    probes: &[String],
) -> Result<IndexScanResult, String> {
    let m = load_manifest(backup).ok_or("原版备份清单缺失。")?;
    if m.client_kind != kind(client) || m.third_party_base || m.patched_index_sha256.len() != 64 {
        return Err("备份非同客户端原版基线。".into());
    }
    let orig = fs::read(backup.join("orig_index.bin")).map_err(|_| "原版索引缺失。")?;
    if sha256_hex(&orig) != m.orig_index_sha256 {
        return Err("原版索引校验失败。".into());
    }
    let scan = scan_index_for_paths(orig, probes)?;
    if scan.bundles.is_empty()
        || scan.bundles.len() > live.len()
        || scan.bundles.iter().zip(live).any(|(a, b)| {
            a.name != b.name
                || a.uncompressed_size != b.uncompressed_size
                || is_any_custom_bundle(&a.name)
                || !is_known_official_bundle_name(&a.name)
        })
    {
        return Err("原版资源与当前构建不一致。".into());
    }
    if let ClientKind::Ggpk(p) = client {
        if GgpkOrigHashes::from_manifest(&m).is_none()
            || sha256_hex(&read_current_index_bytes(client)?) != m.patched_index_sha256
        {
            return Err("GGPK 基线或当前构建缺少可信锚点。".into());
        }
        let mut ggpk = GgpkArchive::open(p, false)?;
        check_ggpk_anchor(&mut ggpk, &m)?;
    }
    Ok(scan)
}

pub(super) fn changes(
    scan: &IndexScanResult,
    orig: &IndexScanResult,
    probes: &[String],
) -> Vec<String> {
    probes
        .iter()
        .filter(|name| {
            let Some(now) = scan
                .matched
                .get(&hash_vpath_with_algo(name, scan.use_murmur))
            else {
                return false;
            };
            if scan
                .bundles
                .get(now.bundle_index as usize)
                .is_some_and(|b| is_any_custom_bundle(&b.name))
            {
                return false;
            }
            !orig.matched.get(&now.path_hash).is_some_and(|old| {
                old.bundle_index == now.bundle_index
                    && old.offset == now.offset
                    && old.size == now.size
            })
        })
        .cloned()
        .collect()
}

/// Orphaned layers are opaque: never rewrite their bundle or recreate a
/// manifest claiming the current index is pristine. Inspect their references
/// and the selected input resources before adding a single independent layer.
pub(super) fn validate_layer(
    client: &ClientKind,
    idx: &BundleIndex,
    staged: &[(String, Vec<u8>)],
) -> Result<(), String> {
    let ClientKind::Bundles2(b2) = client else {
        return Err("独立叠加仅适用于国服 Bundles2。".into());
    };
    if !idx
        .bundles
        .iter()
        .any(|b| is_price_bundle(&b.name) || is_vfx_bundle(&b.name))
    {
        return Err("缺少需保留的原补丁槽。".into());
    }
    if slot_path(b2, LAYER).exists()
        || idx
            .bundles
            .iter()
            .any(|b| b.name == LAYER || is_zh_bundle(&b.name))
    {
        return Err("已有独立叠加层或语言槽，请先撤销并重新体检。".into());
    }
    let font = idx.hash_path("art/2dart/fonts/poe2lab_custom.ttf");
    let chinese = idx.hash_path("data/balance/simplified chinese/baseitemtypes.datc64");
    if idx.files.iter().any(|f| f.path_hash == font) {
        return Err("检测到旧版字体残留。".into());
    }
    if !idx.files.iter().any(|f| f.path_hash == chinese) {
        return Err("未找到国服简体物品表。".into());
    }
    let selected: HashSet<_> = staged.iter().map(|(p, _)| idx.hash_path(p)).collect();
    if selected.len() != staged.len() {
        return Err("重复资源。".into());
    }
    let mut checked = HashSet::new();
    let mut protected = HashSet::new();
    for (idx, b) in idx.bundles.iter().enumerate() {
        if is_any_custom_bundle(&b.name) || !is_known_official_bundle_name(&b.name) {
            if b.name.contains("..") || b.name.contains(':') || b.name.starts_with(['/', '\\']) {
                return Err("外部资源路径异常。".into());
            }
            let raw = decompress_bundle_all_owned(read_bundle_bytes(client, &b.name)?)?;
            if raw.is_empty() || raw.len() != b.uncompressed_size as usize {
                return Err("已有补丁资源损坏。".into());
            }
            protected.insert(idx as u32);
        }
    }
    let mut owners = HashSet::new();
    let mut references = HashSet::new();
    for file in &idx.files {
        let bundle = idx
            .bundles
            .get(file.bundle_index as usize)
            .ok_or("索引指向无效资源包。")?;
        if file
            .offset
            .checked_add(file.size)
            .is_none_or(|n| n > bundle.uncompressed_size)
        {
            return Err("索引资源范围异常。".into());
        }
        if protected.contains(&file.bundle_index) {
            references.insert(file.bundle_index);
        }
        if selected.contains(&file.path_hash) {
            if !checked.insert(file.path_hash) || protected.contains(&file.bundle_index) {
                return Err("选中项与已有补丁冲突。".into());
            }
            owners.insert(file.bundle_index);
        }
    }
    if references != protected {
        return Err("发现无有效引用的历史补丁槽。".into());
    }
    for owner in owners {
        let b = &idx.bundles[owner as usize];
        if b.name.contains("..") || b.name.contains(':') || b.name.starts_with(['/', '\\']) {
            return Err("资源路径异常。".into());
        }
        let bytes = read_bundle_bytes(client, &b.name)?;
        let hdr = parse_bundle_header(&bytes)?;
        if hdr.uncompressed_size != b.uncompressed_size {
            return Err("来源资源长度不匹配。".into());
        }
    }
    for (name, data) in staged {
        if data.is_empty()
            || !(is_allowed_tablet_vpath(name)
                || is_target_price_path(name)
                || (name.starts_with("data/balance/") && name.ends_with(".datc64"))
                || (name.starts_with("data/statdescriptions/") && name.ends_with(".csd")))
        {
            return Err("资源不适用于独立叠加。".into());
        }
    }
    Ok(())
}

#[cfg(test)]
pub(super) mod tests {
    use super::*;
    const BASE: &str = "data/balance/simplified chinese/baseitemtypes.datc64";
    const WORDS: &str = "data/balance/simplified chinese/words.datc64";
    struct Fixture {
        root: PathBuf,
        backup: PathBuf,
        b2: PathBuf,
        client: ClientKind,
    }

    impl Fixture {
        fn new() -> Self {
            let root = std::env::temp_dir().join(format!(
                "poe2lab_snapshot_{}_{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            fs::create_dir(&root).unwrap();
            let b2 = root.join("Bundles2");
            let backup = root.join("backup");
            fs::create_dir_all(b2.join("Content")).unwrap();
            fs::write(
                b2.join("Content/base.bundle.bin"),
                encode_bundle_uncompressed_kraken(b"BASEWORD").unwrap(),
            )
            .unwrap();
            let idx = BundleIndex {
                bundles: vec![BundleRec {
                    name: "Content/base".into(),
                    uncompressed_size: 8,
                }],
                files: [BASE, WORDS]
                    .into_iter()
                    .enumerate()
                    .map(|(i, p)| FileRec {
                        path_hash: murmur_hash_64a(p),
                        bundle_index: 0,
                        offset: 4 * i as u32,
                        size: 4,
                    })
                    .collect(),
                dirs: vec![],
                dir_bundle_raw: encode_bundle_uncompressed_kraken(&[]).unwrap(),
                use_murmur: true,
            };
            fs::write(b2.join("_.index.bin"), idx.serialize().unwrap()).unwrap();
            let client = detect_client(&root).unwrap();
            Self {
                root,
                backup,
                b2,
                client,
            }
        }

        fn ggpk() -> Self {
            let mut f = Self::new();
            f.convert_to_ggpk();
            f.apply(BASE, "update", false, false).unwrap();
            f
        }

        fn convert_to_ggpk(&mut self) {
            let index = self.b2.join("_.index.bin");
            crate::tests::write_synthetic_ggpk_v3(
                &self.root.join("Content.ggpk"),
                &fs::read(self.b2.join("Content/base.bundle.bin")).unwrap(),
                &fs::read(&index).unwrap(),
            );
            fs::remove_file(index).unwrap();
            self.client = detect_client(&self.root).unwrap();
        }

        fn ready_for_vfx(ggpk: bool, price: bool) -> Self {
            let mut f = Self::new();
            let pet = "metadata/effects/spells/test/ball.pet";
            let mut idx =
                BundleIndex::parse(&read_current_index_bytes(&f.client).unwrap()).unwrap();
            idx.files[1].path_hash = murmur_hash_64a(pet);
            fs::write(f.b2.join("_.index.bin"), idx.serialize().unwrap()).unwrap();
            if ggpk {
                f.convert_to_ggpk();
            }
            if price {
                f.apply(BASE, "import", false, false).unwrap();
            }
            let stage = f.root.join("stage");
            fs::create_dir_all(stage.join(pet).parent().unwrap()).unwrap();
            fs::write(stage.join(pet), b"cosmetic").unwrap();
            f
        }

        fn desktop_vfx(&self) -> Result<Value, String> {
            cmd_apply_vfx(
                &self.root,
                &self.root.join("stage"),
                &self.backup,
                None,
                false,
                &PatchMetaArgs {
                    expected_index_sha: sha256_hex(&read_current_index_bytes(&self.client)?),
                    ..Default::default()
                },
            )
        }

        fn vfx(ggpk: bool, price: bool) -> Self {
            let f = Self::ready_for_vfx(ggpk, price);
            f.desktop_vfx().unwrap();
            f
        }

        fn apply(&self, file: &str, mode: &str, merge: bool, join: bool) -> Result<Value, String> {
            let stage = self.root.join(if file == BASE { "one" } else { "two" });
            fs::create_dir_all(stage.join(file).parent().unwrap()).unwrap();
            fs::write(stage.join(file), format!("new-{file}")).unwrap();
            cmd_apply(
                &self.root,
                &stage,
                &self.backup,
                merge,
                false,
                &PatchMetaArgs {
                    conflict_mode: mode.into(),
                    join_last: join,
                    expected_index_sha: sha256_hex(
                        &read_current_index_bytes(&self.client).unwrap(),
                    ),
                    ..Default::default()
                },
            )
        }
        fn snapshot(&self) -> Vec<Option<String>> {
            Record::fingerprint(&self.client, &self.backup).unwrap()
        }
    }

    impl Drop for Fixture {
        fn drop(&mut self) {
            if let (Ok(dir), Ok(tmp)) = (
                self.root.canonicalize(),
                std::env::temp_dir().canonicalize(),
            ) {
                if dir.parent() == Some(tmp.as_path())
                    && dir
                        .file_name()
                        .unwrap()
                        .to_string_lossy()
                        .starts_with("poe2lab_snapshot_")
                {
                    let _ = fs::remove_dir_all(dir);
                }
            }
        }
    }

    #[test]
    fn orphan_snapshot_is_disjoint_and_returns_to_its_exact_prior_state() {
        let f = Fixture::new();
        f.apply(BASE, "update", false, false).unwrap();
        fs::remove_file(f.backup.join("orig_index.bin")).unwrap();
        fs::remove_file(f.backup.join("patch_state.json")).unwrap();
        let before = f.snapshot();
        assert!(f.apply(BASE, "snapshot", false, false).is_err());
        assert!(f.apply(WORDS, "overwrite", false, false).is_err());
        assert_eq!(f.snapshot(), before);
        f.apply(WORDS, "snapshot", false, false).unwrap();
        let ins = cmd_inspect(&f.root, &f.backup, false, &[BASE.into(), WORDS.into()]).unwrap();
        assert_eq!(ins["has_layer"], true);
        assert_eq!(ins["can_undo"], true);
        assert_eq!(ins["verified_base"], false);
        assert_eq!(ins["target_bundles"][BASE], CUSTOM_BUNDLE_REL_BUNDLES2);
        assert_eq!(ins["target_bundles"][WORDS], LAYER);
        assert_eq!(&f.snapshot()[..5], &before[..5]);
        let layer = slot_path(&f.b2, LAYER);
        let good = fs::read(&layer).unwrap();
        fs::write(&layer, b"external change").unwrap();
        assert!(undo(&f.client, &f.backup, None).is_err());
        fs::write(&layer, good).unwrap();
        undo(&f.client, &f.backup, None).unwrap();
        assert_eq!(f.snapshot(), before);
    }

    #[test]
    fn interrupted_writes_and_recovery_preserve_original_and_imported_ownership() {
        let f = Fixture::new();
        f.apply(BASE, "import", false, false).unwrap();
        assert_eq!(
            load_manifest(&f.backup).unwrap().imported_files,
            vec![BASE.to_owned()]
        );
        let before = f.snapshot();
        let sha = sha256_hex(&read_current_index_bytes(&f.client).unwrap());
        for hard_stop in [false, true] {
            let mut journal =
                Journal::begin(&f.client, &f.backup, &sha, "uncommitted", false, None).unwrap();
            fs::write(slot_path(&f.b2, CUSTOM_BUNDLE_REL_BUNDLES2), b"partial").unwrap();
            fs::write(f.backup.join("patch_state.json"), b"incomplete").unwrap();
            if hard_stop {
                // Model process termination: only the pending disk record survives.
                journal.armed = false;
                drop(journal);
                assert!(can_undo(&f.client, &f.backup, &sha));
                undo(&f.client, &f.backup, None).unwrap();
            } else {
                drop(journal);
            }
            assert_eq!(f.snapshot(), before);
            assert!(!f.backup.join(PENDING).exists());
        }
        f.apply(WORDS, "update", true, false).unwrap();
        assert_eq!(
            load_manifest(&f.backup).unwrap().imported_files,
            vec![BASE.to_owned()]
        );
        undo(&f.client, &f.backup, None).unwrap();
        assert_eq!(f.snapshot(), before);
    }

    fn hard_stop(client: &ClientKind, backup: &Path, rewind: Rewind, join: bool) {
        let sha = sha256_hex(&read_current_index_bytes(client).unwrap());
        let mut journal =
            Journal::begin(client, backup, &sha, "uncommitted", join, Some(rewind)).unwrap();
        journal.armed = false; // Simulate a killed process: no Drop rollback.
    }

    #[test]
    fn apply_vfx_first_install_never_owns_unreferenced_files_or_foreign_index() {
        let f = Fixture::ready_for_vfx(false, false);
        fs::create_dir_all(f.b2.join("poe2lab")).unwrap();
        let price = slot_path(&f.b2, CUSTOM_BUNDLE_REL_BUNDLES2);
        let zh = slot_path(&f.b2, ZH_BUNDLE_REL_BUNDLES2);
        let slot = slot_path(&f.b2, VFX_BUNDLE_REL_BUNDLES2);
        fs::write(&price, b"unknown price").unwrap();
        fs::write(&zh, b"unknown translation").unwrap();
        fs::write(&slot, b"unknown vfx").unwrap();
        let before = f.snapshot();
        assert!(f.desktop_vfx().is_err());
        assert_eq!(f.snapshot(), before);
        fs::remove_file(&slot).unwrap();
        let index = f.b2.join("_.index.bin");
        let clean = fs::read(&index).unwrap();
        let mut idx = BundleIndex::parse(&clean).unwrap();
        idx.bundles.push(BundleRec {
            name: "foreign/layer".into(),
            uncompressed_size: 4,
        });
        fs::write(&index, idx.serialize().unwrap()).unwrap();
        let foreign = f.snapshot();
        assert!(f.desktop_vfx().is_err());
        assert_eq!(f.snapshot(), foreign);
        fs::write(index, &clean).unwrap();
        fs::create_dir_all(&f.backup).unwrap();
        fs::write(f.backup.join("orig_index.bin"), b"older game build").unwrap();
        let prior = f.snapshot();
        assert!(f.desktop_vfx().is_err());
        assert_eq!(f.snapshot(), prior);
        fs::write(f.backup.join("orig_index.bin"), &clean).unwrap();
        let applied = f.desktop_vfx().unwrap();
        assert_eq!(fs::read(&price).unwrap(), b"unknown price");
        assert_eq!(fs::read(&zh).unwrap(), b"unknown translation");
        cmd_restore_vfx(
            &f.root,
            &f.backup,
            None,
            applied["patched_index_sha256"].as_str(),
        )
        .unwrap();
        assert_eq!(fs::read(price).unwrap(), b"unknown price");
        assert_eq!(fs::read(zh).unwrap(), b"unknown translation");
    }

    #[test]
    fn apply_vfx_replacement_checks_the_previous_payload_baseline_and_ggpk_tail() {
        for ggpk in [false, true] {
            for price in [false, true] {
                let f = Fixture::vfx(ggpk, price);
                let path = if ggpk {
                    f.root.join("Content.ggpk")
                } else {
                    slot_path(&f.b2, VFX_BUNDLE_REL_BUNDLES2)
                };
                let valid = fs::read(&path).unwrap();
                let mut changed = valid.clone();
                changed.extend_from_slice(b"unexpected append");
                fs::write(&path, &changed).unwrap();
                let before = f.snapshot();
                assert!(f.desktop_vfx().is_err());
                assert_eq!(f.snapshot(), before);
                assert_eq!(fs::read(&path).unwrap(), changed);
                fs::write(&path, &valid).unwrap();
                let original = load_manifest(&f.backup).unwrap();
                let mut wrong = original.clone();
                wrong.third_party_base = true;
                save_manifest(&f.backup, &wrong).unwrap();
                assert!(f.desktop_vfx().is_err());
                wrong = original.clone();
                wrong.vfx_patched_files.clear();
                save_manifest(&f.backup, &wrong).unwrap();
                assert!(f.desktop_vfx().is_err());
                save_manifest(&f.backup, &original).unwrap();
                assert_eq!(fs::read(&path).unwrap(), valid);
                assert!(!f.backup.join(PENDING).exists());
                fs::write(
                    f.root.join("stage/metadata/effects/spells/test/ball.pet"),
                    b"second version",
                )
                .unwrap();
                let result = f.desktop_vfx().unwrap();
                assert_eq!(result["verified_readback"], true);
                assert_eq!(result["preserved_price"], price);
                let removed = cmd_restore_vfx(
                    &f.root,
                    &f.backup,
                    None,
                    result["patched_index_sha256"].as_str(),
                )
                .unwrap();
                assert_eq!(removed["restored"], true);
                assert_eq!(removed["preserved_price"], price);
            }
        }
    }

    #[test]
    fn restore_vfx_only_is_atomic_and_reversible_on_both_clients() {
        for ggpk in [false, true] {
            for price in [false, true] {
                let f = Fixture::vfx(ggpk, price);
                let before = f.snapshot();
                let archive = f.root.join("Content.ggpk");
                let old_archive = fs::read(&archive).ok();
                let m = load_manifest(&f.backup).unwrap();
                let expected = Some(m.patched_index_sha256.as_str());
                let remove = || cmd_restore_vfx(&f.root, &f.backup, None, expected);
                vfx_restore::FAIL_AFTER_WRITE.with(|flag| flag.set(true));
                assert_eq!(
                    remove().unwrap_err(),
                    "simulated vfx uninstall interruption"
                );
                assert_eq!(f.snapshot(), before);
                assert_eq!(fs::read(&archive).ok(), old_archive);
                assert!(!f.backup.join(PENDING).exists());

                let result = remove().unwrap();
                assert_eq!(result["verified_readback"], true);
                assert_eq!(result["preserved_price"], price);
                assert_eq!(result["restored_vfx_count"], 1);
                assert_eq!(
                    digest(&f.backup.join("orig_index.bin"), 0).unwrap(),
                    m.orig_index_sha256
                );
                if !price {
                    assert_eq!(result["index_sha256"], m.orig_index_sha256);
                    if ggpk {
                        assert_eq!(fs::metadata(&archive).unwrap().len(), m.ggpk_orig_file_size);
                    }
                } else {
                    assert_eq!(load_manifest(&f.backup).unwrap().imported_files, vec![BASE]);
                    let out = f.root.join("live");
                    cmd_extract(&f.root, &f.backup, &out, &[BASE.into()], false, true).unwrap();
                    assert_eq!(
                        fs::read(out.join(BASE)).unwrap(),
                        format!("new-{BASE}").as_bytes()
                    );
                }
                undo(&f.client, &f.backup, result["index_sha256"].as_str()).unwrap();
                assert_eq!(f.snapshot(), before);
                assert_eq!(fs::read(&archive).ok(), old_archive);
            }
        }
    }

    #[test]
    fn restore_vfx_rejects_missing_proof_changed_resources_and_pending_install() {
        let f = Fixture::vfx(false, false);
        let m = load_manifest(&f.backup).unwrap();
        let refuse = |sha: Option<&str>| {
            let saved = f.snapshot();
            assert!(cmd_restore_vfx(&f.root, &f.backup, None, sha).is_err());
            assert_eq!(f.snapshot(), saved);
        };
        let expected = Some(m.patched_index_sha256.as_str());
        refuse(None);
        refuse(Some(&"0".repeat(64)));
        fs::write(f.backup.join(PENDING), b"interrupted").unwrap();
        refuse(expected);
        fs::remove_file(f.backup.join(PENDING)).unwrap();
        fs::remove_file(f.backup.join("patch_state.json")).unwrap();
        refuse(expected);
        save_manifest(&f.backup, &m).unwrap();
        let orig = f.backup.join("orig_index.bin");
        let pristine = fs::read(&orig).unwrap();
        fs::write(&orig, b"wrong client").unwrap();
        refuse(expected);
        fs::write(&orig, pristine).unwrap();
        let changed = f.b2.join("_.index.bin");
        let old = fs::read(&changed).unwrap();
        let mut idx = BundleIndex::parse(&old).unwrap();
        idx.files[0].size -= 1;
        let updated = idx.serialize().unwrap();
        fs::write(&changed, &updated).unwrap();
        refuse(Some(&sha256_hex(&updated)));
        fs::write(&changed, old).unwrap();
        let slot = slot_path(&f.b2, VFX_BUNDLE_REL_BUNDLES2);
        let payload = fs::read(&slot).unwrap();
        fs::write(&slot, b"another tool").unwrap();
        refuse(expected);
        fs::write(&slot, payload).unwrap();
        fs::remove_file(f.backup.join(UNDO)).unwrap();
        let mut altered = m.clone();
        altered.vfx_bundle_sha256.clear();
        save_manifest(&f.backup, &altered).unwrap();
        refuse(expected);
        altered = m.clone();
        altered.vfx_patched_files = vec![BASE.into()];
        save_manifest(&f.backup, &altered).unwrap();
        refuse(expected);
        save_manifest(&f.backup, &m).unwrap();
        fs::remove_file(f.b2.join("Content/base.bundle.bin")).unwrap();
        refuse(expected);
    }

    #[test]
    fn restore_vfx_no_active_slot_leaves_loose_files_and_reports_alone() {
        let f = Fixture::new();
        fs::create_dir_all(f.b2.join("poe2lab")).unwrap();
        fs::create_dir_all(&f.backup).unwrap();
        let report = f.backup.join("vfx_manifest.json");
        fs::write(slot_path(&f.b2, VFX_BUNDLE_REL_BUNDLES2), b"unknown").unwrap();
        fs::write(f.backup.join("patch_state.json"), b"unrecognized").unwrap();
        fs::write(&report, b"other report").unwrap();
        let before = f.snapshot();
        let res = cmd_restore_vfx(&f.root, &f.backup, Some(&report), None).unwrap();
        assert_eq!(res["already_clean"], true);
        assert_eq!(res["restored"], false);
        assert_eq!(f.snapshot(), before);
        assert_eq!(fs::read(report).unwrap(), b"other report");
        assert!(!f.backup.join(UNDO).exists());
    }

    #[test]
    fn restore_vfx_rejects_external_ggpk_tail_and_preserves_later_import() {
        let f = Fixture::vfx(true, false);
        let path = f.root.join("Content.ggpk");
        let before = fs::read(&path).unwrap();
        let mut changed = before.clone();
        changed.extend_from_slice(b"unknown external append");
        fs::write(&path, &changed).unwrap();
        let m = load_manifest(&f.backup).unwrap();
        assert!(cmd_restore_vfx(&f.root, &f.backup, None, Some(&m.patched_index_sha256)).is_err());
        assert_eq!(fs::read(&path).unwrap(), changed);
        assert!(!f.backup.join(PENDING).exists());

        fs::write(&path, &before).unwrap();
        let added = f.apply(BASE, "import", false, false).unwrap();
        assert_eq!(added["preserved_vfx"], true);
        let report = f.backup.join("vfx_manifest.json");
        fs::write(&report, b"unrelated report").unwrap();
        let res = cmd_restore_vfx(
            &f.root,
            &f.backup,
            Some(&report),
            added["patched_index_sha256"].as_str(),
        )
        .unwrap();
        assert_eq!(res["preserved_price"], true);
        assert!(res["warning"].is_string());
        assert_eq!(fs::read(report).unwrap(), b"unrelated report");
        let out = f.root.join("live");
        cmd_extract(&f.root, &f.backup, &out, &[BASE.into()], false, true).unwrap();
        assert_eq!(
            fs::read(out.join(BASE)).unwrap(),
            format!("new-{BASE}").as_bytes()
        );
    }

    #[test]
    fn ggpk_recovery_between_pointer_switch_truncation_and_partial_append() {
        let f = Fixture::ggpk();
        let path = f.root.join("Content.ggpk");
        let installed = fs::read(&path).unwrap();
        let saved = f.snapshot();
        let manifest = load_manifest(&f.backup).unwrap();
        for suffix in [
            &installed[manifest.ggpk_orig_file_size as usize..],
            &[][..],
            b"partial FILE",
        ] {
            hard_stop(&f.client, &f.backup, Rewind::Original, false);
            OpenOptions::new()
                .append(true)
                .open(&path)
                .unwrap()
                .write_all(suffix)
                .unwrap();
            let report = cmd_inspect(&f.root, &f.backup, true, &[]).unwrap();
            assert_eq!(report["interrupted"], true);
            assert_eq!(report["can_undo"], true);
            assert_eq!(report["index_sha256"], manifest.orig_index_sha256);
            undo(&f.client, &f.backup, Some(&manifest.orig_index_sha256)).unwrap();
            assert_eq!(fs::read(&path).unwrap(), installed);
            assert_eq!(f.snapshot(), saved);
            assert!(!f.backup.join(PENDING).exists());
        }
    }

    #[test]
    fn ggpk_recovery_rejects_wrong_anchor_even_when_joined_before_sha_matches() {
        let f = Fixture::ggpk();
        let path = f.root.join("Content.ggpk");
        let pending = f.backup.join(PENDING);
        let m = load_manifest(&f.backup).unwrap();
        let installed = fs::read(&path).unwrap();
        let mut wrong = m.clone();
        wrong.ggpk_orig_file_size -= 1;
        save_manifest(&f.backup, &wrong).unwrap();
        assert!(Journal::begin(
            &f.client,
            &f.backup,
            &m.patched_index_sha256,
            "uncommitted",
            false,
            Some(Rewind::Original)
        )
        .is_err());
        assert!(!pending.exists());
        assert_eq!(fs::read(&path).unwrap(), installed);
        save_manifest(&f.backup, &m).unwrap();
        hard_stop(&f.client, &f.backup, Rewind::Original, true);
        let good = fs::read(&path).unwrap();
        let rec = Record::read(&pending).unwrap();
        assert_eq!(rec.before, m.orig_index_sha256);
        let check_rejected = || {
            let before = fs::read(&path).unwrap();
            let sha = sha256_hex(&read_current_index_bytes(&f.client).unwrap());
            assert!(!can_undo(&f.client, &f.backup, &sha));
            assert!(undo(&f.client, &f.backup, None).is_err());
            assert_eq!(fs::read(&path).unwrap(), before);
            assert!(pending.is_file());
        };
        let mut bad = Record::read(&pending).unwrap();
        bad.reset.as_mut().unwrap().len -= 1;
        write_json(&pending, &bad).unwrap();
        check_rejected();
        let mut bad = Record::read(&f.backup.join(PENDING)).unwrap();
        bad.reset.as_mut().unwrap().len += 1;
        bad.root -= 1;
        write_json(&pending, &bad).unwrap();
        check_rejected();
        write_json(&pending, &rec).unwrap();
        let mut changed = good.clone();
        changed[m.ggpk_orig_root_offset as usize + 16] ^= 1;
        fs::write(&path, &changed).unwrap();
        check_rejected();
        fs::write(&path, &good).unwrap();
        let mut g = GgpkArchive::open(&path, true).unwrap();
        let idx = g.find_file_path("Bundles2/_.index.bin").unwrap().unwrap();
        let mut changed = good.clone();
        changed[idx.data_offset as usize] ^= 1;
        fs::write(&path, &changed).unwrap();
        check_rejected();
        fs::write(&path, &good).unwrap();
        let duplicate = &good[m.ggpk_orig_root_offset as usize..];
        g.file.seek(SeekFrom::End(0)).unwrap();
        g.file.write_all(duplicate).unwrap();
        g.update_root_pointer(m.ggpk_orig_file_size).unwrap();
        drop(g);
        check_rejected();
        // A damaged pending record must take priority over an older valid undo.
        fs::write(&path, &installed).unwrap();
        fs::write(&pending, b"{").unwrap();
        check_rejected();
        fs::write(&path, &good).unwrap();
        write_json(&pending, &rec).unwrap();
        undo(&f.client, &f.backup, None).unwrap();
        assert_eq!(fs::read(&path).unwrap(), good);
        assert!(f.snapshot().iter().all(Option::is_none));
    }

    // Called from the three-slot test after its real localization + price stages.
    pub(crate) fn recover_after_localized_rewind(root: &Path, backup: &Path) {
        let client = detect_client(root).unwrap();
        let path = root.join("Content.ggpk");
        let installed = fs::read(&path).unwrap();
        let saved = Record::fingerprint(&client, backup).unwrap();
        let m = load_manifest(backup).unwrap();
        assert_eq!(m.ggpk_zh_base_index_sha256.len(), 64);
        let mut wrong = m.clone();
        wrong.ggpk_zh_base_index_sha256 = "0".repeat(64);
        save_manifest(backup, &wrong).unwrap();
        assert!(Journal::begin(
            &client,
            backup,
            &m.patched_index_sha256,
            "uncommitted",
            false,
            Some(Rewind::Localized)
        )
        .is_err());
        assert_eq!(fs::read(&path).unwrap(), installed);
        assert!(!backup.join(PENDING).exists());
        wrong.ggpk_zh_base_index_sha256.clear();
        save_manifest(backup, &wrong).unwrap();
        hard_stop(&client, backup, Rewind::Localized, false);
        undo(&client, backup, None).unwrap();
        assert_eq!(fs::read(&path).unwrap(), installed);
        save_manifest(backup, &m).unwrap();
        hard_stop(&client, backup, Rewind::Localized, false);
        let good = fs::read(&path).unwrap();
        let mut g = GgpkArchive::open(&path, false).unwrap();
        let zh = g
            .find_file_path("Bundles2/Content/poe2lab_zh.bundle.bin")
            .unwrap()
            .unwrap();
        drop(g);
        let mut changed = good.clone();
        changed[zh.data_offset as usize] ^= 1;
        fs::write(&path, &changed).unwrap();
        assert_eq!(
            cmd_inspect(root, backup, true, &[]).unwrap()["can_undo"],
            false
        );
        assert!(undo(&client, backup, None).is_err());
        assert_eq!(fs::read(&path).unwrap(), changed);
        fs::write(&path, &good).unwrap();
        OpenOptions::new()
            .append(true)
            .open(&path)
            .unwrap()
            .write_all(b"partial")
            .unwrap();
        let report = cmd_inspect(root, backup, true, &[]).unwrap();
        assert_eq!(report["is_zh_patched"], true);
        assert_eq!(report["is_price_patched"], false);
        assert_eq!(report["interrupted"], true);
        assert_eq!(report["can_undo"], true);
        undo(&client, backup, report["index_sha256"].as_str()).unwrap();
        assert_eq!(fs::read(&path).unwrap(), installed);
        assert_eq!(Record::fingerprint(&client, backup).unwrap(), saved);
    }

    #[test]
    fn two_writes_share_one_undo_point_and_overwrite_requires_a_verified_base() {
        let f = Fixture::new();
        let original = f.snapshot();
        f.apply(BASE, "update", false, false).unwrap();
        let ins = cmd_inspect(&f.root, &f.backup, false, &[]).unwrap();
        assert_eq!(ins["verified_base"], true);
        f.apply(WORDS, "update", true, true).unwrap();
        undo(&f.client, &f.backup, None).unwrap();
        assert_eq!(f.snapshot(), original);
        f.apply(BASE, "update", false, false).unwrap();
        let before = f.snapshot();
        f.apply(WORDS, "overwrite", false, false).unwrap();
        assert_eq!(
            load_manifest(&f.backup).unwrap().patched_files,
            vec![WORDS.to_owned()]
        );
        undo(&f.client, &f.backup, None).unwrap();
        assert_eq!(f.snapshot(), before);
        fs::write(f.backup.join("orig_index.bin"), b"different build").unwrap();
        let changed = f.snapshot();
        assert!(f.apply(WORDS, "overwrite", false, false).is_err());
        assert_eq!(f.snapshot(), changed);
    }
}
