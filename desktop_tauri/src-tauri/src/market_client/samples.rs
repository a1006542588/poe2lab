//! An explicit, single-item request for missing map prices. No polling,
//! pagination or storage of account names, query IDs or trade credentials.
use super::{
    canonical_icon_key, canonical_price_base, map_types, median, parse_waystone_tier, round_dp,
    AppHandle, HashSet, MarketService, MarketUpdatedPayload, RwLock,
};
use serde_json::{json, Value};

const MAX_AGE: u64 = 30 * 60;
const MIN_SELLERS: usize = 3;

#[derive(Default)]
pub(super) struct Samples {
    rows: RwLock<Vec<Value>>,
    busy: tokio::sync::Mutex<u64>,
}

fn contains(rows: &[Value], key: &str) -> bool {
    rows.iter().any(|row| {
        (row["name_en"] == key || row["name_cn"] == key)
            && (row["price_source"] == "custom_item"
                || row["suppressed"] == true
                || row["stale"] != true)
    })
}

impl Samples {
    pub(super) fn append(
        &self,
        items: &mut Vec<Value>,
        realm: &str,
        league: &str,
        de: f64,
        dc: f64,
    ) {
        let now = MarketService::now_secs();
        let rows = self.rows.read().unwrap_or_else(|e| e.into_inner());
        for row in rows.iter() {
            if row["realm"] != realm
                || row["league"] != league
                || row["d2e"] != de
                || row["d2c"] != dc
                || !row["sampled_at"]
                    .as_u64()
                    .is_some_and(|ts| ts <= now && now - ts < MAX_AGE)
            {
                continue;
            }
            if let Some(key) = row["name_en"].as_str().filter(|key| !contains(items, key)) {
                items.retain(|old| {
                    !(old["stale"] == true && (old["name_en"] == key || old["name_cn"] == key))
                });
                let mut item = row.clone();
                item["id"] = json!(format!("trade2_sample::{realm}::{league}::{key}"));
                items.push(item);
            }
        }
    }

    fn insert(&self, row: Value) {
        let mut rows = self.rows.write().unwrap_or_else(|e| e.into_inner());
        rows.retain(|old| old["realm"] != row["realm"] || old["name_en"] != row["name_en"]);
        rows.push(row);
    }
}

fn missing(
    snap: &MarketUpdatedPayload,
    realm: &str,
    league: &str,
    key: &str,
) -> Result<(), String> {
    if !snap.available
        || snap.stale
        || snap.realm != realm
        || league.is_empty()
        || !snap.league.eq_ignore_ascii_case(league)
        || snap.d2e <= 0.
        || snap.d2c <= 0.
    {
        return Err("请先刷新当前区服、赛季的行情与汇率，再补齐缺价。".into());
    }
    if contains(&snap.items, key) {
        return Err("该物品已有本服价格或自定义设置，已保留原值。".into());
    }
    Ok(())
}

fn params(realm: &str, league: &str, key: &str) -> Result<Value, String> {
    let unique = map_types::unique(key);
    if realm == "cn" && unique.is_some_and(|(_, cn, _)| cn.is_empty()) {
        return Err("该传奇石板暂未列入国服市集字典。".into());
    }
    let base = unique.map_or(key, |(_, _, base)| base);
    let category = if parse_waystone_tier(base).is_some() {
        "map.waystone"
    } else {
        "map.tablet"
    };
    Ok(json!({
        "realm":realm, "league":league, "price_sample":true, "item_category":category,
        "item_type":base, "item_name":unique.map(|(name,_,_)| name),
        "rarity":if unique.is_some() {"unique"} else {"nonunique"},
        "status":if realm == "cn" {"securable"} else {"available"},
        "collapse":true, "sort":"price_asc"
    }))
}

