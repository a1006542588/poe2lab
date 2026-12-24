//! Stable item IDs are independent of game paths and artwork IDs. Neither
//! the path to write nor the file to read is supplied by the webview.
use super::{find_resource_file, BundleToolClient};
use poe2lab_engines::patch_engine::{
    stamp_icon_with_art, ProceduralStampKind as Kind, ProceduralStampSpec,
};
use regex::Regex;
use serde::Deserialize;
use serde_json::Value;
use std::{collections::HashSet, fs, sync::OnceLock};

macro_rules! art_files {
    ($($name:literal),+) => {
        fn artwork(id: &str) -> Result<&'static [u8], String> {
            match id {
                $($name => Ok(include_bytes!(concat!("../../resources/icons/", $name, ".png")))),+,
                _ => Err("未识别的图标底图，请重新选择。".into()),
            }
        }
    }
}
art_files!(
    "waystone_white",
    "waystone_yellow",
    "waystone_red",
    "waystone_t16",
    "tablet_breach",
    "tablet_delirium",
    "tablet_expedition",
    "tablet_ritual",
    "tablet_irradiated",
    "tablet_overseer",
    "tablet_abyss",
    "tablet_temple",
    "uncut_skill_gem",
    "uncut_support_gem",
    "uncut_spirit_gem"
);

#[derive(Deserialize, Default)]
struct Style {
    position: Option<String>,
    color: Option<String>,
    label: Option<String>,
    art: Option<String>,
}

pub(super) struct Target {
    path: String,
    spec: ProceduralStampSpec,
    art: Option<&'static [u8]>,
}

impl Target {
    pub(super) fn paths(&self) -> [String; 2] {
        [self.path.clone(), format!("{}.header", self.path)]
    }

    pub(super) fn painted(&self) -> bool {
        self.art.is_some()
    }
}

pub(super) fn plan(opts: &Value) -> Result<Vec<Target>, String> {
    let mut selected = opts
        .get("icon_selected")
        .filter(|v| !v.is_null())
        .map(|v| serde_json::from_value::<HashSet<String>>(v.clone()))
        .transpose()
        .map_err(|_| "请重新选择要替换的图标。")?;
    let mut targets = Vec::new();
    let mut add = |id: String,
                   legacy: bool,
                   path: String,
                   kind,
                   label: &str,
                   mut accent: [u8; 3],
                   tier: Option<u8>,
                   painted: &str|
     -> Result<(), String> {
        if !selected.as_mut().map_or(legacy, |ids| ids.remove(&id)) {
            return Ok(());
        }
        let style = serde_json::from_value::<Option<Style>>(opts["icon_overrides"][&id].clone())
            .map_err(|_| "图标样式格式错误，请重置该项。")?
            .unwrap_or_default();
        let corner = match style.position.as_deref() {
            None => opts["icon_label_position"] == "corner",
            Some("top") => false,
            Some("corner") => true,
            _ => return Err("请选择顶部或左下角标。".into()),
        };
        if let Some(hex) = style.color {
            if hex.len() != 7
                || !hex.starts_with('#')
                || !hex[1..].bytes().all(|b| b.is_ascii_hexdigit())
            {
                return Err("角标颜色需为 #RRGGBB。".into());
            }
            for (i, channel) in accent.iter_mut().enumerate() {
                *channel = u8::from_str_radix(&hex[1 + i * 2..3 + i * 2], 16)
                    .map_err(|_| "角标颜色错误")?;
            }
        }
        static LABEL: OnceLock<Regex> = OnceLock::new();
        let text = match style.label.filter(|s| !s.is_empty()) {
            Some(s)
                if LABEL
                    .get_or_init(|| Regex::new(r"\A[\p{Han}A-Za-z0-9]{1,3}\z").unwrap())
                    .is_match(&s) =>
            {
                s
            }
            Some(_) => return Err("角标限 1–3 个汉字、字母或数字。".into()),
            None if corner && tier.is_some() => label.trim_start_matches('T').to_owned(),
            None => label.to_owned(),
        };
        let art = match style.art.as_deref() {
            None | Some("original") => None,
            Some("painted") => Some(artwork(painted)?),
            Some(id) => Some(artwork(id)?),
        };
        targets.push(Target {
            path,
            art,
            spec: ProceduralStampSpec {
                kind,
                top_label: if corner { String::new() } else { text.clone() },
                bottom_left_badge: if corner { text } else { String::new() },
                accent_rgb: accent,
                bg_rgb: [20, 16, 28],
                waystone_tier: tier,
            },
        });
        Ok(())
    };
    for tier in 1..=16 {
        let (color, art) = match tier {
            16 => ([255, 215, 0], "waystone_t16"),
            15 => ([255, 90, 90], "waystone_red"),
            11..=14 => ([212, 160, 255], "waystone_red"),
            6..=10 => ([114, 216, 255], "waystone_yellow"),
            _ => ([197, 233, 219], "waystone_white"),
        };
        let legacy = opts["include_waystones"] != false
            && (tier >= 15 || opts["icon_all_waystones"] == true);
        add(
            format!("waystone_{tier}"),
            legacy,
            format!("art/2ditems/maps/endgamemaps/endgamemap{tier}.dds"),
            Kind::Waystone,
            &format!("T{tier}"),
            color,
            Some(tier),
            art,
        )?;
    }
    // Legacy include_tablets / include_uncut_gems are pricing options, not icon selection.
    for (id, file, label, color, art) in [
        ("breach", "breach", "裂隙", [229, 155, 255], "breach"),
        ("delirium", "delirium", "迷雾", [197, 210, 255], "delirium"),
        (
            "expedition",
            "expedition",
            "探险",
            [255, 199, 102],
            "expedition",
        ),
        ("ritual", "ritual", "祭祀", [255, 130, 130], "ritual"),
        ("generic", "generic", "通用", [244, 232, 218], "irradiated"),
        ("mapboss", "boss", "首领", [255, 190, 90], "overseer"),
        ("abyss", "abyss", "深渊", [135, 255, 135], "abyss"),
        ("incursion", "incursion", "神庙", [255, 225, 90], "temple"),
    ] {
        add(
            format!("tablet_{id}"),
            opts["icon_tablets"] == true,
            format!("art/2ditems/currency/precursortablets/precursortablet{file}.dds"),
            Kind::RegularTablet,
            label,
            color,
            None,
            &format!("tablet_{art}"),
        )?;
    }
    for (id, file, label, color) in [
        ("skill", "skillgem", "技能", [125, 255, 214]),
        ("support", "supportgem", "辅助", [130, 200, 255]),
        ("spirit", "skillgembuff", "精魂", [255, 219, 120]),
    ] {
        add(
            format!("gem_{id}"),
            opts["icon_uncut_gems"] == true,
            format!("art/2ditems/gems/uncut{file}.dds"),
            Kind::UncutGem,
            label,
            color,
            None,
            &format!("uncut_{id}_gem"),
        )?;
    }
    if selected.is_some_and(|ids| !ids.is_empty()) {
        return Err("图标列表中有未知物品，请重新选择。".into());
    }
    Ok(targets)
}

