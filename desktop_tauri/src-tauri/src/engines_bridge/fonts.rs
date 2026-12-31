//! Safe UI font size scaling for PoE2 1.0 (`UISettings*.xml`).
//! Extra `.ttf` font registrations (`art/2dart/fonts/*` / `<InstalledFont>`) remain strictly
//! forbidden so the game client can never crash on startup, while pure numeric font-size &
//! line-spacing scaling is validated and staged cleanly on both Global and CN clients.
use poe2lab_engines::font_vfx_engine::{
    decode_utf16le_or_utf8, scale_uisettings_xml_sizes_only, UiFontScaleOnlyConfig,
    UiSettingsPatchReport,
};
use serde_json::Value;
use std::{fs, path::Path};

pub(super) const LEGACY_ASSET: &str = "art/2dart/fonts/poe2lab_custom.ttf";

pub(super) const UISETTINGS_CN: &str = "metadata/ui/uisettings.tencent.xml";
pub(super) const UISETTINGS_TC: &str = "metadata/ui/uisettings.traditional chinese.xml";
pub(super) const UISETTINGS_BASE: &str = "metadata/ui/uisettings.xml";

pub(super) fn is_allowed_scale_xml(path: &str) -> bool {
    let low = path.replace('\\', "/").to_ascii_lowercase();
    matches!(low.as_str(), UISETTINGS_CN | UISETTINGS_TC | UISETTINGS_BASE)
}

pub(super) fn scale_config(options: &Value) -> Option<UiFontScaleOnlyConfig> {
    if options.get("scale_enabled").and_then(Value::as_bool) == Some(false) {
        return None;
    }
    let f = |k: &str, default: f32| {
        options[k]
            .as_f64()
            .filter(|v| v.is_finite())
            .map(|v| v as f32)
            .unwrap_or(default)
    };
    let cfg = UiFontScaleOnlyConfig {
        ui_scale: f("ui_scale", 1.0).clamp(0.70, 1.60),
        tooltip_scale: f("tooltip_scale", 1.0).clamp(0.70, 1.60),
        quad_stash_scale: f("quad_stash_scale", 1.0).clamp(0.70, 1.60),
        line_spacing: f("line_spacing", 1.2).clamp(0.80, 1.80),
    };
    cfg.has_changes().then_some(cfg)
}

pub(super) fn target_uisettings_path(realm: &str, zh_active: bool) -> &'static str {
    if realm == "cn" {
        UISETTINGS_CN
    } else if zh_active {
        UISETTINGS_TC
    } else {
        UISETTINGS_BASE
    }
}

pub(super) fn notice(options: &Value) -> &'static str {
    let extra_face = match options["mode"].as_str().unwrap_or("default") {
        "default" | "" => false,
        "preset" => !matches!(
            options["preset_id"].as_str(),
            Some("default" | "cn_serif" | "noto_sc" | "vanilla_tc")
        ),
        _ => true,
    };
    let pseudo_sc = options["pseudo_sc"] == true;
    if extra_face || pseudo_sc {
        " 为避免启动报错，本次沿用游戏或汉化内置字体（字号与行距缩放已实机生效；外部自选字体文件仅保存在设置中）。"
    } else {
        ""
    }
}

