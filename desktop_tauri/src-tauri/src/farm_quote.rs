//! Value one paste against a single *effective* market snapshot. The market
//! service already applied overrides, multipliers and currency conversions;
//! never fetch, switch realms, or apply those adjustments a second time.
use crate::market_client::{
    canonical_icon_key, canonical_price_base, parse_item_clipboard, parse_waystone_tier,
    shared_offline_index, strip_all_patch_tags, MarketUpdatedPayload, OfflineMarketIndex,
};
use once_cell::sync::Lazy;
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Quote {
    pub name: String,
    pub quantity: u32,
    pub unit_ex: Option<f64>,
    pub source: String,
    pub reason: String,
}

type Reason = &'static str;

fn check_snapshot(m: &MarketUpdatedPayload, realm: &str, league: &str) -> Result<(), Reason> {
    if m.realm != realm || league.trim().is_empty() || !m.league.eq_ignore_ascii_case(league) {
        return Err("区服或赛季不匹配，请刷新本服行情");
    }
    if !m.available {
        return Err("本服行情不可用");
    }
    if m.stale {
        return Err("行情已过期，请刷新后重新估价");
    }
    if !matches!(
        (realm, m.source.as_str(), m.source_mode.as_str()),
        ("global", "poe.ninja" | "poe.ninja/poe2", _) | ("cn", "poecurrency.top", "validated")
    ) {
        return Err("本服行情来源未通过校验");
    }
    Ok(())
}

pub fn valid_rate(m: &MarketUpdatedPayload, realm: &str, league: &str) -> Option<f64> {
    check_snapshot(m, realm, league).ok()?;
    (m.d2e.is_finite() && m.d2e > 1.0).then_some(m.d2e)
}

static CLASS: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)^(?:item\s*class|物品(?:类别|類別|分类|分類|种类|種類|类型|類型))\s*[:：]")
        .unwrap()
});
static RARITY: Lazy<Regex> =
    Lazy::new(|| Regex::new(r"(?i)^(?:rarity|稀\s*有\s*度)\s*[:：]").unwrap());
static STACK: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)^(?:stack\s*size|堆[叠疊][数數]量?|[数數]量)\s*[:：]\s*(.*)$").unwrap()
});
static LEVEL: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)\s*[(（]\s*(?:(?:level|lv\.?|等[级級])\s*([0-9]+)|([0-9]+)\s*[级級])\s*[)）]$")
        .unwrap()
});
static COUNT_FIRST: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)^(?:[x×*]\s*([0-9,，.]+)\s*|([+-]?[0-9,，.]+)(?:\s*[x×*个個枚]\s*|\s+))(.+)$")
        .unwrap()
});
static COUNT_LAST: Lazy<Regex> =
    Lazy::new(|| Regex::new(r"(?i)^(.+?)\s*[x×*]\s*([+-]?[0-9,，.]+)$").unwrap());
static MONEY: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)^([+-]?[0-9,，.]+)\s*(d|div|divine|e|ex|exa|exalt|c|chaos|神[圣聖]石?|崇高石?|混沌石?)$").unwrap()
});
static ITEM_LABEL: Lazy<Regex> = Lazy::new(|| {
    Regex::new(
        r"(?i)^\s*[◆★✦●▪▫•♦❖◈]*\s*【([^】]+)】(?:\s*(?:约|=|~)?<?[0-9]+(?:\.[0-9]+)?[DCE]\*?)?\s*$",
    )
    .unwrap()
});
static STATE_BADGE: Lazy<Regex> = Lazy::new(|| {
    Regex::new(r"(?i)[\[【]\s*(?:unidentified|corrupted|magic|rare|unique|未[鉴鑑]定|已?腐化|魔法|稀有|传奇|傳奇|暗金|(?:tier|level|lv\.?|等级|等級)\s*[0-9]+)\s*[\]】]").unwrap()
});

