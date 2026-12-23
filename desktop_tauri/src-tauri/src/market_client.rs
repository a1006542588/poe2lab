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
    static PATS: Lazy<Vec<Regex>> = Lazy::new(|| {
        vec![
            Regex::new(r"(?i)waystone\s*(?:\(\s*)?tier\s*(\d{1,2})\s*\)?").unwrap(),
            Regex::new(r"(?i)(?:引路石|换界石|換界石)\s*(?:[\(（]\s*)?(?:第?\s*)?(?:阶级|階級)?\s*(\d{1,2})\s*[阶階]?\s*[\)）]?").unwrap(),
            Regex::new(r"(\d{1,2})\s*[阶階]\s*(?:引路石|换界石|換界石)").unwrap(),
            Regex::new(r"(?i)^t\s*(\d{1,2})$").unwrap(),
        ]
    });
    let s = name.trim();
    if s.is_empty() {
        return None;
    }
    for pat in PATS.iter() {
        if let Some(c) = pat.captures(s) {
            if let Some(n) = c.get(1).and_then(|m| m.as_str().parse::<u32>().ok()) {
                if (1..=16).contains(&n) {
                    return Some(n);
                }
            }
        }
    }
    None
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
        &["Breach Tablet", "裂隙先驱碑牌", "裂隙碑牌", "裂隙石板"],
        &["Ritual Tablet", "仪式先驱碑牌", "仪式碑牌", "祭祀碑牌", "祭祀先驱碑牌"],
        &["Delirium Tablet", "惊悸先驱碑牌", "迷雾碑牌", "谵妄碑牌", "惊悸碑牌"],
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
    waystone_tier: HashMap<u32, (&'a str, &'a CustomPriceItemEntry)>,
}

impl<'a> CustomItemsIndex<'a> {
    pub fn build(items: &'a HashMap<String, CustomPriceItemEntry>) -> Self {
        let mut exact = HashMap::new();
        let mut lower = HashMap::new();
        let mut norm = HashMap::new();
        let mut waystone_tier = HashMap::new();

        for (k, entry) in items {
            let pair = (k.as_str(), entry);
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
                if let Some(t) = parse_waystone_tier(c) {
                    waystone_tier.entry(t).or_insert(pair);
                }
            }
        }
        Self { exact, lower, norm, waystone_tier }
    }

    pub fn lookup(&self, names: &[&str]) -> Option<(&'a str, &'a CustomPriceItemEntry)> {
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
        for &nm in &clean {
            if let Some(tier) = parse_waystone_tier(nm) {
                if let Some(&hit) = self.waystone_tier.get(&tier) {
                    return Some(hit);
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
    (round_dp(div_v, 4), round_dp(ch_v, 2), round_dp(ex_v, 2), false)
}

pub fn resolve_effective_custom_rates(
    intl_de: f64,
    intl_dc: f64,
    cp: &RealmCustomPrices,
    legacy_cn_de: f64,
) -> (f64, f64, bool) {
    let base_de = if intl_de > 1.0 { intl_de } else { 180.0 };
    let base_dc = if intl_dc > 1.0 { intl_dc } else { 60.0 };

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
    let base_de = if intl_de > 1.0 { intl_de } else { 180.0 };
    let base_dc = if intl_dc > 1.0 { intl_dc } else { 60.0 };
    let rd = if raw_div > 0.0 {
        raw_div
    } else if raw_ex > 0.0 {
        raw_ex / base_de
    } else {
        0.0
    };

    if !cp.enabled {
        let eff_ex = if raw_ex > 0.0 { raw_ex } else { rd * base_de };
        return ResolvedItemPrice {
            divine: round_dp(rd, 4),
            chaos: round_dp(rd * base_dc, 2),
            exalted: round_dp(eff_ex, 2),
            source: "global_ref".to_string(),
            is_custom: false,
            suppressed: false,
            is_zero_override: false,
            d2e: round_dp(base_de, 4),
            d2c: round_dp(base_dc, 4),
        };
    }

    let idx = CustomItemsIndex::build(&cp.items);
    let (d2e, d2c, is_custom_rate) = resolve_effective_custom_rates(base_de, base_dc, cp, legacy_cn_de);

    // Layer 1: Per-item fixed override
    if let Some((_, entry)) = idx.lookup(&[item_en, item_cn]) {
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
                .find(|(k, _)| k.eq_ignore_ascii_case(category) || normalize_price_item_key(k) == cat_nk)
                .map(|(_, &v)| v)
        });
        if let Some(cm) = cat_mult {
            let cm_c = cm.clamp(MIN_MULT, MAX_MULT);
            if (cm_c - 1.0).abs() > 1e-6 {
                let eff_div = rd * cm_c * g_mult;
                return ResolvedItemPrice {
                    divine: round_dp(eff_div, 4),
                    chaos: round_dp(eff_div * d2c, 2),
                    exalted: round_dp(eff_div * d2e, 2),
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
            exalted: round_dp(eff_ex, 2),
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
        exalted: round_dp(eff_ex, 2),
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
    /// "implicit" | "explicit" | "fractured" | "enchant" | "desecrated" | "rune"
    pub kind: String,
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
        Lazy::new(|| Regex::new(r"<[a-zA-Z0-9_:(),\-\s]+>\{\{?(.*?)\}?\}").unwrap());
    static UNPAIRED_ANGLE_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"<[a-zA-Z][a-zA-Z0-9_:(),\-\s/\.]{0,60}>").unwrap());
    static LEAD_DECOR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^[◆★✦●▪▫•♦❖◈]+\s*").unwrap());
    static HDR_TP_PREF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^【[^】]{1,24}】\s*").unwrap());
    static HDR_BRACKET_PREF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^\[[^\[\]|]{1,40}\]\s*").unwrap());
    static HDR_EQUALS_SUFF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s*=[^=\[\]|]{1,40}$").unwrap());
    static HDR_BRACKET_SUFF_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s*\[[^\[\]|]{1,40}\]$").unwrap());
    static HDR_TP_SUFF_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"(?i)(?:\s*[\(（]\s*<?\d+(?:\.\d+)?[DCE]\s*[\)）]|\s*【[^】]{1,24}】)$").unwrap());
    static CSD_BADGE_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\s*\[(?:T[0-3]|☠|⚠|★|✦|顶|高|优|核心|自定|BD)[^\[\]|]{1,40}\]").unwrap());
    static MOD_TRAIL_BRACKET_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\s*\[[^\[\]|]{1,40}\]\s*$").unwrap());
    static BRACKET_PIPE_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"\[[^|\]]+\|([^\]]+)\]").unwrap());
    static SEP_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"^[-–—─━]{4,}$").unwrap());
    static MULTI_SPACE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s{2,}").unwrap());

    let mut out_lines = Vec::new();
    let mut in_header = true;
    for ln in text.replace("\r\n", "\n").split('\n') {
        if SEP_RE.is_match(ln.trim()) {
            in_header = false;
            out_lines.push("--------".to_string());
            continue;
        }
        let s = INVISIBLE_RE.replace_all(ln, "");
        let s = MARKUP_UNWRAP_RE.replace_all(&s, "$1");
        let mut s = UNPAIRED_ANGLE_RE.replace_all(&s, " ").to_string();

        if in_header && !s.contains(':') && !s.contains('：') {
            s = s.trim().to_string();
            for _ in 0..3 {
                let prev = s.clone();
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
            for _ in 0..2 {
                let s2 = MOD_TRAIL_BRACKET_RE.replace(&s, "").to_string();
                if s2 == s {
                    break;
                }
                s = s2;
            }
            s = BRACKET_PIPE_RE.replace_all(&s, "$1").to_string();
        }
        s = MULTI_SPACE_RE.replace_all(&s, " ").trim_end().to_string();
        out_lines.push(s);
    }
    out_lines.join("\n").trim().to_string()
}

