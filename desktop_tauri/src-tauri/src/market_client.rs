//! Dual-Realm Live Market Fetcher (ETag + Configurable Refresh Timer + Instant Push),
//! Full 4-Layer Custom CN Pricing Engine,
//! Complete PoE2 1.0 Clipboard Item Parser (CN & EN + Waystone 4 Core Stats + Tablet + 97 Pale Sovereign Affinities),
//! Trade2 Live Price Checker (Official API + Cloud Relay Fallback + 5-Bar Denoised Histogram + Seller Deduplication),
//! and Offline Chinese Market Search Engine (4,381 items + 9,456 stats + ALL 6 operators AND/NOT/IF/COUNT/WEIGHT/WEIGHT2).

use crate::config::{find_resource_file, get_market_cache_path, ConfigStore, APP_VERSION};
use crate::cookie_auth::build_rustls_client;
use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::header::{HeaderMap, HeaderValue, ACCEPT, AUTHORIZATION, COOKIE, IF_NONE_MATCH};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, RwLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Emitter};

// ============================================================================
// 1. 4-Layer Custom CN Pricing Engine
// ============================================================================

mod feed;
mod categories;
mod stat_match;
mod map_types;
mod samples;
mod tablet_samples;
mod affix_evidence;

const MIN_MULT: f64 = 0.05;
const MAX_MULT: f64 = 20.0;
const MAX_ITEM_VALUE: f64 = 1_000_000.0;
const MAX_RATE_VALUE: f64 = 100_000.0;

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct CustomPriceItemEntry {
    pub value: f64,
    pub unit: String, // "D" | "C" | "E"
    pub name_cn: String,
    pub name_en: String,
    pub category: String,
    pub custom: bool,
    pub updated_at: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct RealmCustomPrices {
    pub enabled: bool,
    pub de_rate: f64,
    pub dc_rate: f64,
    pub global_mult: f64,
    pub category_mults: HashMap<String, f64>,
    pub items: HashMap<String, CustomPriceItemEntry>,
    pub updated_at: i64,
}

impl Default for RealmCustomPrices {
    fn default() -> Self {
        Self {
            enabled: true,
            de_rate: 0.0,
            dc_rate: 0.0,
            global_mult: 1.0,
            category_mults: HashMap::new(),
            items: HashMap::new(),
            updated_at: 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResolvedItemPrice {
    pub divine: f64,
    pub chaos: f64,
    pub exalted: f64,
    /// "custom_item" | "custom_category" | "custom_rate" | "global_ref"
    pub source: String,
    pub is_custom: bool,
    pub suppressed: bool,
    pub is_zero_override: bool,
    pub d2e: f64,
    pub d2c: f64,
}

fn tc_to_sc_char(ch: char) -> char {
    match ch {
        '聖' => '圣', '寶' => '宝', '鏡' => '镜', '階' => '阶', '換' => '换',
        '獵' => '猎', '師' => '师', '靈' => '灵', '儀' => '仪', '預' => '预',
        '鑄' => '铸', '爐' => '炉', '銘' => '铭', '記' => '记', '鎖' => '锁',
        '髮' => '发', '辮' => '辫', '機' => '机', '會' => '会', '爾' => '尔',
        '剝' => '剥', '離' => '离', '無' => '无', '潰' => '溃', '稜' => '棱',
        '鐵' => '铁', '黃' => '黄', '恆' => '恒', '遺' => '遗', '跡' => '迹',
        '驚' => '惊', '險' => '险', '點' => '点', '幣' => '币', '藝' => '艺',
        '飾' => '饰', '鍊' => '链', '環' => '环', '鎧' => '铠', '護' => '护',
        '頭' => '头', '雙' => '双', '單' => '单', '傳' => '传', '異' => '异',
        '國' => '国', '級' => '级', '類' => '类', '種' => '种', '質' => '质',
        '驅' => '驱', '霧' => '雾', '譫' => '谵', '總' => '总', '領' => '领',
        '輻' => '辐', '淵' => '渊', '廟' => '庙',
        _ => ch,
    }
}

pub fn normalize_price_item_key(name: &str) -> String {
    static STRIP_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r#"[\s\(\)（）\[\]【】\{\}<>·•\.\-_'’"`~,，:：;/\\]+"#).unwrap());
    let sc: String = name.trim().chars().map(tc_to_sc_char).collect();
    STRIP_RE.replace_all(&sc.to_lowercase(), "").to_string()
}

pub fn parse_waystone_tier(name: &str) -> Option<u32> {
    // Match the entire key. Stripping arbitrary punctuation first would turn
    // "T1.5" into T15; a substring search would also price T150 and affixes.
    static TIER: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?ix)\A(?:
          (?:waystone|引路石|换界石|換界石)\s*[(（]?\s*(?:tier|t|第|[阶階][位级級])?\s*([0-9]{1,2})\s*[阶階]?\s*[)）]?
          |(?:tier|t|第)?\s*([0-9]{1,2})\s*[阶階]?\s*(?:waystone|引路石|换界石|換界石)
          |t\s*([0-9]{1,2})
        )\z"
    ).unwrap());
    let caps = TIER.captures(name.trim())?;
    let tier = caps.iter().skip(1).flatten().next()?.as_str().parse().ok()?;
    (1..=16).contains(&tier).then_some(tier)
}

/// Only whole, ordinary base names are interchangeable. A unique or a stat
/// mentioning a tablet must never supply the price of the shared base icon.
pub(crate) fn canonical_price_base(name: &str) -> Option<String> {
    if let Some(tier) = parse_waystone_tier(name) {
        return Some(format!("Waystone (Tier {tier})"));
    }
    let name = name.trim();
    if !name.ends_with("碑牌") && !name.ends_with("石板")
        && !name.get(name.len().saturating_sub(6)..).is_some_and(|s| s.eq_ignore_ascii_case("tablet"))
    {
        return None;
    }
    let compact: String = name.chars().filter(|c| !c.is_whitespace())
        .map(|c| tc_to_sc_char(c).to_ascii_lowercase()).collect();
    let stem = if let Some(en) = compact.strip_suffix("tablet") {
        en.strip_suffix("precursor").filter(|s| !s.is_empty()).unwrap_or(en)
    } else {
        let cn = compact.strip_suffix("碑牌").or_else(|| compact.strip_suffix("石板"))?;
        cn.strip_suffix("先驱").filter(|s| !s.is_empty()).unwrap_or(cn)
    };
    let kind = match stem {
        "breach" | "裂隙" | "裂痕" => "Breach",
        "ritual" | "祭祀" | "仪式" | "驱灵" | "驱灵仪式" => "Ritual",
        "delirium" | "迷雾" | "谵妄" | "惊悸" | "惊悸迷雾" => "Delirium",
        "expedition" | "探险" | "先祖" | "先祖秘藏" => "Expedition",
        "overseer" | "霸主" | "总督" | "首领" => "Overseer",
        "irradiated" | "precursor" | "辐照" | "能量辐照" | "先驱" | "通用" => "Irradiated",
        "abyss" | "abyssal" | "深渊" => "Abyss",
        "temple" | "vaaltemple" | "vaal" | "神庙" | "瓦尔神庙" | "瓦尔" => "Temple",
        _ => return None,
    };
    Some(format!("{kind} Tablet"))
}

// Legacy single-item overrides may have only a local-language key. Keep
// unique keys separate from canonical_price_base (which only accepts bases).
fn unique_tablet_name(name: &str) -> Option<String> {
    map_types::unique(name).map(|(en, _, _)| en.to_owned())
}

pub(crate) fn canonical_icon_key(name: &str) -> Option<String> {
    unique_tablet_name(name).or_else(|| canonical_price_base(name))
}

fn unique_category(category: &str) -> bool {
    category.contains("传奇") || category.contains("傳奇") || category.contains("暗金")
        || category.to_ascii_lowercase().contains("unique")
}

fn custom_price_base(key: &str, entry: &CustomPriceItemEntry) -> Option<String> {
    let names = [key, &entry.name_en, &entry.name_cn];
    if let Some(unique) = names.into_iter().find_map(unique_tablet_name) { return Some(unique); }
    if unique_category(&entry.category) {
        return None;
    }
    names.into_iter().find_map(canonical_price_base)
}

/// The editor and patch planner use name_en as their stable key. Preserve
/// alternate spellings for searching, but never alias two different tiers.
fn set_price_base(row: &mut Value, base: &str, custom_key: Option<&str>) {
    let original = row["name_en"].as_str().unwrap_or_default().to_owned();
    row["name_en"] = json!(base);
    if row["name_cn"].as_str().is_none_or(|s| s.trim().is_empty()
        || canonical_icon_key(s).is_some_and(|other| other != base)) {
        row["name_cn"] = json!(base);
    }
    let mut aliases = row["aliases"].as_array().cloned().unwrap_or_default();
    aliases.retain(|a| a.as_str().is_some_and(|s| canonical_icon_key(s).is_none_or(|b| b == base)));
    for alias in [original.as_str(), custom_key.unwrap_or_default()] {
        if !alias.is_empty() && alias != base && alias != row["name_cn"].as_str().unwrap_or_default()
            && canonical_icon_key(alias).is_some_and(|b| b == base)
            && !aliases.iter().any(|s| s.as_str() == Some(alias))
        {
            aliases.push(json!(alias));
        }
    }
    if !aliases.is_empty() || row["aliases"].is_array() {
        row["aliases"] = Value::Array(aliases);
    }
}

fn normalize_unit(raw: &str) -> &'static str {
    match raw.trim().to_uppercase().as_str() {
        "D" | "DIV" | "DIVINE" | "神圣" | "神聖" | "神圣石" | "神聖石" => "D",
        "C" | "CH" | "CHAOS" | "混沌" | "混沌石" => "C",
        _ => "E",
    }
}

static CORE_ALIAS_MAP: Lazy<HashMap<String, Vec<String>>> = Lazy::new(|| {
    let groups: &[&[&str]] = &[
        &["Divine Orb", "神圣石", "神聖石"],
        &["Chaos Orb", "混沌石"],
        &["Exalted Orb", "崇高石"],
        &["Mirror of Kalandra", "卡兰德的魔镜", "卡蘭德的魔鏡"],
        &["Hinekora's Lock", "辛格拉的发辫", "辛格拉的髮辮", "希涅科拉的发辫"],
        &["Orb of Annulment", "剥离石", "剝離石", "无效石"],
        &["Fracturing Orb", "破溃宝珠", "破裂宝珠", "破裂寶珠"],
        &["Perfect Jeweller's Orb", "完美工匠石"],
        &["Greater Jeweller's Orb", "高等工匠石", "高阶工匠石"],
        &["Vaal Orb", "瓦尔宝珠", "瓦爾寶珠", "瓦尔石"],
        &["Orb of Alchemy", "点金石", "點金石"],
        &["Regal Orb", "富豪石"],
        &["Gemcutter's Prism", "宝石匠的棱镜", "寶石匠的稜鏡"],
    ];
    let mut map = HashMap::new();
    for grp in groups {
        let norms: Vec<String> = grp.iter().map(|x| normalize_price_item_key(x)).collect();
        for nk in &norms {
            map.insert(nk.clone(), norms.clone());
        }
    }
    map
});

fn is_core_currency_key(nk: &str, canonical_en: &str) -> bool {
    let base_nk = normalize_price_item_key(canonical_en);
    if nk == base_nk {
        return true;
    }
    CORE_ALIAS_MAP
        .get(&base_nk)
        .map(|als| als.iter().any(|a| a == nk))
        .unwrap_or(false)
}

pub struct CustomItemsIndex<'a> {
    exact: HashMap<String, (&'a str, &'a CustomPriceItemEntry)>,
    lower: HashMap<String, (&'a str, &'a CustomPriceItemEntry)>,
    norm: HashMap<String, (&'a str, &'a CustomPriceItemEntry)>,
    bases: HashMap<String, (&'a str, &'a CustomPriceItemEntry)>,
}

impl<'a> CustomItemsIndex<'a> {
    pub fn build(items: &'a HashMap<String, CustomPriceItemEntry>) -> Self {
        let mut exact = HashMap::new();
        let mut lower = HashMap::new();
        let mut norm = HashMap::new();
        let mut bases = HashMap::new();

        // Legacy profiles can contain several spellings of the same base.
        // Prefer the newest edit, then an explicit hide, then a stable key.
        let mut entries: Vec<_> = items.iter().collect();
        entries.sort_unstable_by(|(ka, a), (kb, b)| b.updated_at.cmp(&a.updated_at)
            .then_with(|| (b.value <= 0.0).cmp(&(a.value <= 0.0)))
            .then_with(|| ka.cmp(kb)));
        for (k, entry) in entries {
            let pair = (k.as_str(), entry);
            if let Some(base) = custom_price_base(k, entry) {
                bases.entry(base).or_insert(pair);
                continue;
            }
            exact.entry(k.clone()).or_insert(pair);
            for cand in [k.as_str(), entry.name_en.as_str(), entry.name_cn.as_str()] {
                let c = cand.trim();
                if c.is_empty() {
                    continue;
                }
                lower.entry(c.to_lowercase()).or_insert(pair);
                let nk = normalize_price_item_key(c);
                if !nk.is_empty() {
                    norm.entry(nk.clone()).or_insert(pair);
                    if let Some(als) = CORE_ALIAS_MAP.get(&nk) {
                        for al in als {
                            norm.entry(al.clone()).or_insert(pair);
                        }
                    }
                }
            }
        }
        Self { exact, lower, norm, bases }
    }

    pub fn lookup(&self, names: &[&str]) -> Option<(&'a str, &'a CustomPriceItemEntry)> {
        if let Some(base) = names.iter().find_map(|s| unique_tablet_name(s))
            .or_else(|| names.iter().find_map(|s| canonical_price_base(s))) {
            return self.bases.get(&base).copied();
        }
        let clean: Vec<&str> = names.iter().map(|s| s.trim()).filter(|s| !s.is_empty()).collect();
        for &nm in &clean {
            if let Some(&hit) = self.exact.get(nm) {
                return Some(hit);
            }
        }
        for &nm in &clean {
            if let Some(&hit) = self.lower.get(&nm.to_lowercase()) {
                return Some(hit);
            }
        }
        for &nm in &clean {
            let nk = normalize_price_item_key(nm);
            if nk.is_empty() {
                continue;
            }
            if let Some(&hit) = self.norm.get(&nk) {
                return Some(hit);
            }
            if let Some(als) = CORE_ALIAS_MAP.get(&nk) {
                for al in als {
                    if let Some(&hit) = self.norm.get(al) {
                        return Some(hit);
                    }
                }
            }
        }
        None
    }
}

fn round_dp(v: f64, dp: i32) -> f64 {
    let f = 10_f64.powi(dp);
    (v * f).round() / f
}

fn entry_to_prices(entry: &CustomPriceItemEntry, d2e: f64, d2c: f64) -> (f64, f64, f64, bool) {
    let val = entry.value.clamp(0.0, MAX_ITEM_VALUE);
    if val <= 0.0 {
        return (0.0, 0.0, 0.0, true);
    }
    let d2e_s = d2e.max(1e-6);
    let d2c_s = d2c.max(1e-6);
    let (div_v, ch_v, ex_v) = match normalize_unit(&entry.unit) {
        "D" => (val, val * d2c_s, val * d2e_s),
        "C" => {
            let dv = val / d2c_s;
            (dv, val, dv * d2e_s)
        }
        _ => {
            let dv = val / d2e_s;
            (dv, dv * d2c_s, val)
        }
    };
    (round_dp(div_v, 4), round_dp(ch_v, 2), ex_v, false)
}

pub fn resolve_effective_custom_rates(
    intl_de: f64,
    intl_dc: f64,
    cp: &RealmCustomPrices,
    legacy_cn_de: f64,
) -> (f64, f64, bool) {
    if intl_de <= 0.0 || intl_dc <= 0.0 { return (0.0, 0.0, false); }
    let (base_de, base_dc) = (intl_de, intl_dc);

    if !cp.enabled {
        return (round_dp(base_de, 4), round_dp(base_dc, 4), false);
    }

    let idx = CustomItemsIndex::build(&cp.items);
    let div_hit = idx.lookup(&["Divine Orb", "神圣石"]);
    let chaos_hit = idx.lookup(&["Chaos Orb", "混沌石"]);

    // d2e priority: items["Divine Orb"](E) > de_rate > legacy_cn_de > intl_de
    let mut d2e = base_de;
    let mut custom_de = false;
    if let Some((_, de)) = div_hit {
        if normalize_unit(&de.unit) == "E" && de.value > 1.0 {
            d2e = de.value.min(MAX_RATE_VALUE);
            custom_de = true;
        }
    }
    if !custom_de && cp.de_rate > 1.0 {
        d2e = cp.de_rate.min(MAX_RATE_VALUE);
        custom_de = true;
    }
    if !custom_de && legacy_cn_de > 10.0 {
        d2e = legacy_cn_de.min(MAX_RATE_VALUE);
        custom_de = true;
    }

    // d2c priority: dc_rate > items["Chaos Orb"] derived > items["Divine Orb"](C) > intl_dc
    let mut d2c = base_dc;
    let mut custom_dc = false;
    if cp.dc_rate > 1.0 {
        d2c = cp.dc_rate.min(MAX_RATE_VALUE);
        custom_dc = true;
    } else if let Some((_, ch)) = chaos_hit {
        if ch.value > 0.0 {
            match normalize_unit(&ch.unit) {
                "E" => {
                    let derived = d2e / ch.value;
                    if derived > 0.01 {
                        d2c = derived.min(MAX_RATE_VALUE);
                        custom_dc = true;
                    }
                }
                "D" => {
                    let derived = 1.0 / ch.value;
                    if derived > 0.01 {
                        d2c = derived.min(MAX_RATE_VALUE);
                        custom_dc = true;
                    }
                }
                _ => {}
            }
        }
    }
    if !custom_dc {
        if let Some((_, de)) = div_hit {
            if normalize_unit(&de.unit) == "C" && de.value > 1.0 {
                d2c = de.value.min(MAX_RATE_VALUE);
                custom_dc = true;
            }
        }
    }

    (round_dp(d2e, 4), round_dp(d2c, 4), custom_de || custom_dc)
}

/// 4-Layer CN/Global Custom Pricing Resolution:
/// 1. `custom_item` (per-item fixed override; 0 = suppressed)
/// 2. `custom_category` (`category_mults[cat] * global_mult`)
/// 3. `custom_rate` (`de_rate` / `dc_rate` / `global_mult`)
/// 4. `global_ref` (live server reference price)
pub fn resolve_item_price_with_custom(
    item_en: &str,
    item_cn: &str,
    category: &str,
    raw_div: f64,
    raw_ex: f64,
    intl_de: f64,
    intl_dc: f64,
    cp: &RealmCustomPrices,
    legacy_cn_de: f64,
    legacy_cn_mult: f64,
) -> ResolvedItemPrice {
    let idx = CustomItemsIndex::build(&cp.items);
    let rates = resolve_effective_custom_rates(intl_de, intl_dc, cp, legacy_cn_de);
    resolve_indexed_price(item_en, item_cn, category, raw_div, raw_ex, intl_de, intl_dc,
        cp, idx.lookup(&[item_en, item_cn]).map(|(_, e)| e), rates, legacy_cn_mult)
}

fn resolve_indexed_price(
    item_en: &str, item_cn: &str, category: &str, raw_div: f64, raw_ex: f64,
    base_de: f64, base_dc: f64, cp: &RealmCustomPrices,
    custom: Option<&CustomPriceItemEntry>, rates: (f64, f64, bool), legacy_cn_mult: f64,
) -> ResolvedItemPrice {
    let rd = if raw_div > 0.0 {
        raw_div
    } else if raw_ex > 0.0 && base_de > 0.0 {
        raw_ex / base_de
    } else {
        0.0
    };

    if !cp.enabled {
        let eff_ex = if raw_ex > 0.0 { raw_ex } else { rd * base_de };
        return ResolvedItemPrice {
            divine: round_dp(rd, 4),
            chaos: round_dp(rd * base_dc, 2),
            exalted: eff_ex,
            source: "global_ref".to_string(),
            is_custom: false,
            suppressed: false,
            is_zero_override: false,
            d2e: round_dp(base_de, 4),
            d2c: round_dp(base_dc, 4),
        };
    }

    let (d2e, d2c, is_custom_rate) = rates;

    // Layer 1: Per-item fixed override
    if let Some(entry) = custom {
        let (dv, cv, ev, suppressed) = entry_to_prices(entry, d2e, d2c);
        return ResolvedItemPrice {
            divine: dv,
            chaos: cv,
            exalted: ev,
            source: "custom_item".to_string(),
            is_custom: true,
            suppressed,
            is_zero_override: suppressed,
            d2e,
            d2c,
        };
    }

    let mut g_mult = if cp.global_mult > 0.0 {
        cp.global_mult.clamp(MIN_MULT, MAX_MULT)
    } else {
        1.0
    };
    if (g_mult - 1.0).abs() <= 1e-6 && (legacy_cn_mult - 1.0).abs() > 1e-6 && legacy_cn_mult > 0.0 {
        g_mult = legacy_cn_mult.clamp(MIN_MULT, MAX_MULT);
    }

    let nk_en = normalize_price_item_key(item_en);
    let nk_cn = normalize_price_item_key(item_cn);
    let is_div = is_core_currency_key(&nk_en, "Divine Orb") || is_core_currency_key(&nk_cn, "Divine Orb");
    let is_ch = is_core_currency_key(&nk_en, "Chaos Orb") || is_core_currency_key(&nk_cn, "Chaos Orb");
    let is_ex = is_core_currency_key(&nk_en, "Exalted Orb") || is_core_currency_key(&nk_cn, "Exalted Orb");

    // Layer 2: Category multiplier
    if !category.trim().is_empty() && !(is_div || is_ch || is_ex) {
        let cat_nk = normalize_price_item_key(category);
        let cat_mult = cp.category_mults.get(category).copied().or_else(|| {
            cp.category_mults
                .iter()
                .filter(|(k, _)| k.eq_ignore_ascii_case(category) || normalize_price_item_key(k) == cat_nk)
                .min_by_key(|(k, _)| *k)
                .map(|(_, &v)| v)
        });
        if let Some(cm) = cat_mult {
            let cm_c = cm.clamp(MIN_MULT, MAX_MULT);
            if (cm_c - 1.0).abs() > 1e-6 {
                let eff_div = rd * cm_c * g_mult;
                return ResolvedItemPrice {
                    divine: round_dp(eff_div, 4),
                    chaos: round_dp(eff_div * d2c, 2),
                    exalted: eff_div * d2e,
                    source: "custom_category".to_string(),
                    is_custom: true,
                    suppressed: false,
                    is_zero_override: false,
                    d2e,
                    d2c,
                };
            }
        }
    }

    // Layer 3: Custom D:E / D:C rate or global multiplier
    if is_custom_rate || (g_mult - 1.0).abs() > 1e-6 {
        let (eff_div, eff_ch, eff_ex) = if is_div {
            (1.0, d2c, d2e)
        } else if is_ch {
            (1.0 / d2c.max(1e-6), 1.0, d2e / d2c.max(1e-6))
        } else if is_ex {
            (1.0 / d2e.max(1e-6), d2c / d2e.max(1e-6), 1.0)
        } else {
            let d = rd * g_mult;
            (d, d * d2c, d * d2e)
        };
        return ResolvedItemPrice {
            divine: round_dp(eff_div, 4),
            chaos: round_dp(eff_ch, 2),
            exalted: eff_ex,
            source: "custom_rate".to_string(),
            is_custom: true,
            suppressed: false,
            is_zero_override: false,
            d2e,
            d2c,
        };
    }

    // Layer 4: Live server reference
    let eff_ex = if raw_ex > 0.0 { raw_ex } else { rd * d2e };
    ResolvedItemPrice {
        divine: round_dp(rd, 4),
        chaos: round_dp(rd * d2c, 2),
        exalted: eff_ex,
        source: "global_ref".to_string(),
        is_custom: false,
        suppressed: false,
        is_zero_override: false,
        d2e,
        d2c,
    }
}

pub fn extract_realm_custom_prices(cfg_ppo: &Value, realm: &str) -> RealmCustomPrices {
    let slot = if realm.eq_ignore_ascii_case("cn") { "cn" } else { "global" };
    let default_en = slot == "cn";
    let mut cp = cfg_ppo
        .get("custom_prices")
        .and_then(|v| v.get(slot))
        .and_then(|v| serde_json::from_value::<RealmCustomPrices>(v.clone()).ok())
        .unwrap_or_else(|| RealmCustomPrices {
            enabled: default_en,
            ..Default::default()
        });
    if cp.global_mult <= 0.0 {
        cp.global_mult = 1.0;
    }
    cp
}

