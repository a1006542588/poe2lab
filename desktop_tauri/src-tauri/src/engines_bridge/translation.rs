//! Contract with the shipped bundle tool. No partial or skipped language packs.
use super::find_resource_file;
use serde_json::Value;
use std::path::PathBuf;

const ITEM_TABLES: [&str; 3] = ["baseitemtypes", "words", "mods"];

// Check the running writer's inspect response, not the saved manifest:
// the paired writer normalizes older manifests even when the option is absent.
pub(super) fn check_writer(inspect: &Value) -> Result<(), String> {
    if !inspect["zh_keep_en_item_names"].is_boolean() {
        return Err("汉化写入器版本不匹配，已在写入前停止。请将完整工具包解压到新目录。".into());
    }
    Ok(())
}

pub(super) struct Plan {
    mode: String,
    slot: String,
    font: String,
    keep_names: bool,
    glossary: Option<PathBuf>,
}

impl Plan {
    pub fn parse(opts: &Value, defaults: &Value) -> Result<Self, String> {
        let option = |key: &str, default: &str| {
            opts.get(key)
                .or_else(|| defaults.get(key))
                .map(|v| v.as_str().unwrap_or(""))
                .unwrap_or(default)
                .to_owned()
        };
        let mode = option("global_zh_mode", "zh_cn_full");
        let slot = option("global_zh_slot", "native_zhtw");
        let font = option("global_zh_font", "cn_serif");
        if !matches!(mode.as_str(), "zh_cn_full" | "zh_tw_official")
            || !matches!(slot.as_str(), "native_zhtw" | "ja_jp")
            || !matches!(font.as_str(), "cn_serif" | "noto_sc" | "vanilla_tc")
        {
            return Err("汉化模式、语言槽位或字体设置无效，请重新选择。".into());
        }
        let keep_names = [opts, defaults]
            .into_iter()
            .find_map(|v| {
                v.get("keep_en_item_names")
                    .or_else(|| v.get("preserve_base_names"))
            })
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let glossary = if mode == "zh_cn_full" {
            Some(
                find_resource_file("poe2_t2s_glossary.json")
                    .filter(|p| p.metadata().is_ok_and(|m| m.len() > 0))
                    .ok_or("缺少简体汉化词典，请检查安装包资源。")?,
            )
        } else {
            None
        };
        Ok(Self {
            mode,
            slot,
            font,
            keep_names,
            glossary,
        })
    }