fn count(s: &str) -> Result<u32, String> {
    static NUMBER: Lazy<Regex> =
        Lazy::new(|| Regex::new(r"^(?:[0-9]+|[0-9]{1,3}(?:[,，][0-9]{3})+)$").unwrap());
    NUMBER
        .is_match(s)
        .then(|| s.replace([',', '，'], "").parse::<u32>().ok())
        .flatten()
        .filter(|n| (1..=1_000_000).contains(n))
        .ok_or_else(|| "数量须为 1 至 1,000,000 的整数".into())
}

fn amount(line: &str) -> Result<(&str, Option<u32>), String> {
    if parse_waystone_tier(line).is_some() {
        return Ok((line, None));
    }
    if let Some(c) = COUNT_LAST.captures(line) {
        return Ok((c.get(1).unwrap().as_str().trim(), Some(count(&c[2])?)));
    }
    if let Some(c) = MONEY.captures(line) {
        return Ok((c.get(2).unwrap().as_str(), Some(count(&c[1])?)));
    }
    if let Some(c) = COUNT_FIRST.captures(line) {
        let n = c.get(1).or_else(|| c.get(2)).unwrap().as_str();
        return Ok((c.get(3).unwrap().as_str().trim(), Some(count(n)?)));
    }
    if let Some((name, qty)) = line.rsplit_once(char::is_whitespace) {
        if currency(name.trim()).is_some()
            && !qty.is_empty()
            && qty
                .chars()
                .all(|c| c.is_ascii_digit() || matches!(c, '-' | '+' | ',' | '，' | '.'))
        {
            return Ok((name.trim(), Some(count(qty)?)));
        }
    }
    Ok((line, None))
}

fn currency(s: &str) -> Option<&'static str> {
    Some(match s.to_ascii_lowercase().as_str() {
        "d" | "div" | "divine" | "divine orb" | "divine orbs" | "神圣" | "神聖" | "神圣石"
        | "神聖石" => "Divine Orb",
        "e" | "ex" | "exa" | "exalt" | "exalted orb" | "exalted orbs" | "崇高" | "崇高石" => {
            "Exalted Orb"
        }
        "c" | "chaos" | "chaos orb" | "chaos orbs" | "混沌" | "混沌石" => "Chaos Orb",
        _ => return None,
    })
}

#[derive(Default)]
struct Input {
    name: String,
    quantity: u32,
    unique: Option<bool>,
    unique_base: Option<String>,
    block: Option<Reason>,
}

fn short_line(raw: &str) -> Result<Input, String> {
    // Split before stripping so a suffix such as "=5D ×3" doesn't swallow
    // the quantity. Split again only to handle an outer highlight wrapper.
    let (s, a) = amount(raw)?;
    // "【探险碑牌】 12E" is a labeled tablet, not a stack of 12 E.
    let title = ITEM_LABEL.replace(s, "$1");
    let clean = strip_all_patch_tags(&title);
    let (s, b) = amount(clean.trim())?;
    if a.is_some() && b.is_some() {
        return Err("物品数量重复，请每行只填一次".into());
    }
    let name = currency(s).unwrap_or(s).to_string();
    Ok(Input {
        name,
        quantity: a.or(b).unwrap_or(1),
        block: STATE_BADGE
            .is_match(raw)
            .then_some("含物品状态或等级标记，请复制完整物品核对"),
        ..Default::default()
    })
}

fn level_suffix(s: &str) -> (&str, Option<u32>) {
    let Some(c) = LEVEL.captures(s) else {
        return (s, None);
    };
    let level = c
        .get(1)
        .or_else(|| c.get(2))
        .and_then(|m| m.as_str().parse().ok());
    if level.is_some() {
        (&s[..c.get(0).unwrap().start()], level)
    } else {
        (s, None)
    }
}

