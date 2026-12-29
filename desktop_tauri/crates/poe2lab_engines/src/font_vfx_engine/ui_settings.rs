//! Offline formatting only. Never add a font registration to either UI document.
use super::{decode_utf16le_or_utf8, UiSettingsFontPatchConfig, UiSettingsPatchReport};
use quick_xml::{
    events::{BytesStart, BytesText, Event},
    Reader, Writer, XmlVersion,
};
use serde::{Deserialize, Serialize};

const INVALID: &str = "中文界面 XML 结构不兼容，已停止生成字体补丁。";
const BASE: &str = "Metadata/UI/UISettings.xml";

/// Safe size-and-spacing-only UI scaling config.
/// Never touches `<InstalledFont>`, `<FallbackFont>`, or `typeface` attributes.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UiFontScaleOnlyConfig {
    pub ui_scale: f32,
    pub tooltip_scale: f32,
    pub quad_stash_scale: f32,
    /// Line spacing multiplier centered at `1.2` (default).
    pub line_spacing: f32,
}

impl Default for UiFontScaleOnlyConfig {
    fn default() -> Self {
        Self {
            ui_scale: 1.0,
            tooltip_scale: 1.0,
            quad_stash_scale: 1.0,
            line_spacing: 1.2,
        }
    }
}

impl UiFontScaleOnlyConfig {
    pub fn has_changes(&self) -> bool {
        (self.ui_scale - 1.0).abs() > 0.005
            || (self.tooltip_scale - 1.0).abs() > 0.005
            || (self.quad_stash_scale - 1.0).abs() > 0.005
            || (self.line_spacing - 1.2).abs() > 0.005
    }

    pub fn line_spacing_delta_px(&self) -> i32 {
        let clamped = if self.line_spacing.is_finite() {
            self.line_spacing.clamp(0.8, 1.8)
        } else {
            1.2
        };
        ((clamped - 1.2) * 20.0).round() as i32
    }
}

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

fn scale_only_for(id: &str, cfg: &UiFontScaleOnlyConfig) -> f32 {
    let low = id.to_ascii_lowercase();
    if ["quad", "stack", "stash"].iter().any(|s| low.contains(s)) {
        cfg.quad_stash_scale
    } else if ["tooltip", "popup", "hover"].iter().any(|s| low.contains(s)) {
        cfg.tooltip_scale
    } else {
        cfg.ui_scale
    }
}

