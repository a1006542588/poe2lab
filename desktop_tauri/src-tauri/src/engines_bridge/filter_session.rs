//! A filter is compiled for one client realm, league and quotation snapshot.
//! Front-end exchange rates are not authoritative: older editors sent those
//! separately, possibly before a realm switch.
use super::*;
use crate::market_client::MarketUpdatedPayload;
use poe2lab_engines::filter_engine::{compile_filter_with_uniques, MarketRates};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

pub(super) struct Preview {
    pub compiled: CompiledFilterResult,
    pub token: String,
    pub status: String,
}

fn good_quote(item: &Value) -> bool {
    if item["suppressed"] == true || item["estimated"] == true {
        return false;
    }
    if item["price_source"] == "custom_item" {
        return true;
    }
    !["stale", "low_confidence", "lowConfidence", "partial"]
        .iter()
        .any(|k| item[*k] == true)
        && ![
            "sample_count",
            "sample_size",
            "listing_count",
            "listingCount",
            "listings",
        ]
        .iter()
        .any(|k| !item[*k].is_null() && item[*k].as_f64().unwrap_or(0.0) < 3.0)
        && !matches!(item["confidence"].as_str(), Some("low" | "insufficient"))
}

fn quotes(
    snap: &MarketUpdatedPayload,
    realm: &str,
    league: &str,
) -> (MarketRates, Vec<String>, bool) {
    let mut rates = MarketRates {
        divine_to_exalted: 0.0,
        divine_to_chaos: 0.0,
        item_exalted_prices: HashMap::new(),
    };
    let valid_source = matches!(
        (realm, snap.source.as_str(), snap.source_mode.as_str()),
        ("global", "poe.ninja", _) | ("cn", "poecurrency.top", "validated")
    );
    if !valid_source
        || !snap.available
        || snap.stale
        || realm != snap.realm
        || !league.eq_ignore_ascii_case(&snap.league)
        || league.is_empty()
        || ![snap.d2e, snap.d2c]
            .iter()
            .all(|v| v.is_finite() && *v > 0.0)
    {
        return (rates, vec![], false);
    }
    rates.divine_to_exalted = snap.d2e;
    rates.divine_to_chaos = snap.d2c;
    let mut overrides = HashMap::new();
    let mut ambiguous = HashSet::new();
    let mut uniques = BTreeSet::new();
    let catalog = get_filter_catalog();
    for item in &snap.items {
        let price = item["exalted"]
            .as_f64()
            .filter(|n| n.is_finite() && *n > 0.0);
        let unique = ["api_type", "category"]
            .iter()
            .filter_map(|k| item[*k].as_str())
            .any(|kind| {
                kind.to_ascii_lowercase().contains("unique")
                    || kind.contains("传奇")
                    || kind.contains("暗金")
            });
        if unique {
            if good_quote(item) && price.is_some_and(|v| v >= 10.0) {
                if let Some(base) = item["base_type"]
                    .as_str()
                    .or_else(|| item["baseType"].as_str())
                    .and_then(|name| catalog.canonical_base(name))
                {
                    uniques.insert(base);
                }
            }
            // Do not value a regular base from the price of its unique.
            continue;
        }
        let Some(name) = ["name_en", "name_cn"]
            .iter()
            .filter_map(|k| item[*k].as_str())
            .find_map(|name| catalog.canonical_base(name))
        else {
            continue;
        };
        let Some(ex) = price.filter(|_| good_quote(item)) else {
            ambiguous.insert(name);
            continue;
        };
        if item["price_source"] == "custom_item" {
            overrides.insert(name, ex);
        } else if rates
            .item_exalted_prices
            .insert(name.clone(), ex)
            .is_some_and(|old| old != ex)
        {
            ambiguous.insert(name);
        }
    }
    rates
        .item_exalted_prices
        .entry("Exalted Orb".into())
        .or_insert(1.0);
    rates
        .item_exalted_prices
        .entry("Chaos Orb".into())
        .or_insert(snap.d2e / snap.d2c);
    rates
        .item_exalted_prices
        .retain(|name, _| !ambiguous.contains(name));
    rates.item_exalted_prices.extend(overrides);
    (rates, uniques.into_iter().collect(), true)
}

pub(super) fn compile(
    request: &mut FilterCompileRequest,
    snap: &MarketUpdatedPayload,
    realm: &str,
    league: &str,
) -> Result<Preview, String> {
    if request.appearance.voice_pack_id == "default" {
        request.appearance.voice_pack_id = "xinglan_sweet".into();
    }
    request.appearance.validate_audio()?;
    request.appearance.strategy =
        get_filter_catalog().normalize_strategy(&request.appearance.strategy)?;
    let (rates, uniques, live) = quotes(snap, realm, league);
    request.rates = rates;
    let mut compiled = compile_filter_with_uniques(request, &uniques);
    remap_compiled_voice_cues_to_mp3(&mut compiled);
    scope_filter_voices(&mut compiled, request.appearance.voice_pack_id.trim());
    let server = if realm == "cn" { "国服" } else { "国际服" };
    let status = if live {
        format!(
            "{server} · {league} · {} {} · {} 种高价暗金底材",
            snap.source,
            snap.updated_at,
            uniques.len()
        )
    } else {
        format!("{server} · {league} · 无匹配的新鲜行情，按缺价策略处理")
    };
    let header = status.replace(['\r', '\n'], " ");
    compiled.filter_text.insert_str(0, &format!("# {header}\n"));
    let mut digest = Sha256::new();
    digest.update(
        serde_json::to_vec(&(
            realm,
            league,
            &snap.source,
            &snap.source_mode,
            &snap.updated_at,
            live,
        ))
        .map_err(|_| "行情信息异常")?,
    );
    digest.update(compiled.filter_text.as_bytes());
    Ok(Preview {
        compiled,
        status,
        token: format!("{:x}", digest.finalize()),
    })
}

