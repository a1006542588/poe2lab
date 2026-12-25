//! Stable item IDs are independent of game paths and artwork IDs. Neither
//! the path to write nor the file to read is supplied by the webview.
use super::{find_resource_file, BundleToolClient, PriceColorThresholds, PriceCurrencyConfig};
use poe2lab_engines::patch_engine::{
    base_price_label, check_icon_dds_pair, stamp_icon_with_art, IconDdsError,
    ProceduralStampKind as Kind, ProceduralStampSpec,
};
use regex::Regex;
use serde::Deserialize;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeSet, HashMap, HashSet},
    fs,
    path::Path,
    sync::OnceLock,
};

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
    id: String,
    name: String,
    path: String,
    price_key: Option<String>,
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

    pub(super) fn has_price_slot(&self) -> bool {
        self.price_key.is_some()
    }
}

// Unique prices never use the price of the ordinary tablet they resemble.
const UNIQUE_TABLETS: [(&str, &str, &str, &str); 9] = [
    ("breachunique1", "Wraeclast Besieged", "围困", "breach"),
    ("deliriumunique1", "Clear Skies", "晴空", "delirium"),
    ("ritualunique1", "Freedom of Faith", "信念", "ritual"),
    ("genericunique1", "The Grand Project", "宏伟", "irradiated"),
    (
        "genericunique3",
        "Visions of Paradise",
        "乐园",
        "irradiated",
    ),
    ("overseerunique1", "Season of the Hunt", "狩猎", "overseer"),
    ("overseerunique2", "Cruel Hegemony", "霸权", "overseer"),
    ("abyssunique1", "Unforeseen Consequences", "因果", "abyss"),
    ("mastereddomain", "Mastered Domain", "疆域", "irradiated"),
];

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
                   price_key: Option<String>,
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
            id,
            name: match kind {
                Kind::Waystone => format!("{label} 引路石"),
                Kind::RegularTablet => format!("{label}碑牌"),
                Kind::UniqueTablet => format!("传奇碑牌·{label}"),
                _ => format!("未切割{label}宝石"),
            },
            path,
            price_key: price_key.map(|key| key.to_ascii_lowercase()),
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
            && (tier >= 15 || opts["icon_all_waystones"] != false);
        add(
            format!("waystone_{tier}"),
            legacy,
            format!("art/2ditems/maps/endgamemaps/endgamemap{tier}.dds"),
            Kind::Waystone,
            &format!("T{tier}"),
            color,
            Some(tier),
            Some(format!("Waystone (Tier {tier})")),
            art,
        )?;
    }
    let tablets = opts["icon_tablets"]
        .as_bool()
        .unwrap_or(opts["include_tablets"] != false);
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
            tablets,
            format!("art/2ditems/currency/precursortablets/precursortablet{file}.dds"),
            Kind::RegularTablet,
            label,
            color,
            None,
            Some(format!("{art} Tablet")),
            &format!("tablet_{art}"),
        )?;
    }
    for (file, name, label, art) in UNIQUE_TABLETS {
        add(
            format!("unique_{file}"),
            opts["icon_unique_tablets"] == true,
            format!("art/2ditems/currency/precursortablets/precursortablet{file}.dds"),
            Kind::UniqueTablet,
            label,
            [255, 193, 120],
            None,
            Some(name.to_owned()),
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
            None,
            &format!("uncut_{id}_gem"),
        )?;
    }
    if selected.is_some_and(|ids| !ids.is_empty()) {
        return Err("图标列表中有未知物品，请重新选择。".into());
    }
    Ok(targets)
}

#[derive(Default)]
pub(super) struct Coverage {
    pub priced: usize,
    pub missing: usize,
    pub hidden: usize,
    pub unmapped: usize,
    pub missing_keys: Vec<String>,
    pub filtered: usize,
    pub requested: usize,
}

