//! Only vetted virtual resources cross the boundary from a local package to
//! the existing backup/merge tool. Never copy an index or launch a pack's tools.
use super::{
    emit_patch_progress, get_bundle_tool_exe,
    patch_guard::{self, Impact, PatchSnapshot},
    patch_lock, resolve_game_dir, AppState, BundleToolClient, Datc64Table, CSD_FILES,
};
use poe2lab_engines::{
    font_vfx_engine::decode_utf16le_or_utf8,
    local_patches::{
        resolve_local_patches, scan_local_patches, validate_ui_fonts, LocalPatchCatalog,
    },
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::{Path, PathBuf},
};
use tauri::{AppHandle, State};

#[tauri::command]
pub async fn patch_scan_local(root: String) -> Result<LocalPatchCatalog, String> {
    tokio::task::spawn_blocking(move || scan_local_patches(Path::new(&root)))
        .await
        .map_err(|_| "扫描补丁目录时发生异常。")?
}

const PACK_ERROR: &str = "整包缺少配套资源、格式不支持或数据损坏。请检查版本或选择解包后的资源。";
const MIB: u64 = 1024 * 1024;

fn pack_paths() -> BTreeSet<String> {
    let mut list = BTreeSet::new();
    for name in CSD_FILES
        .iter()
        .copied()
        .chain(["tablet_stat_descriptions.csd"])
    {
        list.insert(format!("data/statdescriptions/{name}"));
    }
    for lang in ["simplified chinese", "traditional chinese"] {
        for name in [
            "baseitemtypes",
            "words",
            "clientstrings",
            "minimapicons",
            "endgamemaps",
            "mappins",
            "incursion2rooms",
            "incursion2medallions",
            "ultimatummodifiers",
            "chests",
            "clientstrings2",
            "worldareas",
            "npcs",
            "npctalk",
            "commands",
            "blightcraftingitems",
            "archnemesismods",
        ] {
            list.insert(format!("data/balance/{lang}/{name}.datc64"));
        }
    }
    for tier in 1..=16 {
        list.insert(format!("art/2ditems/maps/endgamemaps/endgamemap{tier}.dds"));
    }
    for kind in [
        "breach",
        "delirium",
        "expedition",
        "ritual",
        "generic",
        "mapboss",
        "abyss",
        "incursion",
    ] {
        list.insert(format!(
            "art/2ditems/currency/precursortablets/precursortablet{kind}.dds"
        ));
    }
    for gem in ["skill", "support", "spirit"] {
        list.insert(format!("art/2ditems/gems/uncut{gem}gem.dds"));
    }
    let headers: Vec<_> = list
        .iter()
        .filter(|s| s.ends_with(".dds"))
        .map(|s| format!("{s}.header"))
        .collect();
    list.extend(headers);
    list
}

