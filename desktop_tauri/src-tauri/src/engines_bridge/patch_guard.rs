//! Read-only preflight shared by every writer. Never send bundle names to the UI.
use super::{diagnose_bundle_tool_failure, fonts, is_poe2_running, translation, BundleToolClient};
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

/// A missing feed must not suppress the compatibility report, nor should it
/// erase existing stamps. Custom multipliers alone don't refresh a stale quote.
pub(super) fn pricing_issue(
    market: &crate::market_client::MarketUpdatedPayload,
    realm: &str,
    league: &str,
    has_prices: bool,
) -> Option<&'static str> {
    if market.realm != realm
        || league.trim().is_empty()
        || !market.league.eq_ignore_ascii_case(league)
    {
        return Some("区服或赛季不匹配");
    }
    if !market.available
        || ![market.d2e, market.d2c]
            .iter()
            .all(|n| n.is_finite() && *n > 0.0)
    {
        return Some("缺少本服行情或有效汇率");
    }
    let usable = market.items.iter().any(|row| {
        row["suppressed"] != true
            && row["exalted"]
                .as_f64()
                .is_some_and(|n| n.is_finite() && n > 0.0)
            && (row["price_source"] == "custom_item"
                || (!market.stale && row["stale"] != true && row["estimated"] != true))
    });
    if market.stale && !usable {
        return Some("行情已过期，且没有可用的本服手动价");
    }
    if !has_prices || !usable {
        return Some("没有有效的本服报价");
    }
    None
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
    pub has_zh_entries: bool,
    pub zh_mode: String,
    pub zh_slot: String,
    pub zh_font: String,
    pub zh_keep_en_item_names: bool,
    pub vfx: bool,
    pub tablets: bool,
    pub external: bool,
    pub changed: bool,
    pub installed: BTreeSet<String>,
    pub imported: BTreeSet<String>,
    backup_hash: String,
    pub layer: bool,
    pub overwrite: bool,
    pub verified_base: bool,
    pub skipped: Vec<String>,
    pub excluded: BTreeSet<String>,
    pub merge_fields: BTreeSet<String>,
    manifest_hash: String,
    builtin: bool,
    blocked: bool,
}

impl PatchSnapshot {
    pub fn read(client: &BundleToolClient, paths: &[String]) -> Result<Self, String> {
        Self::read_preflight(client, paths, None)
    }

    // Translation prerequisites describe the input index, not files to stage
    // into the price slot. In particular, a translation-only install stays so.
    pub fn read_preflight(
        client: &BundleToolClient,
        paths: &[String],
        zh: Option<&translation::Plan>,
    ) -> Result<Self, String> {
        Self::read_for(client, paths, zh, None, false)
    }

    pub fn read_vfx(client: &BundleToolClient, paths: &[String]) -> Result<Self, String> {
        Self::read_for(client, paths, None, None, true)
    }

    pub fn read_builtin(
        client: &BundleToolClient,
        paths: &[String],
        zh: Option<&translation::Plan>,
        realm: &str,
        mode: &Value,
    ) -> Result<Self, String> {
        let overwrite = match mode.as_str() {
            None if mode.is_null() => false,
            Some("compatible") => false,
            Some("overwrite") => true,
            _ => return Err("安装策略无效，请重新预检。".into()),
        };
        Self::read_for(client, paths, zh, Some((realm, overwrite)), false)
    }

