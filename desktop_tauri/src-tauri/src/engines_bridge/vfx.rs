//! VFX-specific checks. Never treat a directory listing or a successful
//! subprocess exit as evidence that a complete layer was generated.
use super::{patch_guard, BundleToolClient, PatchSnapshot};
use poe2lab_engines::{
    font_vfx_engine::{VfxSelection, VfxStagingConfig, VfxStagingReport},
    patch_engine::BundleToolResult,
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
};

const MAX_FILES: usize = 6000;
const MAX_BYTES: u64 = 256 * 1024 * 1024;

#[cfg(test)]
mod tests;

pub(super) fn failure(result: &BundleToolResult, action: &str) -> String {
    if result.exit_code == 0 {
        return format!("{action}结果与预检不符，请先体检游戏目录并检查备份，暂停重复操作。");
    }
    let (_, why, hint) = super::diagnose_bundle_tool_failure(result, action);
    format!("{why} {hint}")
}

pub(super) fn scan(
    client: &BundleToolClient,
    selection: &VfxSelection,
) -> Result<(Vec<String>, usize), String> {
    let prefixes = selection.prefixes().join(",");
    if prefixes.is_empty() {
        return Err("未选择特效资源。".into());
    }
    let result = client.run_subcommand(
        "list-paths",
        &[
            "--prefix".into(),
            prefixes,
            "--ext".into(),
            ".pet,.ao,.env".into(),
            "--from-live".into(),
            "--limit".into(),
            MAX_FILES.to_string(),
        ],
        |_| {},
    )?;
    candidates(&result, selection)
}

fn candidates(
    result: &BundleToolResult,
    selection: &VfxSelection,
) -> Result<(Vec<String>, usize), String> {
    let data = result
        .parsed_json
        .as_ref()
        .ok_or("特效扫描没有返回清单。")?;
    let paths = data["paths"].as_array().ok_or("读取当前客户端索引失败。")?;
    if result.exit_code != 0 || data["ok"] != true || data["from_pristine_backup"] != false {
        return Err("读取当前客户端索引失败，请检查游戏文件。".into());
    }
    if data["truncated"] != false
        || data["total_matched"] != paths.len()
        || data["count"] != paths.len()
        || paths.len() > MAX_FILES
    {
        return Err("特效目录清单不完整或超出上限，请减少选择后重试。".into());
    }
    let mut eligible = BTreeSet::new();
    let mut protected = 0;
    for item in paths {
        let path = item
            .as_str()
            .ok_or("特效目录格式错误。")?
            .replace('\\', "/")
            .to_ascii_lowercase();
        if selection.allows(&path) {
            eligible.insert(path);
        } else {
            protected += 1;
        }
    }
    if eligible.is_empty() {
        return Err("当前客户端没有匹配的可调整特效，请核对技能组或环境设置。".into());
    }
    Ok((eligible.into_iter().collect(), protected))
}

