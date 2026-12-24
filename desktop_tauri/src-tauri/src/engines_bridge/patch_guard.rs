//! Read-only preflight shared by every writer. Never send bundle names to the UI.
use super::{diagnose_bundle_tool_failure, is_poe2_running, BundleToolClient};
use poe2lab_engines::patch_engine::{BundleToolResult, PatchProgressEvent};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
    sync::{Mutex, MutexGuard},
};

// Includes restore and backup deletion, not just writes from the current page.
static PATCH_LOCK: Mutex<()> = Mutex::new(());

pub(super) fn patch_lock() -> Result<MutexGuard<'static, ()>, String> {
    PATCH_LOCK
        .try_lock()
        .map_err(|_| "另一项补丁操作正在进行，请稍后重试。".into())
}

pub(super) fn ensure_closed(client: &BundleToolClient) -> Result<(), String> {
    if is_poe2_running(Some(&client.game_dir.to_string_lossy())).running {
        return Err("请完全退出游戏后再安装补丁。".into());
    }
    Ok(())
}

pub(super) fn probe(
    client: &BundleToolClient,
    paths: &[String],
) -> Result<BundleToolResult, String> {
    if paths.is_empty() {
        return client.inspect(false, |_| {});
    }
    let tmp = tempfile::tempdir().map_err(|_| "创建预检目录失败")?;
    let file = tmp.path().join("paths.json");
    fs::write(&file, json!(paths).to_string()).map_err(|_| "准备资源清单失败")?;
    client.run_subcommand(
        "inspect",
        &[
            "--probe-paths-file".into(),
            file.to_string_lossy().into_owned(),
        ],
        |_| {},
    )
}

fn valid_sha(v: &Value) -> bool {
    v.as_str()
        .is_some_and(|s| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()))
}

// Some whole-index packages use an official-looking Tiny.* name. They redirect
// unrelated text tables and descriptions into one loose bundle. A name-only
// "third_party_detected" check misses these on both CN and global clients.
fn mixed_bundles(ins: &Value) -> BTreeSet<&str> {
    let mut groups = BTreeMap::<&str, (usize, usize)>::new();
    for (path, name) in ins["target_bundles"].as_object().into_iter().flatten() {
        let Some(name) = name.as_str() else { continue };
        if !name.to_ascii_lowercase().starts_with("tiny.") {
            continue;
        }
        let counts = groups.entry(name).or_default();
        if path.ends_with(".datc64") {
            counts.0 += 1;
        }
        if path.ends_with(".csd") {
            counts.1 += 1;
        }
    }
    groups
        .into_iter()
        .filter_map(|(name, (dat, csd))| (dat >= 1 && csd >= 2).then_some(name))
        .collect()
}

pub(super) fn has_external(ins: &Value) -> bool {
    ins["third_party_detected"] == true
        || ins["external_modified_after_patch"] == true
        || ins["third_party_base"] == true
        || !mixed_bundles(ins).is_empty()
}

pub(super) struct PatchSnapshot {
    pub index: String,
    pub price: bool,
    pub zh: bool,
    pub vfx: bool,
    pub tablets: bool,
    pub external: bool,
    pub changed: bool,
    pub installed: BTreeSet<String>,
    backup_hash: String,
}

impl PatchSnapshot {
    pub fn read(client: &BundleToolClient, paths: &[String]) -> Result<Self, String> {
        Self::read_preflight(client, paths, &[])
    }

