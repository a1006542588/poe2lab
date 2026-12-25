//! Offline formatting only. Never add a font registration to either UI document.
use super::{decode_utf16le_or_utf8, UiSettingsFontPatchConfig, UiSettingsPatchReport};
use quick_xml::{
    events::{BytesStart, Event},
    Reader, Writer, XmlVersion,
};

const INVALID: &str = "中文界面 XML 结构不兼容，已停止生成字体补丁。";
const BASE: &str = "Metadata/UI/UISettings.xml";

fn attributes(node: &BytesStart<'_>) -> Result<Vec<(String, String)>, String> {
    node.attributes()
        .map(|attr| {
            let attr = attr.map_err(|_| INVALID)?;
            let name = attr.key.as_ref();
            let value = attr
                .normalized_value(XmlVersion::Implicit1_0)
                .map_err(|_| INVALID)?;
            Ok((name.to_owned(), value.into_owned()))
        })
        .collect()
}

fn get<'a>(attrs: &'a [(String, String)], key: &str) -> &'a str {
    attrs
        .iter()
        .find(|(k, _)| k == key)
        .map(|(_, v)| v.as_str())
        .unwrap_or("")
}

fn localized_face(face: &str) -> bool {
    matches!(
        face,
        "Noto Sans CJK TC"
            | "Noto Sans SC"
            | "Noto Sans SC SemiBold"
            | "FZFWZhuZiAOldMinchoD_POE2 D"
            | "FZFWZhuZiAOldMinchoE_POE2 E"
            | "Microsoft YaHei"
    )
}

fn scale_for(id: &str, cfg: &UiSettingsFontPatchConfig) -> f32 {
    let id = id.to_ascii_lowercase();
    if ["quad", "stack", "stash"].iter().any(|s| id.contains(s)) {
        cfg.quad_stash_scale
    } else if ["tooltip", "popup", "hover", "item"]
        .iter()
        .any(|s| id.contains(s))
    {
        cfg.tooltip_scale
    } else {
        cfg.ui_scale
    }
}