// ============================================================================
// 2. PoE2 1.0 Clipboard Item Parser (CN & EN) + 97 Pale Sovereign Affinities
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AffinityEntry {
    pub en: String,
    pub cn: String,
    pub tier: String,
    pub tag: String,
    pub steps: Vec<String>,
    pub stat_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct LocalItemStats {
    pub pdps: f64,
    pub edps: f64,
    pub cdps: f64,
    pub total_dps: f64,
    pub aps: f64,
    pub reload_time: f64,
    pub crit: f64,
    pub armour: i32,
    pub evasion: i32,
    pub energy_shield: i32,
    pub block: f64,
    pub spirit: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct WaystoneStats {
    pub iir: i32,
    pub packsize: i32,
    pub rare_monsters: i32,
    pub drop_chance: i32,
    pub magic_monsters: i32,
    pub revives: Option<i32>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParsedModLine {
    pub raw: String,
    pub clean: String,
    #[serde(default)]
    pub display_cn: String,
    /// "implicit" | "explicit" | "fractured" | "enchant" | "desecrated" | "rune" | "crafted" | "unknown"
    pub kind: String,
    /// Display only. Trade2 matching and grouping always use `kind`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_source: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub source_hint: Option<String>,
    pub affix: Option<String>, // "prefix" | "suffix"
    pub tier: Option<u32>,
    pub roll_val: Option<f64>,
    pub value_grade: String, // "S" | "A" | "B" | "C"
    pub stat_id: Option<String>,
    pub stat_text_cn: Option<String>,
    #[serde(default)]
    pub stat_inverted: bool,
    pub affinity: Option<AffinityEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InstantMarketEstimate {
    pub name_cn: String,
    pub name_en: String,
    pub unit_divine: f64,
    pub unit_chaos: f64,
    pub unit_exalted: f64,
    pub total_divine: f64,
    pub total_chaos: f64,
    pub total_exalted: f64,
    pub stack_size: u32,
    pub price_source: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ParsedClipboardItem {
    pub ok: bool,
    pub error: Option<String>,
    pub raw_cleaned: String,
    pub item_class: String,
    pub rarity: String, // "普通" | "魔法" | "稀有" | "传奇" | "通货" | "宝石"
    pub name: String,
    #[serde(default)]
    pub name_en: String,
    #[serde(default)]
    pub name_cn: String,
    pub base_type: String,
    #[serde(default)]
    pub base_type_en: String,
    #[serde(default)]
    pub base_type_cn: String,
    pub trade2_category: String,
    pub is_cn: bool,
    pub ilvl: u32,
    pub quality: u32,
    pub stack_size: u32,
    pub stack_max: u32,
    pub sockets: u32,
    pub corrupted: bool,
    pub unidentified: bool,
    pub gem_level: u32,
    pub area_level: u32,
    pub instant_price: Option<InstantMarketEstimate>,
    pub local_stats: LocalItemStats,
    pub waystone_tier: u32,
    pub waystone_stats: WaystoneStats,
    pub tablet_uses: u32,
    pub tablet_canonical_en: Option<String>,
    pub tablet_canonical_cn: Option<String>,
    pub implicits: Vec<ParsedModLine>,
    pub explicits: Vec<ParsedModLine>,
    pub fractured: Vec<ParsedModLine>,
    pub enchants: Vec<ParsedModLine>,
    pub affinities: Vec<AffinityEntry>,
}

static SHARED_OFFLINE_INDEX: Lazy<Arc<OfflineMarketIndex>> =
    Lazy::new(|| Arc::new(OfflineMarketIndex::load()));

pub fn shared_offline_index() -> Arc<OfflineMarketIndex> {
    SHARED_OFFLINE_INDEX.clone()
}

static AFFINITY_DB: Lazy<Vec<AffinityEntry>> = Lazy::new(|| {
    if let Some(p) = find_resource_file("affinity_data.json") {
        if let Ok(raw) = fs::read_to_string(p) {
            if let Ok(v) = serde_json::from_str::<Value>(&raw) {
                if let Some(arr) = v.get("entries").and_then(|e| e.as_array()) {
                    return arr
                        .iter()
                        .filter_map(|e| serde_json::from_value::<AffinityEntry>(e.clone()).ok())
                        .collect();
                }
            }
        }
    }
    Vec::new()
});

pub fn lookup_pale_sovereign_affinity(line: &str) -> Option<AffinityEntry> {
    let low = line.trim().to_lowercase();
    if low.is_empty() {
        return None;
    }
    for entry in AFFINITY_DB.iter() {
        let en_low = entry.en.to_lowercase();
        let cn_low = entry.cn.to_lowercase();
        if (!en_low.is_empty() && low.contains(&en_low))
            || (!cn_low.is_empty() && low.contains(&cn_low))
        {
            return Some(entry.clone());
        }
    }
    None
}

/// Strips patch price tags (`=1.0D`, `◆`, `[L1]`, `[3.5D]`, `【...】`, `(10E)`, CSD badges, `<markup>{...}`)
/// while strictly preserving `(Tier 15)`, `（15 阶）`, `(Level 20)`.
pub fn strip_all_patch_tags(text: &str) -> String {
    static INVISIBLE_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"[\u{0000}-\u{0008}\u{000b}\u{000c}\u{000e}-\u{001f}\u{007f}-\u{009f}\u{00ad}\u{200b}-\u{200f}\u{2028}-\u{202f}\u{2060}-\u{206f}\u{e000}-\u{f8ff}\u{fe00}-\u{fe0f}\u{feff}\u{fffc}]+").unwrap()
    });
    static MARKUP_UNWRAP_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"<[a-zA-Z0-9_:(),\-\s]+>(?:\{\{([^{}]*)\}\}|\{([^{}]*)\})").unwrap());
    static UNPAIRED_ANGLE_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"<[a-zA-Z][a-zA-Z0-9_:(),\-\s/\.]{0,60}>").unwrap());
    static LEAD_DECOR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^[◆★✦●▪▫•♦❖◈]+\s*").unwrap());
    static HDR_TP_PREF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^【[^】]{1,24}】\s*").unwrap());
    static HDR_BRACKET_PREF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^\[[^\[\]|]{1,40}\]\s*").unwrap());
    static HDR_EQUALS_SUFF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s*=[^=\[\]|]{1,40}$").unwrap());
    static HDR_BRACKET_SUFF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s*\[[^\[\]|]{1,40}\]$").unwrap());
    static HDR_TP_SUFF_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"(?i)(?:\s*[\(（]\s*<?\d+(?:\.\d+)?[DCE]\s*[\)）]|\s*【[^】]{1,24}】)$").unwrap());
    static CSD_BADGE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"\s*\[(?:(?:T[0-9]|☠|⚠|★|✦|顶|高|优|核心|自定|BD)[^\[\]|]{0,40}",
        r"|良(?:移速|[火冰电混全]抗))\]"
    )).unwrap());
    // Only literal prefixes emitted by the patch engine. Do not discard
    // arbitrary text up to a middle dot or a marker inside the actual stat.
    static CSD_PREFIX_RE: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"^\s*(?:(?:☠(?:免疫(?:物理|火焰|冰冷|闪电|混沌|暴击)|20%斩杀|怪必暴|石化警告|禁偷血|扣护盾|",
        r"开箱冰冻|冰霜新星|禁回复|禁偷取|反伤|减最大抗|防御归零|荣誉|致命)|",
        r"⚠(?:免疫诅咒|物理压制|鲜血绑定|试炼|增伤速|破BD)|",
        r"★(?:必炸·(?:日志|箱日志|通货|箱通货|双倍怪)|神器增产|高数量|高稀有|箱数量|箱稀有度|",
        r"必掉暗金|可重开|试炼|祭祀|探险|收益|悬赏|高价值|必开珠宝箱|深渊宝匣))·\s*)+"
    )).unwrap());
    // In trade text a bracketed keyword may be the last word of a stat.
    // Keep its visible label; only remove the known patch badges above.
    static MOD_KEYWORD_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\[([^\[\]|]{1,80})\]").unwrap());
    static CRAFT_TAG_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"(?i)^\s*(?:\[(?:工艺|工藝|crafted)\]|【(?:工艺|工藝|crafted)】)\s*").unwrap());
    static TABLET_LABEL_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\s+(?:T[0-2]·收益|约[魔稀]?<?\d+(?:\.\d+)?[DCE](?:~<?\d+(?:\.\d+)?[DCE])?\*?)\s*$").unwrap());
    static BRACKET_PIPE_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\[[^|\]]+\|([^\]]+)\]").unwrap());
    static SEP_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^[-–—─━]{4,}$").unwrap());
    static MULTI_SPACE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s{2,}").unwrap());

    let mut out_lines = Vec::new();
    let mut in_header = true;
    for ln in text.replace("\r\n", "\n").replace(['\r', '\u{2028}', '\u{2029}'], "\n").split('\n') {
        let mut s = INVISIBLE_RE.replace_all(ln, "").into_owned();
        if SEP_RE.is_match(s.trim()) {
            in_header = false;
            out_lines.push("--------".to_string());
            continue;
        }
        if in_header {
            s = poe2lab_engines::patch_engine::strip_price_tags_surgically(s.trim());
        }
        // Unwrap innermost styles first to retain nested text and numbers.
        for _ in 0..4 {
            if !MARKUP_UNWRAP_RE.is_match(&s) { break; }
            s = MARKUP_UNWRAP_RE.replace_all(&s, "${1}${2}").into_owned();
        }
        let mut s = UNPAIRED_ANGLE_RE.replace_all(&s, " ").to_string();

        if in_header && !s.contains(':') && !s.contains('：') {
            s = s.trim().to_string();
            for _ in 0..3 {
                let prev = s.clone();
                if s.contains('|') {
                    s = poe2lab_engines::patch_engine::strip_price_tags_surgically(&s);
                }
                s = LEAD_DECOR_RE.replace(&s, "").to_string();
                s = HDR_TP_PREF_RE.replace(&s, "").to_string();
                s = HDR_BRACKET_PREF_RE.replace(&s, "").to_string();
                s = HDR_EQUALS_SUFF_RE.replace(&s, "").to_string();
                s = HDR_BRACKET_SUFF_RE.replace(&s, "").to_string();
                s = HDR_TP_SUFF_RE.replace(&s, "").to_string();
                s = s.trim().to_string();
                if s == prev {
                    break;
                }
            }
        } else {
            s = CSD_BADGE_RE.replace_all(&s, " ").to_string();
            s = CRAFT_TAG_RE.replace(&s, "(crafted) ").into_owned();
            s = BRACKET_PIPE_RE.replace_all(&s, "$1").to_string();
            s = MOD_KEYWORD_RE.replace_all(&s, "$1").into_owned();
            s = CSD_PREFIX_RE.replace(&s, "").into_owned();
            s = TABLET_LABEL_RE.replace(&s, "").into_owned();
        }
        s = MULTI_SPACE_RE.replace_all(&s, " ").trim_end().to_string();
        out_lines.push(s);
    }
    out_lines.join("\n").trim().to_string()
}

#[cfg(test)]
mod clipboard_tests;

fn infer_trade2_category(item_class: &str, base_type: &str) -> String {
    let ic = item_class.trim().to_lowercase().replace('-', " ").replace(" handed ", " hand ");
    let exact: &[(&str, &str)] = &[
        ("bows", "weapon.bow"), ("弓", "weapon.bow"), ("弓类", "weapon.bow"), ("弓類", "weapon.bow"),
        ("crossbows", "weapon.crossbow"), ("战弩", "weapon.crossbow"), ("十字弓", "weapon.crossbow"), ("弩", "weapon.crossbow"),
        ("wands", "weapon.wand"), ("法杖", "weapon.wand"), ("魔杖", "weapon.wand"),
        ("staves", "weapon.staff"), ("staff", "weapon.staff"), ("长杖", "weapon.staff"),
        ("quarterstaves", "weapon.warstaff"), ("quarterstaff", "weapon.warstaff"), ("战杖", "weapon.warstaff"),
        ("细杖", "weapon.warstaff"), ("节杖", "weapon.warstaff"), ("长棍", "weapon.warstaff"),
        ("sceptres", "weapon.sceptre"), ("scepters", "weapon.sceptre"), ("权杖", "weapon.sceptre"), ("短杖", "weapon.sceptre"),
        ("spears", "weapon.spear"), ("战矛", "weapon.spear"), ("长锋", "weapon.spear"), ("长矛", "weapon.spear"),
        ("one hand maces", "weapon.onemace"), ("单手锤", "weapon.onemace"),
        ("two hand maces", "weapon.twomace"), ("双手锤", "weapon.twomace"),
        ("one hand swords", "weapon.onesword"), ("单手剑", "weapon.onesword"),
        ("two hand swords", "weapon.twosword"), ("双手剑", "weapon.twosword"),
        ("one hand axes", "weapon.oneaxe"), ("单手斧", "weapon.oneaxe"),
        ("two hand axes", "weapon.twoaxe"), ("双手斧", "weapon.twoaxe"),
        ("claws", "weapon.claw"), ("爪", "weapon.claw"),
        ("daggers", "weapon.dagger"), ("匕首", "weapon.dagger"),
        ("flails", "weapon.flail"), ("连枷", "weapon.flail"), ("链锤", "weapon.flail"),
        ("talismans", "weapon.talisman"), ("魔符", "weapon.talisman"),
        ("helmets", "armour.helmet"), ("头盔", "armour.helmet"), ("头部", "armour.helmet"),
        ("body armours", "armour.chest"), ("body armors", "armour.chest"), ("胸甲", "armour.chest"),
        ("胸铠", "armour.chest"), ("身体护甲", "armour.chest"), ("护甲", "armour.chest"),
        ("gloves", "armour.gloves"), ("手套", "armour.gloves"), ("护手", "armour.gloves"),
        ("boots", "armour.boots"), ("鞋子", "armour.boots"), ("靴子", "armour.boots"), ("靴", "armour.boots"), ("鞋", "armour.boots"),
        ("quivers", "armour.quiver"), ("箭袋", "armour.quiver"),
        ("shields", "armour.shield"), ("targes", "armour.shield"), ("盾牌", "armour.shield"), ("塔盾", "armour.shield"),
        ("纹章盾", "armour.shield"), ("圆盾", "armour.shield"), ("盾", "armour.shield"),
        ("foci", "armour.focus"), ("focus", "armour.focus"), ("法器", "armour.focus"), ("聚能器", "armour.focus"),
        ("bucklers", "armour.buckler"), ("轻盾", "armour.buckler"),
        ("amulets", "accessory.amulet"), ("项链", "accessory.amulet"), ("护身符", "accessory.amulet"),
        ("rings", "accessory.ring"), ("戒指", "accessory.ring"),
        ("belts", "accessory.belt"), ("腰带", "accessory.belt"),
        ("jewels", "jewel"), ("珠宝", "jewel"), ("珠寶", "jewel"),
        ("life flasks", "flask.life"), ("生命药剂", "flask.life"),
        ("mana flasks", "flask.mana"), ("魔力药剂", "flask.mana"),
        ("charms", "flask.charm"), ("咒符", "flask.charm"), ("护符", "flask.charm"),
        ("waystones", "map.waystone"), ("引路石", "map.waystone"), ("换界石", "map.waystone"), ("換界石", "map.waystone"), ("地图", "map.waystone"),
        ("tablet", "map.tablet"), ("tablets", "map.tablet"), ("碑牌", "map.tablet"), ("石板", "map.tablet"), ("先驱碑牌", "map.tablet"),
        ("expedition logbooks", "map.logbook"), ("探险日志", "map.logbook"), ("先祖秘藏日志", "map.logbook"),
        ("trial coins", "map.barya"), ("试炼币", "map.barya"), ("试炼硬币", "map.barya"), ("巨灵之币", "map.barya"),
        ("inscribed ultimatums", "map.ultimatum"), ("最后通牒雕刻", "map.ultimatum"),
        ("omens", "currency.omen"), ("预兆", "currency.omen"),
        ("stackable currency", "currency"), ("可堆叠通货", "currency"), ("通货", "currency"), ("currency", "currency"),
        ("skill gems", "gem.activegem"), ("技能宝石", "gem.activegem"),
        ("support gems", "gem.supportgem"), ("辅助宝石", "gem.supportgem"),
        ("spirit gems", "gem.metagem"), ("精魂宝石", "gem.metagem"), ("meta gems", "gem.metagem"),
        ("gems", "gem"), ("宝石", "gem"),
    ];
    let bt = base_type.trim().to_lowercase();
    let is_uncut = |s: &str| (s.starts_with("uncut ") && s.contains("gem"))
        || ((s.contains("未切割") || s.contains("未雕刻")) && s.contains("宝石"));
    if is_uncut(&ic) || is_uncut(&bt) {
        return "gem".into();
    }
    if matches!(ic.as_str(), "stackable currency" | "currency" | "") || ic.contains("通货") {
        if bt.starts_with("omen of ") || bt.ends_with("预兆") { return "currency.omen".into(); }
    }
    // Only match a complete English word (e.g. "Precursor Tablets").
    // Chinese compound classes and English singulars need separate handling.
    if let Some(&(_, category)) = exact.iter()
        .filter(|(k, _)| {
            if !k.is_ascii() { return ic == *k || ic.ends_with(k) || ic.strip_suffix('类') == Some(*k); }
            let matches = |key: &str| ic == key || ic.strip_suffix(key).is_some_and(|p| p.ends_with(' '));
            matches(k) || k.strip_suffix('s').is_some_and(matches)
        })
        .max_by_key(|(k, _)| k.len()) {
        return category.to_string();
    }
    let base_cat = categories::base_category(&bt, "");
    if !base_cat.is_empty() { return base_cat.to_string(); }
    if bt.contains("waystone") || bt.contains("引路石") || bt.contains("换界石") || bt.contains("換界石") {
        return "map.waystone".to_string();
    }
    if bt.contains("tablet") || bt.contains("碑牌") || bt.contains("石板") {
        return "map.tablet".to_string();
    }
    if bt.contains("crossbow") || bt.contains("战弩") || bt.contains("十字弓") {
        return "weapon.crossbow".to_string();
    }
    if bt.ends_with("bow") || bt.ends_with("弓") {
        return "weapon.bow".to_string();
    }
    if bt.contains("wand") || bt.contains("法杖") {
        return "weapon.wand".to_string();
    }
    if bt.contains("amulet") || bt.contains("项链") || bt.contains("护身符") {
        return "accessory.amulet".to_string();
    }
    if bt.ends_with(" ring") || bt.contains("戒指") {
        return "accessory.ring".to_string();
    }
    if bt.contains("belt") || bt.contains("腰带") {
        return "accessory.belt".to_string();
    }
    if bt.contains("boots") || bt.contains("靴") || bt.contains("鞋") {
        return "armour.boots".to_string();
    }
    if bt.contains("diamond") || bt.contains("宝钻") || bt.contains("jewel") || bt.contains("珠宝") {
        return "jewel".to_string();
    }
    String::new()
}

fn detect_canonical_tablet(name: &str, base: &str) -> Option<(&'static str, &'static str)> {
    // A rare name or magic suffix may mention a different mechanic. Require
    // an actual tablet base, and look at the separate base line first.
    static TABLET: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"(?i)\b(?:breach|ritual|delirium|expedition|overseer|irradiated|abyss(?:al)?|temple|vaal(?:\s+temple)?)\s+(?:precursor\s+)?tablet\b",
        r"|\bprecursor\s+tablet\b|(?:裂隙|裂痕|祭祀|仪式|驱灵|迷雾|谵妄|惊悸|探险|先祖秘藏|先祖|霸主|总督|首领|辐照|通用|深渊|神庙|瓦尔)\s*(?:先驱\s*)?(?:碑牌|石板)|先驱(?:碑牌|石板)"
    )).unwrap());
    let key = [base, name].into_iter().find_map(|text| {
        let text: String = text.chars().map(tc_to_sc_char).collect();
        TABLET.find(&text).and_then(|m| canonical_price_base(m.as_str()))
    })?;
    map_types::TABLETS.iter().copied().find(|(en, _, _)| *en == key)
        .map(|(en, _, display)| (en, display))
}

/// Strip magic prefixes/suffixes only for verified equipment bases. An
/// arbitrary "of ..." split would truncate gems, currency and unique names.
fn clipboard_equipment_base(
    idx: &OfflineMarketIndex, title: &str, category: &str,
) -> Option<String> {
    let lower = title.to_lowercase();
    let chinese = !title.is_ascii();
    idx.items.iter().filter_map(|item| {
        if item.u || !item.n.is_empty()
            || !matches!(item.g.as_str(), "weapon" | "armour" | "accessory" | "jewel" | "flask")
            || (!category.is_empty() && !category.starts_with(&item.g)) {
            return None;
        }
        let candidate = if chinese { &item.cn } else { &item.t };
        if candidate.chars().count() < 2 { return None; }
        let key = candidate.to_lowercase();
        let found = lower.match_indices(&key).any(|(at, _)| {
            chinese || (lower[..at].ends_with(' ') || at == 0)
                && (at + key.len() == lower.len() || lower[at + key.len()..].starts_with(' '))
        });
        if !found { return None; }
        let sub = categories::dictionary_category(item);
        (category.is_empty() || sub == item.g || sub == category).then_some(candidate)
    }).max_by_key(|s| s.len()).cloned()
}

fn grade_mod_line(clean: &str, tier: Option<u32>, kind: &str) -> String {
    let low = clean.to_lowercase();
    let mut score: i32 = 20;
    if low.contains("level of all")
        || low.contains("技能等级")
        || low.contains("技能的等级")
        || low.contains("技能宝石等级")
        || low.contains("所有技能")
        || low.contains("quantity of items found")
        || low.contains("物品数量")
        || low.contains("movement speed")
        || low.contains("移动速度")
        || low.contains("additional arrow")
        || low.contains("additional projectile")
        || low.contains("额外发射")
        || low.contains("spirit")
        || low.contains("精魂")
    {
        score += 65;
    } else if low.contains("critical")
        || low.contains("暴击")
        || low.contains("attack speed")
        || low.contains("攻击速度")
        || low.contains("cast speed")
        || low.contains("施法速度")
        || low.contains("maximum life")
        || low.contains("最大生命")
        || low.contains("生命上限")
        || low.contains("all elemental resistances")
        || low.contains("所有元素抗性")
        || low.contains("chaos resistance")
        || low.contains("混沌抗性")
        || low.contains("rarity of items")
        || low.contains("物品稀有度")
    {
        score += 40;
    }
    if let Some(t) = tier {
        score += match t {
            1 => 35,
            2 => 25,
            3 => 15,
            _ => 0,
        };
    }
    if kind == "fractured" {
        score += 25;
    }
    if score >= 85 {
        "S".to_string()
    } else if score >= 58 {
        "A".to_string()
    } else if score >= 34 {
        "B".to_string()
    } else {
        "C".to_string()
    }
}

fn clipboard_mod_kind(label: &str) -> Option<&'static str> {
    for (kind, tags) in [
        ("implicit", &["implicit", "基底", "固定", "固有"][..]),
        ("enchant", &["enchant", "附魔"][..]),
        ("rune", &["rune", "augment modifier", "augmented", "符文", "增幅"][..]),
        ("fractured", &["fractured", "破裂", "破碎", "分裂"][..]),
        ("desecrated", &["desecrated", "亵渎", "褻瀆", "渎灵", "瀆靈"][..]),
        ("crafted", &["crafted", "工艺", "工藝"][..]),
    ] {
        if tags.iter().any(|tag| label.contains(tag)) { return Some(kind); }
    }
    None
}

fn clipboard_mod_tier(header: &str) -> Option<u32> {
    // Read the native tier field, not a quoted name, a tag after the dash,
    // or the separate Level in "(阶级: 2, 等级: 78)".
    static TIER: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?:^|[\s(（{｛,，])(?:tier|等阶|阶[层層级位]|位阶)\s*[:：]?\s*([1-9][0-9]*)\s*(?:[,，)）}｝]|$)"
    ).unwrap());
    let fields = header.split('—').next()?.rsplit(['"', '”', '」', '』']).next()?;
    TIER.captures(fields)?[1].parse().ok()
}

fn clipboard_number(text: &str) -> Option<f64> {
    static NUMBER: Lazy<Regex> = Lazy::new(|| Regex::new(r"[+-]?[0-9]+(?:\.[0-9]+)?").unwrap());
    NUMBER.find(text)?.as_str().parse::<f64>().ok().filter(|v| v.is_finite())
}

static DAMAGE_RANGE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)([+-]?[0-9]+(?:\.[0-9]+)?)\s*(?:[-–—~至到]|to)\s*([+-]?[0-9]+(?:\.[0-9]+)?)").unwrap()
});

fn range_average(c: &regex::Captures<'_>) -> Option<f64> {
    let a = clipboard_number(&c[1])?;
    let b = clipboard_number(&c[2])?;
    Some(a * 0.5 + b * 0.5)
}

fn clipboard_roll(text: &str) -> Option<f64> {
    if let Some(c) = DAMAGE_RANGE.captures(text) {
        // Don't average unrelated numbers, e.g. "10% chance to deal 1-4 ...".
        if clipboard_number(&text[..c.get(0)?.start()]).is_none() {
            return Some(round_dp(range_average(&c)?, 2));
        }
    }
    clipboard_number(text)
}

