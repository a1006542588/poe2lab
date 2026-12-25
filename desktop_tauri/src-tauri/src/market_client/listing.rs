//! Resolve a fetched item's own category and the evidence for its affix tiers.
use super::{
    categories, clean_poe_markup_inline, clipboard_equipment_base, infer_trade2_category,
    OfflineMarketIndex,
};
use once_cell::sync::Lazy;
use regex::Regex;
use serde_json::Value;

pub(super) fn query_category(params: &Value) -> &str {
    let value = |key: &str| params[key].as_str().unwrap_or("").trim();
    let category = value("category");
    let item_category = value("item_category");
    if category.is_empty()
        || item_category
            .strip_prefix(category)
            .is_some_and(|s| s.starts_with('.'))
    {
        item_category
    } else {
        category
    }
}

/// Older saved searches may contain only a base name. Limit them to an
/// exact dictionary hit; free-text or partial input is not an item class.
pub(super) fn search_category<'a>(params: &'a Value, idx: &'a OfflineMarketIndex) -> &'a str {
    let category = query_category(params);
    if category.contains('.') {
        return category;
    }
    let Some(base) = params["item_type"]
        .as_str()
        .or_else(|| params["type"].as_str())
        .filter(|s| !s.trim().is_empty())
    else {
        return category;
    };
    let en = idx.translate_item_to_en(base);
    idx.items
        .iter()
        .find(|it| it.t.eq_ignore_ascii_case(&en) && (category.is_empty() || category == it.g))
        .map(categories::dictionary_category)
        .unwrap_or(category)
}

fn refine(current: &mut String, candidate: &str) {
    if current.is_empty()
        || candidate
            .strip_prefix(current.as_str())
            .is_some_and(|s| s.starts_with('.'))
    {
        *current = candidate.to_owned();
    }
}

pub(super) fn category(
    item: &Value,
    idx: &OfflineMarketIndex,
    rarity: &str,
    query: &str,
) -> String {
    // A query may be broad or stale. A real class or recognized base takes precedence;
    // never infer a base from a rare/unique item's generated name.
    static CAMEL: Lazy<Regex> = Lazy::new(|| Regex::new(r"([a-z])([A-Z])").unwrap());
    let class = clean_poe_markup_inline(item["itemClass"].as_str().unwrap_or(""));
    let class = if class.is_ascii() {
        CAMEL.replace_all(&class, "$1 $2").to_lowercase()
    } else {
        idx.translate_item_to_cn(&class)
    };
    let mut found = match class.as_str() {
        "tower augment" => "map.tablet".into(),
        "weapon" | "armour" | "accessory" | "flask" | "map" => class.clone(),
        slug if slug.contains('.') && categories::Profile::new(slug).allows("rarity") => {
            class.clone()
        }
        _ => infer_trade2_category(&class, ""),
    };
    for key in ["baseType", "typeLine"] {
        let mut base = clean_poe_markup_inline(item[key].as_str().unwrap_or(""));
        if base.is_empty() {
            continue;
        }
        if key == "typeLine" && rarity == "magic" && found.is_empty() {
            if let Some(short) = clipboard_equipment_base(idx, &base, "") {
                base = short;
            }
        }
        let en = idx.translate_item_to_en(&base);
        if found == "currency" && infer_trade2_category(&class, &en) == "gem" {
            return "gem".into();
        }
        if let Some(entry) = idx.items.iter().find(|it| it.t.eq_ignore_ascii_case(&en)) {
            refine(&mut found, categories::dictionary_category(entry));
        }
        let inferred = infer_trade2_category("", &en);
        refine(&mut found, &inferred);
        if found.is_empty() {
            found = infer_trade2_category("", &idx.translate_item_to_cn(&base));
        }
        if found.contains('.') {
            break;
        }
    }
    if rarity == "gem" && !found.starts_with("gem") {
        found = "gem".into();
    } else if rarity == "currency" && !found.starts_with("gem") && found != "currency.omen" {
        found = "currency".into();
    }
    refine(&mut found, query);
    found
}

fn tier(row: &Value) -> Option<(&'static str, u32)> {
    let raw = row["tier"].as_str()?.trim();
    let side = match raw.as_bytes().first()? {
        b'P' => "prefix",
        b'S' => "suffix",
        _ => return None,
    };
    let number = &raw[1..];
    if !number.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let rank = number.parse().ok()?;
    (rank > 0).then_some((side, rank))
}