    fn read_for(
        client: &BundleToolClient,
        paths: &[String],
        zh: Option<&translation::Plan>,
        builtin: Option<(&str, bool)>,
        for_vfx: bool,
    ) -> Result<Self, String> {
        let required = zh.map(translation::Plan::required).unwrap_or_default();
        let mut all = paths.to_vec();
        all.extend_from_slice(&required);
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
        if required
            .iter()
            .any(|path| !ins["target_bundles"][path.as_str()].is_string())
        {
            return Err("国际服语言、字体或物品表缺失，请先从相应启动器验证游戏完整性。".into());
        }
        let mut snap = Self::from_inspect(&ins);
        if ins["interrupted"] == true || ins["has_layer"] == true {
            return Err("检测到未完成的安装或独立叠加层，请先在体检中撤销上次安装。".into());
        }
        if for_vfx {
            super::vfx::check_baseline(&ins, paths)?;
            snap.verified_base = ins["verified_base"] == true;
        }
        if let Some((realm, overwrite)) = builtin {
            if ins["patch_protocol"] != 32 {
                return Err("写入器版本不匹配，请使用完整的 3.2 工具包。".into());
            }
            snap.builtin = true;
            snap.overwrite = overwrite;
            snap.verified_base = ins["verified_base"] == true;
            let orphan = ins["is_patched"] == true
                && (ins["has_backup"] != true || !valid_sha(&ins["orig_index_sha256"]));
            if orphan
                && realm == "cn"
                && ins["client_kind"] == "bundles2"
                && !snap.zh
                && zh.is_none()
                && !overwrite
            {
                snap.layer = true;
                snap.external = true;
            }
            if overwrite && !snap.verified_base {
                return Err(
                    "清空覆盖需要同客户端、同构建且已校验的原版基线。请使用兼容安装或启动器验证。"
                        .into(),
                );
            }
            if !overwrite
                && !snap.verified_base
                && !orphan
                && ins["is_patched"] == true
                && ins["third_party_base"] != true
            {
                return Err("已有备份与当前构建不匹配，请先验证游戏文件。".into());
            }
            if !overwrite && zh.is_some() && (snap.changed || snap.has_external_files(&ins)) {
                snap.blocked = true;
                snap.skipped.push(
                    "汉化涉及整组语言表，检测到外部资源，请取消汉化单独叠加功能，或先验证原版。"
                        .into(),
                );
            }
        }
        if ins["is_patched"] == true {
            if !snap.layer && (ins["has_backup"] != true || !valid_sha(&ins["orig_index_sha256"])) {
                return Err("已有补丁缺少有效的原版备份，请先在启动器验证游戏文件。".into());
            }
            let raw = fs::read(client.backup_dir.join("patch_state.json")).ok();
            if let Some(bytes) = &raw {
                snap.manifest_hash = format!("{:x}", Sha256::digest(bytes));
            }
            if snap.layer {
                snap.check_legacy_font(false)?;
                snap.plan_conflicts(&ins, paths);
                return Ok(snap);
            }
            let manifest: Value = raw
                .and_then(|bytes| serde_json::from_slice(&bytes).ok())
                .ok_or("缺少有效的补丁清单，请先在启动器验证游戏文件。")?;
            if manifest["client_kind"] != ins["client_kind"]
                || !valid_sha(&manifest["patched_index_sha256"])
                || manifest["orig_index_sha256"] != ins["orig_index_sha256"]
                || (snap.price
                    && !manifest["patched_files"]
                        .as_array()
                        .is_some_and(|a| !a.is_empty()))
            {
                return Err("补丁清单与原版备份不匹配，已停止安装。".into());
            }
            if snap.price {
                snap.add_paths(&manifest["patched_files"]);
                snap.imported.extend(
                    manifest["imported_files"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .filter_map(Value::as_str)
                        .map(|p| p.replace('\\', "/").to_ascii_lowercase())
                        .filter(|p| snap.installed.contains(p)),
                );
                if !snap.imported.is_empty() {
                    snap.external = true;
                    if snap.builtin && !snap.overwrite && zh.is_some() {
                        snap.blocked = true;
                        snap.skipped.push(
                            "重新汉化会清空已导入的本地补丁，请关闭汉化后叠加，或确认清空覆盖。"
                                .into(),
                        );
                    }
                }
            }
            if snap.zh {
                snap.add_paths(&manifest["zh_patched_files"]);
            }
            snap.backup_hash = ins["orig_index_sha256"].as_str().unwrap().to_owned();
        }
        snap.check_legacy_font(zh.is_some())?;
        if snap.builtin && !snap.overwrite {
            snap.plan_conflicts(&ins, paths);
        }
        Ok(snap)
    }

    fn has_external_files(&self, ins: &Value) -> bool {
        !mixed_bundles(ins).is_empty()
            || ins["third_party_base"] == true
            || ins["third_party_bundles"]
                .as_array()
                .is_some_and(|p| !p.is_empty())
    }

    // Never disclose the names of any third-party bundles to the UI.
    fn plan_conflicts(&mut self, ins: &Value, paths: &[String]) {
        let mut owners = mixed_bundles(ins);
        owners.extend(
            ins["third_party_bundles"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str),
        );
        let mut conflicts: BTreeSet<String> = ins["changed_paths"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
            .map(str::to_owned)
            .collect();
        conflicts.extend(self.imported.iter().cloned());
        for (p, owner) in ins["target_bundles"].as_object().into_iter().flatten() {
            if owner.as_str().is_some_and(|name| owners.contains(name))
                || (self.layer && self.installed.contains(p))
            {
                conflicts.insert(p.clone());
            }
        }
        if self.layer {
            conflicts.extend(self.installed.iter().cloned());
        }
        let tablet_group = |p: &str| {
            p.ends_with("/baseitemtypes.datc64")
                || p.ends_with("/toweraugment.it")
                || p.ends_with("/tablet_stat_descriptions.csd")
                || p.contains("/poe2lab/") && (p.ends_with(".it") || p.ends_with(".csd"))
        };
        let tablets = paths.iter().any(|p| p.ends_with("/toweraugment.it"));
        let skip_tablets = tablets && conflicts.iter().any(|p| tablet_group(p));
        let mut counts: BTreeMap<&str, usize> = BTreeMap::new();
        for path in paths {
            let icon = path.strip_suffix(".header").unwrap_or(path);
            let pair = icon.ends_with(".dds")
                && (conflicts.contains(icon) || conflicts.contains(&format!("{icon}.header")));
            if !(pair || (skip_tablets && tablet_group(path)) || conflicts.contains(path)) {
                continue;
            }
            if self.verified_base
                && !(skip_tablets && tablet_group(path))
                && (path.ends_with(".csd") || table_col(path).is_some())
            {
                self.merge_fields.insert(path.clone());
                continue;
            }
            self.excluded.insert(path.clone());
            let class = if pair {
                "图标及缩略图"
            } else if tablet_group(path) {
                "底材与碑牌关联资源"
            } else if path.ends_with(".csd") {
                "词缀描述"
            } else if path.ends_with("endgamemaps.datc64") {
                "航海传言"
            } else if path.ends_with("words.datc64") {
                "暗金标价"
            } else if path.ends_with("clientstrings.datc64") {
                "词缀来源"
            } else if path.starts_with("metadata/ui/uisettings.") {
                "界面字号"
            } else {
                "玩法数据"
            };
            *counts.entry(class).or_default() += 1;
        }
        self.skipped.extend(
            counts
                .into_iter()
                .map(|(name, n)| format!("{name}：保留原有修改，跳过 {n} 个资源。")),
        );
    }

    pub fn allowed(&self, path: &str) -> bool {
        !self.excluded.contains(path)
    }

    pub fn blocked(&self) -> bool {
        self.blocked
    }

    pub fn exclude_icons(&mut self, paths: &BTreeSet<String>, translating: bool) {
        if paths.is_empty() {
            return;
        }
        self.excluded.extend(paths.iter().cloned());
        // Dropping a pair from the stage preserves its previous bytes on a
        // merge, but not when the old slot is going to be rebuilt.
        if self.overwrite || (self.price && translating && !self.installed.is_disjoint(paths)) {
            self.blocked = true;
            self.skipped.push("重建补丁层可能移除不兼容图标的已有修改。请改用兼容安装并关闭汉化，或取消勾选对应图标后重新检查。".into());
        }
    }

    pub fn skip_prices(
        &mut self,
        paths: impl IntoIterator<Item = String>,
        reason: &str,
        translating: bool,
    ) {
        let before = self.excluded.len();
        self.excluded.extend(paths);
        if self.excluded.len() == before {
            return;
        }
        self.merge_fields.retain(|p| !self.excluded.contains(p));
        self.skipped.push(format!(
            "{reason}，跳过受影响的标价资源。请刷新本服行情或手动补价后再安装。"
        ));
        if self.overwrite || (self.price && translating) {
            self.blocked = true;
            self.skipped.push(
                "此方案将重建已有补丁。为保留旧标价，请先补齐行情，或关闭汉化后选择兼容安装。"
                    .into(),
            );
        }
    }

    pub fn apply_mode(&self, joined: bool) -> &'static str {
        if self.layer {
            "snapshot"
        } else if self.overwrite && !joined {
            "overwrite"
        } else if self.external && !joined && !self.price && !self.zh && !self.vfx {
            "external"
        } else {
            "update"
        }
    }

    pub fn has_legacy_font(&self) -> bool {
        self.price && self.installed.contains(fonts::LEGACY_ASSET)
    }

    // Both the base-XML and locale-only builds added the same TTF. Only a
    // fresh translation rebuild removes the entire old functional slot before
    // reapplying it. A clean translation XML alone is expected, not a conflict.
    fn check_legacy_font(&self, rebuilding_zh: bool) -> Result<(), String> {
        if !self.has_legacy_font() {
            return Ok(());
        }
        if self.changed || self.external {
            return Err(
                "旧版自选字体与外部补丁同时存在。请先核对备份并验证游戏文件，再安装新版完整方案。"
                    .into(),
            );
        }
        if !rebuilding_zh {
            return Err("旧版自选字体可能导致游戏启动失败。国际服请先用新版一键安装含汉化的完整方案，国服请先还原到初始备份再安装。".into());
        }
        Ok(())
    }

    fn from_inspect(ins: &Value) -> Self {
        let mut snap = Self {
            index: ins["index_sha256"].as_str().unwrap_or_default().into(),
            price: ins["is_price_patched"] == true,
            zh: ins["is_zh_patched"] == true,
            has_zh_entries: ins["has_zh_entries"] == true,
            zh_mode: ins["zh_mode"].as_str().unwrap_or_default().into(),
            zh_slot: ins["zh_slot"].as_str().unwrap_or_default().into(),
            zh_font: ins["zh_font"].as_str().unwrap_or_default().into(),
            zh_keep_en_item_names: ins["zh_keep_en_item_names"] == true,
            vfx: ins["is_vfx_patched"] == true,
            tablets: ins["has_tablet_isolation"] == true,
            external: has_external(ins),
            changed: ins["external_modified_after_patch"] == true,
            installed: BTreeSet::new(),
            imported: BTreeSet::new(),
            backup_hash: String::new(),
            layer: false,
            overwrite: false,
            verified_base: false,
            excluded: BTreeSet::new(),
            merge_fields: BTreeSet::new(),
            skipped: vec![],
            manifest_hash: String::new(),
            builtin: false,
            blocked: false,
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
        let status = if self.overwrite || impact.replaces_slot || impact.overwrites > 0 {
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
        let mode = if self.overwrite {
            "overwrite"
        } else {
            "compatible"
        };
        let baseline = if self.verified_base {
            "verified"
        } else if self.layer {
            "snapshot"
        } else {
            "unknown"
        };
        let can_install =
            !self.blocked && (!self.builtin || impact.files > 0 || impact.translation);
        let message = if self.builtin {
            let text = if self.layer {
                "兼容叠加：原版备份缺失，将验证当前索引、另存现状，再写入无冲突项。撤销仅回到叠加前。"
            } else if self.overwrite {
                "清空覆盖：将从校验过的原版索引重建，替换现有功能、汉化和特效层，不删除第三方文件。"
            } else {
                "兼容安装：保留外部修改，更新本工具所选功能。"
            };
            let merge = if self.merge_fields.is_empty() {
                String::new()
            } else {
                format!("{} 个表按字段合并，已有修改优先。", self.merge_fields.len())
            };
            let reason = if can_install {
                ""
            } else {
                "没有可独立写入的资源，请调整安装方案。"
            };
            format!("{text}\n{summary}{merge}{reason}")
        } else {
            format!("{label}\n{summary}{extra}")
        };
        let binding = json!([
            client.game_dir,
            self.index,
            self.backup_hash,
            self.manifest_hash,
            mode,
            baseline,
            self.excluded,
            self.merge_fields,
            self.skipped,
            can_install,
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
                "conflict_mode":self.builtin.then_some(mode), "can_overwrite":self.verified_base, "baseline":baseline,
                "can_install":can_install, "skipped":self.skipped,
            }))),
            Some(t) if t != digest => {
                Err("预检后客户端、补丁内容或选项已变化，请重新预检。".into())
            }
            Some(_) => {
                if !can_install {
                    return Err("当前方案没有可安装内容，请重新分析。".into());
                }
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
    pub translation: bool,
}

fn table_col(path: &str) -> Option<usize> {
    match path.rsplit('/').next()? {
        "clientstrings.datc64" => Some(8),
        "baseitemtypes.datc64" => Some(32),
        "words.datc64" => Some(48),
        "endgamemaps.datc64" => Some(227),
        _ => None,
    }
}

#[derive(Default)]
pub(super) struct MergeReport {
    pub written: usize,
    pub skipped: usize,
    // One-based description numbers; block zero is the CSD preamble.
    pub csd_written: BTreeSet<usize>,
    pub csd_conflicts: BTreeSet<usize>,
}

/// Generated resources are computed against the clean table, then only the
/// cells whose live value still equals the baseline are transferred. Never
/// copy raw offsets between DATs: their string heaps need not have equal sizes.
pub(super) fn merge_resource(
    path: &str,
    base: &[u8],
    live: &[u8],
    generated: &[u8],
) -> Result<(Vec<u8>, MergeReport), String> {
    use poe2lab_engines::{
        font_vfx_engine::{decode_utf16le_or_utf8, encode_utf16le_bom_crlf},
        patch_engine::Datc64Table,
    };
    let mut report = MergeReport::default();
    if let Some(col) = table_col(path) {
        let base = Datc64Table::parse(base)?;
        let mut current = Datc64Table::parse(live)?;
        let desired = Datc64Table::parse(generated)?;
        if [&current, &desired]
            .iter()
            .any(|t| t.row_len != base.row_len || t.row_count != base.row_count)
            || base.row_len < col + 8
        {
            return Err("数据表结构发生变化，已停止合并。".into());
        }
        for row in 0..base.row_count {
            let key_equal = if path.ends_with("endgamemaps.datc64") {
                base.get_u64(row, 0) == current.get_u64(row, 0)
            } else {
                let key = if path.ends_with("/words.datc64") {
                    4
                } else {
                    0
                };
                base.read_string(row, key)
                    .is_some_and(|id| current.read_string(row, key) == Some(id))
            };
            let before = base.read_string(row, col);
            let now = current.read_string(row, col);
            let after = desired.read_string(row, col);
            if before == after || now == after {
                continue;
            }
            if !key_equal || now != before || before.is_none() {
                report.skipped += 1;
            } else if after.is_some_and(|s| current.write_string(row, col, &s)) {
                report.written += 1;
            } else {
                report.skipped += 1;
            }
        }
        return Ok((current.to_bytes(), report));
    }
    if !path.ends_with(".csd") {
        return Err("资源缺少可合并的字段定义。".into());
    }
    fn blocks(bytes: &[u8]) -> Vec<String> {
        let mut result = vec![String::new()];
        for line in decode_utf16le_or_utf8(bytes).lines() {
            if line.trim() == "description" {
                result.push(String::new());
            }
            let last = result.last_mut().unwrap();
            last.push_str(line);
            last.push('\n');
        }
        result
    }
    let src = blocks(base);
    let mut dest = blocks(live);
    let output = blocks(generated);
    let aligned = src.len() >= 2 && dest.len() == src.len() && output.len() == src.len();
    for i in 1..src.len().max(output.len()) {
        if src.get(i) == output.get(i) || dest.get(i) == output.get(i) {
            continue;
        }
        // Never merge even a matching block if the description layout drifted.
        if !aligned || dest[i] != src[i] {
            report.csd_conflicts.insert(i);
        } else {
            dest[i] = output[i].clone();
            report.csd_written.insert(i);
        }
    }
    report.written = report.csd_written.len();
    report.skipped = report.csd_conflicts.len();
    let bytes = if report.written == 0 {
        live.to_vec()
    } else {
        encode_utf16le_bom_crlf(&dest.concat())
    };
    Ok((bytes, report))
}

/// A combined translation + feature installation is one undo point. If the
/// compiler or second writer fails after translation, undo ONLY the exact
/// translation index this call produced, never a newer external installation.
pub(super) struct PendingTranslation<'a> {
    pub client: &'a BundleToolClient,
    pub index: Option<String>,
}

impl Drop for PendingTranslation<'_> {
    fn drop(&mut self) {
        if let Some(index) = self.index.take() {
            if ensure_closed(self.client).is_ok() {
                let _ = self.client.run_subcommand(
                    "undo",
                    &["--expected-index-sha".into(), index],
                    |_| {},
                );
            }
        }
    }
}

pub(super) fn apply_stage(
    client: &BundleToolClient,
    stage: &Path,
    index: &str,
    merge: bool,
    vfx: bool,
    progress: impl FnMut(PatchProgressEvent),
) -> Result<BundleToolResult, String> {
    apply_selected(client, stage, index, merge, vfx, "update", false, progress)
}

#[allow(clippy::too_many_arguments)]
pub(super) fn apply_selected(
    client: &BundleToolClient,
    stage: &Path,
    index: &str,
    merge: bool,
    vfx: bool,
    mode: &str,
    join_last: bool,
    progress: impl FnMut(PatchProgressEvent),
) -> Result<BundleToolResult, String> {
    if stage
        .join(fonts::LEGACY_ASSET)
        .try_exists()
        .map_err(|_| "检查补丁暂存目录失败。")?
    {
        return Err("检测到旧版自选字体文件，已停止写入。请使用新版重新生成补丁。".into());
    }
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
            mode.into(),
        ]);
    }
    if merge {
        args.push("--merge".into());
    }
    if join_last {
        args.push("--join-last".into());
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
    fn stale_foreign_or_empty_feeds_do_not_replace_installed_prices() {
        let mut market: crate::market_client::MarketUpdatedPayload = serde_json::from_value(json!({
            "source":"cn_live_api","available":true,"stale":false,"realm":"cn","league":"S1",
            "updated_at":"", "d2e":100.0,"d2c":10.0,"is_custom_rate":false, "item_count":1,
            "items":[{"price_source":"cn_live","exalted":3}],"ticker_items":[],"watchlist_items":[]
        })).unwrap();
        assert!(pricing_issue(&market, "cn", "S1", true).is_none());
        assert!(pricing_issue(&market, "global", "S1", true).is_some());
        assert!(pricing_issue(&market, "cn", "S2", true).is_some());
        assert!(pricing_issue(&market, "cn", "S1", false).is_some());
        market.stale = true;
        market.items[0]["price_source"] = "custom_rate".into();
        assert!(pricing_issue(&market, "cn", "S1", true).is_some());
        market.items[0]["price_source"] = "custom_item".into();
        assert!(pricing_issue(&market, "cn", "S1", true).is_none());
        market.d2e = 0.0;
        assert!(pricing_issue(&market, "cn", "S1", true).is_some());
        market.d2e = f64::NAN;
        assert!(pricing_issue(&market, "cn", "S1", true).is_some());
    }

    #[test]
    fn missing_quotes_allow_only_independent_features_and_never_a_clean_rebuild() {
        let temp = tempfile::tempdir().unwrap();
        let client = BundleToolClient::new("unused".into(), temp.path().into(), None);
        for (overwrite, translate, files, allowed) in [
            (false, false, 1, true),
            (true, false, 1, false),
            (false, true, 1, false),
            (false, false, 0, false),
        ] {
            let mut snap = PatchSnapshot::from_inspect(&json!({"is_price_patched":true}));
            snap.builtin = true;
            snap.overwrite = overwrite;
            snap.skip_prices(["words.datc64".into()], "没有行情", translate);
            assert!(!snap.allowed("words.datc64"));
            assert!(snap.allowed("endgamemaps.datc64"));
            let preview = snap
                .confirm(
                    &client,
                    json!({}),
                    None,
                    Impact {
                        files,
                        translation: translate,
                        ..Default::default()
                    },
                    "预检",
                )
                .unwrap()
                .unwrap();
            assert_eq!(preview["can_install"], allowed);
            assert!(preview["skipped"][0].as_str().unwrap().contains("没有行情"));
        }
    }

    #[test]
    fn unsupported_icon_does_not_block_affixes_or_allow_a_destructive_rebuild() {
        let temp = tempfile::tempdir().unwrap();
        let client = BundleToolClient::new("unused".into(), temp.path().into(), None);
        let pair = BTreeSet::from(["art/a.dds".to_owned(), "art/a.dds.header".to_owned()]);
        for (overwrite, translate, installed, files, allowed) in [
            (false, false, true, 1, true),
            (false, false, false, 0, false),
            (true, false, true, 1, false),
            (false, true, true, 1, false),
            (false, true, false, 1, true),
        ] {
            let mut snap = PatchSnapshot::from_inspect(&json!({"is_price_patched": true}));
            snap.builtin = true;
            snap.overwrite = overwrite;
            if installed {
                snap.installed.insert("art/a.dds.header".into());
            }
            snap.exclude_icons(&pair, translate);
            assert!(pair.iter().all(|p| !snap.allowed(p)));
            assert!(snap.allowed("data/statdescriptions/stat_descriptions.csd"));
            let preview = snap.confirm(&client, json!({}), None, Impact {
                files, translation: translate, ..Default::default()
            }, "检查图标").unwrap().unwrap();
            assert_eq!(preview["can_install"], allowed);
        }
    }

    #[test]
    fn table_merge_keeps_live_values_and_rebases_offsets() {
        use poe2lab_engines::patch_engine::Datc64Table;
        let mut base = Datc64Table::build_synthetic(24, 3);
        for i in 0..3 {
            assert!(base.write_string(i, 0, &format!("id{i}")));
            assert!(base.write_string(i, 8, "原文"));
        }
        let mut live = base.clone();
        live.write_string(0, 8, "保留的外部修改");
        live.write_string(1, 16, "不同字段");
        live.write_string(2, 0, "行键已经改变");
        let mut generated = base.clone();
        for i in 0..3 {
            generated.write_string(i, 8, "新值");
        }
        let (data, report) = merge_resource(
            "clientstrings.datc64",
            &base.to_bytes(),
            &live.to_bytes(),
            &generated.to_bytes(),
        )
        .unwrap();
        assert_eq!((report.written, report.skipped), (1, 2));
        assert!(report.csd_written.is_empty() && report.csd_conflicts.is_empty());
        let out = Datc64Table::parse(&data).unwrap();
        assert_eq!(out.read_string(0, 8).as_deref(), Some("保留的外部修改"));
        assert_eq!(out.read_string(1, 8).as_deref(), Some("新值"));
        assert_eq!(out.read_string(1, 16).as_deref(), Some("不同字段"));
        assert_eq!(out.read_string(2, 8).as_deref(), Some("原文"));
    }

    #[test]
    fn description_blocks_are_atomic_and_merge_is_idempotent() {
        let base = b"description\none\ndescription\ntwo\n";
        let live = b"description\ncustom\ndescription\ntwo\n";
        let new = b"description\nnew1\ndescription\nnew2\n";
        let (out, report) = merge_resource("a.csd", base, live, new).unwrap();
        assert_eq!((report.written, report.skipped), (1, 1));
        assert_eq!(report.csd_written, BTreeSet::from([2]));
        assert_eq!(report.csd_conflicts, BTreeSet::from([1]));
        let text = poe2lab_engines::font_vfx_engine::decode_utf16le_or_utf8(&out);
        assert!(text.contains("custom") && text.contains("new2") && !text.contains("new1"));
        let (again, report) = merge_resource("a.csd", base, &out, new).unwrap();
        assert_eq!(again, out);
        assert_eq!((report.written, report.skipped), (0, 1));
        assert!(report.csd_written.is_empty());
        assert_eq!(report.csd_conflicts, BTreeSet::from([1]));
    }

    #[test]
    fn incompatible_description_layout_skips_only_pending_changes() {
        let base =
            b"header\ndescription\none\ndescription\ntwo\ndescription\nthree\ndescription\nfour\n";
        let live = b"header\ndescription\none\ndescription\nkeep\ndescription\nnew3\n";
        let new =
            b"header\ndescription\nnew1\ndescription\ntwo\ndescription\nnew3\ndescription\nnew4\n";
        let (out, report) = merge_resource("a.csd", base, live, new).unwrap();
        assert_eq!(out.as_slice(), live);
        assert_eq!((report.written, report.skipped), (0, 2));
        assert!(report.csd_written.is_empty());
        assert_eq!(report.csd_conflicts, BTreeSet::from([1, 4]));

        let (out, report) = merge_resource("a.csd", live, live, new).unwrap();
        assert_eq!(out.as_slice(), live);
        assert_eq!((report.written, report.skipped), (0, 3));
        assert!(report.csd_written.is_empty());
        assert_eq!(report.csd_conflicts, BTreeSet::from([1, 2, 4]));
    }

    #[test]
    fn related_assets_are_excluded_together_and_confirmation_cannot_switch_modes() {
        let paths = [
            "art/a.dds",
            "art/a.dds.header",
            "data/baseitemtypes.datc64",
            "meta/toweraugment.it",
            "data/tablet_stat_descriptions.csd",
            "data/clientstrings.datc64",
        ]
        .map(String::from);
        let ins = json!({"changed_paths":[&paths[1],&paths[3],&paths[5]]});
        let mut snap = PatchSnapshot::from_inspect(&ins);
        snap.builtin = true;
        snap.verified_base = true;
        snap.plan_conflicts(&ins, &paths);
        assert_eq!(snap.excluded.len(), 5);
        assert!(snap.merge_fields.contains(&paths[5]));
        let tmp = tempfile::tempdir().unwrap();
        let client = BundleToolClient::new("unused".into(), tmp.path().into(), None);
        let impact = || Impact {
            files: 1,
            ..Default::default()
        };
        let preview = snap
            .confirm(&client, json!("same"), None, impact(), "计划")
            .unwrap()
            .unwrap();
        assert_eq!(preview["can_install"], true);
        snap.overwrite = true;
        assert!(snap
            .confirm(
                &client,
                json!("same"),
                preview["plan_token"].as_str(),
                impact(),
                "计划"
            )
            .is_err());
    }

    #[test]
    fn both_legacy_font_builds_require_a_clean_translation_rebuild() {
        for xml in [
            "Metadata\\UI\\UISettings.xml",
            "metadata/ui/uisettings.traditional chinese.xml",
            "metadata/ui/uisettings.tencent.xml",
        ] {
            let mut snap = PatchSnapshot::from_inspect(&json!({"is_price_patched":true,
                "patched_files":["Art\\2DArt\\Fonts\\PoE2Lab_Custom.TTF",xml]}));
            assert!(snap.check_legacy_font(false).is_err());
            assert!(snap.check_legacy_font(true).is_ok());
            snap.external = true;
            assert!(snap.check_legacy_font(true).is_err());
            snap.external = false;
            snap.changed = true;
            assert!(snap.check_legacy_font(true).is_err());
        }
    }

    #[test]
    fn translated_ui_alone_does_not_block_price_refresh_or_import() {
        let mut snap = PatchSnapshot::from_inspect(&json!({"is_price_patched":true,
            "is_zh_patched":true, "patched_files":["data/statdescriptions/stat_descriptions.csd"]}));
        snap.add_paths(&json!(["metadata/ui/uisettings.traditional chinese.xml"]));
        assert!(snap.check_legacy_font(false).is_ok());
        snap.add_paths(&json!([fonts::LEGACY_ASSET]));
        assert!(snap.check_legacy_font(false).is_err());
    }

    #[test]
    fn leftover_ttf_is_blocked_before_any_writer_is_called() {
        let temp = tempfile::tempdir().unwrap();
        let asset = temp.path().join(fonts::LEGACY_ASSET);
        fs::create_dir_all(asset.parent().unwrap()).unwrap();
        fs::write(asset, b"old").unwrap();
        let client = BundleToolClient::new("unused".into(), temp.path().into(), None);
        let result = apply_stage(&client, temp.path(), "", true, false, |_| {});
        assert!(matches!(result, Err(msg) if msg.contains("旧版自选字体")));
    }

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