pub fn parse_item_clipboard(raw_text: &str) -> ParsedClipboardItem {
    let cleaned = strip_all_patch_tags(raw_text);
    if cleaned.is_empty() {
        return ParsedClipboardItem {
            ok: false,
            error: Some("剪贴板为空，请将鼠标悬停在游戏装备上按 Ctrl+D".to_string()),
            ..Default::default()
        };
    }

    let blocks: Vec<Vec<String>> = cleaned
        .split("\n--------\n")
        .map(|blk| {
            blk.lines()
                .map(|l| l.trim().to_string())
                .filter(|l| !l.is_empty())
                .collect::<Vec<_>>()
        })
        .filter(|b| !b.is_empty())
        .collect();

    if blocks.is_empty() {
        return ParsedClipboardItem {
            ok: false,
            error: Some("未识别到有效的装备区块".to_string()),
            ..Default::default()
        };
    }

    let mut out = ParsedClipboardItem {
        ok: true,
        raw_cleaned: cleaned.clone(),
        stack_size: 1,
        stack_max: 1,
        is_cn: cleaned.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)),
        ..Default::default()
    };

    // Parse header block
    let mut name_lines: Vec<String> = Vec::new();
    let mut rarity_raw = String::new();
    for ln in &blocks[0] {
        if let Some((key, value)) = ln.split_once([':', '：']) {
            let key = key.split_whitespace().collect::<String>().to_ascii_lowercase();
            match key.as_str() {
                "itemclass" | "物品类别" | "物品類別" | "物品分类" | "物品分類"
                | "物品种类" | "物品種類" | "物品类型" | "物品類型" => {
                    out.item_class = value.trim().to_string();
                    continue;
                }
                "rarity" | "稀有度" => {
                    rarity_raw = value.trim().to_string();
                    continue;
                }
                _ => {}
            }
        }
        // Ignore chat text before the first item header.
        if !out.item_class.is_empty() || !rarity_raw.is_empty() {
            name_lines.push(ln.clone());
        }
    }

    out.rarity = match rarity_raw.to_lowercase().as_str() {
        "normal" | "普通" => "普通",
        "magic" | "魔法" => "魔法",
        "rare" | "稀有" => "稀有",
        "unique" | "unique (foil)" | "传奇" | "傳奇" | "暗金" => "传奇",
        "currency" | "通货" | "通貨" => "通货",
        "gem" | "宝石" | "寶石" => "宝石",
        _ => "",
    }
    .to_string();

    out.name = name_lines.first().cloned().unwrap_or_default();
    out.base_type = name_lines
        .get(1)
        .cloned()
        .unwrap_or_else(|| out.name.clone());
    if out.name.is_empty() || (out.item_class.is_empty() && rarity_raw.is_empty()) {
        out.ok = false;
        out.error = Some("请复制包含物品类别、稀有度和名称的物品文本".into());
        return out;
    }
    let idx = shared_offline_index();
    let simplify = |text: &str| text.chars().map(|c| idx.t2s_map.get(&c).copied().unwrap_or_else(|| tc_to_sc_char(c))).collect::<String>();
    let class = simplify(&out.item_class);
    let mut base = simplify(&out.base_type);
    out.trade2_category = infer_trade2_category(&class, &base);
    if matches!(out.rarity.as_str(), "魔法" | "普通") && name_lines.len() == 1
        && !out.trade2_category.starts_with("map.") {
        if let Some(found) = clipboard_equipment_base(&idx, &base, &out.trade2_category) {
            if out.trade2_category.is_empty() {
                out.trade2_category = infer_trade2_category("", &idx.translate_item_to_en(&found));
            }
            base = found.clone();
            out.base_type = found;
        }
    }
    if out.rarity == "宝石" && !out.trade2_category.starts_with("gem") {
        out.trade2_category = "gem".into();
    } else if out.rarity == "通货" && out.item_class.is_empty()
        && !matches!(out.trade2_category.as_str(), "gem" | "currency.omen") {
        out.trade2_category = "currency".into();
    }
    if out.trade2_category.is_empty() {
        let en = idx.translate_item_to_en(&base);
        out.trade2_category = match out.rarity.as_str() {
            "宝石" => "gem".into(),
            "通货" => "currency".into(),
            _ => idx.items.iter().find(|it| it.t.eq_ignore_ascii_case(&en))
                .map(|it| categories::dictionary_category(it).to_string())
                .unwrap_or_else(|| infer_trade2_category("", &en)),
        };
    }
    // An empty category means "all" only for a manual market search.
    let profile = categories::Profile::new(if out.trade2_category.is_empty() { "unknown" } else { &out.trade2_category });
    let is_gem = out.trade2_category.starts_with("gem");

    // Header tier/tablet inference
    if out.trade2_category == "map.waystone" {
        // Magic items can have prefixes and suffixes. Only the clipboard
        // parser may look inside a decorated name, never the price index.
        static MAGIC_WAYSTONE: Lazy<Regex> = Lazy::new(|| {
            Regex::new(r"(?i)(?:waystone|引路石|换界石|換界石)\s*[(（][^()（）]+[)）]").unwrap()
        });
        out.waystone_tier = parse_waystone_tier(&out.base_type)
            .or_else(|| parse_waystone_tier(&out.name))
            .or_else(|| MAGIC_WAYSTONE.find(&out.base_type).and_then(|m| parse_waystone_tier(m.as_str())))
            .unwrap_or(0);
    }
    if out.trade2_category == "map.tablet" {
        if let Some((en, cn)) = detect_canonical_tablet(&out.name, &out.base_type) {
            out.tablet_canonical_en = Some(en.to_string());
            out.tablet_canonical_cn = Some(cn.to_string());
        }
    }

    // Advanced copy embeds roll bounds immediately after each actual number.
    // A standalone parenthesized value is not a roll annotation.
    static ROLL_RANGE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?i)([0-9]%?)\s*[(（]\s*[+-]?[0-9]+(?:\.[0-9]+)?%?\s*(?:[-–—~至到]|to)\s*[+-]?[0-9]+(?:\.[0-9]+)?%?\s*[)）]"
    ).unwrap());
    static GROUPED_NUMBER: Lazy<Regex> = Lazy::new(|| Regex::new(r"[0-9]{1,3}(?:,[0-9]{3})+").unwrap());
    static GEM_LEVEL: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?i)[(（]\s*(?:(?:level|等级|等級)\s*([0-9]+)|([0-9]+)\s*[级級])\s*[)）]"
    ).unwrap());
    static REQUIREMENTS: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?i)^(?:requirements?|requires|需求|需要|装备需求|使用需求)(?:\s*[:：]|\s+|$)"
    ).unwrap());
    static TABLET_USES: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"(?i)^(?:(?:uses? remaining|剩余使用次数|剩余次数)\s*[:：]?\s*[0-9]+",
        r"|[0-9]+\s*(?:uses? remaining|maps? in range)|(?:使用)?剩余\s*[0-9]+\s*次(?:使用)?(?:[（(]石板[）)])?)$"
    )).unwrap());
    static CORRUPTED_HEADER: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"^[{｛]\s*(?:corrupted\s+(?:implicit|enchant(?:ment)?)\b",
        r"|已?(?:腐化|[污汙]染)\s*的?\s*(?:附魔|固定|基底|固有))"
    )).unwrap());
    static TAG: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"(?i)[(（]\s*(implicit|fractured|enchant(?:ment)?|desecrated|rune|crafted|augmented|",
        r"基底|固定|固有|破裂|破碎|分裂的?|附魔|亵渎|褻瀆|渎灵|瀆靈|符文|工艺的?|工藝的?|增幅器?)\s*[)）]"
    )).unwrap());
    static META: Lazy<Regex> = Lazy::new(|| Regex::new(concat!(
        r"(?i)^(?:right[ -]click|shift[ -]click|place (?:into|in)|can be used|socket into|insert into|travel to|",
        r"requires?\s|consumes? [0-9]+ of |currently has |recovers? [0-9]+ .* over |lasts [0-9]+ |",
        r"右键|点击右键|按住|放入|放置于|可以在|可于|插入|镶嵌至|需要\s*(?:等级|力量|敏捷|智慧)|",
        r"(?:mirrored|fractured item|synthesised item|sanctified|split|unmodifiable|desecrated|",
        r"已镜像|已复制|已分裂|已破裂|已圣化|已亵渎|不可更动|已合成|已污染)$)"
    )).unwrap());
    static SKILL: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"(?i)^(?:grants? skills?|赋予技能|给予技能|获得技能|技能说明|skill description)\s*[:：]"
    ).unwrap());
    // These are part of an official stat, not a property heading. In
    // particular "Bonded: ..." is a rune even without a trailing marker.
    static STAT_PREFIX: Lazy<Regex> = Lazy::new(|| Regex::new(
        r"^(?:(bonded|羁绊|命定)|(?:left|right) ring slot|[左右]戒指栏位|alternating every [0-9]+ seconds|每\s*[0-9]+\s*秒交替(?:一次)?)\s*[:：]"
    ).unwrap());

    let mut phys_avg = 0.0_f64;
    let mut ele_avg = 0.0_f64;
    let mut chaos_avg = 0.0_f64;
    let is_waystone = out.trade2_category == "map.waystone";
    let is_tablet = out.trade2_category == "map.tablet";
    let is_unique = out.rarity == "传奇";
    if is_gem {
        out.gem_level = GEM_LEVEL.captures(&out.base_type)
            .and_then(|c| c.get(1).or_else(|| c.get(2))?.as_str().parse().ok()).unwrap_or_default();
    }
    for blk in &blocks[1..] {
        let mut cur_affix: Option<String> = None;
        let mut cur_tier: Option<u32> = None;
        let mut cur_kind = None;
        let mut group_source = None;
        let mut cur_header: Option<String> = None;
        let mut pending_display_source = None;
        let mut requirements = false;
        let mut skill_text = false;
        let mut consumed = 0;
        for (line_no, ln) in blk.iter().enumerate() {
            if line_no < consumed { continue; }
            let numeric = ln.replace(['−', '－'], "-").replace('＋', "+").replace('％', "%");
            let ungrouped = GROUPED_NUMBER.replace_all(&numeric, |c: &regex::Captures| c[0].replace(',', ""));
            let no_rng = ROLL_RANGE_RE.replace_all(&ungrouped, "${1}");
            let no_rng = no_rng.trim();
            let low = simplify(no_rng).to_ascii_lowercase();
            if low.starts_with(['{', '｛']) && low.ends_with(['}', '｝']) {
                // Every advanced header starts a fresh group, even without a tier.
                let desc = low.split(['"', '“', '「', '『', '—']).next().unwrap_or_default();
                group_source = clipboard_mod_kind(desc);
                cur_kind = Some(group_source.unwrap_or("explicit"));
                pending_display_source = CORRUPTED_HEADER.is_match(desc).then(|| "corrupted".to_owned());
                cur_header = Some(low.clone());
                cur_affix = if desc.contains("prefix") || desc.contains("前缀") || desc.contains("前綴") {
                    Some("prefix".into())
                } else if desc.contains("suffix") || desc.contains("后缀") || desc.contains("後綴") {
                    Some("suffix".into())
                } else { None };
                cur_tier = clipboard_mod_tier(&low);
                requirements = false;
                skill_text = false;
                continue;
            }
            if REQUIREMENTS.is_match(&low) { requirements = true; continue; }
            let skill = SKILL.is_match(&low);
            if skill && cur_kind.is_none() { skill_text = true; continue; }
            match low.as_str() {
                "corrupted" | "已腐化" | "已污染" | "已汙染" => { out.corrupted = true; continue; }
                "unidentified" | "未鉴定" | "未鑑定" => { out.unidentified = true; continue; }
                _ => {}
            }
            if TABLET_USES.is_match(&low) {
                if is_tablet { out.tablet_uses = clipboard_number(&low).unwrap_or_default() as u32; }
                continue;
            }
            let prefix = STAT_PREFIX.captures(&low);
            if let Some((key, val)) = low.split_once([':', '：']).filter(|_| prefix.is_none() && !skill) {
                let val = val.trim();
                let num = || clipboard_number(val).unwrap_or_default();
                let dmg = || DAMAGE_RANGE.captures_iter(val).filter_map(|c| range_average(&c)).sum::<f64>();
                let key = key.trim();
                // Reject out-of-category metadata as well as its values. A shield's
                // granted skill, for example, is not the weapon's local damage.
                match key {
                    "item level" | "物品等级" => out.ilvl = num() as u32,
                    "quality" | "品质" if profile.allows("quality") => out.quality = num() as u32,
                    _ if (key.starts_with("quality (") || key.starts_with("品质（") || key.starts_with("品质("))
                        && profile.allows("quality") => out.quality = num() as u32,
                    "gem level" | "skill level" | "level" | "skill gem level" | "spirit gem level" | "support gem level"
                    | "宝石等级" | "技能等级" | "等级" | "技能宝石等级" | "精魂宝石等级" | "辅助宝石等级"
                        if is_gem && !requirements && !skill_text => out.gem_level = num() as u32,
                    "stack size" | "堆叠数量" | "堆叠数" if profile.allows("stack_size") || out.rarity == "通货" => {
                        out.stack_size = (num() as u32).max(1);
                        if let Some((_, max)) = val.split_once(['/', '／']) {
                            out.stack_max = max.trim().parse::<u32>().unwrap_or(1).max(1);
                        }
                    }
                    "sockets" | "support gem sockets" | "support sockets" | "rune sockets" | "插槽" | "辅助插槽"
                    | "辅助宝石插槽" | "符文插槽" if profile.allows("gem_sockets") || profile.allows("rune_sockets") => {
                        let count = val.split(['(', '（']).next().unwrap_or("").trim();
                        out.sockets = count.parse().unwrap_or_else(|_| count.split(|c: char| c.is_whitespace() || c == '-')
                            .filter(|s| !s.is_empty()).count() as u32);
                    }
                    "waystone tier" | "map tier" | "引路石阶数" | "引路石阶级" | "地图阶级" | "换界石阶级" if is_waystone => {
                        let tier = num() as u32;
                        if (1..=16).contains(&tier) { out.waystone_tier = tier; }
                    }
                    "item rarity" | "物品稀有度" if is_waystone => out.waystone_stats.iir = num() as i32,
                    "monster pack size" | "pack size" | "怪物群规模" | "怪物群落规模" | "怪物群大小" if is_waystone => out.waystone_stats.packsize = num() as i32,
                    "monster rarity" | "rare monsters" | "怪物稀有度" | "稀有怪物" if is_waystone => out.waystone_stats.rare_monsters = num() as i32,
                    "waystone drop chance" | "引路石掉落几率" | "引路石掉落率" | "换界石掉落几率" | "换界石掉落率"
                    | "引路石掉落机率" | "换界石掉落机率" if is_waystone => out.waystone_stats.drop_chance = num() as i32,
                    "monster effectiveness" | "magic monsters" | "怪物效能" | "魔法怪物" if is_waystone => out.waystone_stats.magic_monsters = num() as i32,
                    "revives available" | "available revives" | "revives" | "复活次数" | "可用复活次数" if is_waystone => out.waystone_stats.revives = clipboard_number(val).map(|v| v as i32),
                    "area level" | "monster level" | "区域等级" | "怪物等级" if profile.allows("area_level") || is_waystone => out.area_level = num() as u32,
                    _ if skill_text || requirements => {}
                    "physical damage" | "物理伤害" if profile.allows("dps") => phys_avg += dmg(),
                    "elemental damage" | "fire damage" | "cold damage" | "lightning damage" | "元素伤害" | "火焰伤害"
                    | "冰霜伤害" | "冰冷伤害" | "闪电伤害" if profile.allows("dps") => ele_avg += dmg(),
                    "chaos damage" | "混沌伤害" if profile.allows("dps") => chaos_avg += dmg(),
                    "attacks per second" | "每秒攻击次数" | "攻击速度" if profile.allows("aps") => out.local_stats.aps = num(),
                    "critical hit chance" | "critical strike chance" | "暴击率" | "暴击几率" | "暴击机率" | "基础暴击率" if profile.allows("crit") => out.local_stats.crit = num(),
                    "reload time" | "装填时间" if profile.allows("reload_time") => out.local_stats.reload_time = num(),
                    "armour" | "armor" | "护甲" if profile.allows("defence") => out.local_stats.armour = num() as i32,
                    "evasion rating" | "evasion" | "闪避值" | "闪避" if profile.allows("defence") => out.local_stats.evasion = num() as i32,
                    "energy shield" | "能量护盾" if profile.allows("defence") => out.local_stats.energy_shield = num() as i32,
                    "block chance" | "chance to block" | "格挡几率" | "格挡机率" if profile.allows("block") => out.local_stats.block = num(),
                    "spirit" | "精魂" if profile.allows("spirit") => out.local_stats.spirit = num() as i32,
                    _ => {}
                }
                continue;
            }
            if !profile.allows("mods") || requirements || skill_text || out.rarity == "通货"
                || META.is_match(&low) || low.is_empty() || low == class.to_ascii_lowercase()
                || no_rng.starts_with(['"', '“', '「', '『']) || no_rng.ends_with(['"', '”', '」', '』']) {
                continue;
            }
            let inline = TAG.captures_iter(no_rng).find_map(|c| clipboard_mod_kind(&c[1].to_lowercase()))
                .or_else(|| prefix.as_ref().and_then(|c| c.get(1)).map(|_| "rune"));
            let kind = inline.or(cur_kind).unwrap_or("explicit");
            let mut clean_mod = TAG.replace_all(no_rng, "").trim().to_string();
            if clean_mod.is_empty() { continue; }
            // A plain Prefix/Suffix header can be qualified by the first line
            // (e.g. fractured). A change of source ends the whole group.
            if cur_header.is_some() && *group_source.get_or_insert(kind) != kind {
                cur_header = None;
                cur_affix = None;
                cur_tier = None;
                cur_kind = None;
            }
            // Only the next complete stat belongs to this display annotation.
            // An inline source override or an incompatible stat consumes it too.
            let display_source = pending_display_source.take().filter(|_| cur_kind == Some(kind));
            consumed = line_no + 1 + idx.join_stat_lines(
                &mut clean_mod, &blk[line_no + 1..], kind, &out.trade2_category, is_unique,
            );
            let mut roll_val = clipboard_roll(&clean_mod);
            let affinity = if out.trade2_category == "jewel" && kind == "explicit" {
                lookup_pale_sovereign_affinity(&clean_mod)
            } else { None };
            let (stat_id, stat_text_cn, stat_inverted) = if let Some(ref aff) = affinity {
                (Some(aff.stat_id.clone()), Some(format!("获得 {}", aff.cn)), false)
            } else if let Some((sid, cn_tpl, inv)) =
                idx.match_item_stat(&clean_mod, kind, &out.trade2_category, is_unique)
            {
                roll_val = idx.stat_roll(&clean_mod, &sid);
                if inv {
                    if let Some(rv) = roll_val {
                        roll_val = Some(-rv.abs());
                    }
                }
                (Some(sid), cn_tpl, inv)
            } else {
                (None, None, false)
            };

            if stat_id.is_none() {
                if idx.incompatible_mod(&clean_mod, kind, &out.trade2_category, is_unique) {
                    continue;
                }
                // Preserve unknown rolls and advanced lines for review, not
                // bare base-class labels, skill tags, help or flavor prose.
                if cur_kind.is_none() && inline.is_none() && roll_val.is_none()
                    && ((!out.trade2_category.is_empty() && infer_trade2_category(&low, "") == out.trade2_category)
                        || low.contains([',', '、', '，'])
                        || low.ends_with(['.', '。', '!', '！', '?', '？'])
                        || low.starts_with(['(', '（', '—'])) {
                    continue;
                }
            }
            if let Some(ref aff) = affinity {
                if !out.affinities.iter().any(|x| x.stat_id == aff.stat_id) {
                    out.affinities.push(aff.clone());
                }
            }

            let display_cn = if stat_inverted || clean_mod.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                clean_mod.clone()
            } else if let Some(ref tpl) = stat_text_cn {
                let values = stat_id.as_deref().and_then(|id| idx.variable_text(&clean_mod, id));
                idx.render_stat_template_cn(tpl, values.as_deref().unwrap_or(&clean_mod))
            } else {
                clean_mod.clone()
            };

            let random = !is_unique && matches!(kind, "explicit" | "fractured" | "desecrated" | "crafted");
            let inferred_affix = if random {
                cur_affix.clone()
                    .or_else(|| stat_id.as_deref().and_then(|sid| categories::affix_side(&out.trade2_category, sid)))
                    .or_else(|| infer_affix_type(&display_cn, &clean_mod, &out.trade2_category))
            } else { None };
            let tier = if random { cur_tier } else { None };

            let mut parsed_mod = ParsedModLine {
                raw: ln.clone(),
                clean: clean_mod.clone(),
                display_cn,
                kind: kind.to_string(),
                display_source,
                source_hint: None,
                affix: inferred_affix,
                tier,
                roll_val,
                value_grade: grade_mod_line(&clean_mod, tier, kind),
                stat_id,
                stat_text_cn,
                stat_inverted,
                affinity,
            };
            if random {
                if let Some(stat) = parsed_mod.stat_id.as_ref().and_then(|id| idx.stats_by_id.get(id)) {
                    affix_evidence::enrich(&mut parsed_mod, stat, &out.trade2_category, cur_header.as_deref(), inline.is_some());
                    parsed_mod.value_grade = grade_mod_line(&clean_mod, parsed_mod.tier, &parsed_mod.kind);
                }
            }

            match kind {
                "implicit" => out.implicits.push(parsed_mod),
                "fractured" => {
                    out.fractured.push(parsed_mod.clone());
                    out.explicits.push(parsed_mod);
                }
                "enchant" => out.enchants.push(parsed_mod),
                _ => out.explicits.push(parsed_mod),
            }
        }
    }

    // Sort explicits cleanly: fractured -> prefix (T1..T9) -> suffix (T1..T9) -> other -> desecrated
    out.explicits.sort_by_key(|m| {
        let k_ord = match m.kind.as_str() {
            "fractured" => 0u8,
            "explicit" => match m.affix.as_deref() {
                Some("prefix") => 1,
                Some("suffix") => 2,
                _ => 3,
            },
            "desecrated" => 4,
            "rune" => 5,
            _ => 6,
        };
        let t_ord = m.tier.unwrap_or(99);
        (k_ord, t_ord)
    });

    // Resolve bidirectional CN <-> EN item & base names for dual-realm Trade2 search!
    if out.trade2_category == "map.tablet" {
        if let (Some(ref en), Some(ref cn)) = (&out.tablet_canonical_en, &out.tablet_canonical_cn) {
            out.base_type_en = en.clone();
            out.base_type_cn = cn.clone();
        }
    }
    if out.base_type_en.is_empty() {
        out.base_type_en = idx.translate_item_to_en(&out.base_type);
    }
    if out.base_type_cn.is_empty() {
        out.base_type_cn = idx.translate_item_to_cn(&out.base_type);
    }
    if is_unique || out.rarity == "通货" || out.rarity == "宝石" || out.name == out.base_type {
        out.name_en = idx.translate_item_to_en(&out.name);
        out.name_cn = idx.translate_item_to_cn(&out.name);
    } else {
        out.name_en = out.name.clone();
        out.name_cn = out.name.clone();
    }

    // Finalize DPS calculation
    let eff_aps = if out.local_stats.aps > 0.0 {
        out.local_stats.aps
    } else if out.local_stats.reload_time > 0.0 {
        1.0 / out.local_stats.reload_time.max(0.35)
    } else {
        0.0
    };
    if eff_aps > 0.0 {
        out.local_stats.pdps = round_dp(phys_avg * eff_aps, 1);
        out.local_stats.edps = round_dp(ele_avg * eff_aps, 1);
        out.local_stats.cdps = round_dp(chaos_avg * eff_aps, 1);
        out.local_stats.total_dps =
            round_dp(out.local_stats.pdps + out.local_stats.edps + out.local_stats.cdps, 1);
    }

    out
}

fn infer_affix_type(zh: &str, raw: &str, trade2_category: &str) -> Option<String> {
    let blob = format!("{zh} {raw}").to_lowercase();
    let cat = trade2_category.to_lowercase();
    // Equipment heuristics don't describe map, jewel or flask affix pools.
    // Leave these unclassified unless the clipboard or stat catalog says so.
    if !cat.is_empty() && !cat.starts_with("armour.") && !cat.starts_with("weapon.")
        && !cat.starts_with("accessory.") {
        return None;
    }
    // Specific skill-level and regeneration lines must win over generic
    // words such as "Spirit", "maximum life", "intelligence" or "damage".
    if ["技能等级", "技能的等级", "技能宝石等级", "level of all", "levels of all"].iter().any(|k| blob.contains(k)) {
        if (blob.contains("法术") || blob.contains("spell"))
            && matches!(cat.as_str(), "weapon.wand" | "weapon.staff" | "armour.focus") {
            return Some("prefix".into());
        }
        return (cat.starts_with("weapon.") || matches!(cat.as_str(), "armour.gloves" | "armour.focus" | "armour.quiver" | "accessory.amulet"))
            .then(|| "suffix".into());
    }
    if ["每秒回复", "每秒恢复", "regeneration", "regenerate", "on kill", "击杀"].iter().any(|k| blob.contains(k)) {
        return Some("suffix".into());
    }
    if [
        "附加", "adds ", "物理伤害提高", "increased physical damage", "法术伤害", "spell damage",
        "攻击元素伤害", "elemental damage with attacks", "最大生命", "生命上限", "maximum life",
        "最大魔力", "魔力上限", "maximum mana", "最大能量护盾", "能量护盾上限", "maximum energy shield",
        "能量护盾提高", "increased energy shield", "护甲提高", "increased armour", "闪避值提高",
        "increased evasion", "移动速度", "movement speed", "精魂", "spirit", "照亮范围", "light radius",
        "获得额外", "as extra",
    ]
    .iter()
    .any(|k| blob.contains(k))
    {
        return Some("prefix".to_string());
    }
    if [
        "攻击速度", "attack speed", "施法速度", "cast speed",
        "暴击几率", "暴击率", "critical hit chance", "暴击伤害", "critical damage",
        "元素抗性", "火焰抗性", "冰霜抗性", "冰冷抗性", "闪电抗性", "混沌抗性", "resistance",
        "力量", "敏捷", "智慧", "所有属性", "全属性", "strength", "dexterity", "intelligence", "all attributes",
        "命中值", "accuracy", "回复速率", "每秒回复", "regeneration", "regenerate",
        "眩晕门槛", "stun threshold", "击杀", "on kill", "药剂充能", "flask charges",
        "额外发射", "additional arrow", "additional projectile", "咒符栏", "护符栏", "charm slot",
    ]
    .iter()
    .any(|k| blob.contains(k))
    {
        return Some("suffix".to_string());
    }
    None
}