fn copied(raw: &str) -> Result<Input, String> {
    let normalized;
    let raw = if raw.contains('【') {
        normalized = raw
            .lines()
            .map(|s| ITEM_LABEL.replace(s, "$1"))
            .collect::<Vec<_>>()
            .join("\n");
        &normalized
    } else {
        raw
    };
    let item = parse_item_clipboard(raw);
    if !item.ok {
        return Err("物品文本不完整，请重新复制".into());
    }
    // The shared parser tolerates partial game text for search. Accounting
    // must not turn malformed or zero stacks into one item.
    let mut stack = None;
    for c in item
        .raw_cleaned
        .lines()
        .filter_map(|l| STACK.captures(l.trim()))
    {
        let mut parts = c[1].split(['/', '／']).map(str::trim);
        let n = count(parts.next().unwrap())?;
        if stack.is_some()
            || parts
                .next()
                .map(count)
                .transpose()?
                .is_some_and(|max| n > max)
            || parts.next().is_some()
        {
            return Err("堆叠数量重复或超出堆叠上限".into());
        }
        stack = Some(n);
    }
    let unique = item.rarity == "传奇";
    let (name, amount_in_title) = if item.rarity == "通货" {
        amount(&item.name)?
    } else {
        (item.name.as_str(), None)
    };
    if stack.is_some() && amount_in_title.is_some() && stack != amount_in_title {
        return Err("名称数量与堆叠数量不一致，请重新复制".into());
    }
    let mut input = Input {
        name: name.into(),
        quantity: stack.or(amount_in_title).unwrap_or(item.stack_size),
        unique: Some(unique),
        unique_base: (unique && item.name != item.base_type).then(|| item.base_type_en.clone()),
        block: None,
    };
    let cat = item.trade2_category.split('.').next().unwrap_or_default();
    input.block = if STATE_BADGE.is_match(raw.split("--------").next().unwrap_or_default()) {
        Some("含额外状态或等级标记，请手动核对")
    } else if item.unidentified {
        Some("未鉴定物品请手动估价")
    } else if item.corrupted {
        Some("腐化物品请单独估价")
    } else if matches!(item.rarity.as_str(), "稀有" | "魔法") {
        Some("稀有或魔法物品需按词缀估价")
    } else if !unique
        && (matches!(cat, "weapon" | "armour" | "accessory" | "jewel" | "flask")
            || !item.explicits.is_empty()
            || !item.fractured.is_empty()
            || !item.enchants.is_empty()
            || !item.implicits.is_empty()
            || item.quality > 0
            || item.sockets > 0)
    {
        Some("装备、品质或词缀影响价值，请手动估价")
    } else if item.rarity.is_empty() && !matches!(cat, "currency" | "gem") {
        Some("缺少可核对的稀有度，请手动估价")
    } else if !unique
        && matches!(
            item.trade2_category.as_str(),
            "map.logbook" | "map.barya" | "map.ultimatum"
        )
    {
        Some("区域等级或奖励影响价值，请手动估价")
    } else {
        None
    };
    if cat == "gem" && !unique {
        match (level_suffix(&input.name).1, item.gem_level) {
            (Some(a), b) if a != b => input.block = Some("宝石等级不一致"),
            (None, 0) => input.block = Some("缺少宝石等级"),
            (None, n) => input.name.push_str(&format!(" (Level {n})")),
            _ => {}
        }
    }
    if item.trade2_category == "map.waystone" && !unique {
        let tier = item.waystone_tier;
        if !(1..=16).contains(&tier) || parse_waystone_tier(&input.name).is_some_and(|n| n != tier)
        {
            input.block = Some("引路石等阶缺失或不一致");
        } else if input.block.is_none() {
            input.name = format!("Waystone (Tier {tier})");
        }
    }
    Ok(input)
}