impl Coverage {
    pub fn explain(mut self, items: &[Value]) -> Self {
        if self.requested == 0 { return self; }
        let mut hidden = HashSet::new();
        for row in items {
            let key = ["name_en", "name_cn"].iter().filter_map(|k| row[*k].as_str())
                .chain(row["aliases"].as_array().into_iter().flatten().filter_map(Value::as_str))
                .find_map(crate::market_client::canonical_icon_key);
            if let Some(key) = key {
                if row["suppressed"] == true { hidden.insert(key.to_ascii_lowercase()); }
            } else if matches!(row["api_type"].as_str(), Some("PrecursorTablets" | "UniqueTablets" | "Waystones"))
                || matches!(row["category"].as_str(), Some("引路石" | "碑牌" | "传奇碑牌" | "先驱碑牌")) {
                self.unmapped += 1;
            }
        }
        self.missing_keys.retain(|k| !hidden.contains(k));
        self.hidden = self.missing - self.missing_keys.len();
        self.missing = self.missing_keys.len();
        self
    }

    pub fn message(&self) -> String {
        if self.requested == 0 {
            return String::new();
        }
        let mut note = format!(
            " 图标底价 {}/{}，按本服同类或同阶计，不含随机词缀。",
            self.priced, self.requested
        );
        if self.missing > 0 {
            note.push_str(&format!(
                "{} 项无有效报价，可在图标预览中补齐缺价或手动设置。",
                self.missing
            ));
        }
        if self.hidden > 0 {
            note.push_str(&format!("{} 项已按单品设置隐藏。", self.hidden));
        }
        if self.unmapped > 0 {
            note.push_str(&format!("行情中另有 {} 条碑牌或引路石记录未匹配到已知物品。", self.unmapped));
        }
        if self.filtered > 0 {
            note.push_str(&format!("{} 项被标价门槛过滤。", self.filtered));
        }
        note
    }
}

// Always start with a fresh plan. Preserve the chosen caption and artwork;
// the other slot holds the same plain D/C/E amount as the name formatter.
pub(super) fn attach_prices(
    targets: &mut [Target],
    enabled: bool,
    prices: &HashMap<String, f64>,
    thresholds: &PriceColorThresholds,
    currency: &PriceCurrencyConfig,
    hide_1c: bool,
) -> Coverage {
    let mut report = Coverage::default();
    if !enabled {
        return report;
    }
    for target in targets {
        let Some(key) = &target.price_key else {
            continue;
        };
        report.requested += 1;
        let Some(&ex) = prices.get(key) else {
            report.missing += 1;
            report.missing_keys.push(key.clone());
            continue;
        };
        let Some(text) = base_price_label(ex, thresholds, currency, hide_1c) else {
            report.filtered += 1;
            continue;
        };
        if target.spec.top_label.is_empty() {
            target.spec.top_label = text;
        } else {
            target.spec.bottom_left_badge = text;
        }
        report.priced += 1;
    }
    report
}

// Store only selected IDs, their styles, and the fingerprints of both files.
// A later quick refresh must never replace user imports or unapplied edits.
fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

pub(super) fn receipt(opts: &Value, targets: &[Target], files: &[(String, Vec<u8>)]) -> Value {
    let mut record = json!({
        "icon_label_position": opts["icon_label_position"],
        "icon_show_price": opts["icon_show_price"] != false,
        "icon_selected": [], "icon_overrides": {}, "files": {}
    });
    for t in targets.iter().filter(|t| t.price_key.is_some()) {
        record["icon_selected"]
            .as_array_mut()
            .unwrap()
            .push(json!(t.id));
        record["icon_overrides"][&t.id] = opts["icon_overrides"][&t.id].clone();
        for path in t.paths() {
            if let Some((_, bytes)) = files.iter().find(|(p, _)| *p == path) {
                record["files"][&path] = digest(bytes).into();
            }
        }
    }
    record
}

pub(super) fn refresh_targets(
    record: &Value,
    installed: &BTreeSet<String>,
) -> Result<Vec<Target>, String> {
    if record["icon_show_price"] != true || !record["icon_selected"].is_array() {
        return Ok(Vec::new());
    }
    let mut targets = plan(record)?;
    targets.retain(|t| {
        t.price_key.is_some()
            && t.paths().iter().all(|p| {
                installed.contains(p) && record["files"][p].as_str().is_some_and(|s| s.len() == 64)
            })
    });
    Ok(targets)
}