// ============================================================================
// 3. Denoised Price Histogram + Seller Deduplication
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ListingModDetail {
    pub cn: String,
    pub en: String,
    pub kind: String,
    pub affix: Option<String>,
    pub tier: Option<u32>,
    pub stat_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ListingItemCard {
    #[serde(default)]
    pub trade2_category: String,
    pub rarity: String,
    pub ilvl: u32,
    pub quality: u32,
    pub corrupted: bool,
    #[serde(default)]
    pub sockets: u32,
    #[serde(default)]
    pub fractured_item: bool,
    #[serde(default)]
    pub desecrated: bool,
    #[serde(default)]
    pub sanctified: bool,
    #[serde(default)]
    pub twice_corrupted: bool,
    #[serde(default)]
    pub open_prefixes: Option<u8>,
    #[serde(default)]
    pub open_suffixes: Option<u8>,
    pub props: Vec<String>,
    pub implicits: Vec<String>,
    pub fractured: Vec<String>,
    pub explicits: Vec<String>,
    pub enchants: Vec<String>,
    #[serde(default)]
    pub runes: Vec<String>,
    #[serde(default)]
    pub mod_details: Vec<ListingModDetail>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct TradeListingRow {
    pub id: String,
    pub account: String,
    #[serde(default)]
    pub character: String,
    #[serde(default)]
    pub online_status: String,
    #[serde(default)]
    pub icon: String,
    #[serde(default)]
    pub fee: u64,
    #[serde(default)]
    pub hideout_token: String,
    pub price_amount: f64,
    pub price_currency: String,
    pub exalted_eq: f64,
    pub divine_eq: f64,
    pub indexed: String,
    pub is_instant: bool,
    pub suspect: bool,
    pub suspect_reason: String,
    pub item_name_cn: String,
    pub item_type_cn: String,
    pub item_name_en: String,
    pub item_type_en: String,
    pub whisper: String,
    #[serde(default)]
    pub item_card: ListingItemCard,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HistogramBar {
    pub label: String,
    pub count: usize,
    pub pct: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SellTierAdvice {
    pub label: String,
    pub price: String,
    pub note: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct DenoisedPriceSummary {
    pub total_listings: usize,
    pub unique_sellers: usize,
    pub suspect_count: usize,
    pub min_ex: f64,
    pub median_ex: f64,
    pub fair_min_ex: f64,
    pub fair_median_ex: f64,
    pub fair_min_div: f64,
    pub fair_median_div: f64,
    pub denoise_warning: String,
    pub histogram: Vec<HistogramBar>,
    pub sell_fast: Option<SellTierAdvice>,
    pub sell_normal: Option<SellTierAdvice>,
    pub sell_patient: Option<SellTierAdvice>,
}

fn format_price_label(ex_val: f64, d2e: f64) -> (String, String) {
    let div_v = ex_val / d2e.max(1.0);
    if div_v >= 0.85 {
        let r = if div_v >= 2.0 {
            (div_v * 10.0).round() / 10.0
        } else {
            round_dp(div_v, 2)
        };
        let s = if (r - r.round()).abs() < 1e-6 {
            format!("{}", r.round() as i64)
        } else if div_v >= 2.0 {
            format!("{r:.1}")
        } else {
            format!("{r:.2}")
        };
        (format!("{s} D"), format!("~b/o {s} divine"))
    } else {
        let ex_r = ex_val.round().max(1.0) as i64;
        (format!("{ex_r} E"), format!("~b/o {ex_r} exalted"))
    }
}

fn median(sorted: &[f64]) -> f64 {
    if sorted.is_empty() {
        return 0.0;
    }
    let mid = sorted.len() / 2;
    if sorted.len() % 2 == 0 {
        (sorted[mid - 1] + sorted[mid]) / 2.0
    } else {
        sorted[mid]
    }
}

/// Deduplicates multiple underpriced listings by the same seller, rejects price-fix outliers
/// using a P60 anchor, and computes a 5-bar denoised histogram + 3-tier sell advice.
pub fn denoise_and_build_histogram(listings: &mut [TradeListingRow], d2e: f64) -> DenoisedPriceSummary {
    let mut prices: Vec<f64> = listings
        .iter()
        .map(|r| r.exalted_eq)
        .filter(|&p| p > 0.0)
        .collect();
    if prices.is_empty() {
        return DenoisedPriceSummary::default();
    }
    prices.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let raw_min = prices[0];
    let raw_med = median(&prices);
    let p60_idx = ((prices.len() as f64 * 0.60).floor() as usize).min(prices.len() - 1);
    let anchor_p60 = prices[p60_idx];

    // Count low listings per seller account
    let mut acct_low_counts: HashMap<String, usize> = HashMap::new();
    let mut unique_sellers_set: HashSet<String> = HashSet::new();
    for row in listings.iter() {
        let acct = row.account.trim().to_lowercase();
        if !acct.is_empty() {
            unique_sellers_set.insert(acct.clone());
            if row.exalted_eq > 0.0 && row.exalted_eq < anchor_p60 * 0.72 {
                *acct_low_counts.entry(acct).or_insert(0) += 1;
            }
        }
    }

    // Seller deduplication: only keep the first clean listing per seller in the fair price pool
    let mut seen_seller_in_clean: HashSet<String> = HashSet::new();
    let mut clean_prices: Vec<f64> = Vec::new();
    let mut suspect_cnt = 0usize;

    for row in listings.iter_mut() {
        let p = row.exalted_eq;
        let acct = row.account.trim().to_lowercase();
        let mut reason = String::new();
        if prices.len() >= 3 && p > 0.0 {
            if p < anchor_p60 * 0.35 {
                reason = "离群疑似钓鱼低价".to_string();
            } else if prices.len() >= 4 {
                if !acct.is_empty()
                    && acct_low_counts.get(&acct).copied().unwrap_or(0) >= 2
                    && p < anchor_p60 * 0.72
                {
                    reason = "同卖家多条压价".to_string();
                } else if p < raw_med * 0.45 {
                    reason = "离群疑似钓鱼低价".to_string();
                }
            }
        }
        if !reason.is_empty() {
            row.suspect = true;
            row.suspect_reason = reason;
            suspect_cnt += 1;
        } else if p > 0.0 {
            row.suspect = false;
            row.suspect_reason.clear();
            if acct.is_empty() || seen_seller_in_clean.insert(acct) {
                clean_prices.push(p);
            }
        }
    }

    let mut use_prices = if clean_prices.len() >= 2 { clean_prices } else { prices.clone() };
    use_prices.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let fair_min = use_prices[0];
    let fair_med = median(&use_prices);
    let p75_idx = (((use_prices.len().saturating_sub(1)) as f64) * 0.75).round() as usize;
    let fair_p75 = use_prices[p75_idx.min(use_prices.len() - 1)];

    let (fast_p, fast_n) = format_price_label(fair_min * 0.92, d2e);
    let (norm_p, norm_n) = format_price_label(fair_med, d2e);
    let (high_p, high_n) = format_price_label(fair_p75.max(fair_med * 1.15), d2e);

    // Build 5-bar denoised histogram
    let mut histogram: Vec<HistogramBar> = Vec::new();
    let lo_p = use_prices[0];
    let hi_p = *use_prices.last().unwrap_or(&lo_p);
    if hi_p <= lo_p * 1.05 {
        let (lbl, _) = format_price_label(lo_p, d2e);
        histogram.push(HistogramBar {
            label: lbl,
            count: use_prices.len(),
            pct: 100,
        });
    } else {
        let bins = 5usize;
        let step = (hi_p - lo_p) / bins as f64;
        let mut counts = vec![0usize; bins];
        for &pv in &use_prices {
            let bi = (((pv - lo_p) / step.max(1e-6)) as usize).min(bins - 1);
            counts[bi] += 1;
        }
        let max_c = counts.iter().copied().max().unwrap_or(1).max(1);
        for (i, &c) in counts.iter().enumerate() {
            let mid = lo_p + step * (i as f64 + 0.5);
            let (lbl, _) = format_price_label(mid, d2e);
            let pct = if c > 0 {
                (((c as f64 / max_c as f64) * 100.0).round() as u32).max(14)
            } else {
                0
            };
            histogram.push(HistogramBar { label: lbl, count: c, pct });
        }
    }

    let warn = if suspect_cnt > 0 {
        format!("已自动剔除 {suspect_cnt} 条疑似压价钓鱼单，真实成交参考约 {norm_p}")
    } else {
        String::new()
    };

    DenoisedPriceSummary {
        total_listings: listings.len(),
        unique_sellers: unique_sellers_set.len(),
        suspect_count: suspect_cnt,
        min_ex: round_dp(raw_min, 1),
        median_ex: round_dp(raw_med, 1),
        fair_min_ex: round_dp(fair_min, 1),
        fair_median_ex: round_dp(fair_med, 1),
        fair_min_div: round_dp(fair_min / d2e.max(1.0), 2),
        fair_median_div: round_dp(fair_med / d2e.max(1.0), 2),
        denoise_warning: warn,
        histogram,
        sell_fast: Some(SellTierAdvice { label: "秒出价".to_string(), price: fast_p, note: fast_n }),
        sell_normal: Some(SellTierAdvice { label: "均价".to_string(), price: norm_p, note: norm_n }),
        sell_patient: Some(SellTierAdvice { label: "高挂".to_string(), price: high_p, note: high_n }),
    }
}

// ============================================================================
// 4. Offline Chinese Market Search Engine (ALL 6 Operators: AND/NOT/IF/COUNT/WEIGHT/WEIGHT2)
// ============================================================================

fn deserialize_bool_or_int<'de, D>(deserializer: D) -> Result<bool, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let v = Value::deserialize(deserializer)?;
    Ok(match v {
        Value::Bool(b) => b,
        Value::Number(n) => n.as_i64().unwrap_or(0) != 0,
        Value::String(s) => matches!(s.trim().to_lowercase().as_str(), "1" | "true" | "yes"),
        _ => false,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketDictItem {
    #[serde(default)]
    pub g: String,
    #[serde(default)]
    pub n: String,
    #[serde(default)]
    pub t: String,
    #[serde(default)]
    pub cn: String,
    #[serde(default)]
    pub nc: String,
    #[serde(default)]
    pub tc: String,
    #[serde(default, deserialize_with = "deserialize_bool_or_int")]
    pub u: bool,
    #[serde(default)]
    pub d: String,
    #[serde(default)]
    pub a: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketDictStat {
    pub id: String,
    #[serde(default)]
    pub t: String,
    #[serde(default)]
    pub en: String,
    #[serde(default)]
    pub cn: String,
    #[serde(default)]
    pub cn_alt: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StatFilterSpec {
    pub id: String,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub weight: Option<f64>,
    #[serde(default)]
    pub disabled: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StatGroupSpec {
    /// All 6 official Trade2 operators: "and" | "not" | "if" | "count" | "weight" | "weight2"
    #[serde(rename = "type", default = "default_and")]
    pub group_type: String,
    pub min: Option<f64>,
    pub max: Option<f64>,
    #[serde(default)]
    pub disabled: bool,
    #[serde(default)]
    pub filters: Vec<StatFilterSpec>,
}

fn default_and() -> String { "and".to_string() }

pub struct OfflineMarketIndex {
    pub items: Vec<MarketDictItem>,
    pub stats: Vec<MarketDictStat>,
    pub en_to_cn_item: HashMap<String, String>,
    pub zh_to_en_item: HashMap<String, String>,
    pub t2s_map: HashMap<char, char>,
    pub stats_by_id: HashMap<String, MarketDictStat>,
    stat_index: stat_match::StatIndex,
}

fn compact_item_key(s: &str, t2s: &HashMap<char, char>) -> String {
    let sc: String = s.trim().chars().map(|c| *t2s.get(&c).unwrap_or(&tc_to_sc_char(c))).collect();
    sc.replace('（', "(")
        .replace('）', ")")
        .replace('：', ":")
        .replace('·', "")
        .chars()
        .filter(|c| !c.is_whitespace())
        .collect::<String>()
        .to_lowercase()
}

fn extract_scope_and_clean(text: &str) -> (String, &'static str) {
    static SCOPE_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"(?i)\s*[\(（](local|global|tablets|weapons|armour|jewel|jewellery|charm|flask|gold\s+piles|区域|區域|部分|全域|石板|碑牌|武器|护甲|護甲|珠宝|珠寶|首饰|饰品|飾品|咒符|药剂|藥劑|金币堆|金幣堆)[\)）]\s*").unwrap()
    });
    let mut raw_scope = "any";
    for cap in SCOPE_RE.captures_iter(text) {
        let tok = cap[1].to_lowercase();
        if matches!(tok.as_str(), "local" | "区域" | "區域" | "部分") {
            raw_scope = "local";
        } else if matches!(tok.as_str(), "global" | "全域") {
            raw_scope = "global";
        } else if matches!(tok.as_str(), "tablets" | "石板" | "碑牌") {
            raw_scope = "tablet";
        }
    }
    let cleaned = SCOPE_RE.replace_all(text, " ").to_string();
    let scope = if raw_scope == "local" {
        let low = cleaned.to_lowercase();
        if low.contains("block") || low.contains("格挡") || low.contains("格擋") {
            "local_shield"
        } else if ["armour", "evasion", "energy shield", "ward", "护甲", "護甲", "闪避", "閃避", "能量护盾", "能量護盾", "结界"]
            .iter()
            .any(|k| low.contains(k))
        {
            "local_armour"
        } else {
            "local_weapon"
        }
    } else {
        raw_scope
    };
    (cleaned, scope)
}

fn norm_stat_skeleton(text: &str, t2s: &HashMap<char, char>) -> String {
    static ROLL_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*[-–—~至到]\s*[+-]?\d+(?:\.\d+)?\s*[\)）]").unwrap()
    });
    static NUM_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"[+-]?\d+(?:\.\d+)?").unwrap());
    static ZH_RANGE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(#)\s*[到至]\s*(#)").unwrap());
    static IN_MAP_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\bin\s+(?:your|this|affected)\s+maps?\b|\bin\s+maps\b").unwrap());
    static IN_AREA_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\bin\s+(?:your|this|affected)\s+areas?\b|\bin\s+areas\b").unwrap());
    static MAP_HAVE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\b(?:your|this|affected)\s+maps?\s+have\b|\bmaps\s+have\b").unwrap());
    static MAP_CONT_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\b(?:your|this|affected)\s+maps?\s+contain\b|\bmaps\s+contain\b").unwrap());
    static AN_ADD_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\ban?\s+additional\b").unwrap());
    static SKILL_LVL_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"(?:至\s*)?(?:全部|所有)\s*([\u{4e00}-\u{9fff}]{0,10}技能(?:宝石)?)\s*的?\s*等级(?:\s*提高)?").unwrap()
    });
    static ATK_ADD_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"(?:为?攻击)?附加\s*#\s*-?\s*#\s*(?:点|基础)?(物理|火焰|冰霜|闪电|混沌)(?:攻击)?伤害").unwrap()
    });

    let (cleaned, _) = extract_scope_and_clean(&ROLL_RE.replace_all(text, ""));
    let sc: String = cleaned.chars().map(|c| *t2s.get(&c).unwrap_or(&tc_to_sc_char(c))).collect();
    let s = NUM_RE.replace_all(&sc, "#").to_lowercase();
    let s = ZH_RANGE_RE.replace_all(&s, "$1-$2").to_string();
    let s = IN_MAP_RE.replace_all(&s, "in map").to_string();
    let s = IN_AREA_RE.replace_all(&s, "in area").to_string();
    let s = MAP_HAVE_RE.replace_all(&s, "map has").to_string();
    let s = MAP_CONT_RE.replace_all(&s, "map contains").to_string();
    let s = AN_ADD_RE.replace_all(&s, "# additional").to_string();

    let mut s = s
        .replace("otherworldy", "otherworldly")
        .replace("# uses", "# use")
        .replace("# seconds", "# second")
        .replace("# metres", "# metre")
        .replace("# meters", "# metre")
        .replace("# arrows", "# arrow")
        .replace("# projectiles", "# projectile")
        .replace("# charges", "# charge")
        .replace("# times", "# time")
        .replace("# slots", "# slot")
        .replace("charm slots", "charm slot")
        .replace("最大生命", "生命上限")
        .replace("最大魔力", "魔力上限")
        .replace("最大能量护盾", "能量护盾上限")
        .replace("冰冷", "冰霜")
        .replace("智能", "智慧")
        .replace("机率", "几率")
        .replace("暴击几率", "暴击率")
        .replace("咒符栏", "护符栏")
        .replace("护符栏", "护符栏位")
        .replace("栏位位", "栏位")
        .replace("吸纳", "补偿")
        .replace("所受伤害", "承受伤害")
        .replace("神殿", "神龛")
        .replace("受影响的地图", "地图")
        .replace("你的地图", "地图")
        .replace("你地图", "地图")
        .replace("掉落的物品数量", "物品数量")
        .replace("获取物品的数量", "物品数量")
        .replace("找到的物品数量", "物品数量")
        .replace("掉落的物品稀有度", "物品稀有度")
        .replace("获取物品的稀有度", "物品稀有度")
        .replace("找到的物品稀有度", "物品稀有度")
        .replace("地图头目", "地图首领")
        .replace("怪物群落规模", "怪物群规模")
        .replace("怪物群大小", "怪物群规模")
        .replace("全元素抗性", "所有元素抗性")
        .replace("所有属性", "全属性")
        .replace("近战攻击技能", "近战技能")
        .replace("召唤物技能", "召唤生物技能")
        .replace("一个", "#个")
        .replace("一次", "#次")
        .replace("一秒", "#秒");

    s = SKILL_LVL_RE.replace_all(&s, "所有${1}等级").to_string();
    s = s.replace("所有技能宝石等级", "所有技能等级");
    s = ATK_ADD_RE.replace_all(&s, "附加##${1}伤害").to_string();

    s.chars()
        .filter(|&c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '#' || ('\u{3400}'..='\u{9fff}').contains(&c))
        .collect()
}

fn loose_stat_skeleton(sk: &str) -> Option<String> {
    if sk.chars().count() < 8 {
        return None;
    }
    let mut out = sk.to_string();
    for tok in [
        "地图内的", "地图内", "区域内的", "区域内", "地图中的", "地图中",
        "区域中的", "区域中", "地图具有", "地图有", "地图包含",
        "inyourmaps", "inyourmap", "inthismap", "inthisarea", "inmap", "inarea",
        "maphas", "mapcontains", "areahas", "areacontains",
    ] {
        out = out.replace(tok, "");
    }
    if out != sk && out.chars().count() >= 6 {
        Some(out)
    } else {
        None
    }
}

impl OfflineMarketIndex {
    pub fn load() -> Self {
        let mut items: Vec<MarketDictItem> = Vec::new();
        let mut stats: Vec<MarketDictStat> = Vec::new();
        let mut en_to_cn_item: HashMap<String, String> = HashMap::new();
        let mut zh_to_en_item: HashMap<String, String> = HashMap::new();
        let mut t2s_map: HashMap<char, char> = HashMap::new();
        let mut stats_by_id: HashMap<String, MarketDictStat> = HashMap::new();
        let mut stat_index = stat_match::StatIndex::default();

        // 0) Load T2S char map from item_zh_en_map.json & poe2_t2s_glossary.json
        let mut supp_zh_en: Vec<(String, String)> = Vec::new();
        if let Some(p) = find_resource_file("item_zh_en_map.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(v) = serde_json::from_str::<Value>(&raw) {
                    if let Some(obj) = v.get("t2s").and_then(|x| x.as_object()) {
                        for (k, val) in obj {
                            if let (Some(kc), Some(vc)) = (k.chars().next(), val.as_str().and_then(|s| s.chars().next())) {
                                if k.chars().count() == 1 {
                                    t2s_map.insert(kc, vc);
                                }
                            }
                        }
                    }
                    if let Some(obj) = v.get("zh_to_en").and_then(|x| x.as_object()) {
                        for (k, val) in obj {
                            if let Some(en) = val.as_str() {
                                supp_zh_en.push((k.clone(), en.to_string()));
                            }
                        }
                    }
                }
            }
        }
        if let Some(p) = find_resource_file("poe2_t2s_glossary.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(v) = serde_json::from_str::<Value>(&raw) {
                    if let Some(obj) = v.get("char_map").and_then(|x| x.as_object()) {
                        for (k, val) in obj {
                            if let (Some(kc), Some(vc)) = (k.chars().next(), val.as_str().and_then(|s| s.chars().next())) {
                                if k.chars().count() == 1 {
                                    t2s_map.entry(kc).or_insert(vc);
                                }
                            }
                        }
                    }
                }
            }
        }

        // 1) Load 4,381 official Trade2 items (CN <-> EN bidirectional)
        if let Some(p) = find_resource_file("trade2_items_map.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(parsed) = serde_json::from_str::<Vec<MarketDictItem>>(&raw) {
                    for mut it in parsed {
                        map_types::refresh_aliases(&mut it);
                        if !it.n.is_empty() && (!it.nc.is_empty() || !it.cn.is_empty()) {
                            let val = if !it.nc.is_empty() { it.nc.clone() } else { it.cn.clone() };
                            en_to_cn_item.entry(it.n.to_lowercase()).or_insert_with(|| val.clone());
                            let ck = compact_item_key(&val, &t2s_map);
                            if !ck.is_empty() {
                                zh_to_en_item.entry(ck).or_insert_with(|| it.n.clone());
                            }
                        }
                        if !it.t.is_empty() && (!it.tc.is_empty() || !it.cn.is_empty()) {
                            let val = if !it.tc.is_empty() { it.tc.clone() } else { it.cn.clone() };
                            en_to_cn_item.entry(it.t.to_lowercase()).or_insert_with(|| val.clone());
                            let ck = compact_item_key(&val, &t2s_map);
                            if !ck.is_empty() {
                                zh_to_en_item.entry(ck).or_insert_with(|| it.t.clone());
                            }
                        }
                        if !it.cn.is_empty() {
                            let ck = compact_item_key(&it.cn, &t2s_map);
                            let target_en = if !it.n.is_empty() { it.n.clone() } else { it.t.clone() };
                            if !ck.is_empty() && !target_en.is_empty() {
                                zh_to_en_item.entry(ck).or_insert(target_en);
                            }
                        }
                        items.push(it);
                    }
                }
            }
        }
        // Waystones 1..16 + Tablets + supplemental CN->EN aliases
        for tier in 1..=16u32 {
            let en_ws = format!("Waystone (Tier {tier})");
            let cn_ws = format!("引路石（{tier} 阶）");
            en_to_cn_item.entry(en_ws.to_lowercase()).or_insert_with(|| cn_ws.clone());
            for alias in [
                format!("引路石（{tier} 阶）"),
                format!("引路石({tier}阶)"),
                format!("换界石（阶级 {tier}）"),
            ] {
                zh_to_en_item.entry(compact_item_key(&alias, &t2s_map)).or_insert_with(|| en_ws.clone());
            }
        }
        for (zh, en) in supp_zh_en {
            let ck = compact_item_key(&zh, &t2s_map);
            if !ck.is_empty() {
                zh_to_en_item.entry(ck).or_insert(en);
            }
        }

        // 2) Load 9,538 official Trade2 stats (EN + CN + CN_ALT)
        if let Some(p) = find_resource_file("trade2_stats_map.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(parsed) = serde_json::from_str::<Vec<MarketDictStat>>(&raw) {
                    for st in parsed {
                        if !st.id.is_empty() {
                            for text in [&st.en, &st.cn, &st.cn_alt] {
                                stat_index.insert(&st.id, text, &t2s_map);
                            }
                            stats_by_id.insert(st.id.clone(), st.clone());
                            stats.push(st);
                        }
                    }
                }
            }
        }

        // 3) Load 6,781 official TW Trade2 stats (for Global Traditional Chinese / T2S-patched clients!)
        if let Some(p) = find_resource_file("trade2_stats_tw.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(rows) = serde_json::from_str::<Vec<Vec<String>>>(&raw) {
                    for row in rows {
                        if row.len() >= 3 {
                            let sid = row[0].trim();
                            // A TW translation is an alias for a known record, not
                            // an independent source of scope or stat type.
                            if stats_by_id.contains_key(sid) {
                                stat_index.insert(sid, &row[2], &t2s_map);
                            }
                        }
                    }
                }
            }
        }

        stat_index.bind_scopes(&stats_by_id);
        Self {
            items,
            stats,
            en_to_cn_item,
            zh_to_en_item,
            t2s_map,
            stats_by_id,
            stat_index,
        }
    }

    pub fn translate_item(&self, en: &str) -> String {
        self.translate_item_to_cn(en)
    }

    pub fn translate_item_to_cn(&self, raw: &str) -> String {
        let s = raw.trim();
        if let Some(name) = map_types::localize(s, true) {
            return name;
        }
        if s.is_empty() {
            return String::new();
        }
        if s.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
            let sc: String = s.chars().map(|c| *self.t2s_map.get(&c).unwrap_or(&tc_to_sc_char(c))).collect();
            return sc;
        }
        self.en_to_cn_item
            .get(&s.to_lowercase())
            .cloned()
            .unwrap_or_else(|| s.to_string())
    }

    pub fn translate_item_to_en(&self, raw: &str) -> String {
        let s = raw.trim();
        if let Some(name) = map_types::localize(s, false) {
            return name;
        }
        if s.is_empty() {
            return String::new();
        }
        if !s.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
            return s.to_string();
        }
        let ck = compact_item_key(s, &self.t2s_map);
        if let Some(en) = self.zh_to_en_item.get(&ck) {
            return en.clone();
        }
        if let Some(tier) = parse_waystone_tier(s) {
            return format!("Waystone (Tier {tier})");
        }
        s.to_string()
    }

    pub fn render_stat_template_cn(&self, tpl: &str, raw_mod: &str) -> String {
        static NUM_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"[+-]?\d+(?:\.\d+)?").unwrap());
        let (clean_tpl, _) = extract_scope_and_clean(tpl);
        let nums: Vec<&str> = NUM_RE.find_iter(raw_mod).map(|m| m.as_str()).collect();
        if !clean_tpl.contains('#') || nums.is_empty() {
            return clean_tpl.replace('\n', " · ").trim().to_string();
        }
        let mut out = String::with_capacity(clean_tpl.len() + 16);
        let mut idx = 0usize;
        for ch in clean_tpl.chars() {
            if ch == '#' && idx < nums.len() {
                let v = nums[idx];
                idx += 1;
                if out.ends_with('+') && v.starts_with('+') {
                    out.push_str(&v[1..]);
                } else {
                    out.push_str(v);
                }
            } else if ch == '\n' {
                out.push_str(" · ");
            } else {
                out.push(ch);
            }
        }
        out.trim().to_string()
    }

    pub fn suggest_items(&self, query: &str, limit: usize, category_group: &str) -> Vec<Value> {
        let q = query.trim().chars().map(tc_to_sc_char).collect::<String>().to_lowercase();
        if q.is_empty() {
            return Vec::new();
        }
        let tokens: Vec<String> = q
            .split(|c: char| c.is_whitespace() || c == '·' || c == ',' || c == '/')
            .filter(|s| !s.is_empty())
            .map(|s| s.replace("换界石", "引路石").replace("石板", "碑牌"))
            .collect();
        let cg = category_group.split('.').next().unwrap_or("").to_lowercase();

        let mut scored: Vec<(i32, &MarketDictItem)> = Vec::new();
        for it in &self.items {
            if !cg.is_empty() && it.g.to_lowercase() != cg {
                continue;
            }
            let hay = format!("{} {} {} {} {} {}", it.cn, it.nc, it.tc, it.a, it.n, it.t)
                .to_lowercase().replace("石板", "碑牌");
            if !tokens.iter().all(|tok| hay.contains(tok)) {
                continue;
            }
            let cat = categories::dictionary_category(it);
            if category_group.contains('.') && cat != category_group && cat != cg {
                continue;
            }
            let mut sc = 200;
            let cn_l = it.cn.to_lowercase();
            let n_l = it.n.to_lowercase();
            let t_l = it.t.to_lowercase();
            if cn_l == q || n_l == q || (t_l == q && !it.u)
                || (!it.u && it.g == "map" && canonical_price_base(&q).as_deref() == Some(it.t.as_str())) {
                sc += 1000;
            } else if cn_l.starts_with(&q) || n_l.starts_with(&q) || t_l.starts_with(&q) {
                sc += 600;
            }
            if it.u {
                sc += 80;
            }
            sc -= (it.cn.chars().count() as i32 * 2).min(120);
            scored.push((sc, it));
        }

        scored.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cn.len().cmp(&b.1.cn.len())));
        scored
            .into_iter()
            .take(limit.clamp(1, 40))
            .map(|(_, it)| {
                json!({
                    "g": it.g,
                    "category": categories::dictionary_category(it),
                    "name": it.n,
                    "type": it.t,
                    "cn": it.cn,
                    "name_cn": it.cn,
                    "unique": it.u,
                    "disc": it.d,
                    "en": if it.n.is_empty() { it.t.clone() } else { format!("{} {}", it.n, it.t) }
                })
            })
            .collect()
    }

    pub fn suggest_stats(&self, query: &str, limit: usize, stat_type: &str) -> Vec<Value> {
        let q = query.trim().chars().map(|c| self.t2s_map.get(&c).copied()
            .unwrap_or_else(|| tc_to_sc_char(c))).collect::<String>().to_lowercase();
        if q.is_empty() {
            return Vec::new();
        }
        const SYNONYMS: &[(&str, &str)] = &[
            ("移速", "移动速度"), ("攻速", "攻击速度"), ("施速", "施法速度"),
            ("爆率", "暴击率"), ("暴率", "暴击率"), ("暴击几率", "暴击率"), ("爆伤", "暴击伤害"),
            ("血量", "生命上限"), ("最大生命", "生命上限"), ("蓝量", "魔力上限"),
            ("火抗", "火焰抗性"), ("冰抗", "冰霜抗性"), ("电抗", "闪电抗性"),
            ("混抗", "混沌抗性"), ("全抗", "所有元素抗性"), ("总抗", "总元素抗性"),
            ("护盾", "能量护盾"), ("es", "能量护盾"), ("精神", "精魂"),
            ("渎灵", "亵渎"), ("破裂", "分裂"), ("换界石", "引路石"),
        ];
        let raw_tokens: Vec<&str> = q.split(|c: char| c.is_whitespace() || c == ',' || c == '/').filter(|s| !s.is_empty()).collect();
        let expanded: Vec<Vec<String>> = raw_tokens
            .iter()
            .map(|&tok| {
                let mut alts = vec![tok.to_string()];
                for &(a, b) in SYNONYMS {
                    if tok == a || tok.contains(a) {
                        alts.push(tok.replace(a, b));
                    }
                }
                alts
            })
            .collect();

        let want_t = stat_type.trim().to_lowercase();
        let scoped = want_t.strip_prefix("category:");
        let (category, rarity) = scoped.and_then(|s| s.split_once(':')).unwrap_or((scoped.unwrap_or(""), ""));
        let unique = search_uniqueness(rarity);
        let profile = categories::Profile::new(category);
        let mut scored: Vec<(i32, &MarketDictStat)> = Vec::new();
        let mut seen = HashSet::new();
        for st in &self.stats {
            if st.en.to_uppercase().starts_with("DNT") || st.en.to_uppercase().contains("[DNT") {
                continue;
            }
            if scoped.is_none() && !want_t.is_empty() && st.t != want_t && !(want_t == "rune" && st.t == "augment") {
                continue;
            }
            let cn_l = format!("{} {}", st.cn, st.cn_alt).to_lowercase();
            let en_l = st.en.to_lowercase();
            let ok = expanded
                .iter()
                .all(|alts| alts.iter().any(|a| cn_l.contains(a) || en_l.contains(a)));
            let canonical = self.stats_by_id.get(&st.id).unwrap_or(st);
            if !ok || !self.compatible_stat(canonical, &profile, unique) || !seen.insert(&st.id) {
                continue;
            }
            let mut sc = match st.t.as_str() {
                "pseudo" => 120,
                "explicit" => 110,
                "implicit" => 95,
                "enchant" => 85,
                _ => 60,
            };
            if cn_l.contains(&q) {
                sc += 180;
            } else if en_l.contains(&q) {
                sc += 140;
            }
            sc -= (st.cn.chars().count() as i32 * 3).min(130);
            scored.push((sc, st));
        }

        scored.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cn.len().cmp(&b.1.cn.len())));
        scored
            .into_iter()
            .take(limit.clamp(1, 40))
            .map(|(_, st)| {
                json!({
                    "id": st.id,
                    "t": st.t,
                    "cn": st.cn,
                    "text": st.cn,
                    "en": st.en
                })
            })
            .collect()
    }
}