fn inputs(text: &str) -> Result<Vec<Input>, String> {
    if text.len() > 64 * 1024 {
        return Err("单次粘贴请控制在 64 KiB 以内".into());
    }
    let text = text
        .replace("\r\n", "\n")
        .replace(['\r', '\u{2028}', '\u{2029}'], "\n");
    let text = text.trim_start_matches('\u{feff}').trim();
    let lines = || text.lines().map(str::trim).filter(|s| !s.is_empty());
    let has_class = lines().any(|s| CLASS.is_match(s));
    let rich = has_class || lines().any(|s| RARITY.is_match(s));
    let mut out = Vec::new();
    if rich {
        let header = if has_class { &*CLASS } else { &*RARITY };
        if !header.is_match(text)
            || (has_class
                && lines().filter(|l| RARITY.is_match(l)).count()
                    > lines().filter(|l| CLASS.is_match(l)).count())
        {
            return Err("请把简写清单和完整物品文本分批预览，避免漏记。".into());
        }
        let mut start = None;
        let mut pos = 0;
        for line in text.split_inclusive('\n') {
            if header.is_match(line.trim()) {
                if let Some(prev) = start.replace(pos) {
                    if out.len() >= 99 {
                        return Err("单次最多识别 100 件物品".into());
                    }
                    out.push(copied(&text[prev..pos])?);
                }
            }
            pos += line.len();
        }
        out.push(copied(&text[start.unwrap()..])?);
    } else {
        for line in lines() {
            if out.len() >= 100 {
                return Err("单次最多识别 100 件物品".into());
            }
            if line.starts_with("----") || STACK.is_match(line) {
                return Err("缺少物品标题，请复制完整物品或使用「物品名 ×数量」".into());
            }
            out.push(short_line(line)?);
        }
    }
    if out.is_empty()
        || out.iter().any(|i| {
            i.name.trim().is_empty()
                || i.name.chars().count() > 160
                || !(1..=1_000_000).contains(&i.quantity)
        })
    {
        return Err("请粘贴有效物品文本，或每行填写「物品名 ×数量」".into());
    }
    Ok(out)
}

// Keep numbers and punctuation (notably decimal points). Broad search
// normalization would collapse "T1.5" into "T15", or merge distinct names.
fn key(idx: &OfflineMarketIndex, raw: &str) -> String {
    let simple = (!raw.is_ascii()).then(|| idx.translate_item_to_cn(raw));
    let (base, level) = level_suffix(simple.as_deref().unwrap_or(raw));
    let map = canonical_icon_key(base);
    let mut k = currency(base)
        .or(map.as_deref())
        .unwrap_or(base)
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .replace('’', "'")
        .to_lowercase();
    if let Some(level) = level {
        k.push_str(&format!(" (level {level})"));
    }
    k
}

// Only fall back to dictionary translation *after* checking the original
// language. The dictionary is one-to-one, while market names can collide.
fn translated_key(idx: &OfflineMarketIndex, raw: &str) -> String {
    let (base, level) = level_suffix(raw);
    let mut other = if base.is_ascii() {
        idx.translate_item_to_cn(base)
    } else {
        idx.translate_item_to_en(base)
    };
    if let Some(n) = level {
        other.push_str(&format!(" (Level {n})"));
    }
    key(idx, &other)
}

fn unique_row(row: &Value) -> bool {
    row["unique"] == true
        || ["category", "api_type", "rarity"]
            .iter()
            .filter_map(|k| row[*k].as_str())
            .any(|v| {
                v.to_ascii_lowercase().contains("unique")
                    || v.contains("传奇")
                    || v.contains("傳奇")
                    || v.contains("暗金")
            })
}

fn fixed(row: &Value) -> bool {
    row["price_source"] == "custom_item" && row["is_custom"] == true
}

// Index every spelling, but not a unique's base, a different tier, or an
// unqualified alias for a level-specific item. Keep collisions for review.
fn index<'a>(
    m: &'a MarketUpdatedPayload,
    idx: &OfflineMarketIndex,
) -> HashMap<String, Vec<&'a Value>> {
    let mut out: HashMap<String, Vec<&Value>> = HashMap::new();
    for row in &m.items {
        if !row["realm"].is_null() && row["realm"] != m.realm
            || !row["league"].is_null()
                && !row["league"]
                    .as_str()
                    .is_some_and(|l| l.eq_ignore_ascii_case(&m.league))
        {
            continue;
        }
        let names = ["name_en", "name_cn"]
            .into_iter()
            .filter_map(|k| row[k].as_str())
            .map(str::trim)
            .filter(|s| !s.is_empty());
        let Some(primary) = names.clone().next() else {
            continue;
        };
        let identity = key(idx, primary);
        let unique = unique_row(row);
        let map = canonical_icon_key(&identity);
        let level = names.clone().find_map(|s| level_suffix(s).1);
        let explicit = row["gem_level"].as_u64().or_else(|| row["level"].as_u64());
        if explicit.is_some_and(|n| n > u32::MAX as u64 || level.is_some_and(|l| l as u64 != n)) {
            continue;
        }
        let level = level.or(explicit.map(|n| n as u32));
        // In a unique row, aliases sometimes contain its ordinary base.
        // Only the two official title fields identify the unique.
        for s in names.chain(
            row["aliases"]
                .as_array()
                .filter(|_| !unique)
                .into_iter()
                .flatten()
                .filter_map(Value::as_str),
        ) {
            let mut k = key(idx, s);
            if k.is_empty()
                || (unique && canonical_price_base(&k).is_some())
                || canonical_icon_key(&k) != map
            {
                continue;
            }
            match (level, level_suffix(&k).1) {
                (Some(n), None) => k.push_str(&format!(" (level {n})")),
                (a, b) if a != b => continue,
                _ => {}
            }
            let bucket = out.entry(k).or_default();
            if !bucket.last().is_some_and(|prev| std::ptr::eq(*prev, row)) {
                bucket.push(row);
            }
        }
    }
    out
}