pub(super) fn verify_installed(
    record: &Value,
    targets: &[Target],
    extracted: &std::path::Path,
) -> Result<(), String> {
    for path in targets.iter().flat_map(Target::paths) {
        let data = fs::read(extracted.join(&path))
            .map_err(|_| "缺少已安装图标，请重新检查并安装方案。")?;
        if record["files"][&path] != digest(&data) {
            return Err("已安装图标已被其他补丁更改，已停止极速刷价。请在工坊确认图标选择和覆盖范围后重新安装。".into());
        }
    }
    Ok(())
}

struct Pair {
    main: Vec<u8>,
    companion: Vec<u8>,
}

/// Keep the bytes checked for this request until rendering. Bind their
/// fingerprint to the confirmation so a changed format requires a fresh plan.
#[derive(Default)]
pub(super) struct Sources {
    pairs: HashMap<String, Pair>,
    pub fingerprint: String,
    pub excluded: BTreeSet<String>,
    pub reasons: Vec<String>,
}

// Use the original base even in merge mode. Only an independent snapshot
// layer uses the live files as its base.
pub(super) fn preflight(
    client: &BundleToolClient,
    targets: &mut Vec<Target>,
    live: bool,
) -> Result<Sources, String> {
    if targets.is_empty() {
        return Ok(Sources::default());
    }
    let tmp = tempfile::tempdir().map_err(|_| "创建图标预处理目录失败。")?;
    let paths = targets.iter().flat_map(Target::paths).collect::<Vec<_>>();
    if client.extract(tmp.path(), &paths, live, |_| {})?.exit_code != 0 {
        return Err("读取图标底图失败，请检查客户端版本和备份。".into());
    }
    let sources = Sources::check(tmp.path(), targets)?;
    sources.retain_supported(targets);
    Ok(sources)
}

impl Sources {
    fn check(root: &Path, targets: &[Target]) -> Result<Self, String> {
        let mut result = Self::default();
        let mut fingerprint = Sha256::new();
        // Normal client icons use about 65 KiB per pair. Bound total retained
        // data even when a third-party pack contains oversized textures.
        let mut remaining = 96 * 1024 * 1024_u64;
        for target in targets {
            let [main, header] = target.paths();
            let mut read = |path: &str| -> Result<Vec<u8>, String> {
                let file = root.join(path);
                let missing = || format!("读取{}图标资源失败：{path}。请核对客户端文件，或在工坊取消勾选该图标。", target.name);
                let size = fs::metadata(&file).map_err(|_| missing())?.len();
                remaining = remaining.checked_sub(size).ok_or("图标资源总大小异常，已停止预检。")?;
                let bytes = fs::read(file).map_err(|_| missing())?;
                if bytes.len() as u64 != size {
                    return Err("预检期间图标发生变化，请重新检查。".into());
                }
                fingerprint.update(path.as_bytes());
                fingerprint.update(size.to_le_bytes());
                fingerprint.update(&bytes);
                Ok(bytes)
            };
            let pair = Pair { main: read(&main)?, companion: read(&header)? };
            match check_icon_dds_pair(&pair.main, &pair.companion) {
                Ok(()) => {
                    result.pairs.insert(main, pair);
                }
                Err(IconDdsError::Unsupported(detail)) => {
                    result.excluded.extend([main, header]);
                    result.reasons.push(format!("{}：DDS 格式不支持，跳过主图及缩略图（{detail}）。", target.name));
                }
                Err(IconDdsError::Invalid(detail)) => {
                    return Err(format!("{}图标数据异常（{detail}），已停止预检。请检查游戏文件或在工坊取消勾选该图标。", target.name));
                }
            }
        }
        result.fingerprint = format!("{:x}", fingerprint.finalize());
        Ok(result)
    }

    fn retain_supported(&self, targets: &mut Vec<Target>) {
        targets.retain(|t| self.pairs.contains_key(&t.path));
    }

    pub fn notice(&self) -> String {
        match self.reasons.len() {
            0 => String::new(),
            1 => format!(" {}", self.reasons[0]),
            n => format!(" {n} 组图标格式不兼容，已整组跳过。{}", self.reasons[0]),
        }
    }