/// Count actual affixes, not the number of rendered lines or heuristic keyword matches.
/// Incomplete or ambiguous data is not a claim that a slot is free.
pub(super) fn open_slots(item: &Value) -> Option<(u8, u8)> {
    let mods = item["extended"]["mods"].as_object()?;
    let mut free = (3u8, 3u8);
    for (kind, field) in [
        ("explicit", "explicitMods"),
        ("fractured", "fracturedMods"),
        ("desecrated", "desecratedMods"),
        ("crafted", "craftedMods"),
    ] {
        let visible = item[field].as_array().map_or(0, Vec::len);
        let Some(rows) = mods.get(kind).and_then(Value::as_array) else {
            if visible > 0 {
                return None;
            }
            continue;
        };
        if visible > 0 && rows.len() != visible {
            return None;
        }
        for row in rows {
            match tier(row)?.0 {
                "prefix" => free.0 = free.0.checked_sub(1)?,
                _ => free.1 = free.1.checked_sub(1)?,
            }
        }
    }
    (free != (3, 3)).then_some(free)
}

/// `extended.hashes` points into `extended.mods`, NOT into the display lines.
/// Multipliers from several affixes can fold into one line: give it no single tier.
pub(super) fn linked_tier(
    item: &Value,
    entry: &Value,
    kind: &str,
    sid: &str,
) -> Option<(&'static str, u32)> {
    if !matches!(kind, "explicit" | "fractured" | "crafted" | "desecrated") {
        return None;
    }
    // Rich entries may wrap the full Trade2 ID in "stat.". Keep its
    // source (e.g. explicit vs crafted) even when the numeric hash is shared.
    let matches_id = |hash: &str| hash.strip_prefix("stat.").unwrap_or(hash) == sid;
    let mut inline = None;
    if let Some(hash) = entry["hash"].as_str() {
        if !matches_id(hash) {
            return None;
        }
        let nested = match &entry["mods"] {
            Value::Array(rows) if rows.len() > 1 => return None,
            Value::Array(rows) => rows.first(),
            row @ Value::Object(_) => Some(row),
            _ => None,
        };
        inline = tier(entry);
        if let Some(found) = nested.and_then(tier) {
            if inline.is_some_and(|direct| direct != found) {
                return None;
            }
            inline = Some(found);
        }
    }
    let ext = &item["extended"];
    let rows = ext["mods"][kind].as_array().map(Vec::as_slice).unwrap_or_default();
    let mut linked = None;
    for pair in ext["hashes"][kind].as_array().into_iter().flatten() {
        if !pair[0].as_str().is_some_and(matches_id) {
            continue;
        }
        let [index] = pair[1].as_array()?.as_slice() else {
            return None;
        };
        if linked
            .replace(usize::try_from(index.as_u64()?).ok()?)
            .is_some()
        {
            return None;
        }
    }
    for (i, row) in rows.iter().enumerate() {
        let mut ids = row["magnitudes"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|m| m["hash"].as_str())
            .peekable();
        if ids.peek().is_none() {
            continue;
        }
        if ids.any(matches_id) {
            if linked.is_some_and(|j| j != i) {
                return None;
            }
            linked = Some(i);
        } else if linked == Some(i) {
            return None;
        }
    }
    // A matching rich entry cannot override contradictory item-wide evidence.
    let Some(index) = linked else { return inline };
    let found = tier(rows.get(index)?)?;
    inline.is_none_or(|direct| direct == found).then_some(found)
}

#[cfg(test)]
mod tests {
    use super::super::{extract_listing_item_card, shared_offline_index, ListingItemCard};
    use super::*;
    use serde_json::json;

    fn card(item: &Value, query: &str) -> ListingItemCard {
        extract_listing_item_card(item, &shared_offline_index(), false, query)
    }

    #[test]
    fn saved_base_only_search_is_scoped_without_guessing_partial_names() {
        let idx = shared_offline_index();
        for (params, expected) in [
            (json!({"item_type":"Gemini Bow"}), "weapon.bow"),
            (json!({"type":"亚麻裹手"}), "armour.gloves"),
            (json!({"type":"Gemini"}), ""),
            (
                json!({"category":"accessory.ring","type":"Gemini Bow"}),
                "accessory.ring",
            ),
        ] {
            assert_eq!(search_category(&params, &idx), expected);
        }
    }

