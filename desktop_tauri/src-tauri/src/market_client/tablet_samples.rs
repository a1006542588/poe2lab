//! Realm-local reference prices for items *with* a stat, not a stat's additive
//! premium. Only observe an existing single-stat search or unfiltered fill.
//! Account names die with the batch; only scoped, dated medians are cached.
use super::{canonical_price_base, median, MarketUpdatedPayload, TradeListingRow};
use once_cell::sync::Lazy;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::RwLock;

static IDS: Lazy<HashMap<String, String>> = Lazy::new(|| {
    serde_json::from_str(include_str!("tablet_stat_ids.json")).expect("tablet stat dictionary")
});
const TTL: u64 = 1800;

#[derive(Hash, PartialEq, Eq)]
struct Key {
    realm: String,
    league: String,
    kind: String,
    stat: String,
    side: &'static str,
}
struct Quote {
    price: f64,
    count: usize,
    at: u64,
    de: f64,
    dc: f64,
}
#[derive(Default)]
pub(super) struct TabletSamples(RwLock<HashMap<Key, Quote>>);

// Sampling only the first page makes an expensive-first sort or a constrained
// price search particularly misleading. Empty fields in saved tabs are defaults.
fn representative_query(request: &Value) -> bool {
    let empty = |value: &Value| value.is_null() || value.as_str().is_some_and(|s| s.trim().is_empty());
    (empty(&request["sort"]) || request["sort"] == "price_asc")
        && ["account", "price_min", "price_max", "price_currency", "indexed", "sale_type", "fee_max"]
            .iter()
            .all(|&key| empty(&request[key]))
}

impl TabletSamples {
    pub fn observe(
        &self,
        request: &Value,
        market: &MarketUpdatedPayload,
        rows: &[TradeListingRow],
        now: u64,
    ) {
        if !market.available
            || market.stale
            || market.d2e <= 0.
            || market.d2c <= 0.
            || !representative_query(request)
        {
            return;
        }
        let mut target = None;
        for group in request["stat_groups"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|g| g["disabled"] != true)
        {
            if group["type"].as_str().is_some_and(|op| op != "and") {
                return;
            }
            for filter in group["filters"]
                .as_array()
                .into_iter()
                .flatten()
                .filter(|f| f["disabled"] != true)
            {
                let Some(id) = filter["id"].as_str() else {
                    return;
                };
                if id == "pseudo.pseudo_number_of_uses_remaining" {
                    continue;
                }
                if !IDS.contains_key(id) || target.replace(id).is_some() {
                    return;
                }
            }
        }
        if target.is_none() && request["price_sample"] != true {
            return;
        }
        let mut grouped: HashMap<Key, HashMap<String, f64>> = HashMap::new();
        for row in rows {
            let card = &row.item_card;
            let seller = row.account.trim().to_lowercase();
            if card.trade2_category != "map.tablet"
                || seller.is_empty()
                || row.suspect
                || row.exalted_eq <= 0.
                || !row.exalted_eq.is_finite()
            {
                continue;
            }
            let side = match card.rarity.as_str() {
                "magic" => "magic",
                "rare" => "rare",
                _ => continue,
            };
            let Some(base) = canonical_price_base(&row.item_type_en) else {
                continue;
            };
            let Some(kind) = base.strip_suffix(" Tablet") else {
                continue;
            };
            for line in &card.mod_details {
                let Some(id) = line.stat_id.as_deref() else {
                    continue;
                };
                if line.kind != "explicit" || target.is_some_and(|only| only != id) {
                    continue;
                }
                let Some(stat) = IDS.get(id) else { continue };
                let key = Key {
                    realm: market.realm.clone(),
                    league: market.league.clone(),
                    kind: kind.into(),
                    stat: stat.clone(),
                    side,
                };
                grouped
                    .entry(key)
                    .or_default()
                    .entry(seller.clone())
                    .and_modify(|p| *p = p.min(row.exalted_eq))
                    .or_insert(row.exalted_eq);
            }
        }
        let mut cache = self.0.write().unwrap_or_else(|e| e.into_inner());
        cache.retain(|_, q| q.at <= now && now - q.at < TTL);
        for (key, offers) in grouped {
            // Preserve the stronger same-rate batch until its own expiry.
            // Do not merge account counts across independent requests.
            if cache.get(&key).is_some_and(|old| {
                old.de == market.d2e && old.dc == market.d2c && old.count > offers.len()
            }) {
                continue;
            }
            let mut prices: Vec<f64> = offers.into_values().collect();
            prices.sort_by(f64::total_cmp);
            cache.insert(
                key,
                Quote {
                    price: median(&prices),
                    count: prices.len(),
                    at: now,
                    de: market.d2e,
                    dc: market.d2c,
                },
            );
        }
    }