    pub fn render(&self, targets: &[Target]) -> Result<Vec<(String, Vec<u8>)>, String> {
        if targets.is_empty() {
            return Ok(Vec::new());
        }
        let font = find_resource_file("fonts/ChillRoundM.ttf")
            .and_then(|p| fs::read(p).ok())
            .ok_or("缺少角标字体，请完整解压工具包。")?;
        let mut output = Vec::with_capacity(targets.len() * 2);
        for target in targets {
            let [main, header] = target.paths();
            let source = self.pairs.get(&main).ok_or("图标选择与预检不一致，请重新分析。")?;
            let (dds, hdr) = stamp_icon_with_art(
                &source.main,
                Some(&source.companion),
                &target.spec,
                Some(&font),
                target.art,
            )
            .map_err(|e| format!("{}图标绘制失败：{e}。请在工坊检查该图标设置。", target.name))?;
            output.push((main, dds));
            output.push((header, hdr.ok_or("缺少图标缩略图。")?));
        }
        Ok(output)
    }
}

#[cfg(test)]
mod tests {
    use super::super::{build_price_lookup_from_snapshot, get_bundle_tool_exe};
    use super::*;
    use poe2lab_engines::patch_engine::{
        compute_price_color_thresholds, stamp_icon_dds_and_header,
    };
    use serde_json::json;

    fn render_extracted(root: &Path, targets: &[Target]) -> Result<Vec<(String, Vec<u8>)>, String> {
        Sources::check(root, targets)?.render(targets)
    }

    #[test]
    fn unknown_breach_format_excludes_the_pair_before_pricing_and_receipts() {
        use poe2lab_engines::patch_engine::{encode_rgba8_dds, render_procedural_icon_stamp};
        let opts = json!({"icon_selected":["waystone_1","tablet_breach","tablet_expedition"]});
        let dir = tempfile::tempdir().unwrap();
        let mut targets = plan(&opts).unwrap();
        let blank = render_procedural_icon_stamp(None, 108, 108, &targets[0].spec, None);
        let (main, _) = encode_rgba8_dds(&blank, 7);
        // The procedural renderer enforces a 32px minimum. Start the synthetic
        // thumbnail at mip 1 (54px) rather than rounding mip 2 (27px) up.
        let thumb = render_procedural_icon_stamp(None, 54, 54, &targets[0].spec, None);
        let mut header = vec![0; 28];
        header.extend(encode_rgba8_dds(&thumb, 6).0);
        for target in &targets {
            let [p, h] = target.paths();
            fs::create_dir_all(dir.path().join(&p).parent().unwrap()).unwrap();
            fs::write(dir.path().join(p), &main).unwrap();
            fs::write(dir.path().join(h), &header).unwrap();
        }
        let original = Sources::check(dir.path(), &targets).unwrap();
        let breach = targets[1].paths();
        let mut unknown = main.clone();
        unknown[84..88].copy_from_slice(b"DXT1");
        fs::write(dir.path().join(&breach[0]), &unknown).unwrap();
        let checked = Sources::check(dir.path(), &targets).unwrap();
        assert_ne!(original.fingerprint, checked.fingerprint);
        assert_eq!(checked.excluded, BTreeSet::from(breach.clone()));
        assert_eq!(checked.reasons.len(), 1);
        assert!(checked.notice().contains("裂隙碑牌") && checked.notice().contains("FourCC"));
        checked.retain_supported(&mut targets);
        let prices = HashMap::from([("breach tablet".to_string(), 11.0), ("expedition tablet".to_string(), 10.0)]);
        let coverage = attach_prices(&mut targets, true, &prices, &PriceColorThresholds::default(),
            &PriceCurrencyConfig::default(), false);
        assert_eq!((coverage.requested, coverage.priced), (2, 1));
        let files = checked.render(&targets).unwrap();
        assert_eq!(files.len(), 4);
        let record = receipt(&opts, &targets, &files);
        assert_eq!(record["icon_selected"], json!(["waystone_1","tablet_expedition"]));
        for path in &breach {
            assert!(record["files"].get(path).is_none());
            assert!(files.iter().all(|(p, _)| p != path));
        }
        assert_eq!(fs::read(dir.path().join(&breach[0])).unwrap(), unknown);
        let installed = files.iter().map(|(p, _)| p.clone()).collect();
        assert_eq!(refresh_targets(&record, &installed).unwrap().len(), 2);

        // The companion on its own is equally important. Structural damage
        // or a missing file, unlike an unknown format, must not be ignored.
        let mut single = plan(&json!({"icon_selected":["tablet_breach"]})).unwrap();
        fs::write(dir.path().join(&breach[0]), main).unwrap();
        header[28+128..28+132].copy_from_slice(&98u32.to_le_bytes());
        fs::write(dir.path().join(&breach[1]), &header).unwrap();
        let checked = Sources::check(dir.path(), &single).unwrap();
        assert!(checked.notice().contains("DXGI=98"));
        assert_eq!(checked.excluded, BTreeSet::from(breach.clone()));
        fs::write(dir.path().join(&breach[1]), &header[..88]).unwrap();
        assert!(matches!(Sources::check(dir.path(), &single), Err(s) if s.contains("数据异常")));
        fs::remove_file(dir.path().join(&breach[1])).unwrap();
        assert!(matches!(Sources::check(dir.path(), &single), Err(s) if s.contains("读取裂隙碑牌")));
        checked.retain_supported(&mut single);
        assert!(checked.render(&single).unwrap().is_empty());
    }