// Only for built-in patch generation / price refresh. Local imports have their
// own XML validation, and translation prerequisites are inputs, not outputs.
// Size-only UI scaling must go through `stage_uisettings_scale`, never raw `stage_builtin`.
pub(super) fn check_builtin_path(path: &str) -> Result<(), String> {
    let path = path.replace('\\', "/").to_ascii_lowercase();
    if path.starts_with("art/2dart/fonts/")
        || (path.starts_with("metadata/ui/uisettings.") && path.ends_with(".xml"))
    {
        return Err("功能补丁包含额外字体或未经校验的界面设置，已停止写入。请检查工具版本。".into());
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

fn extract_installed_font_tags(xml: &str) -> Vec<String> {
    xml.lines()
        .map(str::trim)
        .filter(|line| line.starts_with("<InstalledFont "))
        .map(str::to_owned)
        .collect()
}

/// Apply pure-numeric size & line-spacing scaling to a real extracted `UISettings*.xml`,
/// verify byte-for-byte `<InstalledFont>` invariance (zero font-registration crash risk),
/// and stage it into `dir`.
pub(super) fn apply_and_stage_scale(
    dir: &Path,
    path: &str,
    orig_bytes: &[u8],
    cfg: &UiFontScaleOnlyConfig,
) -> Result<UiSettingsPatchReport, String> {
    if !is_allowed_scale_xml(path) {
        return Err("不支持对此界面文件执行字号缩放。".into());
    }
    let (scaled_bytes, report) = scale_uisettings_xml_sizes_only(orig_bytes, cfg)?;
    let orig_xml = decode_utf16le_or_utf8(orig_bytes);
    let scaled_xml = decode_utf16le_or_utf8(&scaled_bytes);
    if scaled_xml.to_ascii_lowercase().contains("poe2lab_custom.ttf")
        || scaled_xml.to_ascii_lowercase().contains("poe2labcustomfont")
    {
        return Err("安全拦截：字号缩放产物包含非法自定义字体引用。".into());
    }
    if extract_installed_font_tags(&orig_xml) != extract_installed_font_tags(&scaled_xml) {
        return Err("安全拦截：字号缩放不得修改游戏原有字体注册列表。".into());
    }
    let dst = dir.join(path);
    if let Some(parent) = dst.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    fs::write(dst, &scaled_bytes).map_err(|e| e.to_string())?;
    Ok(report)
}

pub(crate) fn font_compatibility_check() -> bool {
    let Ok(dir) = tempfile::tempdir() else {
        return false;
    };
    let old = serde_json::json!({"mode":"preset", "preset_id":"chill_round_m"});
    let normal = "data/statdescriptions/map_stat_descriptions.csd";
    let sample_cn = poe2lab_engines::font_vfx_engine::encode_utf16le_bom_crlf(
        r#"<?xml version="1.0"?>
<Props id="PathOfExile" inherits="Metadata/UI/UISettings.xml">
	<InstalledFont id="FZFWD" typeface="FZFWZhuZiAOldMinchoD_POE2 D" value="Art/2DArt/Fonts/FZFWZhuZiAOldMincho-D.ttf"/>
	<Font id="Normal" typeface="FZFWZhuZiAOldMinchoD_POE2 D" size="36"/>
</Props>"#,
    );
    let scale_ok = apply_and_stage_scale(
        dir.path(),
        UISETTINGS_CN,
        &sample_cn,
        &UiFontScaleOnlyConfig {
            ui_scale: 1.2,
            tooltip_scale: 1.15,
            quad_stash_scale: 1.1,
            line_spacing: 1.3,
        },
    )
    .is_ok_and(|rep| rep.font_nodes_scaled >= 2 && !rep.installed_font_updated)
        && dir.path().join(UISETTINGS_CN).is_file();

    !notice(&old).is_empty()
        && [
            LEGACY_ASSET,
            "Metadata/UI/UISettings.xml",
            "Metadata\\UI\\UISettings.Traditional Chinese.xml",
            "metadata/ui/uisettings.tencent.xml",
        ]
        .iter()
        .all(|p| stage_builtin(dir.path(), p, b"test").is_err())
        && !dir.path().join(LEGACY_ASSET).exists()
        && stage_builtin(dir.path(), normal, b"test").is_ok()
        && fs::read(dir.path().join(normal)).is_ok_and(|b| b == b"test")
        && scale_ok
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::CustomFontConfig;
    use serde_json::json;

    #[test]
    fn previous_presets_warn_while_pure_size_scaling_is_supported_live() {
        let saved: CustomFontConfig = serde_json::from_value(json!({
            "mode":"preset", "preset_id":"chill_round_m", "line_spacing":1.2
        }))
        .unwrap();
        assert_eq!(saved.quad_stash_scale, 1.0);
        for cfg in [
            serde_json::to_value(saved).unwrap(),
            json!({"mode":"custom","local_path":"missing.otf"}),
            json!({"mode":"preset","preset_id":"cn_serif", "pseudo_sc":true}),
        ] {
            assert!(!notice(&cfg).is_empty());
        }
        // Pure size scaling with default/builtin font must NOT emit the deferred-font warning.
        assert!(notice(&json!({"mode":"default","ui_scale":1.2,"tooltip_scale":1.15,"quad_stash_scale":1.1,"line_spacing":1.35})).is_empty());
        assert!(scale_config(&json!({"mode":"default","ui_scale":1.2})).is_some());
        assert!(scale_config(&json!({"mode":"default","scale_enabled":false,"ui_scale":1.25,"tooltip_scale":1.2})).is_none());
        assert!(scale_config(&json!({"mode":"default","scale_enabled":true,"ui_scale":1.25})).is_some());
        assert!(scale_config(&serde_json::to_value(CustomFontConfig::default()).unwrap()).is_none());
        assert!(notice(&serde_json::to_value(CustomFontConfig::default()).unwrap()).is_empty());
        for id in ["default", "cn_serif", "noto_sc", "vanilla_tc"] {
            assert!(notice(&json!({"mode":"preset", "preset_id":id})).is_empty());
        }
    }

    #[test]
    fn builtins_block_ttf_and_raw_xml_while_allowing_verified_size_only_scaling() {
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