    #[test]
    fn resolves_actual_base_and_class_before_query_hints() {
        for (item, hint, expected) in [
            (
                json!({"baseType":"蓝玉戒指","typeLine":"Ruby"}),
                "jewel",
                "accessory.ring",
            ),
            (
                json!({"baseType":"","typeLine":"亚麻裹手"}),
                "weapon.bow",
                "armour.gloves",
            ),
            (json!({"itemClass":"BodyArmour"}), "", "armour.chest"),
            (
                json!({"itemClass":"十字弓"}),
                "weapon.bow",
                "weapon.crossbow",
            ),
            (json!({"baseType":"失落的蓝玉"}), "accessory.ring", "jewel"),
            (json!({"typeLine":"Breach Tablet"}), "map", "map.tablet"),
            (
                json!({"frameType":5,"itemClass":"Stackable Currency","baseType":"Uncut Skill Gem"}),
                "",
                "gem",
            ),
            (
                json!({"frameType":4,"typeLine":"Unlisted Skill"}),
                "gem.supportgem",
                "gem.supportgem",
            ),
            (
                json!({"name":"Storm Bow","baseType":"Unknown"}),
                "armour.shield",
                "armour.shield",
            ),
        ] {
            assert_eq!(card(&item, hint).trade2_category, expected, "{item}");
        }
        assert_eq!(
            query_category(&json!({"category":"weapon","item_category":"weapon.bow"})),
            "weapon.bow"
        );
        assert_eq!(
            query_category(&json!({"category":"armour.boots"})),
            "armour.boots"
        );
    }

    #[test]
    fn attack_speed_distinguishes_bow_from_gloves_and_jewel() {
        for (base, expected) in [
            ("Crude Bow", "explicit.stat_210067635"),
            ("亚麻裹手", "explicit.stat_681332047"),
            ("Emerald", "explicit.stat_681332047"),
        ] {
            let result = card(
                &json!({
                    "frameType":2, "baseType":base, "explicitMods":["18% increased Attack Speed"]
                }),
                "",
            );
            let detail = &result.mod_details[0];
            assert_eq!(detail.stat_id.as_deref(), Some(expected), "{base}");
            assert_eq!(detail.affix.as_deref(), Some("suffix"));
            assert_eq!(detail.tier, None);
            assert_eq!(result.open_suffixes, None);
        }
    }

    #[test]
    fn profiles_filter_properties_and_slots_before_rendering() {
        let mut item = json!({
            "frameType":2, "ilvl":80, "sockets":[{}], "explicitMods":["18% increased Attack Speed"],
            "extended":{"dps":234,"ar":123,"block":23,"mods":{"explicit":[{"tier":"S2"}]}},
            "properties":[
                {"name":"Quality","values":[["+20%",1]]},
                {"name":"Waystone Tier","values":[["15",0]]},
                {"name":"Spirit","values":[["100",0]]}
            ]
        });
        for (base, props, craft, quality) in [
            ("Crude Bow", vec!["总DPS 234"], true, 20),
            ("Linen Wraps", vec!["护甲 123"], true, 20),
            ("Tower Shield", vec!["护甲 123", "格挡 23%"], true, 20),
            ("Rattling Sceptre", vec!["精魂 100"], true, 20),
            ("Waystone (Tier 15)", vec!["T15"], false, 0),
            ("Breach Tablet", vec![], false, 0),
            ("Ruby", vec![], false, 0),
        ] {
            item["baseType"] = json!(base);
            let result = card(&item, "");
            assert_eq!(result.props, props, "{base}");
            assert_eq!(result.quality, quality, "{base}");
            assert_eq!(result.open_prefixes.is_some(), craft, "{base}");
        }
        item["baseType"] = json!("Currency");
        item["frameType"] = json!(5);
        let currency = card(&item, "weapon.bow");
        assert!(currency.mod_details.is_empty() && currency.props.is_empty());
        assert_eq!(
            (currency.ilvl, currency.sockets, currency.quality),
            (0, 0, 0)
        );
    }