fn sample(snapshot: &MarketUpdatedPayload, key: &str, result: &Value) -> Result<Value, String> {
    if result["via_relay"] == true {
        return Err("补价只使用直连市集的报价。".into());
    }
    if result["ok"] != true
        || result["realm"] != snapshot.realm
        || result["league"] != snapshot.league
        || result["d2e"] != snapshot.d2e
        || result["d2c"] != snapshot.d2c
    {
        return Err("市集返回的区服、赛季或汇率已变化，请重新补价。".into());
    }
    let unique = map_types::unique(key);
    let base = unique.map_or(key, |(_, _, base)| base);
    let tier = parse_waystone_tier(base);
    let category = if tier.is_some() {
        "map.waystone"
    } else {
        "map.tablet"
    };
    let mut sellers = HashSet::new();
    let mut prices = Vec::new();
    for row in result["listings"].as_array().into_iter().flatten() {
        let card = &row["item_card"];
        let actual = row["item_type_en"].as_str().and_then(canonical_price_base);
        let rarity = card["rarity"].as_str().unwrap_or_default();
        if actual.as_deref() != Some(base)
            || card["trade2_category"] != category
            || row["suspect"] == true
        {
            continue;
        }
        if let Some((name, _, _)) = unique {
            if rarity != "unique"
                || row["item_name_en"]
                    .as_str()
                    .and_then(map_types::unique)
                    .is_none_or(|(en, _, _)| name != en)
            {
                continue;
            }
        } else if !matches!(rarity, "normal" | "magic" | "rare") {
            continue;
        }
        let Some(price) = row["exalted_eq"]
            .as_f64()
            .filter(|n| n.is_finite() && *n > 0.)
        else {
            continue;
        };
        let seller = row["account"].as_str().unwrap_or("").trim().to_lowercase();
        if !seller.is_empty() && sellers.insert(seller) {
            prices.push(price);
        }
    }
    if prices.len() < MIN_SELLERS {
        return Err(format!(
            "当前仅有 {} 个独立卖家的同类有效报价，至少需 {MIN_SELLERS} 个，暂不标价。",
            prices.len()
        ));
    }
    prices.sort_by(f64::total_cmp);
    let ex = median(&prices);
    let div = ex / snapshot.d2e;
    let label = if unique.is_some() {
        "传奇碑牌"
    } else if tier.is_some() {
        "引路石"
    } else {
        "碑牌"
    };
    let aliases: Vec<_> = map_types::TABLETS
        .iter()
        .filter(|(en, _, _)| key == *en)
        .map(|(_, _, old)| *old)
        .collect();
    Ok(json!({
        "ok":true, "realm":snapshot.realm, "league":snapshot.league, "key":key,
        "name_en":key, "name_cn":map_types::localize(key,true), "aliases":aliases, "category":label,
        "sample_count":prices.len(), "sampled_at":MarketService::now_secs(), "price_source":"trade2_sample",
        "d2e":snapshot.d2e,"d2c":snapshot.d2c,
        "divine":round_dp(div,6), "exalted":ex, "chaos":round_dp(div*snapshot.d2c,4),
        "is_custom":false,"suppressed":false
    }))
}