    pub fn supplement(&self, tab: &mut Value, market: &MarketUpdatedPayload, now: u64) {
        if market.stale || tab["realm"] != market.realm || tab["league"] != market.league {
            return;
        }
        let cache = self.0.read().unwrap_or_else(|e| e.into_inner());
        for (key, q) in cache.iter() {
            if key.realm != market.realm
                || key.league != market.league
                || q.at > now
                || now - q.at >= TTL
                || q.de != market.d2e
                || q.dc != market.d2c
            {
                continue;
            }
            // Do not invent an association from a market alias. The stat must
            // also belong to this particular tablet in the client catalog.
            let Some(row) = tab["affix_prices"]
                .get_mut(&key.kind)
                .and_then(|b| b.get_mut(&key.stat))
            else {
                continue;
            };
            let price_key = format!("{}_ex", key.side);
            if row[&price_key].as_f64().is_some_and(|p| p > 0.) {
                continue;
            }
            row[price_key] = json!(q.price);
            row[format!("{}_count", key.side)] = json!(q.count);
            row[format!("{}_sampled_at", key.side)] = json!(q.at);
            row["source"] = if row["magic_ex"].is_number() && row["rare_ex"].is_number() {
                json!("trade2_live")
            } else {
                json!("trade2_partial")
            };
            row["low_sample"] = json!(row["low_sample"] == true || q.count < 5);
            row["sample_count"] = json!(row["sample_count"].as_u64().unwrap_or(0) + q.count as u64);
            row["updated_at"] = json!(row["updated_at"].as_u64().map_or(q.at, |t| t.min(q.at)));
            row["realm"] = json!(market.realm);
            row["league"] = json!(market.league);
            row["estimated"] = json!(false);
            row["stale"] = json!(false);
        }
        let count = tab["affix_prices"]
            .as_object()
            .into_iter()
            .flatten()
            .flat_map(|(_, b)| b.as_object().into_iter().flatten())
            .filter(|(_, r)| r["magic_ex"].is_number() || r["rare_ex"].is_number())
            .count();
        tab["live_override_count"] = json!(count);
    }
}

#[cfg(test)]
mod tests {
    use super::super::{ListingItemCard, ListingModDetail, MarketService};
    use super::*;
    use crate::config::ConfigStore;

    #[test]
    fn only_default_price_searches_contribute_to_reference_prices() {
        assert!(representative_query(&json!({})));
        assert!(representative_query(&json!({
            "sort":"price_asc", "account":"", "price_min":null, "price_max":"",
            "price_currency":"", "sale_type":null, "indexed":"", "fee_max":null,
            "status":"securable", "rarity":"rare", "collapse":false
        })));
        assert!(representative_query(&json!({
            "price_sample":true, "sort":"price_asc", "status":"available", "collapse":true
        })));
        for restricted in [
            json!({"sort":"price_desc"}), json!({"sort":"indexed_desc"}),
            json!({"price_min":20}), json!({"price_max":10}), json!({"price_currency":"divine"}),
            json!({"account":"seller"}), json!({"fee_max":100}), json!({"indexed":"1day"}),
            json!({"sale_type":"priced"}),
        ] {
            assert!(!representative_query(&restricted), "{restricted}");
        }
    }

    #[test]
    fn local_stat_batch_is_deduplicated_per_side_scoped_and_expires() {
        let tmp = tempfile::tempdir().unwrap();
        let service = MarketService::from_cache(
            ConfigStore::from_path(tmp.path().join("config.json")),
            json!({
                "source":"poe.ninja","league":"A","updated_at":MarketService::now_secs(),
                "rates":{"divine_to_exalted":200,"divine_to_chaos":20},
                "items":[{"name_en":"Breach Tablet","exalted":11}]
            }),
        );
        let (market, base) = service.patch_snapshot("global");
        let id = "explicit.stat_1083387327";
        let sid = "expedition_monsters_logbook_chance_+%";
        assert_eq!(IDS[id], sid);
        assert_eq!(
            IDS["explicit.stat_779964546"],
            "map_expedition_twinned_elites_surpassing_chance_%"
        );
        let listing = |account: &str, rarity: &str, price| TradeListingRow {
            account: account.into(),
            exalted_eq: price,
            item_type_en: "Expedition Tablet".into(),
            item_card: ListingItemCard {
                trade2_category: "map.tablet".into(),
                rarity: rarity.into(),
                mod_details: vec![ListingModDetail {
                    kind: "explicit".into(),
                    stat_id: Some(id.into()),
                    ..Default::default()
                }],
                ..Default::default()
            },
            ..Default::default()
        };
        let rows = [
            listing("A", "magic", 10.),
            listing("a", "magic", 80.),
            listing("b", "magic", 12.),
            listing("c", "rare", 50.),
            listing("d", "unique", 200.),
        ];
        let request = json!({"stat_groups":[{"type":"and","filters":[{"id":id}]}]});
        let samples = TabletSamples::default();
        for (field, value) in [
            ("sort", json!("price_desc")), ("price_min", json!(1)),
            ("price_max", json!(90)), ("price_currency", json!("exalted")),
        ] {
            let mut restricted = request.clone();
            restricted[field] = value;
            samples.observe(&restricted, &market, &rows, 99);
        }
        assert!(samples.0.read().unwrap().is_empty());
        samples.observe(&request, &market, &rows, 100);
        let single = [listing("new", "magic", 900.)];
        samples.observe(&request, &market, &single, 101);
        let mut tab = base.clone();
        samples.supplement(&mut tab, &market, 101);
        let row = &tab["affix_prices"]["Expedition"][sid];
        assert_eq!(
            (row["magic_ex"].as_f64(), row["rare_ex"].as_f64()),
            (Some(11.), Some(50.))
        );
        assert_eq!(row["sample_count"], 3);
        assert_eq!(row["magic_sampled_at"], 100);
        assert_eq!(row["low_sample"], true);
        assert_eq!(tab["live_override_count"], 1);
        let mut expired = base.clone();
        samples.supplement(&mut expired, &market, 100 + TTL);
        assert_eq!(expired["live_override_count"], 0);
        samples.observe(&request, &market, &single, 100 + TTL);
        samples.supplement(&mut expired, &market, 100 + TTL);
        assert_eq!(expired["affix_prices"]["Expedition"][sid]["magic_ex"], 900.);
        assert_eq!(expired["affix_prices"]["Expedition"][sid]["magic_count"], 1);
        let mut other = base.clone();
        other["league"] = json!("B");
        samples.supplement(&mut other, &market, 100 + TTL);
        assert_eq!(other["live_override_count"], 0);
    }
}