    // Translation prerequisites describe the input index, not files to stage
    // into the price slot. In particular, a translation-only install stays so.
    pub fn read_preflight(client: &BundleToolClient, paths: &[String], required: &[String]) -> Result<Self, String> {
        let mut all = paths.to_vec();
        all.extend_from_slice(required);
        let result = probe(client, &all)?;
        if result.exit_code != 0 {
            let (_, detail, hint) = diagnose_bundle_tool_failure(&result, "补丁预检");
            return Err(format!("{detail} {hint}"));
        }
        let ins = result.parsed_json.ok_or("预检未返回有效的资源清单。")?;
        if ins["ok"] != true
            || !valid_sha(&ins["index_sha256"])
            || !ins["target_bundles"].is_object()
            || !ins["is_patched"].is_boolean()
        {
            return Err("客户端索引状态不完整，已停止安装。请检查本地补丁组件。".into());
        }
        if !required.is_empty() {
            super::translation::check_writer(&ins)?;
        }
        if required.iter().any(|path| !ins["target_bundles"][path.as_str()].is_string()) {
            return Err("国际服语言、字体或物品表缺失，请先从相应启动器验证游戏完整性。".into());
        }
        let mut snap = Self::from_inspect(&ins);
        if ins["is_patched"] == true {
            if ins["has_backup"] != true || !valid_sha(&ins["orig_index_sha256"]) {
                return Err("已有补丁缺少有效的原版备份，请先在启动器验证游戏文件。".into());
            }
            let manifest: Value = fs::read(client.backup_dir.join("patch_state.json"))
                .ok()
                .and_then(|bytes| serde_json::from_slice(&bytes).ok())
                .ok_or("缺少有效的补丁清单，请先在启动器验证游戏文件。")?;
            if !valid_sha(&manifest["patched_index_sha256"])
                || manifest["orig_index_sha256"] != ins["orig_index_sha256"]
                || (snap.price
                    && !manifest["patched_files"]
                        .as_array()
                        .is_some_and(|a| !a.is_empty()))
            {
                return Err("补丁清单与原版备份不匹配，已停止安装。".into());
            }
            if snap.zh {
                snap.add_paths(&manifest["zh_patched_files"]);
            }
            snap.backup_hash = ins["orig_index_sha256"].as_str().unwrap().to_owned();
        }
        Ok(snap)
    }

    fn from_inspect(ins: &Value) -> Self {
        let mut snap = Self {
            index: ins["index_sha256"].as_str().unwrap_or_default().into(),
            price: ins["is_price_patched"] == true,
            zh: ins["is_zh_patched"] == true,
            vfx: ins["is_vfx_patched"] == true,
            tablets: ins["has_tablet_isolation"] == true,
            external: has_external(ins),
            changed: ins["external_modified_after_patch"] == true,
            installed: BTreeSet::new(),
            backup_hash: String::new(),
        };
        snap.add_paths(&ins["patched_files"]);
        snap.add_paths(&ins["vfx_patched_files"]);
        let mut owners = mixed_bundles(ins);
        owners.extend(
            ins["third_party_bundles"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str),
        );
        for (path, name) in ins["target_bundles"].as_object().into_iter().flatten() {
            let Some(owner) = name.as_str() else { continue };
            if owners.contains(owner)
                || matches!(
                    owner,
                    "poe2lab/price_patch"
                        | "poe2lab/zh_patch"
                        | "poe2lab/vfx_patch"
                        | "Content/poe2lab_price"
                        | "Content/poe2lab_zh"
                        | "Content/poe2lab_vfx"
                        | "poe2lab_price"
                        | "poe2lab_zh"
                        | "poe2lab_vfx"
                )
            {
                snap.installed.insert(path.to_ascii_lowercase());
            }
        }
        snap
    }

    fn add_paths(&mut self, paths: &Value) {
        for path in paths
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
        {
            self.installed
                .insert(path.replace('\\', "/").to_ascii_lowercase());
        }
    }

    /// No confirmation is reusable across different clients, index revisions,
    /// selected files, options, or conflict decisions. A stale plan fails closed.
    pub fn confirm(
        &self,
        client: &BundleToolClient,
        request: Value,
        token: Option<&str>,
        impact: Impact,
        summary: &str,
    ) -> Result<Option<Value>, String> {
        let status = if impact.replaces_slot || impact.overwrites > 0 {
            "overwrite"
        } else if self.external || impact.partial {
            "unknown"
        } else {
            "compatible"
        };
        let label = match status {
            "overwrite" => "覆盖：本次方案会替换已有补丁或先选补丁的部分或全部资源。",
            "unknown" if self.external => "兼容性待确认：存在外部修改或备份，可能覆盖同路径资源。",
            "unknown" => "兼容性待确认：补丁与当前客户端的资源清单不完全一致。",
            _ => "兼容：未发现与已识别补丁的路径冲突。",
        };
        let extra = if status == "overwrite" && self.external {
            " 另有外部补丁痕迹，可能存在未识别的冲突。"
        } else {
            ""
        };
        let message = format!("{label}\n{summary}{extra}");
        let binding = json!([
            client.game_dir,
            self.index,
            self.backup_hash,
            request,
            status,
            message,
            impact.files,
            impact.identical,
            impact.overwrites
        ]);
        let digest = format!("{:x}", Sha256::digest(binding.to_string().as_bytes()));
        match token {
            None => Ok(Some(json!({
                "ok": false, "confirmation_required": true, "status": status,
                "message": message, "plan_token": digest, "files": impact.files,
                "overwrites": impact.overwrites, "identical": impact.identical,
            }))),
            Some(t) if t != digest => {
                Err("预检后客户端、补丁内容或选项已变化，请重新预检。".into())
            }
            Some(_) => {
                ensure_closed(client)?;
                if !self.backup_hash.is_empty() {
                    let mut f = fs::File::open(client.backup_dir.join("orig_index.bin"))
                        .map_err(|_| "读取原版备份失败，已停止安装。")?;
                    let mut hash = Sha256::new();
                    std::io::copy(&mut f, &mut hash).map_err(|_| "校验原版备份失败。")?;
                    if format!("{:x}", hash.finalize()) != self.backup_hash {
                        return Err(
                            "原版备份校验失败，已停止安装。请先在启动器验证游戏文件。".into()
                        );
                    }
                }
                Ok(None)
            }
        }
    }
}