pub(super) fn filename(name: &str, realm: &str, league: &str) -> String {
    let label: String = league
        .chars()
        .filter(|ch| ch.is_alphanumeric())
        .take(16)
        .collect();
    let hash = format!("{:x}", Sha256::digest(league.as_bytes()));
    let server = if realm == "cn" { "CN" } else { "Global" };
    let stem = name.trim_end_matches(".filter");
    format!("{stem}_{server}_{label}_{}.filter", &hash[..8])
}

pub(super) fn protection(request: &FilterCompileRequest) -> String {
    // A separate prelude leaves the imported sequence (including all Continue
    // rules) intact; it only intercepts explicit locks and progression items.
    let mut text = String::from("Show\n    Class \"Quest Items\" \"Instance Local Items\"\n\n");
    for base in &request.appearance.strategy.locked_bases {
        let op = if request.appearance.compat_price_patch {
            ""
        } else {
            "== "
        };
        text.push_str(&format!(
            "Show\n    BaseType {op}\"{base}\"\n    SetFontSize 42\n\n"
        ));
    }
    text
}

#[cfg(test)]
mod tests {
    use super::*;
    use poe2lab_engines::filter_engine::{FilterAppearanceConfig, FilterPresetId};

    fn snapshot() -> MarketUpdatedPayload {
        MarketUpdatedPayload {
            realm: "global".into(),
            league: "A".into(),
            source: "poe.ninja".into(),
            source_mode: "".into(),
            available: true,
            stale: false,
            cached_item_count: 0,
            updated_at: "fixture".into(),
            d2e: 120.,
            d2c: 60.,
            is_custom_rate: false,
            item_count: 7,
            ticker_items: vec![],
            watchlist_items: vec![],
            items: vec![
                json!({"name_en":"Chaos Orb","exalted":0.5,"sample_count":2}),
                json!({"name_en":"Vaal Orb","exalted":4.0}),
                json!({"name_en":"Regal Orb","exalted":3.0,"stale":true}),
                json!({"name_en":"Unique A","category":"传奇","base_type":"Heavy Belt","exalted":3.0}),
                json!({"name_en":"Unique B","category":"传奇","base_type":"Heavy Belt","exalted":80.0}),
                json!({"name_en":"Orb of Alchemy","exalted":2.0}),
                json!({"name_en":"Orb of Alchemy","exalted":3.0}),
            ],
        }
    }

    #[test]
    fn prices_are_bound_to_realm_league_confidence_and_unique_bases() {
        let mut snap = snapshot();
        let (rates, unique, live) = quotes(&snap, "global", "A");
        assert!(live);
        assert_eq!(unique, vec!["Heavy Belt"]);
        for name in ["Chaos Orb", "Orb of Alchemy", "Heavy Belt", "Regal Orb"] {
            assert!(!rates.item_exalted_prices.contains_key(name));
        }
        assert_eq!(rates.item_exalted_prices["Vaal Orb"], 4.0);
        assert!(!quotes(&snap, "global", "B").2);
        assert!(!quotes(&snap, "cn", "A").2);
        snap.realm = "cn".into();
        snap.source = "poecurrency.top".into();
        snap.source_mode = "public".into();
        assert!(!quotes(&snap, "cn", "A").2);
        snap.source_mode = "validated".into();
        assert!(quotes(&snap, "cn", "A").2);
        snap.stale = true;
        assert!(!quotes(&snap, "cn", "A").2);
    }

    #[test]
    fn preview_token_tracks_price_and_strategy_and_names_do_not_collide() {
        let mut req = FilterCompileRequest {
            preset: FilterPresetId::EndgameMf5e,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates: MarketRates::default(),
            custom_rules: vec![],
        };
        let mut snap = snapshot();
        let preview = compile(&mut req, &snap, "global", "A").unwrap();
        let same = compile(&mut req, &snap, "global", "A").unwrap();
        assert_eq!(preview.token, same.token);
        snap.items[1]["exalted"] = json!(2.5);
        let new = compile(&mut req, &snap, "global", "A").unwrap();
        assert_ne!(preview.token, new.token);
        req.appearance.strategy.locked_bases.push("Vaal Orb".into());
        assert_ne!(
            new.token,
            compile(&mut req, &snap, "global", "A").unwrap().token
        );
        assert!(protection(&req).contains("Vaal Orb"));
        assert_ne!(
            filename("a.filter", "cn", "A"),
            filename("a.filter", "global", "A")
        );
        assert_ne!(
            filename("a.filter", "cn", "A"),
            filename("a.filter", "cn", "A+")
        );
    }
}