    #[test]
    fn icon_plan_and_stamper_cover_all_selectable_groups() {
        let defaults = plan(&json!({"include_uncut_gems":true, "include_tablets":true})).unwrap();
        assert_eq!(defaults.len(), 24);
        let legacy = plan(&json!({"icon_all_waystones":false, "icon_tablets":false})).unwrap();
        assert_eq!(legacy.len(), 2);
        assert_eq!(legacy[0].spec.top_label, "T15");
        let all = plan(
            &json!({"icon_uncut_gems":true, "icon_tablets":true, "icon_unique_tablets":true,
            "icon_all_waystones":true, "icon_label_position":"corner"}),
        )
        .unwrap();
        assert_eq!(all.len(), 36);
        assert_eq!(
            all.iter().map(|t| &t.path).collect::<HashSet<_>>().len(),
            36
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
        let gems = plan(
            &json!({"include_waystones":false,"include_tablets":false, "icon_uncut_gems":true}),
        )
        .unwrap();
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
    fn price_coverage_keeps_tiers_and_uniques_separate_and_preserves_captions() {
        let opts = json!({
            "icon_selected": ["waystone_1", "waystone_2", "tablet_breach", "unique_breachunique1",
                              "unique_genericunique1", "gem_spirit"],
            "icon_overrides": {"tablet_breach":{"position":"corner","label":"裂","art":"painted"}}
        });
        let mut targets = plan(&opts).unwrap();
        let items = [
            json!({"name_en":"Waystone (Tier 1)", "exalted":2.5}),
            json!({"name_en":"Waystone (Tier 2)", "exalted":0.5}),
            json!({"name_en":"Breach Tablet", "exalted":12}),
            json!({"name_en":"The Grand Project", "exalted":360}),
            json!({"name_en":"Wraeclast Besieged", "suppressed":true}),
        ];
        let (prices, _) = build_price_lookup_from_snapshot(&items, 180., 60.);
        let th = PriceColorThresholds::default();
        let cfg = PriceCurrencyConfig {
            min_exalted: 1.,
            ..Default::default()
        };
        let disabled = attach_prices(&mut targets, false, &prices, &th, &cfg, false);
        assert_eq!(disabled.requested, 0);
        assert!(disabled.message().is_empty() && targets[0].spec.bottom_left_badge.is_empty());
        let report = attach_prices(&mut targets, true, &prices, &th, &cfg, false);
        assert_eq!(
            (
                report.requested,
                report.priced,
                report.missing,
                report.filtered
            ),
            (5, 3, 1, 1)
        );
        let report = report.explain(&items);
        assert_eq!((report.hidden, report.missing, report.filtered), (1, 0, 1));
        let get = |id: &str| targets.iter().find(|t| t.id == id).unwrap();
        assert_eq!(get("waystone_1").spec.top_label, "T1");
        assert_eq!(get("waystone_1").spec.bottom_left_badge, "2.5E");
        assert!(get("waystone_2").spec.bottom_left_badge.is_empty());
        assert_eq!(get("tablet_breach").spec.bottom_left_badge, "裂");
        assert_eq!(get("tablet_breach").spec.top_label, "4C");
        assert!(get("tablet_breach").painted());
        assert!(get("unique_breachunique1")
            .spec
            .bottom_left_badge
            .is_empty());
        assert_eq!(get("unique_genericunique1").spec.bottom_left_badge, "2D");
        assert!(get("gem_spirit").price_key.is_none());
    }

    #[test]
    fn refresh_receipt_requires_both_files_and_rejects_replaced_art_or_thumbnail() {
        let opts = json!({
            "icon_selected":["tablet_mapboss","gem_skill","waystone_16"],
            "icon_overrides":{"tablet_mapboss":{"label":"王","position":"corner","art":"painted"},
                              "waystone_2":{"label":"不选"}}
        });
        let initial = plan(&opts).unwrap();
        let files: Vec<_> = initial
            .iter()
            .flat_map(Target::paths)
            .map(|p| (p.clone(), p.into_bytes()))
            .collect();
        let mut installed: BTreeSet<_> = files.iter().map(|(p, _)| p.clone()).collect();
        let record = receipt(&opts, &initial, &files);
        assert_eq!(
            record["icon_selected"],
            json!(["waystone_16", "tablet_mapboss"])
        );
        assert_eq!(record["files"].as_object().unwrap().len(), 4);
        assert!(record["icon_overrides"].get("waystone_2").is_none());
        let restored = refresh_targets(&record, &installed).unwrap();
        assert_eq!(restored.len(), 2);
        assert_eq!(restored[1].spec.bottom_left_badge, "王");
        assert!(restored[1].painted());
        let tmp = tempfile::tempdir().unwrap();
        for (p, bytes) in &files {
            let path = tmp.path().join(p);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, bytes).unwrap();
        }
        verify_installed(&record, &restored, tmp.path()).unwrap();
        for path in restored[1].paths() {
            let dst = tmp.path().join(&path);
            fs::write(&dst, b"changed after install").unwrap();
            assert!(verify_installed(&record, &restored, tmp.path()).is_err());
            fs::write(&dst, path.as_bytes()).unwrap();
            installed.remove(&path);
            let remaining = refresh_targets(&record, &installed).unwrap();
            assert_eq!(remaining.len(), 1);
            assert_eq!(remaining[0].id, "waystone_16");
            installed.insert(path.clone());
            let mut unsigned = record.clone();
            unsigned["files"][&path] = Value::Null;
            assert_eq!(refresh_targets(&unsigned, &installed).unwrap().len(), 1);
        }
        let mut off = record;
        off["icon_show_price"] = json!(false);
        assert!(refresh_targets(&off, &installed).unwrap().is_empty());
        assert!(refresh_targets(&Value::Null, &installed)
            .unwrap()
            .is_empty());
    }

    #[test]
    #[ignore = "POE2LAB_ICON_FIXTURE: extracted global/, cn/ and a captured public prices.json"]
    fn render_price_icons_from_local_copies() {
        use crate::{config::ConfigStore, market_client::MarketService};
        let root = std::path::PathBuf::from(std::env::var_os("POE2LAB_ICON_FIXTURE").unwrap());
        let preview = root.join("preview");
        let raw = serde_json::from_slice(&fs::read(root.join("prices.json")).unwrap()).unwrap();
        let scratch = tempfile::tempdir().unwrap();
        let cfg = ConfigStore::from_path(scratch.path().join("config.json"));
        let service = MarketService::from_cache(cfg.clone(), raw);
        let opts = json!({
            "icon_all_waystones":true, "icon_tablets":true, "icon_unique_tablets":true,
            "icon_overrides":{
                "tablet_mapboss":{"position":"corner","art":"painted"},
                "unique_mastereddomain":{"art":"painted"}
            }
        });
        fs::create_dir_all(&preview).unwrap();
        for realm in ["global", "cn"] {
            let src = root.join(realm);
            let (snapshot, _) = service.patch_snapshot(realm);
            let (prices, values) =
                build_price_lookup_from_snapshot(&snapshot.items, snapshot.d2e, snapshot.d2c);
            let th = compute_price_color_thresholds(&values, snapshot.d2e, snapshot.d2c, None);
            let currency = PriceCurrencyConfig::default();
            let mut targets = plan(&opts).unwrap();
            assert_eq!(targets.len(), 33);
            let clean = render_extracted(&src, &targets).unwrap();
            let report = attach_prices(&mut targets, true, &prices, &th, &currency, false);
            assert_eq!(report.requested, 33);
            assert_eq!(report.priced, if realm == "global" { 17 } else { 0 });
            assert_eq!(report.priced + report.filtered + report.missing, 33);
            let market = render_extracted(&src, &targets).unwrap();
            // Use disposable per-realm settings, not a fabricated market feed.
            let mut synthetic = plan(&opts).unwrap();
            let ex = if realm == "global" { 12.5 } else { 0.75 };
            let mut items = json!({});
            for t in &synthetic {
                let key = t
                    .spec
                    .waystone_tier
                    .map(|tier| format!("引路石（{tier} 阶）"))
                    .unwrap_or_else(|| t.price_key.clone().unwrap());
                items[&key] = json!({"unit":"E", "value":ex, "name_en":key});
            }
            cfg.update_patch(json!({"price_patch_options":{"custom_prices":{(realm):{
                "enabled":true, "items":items
            }}}}))
            .unwrap();
            let (custom, _) = service.patch_snapshot(realm);
            let ctx = super::super::patch_prices(&custom, &opts, &cfg.get().price_patch_options);
            for t in &synthetic {
                assert_eq!(
                    ctx.price_map.get(t.price_key.as_ref().unwrap()),
                    Some(&ex),
                    "{}",
                    t.id
                );
            }
            let full = attach_prices(
                &mut synthetic,
                true,
                &ctx.price_map,
                &ctx.thresholds,
                &ctx.currency_cfg,
                ctx.hide_1c,
            );
            assert_eq!(full.priced, 33);
            let priced = render_extracted(&src, &synthetic).unwrap();
            let installed = priced
                .iter()
                .map(|(p, _)| p.clone())
                .collect::<BTreeSet<_>>();
            assert_eq!(installed.len(), 66);
            let record = receipt(&opts, &synthetic, &priced);
            let mut refresh = refresh_targets(&record, &installed).unwrap();
            let empty = attach_prices(&mut refresh, true, &HashMap::new(), &th, &currency, false);
            assert_eq!(empty.missing, 33);
            let cleared = render_extracted(&src, &refresh).unwrap();
            assert!(
                cleared == clean,
                "{realm}: previous quote survived a clean refresh"
            );
            let mut changed = 0;
            for (i, t) in targets.iter().enumerate() {
                let j = i * 2;
                let original = fs::read(src.join(&t.path)).unwrap();
                let companion = fs::read(src.join(t.paths()[1].as_str())).unwrap();
                for batch in [&clean, &market, &priced, &cleared] {
                    let (main, tail) = (&batch[j].1, &batch[j + 1].1);
                    assert_eq!((main.len(), tail.len()), (62_244, 3_932));
                    assert!(main[..148] == original[..148] && tail[..156] == companion[..156]);
                    assert!(main[main.len() - (tail.len() - 156)..] == tail[156..]);
                }
                assert!(
                    priced[j] != clean[j] && priced[j + 1] != clean[j + 1],
                    "{}",
                    t.id
                );
                if market[j] != clean[j] {
                    changed += 1;
                }
                if matches!(
                    t.id.as_str(),
                    "waystone_16"
                        | "tablet_breach"
                        | "tablet_mapboss"
                        | "unique_genericunique1"
                        | "unique_mastereddomain"
                ) {
                    for (tag, batch) in [
                        ("market", &market),
                        ("sample", &priced),
                        ("clear", &cleared),
                    ] {
                        fs::write(
                            preview.join(format!("{realm}-{}-{tag}.dds", t.id)),
                            &batch[j].1,
                        )
                        .unwrap();
                    }
                }
            }
            assert_eq!(changed, report.priced);
            println!("{realm}: 33 pairs, {} captured prices, {} missing, {} filtered; 33 sample prices cleared",
                     report.priced, report.missing, report.filtered);
        }
    }

    #[test]
    #[ignore = "read-only extraction from two installed game clients"]
    fn prepare_installed_icons_in_temp_only() {
        let mut opts =
            json!({"icon_all_waystones":true,"icon_uncut_gems":true,"icon_tablets":true});
        let mut vanilla = plan(&opts).unwrap();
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
        let mut painted = plan(&opts).unwrap();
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
            let a = preflight(&client, &mut vanilla, false).unwrap().render(&vanilla).unwrap();
            let b = preflight(&client, &mut painted, false).unwrap().render(&painted).unwrap();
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
