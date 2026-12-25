//! The desktop gateway returns BOTH markets in one JSON document. The root
//! item list is never a fallback or a translation table for the CN market.
use chrono::{DateTime, FixedOffset, NaiveDateTime, Utc};
use serde_json::Value;

pub(super) struct Feed<'a> {
    pub data: &'a Value,
    pub source: &'static str,
    pub de: f64,
    pub dc: f64,
    pub stale: bool,
}

pub(super) fn usable_item(row: &Value, realm: &str) -> bool {
    let origin_matches = match row["price_source"].as_str() {
        None | Some("") => true, // older gateways label the feed, not each row
        Some("poe.ninja" | "poe.ninja/poe2" | "global") => realm == "global",
        Some("cn_live" | "cn_live_api" | "poecurrency.top") => realm == "cn",
        _ => false,
    };
    origin_matches
        && row["realm"].as_str().is_none_or(|r| r == realm)
        && row["estimated"] != true
        && ["name_en", "name_cn"]
            .iter()
            .any(|k| row[*k].as_str().is_some_and(|s| !s.trim().is_empty()))
        && ["divine", "exalted"]
            .iter()
            .any(|k| row[*k].as_f64().is_some_and(|n| n > 0.0))
}

fn update_epoch(data: &Value) -> Option<i64> {
    ["updated_at_ts", "updated_at"]
        .into_iter()
        .find_map(|key| data[key].as_f64().filter(|ts| *ts > 0.0))
        .map(|n| {
            if n >= 1e12 {
                (n / 1000.0) as i64
            } else {
                n as i64
            }
        })
        .or_else(|| {
            let text = data["updated_at"]
                .as_str()
                .filter(|s| !s.is_empty())
                .or_else(|| data["updated_at_iso"].as_str())?;
            if let Ok(dt) = DateTime::parse_from_rfc3339(text) {
                return Some(dt.timestamp());
            }
            // Legacy gateway timestamps are in Beijing time, without an offset.
            let dt = NaiveDateTime::parse_from_str(text, "%Y-%m-%d %H:%M:%S").ok()?;
            Some(dt.and_utc().timestamp() - 8 * 3600)
        })
}

pub(super) fn display_time(data: &Value) -> String {
    update_epoch(data)
        .and_then(|ts| DateTime::from_timestamp(ts, 0))
        .map(|dt| {
            dt.with_timezone(&FixedOffset::east_opt(8 * 3600).unwrap())
                .format("%Y-%m-%d %H:%M:%S")
                .to_string()
        })
        .unwrap_or_default()
}

fn is_stale(data: &Value) -> bool {
    if data["stale"] == true
        || data["auto_refresh"]["last_error"]
            .as_str()
            .is_some_and(|e| !e.is_empty())
    {
        return true;
    }
    let epoch = update_epoch(data);
    let max_age = data["auto_refresh"]["interval_min"]
        .as_i64()
        .unwrap_or(30)
        .clamp(15, 60)
        * 120;
    epoch.is_none_or(|ts| !(-300..=max_age).contains(&Utc::now().timestamp().saturating_sub(ts)))
}

pub(super) fn select<'a>(raw: &'a Value, realm: &str) -> Option<Feed<'a>> {
    if raw["ok"] == false {
        return None;
    }
    let (data, source) = match realm {
        "cn" => {
            let cn = &raw["cn_live"];
            if cn["available"] != true || cn["provider"] != "cn_live_api" {
                return None;
            }
            let source = match cn["source_host"].as_str().unwrap_or_default() {
                "poecurrency.top" => "poecurrency.top",
                "" => "cn_live_api", // Legacy snapshot: never infer a domain from its label.
                _ => return None,
            };
            (cn, source)
        }
        "global" if matches!(raw["source"].as_str(), Some("poe.ninja/poe2" | "poe.ninja")) => {
            (raw, "poe.ninja")
        }
        _ => return None,
    };
    let de = data["rates"]["divine_to_exalted"].as_f64()?;
    let dc = data["rates"]["divine_to_chaos"].as_f64()?;
    if de <= 1.0
        || dc <= 1.0
        || data["league"].as_str()?.trim().is_empty()
        || !data["items"]
            .as_array()?
            .iter()
            .any(|row| usable_item(row, realm))
    {
        return None;
    }
    Some(Feed {
        data,
        source,
        de,
        dc,
        stale: is_stale(data),
    })
}