type Price = Result<(f64, Reason, Reason), Reason>;

fn feed_source(realm: &str) -> Reason {
    if realm == "cn" {
        "cn_live"
    } else {
        "global"
    }
}

fn row_price(row: &Value, m: &MarketUpdatedPayload) -> Price {
    if row["suppressed"] == true || row["is_zero_override"] == true {
        return Err("该物品已在自定义物价中隐藏");
    }
    if row["estimated"] == true {
        return Err("仅有推算价，请手动估价");
    }
    let source = match row["price_source"].as_str().unwrap_or_default() {
        "custom_item" if fixed(row) => "custom_item",
        "custom_rate" if row["is_custom"] == true => "custom_rate",
        "custom_category" if row["is_custom"] == true => "custom_category",
        "trade2_sample" => "trade2_sample",
        "" => feed_source(&m.realm),
        "global" | "poe.ninja" | "poe.ninja/poe2" if m.realm == "global" => "global",
        "cn_live" | "cn_live_api" | "poecurrency.top" if m.realm == "cn" => "cn_live",
        _ => return Err("单品行情来源与区服不符"),
    };
    if !fixed(row) {
        if row["stale"] == true {
            return Err("单品行情已过期");
        }
        // The validated CN currency feed reserves listings=0 for its
        // rate-based quotes (price_basis identifies the actual source).
        // On ninja a listing count of 1 or 2 really is a thin market.
        let thin = row["listings"].as_u64().is_some_and(|count| {
            count < 3
                && !(m.realm == "cn"
                    && count == 0
                    && row["price_basis"]
                        .as_str()
                        .is_some_and(|s| !s.trim().is_empty()))
        });
        if thin
            || ["low_confidence", "lowConfidence", "partial"]
                .iter()
                .any(|k| row[*k] == true)
            || [
                "sample_count",
                "sample_size",
                "listing_count",
                "listingCount",
            ]
            .iter()
            .any(|k| !row[*k].is_null() && row[*k].as_u64().unwrap_or_default() < 3)
            || matches!(row["confidence"].as_str(), Some("low" | "insufficient"))
        {
            return Err("有效行情样本不足，请手动估价");
        }
        if source == "trade2_sample"
            && (row["realm"] != m.realm
                || row["league"] != m.league
                || row["d2e"].as_f64() != Some(m.d2e)
                || row["d2c"].as_f64() != Some(m.d2c)
                || row["sample_count"].as_u64().unwrap_or_default() < 3
                || !row["sampled_at"].as_i64().is_some_and(|ts| {
                    (0..1800).contains(&chrono::Utc::now().timestamp().saturating_sub(ts))
                }))
        {
            return Err("市集样本已过期或与本次行情不一致");
        }
    }
    let unit = row["exalted"]
        .as_f64()
        .or_else(|| {
            row["divine"]
                .as_f64()
                .filter(|_| m.d2e > 1.0)
                .map(|d| d * m.d2e)
        })
        .filter(|v| v.is_finite() && *v > 0.0)
        .ok_or("缺少正数单价，请手动估价")?;
    let why = match source {
        "custom_item" => "本服自定义单价",
        "custom_rate" => "本服自定义汇率或倍率",
        "custom_category" => "本服自定义分类倍率",
        "trade2_sample" => "本服同赛季市集样本",
        "cn_live" => "国服 poecurrency.top 校验行情",
        _ => "国际服 poe.ninja 行情",
    };
    Ok((unit, source, why))
}