/// Safe pure-numeric UI font size & line-spacing scaler for PoE2 `UISettings*.xml`.
///
/// Works on localized documents (`uisettings.traditional chinese.xml`, `uisettings.tencent.xml`)
/// as well as the base English document (`uisettings.xml`).
/// Strictly preserves EVERY `<InstalledFont>`, `<FallbackFont>`, and `typeface="..."` attribute
/// verbatim so the game client can NEVER fail to load or register fonts on startup.
pub fn scale_uisettings_xml_sizes_only(
    raw: &[u8],
    cfg: &UiFontScaleOnlyConfig,
) -> Result<(Vec<u8>, UiSettingsPatchReport), String> {
    let ui_scale = if cfg.ui_scale.is_finite() {
        cfg.ui_scale.clamp(0.70, 1.60)
    } else {
        return Err("无效的 UI 字号缩放倍率".into());
    };
    let tooltip_scale = if cfg.tooltip_scale.is_finite() {
        cfg.tooltip_scale.clamp(0.70, 1.60)
    } else {
        return Err("无效的悬浮窗字号缩放倍率".into());
    };
    let quad_scale = if cfg.quad_stash_scale.is_finite() {
        cfg.quad_stash_scale.clamp(0.70, 1.60)
    } else {
        return Err("无效的四倍仓字号缩放倍率".into());
    };
    let safe_cfg = UiFontScaleOnlyConfig {
        ui_scale,
        tooltip_scale,
        quad_stash_scale: quad_scale,
        line_spacing: cfg.line_spacing,
    };
    let line_delta = safe_cfg.line_spacing_delta_px();
    let utf16 =
        raw.starts_with(&[0xff, 0xfe]) || (raw.get(1) == Some(&0) && raw.get(3) == Some(&0));
    let xml = decode_utf16le_or_utf8(raw);
    if (utf16 && raw.len() % 2 != 0) || xml.contains(['\u{fffd}', '\0']) {
        return Err(INVALID.into());
    }
    let eol = if xml.contains("\r\n") { "\r\n" } else { "\n" };
    let mut reader = Reader::from_str(&xml);
    let mut out = Writer::new(Vec::with_capacity(xml.len() + 320));
    let mut depth = 0usize;
    let mut root_seen = false;
    let mut is_localized = false;
    let mut scaled = 0usize;
    let mut spacing = false;
    let mut seen_top_popup_scale = false;
    let mut seen_top_line_spacing = false;
    let mut seen_quad_count = false;
    let mut seen_quad_level = false;

    loop {
        let mut event = reader.read_event().map_err(|_| INVALID)?;
        match &mut event {
            Event::Start(node) => {
                let attrs = attributes(node)?;
                if depth == 0 {
                    let inherits = get(&attrs, "inherits");
                    if root_seen
                        || node.name().as_ref() != "Props"
                        || get(&attrs, "id") != "PathOfExile"
                        || (!inherits.is_empty() && !inherits.eq_ignore_ascii_case(BASE))
                    {
                        return Err(INVALID.into());
                    }
                    is_localized = inherits.eq_ignore_ascii_case(BASE);
                    root_seen = true;
                }
                if node.name().as_ref() == "InstalledFont" {
                    return Err(INVALID.into());
                }
                depth += 1;
            }
            Event::End(end_node) => {
                if depth == 1 && end_node.name().as_ref() == "Props" && is_localized {
                    // Inject clean native override nodes before closing </Props> when the
                    // localized file (e.g. uisettings.tencent.xml) relies on inherited values.
                    let mut extra_nodes: Vec<BytesStart<'static>> = Vec::new();
                    if (tooltip_scale - 1.0).abs() > 0.005 && !seen_top_popup_scale {
                        let mut el = BytesStart::new("Number");
                        let val = format!("{:.2}", tooltip_scale.clamp(0.55, 1.60));
                        el.push_attribute(("id", "ItemPopupFontSizeScale"));
                        el.push_attribute(("value", val.as_str()));
                        extra_nodes.push(el);
                        scaled += 1;
                    }
                    if line_delta != 0 && !seen_top_line_spacing {
                        let mut el = BytesStart::new("Number");
                        let val = format!("{:.1}", (line_delta as f32).clamp(-16.0, 18.0));
                        el.push_attribute(("id", "ItemPopupAdditionalLineSpacing"));
                        el.push_attribute(("value", val.as_str()));
                        extra_nodes.push(el);
                        spacing = true;
                    }
                    if (quad_scale - 1.0).abs() > 0.005 && !seen_quad_count {
                        let mut el = BytesStart::new("Font");
                        let sz = (22.0 * quad_scale).round().clamp(12.0, 72.0) as i32;
                        let sz_s = sz.to_string();
                        el.push_attribute(("id", "ItemStackCountLabelQuad"));
                        el.push_attribute(("inherits", "ItemStackCountLabel"));
                        el.push_attribute(("size", sz_s.as_str()));
                        extra_nodes.push(el);
                        scaled += 1;
                    }
                    if (quad_scale - 1.0).abs() > 0.005 && !seen_quad_level {
                        let mut el = BytesStart::new("Font");
                        let sz = (21.0 * quad_scale).round().clamp(12.0, 72.0) as i32;
                        let sz_s = sz.to_string();
                        el.push_attribute(("id", "ItemStackLevelLabelQuad"));
                        el.push_attribute(("inherits", "ItemStackLevelLabel"));
                        el.push_attribute(("size", sz_s.as_str()));
                        extra_nodes.push(el);
                        scaled += 1;
                    }
                    for el in extra_nodes {
                        out.write_event(Event::Text(BytesText::new("\t")))
                            .map_err(|_| INVALID)?;
                        out.write_event(Event::Empty(el)).map_err(|_| INVALID)?;
                        out.write_event(Event::Text(BytesText::new(eol)))
                            .map_err(|_| INVALID)?;
                    }
                }
                depth = depth.checked_sub(1).ok_or(INVALID)?;
            }
            Event::Empty(node) => {
                if depth == 0 {
                    return Err(INVALID.into());
                }
                let mut attrs = attributes(node)?;
                let key = get(&attrs, "id").to_owned();
                let old_face = get(&attrs, "typeface").to_owned();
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
                                "已有字体注册缺失或含旧版自定义字体，请先还原后再调整字号。"
                                    .into(),
                            );
                        }
                    }
                    "Font" => {
                        if old_face.eq_ignore_ascii_case("PoE2LabCustomFont") {
                            return Err(INVALID.into());
                        }
                        if depth == 1 && key == "ItemStackCountLabelQuad" {
                            seen_quad_count = true;
                        } else if depth == 1 && key == "ItemStackLevelLabelQuad" {
                            seen_quad_level = true;
                        }
                        let scale = scale_only_for(&key, &safe_cfg);
                        if (scale - 1.0).abs() > 0.005 {
                            let mut changed = false;
                            for (k, value) in &mut attrs {
                                if k == "size" {
                                    let size = value.parse::<f32>().map_err(|_| INVALID)?;
                                    if !size.is_finite() {
                                        return Err(INVALID.into());
                                    }
                                    *value = (size * scale).round().clamp(12.0, 96.0).to_string();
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
                    }
                    "Number" if key == "ItemPopupFontSizeScale" => {
                        if depth == 1 {
                            seen_top_popup_scale = true;
                        }
                        if (tooltip_scale - 1.0).abs() > 0.005 {
                            let (_, v) = attrs
                                .iter_mut()
                                .find(|(k, _)| k == "value")
                                .ok_or(INVALID)?;
                            let old = v.parse::<f32>().map_err(|_| INVALID)?;
                            if !old.is_finite() {
                                return Err(INVALID.into());
                            }
                            *v = format!("{:.2}", (old * tooltip_scale).clamp(0.55, 1.60));
                            node.clear_attributes().extend_attributes(
                                attrs.iter().map(|(k, v)| (k.as_str(), v.as_str())),
                            );
                            scaled += 1;
                        }
                    }
                    "Number" if depth == 1 && key == "ItemPopupAdditionalLineSpacing" => {
                        seen_top_line_spacing = true;
                        if line_delta != 0 {
                            let (_, v) = attrs
                                .iter_mut()
                                .find(|(k, _)| k == "value")
                                .ok_or(INVALID)?;
                            let old = v.parse::<f32>().map_err(|_| INVALID)?;
                            if !old.is_finite() {
                                return Err(INVALID.into());
                            }
                            *v = format!("{:.1}", (old + line_delta as f32).clamp(-16.0, 18.0));
                            node.clear_attributes().extend_attributes(
                                attrs.iter().map(|(k, v)| (k.as_str(), v.as_str())),
                            );
                            spacing = true;
                        }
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

    if !root_seen || depth != 0 || (safe_cfg.has_changes() && scaled == 0 && !spacing) {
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

    #[test]
    fn size_only_scaler_preserves_typefaces_and_works_on_tc_tencent_and_base_xml() {
        let cfg = UiFontScaleOnlyConfig {
            ui_scale: 1.2,
            tooltip_scale: 1.25,
            quad_stash_scale: 1.15,
            line_spacing: 1.4, // +4px delta
        };

        // 1. Global TC / ZH XML (already has ItemPopupFontSizeScale & both Quad labels)
        let tc_raw = encode_utf16le_bom_crlf(
            r#"<?xml version="1.0"?>
<Props id="PathOfExile" inherits="Metadata/UI/UISettings.xml">
	<InstalledFont id="FZFWD" typeface="FZFWZhuZiAOldMinchoD_POE2 D" value="Art/2DArt/Fonts/FZFWZhuZiAOldMincho-D.ttf"/>
	<Font id="Normal" typeface="FZFWZhuZiAOldMinchoD_POE2 D" size="38"/>
	<Font id="ItemStackCountLabelQuad" inherits="ItemStackCountLabel" size="30"/>
	<Font id="ItemStackLevelLabelQuad" inherits="ItemStackLevelLabel" size="30"/>
	<Number id="ItemPopupFontSizeScale" value="1.0"/>
	<Number id="ItemPopupAdditionalLineSpacing" value="-8.0"/>
</Props>"#,
        );
        let (tc_out, tc_rep) = scale_uisettings_xml_sizes_only(&tc_raw, &cfg).unwrap();
        let tc_txt = decode_utf16le_or_utf8(&tc_out);
        assert!(tc_out.starts_with(&[0xff, 0xfe]));
        assert!(!tc_rep.installed_font_updated && tc_rep.line_spacing_updated);
        assert_eq!(tc_rep.font_nodes_scaled, 4);
        assert!(tc_txt.contains(r#"typeface="FZFWZhuZiAOldMinchoD_POE2 D" size="46""#));
        assert!(tc_txt.contains(r#"id="ItemStackCountLabelQuad" inherits="ItemStackCountLabel" size="35""#));
        assert!(tc_txt.contains(r#"id="ItemStackLevelLabelQuad" inherits="ItemStackLevelLabel" size="35""#));
        assert!(tc_txt.contains(r#"id="ItemPopupFontSizeScale" value="1.25""#));
        assert!(tc_txt.contains(r#"id="ItemPopupAdditionalLineSpacing" value="-4.0""#));
        assert_eq!(tc_txt.matches("<InstalledFont ").count(), 1);

        // 2. Tencent CN XML (inherits top-level popup scale / quad labels from UISettings.xml)
        let cn_raw = encode_utf16le_bom_crlf(
            r#"<?xml version="1.0"?>
<Props id="PathOfExile" inherits="Metadata/UI/UISettings.xml">
	<InstalledFont id="FZFWD" typeface="FZFWZhuZiAOldMinchoD_POE2 D" value="Art/2DArt/Fonts/FZFWZhuZiAOldMincho-D.ttf"/>
	<Font id="Normal" typeface="FZFWZhuZiAOldMinchoD_POE2 D" size="36"/>
	<Colour id="WeGameFilterColour" value="255,143,0"/>
	<Props id="ETradeMarketPanel">
		<Number id="ItemPopupFontSizeScale" value="0.8"/>
	</Props>
</Props>"#,
        );
        let (cn_out, cn_rep) = scale_uisettings_xml_sizes_only(&cn_raw, &cfg).unwrap();
        let cn_txt = decode_utf16le_or_utf8(&cn_out);
        assert!(cn_rep.preserved_wegame_filter_colour && cn_rep.line_spacing_updated);
        assert!(cn_txt.contains(r#"id="Normal" typeface="FZFWZhuZiAOldMinchoD_POE2 D" size="43""#));
        assert!(cn_txt.contains(r#"<Number id="ItemPopupFontSizeScale" value="1.00"/>"#));
        assert!(cn_txt.contains(r#"<Number id="ItemPopupFontSizeScale" value="1.25"/>"#));
        assert!(cn_txt.contains(r#"<Number id="ItemPopupAdditionalLineSpacing" value="4.0"/>"#));
        assert!(cn_txt.contains(r#"<Font id="ItemStackCountLabelQuad" inherits="ItemStackCountLabel" size="25"/>"#));
        assert_eq!(cn_txt.matches("<InstalledFont ").count(), 1);

        // 3. Base English UISettings.xml (no inherits attribute)
        let base_raw = encode_utf16le_bom_crlf(
            r#"<?xml version="1.0"?>
<Props id="PathOfExile">
	<InstalledFont id="FontinRegular" typeface="Fontin" value="Art/2DArt/Fonts/Fontin-Regular.ttf"/>
	<Font id="Normal" typeface="Fontin" size="33"/>
	<Number id="ItemPopupFontSizeScale" value="1.0"/>
	<Number id="ItemPopupAdditionalLineSpacing" value="0.0"/>
</Props>"#,
        );
        let (base_out, base_rep) = scale_uisettings_xml_sizes_only(&base_raw, &cfg).unwrap();
        let base_txt = decode_utf16le_or_utf8(&base_out);
        assert_eq!(base_rep.font_nodes_scaled, 2);
        assert!(base_txt.contains(r#"typeface="Fontin" size="40""#));
        assert!(base_txt.contains(r#"id="ItemPopupFontSizeScale" value="1.25""#));
        assert!(base_txt.contains(r#"id="ItemPopupAdditionalLineSpacing" value="4.0""#));

        // 4. Optional live real-client XML validation (read-only extracted copies)
        if let Ok(dir) = std::env::var("POE2LAB_REAL_UI_XML_DIR") {
            for fname in [
                "uisettings.traditional chinese.xml",
                "uisettings.tencent.xml",
                "uisettings.xml",
            ] {
                let path = std::path::Path::new(&dir).join(fname);
                let raw = std::fs::read(&path).unwrap_or_else(|e| panic!("read {fname}: {e}"));
                let orig_txt = decode_utf16le_or_utf8(&raw);
                let orig_inst: Vec<&str> = orig_txt
                    .lines()
                    .map(str::trim)
                    .filter(|l| l.starts_with("<InstalledFont "))
                    .collect();
                let (out, rep) = scale_uisettings_xml_sizes_only(&raw, &cfg)
                    .unwrap_or_else(|e| panic!("scale real {fname}: {e}"));
                let out_txt = decode_utf16le_or_utf8(&out);
                let out_inst: Vec<&str> = out_txt
                    .lines()
                    .map(str::trim)
                    .filter(|l| l.starts_with("<InstalledFont "))
                    .collect();
                assert_eq!(&out[..2], &[0xff, 0xfe], "{fname}: must preserve UTF-16LE BOM");
                assert_eq!(orig_inst, out_inst, "{fname}: <InstalledFont> must be byte-identical");
                assert!(rep.font_nodes_scaled >= 10, "{fname}: expected >=10 scaled nodes, got {}", rep.font_nodes_scaled);
                assert!(rep.line_spacing_updated, "{fname}: expected line spacing updated");
                if fname == "uisettings.tencent.xml" {
                    assert!(rep.preserved_wegame_filter_colour && rep.preserved_combobox);
                }
            }
        }
    }
}