impl MarketService {
    pub async fn fill_missing_price(
        &self,
        app: &AppHandle,
        realm: &str,
        key: &str,
    ) -> Result<Value, String> {
        if !matches!(realm, "cn" | "global") {
            return Err("市集区服无效。".into());
        }
        let key =
            canonical_icon_key(key).ok_or("仅支持单项碑牌、传奇碑牌和 1–16 阶引路石补价。")?;
        let mut last = self
            .samples
            .busy
            .try_lock()
            .map_err(|_| "正在补价，请等待本次查询结束。")?;
        let first = self.build_effective_snapshot(Some(realm));
        missing(
            &first,
            realm,
            &self.cfg.get().active_league(Some(realm)),
            &key,
        )?;
        let params = params(realm, &first.league, &key)?;
        let now = Self::now_secs();
        if now.saturating_sub(*last) < 5 {
            return Err("请间隔至少 5 秒再补价。".into());
        }
        *last = now;
        let result = self.trade2_search(params).await?;
        let current = self.build_effective_snapshot(Some(realm));
        missing(
            &current,
            realm,
            &self.cfg.get().active_league(Some(realm)),
            &key,
        )?;
        let row = sample(&current, &key, &result)?;
        self.samples.insert(row.clone());
        self.push_market_event(app);
        Ok(row)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::ConfigStore;

    #[test]
    fn samples_are_temporary_deduplicated_and_below_all_overrides() {
        let tmp = tempfile::tempdir().unwrap();
        let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
        let service = MarketService::from_cache(
            cfg.clone(),
            json!({
                "source":"poe.ninja","league":"GL","updated_at_ts":MarketService::now_secs(),
                "rates":{"divine_to_exalted":200,"divine_to_chaos":20},
                "items":[{"name_en":"Breach Tablet","exalted":11}],
                "cn_live":{"available":true,"provider":"cn_live_api","league":"CN","updated_at_ts":MarketService::now_secs(),
                    "rates":{"divine_to_exalted":300,"divine_to_chaos":25},
                    "items":[{"name_en":"Breach Tablet","exalted":15}]}
            }),
        );
        let key = "Expedition Tablet";
        let snap = service.build_effective_snapshot(Some("cn"));
        missing(&snap, "cn", "CN", key).unwrap();
        let listing = |seller: &str, base: &str, price: f64, rarity: &str| {
            json!({
                "item_type_en":base,"account":seller,"exalted_eq":price,"item_card":{"trade2_category":"map.tablet","rarity":rarity}
            })
        };
        let mut res = json!({"ok":true,"realm":"cn","league":"CN","d2e":300.0,"d2c":25.0,"listings":[
            listing("A",key,11.,"rare"), listing("a",key,12.,"rare"),listing("b","先祖秘藏石板",30.,"magic"),
            listing("c","深渊石板",2.,"rare"), listing("d",key,100.,"unique"), listing("",key,27.,"magic")
        ]});
        assert!(sample(&snap, key, &res).is_err());
        res["listings"]
            .as_array_mut()
            .unwrap()
            .push(listing("z", "探险碑牌", 305., "normal"));
        let row = sample(&snap, key, &res).unwrap();
        assert_eq!(row["sample_count"], 3);
        assert_eq!(row["exalted"], 30.);
        assert_eq!(row["divine"], 0.1);
        res["via_relay"] = json!(true);
        assert!(sample(&snap, key, &res).is_err());
        res["via_relay"] = json!(false);
        let mut variants = res.clone();
        variants["listings"] = json!([]);
        for seller in ["one", "two", "three"] {
            let mut tablet = listing(seller, "先祖秘藏石板", 45., "unique");
            tablet["item_name_en"] = json!("时光的埋没");
            let mut stone = listing(seller, "引路石（ 15 阶）", 80., "normal");
            stone["item_card"]["trade2_category"] = json!("map.waystone");
            variants["listings"].as_array_mut().unwrap().extend([tablet, stone]);
        }
        assert_eq!(sample(&snap, "Forgotten By Time", &variants).unwrap()["exalted"], 45.);
        assert_eq!(sample(&snap, "Waystone (Tier 15)", &variants).unwrap()["exalted"], 80.);
        assert!(sample(&snap, "Waystone (Tier 16)", &variants).is_err());
        assert!(sample(&snap, "Expedition Tablet", &variants).is_err());
        res["league"] = json!("GL");
        assert!(sample(&snap, key, &res).is_err());
        service.samples.insert(row.clone());
        assert!(contains(&service.patch_snapshot("cn").0.items, key));
        assert!(!contains(&service.patch_snapshot("global").0.items, key));
        cfg.update_patch(json!({"price_patch_options":{"custom_prices":{"cn":{
            "enabled":true,"items":{"探险碑牌":{"value":0,"unit":"E"}}
        }}}}))
        .unwrap();
        let patched = service.patch_snapshot("cn").0;
        let hits: Vec<_> = patched
            .items
            .iter()
            .filter(|r| r["name_en"] == key)
            .collect();
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0]["suppressed"], true);
        let mut expired = row;
        expired["sampled_at"] = json!(MarketService::now_secs() - MAX_AGE);
        service.samples.insert(expired);
        let mut fresh = vec![];
        service.samples.append(&mut fresh, "cn", "CN", 300., 25.);
        assert!(fresh.is_empty());
    }
}