/// Modify only explicitly localized text faces. Keep inherited styles,
/// fallback chains, ornamental fonts and unrelated properties intact.
pub fn patch_uisettings_xml(
    raw: &[u8],
    cfg: &UiSettingsFontPatchConfig,
) -> Result<(Vec<u8>, UiSettingsPatchReport), String> {
    let face = cfg.typeface_name.trim();
    if !cfg.installed_font_id.is_empty() || !cfg.font_vpath.is_empty() {
        return Err("不支持向游戏界面注册额外字体。".into());
    }
    if face.is_empty()
        || face.eq_ignore_ascii_case("PoE2LabCustomFont")
        || face.contains(char::is_control)
        || face.contains('\u{fffd}')
    {
        return Err("字体缺少有效的内部字体族名，请重新选择字体。".into());
    }
    let utf16 =
        raw.starts_with(&[0xff, 0xfe]) || (raw.get(1) == Some(&0) && raw.get(3) == Some(&0));
    let xml = decode_utf16le_or_utf8(raw);
    if (utf16 && raw.len() % 2 != 0) || xml.contains(['\u{fffd}', '\0']) {
        return Err(INVALID.into());
    }
    let mut reader = Reader::from_str(&xml);
    let mut out = Writer::new(Vec::with_capacity(xml.len() + 160));
    let mut depth = 0usize;
    let mut root_seen = false;
    let mut registered = false;
    let mut faces = 0;
    let mut scaled = 0;
    let mut spacing = false;
    loop {
        let mut event = reader.read_event().map_err(|_| INVALID)?;
        match &mut event {
            Event::Start(node) => {
                let attrs = attributes(node)?;
                if depth == 0 {
                    if root_seen
                        || node.name().as_ref() != "Props"
                        || get(&attrs, "id") != "PathOfExile"
                        || !get(&attrs, "inherits").eq_ignore_ascii_case(BASE)
                    {
                        return Err(INVALID.into());
                    }
                    root_seen = true;
                }
                if node.name().as_ref() == "InstalledFont" {
                    return Err(INVALID.into());
                }
                depth += 1;
            }
            Event::End(_) => depth = depth.checked_sub(1).ok_or(INVALID)?,
            Event::Empty(node) => {
                if depth == 0 {
                    return Err(INVALID.into());
                }
                let mut attrs = attributes(node)?;
                let key = get(&attrs, "id");
                let old_face = get(&attrs, "typeface");
                match node.name().as_ref() {
                    "InstalledFont" => {
                        if depth != 1
                            || key.is_empty()
                            || old_face.trim().is_empty()
                            || get(&attrs, "value").trim().is_empty()
                            || key.eq_ignore_ascii_case("PoE2LabCustomFont")
                            || get(&attrs, "value")
                                .to_ascii_lowercase()
                                .ends_with("poe2lab_custom.ttf")
                        {
                            return Err(
                                "已有字体注册缺失或重复，请先还原到初始备份，再安装完整方案。"
                                    .into(),
                            );
                        }
                        registered |= old_face == face;
                    }
                    "Font" if old_face.eq_ignore_ascii_case("PoE2LabCustomFont") => {
                        return Err(INVALID.into())
                    }
                    "Font" if localized_face(old_face) || old_face.is_empty() => {
                        let scale = scale_for(key, cfg).clamp(0.5, 2.0);
                        let mut changed = false;
                        for (k, value) in &mut attrs {
                            if k == "typeface" && !value.is_empty() {
                                *value = face.to_owned();
                                faces += 1;
                                changed = true;
                            } else if k == "size" && scale != 1.0 {
                                let size = value.parse::<f32>().map_err(|_| INVALID)?;
                                if !size.is_finite() || !scale.is_finite() {
                                    return Err(INVALID.into());
                                }
                                *value = (size * scale).round().clamp(8.0, 96.0).to_string();
                                scaled += 1;
                                changed = true;
                            }
                        }
                        if changed {
                            node.clear_attributes().extend_attributes(
                                attrs.iter().map(|(k, v)| (k.as_str(), v.as_str())),
                            );
                        }
                    }
                    "Number"
                        if depth == 1
                            && key == "ItemPopupAdditionalLineSpacing"
                            && cfg.line_spacing != 0 =>
                    {
                        let (_, v) = attrs
                            .iter_mut()
                            .find(|(k, _)| k == "value")
                            .ok_or(INVALID)?;
                        let old = v.parse::<f32>().map_err(|_| INVALID)?;
                        if !old.is_finite() {
                            return Err(INVALID.into());
                        }
                        *v = (old + cfg.line_spacing as f32).to_string();
                        node.clear_attributes()
                            .extend_attributes(attrs.iter().map(|(k, v)| (k.as_str(), v.as_str())));
                        spacing = true;
                    }
                    _ => {}
                }
            }
            Event::DocType(_) => return Err(INVALID.into()),
            Event::Text(t) if depth == 0 && !t.as_ref().trim().is_empty() => {
                return Err(INVALID.into())
            }
            Event::Eof => break,
            _ => {}
        }
        out.write_event(event).map_err(|_| INVALID)?;
    }
    if !root_seen || depth != 0 || faces == 0 || !registered {
        return Err(INVALID.into());
    }
    let text = String::from_utf8(out.into_inner()).map_err(|_| INVALID)?;
    let mut bytes = Vec::new();
    if utf16 {
        if raw.starts_with(&[0xff, 0xfe]) {
            bytes.extend([0xff, 0xfe]);
        }
        bytes.extend(text.encode_utf16().flat_map(u16::to_le_bytes));
    } else {
        if raw.starts_with(b"\xef\xbb\xbf") {
            bytes.extend(b"\xef\xbb\xbf");
        }
        bytes.extend(text.as_bytes());
    }
    let report = UiSettingsPatchReport {
        installed_font_updated: false,
        fallback_fonts_updated: 0,
        font_nodes_scaled: scaled,
        line_spacing_updated: spacing,
        preserved_wegame_filter_colour: text.contains("WeGameFilterColour"),
        preserved_markup_colours: text.contains("MarkupColours"),
        preserved_combobox: text.contains("ComboBox"),
        output_bytes_len: bytes.len(),
    };
    Ok((bytes, report))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::font_vfx_engine::encode_utf16le_bom_crlf;

    const SAMPLE: &str = r#"<?xml version="1.0"?>
<Props id="PathOfExile" inherits="Metadata/UI/UISettings.xml">
    <InstalledFont id="SYHT" typeface="Noto Sans SC" value="Art/2DArt/Fonts/NotoSansSC-Regular.ttf"/>
    <FallbackFont id="CJK" ranges="CJK" fonts="Noto Sans SC,Microsoft YaHei"/>
    <Font id="Normal" typeface="Noto Sans SC" size="20"/>
    <Font id="ItemPopupTitle" inherits="Normal" size="20"/>
    <Font id="ItemStackCountLabelQuad" inherits="Normal" size="20"/>
    <Font id="Icon" typeface="Special" size="22"/>
    <Number id="ItemPopupAdditionalLineSpacing" value="-8.0"/>
    <Colour id="WeGameFilterColour" value="255,143,0"/>
    <Props id="MarkupColours"><ComboBox id="LeagueSelector"/></Props>
    <!-- <Font id="Normal" typeface="Noto Sans SC" size="42"/> -->
    <Props id="Panel"><Font id="Title" typeface="Noto Sans CJK TC" weight="700"/></Props>
</Props>"#;

    fn config() -> UiSettingsFontPatchConfig {
        UiSettingsFontPatchConfig {
            typeface_name: "Noto Sans SC".into(),
            ui_scale: 1.1,
            tooltip_scale: 1.2,
            quad_stash_scale: 0.9,
            line_spacing: 2,
            ..Default::default()
        }
    }

    #[test]
    fn utf16le_xml_font_patcher_preserves_wegame_and_markup_colours() {
        let raw = encode_utf16le_bom_crlf(SAMPLE);
        let (patched, report) = patch_uisettings_xml(&raw, &config()).unwrap();
        let xml = decode_utf16le_or_utf8(&patched);
        assert!(patched.starts_with(&[0xff, 0xfe]));
        assert!(xml.contains("\r\n"));
        assert!(
            report.preserved_wegame_filter_colour
                && report.preserved_markup_colours
                && report.preserved_combobox
        );
        assert!(!report.installed_font_updated && report.line_spacing_updated);
        assert_eq!(report.font_nodes_scaled, 3);
        assert_eq!(xml.matches("<InstalledFont ").count(), 1);
        assert!(!xml.contains("&#13;") && !xml.contains("PoE2LabCustomFont"));
        assert!(xml.contains(r#"id="Title" typeface="Noto Sans SC""#));
        for unchanged in [
            "InstalledFont",
            "FallbackFont",
            "id=\"Icon\"",
            "<!--",
            "WeGameFilterColour",
            "MarkupColours",
        ] {
            assert!(xml.contains(
                SAMPLE
                    .lines()
                    .find(|line| line.contains(unchanged))
                    .unwrap()
            ));
        }
        assert!(xml.contains(r#"id="Normal" typeface="Noto Sans SC" size="22""#));
        assert!(xml.contains(r#"id="ItemPopupTitle" inherits="Normal" size="24""#));
        assert!(xml.contains(r#"id="ItemStackCountLabelQuad" inherits="Normal" size="18""#));
        assert!(xml.contains(r#"id="ItemPopupAdditionalLineSpacing" value="-6""#));
    }

    #[test]
    fn no_new_face_or_registration_even_on_a_localized_document() {
        let source = r#"<Props id="PathOfExile" inherits="Metadata/UI/UISettings.xml">
<Font id="Normal" typeface="Noto Sans CJK TC" size="36"/></Props>"#;
        for input in [
            source.as_bytes().to_vec(),
            [b"\xef\xbb\xbf".as_slice(), source.as_bytes()].concat(),
        ] {
            assert!(patch_uisettings_xml(&input, &config()).is_err());
        }
        for cfg in [
            UiSettingsFontPatchConfig {
                typeface_name: "ChillRoundM".into(),
                ..config()
            },
            UiSettingsFontPatchConfig {
                installed_font_id: "PoE2LabCustomFont".into(),
                ..config()
            },
            UiSettingsFontPatchConfig {
                font_vpath: "Art/2DArt/Fonts/poe2lab_custom.ttf".into(),
                ..config()
            },
        ] {
            assert!(patch_uisettings_xml(SAMPLE.as_bytes(), &cfg).is_err());
        }
    }

    #[test]
    fn base_document_incomplete_registration_and_bad_input_fail_closed() {
        for input in [
            SAMPLE.replace(" inherits=\"Metadata/UI/UISettings.xml\"", ""),
            SAMPLE.replacen(" typeface=\"Noto Sans SC\"", "", 1),
            SAMPLE.replace("id=\"SYHT\"", "id=\"PoE2LabCustomFont\""),
            SAMPLE.trim_end_matches("</Props>").to_owned(),
            format!("<!DOCTYPE x>{SAMPLE}"),
            SAMPLE
                .replace("Noto Sans SC", "Symbols")
                .replace("Noto Sans CJK TC", "Icons"),
        ] {
            assert!(patch_uisettings_xml(input.as_bytes(), &config()).is_err());
        }
        let mut raw = encode_utf16le_bom_crlf(SAMPLE);
        raw.pop();
        assert!(patch_uisettings_xml(&raw, &config()).is_err());
        for name in ["", "PoE2LabCustomFont", "abc\0def"] {
            let cfg = UiSettingsFontPatchConfig {
                typeface_name: name.into(),
                ..config()
            };
            assert!(patch_uisettings_xml(SAMPLE.as_bytes(), &cfg).is_err());
        }
    }
}