fn lookup(item: &Input, k: &str, rows: &[&Value], m: &MarketUpdatedPayload) -> Price {
    if let Some(reason) = item.block {
        return Err(reason);
    }
    if rows.is_empty() && item.unique != Some(true) {
        // E is the accounting unit. D and C come from this exact snapshot,
        // never from hardcoded league rates or a second cache.
        let source = if m.is_custom_rate {
            "custom_rate"
        } else {
            feed_source(&m.realm)
        };
        return match currency(k) {
            Some("Exalted Orb") => Ok((1.0, feed_source(&m.realm), "崇高石本位")),
            Some("Divine Orb") if m.d2e.is_finite() && m.d2e > 1.0 => {
                Ok((m.d2e, source, "本服神圣石汇率"))
            }
            Some("Chaos Orb")
                if m.d2e.is_finite() && m.d2e > 1.0 && m.d2c.is_finite() && m.d2c > 1.0 =>
            {
                Ok((m.d2e / m.d2c, source, "本服混沌石汇率"))
            }
            _ => Err("本服同赛季暂无精确报价，请手动估价"),
        };
    }
    let mut hits: Vec<_> = rows
        .iter()
        .copied()
        .filter(|row| {
            item.unique.is_none_or(|u| unique_row(row) == u)
                && item.unique_base.as_ref().is_none_or(|base| {
                    row["base_type"]
                        .as_str()
                        .or_else(|| row["baseType"].as_str())
                        .is_none_or(|s| s.is_empty() || base.eq_ignore_ascii_case(s))
                })
                && row["unidentified"] != true
                && row["identified"] != false
                && row["corrupted"] != true
                && row["quality"].as_f64().unwrap_or_default() == 0.0
                && row["gem_quality"].as_f64().unwrap_or_default() == 0.0
                && row["variant"].as_str().is_none_or(|v| v.trim().is_empty())
                && !matches!(
                    row["rarity"].as_str(),
                    Some("magic" | "rare" | "魔法" | "稀有")
                )
        })
        .collect();
    if hits.iter().any(|row| fixed(row)) {
        hits.retain(|row| fixed(row));
    }
    match hits.as_slice() {
        [row] => row_price(row, m),
        [] => Err("鉴定状态或稀有度不同，请手动估价"),
        _ => Err("同名物品有多条行情，请手动确认"),
    }
}

pub fn identify(
    text: &str,
    market: &MarketUpdatedPayload,
    realm: &str,
    league: &str,
) -> Result<Vec<Quote>, String> {
    let items = inputs(text)?;
    let snapshot = check_snapshot(market, realm, league);
    let idx = shared_offline_index();
    let rows = if snapshot.is_ok() {
        index(market, &idx)
    } else {
        HashMap::new()
    };
    Ok(items
        .into_iter()
        .map(|item| {
            let k = key(&idx, &item.name);
            let result = snapshot.and_then(|_| {
                let candidates = rows
                    .get(&k)
                    .or_else(|| rows.get(&translated_key(&idx, &item.name)));
                lookup(
                    &item,
                    &k,
                    candidates.map(Vec::as_slice).unwrap_or_default(),
                    market,
                )
            });
            let (unit_ex, source, reason) = match result {
                Ok((value, _, _)) if value > 1_000_000_000.0 => {
                    (None, "unpriced", "单价超出记账范围")
                }
                Ok((value, src, reason)) => (Some(value), src, reason),
                Err(reason) => (None, "unpriced", reason),
            };
            Quote {
                name: item.name,
                quantity: item.quantity,
                unit_ex,
                source: source.into(),
                reason: reason.into(),
            }
        })
        .collect())
}

#[cfg(test)]
mod tests;