fn infer_trade2_category(item_class: &str, base_type: &str) -> String {
    let ic = item_class.trim().to_lowercase();
    let exact: &[(&str, &str)] = &[
        ("bows", "weapon.bow"), ("弓", "weapon.bow"), ("弓类", "weapon.bow"), ("弓類", "weapon.bow"),
        ("crossbows", "weapon.crossbow"), ("战弩", "weapon.crossbow"), ("十字弓", "weapon.crossbow"),
        ("wands", "weapon.wand"), ("法杖", "weapon.wand"),
        ("staves", "weapon.staff"), ("长杖", "weapon.staff"),
        ("quarterstaves", "weapon.warstaff"), ("细杖", "weapon.warstaff"), ("节杖", "weapon.warstaff"),
        ("sceptres", "weapon.sceptre"), ("权杖", "weapon.sceptre"), ("短杖", "weapon.sceptre"),
        ("spears", "weapon.spear"), ("战矛", "weapon.spear"), ("长锋", "weapon.spear"),
        ("one hand maces", "weapon.onemace"), ("单手锤", "weapon.onemace"),
        ("two hand maces", "weapon.twomace"), ("双手锤", "weapon.twomace"),
        ("one hand swords", "weapon.onesword"), ("单手剑", "weapon.onesword"),
        ("two hand swords", "weapon.twosword"), ("双手剑", "weapon.twosword"),
        ("one hand axes", "weapon.oneaxe"), ("单手斧", "weapon.oneaxe"),
        ("two hand axes", "weapon.twoaxe"), ("双手斧", "weapon.twoaxe"),
        ("claws", "weapon.claw"), ("爪", "weapon.claw"),
        ("daggers", "weapon.dagger"), ("匕首", "weapon.dagger"),
        ("flails", "weapon.flail"), ("连枷", "weapon.flail"),
        ("talismans", "weapon.talisman"), ("魔符", "weapon.talisman"),
        ("helmets", "armour.helmet"), ("头盔", "armour.helmet"),
        ("body armours", "armour.chest"), ("胸甲", "armour.chest"),
        ("gloves", "armour.gloves"), ("手套", "armour.gloves"),
        ("boots", "armour.boots"), ("鞋子", "armour.boots"),
        ("quivers", "armour.quiver"), ("箭袋", "armour.quiver"),
        ("shields", "armour.shield"), ("盾牌", "armour.shield"), ("塔盾", "armour.shield"),
        ("foci", "armour.focus"), ("法器", "armour.focus"),
        ("bucklers", "armour.buckler"), ("轻盾", "armour.buckler"),
        ("amulets", "accessory.amulet"), ("项链", "accessory.amulet"), ("护身符", "accessory.amulet"),
        ("rings", "accessory.ring"), ("戒指", "accessory.ring"),
        ("belts", "accessory.belt"), ("腰带", "accessory.belt"),
        ("jewels", "jewel"), ("珠宝", "jewel"), ("珠寶", "jewel"),
        ("life flasks", "flask.life"), ("生命药剂", "flask.life"),
        ("mana flasks", "flask.mana"), ("魔力药剂", "flask.mana"),
        ("charms", "flask.charm"), ("咒符", "flask.charm"), ("护符", "flask.charm"),
        ("waystones", "map.waystone"), ("引路石", "map.waystone"), ("换界石", "map.waystone"), ("換界石", "map.waystone"),
        ("tablet", "map.tablet"), ("tablets", "map.tablet"), ("碑牌", "map.tablet"), ("石板", "map.tablet"), ("先驱碑牌", "map.tablet"),
        ("expedition logbooks", "map.logbook"), ("探险日志", "map.logbook"),
        ("trial coins", "map.barya"), ("试炼币", "map.barya"),
        ("inscribed ultimatum", "map.ultimatum"), ("最后通牒雕刻", "map.ultimatum"),
        ("omens", "currency.omen"), ("预兆", "currency.omen"),
        ("stackable currency", "currency"), ("可堆叠通货", "currency"), ("通货", "currency"),
        ("skill gems", "gem.activegem"), ("技能宝石", "gem.activegem"),
        ("support gems", "gem.supportgem"), ("辅助宝石", "gem.supportgem"),
        ("spirit gems", "gem.metagem"), ("精魂宝石", "gem.metagem"),
    ];
    for &(k, v) in exact {
        if ic == k || (!ic.is_empty() && ic.contains(k)) {
            return v.to_string();
        }
    }
    let bt = base_type.to_lowercase();
    if bt.contains("waystone") || bt.contains("引路石") || bt.contains("换界石") || bt.contains("換界石") {
        return "map.waystone".to_string();
    }
    if bt.contains("tablet") || bt.contains("碑牌") || bt.contains("石板") {
        return "map.tablet".to_string();
    }
    if bt.contains("crossbow") || bt.contains("战弩") || bt.contains("十字弓") {
        return "weapon.crossbow".to_string();
    }
    if bt.contains("bow") || bt.contains("弓") {
        return "weapon.bow".to_string();
    }
    if bt.contains("wand") || bt.contains("法杖") {
        return "weapon.wand".to_string();
    }
    if bt.contains("amulet") || bt.contains("项链") || bt.contains("护身符") {
        return "accessory.amulet".to_string();
    }
    if bt.contains("ring") || bt.contains("戒指") {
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
    let blob = format!("{name} {base}").to_lowercase();
    let table: &[(&[&str], &str, &str)] = &[
        (&["breach", "裂隙", "裂痕"], "Breach Tablet", "裂隙碑牌"),
        (&["ritual", "祭祀", "仪式", "儀式", "驱灵"], "Ritual Tablet", "祭祀碑牌"),
        (&["delirium", "迷雾", "迷霧", "谵妄", "譫妄", "惊悸"], "Delirium Tablet", "迷雾碑牌"),
        (&["expedition", "探险", "探險", "先祖"], "Expedition Tablet", "探险碑牌"),
        (&["overseer", "霸主", "总督", "總督", "首领"], "Overseer Tablet", "霸主碑牌"),
        (&["irradiated", "辐照", "輻照"], "Irradiated Tablet", "辐照碑牌"),
        (&["abyss", "深渊", "深淵"], "Abyss Tablet", "深渊碑牌"),
        (&["temple", "神庙", "神廟", "瓦尔"], "Temple Tablet", "神庙碑牌"),
    ];
    for &(kws, en, cn) in table {
        if kws.iter().any(|k| blob.contains(k)) {
            return Some((en, cn));
        }
    }
    if blob.contains("tablet") || blob.contains("碑牌") || blob.contains("石板") {
        return Some(("Irradiated Tablet", "辐照碑牌"));
    }
    None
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
        let low = ln.to_lowercase();
        if low.starts_with("item class:")
            || ln.starts_with("物品类别:")
            || ln.starts_with("物品类别：")
            || ln.starts_with("物品分类:")
            || ln.starts_with("物品分类：")
            || ln.starts_with("物品种类:")
            || ln.starts_with("物品种类：")
            || ln.starts_with("物品種類:")
            || ln.starts_with("物品種類：")
        {
            if let Some((_, rhs)) = ln.split_once([':', '：']) {
                out.item_class = rhs.trim().to_string();
            }
        } else if low.starts_with("rarity:")
            || ln.starts_with("稀 有 度:")
            || ln.starts_with("稀 有 度：")
            || ln.starts_with("稀有度:")
            || ln.starts_with("稀有度：")
        {
            if let Some((_, rhs)) = ln.split_once([':', '：']) {
                rarity_raw = rhs.trim().to_string();
            }
        } else {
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
        _ => if rarity_raw.is_empty() { "稀有" } else { "稀有" },
    }
    .to_string();

    out.name = name_lines.first().cloned().unwrap_or_default();
    out.base_type = name_lines
        .get(1)
        .cloned()
        .unwrap_or_else(|| out.name.clone());
    out.trade2_category = infer_trade2_category(&out.item_class, &out.base_type);
    if out.trade2_category.is_empty() {
        out.trade2_category = infer_trade2_category("", &out.name);
    }

    // Header tier/tablet inference
    if let Some(t) = parse_waystone_tier(&format!("{} {}", out.name, out.base_type)) {
        out.waystone_tier = t;
    }
    if out.trade2_category == "map.tablet" {
        if let Some((en, cn)) = detect_canonical_tablet(&out.name, &out.base_type) {
            out.tablet_canonical_en = Some(en.to_string());
            out.tablet_canonical_cn = Some(cn.to_string());
        }
    }

    static ROLL_RANGE_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*[-–—~至到]\s*[+-]?\d+(?:\.\d+)?\s*[\)）]").unwrap()
    });
    static RNG_RE: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"(\d+(?:\.\d+)?)\s*[-–—~]\s*(\d+(?:\.\d+)?)").unwrap());
    static NUM_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"[+-]?\d+(?:\.\d+)?").unwrap());
    static ILVL_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:item level|物品等级|物品等級)\s*[:：]\s*(\d+)").unwrap());
    static QUAL_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:quality|品质|品質)\s*[:：]\s*\+?(\d+)%").unwrap());
    static STACK_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:stack size|堆叠数量|堆疊數量)\s*[:：]\s*([\d,]+)(?:\s*/\s*([\d,]+))?").unwrap());
    static SOCK_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:sockets|插槽)\s*[:：]\s*(.+)$").unwrap());
    static WST_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:waystone tier|引路石阶数|换界石阶级|換界石階級)\s*[:：]\s*(\d+)").unwrap());
    static WS_IIR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:item rarity|物品稀有度)\s*[:：]\s*\+?(\d+)\s*%?").unwrap());
    static WS_PACK_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:monster pack size|pack size|怪物群规模|怪物群規模|怪物群落规模|怪物群大小)\s*[:：]\s*\+?(\d+)\s*%?").unwrap());
    static WS_RARE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:monster rarity|rare monsters|怪物稀有度|稀有怪物)\s*[:：]\s*\+?(\d+)\s*%?").unwrap());
    static WS_DROP_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:waystone drop chance|引路石掉落几率|引路石掉落率|换界石掉落几率|換界石掉落率)\s*[:：]\s*\+?(\d+)\s*%?").unwrap());
    static WS_MAGIC_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:monster effectiveness|magic monsters|怪物效能|魔法怪物)\s*[:：]\s*\+?(\d+)\s*%?").unwrap());
    static WS_REV_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:revives available|available revives|revives|复活次数|可用复活次数)\s*[:：]\s*\+?(\d+)").unwrap());
    static TAB_USES_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:uses remaining|剩余使用次数|剩餘使用次數|剩余次数|剩餘次數)\s*[:：]\s*(\d+)").unwrap());
    static AREA_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:area level|monster level|区域等级|怪物等级)\s*[:：]\s*(\d+)").unwrap());
    static MOD_HDR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^\{\s*(prefix|suffix|前缀|后缀|前綴|後綴).*?(?:tier|等阶|等階|阶层|階層)\s*[:：]?\s*(\d+)").unwrap());
    static PHYS_DMG_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:physical damage|物理伤害|物理傷害)\s*[:：]").unwrap());
    static ELE_DMG_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:elemental damage|fire damage|cold damage|lightning damage|元素伤害|火焰伤害|冰霜伤害|冰冷伤害|闪电伤害)\s*[:：]").unwrap());
    static CHAOS_DMG_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:chaos damage|混沌伤害|混沌傷害)\s*[:：]").unwrap());
    static APS_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:attacks per second|每秒攻击次数|每秒攻擊次數|攻击速度)\s*[:：]").unwrap());
    static CRIT_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:critical hit chance|暴击率|暴击几率|基础暴击率)\s*[:：]").unwrap());
    static RELOAD_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:reload time|装填时间|裝填時間)\s*[:：]").unwrap());
    static AR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:armour|护甲|護甲)\s*[:：]").unwrap());
    static EV_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:evasion rating|evasion|闪避值?|閃避值?)\s*[:：]").unwrap());
    static ES_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:energy shield|能量护盾|能量護盾)\s*[:：]").unwrap());
    static BLK_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:block chance|格挡几率|格擋機率)\s*[:：]").unwrap());
    static SPI_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)^(?:spirit|精魂)\s*[:：]").unwrap());
    static SKIP_META_RE: Lazy<Regex> = Lazy::new(|| {
        Regex::new(r"(?i)^(?:requirements|requires|demand|需求|需要|level|等级|等級|str|dex|int|力量|敏捷|智慧|right click|shift click|place into|can be used|右键点击|按住|放入|可以在|note:|备注:|grants skill:|赋予技能:)").unwrap()
    });

    let mut phys_avg = 0.0_f64;
    let mut ele_avg = 0.0_f64;
    let mut chaos_avg = 0.0_f64;

    for blk in &blocks[1..] {
        let mut cur_affix: Option<String> = None;
        let mut cur_tier: Option<u32> = None;

        for ln in blk {
            let no_rng = ROLL_RANGE_RE.replace_all(ln, "").trim().to_string();
            let low = no_rng.to_lowercase();

            if let Some(c) = ILVL_RE.captures(&no_rng) {
                out.ilvl = c[1].parse().unwrap_or(out.ilvl);
                continue;
            }
            if let Some(c) = QUAL_RE.captures(&no_rng) {
                out.quality = c[1].parse().unwrap_or(out.quality);
                continue;
            }
            if let Some(c) = STACK_RE.captures(&no_rng) {
                out.stack_size = c[1].replace(',', "").parse().unwrap_or(1).max(1);
                if let Some(m2) = c.get(2) {
                    out.stack_max = m2.as_str().replace(',', "").parse().unwrap_or(1).max(1);
                }
                continue;
            }
            if let Some(c) = SOCK_RE.captures(&no_rng) {
                let cnt = c[1].split(|ch: char| ch.is_whitespace() || ch == '-').filter(|s| !s.is_empty()).count() as u32;
                out.sockets = out.sockets.max(cnt);
                continue;
            }
            if let Some(c) = WST_RE.captures(&no_rng) {
                out.waystone_tier = out.waystone_tier.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_IIR_RE.captures(&no_rng) {
                out.waystone_stats.iir = out.waystone_stats.iir.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_PACK_RE.captures(&no_rng) {
                out.waystone_stats.packsize = out.waystone_stats.packsize.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_RARE_RE.captures(&no_rng) {
                out.waystone_stats.rare_monsters = out.waystone_stats.rare_monsters.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_DROP_RE.captures(&no_rng) {
                out.waystone_stats.drop_chance = out.waystone_stats.drop_chance.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_MAGIC_RE.captures(&no_rng) {
                out.waystone_stats.magic_monsters = out.waystone_stats.magic_monsters.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = WS_REV_RE.captures(&no_rng) {
                out.waystone_stats.revives = c[1].parse().ok();
                continue;
            }
            if let Some(c) = TAB_USES_RE.captures(&no_rng) {
                out.tablet_uses = out.tablet_uses.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if let Some(c) = AREA_RE.captures(&no_rng) {
                out.area_level = out.area_level.max(c[1].parse().unwrap_or(0));
                continue;
            }
            if matches!(low.as_str(), "corrupted" | "已腐化" | "已污染" | "已汙染") {
                out.corrupted = true;
                continue;
            }
            if matches!(low.as_str(), "unidentified" | "未鉴定" | "未鑑定") {
                out.unidentified = true;
                continue;
            }

            // Local weapon / defense stats
            if PHYS_DMG_RE.is_match(&no_rng) {
                for rc in RNG_RE.captures_iter(&no_rng) {
                    let a: f64 = rc[1].parse().unwrap_or(0.0);
                    let b: f64 = rc[2].parse().unwrap_or(0.0);
                    phys_avg += (a + b) / 2.0;
                }
                continue;
            }
            if ELE_DMG_RE.is_match(&no_rng) {
                for rc in RNG_RE.captures_iter(&no_rng) {
                    let a: f64 = rc[1].parse().unwrap_or(0.0);
                    let b: f64 = rc[2].parse().unwrap_or(0.0);
                    ele_avg += (a + b) / 2.0;
                }
                continue;
            }
            if CHAOS_DMG_RE.is_match(&no_rng) {
                for rc in RNG_RE.captures_iter(&no_rng) {
                    let a: f64 = rc[1].parse().unwrap_or(0.0);
                    let b: f64 = rc[2].parse().unwrap_or(0.0);
                    chaos_avg += (a + b) / 2.0;
                }
                continue;
            }
            let first_num = || NUM_RE.find(&no_rng).and_then(|m| m.as_str().parse::<f64>().ok()).unwrap_or(0.0);
            if APS_RE.is_match(&no_rng) {
                out.local_stats.aps = out.local_stats.aps.max(first_num());
                continue;
            }
            if CRIT_RE.is_match(&no_rng) {
                out.local_stats.crit = out.local_stats.crit.max(first_num());
                continue;
            }
            if RELOAD_RE.is_match(&no_rng) {
                out.local_stats.reload_time = out.local_stats.reload_time.max(first_num());
                continue;
            }
            if AR_RE.is_match(&no_rng) {
                out.local_stats.armour = out.local_stats.armour.max(first_num().round() as i32);
                continue;
            }
            if EV_RE.is_match(&no_rng) {
                out.local_stats.evasion = out.local_stats.evasion.max(first_num().round() as i32);
                continue;
            }
            if ES_RE.is_match(&no_rng) {
                out.local_stats.energy_shield = out.local_stats.energy_shield.max(first_num().round() as i32);
                continue;
            }
            if BLK_RE.is_match(&no_rng) {
                out.local_stats.block = out.local_stats.block.max(first_num());
                continue;
            }
            if SPI_RE.is_match(&no_rng) {
                out.local_stats.spirit = out.local_stats.spirit.max(first_num().round() as i32);
                continue;
            }

            // PoE2 advanced mod header `{ Prefix Modifier "..." (Tier: 1) }`
            if let Some(hc) = MOD_HDR_RE.captures(ln) {
                let kind_tok = hc[1].to_lowercase();
                cur_affix = Some(if kind_tok.starts_with('p') || kind_tok.starts_with('前') {
                    "prefix".to_string()
                } else {
                    "suffix".to_string()
                });
                cur_tier = hc[2].parse::<u32>().ok();
                continue;
            }

            if SKIP_META_RE.is_match(&no_rng) || out.rarity == "通货" {
                continue;
            }
            // Skip flavor text quotes
            if (no_rng.starts_with('"') && no_rng.ends_with('"'))
                || (no_rng.starts_with('“') && no_rng.ends_with('”'))
            {
                continue;
            }

            let kind = if low.contains("(implicit)") || no_rng.contains("（基底）") || no_rng.contains("(基底)") {
                "implicit"
            } else if low.contains("(fractured)") || no_rng.contains("（破裂）") || no_rng.contains("(破裂)") || no_rng.contains("（破碎）") {
                "fractured"
            } else if low.contains("(enchant)") || no_rng.contains("（附魔）") || no_rng.contains("(附魔)") {
                "enchant"
            } else if low.contains("(desecrated)") || no_rng.contains("（亵渎）") || no_rng.contains("(亵渎)") {
                "desecrated"
            } else if low.contains("(rune)") || no_rng.contains("（符文）") {
                "rune"
            } else {
                "explicit"
            };

            static TAG_STRIP_RE: Lazy<Regex> = Lazy::new(|| {
                Regex::new(r"(?i)\s*[\(（](?:implicit|fractured|enchant|desecrated|rune|crafted|augmented|基底|破裂|破碎|附魔|亵渎|符文|工艺)[\)）]\s*").unwrap()
            });
            let clean_mod = TAG_STRIP_RE.replace_all(&no_rng, "").trim().to_string();
            if clean_mod.is_empty() {
                continue;
            }

            let mut roll_val = {
                let nums: Vec<f64> = NUM_RE
                    .find_iter(&clean_mod)
                    .filter_map(|m| m.as_str().parse::<f64>().ok())
                    .collect();
                if nums.len() >= 2 && RNG_RE.is_match(&clean_mod) {
                    Some(round_dp((nums[0].abs() + nums[1].abs()) / 2.0, 2))
                } else {
                    nums.first().copied()
                }
            };

            let idx = shared_offline_index();
            let affinity = lookup_pale_sovereign_affinity(&clean_mod);
            let (stat_id, stat_text_cn, stat_inverted) = if let Some(ref aff) = affinity {
                (Some(aff.stat_id.clone()), Some(format!("获得 {}", aff.cn)), false)
            } else if let Some((sid, cn_tpl, inv)) =
                idx.match_mod_to_stat(&clean_mod, kind, &out.trade2_category)
            {
                if inv {
                    if let Some(rv) = roll_val {
                        roll_val = Some(-rv.abs());
                    }
                }
                (Some(sid), cn_tpl, inv)
            } else {
                (None, None, false)
            };

            if let Some(ref aff) = affinity {
                if !out.affinities.iter().any(|x| x.stat_id == aff.stat_id) {
                    out.affinities.push(aff.clone());
                }
            }

            let display_cn = if clean_mod.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                clean_mod.clone()
            } else if let Some(ref tpl) = stat_text_cn {
                idx.render_stat_template_cn(tpl, &clean_mod)
            } else {
                clean_mod.clone()
            };

            let inferred_affix = cur_affix.clone().or_else(|| {
                if kind == "explicit" || kind == "fractured" {
                    infer_affix_type(&display_cn, &clean_mod, &out.trade2_category)
                } else {
                    None
                }
            });

            let parsed_mod = ParsedModLine {
                raw: ln.clone(),
                clean: clean_mod.clone(),
                display_cn,
                kind: kind.to_string(),
                affix: inferred_affix,
                tier: cur_tier,
                roll_val,
                value_grade: grade_mod_line(&clean_mod, cur_tier, kind),
                stat_id,
                stat_text_cn,
                stat_inverted,
                affinity,
            };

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
    let idx = shared_offline_index();
    let is_unique = out.rarity == "传奇";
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
    if ["技能等级", "技能的等级", "技能宝石等级", "level of all"].iter().any(|k| blob.contains(k)) {
        if (blob.contains("法术") || blob.contains("spell"))
            && matches!(cat.as_str(), "weapon.wand" | "weapon.staff" | "armour.focus")
        {
            return Some("prefix".to_string());
        }
        return Some(if cat.starts_with("weapon.") || matches!(cat.as_str(), "armour.gloves" | "armour.focus" | "armour.quiver" | "accessory.amulet") {
            "suffix".to_string()
        } else {
            "prefix".to_string()
        });
    }
    None
}

// ============================================================================
// 3. Denoised Price Histogram + Seller Deduplication
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ListingItemCard {
    pub rarity: String,
    pub ilvl: u32,
    pub quality: u32,
    pub corrupted: bool,
    pub props: Vec<String>,
    pub implicits: Vec<String>,
    pub fractured: Vec<String>,
    pub explicits: Vec<String>,
    pub enchants: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TradeListingRow {
    pub id: String,
    pub account: String,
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
    /// (stat_type, scope, norm_skeleton) -> stat_id
    pub stat_scoped: HashMap<(String, String, String), String>,
    /// (stat_type, norm_skeleton) -> stat_id
    pub stat_typed: HashMap<(String, String), String>,
    /// norm_skeleton -> (priority, is_local, stat_id)
    pub stat_any: HashMap<String, (u8, bool, String)>,
    /// loose_skeleton -> (priority, stat_id)
    pub stat_loose: HashMap<String, (u8, String)>,
    /// tablet loose_skeleton -> (priority, stat_id)
    pub stat_tablet_loose: HashMap<String, (u8, String)>,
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
        Regex::new(r"(?i)\s*[\(（](local|global|tablets|weapons|armour|jewel|jewellery|gold\s+piles|区域|部分|全域|石板|碑牌|武器|护甲|珠宝|首饰|金币堆|金幣堆)[\)）]\s*").unwrap()
    });
    let mut raw_scope = "any";
    for cap in SCOPE_RE.captures_iter(text) {
        let tok = cap[1].to_lowercase();
        if matches!(tok.as_str(), "local" | "区域" | "部分") {
            raw_scope = "local";
        } else if matches!(tok.as_str(), "global" | "全域") {
            raw_scope = "global";
        } else if matches!(tok.as_str(), "tablets" | "石板" | "碑牌" | "gold piles" | "金币堆" | "金幣堆") {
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
        Regex::new(r"(?:为攻击)?附加\s*#(?:\s*-\s*)?#\s*(?:点|基础)?(物理|火焰|冰霜|闪电|混沌)(?:攻击)?伤害").unwrap()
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
        .replace("最大生命", "生命上限")
        .replace("最大魔力", "魔力上限")
        .replace("最大能量护盾", "能量护盾上限")
        .replace("冰冷", "冰霜")
        .replace("智能", "智慧")
        .replace("机率", "几率")
        .replace("暴击几率", "暴击率")
        .replace("咒符栏位", "护符栏位")
        .replace("咒符栏", "护符栏位")
        .replace("护符栏", "护符栏位")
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
        .replace("近战攻击技能", "近战技能")
        .replace("召唤物技能", "召唤生物技能")
        .replace("一个", "#个")
        .replace("一次", "#次")
        .replace("一秒", "#秒");

    s = SKILL_LVL_RE.replace_all(&s, "所有$1等级").to_string();
    s = s.replace("所有技能宝石等级", "所有技能等级");
    s = ATK_ADD_RE.replace_all(&s, "攻击附加##$1伤害").to_string();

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

fn stat_type_priority(t: &str) -> u8 {
    match t {
        "explicit" => 6,
        "implicit" => 5,
        "fractured" => 4,
        "desecrated" => 3,
        "enchant" | "rune" | "augment" | "crafted" => 2,
        "pseudo" => 1,
        _ => 0,
    }
}

fn is_tablet_stat_hint(txt: &str) -> bool {
    let low = txt.to_lowercase();
    [
        "in map", "in your map", "in area", "map has", "map contains", "map boss",
        "uses remaining", "(tablets)", "breach", "ritual altar", "delirium", "expedition",
        "地图内", "地图中", "地图有", "地图包含", "地图首领", "区域内", "碑牌", "石板",
    ]
    .iter()
    .any(|k| low.contains(k))
}

impl OfflineMarketIndex {
    pub fn load() -> Self {
        let mut items: Vec<MarketDictItem> = Vec::new();
        let mut stats: Vec<MarketDictStat> = Vec::new();
        let mut en_to_cn_item: HashMap<String, String> = HashMap::new();
        let mut zh_to_en_item: HashMap<String, String> = HashMap::new();
        let mut t2s_map: HashMap<char, char> = HashMap::new();
        let mut stats_by_id: HashMap<String, MarketDictStat> = HashMap::new();
        let mut stat_scoped: HashMap<(String, String, String), String> = HashMap::new();
        let mut stat_typed: HashMap<(String, String), String> = HashMap::new();
        let mut stat_typed_local: HashMap<(String, String), bool> = HashMap::new();
        let mut stat_any: HashMap<String, (u8, bool, String)> = HashMap::new();
        let mut stat_loose: HashMap<String, (u8, String)> = HashMap::new();
        let mut stat_tablet_loose: HashMap<String, (u8, String)> = HashMap::new();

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
                    for it in parsed {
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

        // Helper to index one stat text variant
        let mut index_stat_text = |sid: &str, stype: &str, raw_txt: &str, is_tab_row: bool| {
            if raw_txt.trim().is_empty() {
                return;
            }
            let (_, scope) = extract_scope_and_clean(raw_txt);
            let is_local = scope.starts_with("local");
            let sk = norm_stat_skeleton(raw_txt, &t2s_map);
            if sk.is_empty() {
                return;
            }
            let prio = stat_type_priority(stype);
            let is_tab = scope == "tablet" || is_tab_row || is_tablet_stat_hint(raw_txt);
            let stypes: &[&str] = if stype == "augment" || stype == "rune" || sid.starts_with("rune.") {
                &["augment", "rune"]
            } else {
                &[stype]
            };
            for &st in stypes {
                stat_scoped
                    .entry((st.to_string(), scope.to_string(), sk.clone()))
                    .or_insert_with(|| sid.to_string());
                if scope == "any" && !is_tab {
                    stat_scoped
                        .entry((st.to_string(), "global".to_string(), sk.clone()))
                        .or_insert_with(|| sid.to_string());
                }
                if is_tab {
                    stat_scoped
                        .entry((st.to_string(), "tablet".to_string(), sk.clone()))
                        .or_insert_with(|| sid.to_string());
                }
                let tkey = (st.to_string(), sk.clone());
                match stat_typed_local.get(&tkey).copied() {
                    None => {
                        stat_typed.insert(tkey.clone(), sid.to_string());
                        stat_typed_local.insert(tkey, is_local);
                    }
                    Some(true) if !is_local => {
                        // Prefer global over local in unscoped stat_typed!
                        stat_typed.insert(tkey.clone(), sid.to_string());
                        stat_typed_local.insert(tkey, false);
                    }
                    _ => {}
                }
            }
            match stat_any.get(&sk) {
                None => {
                    stat_any.insert(sk.clone(), (prio, is_local, sid.to_string()));
                }
                Some(&(old_p, old_loc, _)) => {
                    if prio > old_p || (prio == old_p && !is_local && old_loc) {
                        stat_any.insert(sk.clone(), (prio, is_local, sid.to_string()));
                    }
                }
            }
            if let Some(lsk) = loose_stat_skeleton(&sk) {
                match stat_loose.get(&lsk) {
                    None => {
                        stat_loose.insert(lsk.clone(), (prio, sid.to_string()));
                    }
                    Some(&(old_p, _)) if prio > old_p => {
                        stat_loose.insert(lsk.clone(), (prio, sid.to_string()));
                    }
                    _ => {}
                }
                if is_tab {
                    match stat_tablet_loose.get(&lsk) {
                        None => {
                            stat_tablet_loose.insert(lsk, (prio, sid.to_string()));
                        }
                        Some(&(old_p, _)) if prio > old_p => {
                            stat_tablet_loose.insert(lsk, (prio, sid.to_string()));
                        }
                        _ => {}
                    }
                }
            }
        };

        // 2) Load 9,538 official Trade2 stats (EN + CN + CN_ALT)
        if let Some(p) = find_resource_file("trade2_stats_map.json") {
            if let Ok(raw) = fs::read_to_string(p) {
                if let Ok(parsed) = serde_json::from_str::<Vec<MarketDictStat>>(&raw) {
                    for st in parsed {
                        if !st.id.is_empty() {
                            let is_tab = is_tablet_stat_hint(&st.en) || is_tablet_stat_hint(&st.cn);
                            index_stat_text(&st.id, &st.t, &st.en, is_tab);
                            index_stat_text(&st.id, &st.t, &st.cn, is_tab);
                            index_stat_text(&st.id, &st.t, &st.cn_alt, is_tab);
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
                            let stype = row[1].trim();
                            let tw_txt = row[2].trim();
                            if !sid.is_empty() && !tw_txt.is_empty() {
                                let is_tab = is_tablet_stat_hint(tw_txt);
                                index_stat_text(sid, stype, tw_txt, is_tab);
                            }
                        }
                    }
                }
            }
        }

        Self {
            items,
            stats,
            en_to_cn_item,
            zh_to_en_item,
            t2s_map,
            stats_by_id,
            stat_scoped,
            stat_typed,
            stat_any,
            stat_loose,
            stat_tablet_loose,
        }
    }

    pub fn translate_item(&self, en: &str) -> String {
        self.translate_item_to_cn(en)
    }

    pub fn translate_item_to_cn(&self, raw: &str) -> String {
        let s = raw.trim();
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

    fn lookup_stat_by_skeleton(
        &self,
        sk: &str,
        kind: &str,
        scopes: &[&str],
    ) -> Option<String> {
        if sk.is_empty() {
            return None;
        }
        let mut cands = vec![sk.to_string()];
        if sk.starts_with('#') && sk.matches('#').count() == 1 {
            cands.push(format!("{}#", &sk[1..]));
        } else if sk.ends_with('#') && sk.matches('#').count() == 1 {
            cands.push(format!("#{}", &sk[..sk.len() - 1]));
        }
        let kind_order: Vec<&str> = match kind {
            "rune" => vec!["rune", "augment", "explicit"],
            "augment" => vec!["augment", "rune", "explicit"],
            "explicit" => vec!["explicit"],
            other => vec![other, "explicit"],
        };
        let prefer_tablet = scopes.contains(&"tablet");

        // 1) Scope-specific exact match
        for &sc in scopes {
            for csk in &cands {
                for &st in &kind_order {
                    if let Some(sid) = self.stat_scoped.get(&(st.to_string(), sc.to_string(), csk.clone())) {
                        return Some(sid.clone());
                    }
                }
            }
        }
        // 2) Typed exact match
        for csk in &cands {
            for &st in &kind_order {
                if let Some(sid) = self.stat_typed.get(&(st.to_string(), csk.clone())) {
                    return Some(sid.clone());
                }
            }
            if let Some((_, _, sid)) = self.stat_any.get(csk) {
                return Some(sid.clone());
            }
        }
        // 3) Loose fallback (tablet-safe first for tablets!)
        let lsk = loose_stat_skeleton(sk);
        if prefer_tablet {
            if let Some(ref l) = lsk {
                if let Some((_, sid)) = self.stat_tablet_loose.get(l) {
                    return Some(sid.clone());
                }
            }
            if let Some((_, sid)) = self.stat_tablet_loose.get(sk) {
                return Some(sid.clone());
            }
        }
        if let Some(ref l) = lsk {
            if let Some((_, sid)) = self.stat_loose.get(l) {
                return Some(sid.clone());
            }
            if let Some((_, _, sid)) = self.stat_any.get(l) {
                return Some(sid.clone());
            }
        }
        if let Some((_, sid)) = self.stat_loose.get(sk) {
            return Some(sid.clone());
        }
        None
    }

    /// Maps ANY PoE2 1.0 clipboard mod line (EN, CN, TW, patched) to its official Trade2 `stat_id`.
    pub fn match_mod_to_stat(
        &self,
        clean_mod: &str,
        kind: &str,
        trade2_category: &str,
    ) -> Option<(String, Option<String>, bool)> {
        let cat = trade2_category.to_lowercase();
        let scopes: Vec<&str> = if cat.starts_with("weapon.") {
            vec!["local_weapon", "global"]
        } else if matches!(cat.as_str(), "armour.shield" | "armour.buckler") {
            vec!["local_shield", "local_armour", "global"]
        } else if matches!(cat.as_str(), "armour.helmet" | "armour.chest" | "armour.gloves" | "armour.boots" | "armour.focus") {
            vec!["local_armour", "global"]
        } else if cat == "map.tablet" {
            vec!["tablet"]
        } else if cat.starts_with("accessory.") || cat.starts_with("jewel") || cat.starts_with("flask.") || cat == "armour.quiver" {
            vec!["global"]
        } else {
            vec!["global"]
        };

        let sk = norm_stat_skeleton(clean_mod, &self.t2s_map);
        if let Some(sid) = self.lookup_stat_by_skeleton(&sk, kind, &scopes) {
            let cn_tpl = self.stats_by_id.get(&sid).map(|s| s.cn.clone()).filter(|s| !s.is_empty());
            return Some((sid, cn_tpl, false));
        }

        // Try inverted mod polarity swaps (e.g. "reduced" -> "increased", "降低" -> "提高")
        const SWAPS: &[(&str, &str)] = &[
            ("reduced", "increased"),
            ("less", "more"),
            ("slower", "faster"),
            ("降低", "提高"),
            ("减少", "提高"),
            ("降低", "增加"),
            ("减少", "增加"),
            ("减慢", "加快"),
            ("更少", "更多"),
        ];
        for &(from, to) in SWAPS {
            if clean_mod.to_lowercase().contains(from) {
                let swapped = clean_mod.replace(from, to);
                let sk2 = norm_stat_skeleton(&swapped, &self.t2s_map);
                if sk2 != sk {
                    if let Some(sid) = self.lookup_stat_by_skeleton(&sk2, kind, &scopes) {
                        let cn_tpl = self.stats_by_id.get(&sid).map(|s| s.cn.clone()).filter(|s| !s.is_empty());
                        return Some((sid, cn_tpl, true));
                    }
                }
            }
        }
        None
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
        let q = query.trim().to_lowercase();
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
            let hay = format!("{} {} {} {} {} {}", it.cn, it.nc, it.tc, it.a, it.n, it.t).to_lowercase();
            if !tokens.iter().all(|tok| hay.contains(tok)) {
                continue;
            }
            let mut sc = 200;
            let cn_l = it.cn.to_lowercase();
            let n_l = it.n.to_lowercase();
            let t_l = it.t.to_lowercase();
            if cn_l == q || n_l == q || t_l == q {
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
        let q = query.trim().to_lowercase();
        if q.is_empty() {
            return Vec::new();
        }
        const SYNONYMS: &[(&str, &str)] = &[
            ("移速", "移动速度"), ("攻速", "攻击速度"), ("施速", "施法速度"),
            ("爆率", "暴击几率"), ("暴率", "暴击几率"), ("爆伤", "暴击伤害"),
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
        let mut scored: Vec<(i32, &MarketDictStat)> = Vec::new();
        for st in &self.stats {
            if st.en.to_uppercase().starts_with("DNT") || st.en.to_uppercase().contains("[DNT") {
                continue;
            }
            if !want_t.is_empty() && st.t.to_lowercase() != want_t {
                continue;
            }
            let cn_l = format!("{} {}", st.cn, st.cn_alt).to_lowercase();
            let en_l = st.en.to_lowercase();
            let ok = expanded
                .iter()
                .all(|alts| alts.iter().any(|a| cn_l.contains(a) || en_l.contains(a)));
            if !ok {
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

/// Builds a 100% official GGG/Tencent PoE2 Trade2 search JSON payload supporting ALL 6 stat operators:
/// `and`, `not`, `if`, `count`, `weight`, `weight2`.
pub fn build_trade2_search_payload(params: &Value, realm: &str, idx: &OfflineMarketIndex) -> Value {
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
                if f.disabled || f.id.trim().is_empty() {
                    continue;
                }
                let (sid, opt_val) = match f.id.split_once('|') {
                    Some((id_part, opt_part)) => (id_part.trim(), Some(opt_part.trim())),
                    None => (f.id.trim(), None),
                };
                let mut val_obj = serde_json::Map::new();
                if let Some(opt_s) = opt_val {
                    if let Ok(opt_n) = opt_s.parse::<i64>() {
                        val_obj.insert("option".to_string(), json!(opt_n));
                    } else {
                        val_obj.insert("option".to_string(), json!(opt_s));
                    }
                }
                if let Some(mn) = f.min {
                    val_obj.insert("min".to_string(), json!(mn));
                }
                if let Some(mx) = f.max {
                    val_obj.insert("max".to_string(), json!(mx));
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
    if stats_arr.is_empty() {
        stats_arr.push(json!({ "type": "and", "filters": [] }));
    }
    query.insert("stats".to_string(), Value::Array(stats_arr));

    // Filters (type, equipment, map, misc, trade)
    let mut filters = serde_json::Map::new();
    let range_of = |mn_k: &str, mx_k: &str| -> Option<Value> {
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
    if let Some(rar) = params.get("rarity").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()) {
        tf.insert("rarity".to_string(), json!({ "option": rar.trim() }));
    }
    if let Some(r) = range_of("ilvl_min", "ilvl_max") { tf.insert("ilvl".to_string(), r); }
    if let Some(r) = range_of("quality_min", "quality_max") { tf.insert("quality".to_string(), r); }
    if !tf.is_empty() {
        filters.insert("type_filters".to_string(), json!({ "filters": tf }));
    }

    let mut ef = serde_json::Map::new();
    for fk in ["dps", "pdps", "edps", "aps", "crit", "ar", "ev", "es", "ward", "block", "spirit", "rune_sockets"] {
        if let Some(r) = range_of(&format!("{fk}_min"), &format!("{fk}_max")) {
            ef.insert(fk.to_string(), r);
        }
    }
    if !ef.is_empty() {
        filters.insert("equipment_filters".to_string(), json!({ "filters": ef }));
    }

    let mut mf = serde_json::Map::new();
    for fk in ["map_tier", "map_iir", "map_packsize", "map_rare_monsters", "map_bonus", "map_revives"] {
        if let Some(r) = range_of(&format!("{fk}_min"), &format!("{fk}_max")) {
            mf.insert(fk.to_string(), r);
        }
    }
    if !mf.is_empty() {
        filters.insert("map_filters".to_string(), json!({ "filters": mf }));
    }

    let mut miscf = serde_json::Map::new();
    if let Some(corr) = params.get("corrupted").and_then(|v| v.as_str()).filter(|s| matches!(*s, "true" | "false")) {
        miscf.insert("corrupted".to_string(), json!({ "option": corr }));
    } else if let Some(corr_b) = params.get("corrupted").and_then(|v| v.as_bool()) {
        miscf.insert("corrupted".to_string(), json!({ "option": if corr_b { "true" } else { "false" } }));
    }
    if let Some(r) = range_of("gem_level_min", "gem_level_max") {
        miscf.insert("gem_level".to_string(), r);
    }
    if let Some(r) = range_of("gem_sockets_min", "gem_sockets_max") {
        miscf.insert("gem_sockets".to_string(), r);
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
    if !trf.is_empty() {
        filters.insert("trade_filters".to_string(), json!({ "filters": trf }));
    }

    if !filters.is_empty() {
        query.insert("filters".to_string(), Value::Object(filters));
    }

    let sort_obj = match params.get("sort").and_then(|v| v.as_str()).unwrap_or("price_asc") {
        "price_desc" => json!({ "price": "desc" }),
        "indexed_desc" => json!({ "indexed": "desc" }),
        "dps_desc" => json!({ "dps": "desc" }),
        "pdps_desc" => json!({ "pdps": "desc" }),
        "edps_desc" => json!({ "edps": "desc" }),
        "es_desc" => json!({ "es": "desc" }),
        "statgroup_0_desc" => json!({ "statgroup.0": "desc" }),
        _ => json!({ "price": "asc" }),
    };

    json!({ "query": query, "sort": sort_obj })
}

// ============================================================================
// 5. Dual-Realm Live Market Service (ETag + Timer + Push + Trade2 Live Check)
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketUpdatedPayload {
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

#[derive(Clone)]
pub struct MarketService {
    http: reqwest::Client,
    cfg: ConfigStore,
    raw_market: Arc<RwLock<Value>>,
    tablet_prices: Arc<RwLock<Value>>,
    market_etag: Arc<RwLock<Option<String>>>,
    tablet_etag: Arc<RwLock<Option<String>>>,
    last_manual_refresh_ts: Arc<RwLock<u64>>,
    offline_index: Arc<OfflineMarketIndex>,
    scheduler_started: Arc<AtomicBool>,
}

impl MarketService {
    pub fn new(cfg: ConfigStore) -> Self {
        let initial_cache = fs::read_to_string(get_market_cache_path())
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .unwrap_or_else(|| json!({ "items": [], "rates": { "divine_to_exalted": 180.0, "divine_to_chaos": 60.0 } }));

        Self {
            http: build_rustls_client(16),
            cfg,
            raw_market: Arc::new(RwLock::new(initial_cache)),
            tablet_prices: Arc::new(RwLock::new(json!({}))),
            market_etag: Arc::new(RwLock::new(None)),
            tablet_etag: Arc::new(RwLock::new(None)),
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
        if !item.ok {
            return;
        }
        let snap = self.build_effective_snapshot(None);
        let cands: Vec<String> = [
            item.name_en.as_str(),
            item.name_cn.as_str(),
            item.name.as_str(),
            item.base_type_en.as_str(),
            item.base_type_cn.as_str(),
            item.base_type.as_str(),
            item.tablet_canonical_en.as_deref().unwrap_or(""),
        ]
        .iter()
        .map(|s| normalize_price_item_key(s))
        .filter(|s| !s.is_empty())
        .collect();

        // Only attach instant market price for stackable/currency/unique/tablet/waystone/omen items
        let eligible = matches!(item.rarity.as_str(), "通货" | "传奇" | "宝石")
            || matches!(item.trade2_category.as_str(), "currency" | "currency.omen" | "map.tablet" | "map.waystone");
        if !eligible || cands.is_empty() {
            return;
        }

        for row in &snap.items {
            let r_en = row.get("name_en").and_then(|v| v.as_str()).unwrap_or("");
            let r_cn = row.get("name_cn").and_then(|v| v.as_str()).unwrap_or("");
            let k_en = normalize_price_item_key(r_en);
            let k_cn = normalize_price_item_key(r_cn);
            if cands.iter().any(|c| (!k_en.is_empty() && c == &k_en) || (!k_cn.is_empty() && c == &k_cn)) {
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

    fn raw_intl_rates(&self) -> (f64, f64) {
        let snap = self.raw_market.read().unwrap_or_else(|e| e.into_inner());
        let rates = snap.get("rates");
        let de = rates
            .and_then(|r| r.get("divine_to_exalted"))
            .and_then(|v| v.as_f64())
            .filter(|&v| v > 1.0)
            .unwrap_or(180.0);
        let dc = rates
            .and_then(|r| r.get("divine_to_chaos"))
            .and_then(|v| v.as_f64())
            .filter(|&v| v > 1.0)
            .unwrap_or(60.0);
        (de, dc)
    }

    /// Computes effective market snapshot with 4-layer custom pricing applied for the active realm.
    pub fn build_effective_snapshot(&self, realm_override: Option<&str>) -> MarketUpdatedPayload {
        let c = self.cfg.get();
        let realm = realm_override
            .map(|r| if r.eq_ignore_ascii_case("cn") { "cn" } else { "global" })
            .unwrap_or(&c.realm)
            .to_string();
        let cp = extract_realm_custom_prices(&c.price_patch_options, &realm);
        let (intl_de, intl_dc) = self.raw_intl_rates();
        let legacy_de = if realm == "cn" { c.cn_de_rate } else { 0.0 };
        let legacy_mult = if realm == "cn" { c.cn_mult } else { 1.0 };
        let (d2e, d2c, is_custom_rate) = resolve_effective_custom_rates(intl_de, intl_dc, &cp, legacy_de);

        let raw_snap = self.raw_market.read().unwrap_or_else(|e| e.into_inner()).clone();
        let raw_items = raw_snap
            .get("items")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default();

        let mut eff_items: Vec<Value> = Vec::with_capacity(raw_items.len() + cp.items.len());
        let mut matched_custom_keys: HashSet<String> = HashSet::new();
        let cp_idx = CustomItemsIndex::build(&cp.items);

        for mut it in raw_items {
            let en = it.get("name_en").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let cn = it.get("name_cn").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let cat = it
                .get("category")
                .or_else(|| it.get("group"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let raw_div = it.get("divine").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let raw_ex = it.get("exalted").and_then(|v| v.as_f64()).unwrap_or(0.0);

            if cp.enabled {
                if let Some((ck, _)) = cp_idx.lookup(&[&en, &cn]) {
                    matched_custom_keys.insert(ck.to_string());
                }
            }

            let res = resolve_item_price_with_custom(
                &en, &cn, &cat, raw_div, raw_ex, intl_de, intl_dc, &cp, legacy_de, legacy_mult,
            );
            if let Some(obj) = it.as_object_mut() {
                obj.insert("divine".to_string(), json!(res.divine));
                obj.insert("chaos".to_string(), json!(res.chaos));
                obj.insert("exalted".to_string(), json!(res.exalted));
                obj.insert("price_source".to_string(), json!(res.source));
                obj.insert("is_custom".to_string(), json!(res.is_custom));
                obj.insert("suppressed".to_string(), json!(res.suppressed));
            }
            eff_items.push(it);
        }

        // Append user-added custom items not present in live feed
        if cp.enabled {
            for (k, entry) in &cp.items {
                if matched_custom_keys.contains(k) {
                    continue;
                }
                let (dv, cv, ev, sup) = entry_to_prices(entry, d2e, d2c);
                eff_items.push(json!({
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
                }));
            }
        }

        let pick_by_names = |wanted: &[String]| -> Vec<Value> {
            let mut out = Vec::new();
            for q in wanted {
                let q_nk = normalize_price_item_key(q);
                if let Some(hit) = eff_items.iter().find(|it| {
                    let en = it.get("name_en").and_then(|v| v.as_str()).unwrap_or("");
                    let cn = it.get("name_cn").and_then(|v| v.as_str()).unwrap_or("");
                    normalize_price_item_key(en) == q_nk || normalize_price_item_key(cn) == q_nk
                }) {
                    out.push(hit.clone());
                }
            }
            out
        };

        let ticker_items = pick_by_names(&c.live_price_ticker.pinned_items);
        let watchlist_items = pick_by_names(&c.live_price_watchlist.pinned_items);

        let updated_at = raw_snap
            .get("updated_at")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();

        MarketUpdatedPayload {
            realm: realm.clone(),
            league: c.active_league(Some(&realm)),
            updated_at,
            d2e,
            d2c,
            is_custom_rate,
            item_count: eff_items.len(),
            items: eff_items,
            ticker_items,
            watchlist_items,
        }
    }

    /// Emits `"market-updated"` immediately to `main`, `ticker_overlay`, and `watchlist_overlay` (0ms push!).
    pub fn push_market_event(&self, app: &AppHandle) -> MarketUpdatedPayload {
        let payload = self.build_effective_snapshot(None);
        for target in ["main", "ticker_overlay", "watchlist_overlay"] {
            let _ = app.emit_to(target, "market-updated", &payload);
        }
        payload
    }

    /// Fetch live prices from `poe2lab.cc/api/market/prices` + `/api/workshop/tablet_prices` with ETag.
    /// Enforces a 60-second cooldown for manual user refreshes.
    pub async fn sync_market(
        &self,
        app: Option<&AppHandle>,
        manual: bool,
    ) -> Result<Value, String> {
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
        let url = format!("{base}/api/market/prices?limit=2000");

        let mut req = self.http.get(&url).header(ACCEPT, "application/json");
        if let Some(etag) = self.market_etag.read().unwrap_or_else(|e| e.into_inner()).clone() {
            if let Ok(hv) = HeaderValue::from_str(&etag) {
                req = req.header(IF_NONE_MATCH, hv);
            }
        }

        let mut not_modified = false;
        match req.send().await {
            Ok(resp) => {
                let status = resp.status().as_u16();
                if status == 304 {
                    not_modified = true;
                } else if status == 200 {
                    if let Some(et) = resp.headers().get("etag").and_then(|v| v.to_str().ok()) {
                        *self.market_etag.write().unwrap_or_else(|e| e.into_inner()) = Some(et.to_string());
                    }
                    let txt = resp.text().await.unwrap_or_default();
                    if let Ok(parsed) = serde_json::from_str::<Value>(&txt) {
                        if parsed.get("items").and_then(|v| v.as_array()).is_some() {
                            *self.raw_market.write().unwrap_or_else(|e| e.into_inner()) = parsed.clone();
                            let cache_p = get_market_cache_path();
                            if let Some(p) = cache_p.parent() {
                                let _ = fs::create_dir_all(p);
                            }
                            let _ = fs::write(cache_p, txt);
                        }
                    }
                }
            }
            Err(e) => {
                if manual {
                    return Ok(json!({ "ok": false, "error": format!("拉取行情失败：{e}") }));
                }
            }
        }

        // Also refresh `/api/workshop/tablet_prices` with ETag
        let tab_url = format!("{base}/api/workshop/tablet_prices");
        let mut tab_req = self.http.get(&tab_url).header(ACCEPT, "application/json");
        if let Some(etag) = self.tablet_etag.read().unwrap_or_else(|e| e.into_inner()).clone() {
            if let Ok(hv) = HeaderValue::from_str(&etag) {
                tab_req = tab_req.header(IF_NONE_MATCH, hv);
            }
        }
        if let Ok(resp) = tab_req.send().await {
            if resp.status().as_u16() == 200 {
                if let Some(et) = resp.headers().get("etag").and_then(|v| v.to_str().ok()) {
                    *self.tablet_etag.write().unwrap_or_else(|e| e.into_inner()) = Some(et.to_string());
                }
                if let Ok(v) = resp.json::<Value>().await {
                    *self.tablet_prices.write().unwrap_or_else(|e| e.into_inner()) = v;
                }
            }
        }

        let payload = if let Some(a) = app {
            self.push_market_event(a)
        } else {
            self.build_effective_snapshot(None)
        };

        Ok(json!({
            "ok": true,
            "not_modified": not_modified,
            "snapshot": payload
        }))
    }

    pub fn get_tablet_prices(&self) -> Value {
        self.tablet_prices.read().unwrap_or_else(|e| e.into_inner()).clone()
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
            match entry {
                Some(mut e) => {
                    e.unit = normalize_unit(&e.unit).to_string();
                    e.updated_at = Self::now_secs() as i64;
                    cp.items.insert(key.trim().to_string(), e);
                }
                None => {
                    cp.items.remove(key.trim());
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
        Ok(self.push_market_event(app))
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
        Ok(self.push_market_event(app))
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

    fn currency_to_exalted(&self, cur: &str, amount: f64, d2e: f64, d2c: f64) -> f64 {
        let e_per_c = d2e / d2c.max(1.0);
        match cur.trim().to_lowercase().as_str() {
            "divine" | "div" => amount * d2e,
            "exalted" | "ex" => amount,
            "chaos" | "c" => amount * e_per_c,
            "mirror" => amount * d2e * 1000.0,
            "annul" => amount * e_per_c * 3.0,
            "vaal" | "regal" | "alch" => amount * 0.5,
            _ => amount,
        }
    }

    async fn call_trade2_relay(&self, relay_spec: Value) -> Result<Value, String> {
        let c = self.cfg.get();
        let url = format!("{}/api/desktop/trade2_relay", c.server_url.trim_end_matches('/'));
        let mut req = self.http.post(&url).json(&relay_spec);
        if !c.auth_token.trim().is_empty() {
            req = req.header(AUTHORIZATION, format!("Bearer {}", c.auth_token.trim()));
        }
        let resp = req
            .timeout(Duration::from_secs(14))
            .send()
            .await
            .map_err(|e| format!("云端应急中转失败：{e}"))?;
        let wrapped = resp.json::<Value>().await.map_err(|e| format!("解析中转响应失败：{e}"))?;
        let status = wrapped.get("status").and_then(|v| v.as_u64()).unwrap_or(502);
        if status == 200 {
            Ok(wrapped.get("data").cloned().unwrap_or_else(|| json!({})))
        } else {
            Err(format!("云端中转上游返回 HTTP {status}"))
        }
    }

    pub async fn execute_trade2_search(&self, params: Value) -> Result<Value, String> {
        let c = self.cfg.get();
        let realm = params
            .get("realm")
            .and_then(|v| v.as_str())
            .unwrap_or(&c.realm)
            .to_string();
        let is_cn = realm == "cn";
        let league = params
            .get("league")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .map(String::from)
            .unwrap_or_else(|| c.active_league(Some(&realm)));
        let cookie = c.active_poesessid(Some(&realm));
        let host = if is_cn {
            "https://poe.game.qq.com"
        } else {
            "https://www.pathofexile.com"
        };

        let idx = self.index();
        let body = build_trade2_search_payload(&params, &realm, idx);
        let search_url = format!("{host}/api/trade2/search/poe2/{}", urlencoding::encode(&league));

        let mut headers = HeaderMap::new();
        headers.insert(ACCEPT, HeaderValue::from_static("application/json"));
        headers.insert(
            reqwest::header::USER_AGENT,
            HeaderValue::from_str(&format!("PoE2LabOverlay/{APP_VERSION}")).unwrap_or_else(|_| HeaderValue::from_static("PoE2LabOverlay/3.0")),
        );
        if !cookie.is_empty() {
            if let Ok(hv) = HeaderValue::from_str(&format!("POESESSID={cookie}")) {
                headers.insert(COOKIE, hv);
            }
        }

        let mut via_relay = false;
        let search_data = match self
            .http
            .post(&search_url)
            .headers(headers.clone())
            .json(&body)
            .timeout(Duration::from_secs(10))
            .send()
            .await
        {
            Ok(resp) if resp.status().is_success() => {
                resp.json::<Value>().await.map_err(|e| format!("解析搜索结果失败：{e}"))?
            }
            Ok(resp) if !is_cn && c.trade_cloud_fallback => {
                let _ = resp.status();
                via_relay = true;
                self.call_trade2_relay(json!({
                    "action": "search",
                    "league": league,
                    "body": body
                }))
                .await?
            }
            Err(_) if !is_cn && c.trade_cloud_fallback => {
                via_relay = true;
                self.call_trade2_relay(json!({
                    "action": "search",
                    "league": league,
                    "body": body
                }))
                .await?
            }
            Ok(resp) => {
                let code = resp.status().as_u16();
                let raw_err = resp.text().await.unwrap_or_default();
                let api_msg = serde_json::from_str::<Value>(&raw_err)
                    .ok()
                    .and_then(|v| v.get("error").and_then(|e| e.get("message")).and_then(|m| m.as_str()).map(String::from))
                    .unwrap_or_default();
                let hint = match code {
                    401 | 403 => if is_cn {
                        "腾讯国服 POESESSID 无效或已过期，请点击顶部「一键绑定 POESESSID」扫码刷新"
                    } else {
                        "官方市集拒绝访问（401/403），可尝试重新绑定 POESESSID 或检查代理"
                    },
                    429 => "查询频率触发官方限流 (429)，请稍等 10 秒后再试",
                    400 => "查询参数被官方市集拒绝 (400)，请取消部分冷门词缀或放宽筛选条件重试",
                    _ => "请检查网络/加速器或国服 POESESSID 状态",
                };
                let full_err = if api_msg.is_empty() {
                    format!("官方市集返回 HTTP {code}：{hint}")
                } else {
                    format!("官方市集返回 HTTP {code} ({api_msg})：{hint}")
                };
                return Ok(json!({ "ok": false, "error": full_err }));
            }
            Err(e) => {
                return Ok(json!({
                    "ok": false,
                    "error": format!("连接官方市集失败：{e}（如开启加速器请确认已开启云端应急中转或在加速器添加本工具）")
                }));
            }
        };

        let qid = search_data.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let total = search_data.get("total").and_then(|v| v.as_u64()).unwrap_or(0);
        let ids: Vec<String> = search_data
            .get("result")
            .and_then(|v| v.as_array())
            .map(|arr| {
                arr.iter()
                    .filter_map(|v| v.as_str().map(String::from))
                    .take(10)
                    .collect()
            })
            .unwrap_or_default();

        if qid.is_empty() || ids.is_empty() {
            return Ok(json!({
                "ok": true,
                "realm": realm,
                "league": league,
                "query_id": qid,
                "portal_url": format!("{host}/trade2/search/poe2/{}/{}", urlencoding::encode(&league), qid),
                "total": total,
                "via_relay": via_relay,
                "listings": [],
                "summary": DenoisedPriceSummary::default()
            }));
        }

        let fetch_data = if via_relay {
            self.call_trade2_relay(json!({
                "action": "fetch",
                "query_id": qid,
                "ids": ids
            }))
            .await?
        } else {
            let fetch_url = format!("{host}/api/trade2/fetch/{}?query={}&realm=poe2", ids.join(","), urlencoding::encode(&qid));
            match self.http.get(&fetch_url).headers(headers).timeout(Duration::from_secs(10)).send().await {
                Ok(r) if r.status().is_success() => r.json::<Value>().await.unwrap_or_else(|_| json!({})),
                _ if !is_cn && c.trade_cloud_fallback => {
                    via_relay = true;
                    self.call_trade2_relay(json!({
                        "action": "fetch",
                        "query_id": qid,
                        "ids": ids
                    }))
                    .await?
                }
                _ => json!({ "result": [] }),
            }
        };

        let eff = self.build_effective_snapshot(Some(&realm));
        let mut rows: Vec<TradeListingRow> = Vec::new();
        if let Some(entries) = fetch_data.get("result").and_then(|v| v.as_array()) {
            for ent in entries {
                let lst = ent.get("listing").unwrap_or(&Value::Null);
                let item = ent.get("item").unwrap_or(&Value::Null);
                let price = lst.get("price").unwrap_or(&Value::Null);
                let amt = price.get("amount").and_then(|v| v.as_f64()).unwrap_or(0.0);
                let cur = price.get("currency").and_then(|v| v.as_str()).unwrap_or("").to_string();
                let ex_eq = self.currency_to_exalted(&cur, amt, eff.d2e, eff.d2c);
                let div_eq = round_dp(ex_eq / eff.d2e.max(1.0), 2);
                let name_en = item.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
                let type_en = item
                    .get("baseType")
                    .or_else(|| item.get("typeLine"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                let account = lst
                    .get("account")
                    .and_then(|a| a.get("name"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                let item_card = extract_listing_item_card(item, idx, is_cn);
                rows.push(TradeListingRow {
                    id: ent.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    account,
                    price_amount: amt,
                    price_currency: cur,
                    exalted_eq: round_dp(ex_eq, 1),
                    divine_eq: div_eq,
                    indexed: lst.get("indexed").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    is_instant: lst.get("hideout_token").is_some()
                        || lst.get("fee").and_then(|v| v.as_u64()).unwrap_or(0) > 0,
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
        }

        let summary = denoise_and_build_histogram(&mut rows, eff.d2e);
        let portal_url = format!("{host}/trade2/search/poe2/{}/{}", urlencoding::encode(&league), qid);

        Ok(json!({
            "ok": true,
            "realm": realm,
            "league": league,
            "query_id": qid,
            "portal_url": portal_url,
            "total": total,
            "via_relay": via_relay,
            "d2e": eff.d2e,
            "d2c": eff.d2c,
            "listings": rows,
            "summary": summary
        }))
    }
}

fn clean_poe_markup_inline(raw: &str) -> String {
    static PIPE_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\[[^\]|]+\|([^\]]+)\]").unwrap());
    static BR_RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\[([^\]]+)\]").unwrap());
    let s = PIPE_RE.replace_all(raw, "$1");
    BR_RE.replace_all(&s, "$1").trim().to_string()
}

fn extract_listing_item_card(item: &Value, idx: &OfflineMarketIndex, is_cn: bool) -> ListingItemCard {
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
    let ilvl = item.get("ilvl").and_then(|v| v.as_u64()).unwrap_or(0) as u32;
    let corrupted = item.get("corrupted").and_then(|v| v.as_bool()).unwrap_or(false);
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
            if pl.contains("quality") || pl.contains("品质") || pl.contains("品質") {
                if let Some(m) = NUM_RE.find(pval) {
                    quality = m.as_str().parse().unwrap_or(0);
                }
            } else if pl.contains("spirit") || pl.contains("精魂") {
                props.push(format!("精魂 {pval}"));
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

    let parse_mods = |field: &str, kind: &str| -> Vec<String> {
        let Some(arr) = item.get(field).and_then(|v| v.as_array()) else {
            return Vec::new();
        };
        arr.iter()
            .take(10)
            .filter_map(|entry| {
                let raw = if let Some(s) = entry.as_str() {
                    s.to_string()
                } else {
                    entry
                        .get("description")
                        .or_else(|| entry.get("text"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string()
                };
                let clean = clean_poe_markup_inline(&raw);
                if clean.is_empty() {
                    return None;
                }
                if is_cn || clean.chars().any(|c| ('\u{4e00}'..='\u{9fff}').contains(&c)) {
                    return Some(clean);
                }
                if let Some((_, Some(tpl), _)) = idx.match_mod_to_stat(&clean, kind, "") {
                    return Some(idx.render_stat_template_cn(&tpl, &clean));
                }
                Some(clean)
            })
            .collect()
    };

    ListingItemCard {
        rarity,
        ilvl,
        quality,
        corrupted,
        props: props.into_iter().take(6).collect(),
        enchants: parse_mods("enchantMods", "enchant"),
        implicits: parse_mods("implicitMods", "implicit"),
        fractured: parse_mods("fracturedMods", "fractured"),
        explicits: parse_mods("explicitMods", "explicit"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
                    { "type": "not", "filters": [{ "id": "explicit.stat_1000000001" }] },
                    { "type": "if", "filters": [{ "id": "explicit.stat_1000000002", "min": 10 }] },
                    { "type": "count", "min": 2, "filters": [
                        { "id": "explicit.stat_1", "min": 30 },
                        { "id": "explicit.stat_2", "min": 30 }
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
}