fn search_uniqueness(rarity: &str) -> Option<bool> {
    match rarity {
        "unique" => Some(true),
        "normal" | "magic" | "rare" | "nonunique" => Some(false),
        _ => None,
    }
}

/// Builds a GGG/Tencent PoE2 Trade2 search JSON payload supporting all 6 stat operators:
/// `and`, `not`, `if`, `count`, `weight`, `weight2`.
pub fn build_trade2_search_payload(params: &Value, realm: &str, idx: &OfflineMarketIndex) -> Value {
    // `item_category` scopes a base-type lookup without forcing a second category filter.
    let category = listing::search_category(params, idx);
    let profile = categories::Profile::new(category);
    let unique = search_uniqueness(params["rarity"].as_str().unwrap_or(""));
    let is_cn = realm.eq_ignore_ascii_case("cn");
    let default_status = if is_cn { "securable" } else { "available" };
    let status = match params.get("status").and_then(|v| v.as_str()).unwrap_or(default_status) {
        s @ ("available" | "securable" | "onlineleague" | "online" | "any") => s,
        _ => default_status,
    };

    let mut query = serde_json::Map::new();
    query.insert("status".to_string(), json!({ "option": status }));

    // Accept BOTH `item_name`/`name` and `item_type`/`type` (fixes PricePopupOverlay & MarketOverlay payload mismatch!)
    let mut item_name = params
        .get("item_name")
        .or_else(|| params.get("name"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .trim()
        .to_string();
    let mut item_type = params
        .get("item_type")
        .or_else(|| params.get("type"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .trim()
        .to_string();
    let term = params.get("term").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();

    if item_name.is_empty() && item_type.is_empty() && !term.is_empty() {
        let sugs = idx.suggest_items(&term, 1, "");
        if let Some(top) = sugs.first() {
            item_name = top.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
            item_type = top.get("type").and_then(|v| v.as_str()).unwrap_or("").to_string();
        } else {
            query.insert("term".to_string(), json!(term));
        }
    }
    if is_cn {
        if !item_name.is_empty() {
            item_name = idx.translate_item_to_cn(&item_name);
        }
        if !item_type.is_empty() {
            item_type = idx.translate_item_to_cn(&item_type);
        }
    } else {
        // Global pathofexile.com strictly requires English item name/type — translate Chinese patch names cleanly!
        if !item_name.is_empty() {
            let translated = idx.translate_item_to_en(&item_name);
            if !translated.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                item_name = translated;
            } else {
                // Never send untranslated random Chinese rare name to pathofexile.com
                item_name.clear();
            }
        }
        if !item_type.is_empty() {
            let translated = idx.translate_item_to_en(&item_type);
            if !translated.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                item_type = translated;
            } else {
                item_type.clear();
            }
        }
    }
    if !item_name.is_empty() {
        query.insert("name".to_string(), json!(item_name));
    }
    if !item_type.is_empty() {
        query.insert("type".to_string(), json!(item_type));
    }

    // Build stat groups supporting ALL 6 operators: and / not / if / count / weight / weight2
    let mut stats_arr: Vec<Value> = Vec::new();
    if let Some(groups) = params.get("stat_groups").and_then(|v| v.as_array()) {
        for g_val in groups {
            let Ok(grp) = serde_json::from_value::<StatGroupSpec>(g_val.clone()) else {
                continue;
            };
            if grp.disabled {
                continue;
            }
            let gtype = match grp.group_type.to_lowercase().as_str() {
                t @ ("and" | "not" | "if" | "count" | "weight" | "weight2") => t.to_string(),
                _ => "and".to_string(),
            };
            let is_weighted = gtype == "weight" || gtype == "weight2";
            let mut filters_out: Vec<Value> = Vec::new();
            for f in grp.filters {
                if !profile.allows("mods") || f.disabled || f.id.trim().is_empty() {
                    continue;
                }
                let (sid, opt_val) = match f.id.split_once('|') {
                    Some((id_part, opt_part)) => (id_part.trim(), Some(opt_part.trim())),
                    None => (f.id.trim(), None),
                };
                // Option rows (e.g. Forgemark) have different applicability
                // under the same base ID. Never validate the bare ID instead.
                let Some(stat) = idx.stats_by_id.get(f.id.trim()) else { continue };
                if !idx.compatible_stat(stat, &profile, unique) {
                    continue;
                }
                let mut val_obj = serde_json::Map::new();
                if let Some(opt_s) = opt_val {
                    if let Ok(opt_n) = opt_s.parse::<i64>() {
                        val_obj.insert("option".to_string(), json!(opt_n));
                    } else {
                        val_obj.insert("option".to_string(), json!(opt_s));
                    }
                }
                if stat.en.contains('#') {
                    if let Some(mn) = f.min {
                        val_obj.insert("min".to_string(), json!(mn));
                    }
                    if let Some(mx) = f.max {
                        val_obj.insert("max".to_string(), json!(mx));
                    }
                }
                if is_weighted {
                    val_obj.insert("weight".to_string(), json!(f.weight.unwrap_or(1.0)));
                }
                let mut f_obj = serde_json::Map::new();
                f_obj.insert("id".to_string(), json!(sid));
                if !val_obj.is_empty() {
                    f_obj.insert("value".to_string(), Value::Object(val_obj));
                }
                filters_out.push(Value::Object(f_obj));
            }
            if !filters_out.is_empty() {
                let mut g_obj = serde_json::Map::new();
                g_obj.insert("type".to_string(), json!(gtype));
                g_obj.insert("filters".to_string(), Value::Array(filters_out));
                if matches!(gtype.as_str(), "count" | "weight" | "weight2") {
                    let mut gv = serde_json::Map::new();
                    if let Some(mn) = grp.min {
                        gv.insert("min".to_string(), json!(mn));
                    }
                    if let Some(mx) = grp.max {
                        gv.insert("max".to_string(), json!(mx));
                    }
                    if !gv.is_empty() {
                        g_obj.insert("value".to_string(), Value::Object(gv));
                    }
                }
                stats_arr.push(Value::Object(g_obj));
            }
        }
    }
    let has_stat_groups = !stats_arr.is_empty();
    if !has_stat_groups {
        stats_arr.push(json!({ "type": "and", "filters": [] }));
    }
    query.insert("stats".to_string(), Value::Array(stats_arr));

    // Filters (type, equipment, map, misc, trade)
    let mut filters = serde_json::Map::new();
    let range_of = |mn_k: &str, mx_k: &str| -> Option<Value> {
        let key = mn_k.trim_end_matches("_min");
        if !profile.allows(if key.starts_with("req_") { "req" } else { key }) {
            return None;
        }
        let mut m = serde_json::Map::new();
        if let Some(v) = params.get(mn_k).and_then(|x| x.as_f64()) {
            m.insert("min".to_string(), json!(v));
        }
        if let Some(v) = params.get(mx_k).and_then(|x| x.as_f64()) {
            m.insert("max".to_string(), json!(v));
        }
        if m.is_empty() { None } else { Some(Value::Object(m)) }
    };

    let mut tf = serde_json::Map::new();
    if let Some(cat) = params.get("category").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        tf.insert("category".to_string(), json!({ "option": cat.trim() }));
    }
    if let Some(rar) = params.get("rarity").and_then(|v| v.as_str()).filter(|s| profile.allows("rarity") && !s.trim().is_empty()) {
        tf.insert("rarity".to_string(), json!({ "option": rar.trim() }));
    }
    if let Some(r) = range_of("ilvl_min", "ilvl_max") { tf.insert("ilvl".to_string(), r); }
    if let Some(r) = range_of("quality_min", "quality_max") { tf.insert("quality".to_string(), r); }
    if !tf.is_empty() {
        filters.insert("type_filters".to_string(), json!({ "filters": tf }));
    }

    let mut ef = serde_json::Map::new();
    for fk in ["dps", "pdps", "edps", "damage", "aps", "crit", "reload_time", "ar", "ev", "es", "ward", "block", "spirit", "rune_sockets", "total_augment_sockets"] {
        if let Some(r) = range_of(&format!("{fk}_min"), &format!("{fk}_max")) {
            ef.insert(fk.to_string(), r);
        }
    }
    if !ef.is_empty() {
        filters.insert("equipment_filters".to_string(), json!({ "filters": ef }));
    }

    let mut reqf = serde_json::Map::new();
    for (p_pfx, api_k) in [("req_lvl", "lvl"), ("req_str", "str"), ("req_dex", "dex"), ("req_int", "int")] {
        if let Some(r) = range_of(&format!("{p_pfx}_min"), &format!("{p_pfx}_max")) {
            reqf.insert(api_k.to_string(), r);
        }
    }
    if !reqf.is_empty() {
        filters.insert("req_filters".to_string(), json!({ "filters": reqf }));
    }

    let mut mf = serde_json::Map::new();
    for fk in ["map_tier", "map_iir", "map_packsize", "map_magic_monsters", "map_rare_monsters", "map_bonus", "map_revives", "area_level", "sanctum_gold"] {
        if let Some(r) = range_of(&format!("{fk}_min"), &format!("{fk}_max")) {
            mf.insert(fk.to_string(), r);
        }
    }
    if let Some(uh) = params.get("ultimatum_hint").and_then(|v| v.as_str()).filter(|s| profile.allows("ultimatum_hint") && !s.trim().is_empty()) {
        mf.insert("ultimatum_hint".to_string(), json!({ "option": uh.trim() }));
    }
    if !mf.is_empty() {
        filters.insert("map_filters".to_string(), json!({ "filters": mf }));
    }

    let mut miscf = serde_json::Map::new();
    for (p_key, api_key) in [
        ("corrupted", "corrupted"),
        ("fractured_item", "fractured_item"),
        ("desecrated", "desecrated"),
        ("sanctified", "sanctified"),
        ("twice_corrupted", "twice_corrupted"),
        ("mutated", "mutated"),
        ("veiled", "veiled"),
        ("crafted", "crafted"),
        ("identified", "identified"),
        ("mirrored", "mirrored"),
        ("foreseeing", "foreseeing"),
    ] {
        if !profile.allows(p_key) { continue; }
        if let Some(val_s) = params.get(p_key).and_then(|v| v.as_str()).filter(|s| matches!(*s, "true" | "false")) {
            miscf.insert(api_key.to_string(), json!({ "option": val_s }));
        } else if let Some(val_b) = params.get(p_key).and_then(|v| v.as_bool()) {
            miscf.insert(api_key.to_string(), json!({ "option": if val_b { "true" } else { "false" } }));
        }
    }
    for (p_pfx, api_k) in [
        ("gem_level", "gem_level"),
        ("gem_sockets", "gem_sockets"),
        ("unidentified_tier", "unidentified_tier"),
        ("stack_size", "stack_size"),
    ] {
        if let Some(r) = range_of(&format!("{p_pfx}_min"), &format!("{p_pfx}_max")) {
            miscf.insert(api_k.to_string(), r);
        }
    }
    if !miscf.is_empty() {
        filters.insert("misc_filters".to_string(), json!({ "filters": miscf }));
    }

    let mut trf = serde_json::Map::new();
    let mut price_m = serde_json::Map::new();
    if let Some(pc) = params.get("price_currency").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        price_m.insert("option".to_string(), json!(pc.trim()));
    }
    if let Some(v) = params.get("price_min").and_then(|x| x.as_f64()) { price_m.insert("min".to_string(), json!(v)); }
    if let Some(v) = params.get("price_max").and_then(|x| x.as_f64()) { price_m.insert("max".to_string(), json!(v)); }
    if !price_m.is_empty() {
        trf.insert("price".to_string(), Value::Object(price_m));
    }
    if let Some(ix) = params.get("indexed").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        trf.insert("indexed".to_string(), json!({ "option": ix.trim() }));
    }
    if let Some(acc) = params.get("account").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        trf.insert("account".to_string(), json!({ "input": acc.trim() }));
    }
    if params.get("collapse").and_then(|v| v.as_bool()).unwrap_or(false) {
        trf.insert("collapse".to_string(), json!({ "option": "true" }));
    }
    if let Some(st) = params.get("sale_type").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        trf.insert("sale_type".to_string(), json!({ "option": st.trim() }));
    }
    if let Some(fm) = params.get("fee_max").and_then(|x| x.as_f64()) {
        trf.insert("fee".to_string(), json!({ "max": fm }));
    }
    if !trf.is_empty() {
        filters.insert("trade_filters".to_string(), json!({ "filters": trf }));
    }

    if !filters.is_empty() {
        query.insert("filters".to_string(), Value::Object(filters));
    }

    let sort_obj = match params.get("sort").and_then(|v| v.as_str()).unwrap_or("price_asc") {
        "price_desc" => json!({ "price": "desc" }),
        "indexed_desc" => json!({ "indexed": "desc" }),
        "dps_desc" if profile.allows("dps") => json!({ "dps": "desc" }),
        "pdps_desc" if profile.allows("dps") => json!({ "pdps": "desc" }),
        "edps_desc" if profile.allows("dps") => json!({ "edps": "desc" }),
        "es_desc" if profile.allows("defence") => json!({ "es": "desc" }),
        "statgroup_0_desc" if has_stat_groups => json!({ "statgroup.0": "desc" }),
        _ => json!({ "price": "asc" }),
    };

    json!({ "query": query, "sort": sort_obj })
}

// ============================================================================
// 5. Dual-Realm Live Market Service (ETag + Timer + Push + Trade2 Live Check)
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketUpdatedPayload {
    pub source: String,
    #[serde(default)]
    pub source_mode: String,
    pub available: bool,
    pub stale: bool,
    #[serde(default)]
    pub cached_item_count: usize,
    pub realm: String,
    pub league: String,
    pub updated_at: String,
    pub d2e: f64,
    pub d2c: f64,
    pub is_custom_rate: bool,
    pub item_count: usize,
    pub items: Vec<Value>,
    pub ticker_items: Vec<Value>,
    pub watchlist_items: Vec<Value>,
}

// Trade2 query IDs can be much longer than individual listing IDs (198 bytes
// for a CN Headhunter search). Match the gateway's 4096-byte query limit while
// keeping both tokens safe as single URL path segments.
fn trade_token(s: &str, bounds: std::ops::RangeInclusive<usize>) -> bool {
    bounds.contains(&s.len())
        && s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
}

pub(crate) fn valid_trade_query_id(s: &str) -> bool {
    trade_token(s, 4..=4096)
}

fn listing_ids(values: &[Value]) -> Result<Vec<String>, String> {
    let mut seen = HashSet::new();
    values.iter().map(|v| {
        v.as_str().filter(|id| trade_token(id, 8..=128) && seen.insert(*id)).map(str::to_owned)
            .ok_or_else(|| "挂单编号无效或重复，请重新搜索。".to_owned())
    }).collect()
}

struct TradePage {
    qid: String,
    total: u64,
    all_result_ids: Vec<String>,
    ids: Vec<String>,
}

impl TradePage {
    fn from_params(params: &Value) -> Result<Option<Self>, String> {
        if params.get("query_id").is_none() && params.get("fetch_ids").is_none() {
            return Ok(None);
        }
        let qid = params["query_id"].as_str().filter(|s| valid_trade_query_id(s))
            .ok_or("查询编号无效，请重新搜索。")?;
        let batch = params["fetch_ids"].as_array().filter(|a| (1..=10).contains(&a.len()))
            .ok_or("每次需选择 1 至 10 个挂单，请重新搜索。")?;
        let ids = listing_ids(batch)?;
        Ok(Some(Self {
            qid: qid.to_owned(),
            total: params["total"].as_u64().unwrap_or(ids.len() as u64),
            all_result_ids: Vec::new(),
            ids,
        }))
    }

    fn from_search(data: &Value) -> Result<Self, String> {
        let qid = data["id"].as_str().filter(|s| !s.is_empty())
            .ok_or("市集未返回查询编号，请检查当前区服的市集登录状态后重试。")?;
        if !valid_trade_query_id(qid) {
            return Err(format!("市集查询编号格式异常（{} 字节），请重新搜索。", qid.len()));
        }
        let results = data["result"].as_array().ok_or("市集搜索响应缺少挂单列表。")?;
        let total = data["total"].as_u64().ok_or("市集搜索响应缺少有效总数。")?;
        if (total == 0) != results.is_empty() {
            return Err("市集挂单列表与总数不一致，请重新搜索。".into());
        }
        let all_result_ids = listing_ids(&results[..results.len().min(50)])?;
        let ids = all_result_ids.iter().take(10).cloned().collect();
        Ok(Self { qid: qid.to_owned(), total, all_result_ids, ids })
    }
}

fn trade_entries<'a>(data: &'a Value, ids: &[String]) -> Result<Vec<&'a Value>, String> {
    let entries = data["result"].as_array().filter(|rows| rows.len() <= ids.len())
        .ok_or("市集挂单详情格式异常，请重新搜索。")?;
    let mut seen = HashSet::new();
    // A sale between search and fetch can leave an empty page or a null row.
    entries.iter().filter(|e| !e.is_null()).map(|entry| {
        let valid_id = entry["id"].as_str().is_some_and(|id| {
            ids.iter().any(|wanted| wanted == id) && seen.insert(id)
        });
        if !valid_id || !entry["item"].is_object() || !entry["listing"].is_object() {
            return Err("市集挂单详情与本次查询不符，请重新搜索。".into());
        }
        Ok(entry)
    }).collect()
}

// Never surface server-provided messages, reqwest errors or raw URLs. They
// can repeat the entire query, account names, cookies or relay credentials.
fn trade_error(stage: &str, status: u16, payload: &Value) -> String {
    let message = payload["error"]["message"].as_str().unwrap_or("").to_ascii_lowercase();
    let league_error = ["league", "赛季", "賽季", "联盟", "聯盟"].iter().any(|s| message.contains(s));
    let hint = match status {
        401 | 403 => "访问受限，请检查当前区服的市集登录状态。",
        429 => "请求已限流，请稍后再试。",
        _ if league_error => "赛季名称与当前区服不匹配或已结束，请检查赛季配置。",
        400 | 404 | 410 | 422 if stage.contains("详情") => "查询可能已过期或挂单已下架，请重新搜索。",
        400 | 422 if ["stat", "词缀", "属性", "剩余次数"].iter().any(|s| message.contains(s)) =>
            "当前区服未接受所选词缀或数值条件，请核对后重查。",
        400 | 422 if ["item type", "item name", "base type", "物品类型", "基底", "物品名称"].iter().any(|s| message.contains(s)) =>
            "当前区服未识别物品类型或名称，请重新选取底材，或关闭类型改查同类。",
        400 | 404 | 410 | 422 => "请检查当前区服的赛季名称是否有效，或调整筛选条件。",
        500..=599 => "服务暂时不可用，请稍后再试。",
        _ => "服务未返回有效结果，请检查当前区服和赛季配置。",
    };
    format!("{stage}失败（HTTP {status}）：{hint}")
}

fn trade_payload(stage: &str, status: u16, value: Value) -> Result<Value, String> {
    if !(200..300).contains(&status) || !value["error"].is_null() || value["ok"] == false {
        return Err(trade_error(stage, status, &value));
    }
    if !value.is_object() {
        return Err(format!("{stage}响应格式异常，请稍后重试。"));
    }
    Ok(value)
}

fn relay_payload(stage: &str, mut wrapped: Value) -> Result<Value, String> {
    let status = wrapped["status"].as_u64().filter(|n| (100..=599).contains(n))
        .ok_or("市集中转响应缺少有效状态。")? as u16;
    if wrapped["ok"] == false || status != 200 {
        return Err(trade_error(stage, status, &wrapped["data"]));
    }
    trade_payload(stage, status, wrapped["data"].take())
}

async fn trade_response(stage: &str, response: reqwest::Response) -> Result<Value, String> {
    let status = response.status().as_u16();
    let data = response.json::<Value>().await.unwrap_or(Value::Null);
    trade_payload(stage, status, data)
}

fn trade_warning(mismatched_league: bool, sold_out: bool) -> String {
    let mut warning = String::new();
    if mismatched_league {
        warning.push_str("查询赛季与当前区服行情赛季不一致，已停用跨赛季换算，请核对赛季配置。");
    }
    if sold_out {
        warning.push_str("本页挂单可能均已下架，请重新搜索或加载下一页。");
    }
    warning
}

#[derive(Clone)]
pub struct MarketService {
    http: reqwest::Client,
    cfg: ConfigStore,
    raw_market: Arc<RwLock<Value>>,
    samples: Arc<samples::Samples>,
    tablet_samples: Arc<tablet_samples::TabletSamples>,
    refresh_failed: Arc<AtomicBool>,
    market_etag: Arc<RwLock<Option<String>>>,
    sync_lock: Arc<tokio::sync::Mutex<()>>,
    last_manual_refresh_ts: Arc<RwLock<u64>>,
    offline_index: Arc<OfflineMarketIndex>,
    scheduler_started: Arc<AtomicBool>,
}

impl MarketService {
    pub fn new(cfg: ConfigStore) -> Self {
        let initial_cache = fs::read_to_string(get_market_cache_path())
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .unwrap_or(Value::Null);
        Self::from_cache(cfg, initial_cache)
    }

    pub(crate) fn from_cache(cfg: ConfigStore, initial_cache: Value) -> Self {
        Self {
            http: build_rustls_client(16),
            cfg,
            raw_market: Arc::new(RwLock::new(initial_cache)),
            samples: Arc::default(),
            tablet_samples: Arc::default(),
            refresh_failed: Arc::new(AtomicBool::new(false)),
            market_etag: Arc::new(RwLock::new(None)),
            sync_lock: Arc::new(tokio::sync::Mutex::new(())),
            last_manual_refresh_ts: Arc::new(RwLock::new(0)),
            offline_index: shared_offline_index(),
            scheduler_started: Arc::new(AtomicBool::new(false)),
        }
    }