    pub fn description(&self) -> &'static str {
        match (self.mode.as_str(), self.slot.as_str()) {
            ("zh_cn_full", "native_zhtw") => " 将在繁中槽安装简体中文。 ",
            ("zh_cn_full", _) => " 将在日语槽安装简体中文。 ",
            (_, "native_zhtw") => " 将在繁中槽安装官方繁体中文。 ",
            _ => " 将在日语槽安装官方繁体中文。 ",
        }
    }

    pub fn required(&self) -> Vec<String> {
        let mut paths = vec![
            "data/balance/languages.dat".into(),
            "art/uiimages1.txt".into(),
            "data/balance/traditional chinese/baseitemtypes.datc64".into(),
        ];
        if self.mode == "zh_cn_full" && self.font != "vanilla_tc" {
            paths.push("metadata/ui/uisettings.traditional chinese.xml".into());
        }
        if self.keep_names {
            for name in ITEM_TABLES {
                paths.push(format!("data/balance/{name}.datc64"));
                if name != "baseitemtypes" {
                    paths.push(format!("data/balance/traditional chinese/{name}.datc64"));
                }
            }
        }
        paths
    }

    pub fn args(&self, index: &str) -> Vec<String> {
        let mut args = vec![
            "--mode".into(),
            self.mode.clone(),
            "--slot".into(),
            self.slot.clone(),
            "--font".into(),
            self.font.clone(),
            "--expected-index-sha".into(),
            index.into(),
        ];
        if let Some(path) = &self.glossary {
            args.extend(["--glossary".into(), path.to_string_lossy().into_owned()]);
        }
        if self.keep_names {
            args.push("--keep-en-item-names".into());
        }
        args
    }

    pub fn check_report(&self, report: &Value, storage: &str) -> Result<(), String> {
        let failed = |detail: &str| {
            format!("汉化写入后校验失败：{detail}。已停止后续安装，请先体检确认当前状态。")
        };
        for (key, expected, detail) in [
            ("client_kind", storage, "客户端存储类型不符"),
            ("mode", self.mode.as_str(), "汉化模式不符"),
            ("slot", self.slot.as_str(), "语言槽位不符"),
            ("font", self.font.as_str(), "字体选项不符"),
        ] {
            if report[key] != expected {
                return Err(failed(detail));
            }
        }
        match report["keep_en_item_names"].as_bool() {
            None => return Err(failed("写入器未返回英文物品名设置，请检查组件版本")),
            Some(v) if v != self.keep_names => return Err(failed("英文物品名设置不符")),
            _ => {}
        }
        if report["languages_patched"] != true {
            return Err(failed("未确认语言表写入"));
        }
        if report["zh_patched_count"].as_u64().unwrap_or(0) == 0 {
            return Err(failed("未确认写入任何汉化文件"));
        }
        if report["missing_bundle_paths_count"] != 0 {
            return Err(failed("游戏资源包缺失或缺失统计异常"));
        }
        if self.keep_names
            && !report["en_item_tables_copied"]
                .as_array()
                .is_some_and(|tables| {
                    tables.len() == ITEM_TABLES.len()
                        && ITEM_TABLES.iter().all(|name| {
                            let path = format!("data/balance/traditional chinese/{name}.datc64");
                            tables.iter().any(|t| t == &path)
                        })
                })
        {
            return Err(failed("英文物品名、词汇或词缀表复制不完整"));
        }
        if self.mode == "zh_cn_full" {
            if report["dat_files_patched"].as_u64().unwrap_or(0) == 0 {
                return Err(failed("未确认简体数据表转换"));
            }
            if self.font != "vanilla_tc" && report["uisettings_patched"] != true {
                return Err(failed("未确认界面字体配置写入"));
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    #[ignore = "opt-in read-only probe of two local installations"]
    fn read_local_clients_without_installing() {
        use super::super::{
            get_bundle_tool_exe, validate_patch_target, BundleToolClient, PatchSnapshot,
        };
        let plan = Plan::parse(&json!({}), &json!({})).unwrap();
        for (realm, key) in [("global", "POE2_TEST_GLOBAL"), ("cn", "POE2_TEST_CN")] {
            let path = std::env::var(key).expect("set both local installation paths");
            let info = validate_patch_target(&path, realm).unwrap();
            assert!(
                validate_patch_target(&path, if realm == "global" { "cn" } else { "global" })
                    .is_err()
            );
            let client = BundleToolClient::new(get_bundle_tool_exe().unwrap(), path.into(), None);
            let required = if realm == "global" {
                plan.required()
            } else {
                vec!["data/balance/simplified chinese/baseitemtypes.datc64".into()]
            };
            let snap = if realm == "global" {
                PatchSnapshot::read_preflight(&client, &[], Some(&plan))
            } else {
                PatchSnapshot::read(&client, &required)
            }.unwrap();
            let tmp = tempfile::tempdir().unwrap();
            let result = client.extract(tmp.path(), &required, true, |_| {}).unwrap();
            assert_eq!(result.exit_code, 0);
            for file in &required {
                assert!(tmp.path().join(file).metadata().is_ok_and(|m| m.len() > 0));
            }
            println!(
                "{} {}: {} core files read, translation={}, prices={}, external change={}",
                info.client_type,
                info.storage_mode,
                required.len(),
                snap.zh,
                snap.price,
                snap.changed
            );
        }
    }

    #[test]
    fn slot_and_name_settings_are_checked_before_writing() {
        let saved = json!({"global_zh_mode":"zh_tw_official", "global_zh_slot":"ja_jp", "preserve_base_names":true});
        assert!(Plan::parse(&json!({"global_zh_slot":"cn"}), &saved).is_err());
        let plan = Plan::parse(&json!({"global_zh_font":"vanilla_tc"}), &saved).unwrap();
        let args = plan.args("digest");
        assert!(
            args.contains(&"ja_jp".to_owned()) && args.contains(&"--keep-en-item-names".to_owned())
        );
        assert!(!args.contains(&"--skip-missing-bundles".to_owned()));
        assert!(plan
            .required()
            .iter()
            .any(|p| p == "data/balance/traditional chinese/words.datc64"));
    }

    fn example() -> (Plan, Value) {
        let plan = Plan {
            mode: "zh_cn_full".into(),
            slot: "native_zhtw".into(),
            font: "cn_serif".into(),
            keep_names: false,
            glossary: None,
        };
        let report = json!({"client_kind":"ggpk", "mode":"zh_cn_full", "slot":"native_zhtw",
            "font":"cn_serif", "keep_en_item_names":false, "languages_patched":true,
            "zh_patched_count":111, "dat_files_patched":42, "uisettings_patched":true,
            "missing_bundle_paths_count":0});
        (plan, report)
    }

    #[test]
    fn legacy_writer_does_not_pass_as_false() {
        assert!(check_writer(&json!({})).unwrap_err().contains("写入前"));
        assert!(check_writer(&json!({"zh_keep_en_item_names":"false"})).is_err());
        check_writer(&json!({"zh_keep_en_item_names":false})).unwrap();
        check_writer(&json!({"zh_keep_en_item_names":true})).unwrap();
        let (plan, mut report) = example();
        report.as_object_mut().unwrap().remove("keep_en_item_names");
        let err = plan.check_report(&report, "ggpk").unwrap_err();
        assert!(err.contains("组件版本"));
        report["keep_en_item_names"] = json!(true);
        assert!(plan
            .check_report(&report, "ggpk")
            .unwrap_err()
            .contains("设置不符"));
    }

    #[test]
    fn english_names_require_all_three_distinct_target_tables() {
        let (mut plan, mut report) = example();
        plan.keep_names = true;
        report["keep_en_item_names"] = json!(true);
        assert!(plan.check_report(&report, "ggpk").is_err());
        report["en_item_tables_copied"] = json!([
            "data/balance/traditional chinese/words.datc64",
            "data/balance/traditional chinese/baseitemtypes.datc64",
            "data/balance/traditional chinese/mods.datc64"
        ]);
        plan.check_report(&report, "ggpk").unwrap();
        report["en_item_tables_copied"][2] = report["en_item_tables_copied"][0].clone();
        assert!(plan.check_report(&report, "ggpk").is_err());
    }

    #[test]
    fn only_require_conversion_and_font_changes_when_requested() {
        let (mut plan, mut report) = example();
        plan.font = "vanilla_tc".into();
        report["font"] = json!(plan.font);
        report["uisettings_patched"] = json!(false);
        plan.check_report(&report, "ggpk").unwrap();
        report["dat_files_patched"] = json!(0);
        assert!(plan.check_report(&report, "ggpk").is_err());
        plan.mode = "zh_tw_official".into();
        report["mode"] = json!(plan.mode);
        plan.check_report(&report, "ggpk").unwrap();
    }

    #[test]
    fn incomplete_translation_is_not_success() {
        let (plan, report) = example();
        plan.check_report(&report, "ggpk").unwrap();
        assert!(plan.check_report(&report, "bundles2").is_err());
        for key in [
            "languages_patched",
            "mode",
            "slot",
            "font",
            "zh_patched_count",
            "uisettings_patched",
            "missing_bundle_paths_count",
            "dat_files_patched",
        ] {
            let mut broken = report.clone();
            broken[key] = Value::Null;
            assert!(plan.check_report(&broken, "ggpk").is_err());
        }
    }

    #[test]
    #[ignore = "opt-in replay of paired writer JSON from synthetic client fixtures"]
    fn replay_translation_reports() {
        let root = PathBuf::from(std::env::var_os("POE2_ZH_FIXTURES").unwrap());
        let (plan, _) = example();
        for storage in ["ggpk", "bundles2"] {
            let read = |file: &str| -> Value {
                let bytes = std::fs::read(root.join(file)).unwrap();
                serde_json::from_slice(&bytes).unwrap()
            };
            check_writer(&read(&format!("{storage}/inspect-0.json"))).unwrap();
            check_writer(&read(&format!("legacy/{storage}/inspect-before.json"))).unwrap();
            for (prefix, apply, inspect) in [
                ("", "apply-global-zh-1", "inspect-1"),
                ("", "apply-global-zh-2", "inspect-2"),
                ("legacy/", "apply-global-zh", "inspect-updated"),
            ] {
                let report = read(&format!("{prefix}{storage}/{apply}.json"));
                let inspect = read(&format!("{prefix}{storage}/{inspect}.json"));
                check_writer(&inspect).unwrap();
                assert_eq!(report["verified_readback"], true);
                assert_eq!(report["patched_index_sha256"], inspect["index_sha256"]);
                plan.check_report(&report, storage).unwrap();
            }
        }
    }
}