/// A VFX layer is replaced in full. Never build on a previous reduction,
/// or take a resource out of a translation, imported, or price layer.
pub(super) fn check_baseline(ins: &Value, paths: &[String]) -> Result<(), String> {
    if ins["patch_protocol"] != 32
        || !ins["is_vfx_patched"].is_boolean()
        || !ins["is_price_patched"].is_boolean()
        || !ins["is_zh_patched"].is_boolean()
        || ins["is_patched"]
            != (ins["is_price_patched"] == true
                || ins["is_zh_patched"] == true
                || ins["is_vfx_patched"] == true)
    {
        return Err("特效预检信息不完整，请使用配套的写入组件。".into());
    }
    if ins["external_modified_after_patch"] != false {
        return Err("安装后索引已变化，请先检查备份并验证游戏文件。".into());
    }
    if paths.is_empty() && ins["is_vfx_patched"] == false {
        return Ok(()); // The writer will only report an empty layer.
    }
    if ins["third_party_base"] != false
        || !ins["third_party_bundles"]
            .as_array()
            .is_some_and(Vec::is_empty)
        || (ins["is_patched"] == true && ins["verified_base"] != true)
    {
        return Err("现有索引缺少可独立还原的特效基线，已保留现有内容。请先验证游戏文件。".into());
    }
    let own: BTreeSet<_> = ins["vfx_patched_files"]
        .as_array()
        .ok_or("特效层清单缺失。")?
        .iter()
        .filter_map(Value::as_str)
        .collect();
    if ins["vfx_patched_count"] != own.len() || ins["is_vfx_patched"] != !own.is_empty() {
        return Err("特效层与备份清单不一致，已停止操作。".into());
    }
    let changed: BTreeSet<_> = ins["changed_paths"]
        .as_array()
        .ok_or("缺少变更清单。")?
        .iter()
        .filter_map(Value::as_str)
        .collect();
    for path in paths {
        let owner = ins["target_bundles"][path]
            .as_str()
            .ok_or("当前资源目录与索引不一致，请重新验证。")?;
        let vfx = matches!(
            owner,
            "poe2lab/vfx_patch" | "Content/poe2lab_vfx" | "poe2lab_vfx"
        );
        if vfx != own.contains(path.as_str())
            || changed.contains(path.as_str())
            || matches!(
                owner,
                "poe2lab/price_patch"
                    | "Content/poe2lab_price"
                    | "poe2lab_price"
                    | "poe2lab/zh_patch"
                    | "Content/poe2lab_zh"
                    | "poe2lab_zh"
            )
        {
            return Err("所选特效有资源被其他补丁占用或归属不明，请先排除冲突。".into());
        }
    }
    Ok(())
}

pub(super) fn extracted(
    result: &BundleToolResult,
    root: &Path,
    expected: &[String],
    from_backup: bool,
) -> Result<BTreeMap<String, Vec<u8>>, String> {
    let data = result.parsed_json.as_ref().ok_or("特效提取清单缺失。")?;
    if result.exit_code != 0
        || data["ok"] != true
        || data["from_pristine_backup"] != from_backup
        || ["missing", "missing_bundles", "missing_bundle_paths"]
            .iter()
            .any(|&key| !data[key].as_array().is_some_and(Vec::is_empty))
    {
        return Err("原始特效或资源包缺失、基线不一致，已停止安装。请先验证游戏完整性。".into());
    }
    let entries = data["extracted"].as_array().ok_or("特效清单无效。")?;
    if expected.is_empty() || entries.len() != expected.len() {
        return Err("特效提取数量与预检不一致。".into());
    }
    let mut map = BTreeMap::new();
    let mut budget = MAX_BYTES;
    for entry in entries {
        let path = entry["virtual_path"].as_str().ok_or("缺少特效路径。")?;
        // Expected paths come from the validated, sorted selection, never
        // follow the process-supplied absolute local_path.
        if expected.binary_search_by(|p| p.as_str().cmp(path)).is_err() || map.contains_key(path) {
            return Err("提取了重复或未选中的资源，请重新预检。".into());
        }
        let file = root.join(path);
        let meta = fs::symlink_metadata(&file).map_err(|_| "读取特效暂存文件失败。")?;
        if !meta.is_file() || entry["size"] != meta.len() || meta.len() > 16 * 1024 * 1024 {
            return Err("特效资源大小异常。".into());
        }
        budget = budget
            .checked_sub(meta.len())
            .ok_or("特效资源过大，请减少选择。")?;
        let bytes = fs::read(file).map_err(|_| "读取特效资源失败。")?;
        if bytes.len() as u64 != meta.len()
            || entry["sha256"] != format!("{:x}", Sha256::digest(&bytes))
        {
            return Err("特效提取内容校验失败，请重新预检。".into());
        }
        map.insert(path.to_owned(), bytes);
    }
    Ok(map)
}