    pub fn index(&self) -> &OfflineMarketIndex {
        &self.offline_index
    }

    /// Enriches a parsed clipboard item with 0ms live market valuation (`instant_price`)
    /// for Currency / Omens / Fragments / Uniques / Waystones / Tablets.
    pub fn enrich_parsed_item(&self, item: &mut ParsedClipboardItem) {
        item.instant_price = None;
        if !item.ok {
            return;
        }
        let snap = self.build_effective_snapshot(None);
        let mut names = vec![item.name_en.as_str(), item.name_cn.as_str(), item.name.as_str()];
        if item.rarity != "传奇" {
            names.extend([item.base_type_en.as_str(), item.base_type_cn.as_str(), item.base_type.as_str(),
                item.tablet_canonical_en.as_deref().unwrap_or("")]);
        }
        let cands: Vec<String> = names.into_iter()
            .map(|name| normalize_price_item_key(canonical_price_base(name).as_deref().unwrap_or(name)))
            .filter(|s| !s.is_empty()).collect();

        // Only attach instant market price for stackable/currency/unique/tablet/waystone/omen items
        let eligible = matches!(item.rarity.as_str(), "通货" | "传奇" | "宝石")
            || matches!(item.trade2_category.as_str(), "currency" | "currency.omen" | "map.tablet" | "map.waystone");
        if !eligible || cands.is_empty() {
            return;
        }

        for row in &snap.items {
            if row["suppressed"] == true { continue; }
            let r_en = row.get("name_en").and_then(|v| v.as_str()).unwrap_or("");
            let r_cn = row.get("name_cn").and_then(|v| v.as_str()).unwrap_or("");
            let k_en = normalize_price_item_key(r_en);
            let k_cn = normalize_price_item_key(r_cn);
            let alias_hit = row["aliases"].as_array().into_iter().flatten().filter_map(Value::as_str)
                .any(|name| cands.contains(&normalize_price_item_key(name)));
            if alias_hit || cands.iter().any(|c| (!k_en.is_empty() && c == &k_en) || (!k_cn.is_empty() && c == &k_cn)) {
                let ud = row.get("divine").and_then(|v| v.as_f64()).unwrap_or(0.0);
                let uc = row.get("chaos").and_then(|v| v.as_f64()).unwrap_or(0.0);
                let ue = row.get("exalted").and_then(|v| v.as_f64()).unwrap_or(0.0);
                if ue > 0.0 || ud > 0.0 {
                    let stk = item.stack_size.max(1);
                    let sf = stk as f64;
                    item.instant_price = Some(InstantMarketEstimate {
                        name_cn: if r_cn.is_empty() { r_en.to_string() } else { r_cn.to_string() },
                        name_en: r_en.to_string(),
                        unit_divine: round_dp(ud, 3),
                        unit_chaos: round_dp(uc, 2),
                        unit_exalted: round_dp(ue, 2),
                        total_divine: round_dp(ud * sf, 2),
                        total_chaos: round_dp(uc * sf, 1),
                        total_exalted: round_dp(ue * sf, 1),
                        stack_size: stk,
                        price_source: row.get("price_source").and_then(|v| v.as_str()).unwrap_or("global_ref").to_string(),
                    });
                    return;
                }
            }
        }
    }

    fn now_secs() -> u64 {
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0)
    }

    pub fn build_effective_snapshot(&self, realm_override: Option<&str>) -> MarketUpdatedPayload {
        let raw = self.raw_market.read().unwrap_or_else(|e| e.into_inner());
        self.snapshot_from(&raw, realm_override, true)
    }

    // Client.txt ticks need the same freshness/source/override checks, not a
    // deep copy and re-pricing of the whole market on every timer tick.
    pub(crate) fn farm_rate_snapshot(&self, realm: &str) -> MarketUpdatedPayload {
        let raw = self.raw_market.read().unwrap_or_else(|e| e.into_inner());
        self.snapshot_from(&raw, Some(realm), false)
    }

    // Both parts must belong to one gateway response, even during a refresh.
    pub fn patch_snapshot(&self, realm: &str) -> (MarketUpdatedPayload, Value) {
        let raw = self.raw_market.read().unwrap_or_else(|e| e.into_inner());
        let snap = self.snapshot_from(&raw, Some(realm), true);
        let mut tab = feed::tablet_snapshot(&raw, realm);
        self.tablet_samples.supplement(&mut tab, &snap, Self::now_secs());
        (snap, tab)
    }

    fn snapshot_from(&self, raw: &Value, realm_override: Option<&str>, include_items: bool) -> MarketUpdatedPayload {
        let c = self.cfg.get();
        let realm = realm_override.unwrap_or(&c.realm).to_ascii_lowercase();
        let Some(selected) = feed::select(raw, &realm) else {
            return MarketUpdatedPayload {
                league: c.active_league(Some(&realm)), realm,
                source: "unavailable".into(), source_mode: String::new(), available: false, stale: false, cached_item_count: 0,
                updated_at: String::new(), d2e: 0.0, d2c: 0.0, is_custom_rate: false,
                item_count: 0, items: vec![], ticker_items: vec![], watchlist_items: vec![],
            };
        };
        let data = selected.data;
        let (base_de, base_dc) = (selected.de, selected.dc);
        let cp = extract_realm_custom_prices(&c.price_patch_options, &realm);
        let legacy_de = if realm == "cn" { c.cn_de_rate } else { 0.0 };
        let legacy_mult = if realm == "cn" { c.cn_mult } else { 1.0 };
        let (d2e, d2c, is_custom_rate) = resolve_effective_custom_rates(base_de, base_dc, &cp, legacy_de);
        let league = data["league"].as_str().unwrap_or_default().trim().to_owned();
        let mut payload = MarketUpdatedPayload {
            source: selected.source.into(), available: true,
            source_mode: match (selected.source, data["source_mode"].as_str()) {
                ("poecurrency.top", Some(mode @ ("public" | "validated"))) => mode.to_owned(),
                _ => String::new(),
            },
            stale: selected.stale || self.refresh_failed.load(Ordering::Acquire),
            realm: realm.clone(), league: league.clone(), cached_item_count: 0,
            updated_at: feed::display_time(data),
            d2e, d2c, is_custom_rate,
            item_count: 0, items: vec![], ticker_items: vec![], watchlist_items: vec![],
        };
        if !include_items {
            return payload;
        }
        let mut matched_custom_keys: HashSet<String> = HashSet::new();
        let cp_idx = CustomItemsIndex::build(&cp.items);
        let mut eff_items = Vec::new();
        for row in data["items"].as_array().into_iter().flatten().filter(|it| feed::usable_item(it, &realm)
            && (it["league"].is_null() || it["league"] == data["league"])) {
            let en = row["name_en"].as_str().unwrap_or("");
            let cn = row["name_cn"].as_str().unwrap_or("");
            let cat = row["category"].as_str().or_else(|| row["group"].as_str()).unwrap_or("");
            let mut it = row.clone();
            let unique_name = unique_tablet_name(en).or_else(|| unique_tablet_name(cn))
                .or_else(|| row["aliases"].as_array()?.iter().filter_map(Value::as_str).find_map(unique_tablet_name));
            let unique = unique_name.is_some() || unique_category(cat) || unique_category(row["api_type"].as_str().unwrap_or(""));
            let base = if unique {
                // Some gateway versions include the ordinary base as an alias
                // of the unique. Neither price nor suppression is shared.
                if let Some(aliases) = it.get_mut("aliases").and_then(Value::as_array_mut) {
                    aliases.retain(|s| s.as_str().is_some_and(|a| canonical_price_base(a).is_none()));
                }
                for (key, name) in [("name_en", en), ("name_cn", cn)] {
                    if canonical_price_base(name).is_some() {
                        it[key] = json!("");
                    }
                }
                if it["name_en"].as_str().unwrap_or("").is_empty()
                    && it["name_cn"].as_str().unwrap_or("").is_empty() {
                    continue;
                }
                unique_name
            } else {
                canonical_price_base(en).or_else(|| canonical_price_base(cn))
                    .or_else(|| row["aliases"].as_array()?.iter().filter_map(Value::as_str).find_map(canonical_price_base))
            };
            let custom = if cp.enabled && !cp.items.is_empty() {
                if let Some(key) = &base {
                    cp_idx.bases.get(key).copied()
                } else {
                    cp_idx.lookup(&[it["name_en"].as_str().unwrap_or(""), it["name_cn"].as_str().unwrap_or("")])
                        .or_else(|| it["aliases"].as_array()
                        .into_iter().flatten().filter_map(Value::as_str).find_map(|name| cp_idx.lookup(&[name])))
                }
            } else { None };
            if let Some((key, _)) = custom {
                matched_custom_keys.insert(key.to_owned());
            }
            if let Some(base) = &base {
                set_price_base(&mut it, base, custom.map(|(key, _)| key));
            }
            // Keep CN aliases, categories, latest sample time and price basis;
            // never graft the price onto a row belonging to another market.
            let resolved = resolve_indexed_price(
                en, cn, cat, row["divine"].as_f64().unwrap_or_default(),
                row["exalted"].as_f64().unwrap_or_default(), base_de, base_dc, &cp,
                custom.map(|(_, entry)| entry), (d2e, d2c, is_custom_rate), legacy_mult,
            );
            let src = if resolved.is_custom { resolved.source.as_str() }
                else if realm == "cn" { "cn_live" } else { "global" };
            it["divine"] = json!(resolved.divine);
            it["exalted"] = json!(resolved.exalted);
            it["chaos"] = if !resolved.is_custom && row["chaos"].as_f64().is_some_and(|v| v > 0.0) {
                row["chaos"].clone()
            } else { json!(resolved.chaos) };
            it["price_source"] = json!(src);
            it["is_custom"] = json!(resolved.is_custom);
            it["suppressed"] = json!(resolved.suppressed);
            if it["id"].as_str().unwrap_or("").is_empty() {
                it["id"] = json!(format!("{realm}::{}", if en.is_empty() { cn } else { en }));
            }
            eff_items.push(it);
        }

        // Append user-added custom items not present in live feed
        if cp.enabled {
            let mut entries: Vec<_> = cp.items.iter().collect();
            entries.sort_unstable_by_key(|(k, _)| *k);
            for (k, entry) in entries {
                if matched_custom_keys.contains(k) {
                    continue;
                }
                let base = custom_price_base(k, entry);
                if let Some(key) = &base {
                    if cp_idx.bases[key].0 != k.as_str() {
                        continue; // shadowed alias; never re-add it as a separate item
                    }
                }
                let (dv, cv, ev, sup) = entry_to_prices(entry, d2e, d2c);
                let mut row = json!({
                    "id": format!("custom::{}", normalize_price_item_key(k)),
                    "name_en": if entry.name_en.is_empty() && k.is_ascii() { k.clone() } else { entry.name_en.clone() },
                    "name_cn": if entry.name_cn.is_empty() { k.clone() } else { entry.name_cn.clone() },
                    "category": if entry.category.is_empty() { "自定义物价".to_string() } else { entry.category.clone() },
                    "divine": dv,
                    "chaos": cv,
                    "exalted": ev,
                    "price_source": "custom_item",
                    "is_custom": true,
                    "suppressed": sup
                });
                if let Some(base) = &base {
                    set_price_base(&mut row, base, Some(k.as_str()));
                }
                eff_items.push(row);
            }
        }

        // Session samples are a last resort, below all live and custom rows
        // (including explicit zeroes). They never enter the gateway's disk cache.
        self.samples.append(&mut eff_items, &realm, &league, d2e, d2c);
        let pick_by_names = |wanted: &[String]| -> Vec<Value> {
            let mut out = Vec::new();
            for q in wanted {
                let q_nk = normalize_price_item_key(canonical_icon_key(q).as_deref().unwrap_or(q));
                if q_nk.is_empty() { continue; }
                if let Some(hit) = eff_items.iter().find(|it| {
                    let en = it.get("name_en").and_then(|v| v.as_str()).unwrap_or("");
                    let cn = it.get("name_cn").and_then(|v| v.as_str()).unwrap_or("");
                    normalize_price_item_key(en) == q_nk || normalize_price_item_key(cn) == q_nk
                        || it["aliases"].as_array().into_iter().flatten().filter_map(Value::as_str)
                            .any(|alias| normalize_price_item_key(alias) == q_nk)
                }) {
                    out.push(hit.clone());
                }
            }
            out
        };

        let ticker_items = pick_by_names(&c.live_price_ticker.pinned_items);
        let watchlist_items = pick_by_names(&c.live_price_watchlist.pinned_items);

        let cached_item_count = eff_items.iter().filter(|row| row["stale"] == true).count()
            .max(data["cached_item_count"].as_u64().unwrap_or_default() as usize).min(eff_items.len());
        payload.cached_item_count = cached_item_count;
        payload.item_count = eff_items.len();
        payload.items = eff_items;
        payload.ticker_items = ticker_items;
        payload.watchlist_items = watchlist_items;
        payload
    }

    /// Every active window receives the same selected-realm snapshot.
    pub fn push_market_event(&self, app: &AppHandle) -> MarketUpdatedPayload {
        let payload = self.build_effective_snapshot(None);
        let _ = app.emit("market-updated", &payload);
        crate::farm_ipc::publish(app);
        payload
    }

    /// The gateway already embeds both tablet matrices. For an older gateway,
    /// explicitly request each realm instead of using the default global one.
    async fn fetch_market(&self, base: &str) -> Result<bool, String> {
        let url = format!("{base}/api/market/prices?limit=3000");
        let mut req = self.http.get(&url).header(ACCEPT, "application/json");
        let etag = self.market_etag.read().unwrap_or_else(|e| e.into_inner()).clone();
        if let Some(etag) = &etag {
            req = req.header(IF_NONE_MATCH, etag);
        }
        let resp = req.send().await.map_err(|_| "行情服务连接失败，请检查网络。")?;
        let status = resp.status().as_u16();
        if status == 304 && etag.is_some() {
            return Ok(true);
        }
        if status != 200 { return Err(format!("行情服务返回 HTTP {status}。")); }
        let next_etag = resp.headers().get("etag").and_then(|v| v.to_str().ok()).map(str::to_owned);
        let mut parsed = resp.json::<Value>().await.map_err(|_| "行情响应格式异常。")?;
        if feed::select(&parsed, "global").is_none() && feed::select(&parsed, "cn").is_none() {
            return Err("未取得有效的分服行情，已保留原有缓存。".into());
        }
        if !parsed["tablet_market"].is_object() { parsed["tablet_market"] = json!({}); }
        for realm in ["global", "cn"] {
            let Some(market) = feed::select(&parsed, realm) else { continue };
            if feed::tablets(&parsed, realm, market.data).is_some() { continue; }
            let tab_url = format!("{base}/api/workshop/tablet_prices?realm={realm}");
            if let Ok(r) = self.http.get(&tab_url).send().await {
                if r.status().is_success() {
                    if let Ok(tab) = r.json::<Value>().await {
                        if tab["realm"] == realm && tab["ok"] == true {
                            parsed["tablet_market"][realm] = tab;
                        }
                    }
                }
            }
        }
        // Do not acknowledge an ETag before validating the body; a bad response
        // must not pin the old cache behind an endless series of HTTP 304s.
        let path = get_market_cache_path();
        if let Some(parent) = path.parent() {
            if let Ok(mut file) = tempfile::NamedTempFile::new_in(parent) {
                if serde_json::to_writer(&mut file, &parsed).is_ok() {
                    let _ = file.persist(&path);
                }
            }
        }
        *self.raw_market.write().unwrap_or_else(|e| e.into_inner()) = parsed;
        *self.market_etag.write().unwrap_or_else(|e| e.into_inner()) = next_etag;
        Ok(false)
    }

    /// Enforces a 60-second cooldown for manual user refreshes.
    pub async fn sync_market(
        &self,
        app: Option<&AppHandle>,
        manual: bool,
    ) -> Result<Value, String> {
        self.sync_market_for(app, manual, None).await
    }

    pub async fn sync_market_for(
        &self,
        app: Option<&AppHandle>,
        manual: bool,
        target_realm: Option<&str>,
    ) -> Result<Value, String> {
        let _lock = self.sync_lock.lock().await;
        let now = Self::now_secs();
        if manual {
            let last = *self.last_manual_refresh_ts.read().unwrap_or_else(|e| e.into_inner());
            if now.saturating_sub(last) < 60 {
                let rem = 60 - now.saturating_sub(last);
                return Ok(json!({
                    "ok": false,
                    "cooldown": true,
                    "cooldown_remaining_sec": rem,
                    "error": format!("手动刷新冷却中，请 {rem} 秒后再试")
                }));
            }
            *self.last_manual_refresh_ts.write().unwrap_or_else(|e| e.into_inner()) = now;
        }

        let base = self.cfg.get().server_url.trim_end_matches('/').to_string();
        let result = self.fetch_market(&base).await;
        self.refresh_failed.store(result.is_err(), Ordering::Release);
        let active = if let Some(a) = app { self.push_market_event(a) } else { self.build_effective_snapshot(None) };
        // Price-only installation targets the selected game folder, which can
        // differ from the currently open market window.
        let payload = match target_realm {
            Some(realm) if realm != active.realm => self.build_effective_snapshot(Some(realm)),
            _ => active,
        };
        let not_modified = match result {
            Ok(value) => value,
            Err(error) => return Ok(json!({"ok":false, "error":error, "snapshot":payload})),
        };
        if !payload.available {
            return Ok(json!({"ok":false, "error":"当前区服行情或汇率不可用，请稍后重试。", "snapshot":payload}));
        }
        Ok(json!({"ok":true, "not_modified":not_modified, "snapshot":payload}))
    }

    pub fn get_tablet_prices(&self) -> Value {
        let realm = self.cfg.get().realm;
        self.patch_snapshot(&realm).1
    }

    fn notify_custom_update(&self, app: &AppHandle, edited_realm: &str) -> MarketUpdatedPayload {
        let _ = app.emit("config-updated", self.cfg.get());
        let current = self.push_market_event(app);
        if current.realm == edited_realm { current } else { self.build_effective_snapshot(Some(edited_realm)) }
    }

    /// Updates a single custom item price (or removes it when `value` is None) and pushes `"market-updated"` in 0ms!
    pub fn set_custom_item_price(
        &self,
        app: &AppHandle,
        realm: &str,
        key: &str,
        entry: Option<CustomPriceItemEntry>,
    ) -> Result<MarketUpdatedPayload, String> {
        let slot = if realm.eq_ignore_ascii_case("cn") { "cn" } else { "global" };
        self.cfg.update_fn(|c| {
            let mut cp = extract_realm_custom_prices(&c.price_patch_options, slot);
            let key = key.trim();
            let base = match &entry {
                Some(e) => custom_price_base(key, e),
                None => canonical_icon_key(key),
            };
            if let Some(name) = &base {
                // Updating or resetting a canonical row must not resurrect a
                // stale override stored under a different language or tier key.
                cp.items.retain(|k, e| custom_price_base(k, e).as_ref() != Some(name));
            }
            match entry {
                Some(mut e) => {
                    e.unit = normalize_unit(&e.unit).to_string();
                    e.updated_at = Self::now_secs() as i64;
                    cp.items.insert(base.unwrap_or_else(|| key.to_owned()), e);
                }
                None => {
                    cp.items.remove(key);
                }
            }
            cp.updated_at = Self::now_secs() as i64;
            if let Some(ppo) = c.price_patch_options.as_object_mut() {
                let cp_root = ppo
                    .entry("custom_prices")
                    .or_insert_with(|| json!({}));
                if let Some(map) = cp_root.as_object_mut() {
                    map.insert(slot.to_string(), serde_json::to_value(&cp).unwrap_or_else(|_| json!({})));
                }
            }
        })?;
        Ok(self.notify_custom_update(app, slot))
    }

    pub fn set_custom_prices_config(
        &self,
        app: &AppHandle,
        realm: &str,
        mut cp: RealmCustomPrices,
    ) -> Result<MarketUpdatedPayload, String> {
        let slot = if realm.eq_ignore_ascii_case("cn") { "cn" } else { "global" };
        cp.updated_at = Self::now_secs() as i64;
        self.cfg.update_fn(|c| {
            if let Some(ppo) = c.price_patch_options.as_object_mut() {
                let cp_root = ppo.entry("custom_prices").or_insert_with(|| json!({}));
                if let Some(map) = cp_root.as_object_mut() {
                    map.insert(slot.to_string(), serde_json::to_value(&cp).unwrap_or_else(|_| json!({})));
                }
            }
        })?;
        Ok(self.notify_custom_update(app, slot))
    }

    /// Starts the configurable background market refresh timer (Global: 5/15/30/60m, CN: 15/30/60m).
    pub fn start_refresh_scheduler(&self, app: AppHandle) {
        if self.scheduler_started.swap(true, Ordering::AcqRel) {
            return;
        }
        let svc = self.clone();
        tauri::async_runtime::spawn(async move {
            // Initial startup sync
            let _ = svc.sync_market(Some(&app), false).await;
            loop {
                let c = svc.cfg.get();
                let mins = if c.realm == "cn" {
                    c.live_price_watchlist.refresh_minutes_cn.max(15)
                } else {
                    c.live_price_watchlist.refresh_minutes_global.max(5)
                };
                tokio::time::sleep(Duration::from_secs(mins as u64 * 60)).await;
                let _ = svc.sync_market(Some(&app), false).await;
            }
        });
    }

    // ------------------------------------------------------------------------
    // Trade2 Live API + Cloud Relay Fallback (`/api/desktop/trade2_relay`)
    // ------------------------------------------------------------------------

    fn currency_to_exalted(cur: &str, amount: f64, market: &MarketUpdatedPayload) -> f64 {
        if !market.available || amount <= 0.0 || market.d2c <= 0.0 { return 0.0; }
        let id = cur.trim().to_ascii_lowercase();
        let name = match id.as_str() {
            "" => return 0.0,
            "divine" | "div" => return amount * market.d2e,
            "exalted" | "ex" => return amount,
            "chaos" | "c" => return amount * market.d2e / market.d2c,
            "mirror" => "Mirror of Kalandra",
            "annul" => "Orb of Annulment",
            "vaal" => "Vaal Orb",
            "regal" => "Regal Orb",
            "alch" => "Orb of Alchemy",
            "chance" => "Orb of Chance",
            _ => "",
        };
        // An unknown currency must not enter the histogram as if it were 1E.
        market.items.iter().find(|it| it["id"] == id || (!name.is_empty() && it["name_en"] == name))
            .filter(|it| it["suppressed"] != true)
            .and_then(|it| it["exalted"].as_f64()).filter(|v| *v > 0.0)
            .map_or(0.0, |v| v * amount)
    }

    async fn request_trade2(
        &self,
        stage: &'static str,
        request: reqwest::RequestBuilder,
        allow_relay: bool,
        via_relay: &mut bool,
        relay_spec: Value,
    ) -> Result<Value, String> {
        // A rejected query, authentication failure or rate limit is not a
        // transport outage. Do not replay those requests through the relay.
        if !*via_relay {
            match request.timeout(Duration::from_secs(10)).send().await {
                Ok(resp) if !allow_relay || !resp.status().is_server_error() => {
                    return trade_response(stage, resp).await;
                }
                Err(e) if !allow_relay => {
                    let reason = if e.is_timeout() { "超时" } else { "连接失败" };
                    return Err(format!("{stage}{reason}，请检查网络后重试。"));
                }
                _ => *via_relay = true,
            }
        }
        let c = self.cfg.get();
        let url = format!("{}/api/desktop/trade2_relay", c.server_url.trim_end_matches('/'));
        let mut req = self.http.post(&url).json(&relay_spec);
        if !c.auth_token.trim().is_empty() {
            let mut auth = HeaderValue::from_str(&format!("Bearer {}", c.auth_token.trim()))
                .map_err(|_| "市集中转登录状态异常，请重新登录。")?;
            auth.set_sensitive(true);
            req = req.header(AUTHORIZATION, auth);
        }
        let resp = req
            .timeout(Duration::from_secs(14))
            .send()
            .await
            .map_err(|_| format!("{stage}中转连接失败，请稍后重试。"))?;
        let context = format!("{stage}中转");
        let status = resp.status().as_u16();
        if !resp.status().is_success() {
            return Err(trade_error(&context, status, &Value::Null));
        }
        let wrapped = resp.json::<Value>().await.map_err(|_| "市集中转响应格式异常。")?;
        relay_payload(&context, wrapped)
    }

    pub async fn execute_trade2_search(&self, params: Value) -> Result<Value, String> {
        // Keep pagination and initial queries on the same IPC error contract.
        Ok(self.trade2_search(params).await.unwrap_or_else(|error| json!({"ok":false, "error":error})))
    }

    async fn trade2_search(&self, params: Value) -> Result<Value, String> {
        let c = self.cfg.get();
        let realm = match params.get("realm").unwrap_or(&Value::Null) {
            Value::Null => c.realm.as_str(),
            input => input.as_str().unwrap_or_default(),
        };
        if !matches!(realm, "global" | "cn") {
            return Err("市集区服无效，请重新选择。".into());
        }
        let is_cn = realm == "cn";
        let league = params
            .get("league")
            .and_then(|v| v.as_str())
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from)
            .unwrap_or_else(|| c.active_league(Some(realm)));
        if matches!(league.as_str(), "" | "." | "..") || league.chars().count() > 100
            || league.chars().any(|c| c.is_control() || matches!(c, '/' | '\\' | '?' | '#'))
        {
            return Err("市集赛季名称无效，请检查当前区服的赛季配置。".into());
        }
        let preset = TradePage::from_params(&params)?;
        let first_page = preset.is_none();
        let cookie = c.active_poesessid(Some(realm));
        let host = if is_cn {
            "https://poe.game.qq.com"
        } else {
            "https://www.pathofexile.com"
        };

        let idx = self.index();
        let mut headers = HeaderMap::new();
        headers.insert(ACCEPT, HeaderValue::from_static("application/json"));
        headers.insert(
            reqwest::header::USER_AGENT,
            HeaderValue::from_str(&format!("PoE2LabOverlay/{APP_VERSION}")).unwrap_or_else(|_| HeaderValue::from_static("PoE2LabOverlay/3.2")),
        );
        if !cookie.is_empty() {
            let mut hv = HeaderValue::from_str(&format!("POESESSID={cookie}"))
                .map_err(|_| "市集登录状态异常，请重新绑定当前区服。")?;
            hv.set_sensitive(true);
            headers.insert(COOKIE, hv);
        }

        let allow_relay = !is_cn && params["price_sample"] != true && c.trade_cloud_fallback
            && params["account"].as_str().is_none_or(|s| s.trim().is_empty());
        let mut via_relay = false;
        let TradePage { qid, total, all_result_ids, ids } = if let Some(page) = preset {
            page
        } else {
            let body = build_trade2_search_payload(&params, realm, idx);
            map_types::validate_search(&params, &body, realm, idx)?;
            let search_url = format!("{host}/api/trade2/search/poe2/{}", urlencoding::encode(&league));
            let search_data = self.request_trade2(
                "官盘搜索", self.http.post(search_url).headers(headers.clone()).json(&body),
                allow_relay, &mut via_relay, json!({"action":"search", "league":league, "body":body}),
            ).await?;
            TradePage::from_search(&search_data)?
        };

        let fetch_data = if ids.is_empty() {
            // Only a validated search with total == 0 can take this branch.
            json!({"result":[]})
        } else {
            let fetch_url = format!("{host}/api/trade2/fetch/{}?query={}&realm=poe2", ids.join(","), urlencoding::encode(&qid));
            self.request_trade2(
                "官盘挂单详情", self.http.get(fetch_url).headers(headers),
                allow_relay, &mut via_relay, json!({"action":"fetch", "query_id":qid, "ids":ids}),
            ).await?
        };

        let entries = trade_entries(&fetch_data, &ids)?;
        let eff = self.build_effective_snapshot(Some(realm));
        let can_convert = eff.available && eff.league.eq_ignore_ascii_case(&league);
        let warning = trade_warning(eff.available && !can_convert, !ids.is_empty() && entries.is_empty());
        let query_category = listing::search_category(&params, idx);
        let mut observe = first_page && can_convert && !via_relay && query_category == "map.tablet";
        let mut rows: Vec<TradeListingRow> = Vec::new();
        for ent in entries {
            let lst = ent.get("listing").unwrap_or(&Value::Null);
            let item = ent.get("item").unwrap_or(&Value::Null);
            if (params["price_sample"] == true || observe) && (
                item["league"].as_str().is_some_and(|v| !v.eq_ignore_ascii_case(&league))
                || item["frameType"].as_u64().is_none()
                || item["stackSize"].as_u64().unwrap_or(1) != 1
            ) {
                observe = false;
                if params["price_sample"] == true { continue; }
            }
            let price = lst.get("price").unwrap_or(&Value::Null);
            let amt = price.get("amount").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let cur = price.get("currency").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let ex_eq = if can_convert { Self::currency_to_exalted(&cur, amt, &eff) } else { 0.0 };
            let div_eq = round_dp(ex_eq / eff.d2e.max(1.0), 2);
            let name_en = item.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let type_en = item["baseType"].as_str()
                .filter(|s| !s.trim().is_empty())
                .or_else(|| item["typeLine"].as_str())
                .unwrap_or("")
                .to_string();
            let acct_obj = lst.get("account").unwrap_or(&Value::Null);
            let account = acct_obj
                .get("name")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let character = acct_obj
                .get("lastCharacterName")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let online_status = match acct_obj.get("online") {
                Some(v) if v.is_object() => {
                    if v.get("status").and_then(|s| s.as_str()) == Some("afk") {
                        "afk".to_string()
                    } else {
                        "online".to_string()
                    }
                }
                Some(v) if v.as_bool() == Some(true) => "online".to_string(),
                _ => "offline".to_string(),
            };
            let icon = item.get("icon").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let fee = lst.get("fee").and_then(|v| v.as_u64()).unwrap_or(0);
            let hideout_token = lst
                .get("hideout_token")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let item_card = extract_listing_item_card(item, idx, is_cn, query_category);
            rows.push(TradeListingRow {
                id: ent.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                account,
                character,
                online_status,
                icon,
                fee,
                is_instant: !hideout_token.is_empty() || fee > 0,
                hideout_token,
                price_amount: amt,
                price_currency: cur,
                exalted_eq: round_dp(ex_eq, 1),
                divine_eq: div_eq,
                indexed: lst.get("indexed").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                suspect: false,
                suspect_reason: String::new(),
                item_name_cn: idx.translate_item_to_cn(&name_en),
                item_type_cn: idx.translate_item_to_cn(&type_en),
                item_name_en: name_en,
                item_type_en: type_en,
                whisper: lst.get("whisper").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                item_card,
            });
        }

        let summary = denoise_and_build_histogram(&mut rows, eff.d2e);
        if observe {
            self.tablet_samples.observe(&params, &eff, &rows, Self::now_secs());
        }
        let portal_url = format!("{host}/trade2/search/poe2/{}/{}", urlencoding::encode(&league), qid);

        Ok(json!({
            "ok": true,
            "realm": realm,
            "league": league,
            "query_id": qid,
            "portal_url": portal_url,
            "warning": warning,
            "total": total,
            "result_ids": all_result_ids,
            "via_relay": via_relay,
            "d2e": if can_convert {eff.d2e} else {0.0},
            "d2c": if can_convert {eff.d2c} else {0.0},
            "listings": rows,
            "summary": summary
        }))
    }

    /// Official PoE2 Async Buyout: sends `POST /api/trade2/whisper` with `hideout_token` to teleport
    /// directly into the seller's hideout merchant (requires bound POESESSID).
    pub async fn teleport_to_hideout(&self, realm: &str, hideout_token: &str) -> Result<Value, String> {
        let token = hideout_token.trim();
        if token.is_empty() {
            return Ok(json!({ "ok": false, "error": "该挂单不包含藏身处直购凭证，请改用复制密语交易" }));
        }
        let c = self.cfg.get();
        let is_cn = realm.eq_ignore_ascii_case("cn");
        let host = if is_cn { "https://poe.game.qq.com" } else { "https://www.pathofexile.com" };
        let cookie = if is_cn { c.cn_poesessid.trim() } else { c.global_poesessid.trim() };
        if cookie.len() < 16 {
            return Ok(json!({
                "ok": false,
                "need_cookie": true,
                "error": "尚未绑定 POESESSID，请先在主窗口顶栏点击「绑定市集」一键登录后即可直接传送至卖家藏身处！"
            }));
        }

        let url = format!("{host}/api/trade2/whisper");
        let mut headers = HeaderMap::new();
        headers.insert(ACCEPT, HeaderValue::from_static("application/json"));
        headers.insert(reqwest::header::CONTENT_TYPE, HeaderValue::from_static("application/json"));
        headers.insert(
            reqwest::header::HeaderName::from_static("x-requested-with"),
            HeaderValue::from_static("XMLHttpRequest"),
        );
        headers.insert(
            reqwest::header::USER_AGENT,
            HeaderValue::from_str(&format!("PoE2LabOverlay/{APP_VERSION}")).unwrap_or_else(|_| HeaderValue::from_static("PoE2LabOverlay/3.2")),
        );
        if let Ok(hv) = HeaderValue::from_str(&format!("POESESSID={cookie}")) {
            headers.insert(COOKIE, hv);
        }

        match self
            .http
            .post(&url)
            .headers(headers)
            .json(&json!({ "token": token }))
            .timeout(Duration::from_secs(10))
            .send()
            .await
        {
            Ok(resp) if resp.status().is_success() => Ok(json!({
                "ok": true,
                "message": "已向游戏发送藏身处传送请求，切回游戏即可直接向卖家商人购买！"
            })),
            Ok(resp) => {
                let code = resp.status().as_u16();
                let hint = match code {
                    401 | 403 => "POESESSID 已过期，请重新点击顶栏一键绑定",
                    404 | 410 => "该装备可能刚刚售出或下架",
                    429 => "操作过快触发限流，请 5 秒后再试",
                    _ => "请确认游戏角色已登录并处于藏身处或城镇",
                };
                Ok(json!({ "ok": false, "error": format!("藏身处传送失败 (HTTP {code})：{hint}") }))
            }
            Err(_) => Ok(json!({ "ok": false, "error": "传送请求网络异常，请检查连接。" })),
        }
    }
}