    #[test]
    fn tier_links_follow_hashes_not_line_order_and_count_all_affix_groups() {
        let item = json!({
            "frameType":2, "baseType":"Linen Wraps",
            "explicitMods":["18% increased Attack Speed", "+40 to maximum Life"],
            "fracturedMods":["+22 to Dexterity"],
            "desecratedMods":[{"description":"20% increased Armour"}],
            "craftedMods":[{"text":"+25% to Fire Resistance"}],
            "runeMods":["+10 to maximum Life"],
            "extended":{
                "mods":{
                    "explicit":[{"tier":"P2","magnitudes":[{"hash":"explicit.stat_3299347043"}]}, {"tier":"S3"}],
                    "fractured":[{"tier":"S2"}], "desecrated":[{"tier":"P1"}], "crafted":[{"tier":"S1"}],
                    "rune":[{"tier":"P1"}]
                },
                "hashes":{"explicit":[["explicit.stat_681332047",[1]]]}
            }
        });
        let result = card(&item, "");
        assert_eq!(
            (result.open_prefixes, result.open_suffixes),
            (Some(1), Some(0))
        );
        assert!(result.desecrated && result.fractured_item);
        let kinds: Vec<_> = result
            .mod_details
            .iter()
            .map(|m| (m.kind.as_str(), m.tier))
            .collect();
        assert_eq!(
            kinds,
            [
                ("fractured", None),
                ("explicit", Some(3)),
                ("explicit", Some(2)),
                ("desecrated", None),
                ("crafted", None),
                ("rune", None),
            ]
        );
    }

    #[test]
    fn rich_entries_accept_wrapped_stat_ids_but_reject_mixed_evidence() {
        let sid = "explicit.stat_3299347043";
        let mut entry = json!({
            "description": "+136 to maximum Life",
            "hash": "stat.explicit.stat_3299347043",
            "mods": [{"tier":"P2"}]
        });
        let result = card(
            &json!({"frameType":2, "baseType":"Linen Wraps", "explicitMods":[entry]}),
            "",
        );
        assert_eq!(result.mod_details[0].tier, Some(2));
        let linked = |v: &Value| linked_tier(&Value::Null, v, "explicit", sid);
        entry["mods"] = json!({"tier":"P2"});
        assert_eq!(linked(&entry), Some(("prefix", 2)));
        entry["tier"] = json!("P1");
        assert_eq!(linked(&entry), None);
        entry["mods"] = json!([{"tier":"P1"}, {"tier":"P2"}]);
        assert_eq!(linked(&entry), None);
        entry["mods"] = json!([]);
        entry["hash"] = json!("stat.crafted.stat_3299347043");
        assert_eq!(linked(&entry), None);
    }

    #[test]
    fn rich_and_extended_tiers_must_agree_for_the_same_stat() {
        let sid = "explicit.stat_3299347043";
        let entry = json!({"hash":sid, "tier":"P2"});
        let mut item = json!({"extended":{
            "mods":{"explicit":[{"tier":"P2"}, {"tier":"P1"}]},
            "hashes":{"explicit":[["stat.explicit.stat_3299347043", [0]]]}
        }});
        let linked = |item: &Value| linked_tier(item, &entry, "explicit", sid);
        assert_eq!(linked(&item), Some(("prefix", 2)));
        for indexes in [json!([1]), json!([0, 1]), json!([100])] {
            item["extended"]["hashes"]["explicit"][0][1] = indexes;
            assert_eq!(linked(&item), None);
        }
    }

    #[test]
    fn missing_malformed_or_contradictory_evidence_is_not_a_tier_or_free_slot() {
        for tiers in [
            json!([]),
            json!([{"tier":"P2"}]),
            json!([{"tier":"P2"},{}]),
            json!([{"tier":"Sx"},{"tier":"P1"}]),
            json!([{"tier":"P0"},{"tier":"S1"}]),
        ] {
            assert_eq!(
                open_slots(&json!({
                    "explicitMods":["A","B"],"extended":{"mods":{"explicit":tiers}}
                })),
                None
            );
        }
        let mut item = json!({
            "frameType":2, "baseType":"Crude Bow", "explicitMods":["18% increased Attack Speed"],
            "craftedMods":["+22 to Dexterity"],
            "extended":{"mods":{"explicit":[{"tier":"S1","magnitudes":[{"hash":"explicit.stat_681332047"}]}]},
                        "hashes":{"explicit":[["explicit.stat_210067635",[0]]]}}
        });
        let result = card(&item, "");
        assert_eq!(result.mod_details[0].tier, None);
        assert_eq!(result.open_prefixes, None);
        item["craftedMods"] = json!([]);
        for frame in [1, 3] {
            item["frameType"] = json!(frame);
            assert_eq!(card(&item, "").open_suffixes, None);
        }
    }

    #[test]
    fn reduced_roll_is_not_translated_as_an_increase() {
        let result = card(
            &json!({
                "baseType":"Crude Bow","frameType":2,"explicitMods":["10% reduced Attack Speed"]
            }),
            "",
        );
        assert_eq!(result.mod_details[0].cn, "10% reduced Attack Speed");
    }
}