pub(super) fn summary(
    report: &VfxStagingReport,
    cfg: &VfxStagingConfig,
    replace: bool,
) -> Result<(String, bool), String> {
    let total = cfg.enabled_bd_presets.len();
    let missed: Vec<_> = report
        .per_group
        .iter()
        .filter(|(_, n)| **n == 0)
        .map(|(name, _)| name.as_str())
        .collect();
    if report.per_group.len() != total {
        return Err("特效技能分组与预检不一致。".into());
    }
    if total > 0 && report.processed_ao + report.processed_pet == 0 {
        return Err("所选技能没有可调整的效果。请调整粒子密度或附加效果；如只需环境优化，请选择「仅环境」。未写入游戏。".into());
    }
    if report.output_files.is_empty() {
        return Err("没有匹配的环境改动，已保留原方案。".into());
    }
    let no_env = cfg.env_config.enabled() && report.processed_env == 0;
    let mut lines = vec![if replace {
        "将替换整个旧特效层，未重选的效果将还原。保留物价和汉化层。".to_owned()
    } else {
        "将安装独立特效层，可单独卸载。".to_owned()
    }];
    if total > 0 {
        lines.push(format!(
            "技能组 {}/{} 有改动：粒子 {} 个文件（{} 个发射器），附加效果 {} 个文件。",
            total - missed.len(),
            total,
            report.processed_pet,
            report.emitters,
            report.processed_ao
        ));
    }
    if !missed.is_empty() {
        lines.push(format!("无可调整项：{}。", missed.join("、")));
    }
    if cfg.env_config.enabled() {
        lines.push(if no_env {
            "环境设置未匹配。".into()
        } else {
            format!("环境改动：{} 个文件。", report.processed_env)
        });
    }
    lines.push(format!(
        "预计写入 {} 个文件。保护跳过 {}，未识别 {}，无需改动 {}。",
        report.output_files.len(),
        report.skipped_unsafe,
        report.unsupported,
        report.unchanged
    ));
    Ok((lines.join("\n"), no_env || !missed.is_empty()))
}

pub(super) fn applied(result: &BundleToolResult, snap: &PatchSnapshot, files: &[String]) -> bool {
    patch_guard::verified(result)
        && result.parsed_json.as_ref().is_some_and(|v| {
            let Some(list) = v["vfx_patched_files"].as_array() else {
                return false;
            };
            v["preserved_price"] == snap.price
                && v["preserved_zh"] == snap.zh
                && v["vfx_patched_count"] == files.len()
                && list.len() == files.len()
                && list
                    .iter()
                    .filter_map(Value::as_str)
                    .collect::<BTreeSet<_>>()
                    .into_iter()
                    .eq(files.iter().map(String::as_str))
        })
}

pub(super) fn preview(
    client: &BundleToolClient,
    snap: &PatchSnapshot,
    cfg: &VfxStagingConfig,
    report: &VfxStagingReport,
    token: Option<&str>,
) -> Result<Option<Value>, String> {
    let (detail, partial) = summary(report, cfg, snap.vfx)?;
    snap.confirm(
        client,
        json!([
            "vfx",
            cfg,
            report.content_sha256,
            report.output_files,
            report.per_group
        ]),
        token,
        patch_guard::Impact {
            files: report.output_files.len(),
            replaces_slot: snap.vfx,
            partial,
            overwrites: report
                .output_files
                .iter()
                .filter(|p| snap.installed.contains(*p))
                .count(),
            ..Default::default()
        },
        &detail,
    )
}

pub(super) fn restored(result: &BundleToolResult, snap: &PatchSnapshot) -> bool {
    result.exit_code == 0
        && result.parsed_json.as_ref().is_some_and(|v| {
            v["ok"] == true
                && v["preserved_price"] == snap.price
                && v["preserved_zh"] == snap.zh
                && if snap.vfx {
                    v["restored"] == true
                        && v["verified_readback"] == true
                        && v["restored_vfx_count"].as_u64().is_some_and(|n| n > 0)
                        && v["index_sha256"] != snap.index
                        && v["index_sha256"].as_str().is_some_and(|s| {
                            s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit())
                        })
                } else {
                    v["already_clean"] == true
                        && v["restored"] == false
                        && v["index_sha256"] == snap.index
                }
        })
}