fn clean_poe_markup_inline(raw: &str) -> String {
    static PIPE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\[[^\]|]+\|([^\]]+)\]").unwrap());
    static BR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\[([^\]]+)\]").unwrap());
    let s = PIPE_RE.replace_all(raw, "$1");
    BR_RE.replace_all(&s, "$1").trim().to_string()
}

fn translate_common_en_mod_fallback(clean: &str) -> String {
    static CHARM_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^has\s+(\d+)\s+charm\s+slots?$").unwrap());
    if let Some(c) = CHARM_RE.captures(clean.trim()) {
        return format!("拥有 {} 个护符栏位", &c[1]);
    }
    clean.to_string()
}

mod listing;

fn extract_listing_item_card(
    item: &Value, idx: &OfflineMarketIndex, is_cn: bool, query_category: &str,
) -> ListingItemCard {
    let frame = item.get("frameType").and_then(|v| v.as_u64()).unwrap_or(0);
    let rarity = match frame {
        0 => "normal",
        1 => "magic",
        2 => "rare",
        3 | 9 => "unique",
        4 => "gem",
        5 => "currency",
        _ => "normal",
    }
    .to_string();
    let trade2_category = listing::category(item, idx, &rarity, query_category);
    let profile = categories::Profile::new(&trade2_category);
    let ilvl = if profile.allows("ilvl") { item["ilvl"].as_u64().unwrap_or(0) as u32 } else { 0 };
    let corrupted = profile.allows("corrupted") && item["corrupted"] == true;
    let craft = profile.allows("craft") && matches!(
        trade2_category.split('.').next(), Some("weapon" | "armour" | "accessory")
    );
    let mut quality = 0u32;
    let mut props: Vec<String> = Vec::new();

    if let Some(ext) = item.get("extended") {
        for (k, lbl) in [
            ("dps", "总DPS"),
            ("pdps", "物DPS"),
            ("edps", "元DPS"),
            ("ar", "护甲"),
            ("ev", "闪避"),
            ("es", "护盾"),
            ("block", "格挡"),
        ] {
            if !profile.allows(k) { continue; }
            if let Some(v) = ext.get(k).and_then(|x| x.as_f64()) {
                if v > 0.0 {
                    let s = if k == "block" {
                        format!("{lbl} {:.0}%", v)
                    } else if v >= 10.0 {
                        format!("{lbl} {:.0}", v)
                    } else {
                        format!("{lbl} {:.1}", v)
                    };
                    props.push(s);
                }
            }
        }
    }

    if let Some(arr) = item.get("properties").and_then(|v| v.as_array()) {
        static NUM_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\d+").unwrap());
        for p in arr {
            let pname = clean_poe_markup_inline(p.get("name").and_then(|v| v.as_str()).unwrap_or(""));
            let pval = p
                .get("values")
                .and_then(|v| v.as_array())
                .and_then(|a| a.first())
                .and_then(|row| row.as_array())
                .and_then(|r| r.first())
                .and_then(|x| x.as_str())
                .unwrap_or("");
            if pval.is_empty() {
                continue;
            }
            let pl = pname.to_lowercase();
            if profile.allows("quality") && (pl.contains("quality") || pl.contains("品质") || pl.contains("品質")) {
                if let Some(m) = NUM_RE.find(pval) {
                    quality = m.as_str().parse().unwrap_or(0);
                }
            } else if profile.allows("spirit") && (pl.contains("spirit") || pl.contains("精魂")) {
                props.push(format!("精魂 {pval}"));
            } else if !profile.allows("waystone") {
                continue;
            } else if pl.contains("item rarity") || pl.contains("物品稀有度") {
                props.push(format!("稀有度 {pval}"));
            } else if pl.contains("pack size") || pl.contains("怪物群") {
                props.push(format!("群规模 {pval}"));
            } else if pl.contains("waystone drop") || pl.contains("引路石掉落") {
                props.push(format!("掉率 {pval}"));
            } else if pl.contains("waystone tier") || pl.contains("引路石阶数") {
                props.push(format!("T{pval}"));
            }
        }
    }

    let sockets = item
        .get("sockets")
        .filter(|_| profile.allows("rune_sockets") || profile.allows("gem_sockets"))
        .and_then(|v| v.as_array())
        .map(|a| a.len() as u32)
        .unwrap_or(0);
    let has_mods = |key: &str| item[key].as_array().is_some_and(|a| !a.is_empty());
    let fractured_item = profile.allows("fractured_item") && (item["fractured"] == true || has_mods("fracturedMods"));
    let desecrated = profile.allows("desecrated") && (item["desecrated"] == true || has_mods("desecratedMods"));
    let sanctified = profile.allows("sanctified") && item["sanctified"] == true;
    let twice_corrupted = profile.allows("twice_corrupted") && item["twiceCorrupted"] == true;
    let (open_prefixes, open_suffixes) = if craft && rarity == "rare" && item["identified"] != false {
        listing::open_slots(item).unzip()
    } else {
        (None, None)
    };

    let mut mod_details: Vec<ListingModDetail> = Vec::new();
    let mut parse_mods = |field: &str, kind: &str| -> Vec<String> {
        if !profile.allows("mods") || (kind == "rune" && !profile.allows("rune_sockets")) {
            return Vec::new();
        }
        let Some(arr) = item.get(field).and_then(|v| v.as_array()) else {
            return Vec::new();
        };
        let mut out_cn: Vec<String> = Vec::new();
        for entry in arr {
            let raw = entry.as_str()
                .or_else(|| entry["description"].as_str().filter(|v| !v.trim().is_empty()))
                .or_else(|| entry["text"].as_str()).unwrap_or("");
            let clean = clean_poe_markup_inline(raw);
            if clean.is_empty() {
                continue;
            }
            let matched = idx.match_item_stat(&clean, kind, &trade2_category, rarity == "unique");
            if matched.is_none() && idx.incompatible_mod(&clean, kind, &trade2_category, rarity == "unique") {
                continue;
            }
            let stat_id = matched.as_ref().map(|(sid, _, _)| sid.clone());
            let cn_str = if is_cn || matches!(&matched, Some((_, _, true)))
                || clean.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                clean.clone()
            } else if let Some((sid, Some(tpl), _)) = &matched {
                let values = idx.variable_text(&clean, sid);
                idx.render_stat_template_cn(tpl, values.as_deref().unwrap_or(&clean))
            } else {
                translate_common_en_mod_fallback(&clean)
            };
            let random = rarity != "unique" && matches!(kind, "explicit" | "fractured" | "desecrated" | "crafted");
            let (affix, tier) = if random {
                let linked = stat_id.as_deref().and_then(|sid| listing::linked_tier(item, entry, kind, sid));
                let side = linked.map(|(side, _)| side.to_string())
                    .or_else(|| stat_id.as_deref().and_then(|sid| categories::affix_side(&trade2_category, sid)))
                    .or_else(|| infer_affix_type(&cn_str, &clean, &trade2_category));
                (side, linked.map(|(_, tier)| tier))
            } else {
                (None, None)
            };
            out_cn.push(cn_str.clone());
            mod_details.push(ListingModDetail {
                cn: cn_str,
                en: clean,
                kind: kind.to_string(),
                affix,
                tier,
                stat_id,
            });
        }
        out_cn
    };

    let enchants = parse_mods("enchantMods", "enchant");
    let implicits = parse_mods("implicitMods", "implicit");
    let fractured = parse_mods("fracturedMods", "fractured");
    let mut explicits = parse_mods("explicitMods", "explicit");
    explicits.extend(parse_mods("desecratedMods", "desecrated"));
    explicits.extend(parse_mods("craftedMods", "crafted"));
    let runes = parse_mods("runeMods", "rune");

    ListingItemCard {
        trade2_category,
        rarity,
        ilvl,
        quality,
        corrupted,
        sockets,
        fractured_item,
        desecrated,
        sanctified,
        twice_corrupted,
        open_prefixes,
        open_suffixes,
        props: props.into_iter().take(6).collect(),
        enchants,
        implicits,
        fractured,
        explicits,
        runes,
        mod_details,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cn_headhunter_params() -> Value {
        json!({
            "realm":"cn", "status":"securable", "sort":"price_asc",
            "item_name":"Headhunter", "item_type":"Heavy Belt", "item_category":"accessory.belt",
            "rarity":"unique", "stat_groups":[]
        })
    }

    #[test]
    fn cn_headhunter_quick_search_uses_localized_unique_and_base() {
        let body = build_trade2_search_payload(&cn_headhunter_params(), "cn", &shared_offline_index());
        assert_eq!(body["query"]["name"], "猎首");
        assert_eq!(body["query"]["type"], "重革腰带");
        assert_eq!(body["query"]["status"]["option"], "securable");
        assert_eq!(body["query"]["filters"]["type_filters"]["filters"]["rarity"]["option"], "unique");
        assert_eq!(body["sort"]["price"], "asc");
    }

    #[tokio::test]
    #[ignore = "opt-in read-only CN trade search using the desktop's normal sign-in"]
    async fn cn_headhunter_readonly_smoke() -> Result<(), String> {
        if std::env::var("POE2LAB_TEST_CN_MARKET").as_deref() != Ok("1") {
            return Err("Read-only market test requires POE2LAB_TEST_CN_MARKET=1".into());
        }
        let service = MarketService::new(ConfigStore::new_default());
        let res = service.trade2_search(cn_headhunter_params()).await?;
        assert!(res["ok"] == true && res["realm"] == "cn" && res["via_relay"] == false);
        let rows = res["listings"].as_array().ok_or("No listings field")?;
        let id_len = res["query_id"].as_str().ok_or("Missing query id")?.len();
        eprintln!("CN search: id_bytes={id_len} first_page_rows={}", rows.len());
        if let Some(rest) = res["result_ids"].as_array().filter(|ids| ids.len() > 10) {
            let next = service.trade2_search(json!({
                "realm":"cn", "query_id":res["query_id"], "league":res["league"],
                "total":res["total"], "fetch_ids":&rest[10..rest.len().min(20)]
            })).await?;
            assert!(next["ok"] == true && next["realm"] == "cn" && next["via_relay"] == false);
            assert!(res["query_id"] == next["query_id"]);
            let page2 = next["listings"].as_array().ok_or("No second page")?;
            assert!(page2.iter().all(|it| !rows.iter().any(|first| it["id"] == first["id"])));
            eprintln!("CN search: second_page_rows={}", page2.len());
        }
        Ok(())
    }

    #[test]
    fn clipboard_strips_our_price_links_and_only_known_stat_prefixes() {
        let raw = concat!(
            "Item Class: Bows\nRarity: Rare\n[1.7D|Storm Fletcher]\n",
            "[<size:24>{<currency>{★2D}}|Gemini Bow]\n--------\nItem Level: 82\n--------\n",
            "<size:21>{<nemesismod>{★收益·18% increased Attack Speed}}\n",
            "☠20%斩杀·⚠增伤速·+89 to maximum Life"
        );
        let item = parse_item_clipboard(raw);
        assert!(item.ok);
        assert_eq!(item.name, "Storm Fletcher");
        assert_eq!(item.base_type, "Gemini Bow");
        assert_eq!(item.trade2_category, "weapon.bow");
        assert!(item.explicits.iter().any(|m| {
            m.stat_id.as_deref() == Some("explicit.stat_210067635") && m.roll_val == Some(18.0)
        }));
        assert!(item.raw_cleaned.ends_with("+89 to maximum Life"));
        assert_eq!(
            strip_all_patch_tags("[2D|引路石（15 阶）]\n--------\n☠禁回复·原文\n★必炸·箱通货·数量 +10%\n⚠试炼·保留"),
            "引路石（15 阶）\n--------\n原文\n数量 +10%\n保留"
        );
        let untouched = "[not a price|Item] (Level 20)\n--------\n★未知·原文\n词缀中⚠试炼·不删";
        assert_eq!(strip_all_patch_tags(untouched), untouched);
    }

    #[test]
    fn trade_pagination_is_bounded_and_does_not_accept_arbitrary_paths() {
        let qid = "a0B_78-q";
        let id = "e1".repeat(32);
        assert!(TradePage::from_params(&json!({})).unwrap().is_none());
        let page = TradePage::from_params(&json!({
            "query_id":qid,"fetch_ids":[id, "abcd_123-x"],"total":23
        })).unwrap().unwrap();
        assert_eq!(page.qid, qid);
        assert_eq!(page.ids.len(), 2);
        assert_eq!(page.total, 23);
        for invalid in [
            json!({"query_id":qid}),
            json!({"fetch_ids":[id]}),
            json!({"query_id":qid,"fetch_ids":[]}),
            json!({"query_id":"../x","fetch_ids":[id]}),
            json!({"query_id":"a".repeat(4097),"fetch_ids":[id]}),
            json!({"query_id":qid,"fetch_ids":["a".repeat(129)]}),
            json!({"query_id":qid,"fetch_ids":[null]}),
            json!({"query_id":qid,"fetch_ids":[id,id]}),
            json!({"query_id":qid,"fetch_ids":["abcde000,abcdef00"]}),
            json!({"query_id":qid,"fetch_ids":["bad/query?id=1"]}),
            json!({"query_id":qid,"fetch_ids":(0..11).map(|n| format!("abcde{n:03}")).collect::<Vec<_>>()})
        ] {
            assert!(TradePage::from_params(&invalid).is_err());
        }
    }

    #[test]
    fn long_trade_query_survives_search_and_fetch_without_relaxing_listing_ids() {
        for length in [129, 198, 4096] {
            let qid = format!("Ab-_{}", "x".repeat(length - 4));
            let ids: Vec<_> = (0..20).map(|n| format!("{n:064x}")).collect();
            let first = TradePage::from_search(&json!({"id":qid,"total":20,"result":ids})).unwrap();
            assert_eq!(first.qid, qid);
            assert_eq!(first.ids, ids[..10]);
            let second = TradePage::from_params(&json!({
                "query_id":first.qid, "fetch_ids":&first.all_result_ids[10..], "total":first.total
            })).unwrap().unwrap();
            assert_eq!(second.qid, qid);
            assert_eq!(second.ids, ids[10..]);
            assert!(TradePage::from_search(&json!({"id":qid,"total":1,"result":[qid]})).is_err());
        }
        for bad in ["x".repeat(4097), "bad/segment".into(), "bad%2Fid".into(), "bad?query".into()] {
            assert!(TradePage::from_search(&json!({"id":bad,"total":0,"result":[]})).is_err());
        }
    }

    #[test]
    fn trade_search_distinguishes_empty_results_from_invalid_responses() {
        let valid = json!({"id":"a1b2c3","total":0,"result":[]});
        assert!(TradePage::from_search(&valid).unwrap().ids.is_empty());
        for invalid in [
            json!({}), json!({"total":0,"result":[]}),
            json!({"id":"abc#bad","total":0,"result":[]}),
            json!({"id":"abc123","total":1,"result":[]}),
            json!({"id":"abc123","total":0}),
            json!({"id":"abc123","result":[]}),
            json!({"id":"abc123","total":1,"result":["../bad-id"]}),
            json!({"id":"abc123","total":0,"result":["valid_id"]}),
        ] {
            assert!(TradePage::from_search(&invalid).is_err());
        }
        let ids: Vec<_> = (0..100).map(|n| format!("abcde{n:03}")).collect();
        let page = TradePage::from_search(&json!({"id":"abc123","total":1200,"result":ids})).unwrap();
        assert_eq!(page.ids, ids[..10]);
        assert_eq!(page.all_result_ids, ids[..50]);
        let response = json!({"result":[null, {"id":"abcde003", "item":{}, "listing":{}}]});
        assert_eq!(trade_entries(&response, &page.ids).unwrap().len(), 1);
        assert!(trade_entries(&json!({"result":[]}), &page.ids).unwrap().is_empty());
        for invalid in [
            json!({}), json!({"result":"bad"}),
            json!({"result":[{"id":"abcde003"}]}),
            json!({"result":[{"id":"wrong-id","item":{},"listing":{}}]}),
        ] {
            assert!(trade_entries(&invalid, &page.ids).is_err());
        }
        assert!(trade_warning(false, false).is_empty());
        assert!(trade_warning(true, false).contains("赛季不一致"));
        assert!(trade_warning(false, true).contains("下架"));
    }

    #[test]
    fn trade_failures_retain_status_and_never_echo_untrusted_details() {
        let msg = json!({"error":{"message":"Invalid league https://test.invalid/?account=PRIVATE&token=SECRET"}});
        for err in [
            trade_payload("搜索", 400, msg.clone()).unwrap_err(),
            trade_payload("搜索", 200, msg.clone()).unwrap_err(),
            relay_payload("搜索中转", json!({"ok":false,"status":400,"data":msg})).unwrap_err(),
        ] {
            assert!(err.contains("赛季"));
            assert!(!err.contains("https:") && !err.contains("SECRET") && !err.contains("PRIVATE"));
        }
        for status in [401, 403, 404, 429, 502] {
            let err = trade_payload("挂单详情", status, Value::Null).unwrap_err();
            assert!(err.contains(&status.to_string()) && err.contains("详情"));
        }
        assert!(trade_payload("挂单详情", 200, Value::Null).is_err());
        assert!(relay_payload("中转", json!({})).is_err());
        assert!(relay_payload("中转", json!({"status":200})).is_err());
        assert!(relay_payload("中转", json!({"status":200,"ok":false,"data":{}})).is_err());
        let good = json!({"result":[]});
        assert_eq!(relay_payload("中转", json!({"status":200,"ok":true,"data":good})).unwrap(), good);
    }

    #[test]
    fn category_selection_and_gem_properties_are_specific() {
        for (name, cat) in [
            ("Crossbows", "weapon.crossbow"), ("十字弓", "weapon.crossbow"),
            ("Quarterstaves", "weapon.warstaff"), ("Body Armours", "armour.chest"),
            ("Jewels", "jewel"), ("Support Gems", "gem.supportgem"),
            ("技能宝石", "gem.activegem"), ("精魂宝石", "gem.metagem"),
        ] {
            assert_eq!(infer_trade2_category(name, ""), cat);
        }
        let gem = parse_item_clipboard("Item Class: Skill Gems\nRarity: Gem\nFireball\n--------\nLevel: 19 (Max)\nQuality: +20%\nSupport Sockets: 5\n--------\nRequirements:\nLevel: 78\n--------\nDeals 100-200 Fire Damage");
        assert_eq!(gem.trade2_category, "gem.activegem");
        assert_eq!((gem.gem_level, gem.quality, gem.sockets), (19, 20, 5));
        assert!(gem.explicits.is_empty());
        let gem = parse_item_clipboard("物品类别：辅助宝石\n稀有度：宝石\n连锁\n--------\n等级：3\n--------\n需求：\n等级：60");
        assert_eq!(gem.gem_level, 3);
        let uncut = parse_item_clipboard("物品类别：可堆叠通货\n稀有度：通货\n未切割的精魂宝石（等级 20）");
        assert_eq!((uncut.trade2_category.as_str(), uncut.gem_level), ("gem", 20));
        assert!(!parse_item_clipboard("not item text").ok);
        assert!(detect_canonical_tablet("Unknown Tablet", "").is_none());
        let idx = shared_offline_index();
        assert!(idx.suggest_items("Crossbow", 10, "weapon.bow").is_empty());
        let rows = idx.suggest_items("Crossbow", 10, "weapon.crossbow");
        assert!(!rows.is_empty() && rows.iter().all(|r| r["category"] == "weapon.crossbow"));
        assert!(idx.suggest_stats("uses remaining", 5, "category:weapon.bow").is_empty());
        assert!(!idx.suggest_stats("uses remaining", 5, "category:map.tablet").is_empty());
        assert!(idx.suggest_stats("移速", 5, "category:gem.activegem").is_empty());
    }

    #[test]
    fn trade_filters_drop_incompatible_category_state() {
        let idx = shared_offline_index();
        let query = |cat: &str| build_trade2_search_payload(&json!({
            "category": cat, "sort": "dps_desc", "rarity":"rare", "ilvl_min":80,
            "dps_min":400, "es_min":120, "spirit_min":40, "rune_sockets_min":2,
            "gem_level_min":18, "gem_sockets_min":4, "quality_min":20, "map_tier_min":14,
            "map_iir_min":25, "stack_size_min":12, "corrupted":"true", "price_max":25,
            "stat_groups":[{"type":"and","filters":[{"id":"pseudo.pseudo_number_of_uses_remaining","min":6}]}]
        }), "global", &idx);
        let gem = query("gem.activegem");
        let f = &gem["query"]["filters"];
        assert_eq!(f["misc_filters"]["filters"]["gem_level"]["min"], 18.0);
        assert_eq!(f["misc_filters"]["filters"]["gem_sockets"]["min"], 4.0);
        assert_eq!(f["type_filters"]["filters"]["quality"]["min"], 20.0);
        assert!(f["type_filters"]["filters"].get("ilvl").is_none());
        assert!(f.get("equipment_filters").is_none() && f.get("map_filters").is_none());
        assert_eq!(gem["query"]["stats"][0]["filters"], json!([]));
        assert_eq!(gem["sort"], json!({"price":"asc"}));
        assert_eq!(query("weapon.crossbow")["query"]["filters"]["equipment_filters"]["filters"], json!({"dps":{"min":400.0},"rune_sockets":{"min":2.0}}));
        assert_eq!(query("armour.gloves")["query"]["filters"]["equipment_filters"]["filters"], json!({"es":{"min":120.0},"rune_sockets":{"min":2.0}}));
        assert!(query("jewel")["query"]["filters"].get("equipment_filters").is_none());
        assert_eq!(query("map.waystone")["query"]["filters"]["map_filters"]["filters"]["map_tier"]["min"], 14.0);
        let tablet = query("map.tablet");
        assert!(tablet["query"]["filters"].get("map_filters").is_none());
        assert_eq!(tablet["query"]["stats"][0]["filters"][0]["value"]["min"], 6.0);
        assert_eq!(query("currency")["query"]["filters"]["misc_filters"]["filters"], json!({"stack_size":{"min":12.0}}));
    }

    #[test]
    fn trade_currency_conversion_requires_a_real_quote() {
        let tmp = tempfile::tempdir().unwrap();
        let svc = MarketService::from_cache(ConfigStore::from_path(tmp.path().join("cfg.json")), json!({
            "cn_live": {
                "provider":"cn_live_api", "available":true, "league":"CN",
                "rates":{"divine_to_exalted":300, "divine_to_chaos":25},
                "items":[{"name_en":"Orb of Annulment", "exalted":75.25}]
            }
        }));
        let cn = svc.build_effective_snapshot(Some("cn"));
        let gl = svc.build_effective_snapshot(Some("global"));
        assert_eq!(MarketService::currency_to_exalted("annul", 2.0, &cn), 150.5);
        assert_eq!(MarketService::currency_to_exalted("chaos", 2.0, &cn), 24.0);
        assert_eq!(MarketService::currency_to_exalted("mirror", 1.0, &cn), 0.0);
        assert_eq!(MarketService::currency_to_exalted("unknown", 4.0, &cn), 0.0);
        assert_eq!(MarketService::currency_to_exalted("annul", 2.0, &gl), 0.0);
    }

    #[test]
    fn price_bases_require_whole_names_and_cover_all_waystones_and_tablets() {
        for n in 1..=16 {
            let expected = format!("Waystone (Tier {n})");
            for name in [expected.clone(), format!("T{n}"), format!("t{n} 引路石"),
                format!("Tier {n} Waystone"), format!("引路石（ {n} 阶）"),
                format!("換界石（階級 {n}）"), format!("第{n}階換界石"), format!("引路石（阶位 {n}）")] {
                assert_eq!(canonical_price_base(&name).as_deref(), Some(expected.as_str()), "{name}");
            }
        }
        for (kind, cn, tc) in [
            ("Breach", "裂隙石板", "裂痕先驅碑牌"),
            ("Ritual", "驱灵仪式石板", "儀式碑牌"),
            ("Delirium", "惊悸迷雾石板", "譫妄先驅石板"),
            ("Expedition", "先祖秘藏石板", "探險碑牌"),
            ("Overseer", "霸主石板", "總督碑牌"),
            ("Irradiated", "能量辐照石板", "輻照碑牌"),
            ("Abyss", "深渊石板", "深淵碑牌"),
            ("Temple", "神庙石板", "瓦爾神廟先驅碑牌"),
        ] {
            let expected = format!("{kind} Tablet");
            for name in [cn, tc, &expected, &format!("{kind} Precursor Tablet")] {
                assert_eq!(canonical_price_base(name).as_deref(), Some(expected.as_str()), "{name}");
            }
        }
        for invalid in ["T0", "T17", "T150", "T1.5", "T150引路石", "150阶引路石",
            "Waystone (Tier 150)", "引路石（15阶）掉落率", "引路石掉落几率提高 15%",
            "Waystone Tier 15 Drop Chance", "Breach Tablet of Plenty", "裂隙石板剩余次数",
            "信念的自由 · 祭祀碑牌", "Cruel Hegemony", "Unknown Tablet"] {
            assert_eq!(canonical_price_base(invalid), None, "{invalid}");
        }
    }

    #[test]
    fn custom_base_keys_are_realm_local_and_one_winner_controls_all_aliases() {
        let tmp = tempfile::tempdir().unwrap();
        let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
        cfg.update_patch(json!({"price_patch_options":{"custom_prices":{"cn":{
            "enabled":true, "items":{
                "Waystone (Tier 15)":{"value":9,"updated_at":7},
                "T15引路石":{"value":0,"updated_at":7},
                "T16":{"value":0,"updated_at":1},
                "換界石（階級 16）":{"value":2,"unit":"C","updated_at":2},
                "裂隙碑牌":{"value":2,"unit":"D"},
                "深淵先驅石板":{"value":0}
            }
        }}}})).unwrap();
        let svc = MarketService::from_cache(cfg, json!({
            "source":"poe.ninja", "league":"GL",
            "rates":{"divine_to_exalted":200,"divine_to_chaos":20},
            "items":[{"name_en":"Breach Tablet","exalted":11}],
            "cn_live":{"available":true,"provider":"cn_live_api","league":"CN",
                "rates":{"divine_to_exalted":300,"divine_to_chaos":25},
                "items":[
                    {"name_en":"Breach Precursor Tablet","name_cn":"裂隙石板","exalted":99},
                    {"name_cn":"引路石（ 15 阶）","exalted":44,"aliases":["T15","T16"]},
                    {"name_en":"Wraeclast Besieged","api_type":"UniqueTablets",
                        "aliases":["Breach Tablet"],"exalted":55},
                    {"name_cn":"神廟碑牌","exalted":15}
                ]}
        }));
        let cn = svc.patch_snapshot("cn").0;
        assert_eq!(cn.items.len(), 6);
        let find = |name: &str| cn.items.iter().find(|it| it["name_en"] == name).unwrap();
        assert_eq!(find("Breach Tablet")["exalted"], 600.0);
        assert_eq!(find("Wraeclast Besieged")["exalted"], 55.0);
        assert_eq!(find("Wraeclast Besieged")["aliases"], json!([]));
        assert_eq!(find("Temple Tablet")["exalted"], 15.0);
        assert_eq!(find("Waystone (Tier 15)")["suppressed"], true);
        assert!(!find("Waystone (Tier 15)")["aliases"].as_array().unwrap().contains(&json!("T16")));
        assert_eq!(find("Waystone (Tier 16)")["exalted"], 24.0);
        assert_eq!(find("Abyss Tablet")["suppressed"], true);
        let gl = svc.patch_snapshot("global").0;
        assert_eq!(gl.items.len(), 1);
        assert_eq!(gl.items[0]["exalted"], 11.0);
    }

    #[test]
    fn custom_4_layer_cn_pricing_priority() {
        let mut cp = RealmCustomPrices {
            enabled: true,
            de_rate: 220.0,
            dc_rate: 70.0,
            global_mult: 1.1,
            ..Default::default()
        };
        cp.category_mults.insert("Omen".to_string(), 1.5);
        cp.items.insert(
            "Omen of Whittling".to_string(),
            CustomPriceItemEntry {
                value: 3.5,
                unit: "D".to_string(),
                name_cn: "消减预兆".to_string(),
                name_en: "Omen of Whittling".to_string(),
                ..Default::default()
            },
        );
        cp.items.insert(
            "Scroll of Wisdom".to_string(),
            CustomPriceItemEntry {
                value: 0.0,
                unit: "E".to_string(),
                name_cn: "知识卷轴".to_string(),
                name_en: "Scroll of Wisdom".to_string(),
                ..Default::default()
            },
        );

        // Layer 1: fixed item override (matches even by Chinese name!)
        let r1 = resolve_item_price_with_custom("Omen of Whittling", "消减预兆", "Omen", 2.0, 360.0, 180.0, 60.0, &cp, 0.0, 1.0);
        assert_eq!(r1.source, "custom_item");
        assert!((r1.divine - 3.5).abs() < 1e-4);
        assert!((r1.exalted - 770.0).abs() < 0.1);

        // Layer 1: zero value = suppressed
        let r0 = resolve_item_price_with_custom("Scroll of Wisdom", "知识卷轴", "Currency", 0.01, 1.0, 180.0, 60.0, &cp, 0.0, 1.0);
        assert!(r0.suppressed && r0.is_zero_override);

        // Layer 2: category multiplier (1.5 * global 1.1 = 1.65x of 2.0D = 3.3D)
        let r2 = resolve_item_price_with_custom("Omen of Light", "光明预兆", "Omen", 2.0, 360.0, 180.0, 60.0, &cp, 0.0, 1.0);
        assert_eq!(r2.source, "custom_category");
        assert!((r2.divine - 3.3).abs() < 1e-4);

        // Layer 3: custom rate + global multiplier (1.1x of 1.0D = 1.1D at 220 E/D = 242 E)
        let r3 = resolve_item_price_with_custom("Fracturing Orb", "破裂宝珠", "Currency", 1.0, 180.0, 180.0, 60.0, &cp, 0.0, 1.0);
        assert_eq!(r3.source, "custom_rate");
        assert!((r3.divine - 1.1).abs() < 1e-4);
        assert!((r3.exalted - 242.0).abs() < 0.1);

        // Layer 4: disabled custom pricing falls back to live server reference
        let off = RealmCustomPrices { enabled: false, ..Default::default() };
        let r4 = resolve_item_price_with_custom("Fracturing Orb", "破裂宝珠", "Currency", 1.0, 180.0, 180.0, 60.0, &off, 0.0, 1.0);
        assert_eq!(r4.source, "global_ref");
        assert!(!r4.is_custom);
        assert!((r4.exalted - 180.0).abs() < 0.1);
    }

    #[test]
    fn item_parser_handles_patch_tags_en_weapon_waystone_tablet_and_affinity() {
        // 1) EN Weapon with patch tags `◆`, `[L1]`, `=1.5D`
        let bow = r#"Item Class: Bows
Rarity: Rare
◆ [L1] Gale Needle =1.5D
[3.2D] Dualstring Bow
--------
Quality: +20% (augmented)
Physical Damage: 120-240 (augmented)
Elemental Damage: 40-80 (augmented)
Critical Hit Chance: 6.50%
Attacks per Second: 1.50 (augmented)
--------
Sockets: S S
--------
Item Level: 82
--------
Bow Attacks fire an additional Arrow (implicit)
--------
{ Prefix Modifier "Merciless" (Tier: 1) }
175% increased Physical Damage (fractured)
+4 to Level of all Projectile Skills [T1·核心]
--------
Corrupted"#;

        let p_bow = parse_item_clipboard(bow);
        assert!(p_bow.ok);
        assert_eq!(p_bow.name, "Gale Needle");
        assert_eq!(p_bow.base_type, "Dualstring Bow");
        assert_eq!(p_bow.trade2_category, "weapon.bow");
        assert_eq!(p_bow.ilvl, 82);
        assert_eq!(p_bow.quality, 20);
        assert_eq!(p_bow.sockets, 2);
        assert!(p_bow.corrupted);
        assert!((p_bow.local_stats.pdps - 270.0).abs() < 0.2);
        assert!((p_bow.local_stats.edps - 90.0).abs() < 0.2);
        assert!((p_bow.local_stats.total_dps - 360.0).abs() < 0.2);
        assert_eq!(p_bow.implicits.len(), 1);
        assert_eq!(p_bow.fractured.len(), 1);
        assert_eq!(p_bow.explicits.len(), 2);
        assert_eq!(p_bow.explicits[1].clean, "+4 to Level of all Projectile Skills");
        // Verify real Trade2 stat_id resolution (not None!) for regular EN mods!
        assert!(p_bow.explicits[0].stat_id.is_some(), "Physical Damage mod must resolve to Trade2 stat_id");
        assert!(p_bow.explicits[1].stat_id.is_some(), "+Projectile Skills mod must resolve to Trade2 stat_id");

        // 1b) CN Rare Gloves with +2 Melee Skills & Max Life -> must resolve real stat_ids AND base_type_en!
        let cn_gloves = r#"物品类别: 手套
稀 有 度: 稀有
暗影之握
精良护手
--------
物品等级: 82
--------
所有近战技能的等级 +2
+88 最大生命
+38% 闪电抗性"#;
        let p_gl = parse_item_clipboard(cn_gloves);
        assert!(p_gl.ok);
        assert_eq!(p_gl.trade2_category, "armour.gloves");
        let matched_cnt = p_gl.explicits.iter().filter(|m| m.stat_id.is_some()).count();
        assert!(matched_cnt >= 2, "CN rare gloves mods must resolve to real Trade2 stat_ids (got {matched_cnt})");

        // 1c) Verify `name`/`type` aliases & CN->EN translation in build_trade2_search_payload
        let idx_check = shared_offline_index();
        let hh_payload = build_trade2_search_payload(&json!({ "name": "猎首", "type": "重革腰带" }), "global", &idx_check);
        assert_eq!(hh_payload["query"]["name"], "Headhunter");
        assert_eq!(hh_payload["query"]["type"], "Heavy Belt");

        // 2) CN Waystone with 4 core stats + preserved `(15 阶)`
        let ws = r#"物品类别: 引路石
稀 有 度: 稀有
◆ 绝望疆域 =8E
引路石（15 阶）
--------
引路石阶数: 15
物品稀有度: +84% (augmented)
怪物群规模: +36% (augmented)
稀有怪物: +42% (augmented)
引路石掉落几率: +245% (augmented)
复活次数: 3
--------
物品等级: 80"#;

        let p_ws = parse_item_clipboard(ws);
        assert!(p_ws.ok);
        assert_eq!(p_ws.trade2_category, "map.waystone");
        assert_eq!(p_ws.waystone_tier, 15);
        assert_eq!(p_ws.waystone_stats.iir, 84);
        assert_eq!(p_ws.waystone_stats.packsize, 36);
        assert_eq!(p_ws.waystone_stats.rare_monsters, 42);
        assert_eq!(p_ws.waystone_stats.drop_chance, 245);
        assert_eq!(p_ws.waystone_stats.revives, Some(3));

        // 3) Tablet with Uses Remaining + canonical detection
        let tab = r#"Item Class: Tablets
Rarity: Magic
[15E] Abundant Breach Tablet of the Crowd =15E
--------
Uses Remaining: 10
--------
7% increased Quantity of Items found in your Maps"#;

        let p_tab = parse_item_clipboard(tab);
        assert!(p_tab.ok);
        assert_eq!(p_tab.trade2_category, "map.tablet");
        assert_eq!(p_tab.tablet_uses, 10);
        assert_eq!(p_tab.tablet_canonical_en.as_deref(), Some("Breach Tablet"));
        assert_eq!(p_tab.tablet_canonical_cn.as_deref(), Some("裂隙碑牌"));

        // 4) 97 Pale Sovereign Affinity lookup
        let aff = r#"Item Class: Jewels
Rarity: Unique
Pale Sovereign's Demand
Diamond
--------
Grants Lesser Molten Affinity"#;
        let p_aff = parse_item_clipboard(aff);
        assert!(p_aff.ok);
        assert!(!AFFINITY_DB.is_empty(), "affinity_data.json should load 97 entries");
        assert_eq!(AFFINITY_DB.len(), 97);
        assert_eq!(p_aff.affinities.len(), 1);
        assert_eq!(p_aff.affinities[0].stat_id, "explicit.stat_1867001943|1");
    }

    #[test]
    fn offline_market_search_supports_all_six_operators_and_cn_autocomplete() {
        let idx = OfflineMarketIndex::load();
        assert!(idx.items.len() > 1000, "trade2_items_map.json should load");
        assert!(idx.stats.len() > 1000, "trade2_stats_map.json should load");

        let item_hits = idx.suggest_items("猎首", 5, "");
        assert!(!item_hits.is_empty());
        assert_eq!(item_hits[0]["name"], "Headhunter");

        let stat_hits = idx.suggest_stats("移速", 5, "");
        assert!(!stat_hits.is_empty());

        let payload = build_trade2_search_payload(
            &json!({
                "category": "armour.boots",
                "rarity": "rare",
                "sort": "statgroup_0_desc",
                "stat_groups": [
                    { "type": "and", "filters": [{ "id": "explicit.stat_2250533757", "min": 35 }] },
                    { "type": "not", "filters": [{ "id": "explicit.stat_3299347043" }] },
                    { "type": "if", "filters": [{ "id": "explicit.stat_1050105434", "min": 10 }] },
                    { "type": "count", "min": 2, "filters": [
                        { "id": "explicit.stat_3372524247", "min": 30 },
                        { "id": "explicit.stat_1671376347", "min": 30 }
                    ] },
                    { "type": "weight", "min": 100, "filters": [
                        { "id": "pseudo.pseudo_total_life", "weight": 1.5 }
                    ] },
                    { "type": "weight2", "min": 80, "filters": [
                        { "id": "pseudo.pseudo_total_elemental_resistance", "weight": 2.0 }
                    ] }
                ]
            }),
            "global",
            &idx,
        );

        let groups = payload["query"]["stats"].as_array().unwrap();
        let types: Vec<&str> = groups.iter().map(|g| g["type"].as_str().unwrap()).collect();
        assert_eq!(types, vec!["and", "not", "if", "count", "weight", "weight2"]);
        assert_eq!(groups[4]["filters"][0]["value"]["weight"], 1.5);
        assert_eq!(groups[5]["filters"][0]["value"]["weight"], 2.0);
        assert_eq!(payload["sort"]["statgroup.0"], "desc");
    }

    #[test]
    fn denoise_rejects_price_fixers_and_builds_5_bar_histogram() {
        let mut rows: Vec<TradeListingRow> = vec![
            // Price fixer with 2 underpriced listings
            ("fixer", 20.0), ("fixer", 25.0),
            // Real market cluster around 180-260 E
            ("s1", 180.0), ("s2", 190.0), ("s3", 200.0),
            ("s4", 210.0), ("s5", 220.0), ("s6", 240.0), ("s7", 260.0),
        ]
        .into_iter()
        .enumerate()
        .map(|(i, (acct, ex))| TradeListingRow {
            id: format!("id_{i}"),
            account: acct.to_string(),
            price_amount: ex,
            price_currency: "exalted".to_string(),
            exalted_eq: ex,
            divine_eq: ex / 180.0,
            indexed: String::new(),
            is_instant: true,
            suspect: false,
            suspect_reason: String::new(),
            item_name_cn: String::new(),
            item_type_cn: String::new(),
            item_name_en: String::new(),
            item_type_en: String::new(),
            whisper: String::new(),
            item_card: ListingItemCard::default(),
            ..Default::default()
        })
        .collect();

        let summary = denoise_and_build_histogram(&mut rows, 180.0);
        assert_eq!(summary.suspect_count, 2);
        assert!(rows[0].suspect && rows[1].suspect);
        assert_eq!(summary.histogram.len(), 5);
        assert!(summary.fair_min_ex >= 180.0);
        assert!(summary.sell_fast.is_some());
        assert!(summary.sell_normal.is_some());
        assert!(summary.sell_patient.is_some());
    }

    #[test]
    fn gloves_global_vs_weapon_local_stat_id_and_skill_grade() {
        let gloves = parse_item_clipboard(
            "物品类别: 手套\n稀 有 度: 稀有\n血脉之握\n精铸护手\n--------\n物品等级: 82\n--------\n所有近战技能的等级 +2\n攻击速度提高 16%\n+88 最大生命",
        );
        assert!(gloves.ok);
        let melee = gloves.explicits.iter().find(|m| m.clean.contains("近战技能")).unwrap();
        assert_eq!(melee.value_grade, "S", "melee skill level +2 must be grade S");
        assert!(melee.stat_id.is_some());

        let as_glove = gloves.explicits.iter().find(|m| m.clean.contains("攻击速度")).unwrap();
        assert_eq!(
            as_glove.stat_id.as_deref(),
            Some("explicit.stat_681332047"),
            "gloves attack speed must map to GLOBAL stat_681332047, not weapon local stat_210067635"
        );

        let bow = parse_item_clipboard(
            "Item Class: Bows\nRarity: Rare\nStorm Fletcher\nGemini Bow\n--------\nItem Level: 82\n--------\n18% increased Attack Speed",
        );
        let as_bow = bow.explicits.iter().find(|m| m.clean.contains("Attack Speed")).unwrap();
        assert_eq!(
            as_bow.stat_id.as_deref(),
            Some("explicit.stat_210067635"),
            "bow attack speed must map to LOCAL WEAPON stat_210067635"
        );
    }

    #[test]
    fn cn_live_rates_and_items_override_global_and_charm_slot_translates() {
        assert_eq!(
            translate_common_en_mod_fallback("Has 2 Charm Slots"),
            "拥有 2 个护符栏位"
        );

        let tmp_cfg = std::env::temp_dir().join("poe2lab_test_cn_live_cfg.json");
        let _ = std::fs::remove_file(&tmp_cfg);
        let cfg = ConfigStore::from_path(tmp_cfg.clone());
        let svc = MarketService::new(cfg);
        *svc.raw_market.write().unwrap() = json!({
            "source":"poe.ninja/poe2",
            "league":"Conquerors of Wraeclast",
            "rates": { "divine_to_exalted": 297.53, "divine_to_chaos": 25.47 },
            "items": [
                { "name_en": "Divine Orb", "name_cn": "神圣石", "category": "Currency", "divine": 1.0, "chaos": 25.47, "exalted": 297.53 },
                { "name_en": "Chaos Orb", "name_cn": "混沌石", "category": "Currency", "divine": 0.039, "chaos": 1.0, "exalted": 11.68 },
                { "name_en": "Headhunter", "name_cn": "猎首", "category": "Unique", "divine": 269.0, "chaos": 6851.0, "exalted": 80035.0 }
            ],
            "cn_live": {
                "provider": "cn_live_api",
                "available": true,
                "league": "瓦尔克拉斯征服者",
                "rates": { "divine_to_exalted": 494.97, "divine_to_chaos": 18.76, "chaos_to_exalted": 26.39 },
                "items": [
                    { "name_en": "Divine Orb", "name_cn": "神圣石", "category": "Currency", "divine": 1.0, "chaos": 18.76, "exalted": 494.97 },
                    { "name_en": "Chaos Orb", "name_cn": "混沌石", "category": "Currency", "divine": 0.0533, "chaos": 1.0, "exalted": 26.39 },
                    { "name_en": "Headhunter", "name_cn": "猎首", "category": "Unique", "divine": 310.0, "chaos": 5815.6, "exalted": 153440.7 }
                ]
            }
        });

        let cn_snap = svc.build_effective_snapshot(Some("cn"));
        assert!((cn_snap.d2e - 494.97).abs() < 0.1, "CN d2e should use cn_live 494.97, got {}", cn_snap.d2e);
        assert!((cn_snap.d2c - 18.76).abs() < 0.1, "CN d2c should use cn_live 18.76, got {}", cn_snap.d2c);
        let hh_cn = cn_snap.items.iter().find(|x| x["name_en"] == "Headhunter").unwrap();
        assert_eq!(hh_cn["price_source"], "cn_live");
        assert!((hh_cn["divine"].as_f64().unwrap() - 310.0).abs() < 0.1);

        let gl_snap = svc.build_effective_snapshot(Some("global"));
        assert!((gl_snap.d2e - 297.53).abs() < 0.1, "Global d2e should stay 297.53, got {}", gl_snap.d2e);
    }
}