fn unpack_bundle(
    exe: &Path,
    root: &Path,
    scratch: &Path,
) -> Result<BTreeMap<String, Vec<u8>>, String> {
    // Probe an isolated snapshot. No other locally installed bundles (including
    // a game in an ancestor directory) are eligible for inclusion in the plan.
    let source = scratch.join("source");
    let b2 = source.join("Bundles2");
    fs::create_dir_all(&b2).map_err(|_| PACK_ERROR)?;
    let mut owners = BTreeSet::new();
    let mut total = 0;
    for item in fs::read_dir(root.join("Bundles2")).map_err(|_| PACK_ERROR)? {
        let item = item.map_err(|_| PACK_ERROR)?;
        let meta = fs::symlink_metadata(item.path()).map_err(|_| PACK_ERROR)?;
        let name = item.file_name().to_string_lossy().to_ascii_lowercase();
        total += meta.len();
        if !meta.is_file()
            || meta.len() > 512 * MIB
            || total > 1024 * MIB
            || !name
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_- .".contains(&b))
        {
            return Err(PACK_ERROR.into());
        }
        if let Some(owner) = name.strip_suffix(".bundle.bin") {
            owners.insert(owner.to_string());
        } else if name != "_.index.bin" {
            return Err(PACK_ERROR.into());
        }
        fs::copy(item.path(), b2.join(name)).map_err(|_| PACK_ERROR)?;
    }
    let reader = BundleToolClient::new(exe.to_owned(), source, None);
    let allowed: Vec<_> = pack_paths().into_iter().collect();
    let inspect = patch_guard::probe(&reader, &allowed).map_err(|_| PACK_ERROR)?;
    let ins = inspect
        .parsed_json
        .filter(|v| inspect.exit_code == 0 && v["ok"] == true && v["target_bundles"].is_object())
        .ok_or(PACK_ERROR)?;
    let paths: Vec<_> = allowed
        .into_iter()
        .filter(|p| {
            ins["target_bundles"][p]
                .as_str()
                .is_some_and(|b| owners.contains(&b.to_ascii_lowercase()))
        })
        .collect();
    if paths.is_empty() {
        return Err("整包未包含可导入的功能资源。若为还原包，请使用工具内的还原功能。".into());
    }
    let output = scratch.join("unpacked");
    let extracted = reader
        .extract(&output, &paths, true, |_| {})
        .map_err(|_| PACK_ERROR)?;
    if extracted.exit_code != 0 {
        return Err(PACK_ERROR.into());
    }
    let mut files = BTreeMap::new();
    let mut size = 0;
    for path in paths {
        let p = output.join(&path);
        let length = fs::metadata(&p).map_err(|_| PACK_ERROR)?.len();
        size += length;
        if length == 0 || length > 64 * MIB || size > 384 * MIB {
            return Err(PACK_ERROR.into());
        }
        files.insert(path, fs::read(p).map_err(|_| PACK_ERROR)?);
    }
    Ok(files)
}

fn validate_pair(path: &str, candidate: &[u8], live: &[u8]) -> Result<(), String> {
    if candidate.is_empty() || live.is_empty() {
        return Err("资源为空，已停止安装。".into());
    }
    if path.ends_with(".datc64") {
        let err = "数据表结构或物品编号与当前游戏版本不匹配，请选择相同区服和版本的补丁。";
        let a = Datc64Table::parse(candidate).map_err(|_| err)?;
        let b = Datc64Table::parse(live).map_err(|_| err)?;
        if (a.row_count, a.row_len) != (b.row_count, b.row_len) || a.row_count == 0 {
            return Err(err.into());
        }
        if path.ends_with("/baseitemtypes.datc64")
            && (0..a.row_count).any(|r| {
                let key = b.read_string(r, 0);
                key.is_none() || a.read_string(r, 0) != key
            })
        {
            return Err(err.into());
        }
    } else if path.ends_with(".xml") {
        validate_ui_fonts(candidate, live)?;
    } else if path.ends_with(".csd") {
        let head = decode_utf16le_or_utf8(&candidate[..candidate.len().min(8192)]);
        if !["description", "include", "no_description", "//", "#"]
            .iter()
            .any(|s| head.trim_start().starts_with(s))
            || (candidate.starts_with(&[0xff, 0xfe]) && candidate.len() % 2 != 0)
        {
            return Err("词缀描述内容或编码异常，请选择完整补丁。".into());
        }
    } else if path.ends_with(".dds") || path.ends_with(".dds.header") {
        let offset = if path.ends_with(".header") { 28 } else { 0 };
        let end = offset
            + if live.get(offset + 84..offset + 88) == Some(b"DX10") {
                148
            } else {
                128
            };
        if live.len() < end
            || live.len() != candidate.len()
            || live.get(offset..offset + 4) != Some(b"DDS ")
            || candidate[..end] != live[..end]
        {
            return Err("图标尺寸、像素格式或纹理头与当前客户端不同，已停止安装。".into());
        }
    } else {
        return Err("发现未支持的资源类型。".into());
    }
    Ok(())
}

