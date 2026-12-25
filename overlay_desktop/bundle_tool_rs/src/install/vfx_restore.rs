//! Uninstall one verified VFX slot. Never infer ownership from a loose file.
use super::*;

#[cfg(test)]
thread_local! {
    pub(super) static FAIL_AFTER_WRITE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

fn slot_digest(client: &ClientKind) -> Result<String, String> {
    match client {
        ClientKind::Bundles2(dir) => {
            let file = slot_path(dir, VFX_BUNDLE_REL_BUNDLES2);
            if dir.join("poe2lab").is_symlink() || !check_regular(&file)? {
                return Err("缺少可验证的独立特效包。".into());
            }
            digest(&file, 0)
        }
        ClientKind::Ggpk(path) => {
            let mut g = GgpkArchive::open(path, false)?;
            let f = g
                .find_file_path("Bundles2/Content/poe2lab_vfx.bundle.bin")?
                .ok_or("缺少 GGPK 内的独立特效包。")?;
            if g.find_file_path("Bundles2/poe2lab_vfx.bundle.bin")?
                .is_some()
            {
                return Err("存在多个特效包，已停止卸载。".into());
            }
            g.file
                .seek(SeekFrom::Start(f.data_offset))
                .map_err(|e| e.to_string())?;
            let mut sha = Sha256::new();
            if io::copy(&mut g.file.take(f.data_len), &mut sha).map_err(|e| e.to_string())?
                != f.data_len
            {
                return Err("GGPK 特效包不完整。".into());
            }
            Ok(format!("{:x}", sha.finalize()))
        }
    }
}

/// Unlike generic slot stripping, missing original pointers are never dropped:
/// VFX installs can only replace existing resources. Every affected file must
/// belong to this exact slot and have a readable original counterpart.
fn detach_slot(
    client: &ClientKind,
    idx: &mut BundleIndex,
    slot: usize,
    m: &BackupManifest,
    orig: &IndexScanResult,
) -> Result<(), String> {
    let count = m.vfx_patched_files.len();
    if count == 0 || idx.use_murmur != orig.use_murmur || orig.matched.len() != count {
        return Err("特效清单与原始索引不匹配，或与其他补丁的资源重叠。".into());
    }
    let mut restored = HashSet::new();
    let mut groups: BTreeMap<u32, Vec<&FileRec>> = BTreeMap::new();
    for f in &mut idx.files {
        let pos = f.bundle_index as usize;
        if pos == slot {
            let old = orig
                .matched
                .get(&f.path_hash)
                .ok_or("特效槽含未登记资源。")?;
            if !restored.insert(f.path_hash)
                || f.offset
                    .checked_add(f.size)
                    .is_none_or(|end| end > idx.bundles[slot].uncompressed_size)
                || !orig
                    .bundles
                    .get(old.bundle_index as usize)
                    .is_some_and(|b| {
                        old.offset
                            .checked_add(old.size)
                            .is_some_and(|end| end <= b.uncompressed_size)
                    })
            {
                return Err("特效资源索引重复或越界。".into());
            }
            groups.entry(old.bundle_index).or_default().push(old);
            *f = old.clone();
        } else if pos >= idx.bundles.len() || orig.matched.contains_key(&f.path_hash) {
            return Err("特效路径已由其他资源接管，已停止卸载。".into());
        } else if pos > slot {
            f.bundle_index -= 1;
        }
    }
    if restored.len() != count {
        return Err("特效清单缺少对应资源。".into());
    }
    check_sources(client, &orig.bundles, groups)?;
    idx.bundles.remove(slot);
    Ok(())
}

fn check_sources(
    client: &ClientKind,
    bundles: &[BundleRec],
    groups: BTreeMap<u32, Vec<&FileRec>>,
) -> Result<(), String> {
    let mut cache = None;
    let mut extractor = new_boxed_extractor();
    for (bundle, files) in groups {
        let name = &bundles[bundle as usize].name;
        if name.contains(':')
            || name
                .split(['/', '\\'])
                .any(|s| matches!(s, "" | "." | "..") || s.ends_with(['.', ' ']))
        {
            return Err("特效原始资源路径异常。".into());
        }
        let bytes = read_bundle_bytes_cached_ggpk(client, &mut cache, name)?;
        for f in files {
            decompress_bundle_range_with(
                &mut extractor,
                &bytes,
                f.offset as usize,
                f.size as usize,
                "vfx_original",
            )?;
        }
    }
    Ok(())
}

/// Shared preflight for a live, managed client: remove the old slot only in
/// memory. New VFX content may be staged only over verified original pointers.
pub(crate) struct Active {
    pub manifest: BackupManifest,
    raw: Vec<u8>,
    payload_sha: Option<String>,
    base: IndexScanResult,
    price: bool,
    zh: bool,
}

fn prepare_active(
    client: &ClientKind,
    backup: &Path,
    idx: &mut BundleIndex,
    before: &str,
    incoming: &[String],
) -> Result<Active, String> {
    let count = |pred: fn(&str) -> bool| idx.bundles.iter().filter(|b| pred(&b.name)).count();
    let price = count(is_price_bundle);
    let zh = count(is_zh_bundle);
    let slot = idx.bundles.iter().position(|b| is_vfx_bundle(&b.name));
    let expected_slot = match client {
        ClientKind::Bundles2(_) => VFX_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => VFX_BUNDLE_REL_GGPK,
    };
    if price > 1
        || zh > 1
        || count(is_vfx_bundle) > 1
        || slot.is_some_and(|i| idx.bundles[i].name != expected_slot)
        || idx.bundles.iter().any(|b| b.name == LAYER)
    {
        return Err("存在独立叠加层或补丁槽归属异常，已停止特效操作。".into());
    }
    let state = backup.join("patch_state.json");
    let original = backup.join("orig_index.bin");
    if !check_regular(&state)? || !check_regular(&original)? {
        return Err("缺少原始备份或补丁清单，已停止特效操作。".into());
    }
    let raw = fs::read(&state).map_err(|e| e.to_string())?;
    let m: BackupManifest = serde_json::from_slice(&raw).map_err(|_| "补丁清单损坏。")?;
    if m.patched_index_sha256 != before
        || m.client_kind != kind(client)
        || slot.is_none() != m.vfx_patched_files.is_empty()
        || (price == 0) != m.patched_files.is_empty()
        || (zh == 0) != m.zh_patched_files.is_empty()
    {
        return Err("客户端、已安装补丁或索引与清单不符，已停止特效操作。".into());
    }
    let payload_sha = slot.map(|_| slot_digest(client)).transpose()?;
    if !m.vfx_bundle_sha256.is_empty() && payload_sha.as_ref() != Some(&m.vfx_bundle_sha256) {
        return Err("特效包内容已变化，已停止特效操作。".into());
    }
    let mut probes = m.vfx_patched_files.clone();
    probes.extend_from_slice(incoming);
    let mut base = baseline(client, backup, &idx.bundles, &probes)?;
    if m.patched_files
        .iter()
        .chain(&m.zh_patched_files)
        .chain(&m.imported_files)
        .any(|p| base.matched.contains_key(&idx.hash_path(p)))
    {
        return Err("特效目标与其他补丁的资源重叠，已保留已有修改。".into());
    }
    let mut wanted = HashMap::new();
    for path in incoming {
        let h = idx.hash_path(path);
        wanted.insert(
            h,
            base.matched
                .get(&h)
                .ok_or("新特效路径缺少原版记录。")?
                .clone(),
        );
    }
    let old: HashSet<_> = m
        .vfx_patched_files
        .iter()
        .map(|p| idx.hash_path(p))
        .collect();
    base.matched.retain(|h, _| old.contains(h));
    if idx.bundles[base.bundles.len()..]
        .iter()
        .any(|b| !is_any_custom_bundle(&b.name))
    {
        return Err("存在未登记的额外资源包，已停止特效操作。".into());
    }
    if let Some(i) = slot {
        detach_slot(client, idx, i, &m, &base)?;
    }
    if !incoming.is_empty() {
        // detach_slot already verified the original bytes for retained paths.
        let fresh: Vec<_> = incoming
            .iter()
            .filter(|p| !old.contains(&idx.hash_path(p)))
            .cloned()
            .collect();
        if !fresh.is_empty() {
            check_incoming(client, idx, &fresh, Some(&wanted))?;
        }
    }
    Ok(Active {
        manifest: m,
        raw,
        payload_sha,
        base,
        price: price > 0,
        zh: zh > 0,
    })
}

fn check_incoming(
    client: &ClientKind,
    idx: &BundleIndex,
    incoming: &[String],
    expected: Option<&HashMap<u64, FileRec>>,
) -> Result<(), String> {
    let wanted: HashSet<_> = incoming.iter().map(|p| idx.hash_path(p)).collect();
    let mut found = HashSet::new();
    let mut groups: BTreeMap<u32, Vec<&FileRec>> = BTreeMap::new();
    for f in idx.files.iter().filter(|f| wanted.contains(&f.path_hash)) {
        let b = idx
            .bundles
            .get(f.bundle_index as usize)
            .ok_or("新特效资源包越界。")?;
        if !found.insert(f.path_hash)
            || is_any_custom_bundle(&b.name)
            || f.offset
                .checked_add(f.size)
                .is_none_or(|end| end > b.uncompressed_size)
            || expected.is_some_and(|map| {
                !map.get(&f.path_hash).is_some_and(|old| {
                    (old.bundle_index, old.offset, old.size) == (f.bundle_index, f.offset, f.size)
                })
            })
        {
            return Err("特效目标存在其他补丁或原始指向不一致。".into());
        }
        groups.entry(f.bundle_index).or_default().push(f);
    }
    if found.len() != incoming.len() {
        return Err("特效目标缺失或重复。".into());
    }
    check_sources(client, &idx.bundles, groups)
}

fn ensure_unclaimed(client: &ClientKind) -> Result<(), String> {
    let occupied = match client {
        ClientKind::Bundles2(dir) => {
            dir.join("poe2lab").is_symlink()
                || check_regular(&slot_path(dir, VFX_BUNDLE_REL_BUNDLES2))?
        }
        ClientKind::Ggpk(path) => {
            let mut g = GgpkArchive::open(path, false)?;
            g.find_file_path("Bundles2/Content/poe2lab_vfx.bundle.bin")?
                .is_some()
                || g.find_file_path("Bundles2/poe2lab_vfx.bundle.bin")?
                    .is_some()
        }
    };
    if occupied {
        return Err("特效槽存在归属未知的资源，已保留原文件。".into());
    }
    Ok(())
}

pub(crate) fn prepare_install(
    client: &ClientKind,
    backup: &Path,
    idx: &mut BundleIndex,
    before: &str,
    incoming: &[String],
) -> Result<Option<Active>, String> {
    if backup.is_symlink()
        || check_regular(&backup.join(PENDING))?
        || check_regular(&backup.join("orig_index.bin.pending"))?
    {
        return Err("备份目录异常或安装尚未完成，请先检查并恢复上次操作。".into());
    }
    if !idx.bundles.iter().any(|b| is_vfx_bundle(&b.name)) {
        ensure_unclaimed(client)?;
    }
    if idx.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
        let active = prepare_active(client, backup, idx, before, incoming)?;
        if active.standalone() {
            active.restore_bytes(backup, idx.serialize()?)?;
        }
        return Ok(Some(active));
    }
    let saved = backup.join("orig_index.bin");
    let has_original = check_regular(&saved)?;
    if check_regular(&backup.join("patch_state.json"))? {
        let m = load_manifest(backup).ok_or("原始备份清单损坏。")?;
        if m.third_party_base
            || m.client_kind != kind(client)
            || !m.patched_index_sha256.is_empty()
            || (has_original && m.orig_index_sha256 != before)
        {
            return Err("残留备份与当前索引不一致，已保留已有文件。".into());
        }
    }
    if has_original && digest(&saved, 0)? != before {
        return Err("发现不同版本的原始备份，已停止写入。".into());
    }
    check_incoming(client, idx, incoming, None)?;
    Ok(None)
}