#[derive(Default)]
pub(super) struct Impact {
    pub files: usize,
    pub overwrites: usize,
    pub identical: usize,
    pub replaces_slot: bool,
    pub partial: bool,
}

pub(super) fn apply_stage(
    client: &BundleToolClient,
    stage: &Path,
    index: &str,
    merge: bool,
    vfx: bool,
    progress: impl FnMut(PatchProgressEvent),
) -> Result<BundleToolResult, String> {
    ensure_closed(client)?;
    let mut args = vec![
        "--stage-dir".into(),
        stage.to_string_lossy().into_owned(),
        "--expected-index-sha".into(),
        index.into(),
    ];
    if !vfx {
        args.extend([
            "--preserve-zh".into(),
            "--conflict-mode".into(),
            "update".into(),
        ]);
    }
    if merge {
        args.push("--merge".into());
    }
    client.run_subcommand(if vfx { "apply-vfx" } else { "apply" }, &args, progress)
}

pub(super) fn verified(result: &BundleToolResult) -> bool {
    result.exit_code == 0
        && result.parsed_json.as_ref().is_some_and(|v| {
            v["ok"] == true
                && v["verified_readback"] == true
                && valid_sha(&v["patched_index_sha256"])
        })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spots_cross_category_redirects_even_when_inspector_calls_them_official() {
        let ins = json!({"third_party_detected":false, "target_bundles":{
            "a.datc64":"Tiny.X1.1", "b.csd":"Tiny.X1.1", "c.csd":"Tiny.X1.1",
            "d.csd":"Tiny.X2.2", "e.datc64":"Tiny.X2.2",
            "f.xml":"poe2lab/zh_patch"
        }});
        let snap = PatchSnapshot::from_inspect(&ins);
        assert!(snap.external);
        assert_eq!(snap.installed.len(), 4);
        assert!(!snap.installed.contains("d.csd"));
    }

    #[test]
    fn decisions_are_anonymous_and_bound_to_the_reviewed_request() {
        let tmp = tempfile::tempdir().unwrap();
        let client = BundleToolClient::new("unused".into(), tmp.path().into(), None);
        for (external, changes, slot, partial, status) in [
            (false, 0, false, false, "compatible"),
            (true, 0, false, false, "unknown"),
            (true, 1, false, false, "overwrite"),
            (false, 0, true, false, "overwrite"),
            (false, 0, false, true, "unknown"),
            (false, 1, false, true, "overwrite"),
        ] {
            let snap = PatchSnapshot::from_inspect(&json!({"third_party_detected":external}));
            let preview = snap
                .confirm(
                    &client,
                    json!("private path"),
                    None,
                    Impact {
                        overwrites: changes,
                        replaces_slot: slot,
                        partial,
                        ..Default::default()
                    },
                    "确认",
                )
                .unwrap()
                .unwrap();
            assert_eq!(preview["status"], status);
            assert!(!preview.to_string().contains("private path"));
            assert!(snap
                .confirm(
                    &client,
                    json!("different"),
                    preview["plan_token"].as_str(),
                    Impact {
                        overwrites: changes,
                        replaces_slot: slot,
                        partial,
                        ..Default::default()
                    },
                    "确认"
                )
                .is_err());
        }
        assert_eq!(fs::read_dir(tmp.path()).unwrap().count(), 0);
    }
}