pub(super) fn tablets<'a>(raw: &'a Value, realm: &str, data: &Value) -> Option<&'a Value> {
    let tab = &raw["tablet_market"][realm];
    if tab["realm"] != realm || tab["ok"] == false || !tab["affix_prices"].is_object() {
        return None;
    }
    if !data["league"].is_null() && tab["league"] != data["league"] {
        return None;
    }
    for key in ["divine_to_exalted", "divine_to_chaos"] {
        if (tab["rates"][key].as_f64()? - data["rates"][key].as_f64()?).abs() > 0.01 {
            return None;
        }
    }
    Some(tab)
}

/// Older gateways advertised a CN matrix even when the inputs were converted
/// from international prices. A stat's priority is still useful, its price isn't.
/// Apply this at the shared boundary for both the patch planner and the IPC.
pub(super) fn tablet_snapshot(raw: &Value, realm: &str) -> Value {
    let Some(feed) = select(raw, realm) else {
        return Value::Null;
    };
    let mut tab = if raw["tablet_market"][realm].is_null() {
        serde_json::json!({
            "ok":true, "realm":realm, "league":feed.data["league"], "rates":feed.data["rates"],
            "source":"offline_tiers", "affix_prices":{}
        })
    } else if let Some(valid) = tablets(raw, realm, feed.data) {
        valid.clone()
    } else {
        return Value::Null;
    };
    // Ship only IDs and qualitative ranks, never a bundled market price.
    // Fill older gateways missing a stat, but never use a mismatched matrix.
    let catalog: Value =
        serde_json::from_str(include_str!("tablet_tiers.json")).expect("tablet tier catalog");
    if let Some(kinds) = tab["affix_prices"].as_object_mut() {
        for (kind, specific) in catalog
            .as_object()
            .into_iter()
            .flatten()
            .filter(|(k, _)| *k != "shared")
        {
            let bucket = kinds.entry(kind).or_insert_with(|| serde_json::json!({}));
            let Some(stats) = bucket.as_object_mut() else {
                continue;
            };
            stats.remove("map_extra_content_weighting"); // absent from this client's tablet CSD
            for defs in [&catalog["shared"], specific] {
                for (sid, tier) in defs.as_object().into_iter().flatten() {
                    stats
                        .entry(sid)
                        .or_insert_with(|| serde_json::json!({"tier":tier}));
                }
            }
        }
    }
    let league = tab["league"].clone();
    let now = Utc::now().timestamp();
    let local = |row: &Value| {
        row["estimated"] != true
            && row["stale"] != true
            && matches!(
                (realm, row["source"].as_str()),
                ("cn", Some("cn_live" | "cn_live_api" | "poecurrency.top"))
                    | ("global", Some("poe.ninja" | "poe.ninja/poe2"))
            )
    };
    for section in ["base_prices", "unique_tablets"] {
        if let Some(rows) = tab[section].as_object_mut() {
            rows.retain(|_, row| local(row));
        }
    }
    let mut priced = 0;
    let mut count = 0;
    if let Some(kinds) = tab["affix_prices"].as_object_mut() {
        kinds.retain(|kind, bucket| {
            let Some(stats) = bucket.as_object_mut() else {
                return false;
            };
            stats.retain(|sid, row| {
                if row["stat_id"].as_str().is_some_and(|id| id != sid)
                    || row["tablet_kind"].as_str().is_some_and(|k| k != kind)
                {
                    return false;
                }
                // A base quote never proves a stat premium. Older partial responses
                // fabricated the opposite side, so require per-side counts for those.
                let direct = matches!(
                    row["source"].as_str(),
                    Some("trade2_live" | "trade2_partial")
                ) && row["stale"] != true
                    && row["estimated"] != true
                    && row["realm"] == realm
                    && row["league"] == league
                    && update_epoch(row)
                        .is_some_and(|ts| (-300..1800).contains(&now.saturating_sub(ts)));
                if direct {
                    let mut kept = 0;
                    let mut low = row["low_sample"] == true;
                    for (price, count) in [("magic_ex", "magic_count"), ("rare_ex", "rare_count")] {
                        let n = row[count].as_u64().unwrap_or_default();
                        if n > 0 && row[price].as_f64().is_some_and(|n| n.is_finite() && n > 0.) {
                            kept += 1;
                            low |= n < 5;
                        } else {
                            row[price] = Value::Null;
                        }
                    }
                    if kept > 0 {
                        row["low_sample"] = low.into();
                        priced += 1;
                        return true;
                    }
                }
                let Some(tier @ ("T0" | "T1" | "T2")) = row["tier"].as_str() else {
                    return false;
                };
                *row = serde_json::json!({
                    "stat_id": sid, "tablet_kind": kind, "tier": tier, "source": "tier_only"
                });
                true
            });
            count += stats.len();
            !stats.is_empty()
        });
    }
    tab["affix_count"] = count.into();
    tab["live_override_count"] = priced.into();
    tab
}