pub(crate) fn recheck_install(
    client: &ClientKind,
    backup: &Path,
    active: Option<&Active>,
) -> Result<(), String> {
    if let Some(active) = active {
        active.recheck(client, backup)?;
    }
    if active.is_none_or(|a| a.payload_sha.is_none()) {
        ensure_unclaimed(client)?;
    }
    Ok(())
}

impl Active {
    fn standalone(&self) -> bool {
        !self.price && !self.zh
    }

    fn restore_bytes(&self, backup: &Path, stripped: Vec<u8>) -> Result<Vec<u8>, String> {
        if !self.standalone() {
            return Ok(stripped);
        }
        // A wholesale return to the original bytes is valid only if removing
        // this slot gives exactly the original logical index, directories too.
        let orig = fs::read(backup.join("orig_index.bin")).map_err(|e| e.to_string())?;
        let rebuilt = sha256_bytes(&decompress_bundle_all_owned(stripped)?);
        if sha256_hex(&orig) != self.manifest.orig_index_sha256
            || sha256_bytes(&decompress_bundle_all(&orig)?) != rebuilt
        {
            return Err("仅移除特效层后仍有额外修改，已保留当前状态。".into());
        }
        Ok(orig)
    }

    fn recheck(&self, client: &ClientKind, backup: &Path) -> Result<(), String> {
        let m = &self.manifest;
        // Check the entire active layer set *after* the potentially long resource
        // validation, immediately before creating a new journal in the other bank.
        let undo = backup.join(UNDO);
        if check_regular(&undo)? {
            let last = Record::read(&undo)?;
            if matches!(client, ClientKind::Ggpk(_)) && last.tail_start != m.ggpk_orig_file_size {
                return Err("GGPK 备份边界与安装记录不一致。".into());
            }
            last.check_current(client, backup)?;
        } else if self.payload_sha.is_some()
            && (m.vfx_bundle_sha256.is_empty()
                || (self.standalone() && matches!(client, ClientKind::Ggpk(_))))
        {
            // No proof of the old slot's bytes or of the GGPK tail we would truncate.
            return Err("缺少可核验的特效包或 GGPK 尾部记录，请保留备份并验证游戏文件。".into());
        }
        if fs::read(backup.join("patch_state.json")).map_err(|e| e.to_string())? != self.raw
            || digest(&backup.join("orig_index.bin"), 0)? != m.orig_index_sha256
            || self
                .payload_sha
                .as_ref()
                .is_some_and(|sha| slot_digest(client).as_ref() != Ok(sha))
        {
            return Err("特效预检后资源已变化，请重新体检。".into());
        }
        Ok(())
    }
}

