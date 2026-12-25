//! The translation writer owns the localized UI. The built-in functional layer
//! must not replace that document or register extra fonts, even on old profiles.
use serde_json::Value;
use std::{fs, path::Path};

pub(super) const LEGACY_ASSET: &str = "art/2dart/fonts/poe2lab_custom.ttf";

pub(super) fn notice(options: &Value) -> &'static str {
    let extra_face = match options["mode"].as_str().unwrap_or("default") {
        "default" | "" => false,
        "preset" => !matches!(
            options["preset_id"].as_str(),
            Some("default" | "cn_serif" | "noto_sc" | "vanilla_tc")
        ),
        _ => true,
    };
    let adjusted = ["ui_scale", "tooltip_scale", "quad_stash_scale"]
        .iter()
        .any(|&key| options[key].as_f64().is_some_and(|x| x != 1.0))
        || options["line_spacing"].as_f64().is_some_and(|x| x != 1.2)
        || options["pseudo_sc"] == true;
    if extra_face || adjusted {
        " 为避免启动报错，本次沿用游戏或汉化字体。自选字体、字号和行距仅保留在工具设置中。"
    } else {
        ""
    }
}

// Only for built-in patch generation / price refresh. Local imports have their
// own XML validation, and translation prerequisites are inputs, not outputs.
pub(super) fn check_builtin_path(path: &str) -> Result<(), String> {
    let path = path.replace('\\', "/").to_ascii_lowercase();
    if path.starts_with("art/2dart/fonts/")
        || (path.starts_with("metadata/ui/uisettings.") && path.ends_with(".xml"))
    {
        return Err("功能补丁包含额外字体或界面设置，已停止写入。请检查工具版本。".into());
    }
    Ok(())
}

pub(super) fn stage_builtin(dir: &Path, path: &str, bytes: &[u8]) -> Result<(), String> {
    check_builtin_path(path)?;
    let dst = dir.join(path);
    if let Some(parent) = dst.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    fs::write(dst, bytes).map_err(|e| e.to_string())
}

pub(crate) fn font_compatibility_check() -> bool {
    let Ok(dir) = tempfile::tempdir() else {
        return false;
    };
    let old = serde_json::json!({"mode":"preset", "preset_id":"chill_round_m"});
    let normal = "data/statdescriptions/map_stat_descriptions.csd";
    !notice(&old).is_empty()
        && [
            LEGACY_ASSET,
            "Metadata/UI/UISettings.xml",
            "Metadata\\UI\\UISettings.Traditional Chinese.xml",
            "metadata/ui/uisettings.tencent.xml",
        ]
        .iter()
        .all(|p| stage_builtin(dir.path(), p, b"test").is_err() && !dir.path().join(p).exists())
        && stage_builtin(dir.path(), normal, b"test").is_ok()
        && fs::read(dir.path().join(normal)).is_ok_and(|b| b == b"test")
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::CustomFontConfig;
    use serde_json::json;

    #[test]
    fn previous_presets_and_missing_local_fonts_are_preferences_only() {
        let saved: CustomFontConfig = serde_json::from_value(json!({
            "mode":"preset", "preset_id":"chill_round_m", "line_spacing":1.2
        }))
        .unwrap();
        assert_eq!(saved.quad_stash_scale, 1.0);
        for cfg in [
            serde_json::to_value(saved).unwrap(),
            json!({"mode":"custom","local_path":"missing.otf"}),
            json!({"mode":"default","quad_stash_scale":1.1}),
            json!({"mode":"preset","preset_id":"cn_serif", "pseudo_sc":true}),
        ] {
            assert!(!notice(&cfg).is_empty());
        }
        assert!(notice(&serde_json::to_value(CustomFontConfig::default()).unwrap()).is_empty());
        for id in ["default", "cn_serif", "noto_sc", "vanilla_tc"] {
            assert!(notice(&json!({"mode":"preset", "preset_id":id})).is_empty());
        }
    }

    #[test]
    fn builtins_leave_both_ui_documents_to_game_and_translation() {
        assert!(font_compatibility_check());
        for p in [
            "art/2ditems/currency/precursortablets/test.dds.header",
            "data/balance/traditional chinese/baseitemtypes.datc64",
            "metadata/items/toweraugments/poe2lab/ritual.it",
        ] {
            check_builtin_path(p).unwrap();
        }
    }
}