// Some multi-version packs include descriptions for skills absent from this
// client's index. An unreadable bundle is NOT an absent skill. Never skip it,
// a non-CSD file, or anything that a retained description needs.
fn optional_descriptions(
    files: &BTreeMap<String, Vec<u8>>,
    report: &Value,
) -> Result<BTreeSet<String>, String> {
    let incomplete = "客户端资源读取不完整，请检查游戏文件后重试。";
    if report["ok"] != true
        || !report["missing_bundles"]
            .as_array()
            .is_some_and(Vec::is_empty)
        || !report["missing_bundle_paths"]
            .as_array()
            .is_some_and(Vec::is_empty)
    {
        return Err(incomplete.into());
    }
    let mut skip = BTreeSet::new();
    for path in report["missing"].as_array().ok_or(incomplete)? {
        let path = path.as_str().ok_or(incomplete)?;
        if !path.ends_with(".csd") || !files.contains_key(path) {
            return Err("补丁缺少对应的客户端资源，请核对区服和游戏版本。".into());
        }
        skip.insert(path.to_owned());
    }
    if skip.is_empty() {
        return Ok(skip);
    }
    if skip.len() == files.len() {
        return Err("当前客户端没有所选补丁对应的资源，已停止安装。".into());
    }
    let missing_names = skip
        .iter()
        .filter_map(|path| path.rsplit('/').next())
        .collect::<BTreeSet<_>>();
    for (path, bytes) in files {
        if !path.ends_with(".csd") || skip.contains(path) {
            continue;
        }
        let text = decode_utf16le_or_utf8(bytes);
        for line in text.lines().map(str::trim_start) {
            let Some(prefix) = line.get(..7) else {
                continue;
            };
            if !prefix.eq_ignore_ascii_case("include") {
                continue;
            }
            let arg = line[7..].trim_start();
            let target = if let Some(quoted) = arg.strip_prefix(['"', '\'']) {
                quoted.split(['"', '\'']).next().unwrap_or_default()
            } else {
                arg.split_whitespace().next().unwrap_or_default()
            };
            let normalized = target.replace('\\', "/").to_ascii_lowercase();
            // Different skill folders often have descriptions with the same
            // basename. Compare absolute game paths in full, not by basename.
            let full_path = normalized.starts_with("data/statdescriptions/")
                && !normalized.split('/').any(|s| matches!(s, "" | "." | ".."));
            if !normalized.ends_with(".csd")
                || (full_path && skip.contains(&normalized))
                || (!full_path
                    && missing_names.contains(normalized.rsplit('/').next().unwrap_or_default()))
            {
                return Err("词缀补丁引用了缺失或无法确认的描述文件，已停止安装。请换用匹配当前版本的补丁。".into());
            }
        }
    }
    Ok(skip)
}

#[tauri::command]
pub async fn patch_apply_local(
    app: AppHandle,
    state: State<'_, AppState>,
    game_dir: String,
    root: String,
    ids: Vec<String>,
    plan_token: Option<String>,
) -> Result<Value, String> {
    if game_dir.trim().is_empty() {
        return Err("请先设置游戏目录。".into());
    }
    let game = resolve_game_dir(&state, Some(&game_dir))?;
    let realm = super::validate_patch_target(&game, &state.cfg.get().realm)?.realm;
    let client = BundleToolClient::new(get_bundle_tool_exe()?, PathBuf::from(game), None);
    tokio::task::spawn_blocking(move || {
        install(
            &client,
            &realm,
            Path::new(&root),
            &ids,
            plan_token.as_deref(),
            |pct, stage, detail, status| {
                emit_patch_progress(&app, pct, stage, detail, status);
            },
        )
    })
    .await
    .map_err(|_| "本地补丁处理发生异常。")?
}

fn asset_realm(path: &str) -> Option<&'static str> {
    if path.starts_with("data/balance/simplified chinese/")
        || matches!(path, "metadata/ui/uisettings.tencent.xml" | "metadata/ui/uisettings.simplified chinese.xml")
    {
        Some("cn")
    } else if path.starts_with("data/balance/traditional chinese/")
        || path == "metadata/ui/uisettings.traditional chinese.xml"
    {
        Some("global")
    } else {
        None
    }
}