pub(crate) fn cmd_restore_vfx(
    game_dir: &Path,
    backup: &Path,
    sidecar: Option<&Path>,
    expected: Option<&str>,
) -> Result<Value, String> {
    if backup.is_symlink() || check_regular(&backup.join(PENDING))? {
        return Err("备份目录异常或上次安装中断，请先体检并撤销上次安装。".into());
    }
    let client = detect_client(game_dir)?;
    let bytes = read_current_index_bytes(&client)?;
    let before = sha256_hex(&bytes);
    if expected.is_some_and(|s| !s.eq_ignore_ascii_case(&before)) {
        return Err("[index_changed_after_extract] 特效卸载前索引已变化，请重新体检。".into());
    }
    let mut idx = BundleIndex::parse(&bytes)?;
    drop(bytes);
    if !idx.bundles.iter().any(|b| is_vfx_bundle(&b.name)) {
        return Ok(json!({
            "ok":true,"already_clean":true,"restored":false,"restored_vfx_count":0,
            "preserved_price":idx.bundles.iter().any(|b| is_price_bundle(&b.name)),
            "preserved_zh":idx.bundles.iter().any(|b| is_zh_bundle(&b.name)),"index_sha256":before,
            "message":"当前未安装独立特效层，无需卸载。"
        }));
    }
    expected.ok_or("特效卸载缺少索引预检。")?;
    let state = backup.join("patch_state.json");
    let active = prepare_active(&client, backup, &mut idx, &before, &[])?;
    let standalone = active.standalone();
    let stripped = idx.serialize()?;
    drop(idx);
    let next = active.restore_bytes(backup, stripped)?;
    let after = sha256_hex(&next);
    active.recheck(&client, backup)?;
    let Active {
        manifest: mut m,
        price,
        zh,
        base,
        ..
    } = active;
    let journal = Journal::begin(
        &client,
        backup,
        &before,
        &after,
        false,
        standalone.then_some(Rewind::Original),
    )?;
    match &client {
        ClientKind::Bundles2(dir) => {
            atomic_write_file(&dir.join("_.index.bin"), &next)?;
            fs::remove_file(slot_path(dir, VFX_BUNDLE_REL_BUNDLES2)).map_err(|e| e.to_string())?;
        }
        ClientKind::Ggpk(path) if !standalone => {
            let mut g = GgpkArchive::open(path, true)?;
            let hashes = GgpkOrigHashes::from_manifest(&m).ok_or("GGPK 原版锚点缺失。")?;
            g.remove_bundle_and_update_index(VFX_BUNDLE_REL_GGPK, "", &next, &hashes)?;
        }
        ClientKind::Ggpk(_) => {} // Journal already rewound to the verified original.
    }
    drop(next);
    #[cfg(test)]
    if FAIL_AFTER_WRITE.with(|flag| flag.replace(false)) {
        return Err("simulated vfx uninstall interruption".into());
    }
    let check = read_current_index_bytes(&client)?;
    if sha256_hex(&check) != after {
        return Err("卸载后索引校验失败。".into());
    }
    let verified = scan_index_for_paths(check, &m.vfx_patched_files)?;
    if verified.bundles.iter().any(|b| is_vfx_bundle(&b.name))
        || verified.bundles.iter().any(|b| is_price_bundle(&b.name)) != price
        || verified.bundles.iter().any(|b| is_zh_bundle(&b.name)) != zh
        || base.matched.iter().any(|(h, src)| {
            !verified.matched.get(h).is_some_and(|dst| {
                (src.bundle_index, src.offset, src.size) == (dst.bundle_index, dst.offset, dst.size)
            })
        })
    {
        return Err("卸载后补丁槽或原始资源指向校验失败。".into());
    }
    let restored_paths = std::mem::take(&mut m.vfx_patched_files);
    let restored = restored_paths.len();
    m.vfx_bundle_sha256.clear();
    if standalone {
        m.patched_index_sha256.clear();
        m.ggpk_orig_root_hash.clear();
        m.ggpk_orig_b2_hash.clear();
        m.ggpk_orig_content_hash.clear();
        m.ggpk_orig_idx_hash.clear();
    } else {
        m.patched_index_sha256 = after.clone();
    }
    save_manifest(backup, &m)?;
    if fs::read(&state).map_err(|e| e.to_string())?
        != serde_json::to_vec_pretty(&m).map_err(|e| e.to_string())?
    {
        return Err("特效卸载清单回读失败。".into());
    }
    journal.commit()?;

    // Optional legacy reporting file, never an authority or arbitrary write target.
    let mut result = json!({
        "ok":true,"restored":true,"restored_vfx_count":restored,
        "preserved_price":price,"preserved_zh":zh,
        "index_sha256":after,"verified_readback":true,
        "message":format!("已卸载特效层，恢复 {restored} 项资源。")
    });
    if let Some(path) = sidecar.filter(|p| *p != state) {
        let report = br#"{"vfx_patched_count":0,"vfx_patched_files":[],"restored":true}"#;
        if path != backup.join("vfx_manifest.json")
            || !matches!(check_regular(path), Ok(true))
            || !fs::read(path)
                .ok()
                .and_then(|raw| serde_json::from_slice::<Value>(&raw).ok())
                .is_some_and(|v| {
                    v["orig_index_sha256"] == m.orig_index_sha256
                        && v["vfx_patched_files"] == json!(restored_paths)
                })
            || atomic_write_file(path, report).is_err()
        {
            result["warning"] = json!("特效层已卸载，外部报告未更新。");
        }
    }
    Ok(result)
}