// Start from the original base even in merge mode: switching back from
// painted art or moving a badge must not leave the previous image underneath.
pub(super) fn prepare(
    client: &BundleToolClient,
    targets: &[Target],
) -> Result<Vec<(String, Vec<u8>)>, String> {
    if targets.is_empty() {
        return Ok(Vec::new());
    }
    let tmp = tempfile::tempdir().map_err(|_| "创建图标预处理目录失败。")?;
    let paths = targets.iter().flat_map(Target::paths).collect::<Vec<_>>();
    if client.extract(tmp.path(), &paths, false, |_| {})?.exit_code != 0 {
        return Err("读取图标底图失败，请检查客户端版本和备份。".into());
    }
    let font = find_resource_file("fonts/ChillRoundM.ttf")
        .and_then(|p| fs::read(p).ok())
        .ok_or("缺少角标字体，请完整解压工具包。")?;
    let mut output = Vec::with_capacity(paths.len());
    for target in targets {
        let [main, header] = target.paths();
        let read = |path: &str| {
            fs::read(tmp.path().join(path)).map_err(|_| format!("缺少图标资源：{path}"))
        };
        let (dds, hdr) = stamp_icon_with_art(
            &read(&main)?,
            Some(&read(&header)?),
            &target.spec,
            Some(&font),
            target.art,
        )
        .map_err(|e| format!("图标生成失败，请核对角标文字和游戏版本：{main} · {e}"))?;
        output.push((main, dds));
        output.push((header, hdr.ok_or("缺少图标缩略图。")?));
    }
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::super::get_bundle_tool_exe;
    use super::*;
    use poe2lab_engines::patch_engine::stamp_icon_dds_and_header;
    use serde_json::json;

    #[test]
    fn icon_plan_and_stamper_cover_all_selectable_groups() {
        let legacy = plan(&json!({"include_uncut_gems":true, "include_tablets":true})).unwrap();
        assert_eq!(legacy.len(), 2);
        assert_eq!(legacy[0].spec.top_label, "T15");
        let all = plan(&json!({"icon_uncut_gems":true, "icon_tablets":true,
            "icon_all_waystones":true, "icon_label_position":"corner"}))
        .unwrap();
        assert_eq!(all.len(), 27);
        assert_eq!(
            all.iter().map(|t| &t.path).collect::<HashSet<_>>().len(),
            27
        );
        let font = fs::read(find_resource_file("fonts/ChillRoundM.ttf").unwrap()).unwrap();
        let blank = poe2lab_engines::patch_engine::render_procedural_icon_stamp(
            None,
            108,
            108,
            &legacy[0].spec,
            None,
        );
        let (dds, _) = poe2lab_engines::patch_engine::encode_rgba8_dds(&blank, 1);
        for Target { path: vp, spec, .. } in all {
            assert!(
                vp.ends_with(".dds")
                    && spec.top_label.is_empty()
                    && !spec.bottom_left_badge.is_empty()
            );
            let stamped = poe2lab_engines::patch_engine::render_procedural_icon_stamp(
                None,
                108,
                108,
                &spec,
                Some(&font),
            );
            let plain = poe2lab_engines::patch_engine::render_procedural_icon_stamp(
                None, 108, 108, &spec, None,
            );
            assert!(stamped != plain);
            let (result, _) = stamp_icon_dds_and_header(&dds, None, &spec, Some(&font)).unwrap();
            assert!(result != dds && result.len() == dds.len());
        }
        let gems = plan(&json!({"include_waystones":false, "icon_uncut_gems":true})).unwrap();
        assert!(gems.len() == 3 && gems.iter().all(|t| t.spec.kind == Kind::UncutGem));
    }

    #[test]
    fn explicit_selection_wins_and_only_catalogue_art_is_allowed() {
        let mut opts = json!({
            "icon_selected":["waystone_2","gem_spirit","tablet_mapboss","gem_spirit"],
            "include_waystones":false, "icon_tablets":true, "icon_all_waystones":true,
            "icon_overrides":{
                "waystone_2":{"position":"corner","art":"painted"},
                "tablet_mapboss":{"color":"#00cCFf","label":"王A1","art":"uncut_spirit_gem"},
                "gem_spirit":null
            }
        });
        let t = plan(&opts).unwrap();
        assert_eq!(t.len(), 3);
        assert_eq!(t[0].spec.bottom_left_badge, "2");
        assert_eq!(t[0].art.unwrap(), artwork("waystone_white").unwrap());
        assert!(t[1].path.ends_with("precursortabletboss.dds"));
        assert_eq!(t[1].spec.accent_rgb, [0, 204, 255]);
        assert_eq!(t[1].spec.top_label, "王A1");
        assert_eq!(t[1].art.unwrap(), artwork("uncut_spirit_gem").unwrap());
        assert!(t[2].path.ends_with("uncutskillgembuff.dds") && !t[2].painted());
        for invalid in [
            json!({"art":"../file"}),
            json!({"position":"left"}),
            json!({"label":"A\nB"}),
            json!({"label":"1234"}),
            json!({"color":"#中文"}),
            json!({"label":42}),
        ] {
            opts["icon_overrides"]["waystone_2"] = invalid;
            assert!(plan(&opts).is_err());
        }
        opts["icon_selected"] = json!([]);
        assert!(plan(&opts).unwrap().is_empty());
        opts["icon_selected"] = json!(["../bad"]);
        assert!(plan(&opts).is_err());
    }

    #[test]
    #[ignore = "read-only extraction from two installed game clients"]
    fn prepare_installed_icons_in_temp_only() {
        let mut opts =
            json!({"icon_all_waystones":true,"icon_uncut_gems":true,"icon_tablets":true});
        let vanilla = plan(&opts).unwrap();
        for id in (1..=16).map(|i| format!("waystone_{i}")).chain(
            [
                "tablet_breach",
                "tablet_delirium",
                "tablet_expedition",
                "tablet_ritual",
                "tablet_generic",
                "tablet_mapboss",
                "tablet_abyss",
                "tablet_incursion",
                "gem_skill",
                "gem_support",
                "gem_spirit",
            ]
            .map(String::from),
        ) {
            opts["icon_overrides"][&id] = json!({"art":"painted"});
        }
        let painted = plan(&opts).unwrap();
        assert_eq!(
            painted
                .iter()
                .filter_map(|t| t.art)
                .collect::<HashSet<_>>()
                .len(),
            15
        );
        for var in ["POE2_TEST_GLOBAL", "POE2_TEST_CN"] {
            let game = std::env::var_os(var).unwrap();
            let client = BundleToolClient::new(get_bundle_tool_exe().unwrap(), game.into(), None);
            let a = prepare(&client, &vanilla).unwrap();
            let b = prepare(&client, &painted).unwrap();
            assert_eq!((a.len(), b.len()), (54, 54));
            for ((path, src), (dst, out)) in a.iter().zip(b.iter()) {
                assert_eq!(path, dst);
                assert_eq!(src.len(), out.len());
                assert!(src != out, "{path}");
            }
            println!(
                "{var}: 27 item icons and 27 streamed previews rendered with both base styles"
            );
        }
    }
}