// Some packages include both locale trees. Never stage the other server's
// tables just because they also happen to exist in this client's index.
fn filter_locales(files: &mut BTreeMap<String, Vec<u8>>, realm: &str) -> Result<usize, String> {
    let before = files.len();
    let has_local = files.keys().any(|p| asset_realm(p) == Some(realm));
    files.retain(|p, _| asset_realm(p).is_none_or(|target| target == realm));
    let skipped = before - files.len();
    if skipped > 0 && !has_local {
        return Err("补丁仅包含另一服的专用语言表或字体。请核对区服，或单独选择通用资源。".into());
    }
    Ok(skipped)
}

fn install(
    client: &BundleToolClient,
    realm: &str,
    root: &Path,
    ids: &[String],
    plan_token: Option<&str>,
    progress: impl Fn(u8, &str, &str, &str),
) -> Result<Value, String> {
    let _guard = patch_lock()?;
    patch_guard::ensure_closed(client)?;
    let tmp = tempfile::tempdir().map_err(|_| "创建临时工作目录失败。")?;
    let mut plan = resolve_local_patches(root, ids)?;
    let whole = !plan.bundles.is_empty();
    if let Some(source) = plan.bundles.first() {
        if source.canonicalize().ok() == client.game_dir.canonicalize().ok() {
            return Err("所选补丁源与游戏目录相同，请重新选择。".into());
        }
        plan.files = unpack_bundle(&client.exe_path, source, tmp.path())?;
    }
    let other_locale = filter_locales(&mut plan.files, realm)?;
    if plan.files.is_empty() {
        return Err("未选择有效补丁资源。".into());
    }
    let paths = plan.files.keys().cloned().collect::<Vec<_>>();
    let snap = PatchSnapshot::read(client, &paths)?;
    let live = tmp.path().join("live");
    let result = client.extract(&live, &paths, true, |_| {})?;
    if result.exit_code != 0 {
        return Err("读取客户端资源失败，请检查游戏完整性。".into());
    }
    let skip = optional_descriptions(
        &plan.files,
        result.parsed_json.as_ref().ok_or("资源清单读取失败。")?,
    )?;
    let mut identical = plan.identical;
    let mut conflicts = plan
        .overwrites
        .into_iter()
        .filter(|vp| plan.files.contains_key(vp) && !skip.contains(vp))
        .collect::<BTreeSet<_>>();
    let selected_conflicts = conflicts.len();
    let mut installed_conflicts = 0;
    let mut fingerprint = Sha256::new();
    let stage = tmp.path().join("stage");
    let mut changed = 0;
    let mut categories = BTreeMap::<&str, usize>::new();
    for (vp, bytes) in &plan.files {
        fingerprint.update(Sha256::digest(vp.as_bytes()));
        fingerprint.update(Sha256::digest(bytes));
        if skip.contains(vp) {
            fingerprint.update([0]);
            continue;
        }
        let current = fs::read(live.join(vp)).map_err(|_| {
            "补丁含当前客户端缺失的资源，已停止安装。请核对区服、游戏版本或换用单独的功能包。"
        })?;
        fingerprint.update([1]);
        fingerprint.update(Sha256::digest(&current));
        if current == *bytes {
            identical += 1;
            continue;
        }
        validate_pair(vp, bytes, &current)?;
        if snap.installed.contains(vp) {
            installed_conflicts += 1;
            conflicts.insert(vp.clone());
        }
        changed += 1;
        let kind = match vp.rsplit('.').next() {
            Some("csd") => "词缀",
            Some("datc64") => "数据表",
            Some("xml") => "界面",
            _ => "图标",
        };
        *categories.entry(kind).or_default() += 1;
        if plan_token.is_some() {
            let output = stage.join(vp);
            fs::create_dir_all(output.parent().unwrap()).map_err(|_| "准备临时目录失败。")?;
            fs::write(output, bytes).map_err(|_| "暂存资源失败，请检查磁盘空间。")?;
        }
    }
    if changed == 0 {
        if !skip.is_empty() {
            return Err(format!(
                "当前版本缺少 {} 个词缀文件，其余资源均相同，未写入任何内容。",
                skip.len()
            ));
        }
        return Err("兼容：所选资源与客户端完全相同，无需重复安装。".into());
    }
    let counts = categories
        .iter()
        .map(|(kind, count)| format!("{kind} {count}"))
        .collect::<Vec<_>>()
        .join("、");
    let mut summary = format!("将写入 {changed} 个文件（{counts}），其余路径保留。\n与已装补丁重叠 {installed_conflicts} 个，跳过 {identical} 个相同项。");
    if whole {
        summary.push_str("\n只提取支持的资源，不使用整包索引。");
    } else if selected_conflicts > 0 {
        summary.push_str(&format!(
            "\n所选补丁之间有 {selected_conflicts} 个同路径文件内容不同，以最后勾选的为准。"
        ));
    }
    if other_locale > 0 {
        summary.push_str(&format!("\n已排除其他区服的 {other_locale} 个专用文件。"));
    }
    if !skip.is_empty() {
        summary.push_str(&format!(
            "\n当前版本没有 {} 个词缀文件，将跳过这些文件，只安装其余匹配项。",
            skip.len()
        ));
    }
    let binding = json!(["local", realm, root, ids, format!("{:x}", fingerprint.finalize())]);
    if let Some(preview) = snap.confirm(
        client,
        binding,
        plan_token,
        Impact {
            files: changed,
            overwrites: conflicts.len(),
            identical,
            partial: !skip.is_empty(),
            ..Default::default()
        },
        &summary,
    )? {
        return Ok(preview);
    }
    let result = patch_guard::apply_stage(client, &stage, &snap.index, snap.price, false, |ev| {
        progress(
            ev.percent.min(98),
            "apply_local",
            "正在写入并校验本地资源…",
            "running",
        );
    })?;
    if !patch_guard::verified(&result) {
        progress(100, "error", "本地补丁写入或校验失败。", "error");
        let (_, error, hint) = super::diagnose_bundle_tool_failure(&result, "本地补丁安装");
        return Err(format!("{error} {hint}"));
    }
    let mut message = format!(
        "已安装并回读校验 {changed} 个本地资源，涉及 {} 个冲突路径。",
        conflicts.len()
    );
    if !skip.is_empty() {
        message.push_str(&format!("已跳过 {} 个当前版本没有的词缀文件。", skip.len()));
    }
    progress(100, "done", &message, "done");
    Ok(json!({"ok":true, "message":message, "files":changed}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn local_inputs_never_install_the_other_realms_fonts_or_tables() {
        let both = BTreeMap::from([
            ("metadata/ui/uisettings.tencent.xml".into(), vec![1]),
            ("data/balance/traditional chinese/words.datc64".into(), vec![2]),
            ("data/statdescriptions/example.csd".into(), vec![3]),
        ]);
        for realm in ["global", "cn"] {
            let mut files = both.clone();
            assert_eq!(filter_locales(&mut files, realm).unwrap(), 1);
            assert_eq!(files.len(), 2);
            assert_eq!(files.contains_key("metadata/ui/uisettings.tencent.xml"), realm == "cn");
            assert!(filter_locales(&mut files, if realm == "cn" { "global" } else { "cn" }).is_err());
        }
    }

    #[test]
    fn rejects_incompatible_table_versions_and_icon_layouts() {
        let a = Datc64Table::build_synthetic(16, 3).to_bytes();
        let b = Datc64Table::build_synthetic(16, 2).to_bytes();
        assert!(validate_pair("data/balance/t.datc64", &a, &b).is_err());
        assert!(validate_pair("data/balance/t.datc64", &a, &a).is_ok());
        assert!(validate_pair("icon.dds", b"DDS ", b"DDS ").is_err());
        assert!(validate_pair("a.csd", b"MZ", b"description").is_err());
    }

    #[test]
    fn only_unreferenced_descriptions_may_be_skipped() {
        let missing = "data/statdescriptions/extra.csd";
        let mut files = BTreeMap::from([(missing.into(), b"description".to_vec())]);
        let mut report = json!({"ok":true, "missing":[missing], "missing_bundles":[], "missing_bundle_paths":[]});
        assert!(optional_descriptions(&files, &report).is_err());
        let main = "data/statdescriptions/main.csd";
        files.insert(
            main.into(),
            br#"include "Data/StatDescriptions/another/extra.csd""#.to_vec(),
        );
        assert_eq!(optional_descriptions(&files, &report).unwrap().len(), 1);
        files.insert(
            main.into(),
            br#"include "Data\StatDescriptions\EXTRA.csd""#.to_vec(),
        );
        assert!(optional_descriptions(&files, &report).is_err());
        files.insert(
            main.into(),
            "  INCLUDE extra.csd"
                .encode_utf16()
                .flat_map(u16::to_le_bytes)
                .collect(),
        );
        assert!(optional_descriptions(&files, &report).is_err());
        files.insert(main.into(), b"description".to_vec());
        report["missing_bundle_paths"] = json!([missing]);
        assert!(optional_descriptions(&files, &report).is_err());
        report["missing_bundle_paths"] = json!([]);
        files.insert("icon.dds".into(), b"DDS ".to_vec());
        report["missing"] = json!(["icon.dds"]);
        assert!(optional_descriptions(&files, &report).is_err());
        assert!(optional_descriptions(&files, &Value::Null).is_err());
    }

    #[test]
    #[ignore = "read-only comparison between local CSD packages and a fixture client index"]
    fn check_local_descriptions_against_fixture_index() {
        let root = PathBuf::from(std::env::var_os("POE_PATCH_FIXTURES").unwrap());
        let game = PathBuf::from(std::env::var_os("POE_TEST_PACK").unwrap());
        let exe = Path::new(env!("CARGO_MANIFEST_DIR")).join("resources/poe2lab_bundle_tool.exe");
        let client = BundleToolClient::new(exe, game, None);
        let catalog = scan_local_patches(&root).unwrap();
        let item = catalog
            .packages
            .iter()
            .max_by_key(|p| p.file_count)
            .unwrap();
        let plan = resolve_local_patches(&root, std::slice::from_ref(&item.id)).unwrap();
        let paths: Vec<_> = plan.files.keys().cloned().collect();
        assert!(paths.iter().all(|p| p.ends_with(".csd")));
        let ins = patch_guard::probe(&client, &paths)
            .unwrap()
            .parsed_json
            .unwrap();
        assert_eq!(ins["ok"], true);
        let missing = paths
            .iter()
            .filter(|p| ins["target_bundles"][*p].is_null())
            .collect::<Vec<_>>();
        let report =
            json!({"ok":true, "missing":missing, "missing_bundles":[], "missing_bundle_paths":[]});
        let skip = optional_descriptions(&plan.files, &report).unwrap();
        println!(
            "CSD 总数 {}，索引匹配 {}，无引用可跳过 {}",
            paths.len(),
            paths.len() - skip.len(),
            skip.len()
        );
        assert!(skip.len() < paths.len());
    }

    #[test]
    #[ignore = "uses a temporary copy of a local Bundles2 fixture; no game installation needed"]
    fn local_import_roundtrip_in_disposable_copy() {
        let root = PathBuf::from(std::env::var_os("POE_TEST_PACK").unwrap());
        let exe = Path::new(env!("CARGO_MANIFEST_DIR")).join("resources/poe2lab_bundle_tool.exe");
        let tmp = tempfile::tempdir().unwrap();
        let files = unpack_bundle(&exe, &root, tmp.path()).unwrap();
        let client = BundleToolClient::new(exe, tmp.path().join("source"), None);
        let index = client.game_dir.join("Bundles2/_.index.bin");
        let digest = || Sha256::digest(fs::read(&index).unwrap());
        let before = digest();
        let mut modified = BTreeMap::new();
        for (vp, mut bytes) in files
            .into_iter()
            .filter(|(p, _)| p.ends_with(".csd"))
            .take(2)
        {
            let fixture = tempfile::tempdir_in(tmp.path()).unwrap();
            let file = fixture.path().join(&vp);
            fs::create_dir_all(file.parent().unwrap()).unwrap();
            bytes.extend_from_slice(if bytes.starts_with(&[0xff, 0xfe]) {
                b"\r\0\n\0"
            } else {
                b"\r\n"
            });
            fs::write(&file, &bytes).unwrap();
            fs::write(
                fixture
                    .path()
                    .join("data/statdescriptions/absent_fixture.csd"),
                b"description",
            )
            .unwrap();
            let catalog = scan_local_patches(fixture.path()).unwrap();
            let ids = [catalog.packages[0].id.clone()];
            let apply = |token| install(&client, "global", fixture.path(), &ids, token, |_, _, _, _| {});
            let previous = digest();
            let preview = apply(None).unwrap();
            assert_eq!(preview["status"], "overwrite");
            assert_eq!(preview["overwrites"], 1);
            assert!(preview["message"].as_str().unwrap().contains("将跳过"));
            assert!(apply(Some("expired")).is_err());
            assert_eq!(previous, digest());
            let result = apply(preview["plan_token"].as_str()).unwrap();
            assert_eq!(result["ok"], true);
            assert!(apply(None).unwrap_err().contains("其余资源均相同"));
            modified.insert(vp, bytes);
        }
        assert_eq!(modified.len(), 2);
        let output = tmp.path().join("readback");
        let paths = modified.keys().cloned().collect::<Vec<_>>();
        assert_eq!(
            client
                .extract(&output, &paths, true, |_| {})
                .unwrap()
                .exit_code,
            0
        );
        for (vp, bytes) in modified {
            assert!(fs::read(output.join(&vp)).unwrap() == bytes);
        }
        assert_eq!(client.restore(false, |_| {}).unwrap().exit_code, 0);
        assert_eq!(digest(), before);
    }

    #[test]
    #[ignore = "read-only verification against local package fixtures"]
    fn read_pack_fixtures() {
        let root = PathBuf::from(std::env::var_os("POE_PATCH_FIXTURES").unwrap());
        let catalog = scan_local_patches(&root).unwrap();
        let exe = Path::new(env!("CARGO_MANIFEST_DIR")).join("resources/poe2lab_bundle_tool.exe");
        let mut counts = BTreeMap::new();
        let mut types = BTreeMap::<&str, (usize, usize, usize)>::new();
        let mut verified = 0;
        for item in catalog
            .packages
            .into_iter()
            .filter(|p| p.id.starts_with("bundle-"))
        {
            let plan = resolve_local_patches(&root, &[item.id]).unwrap();
            let dir = tempfile::tempdir().unwrap();
            let files = unpack_bundle(&exe, &plan.bundles[0], dir.path()).unwrap();
            for (p, bytes) in &files {
                validate_pair(p, bytes, bytes).unwrap();
            }
            for suffix in [".csd", ".datc64", ".dds", ".dds.header"] {
                let count = files.keys().filter(|p| p.ends_with(suffix)).count();
                let stats = types.entry(suffix).or_insert((count, count, 0));
                stats.0 = stats.0.min(count);
                stats.1 = stats.1.max(count);
                stats.2 += count;
            }
            *counts.entry(files.len()).or_insert(0usize) += 1;
            verified += 1;
        }
        println!("检测整包 {}，跳过 {}，通过 {verified}；每包资源数分布 {counts:?}；资源类型（最少、最多、总数）{types:?}",
            verified + catalog.skipped_bundles, catalog.skipped_bundles);
        assert!(!counts.is_empty());
    }
}
