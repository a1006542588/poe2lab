//! Trade2 requires the realm's native type, not our translated in-game label.
//! Checked against both /api/trade2/data/items catalogs (poe.game.qq.com and
//! www.pathofexile.com). The English key also identifies the price series.
use super::{
    canonical_price_base, listing, parse_waystone_tier, MarketDictItem, OfflineMarketIndex,
};
use serde_json::Value;

// Stable key, Tencent Trade2 type, legacy display / translation patch alias.
pub(super) const TABLETS: [(&str, &str, &str); 8] = [
    ("Breach Tablet", "裂隙石板", "裂隙碑牌"),
    ("Ritual Tablet", "驱灵仪式石板", "祭祀碑牌"),
    ("Delirium Tablet", "惊悸迷雾石板", "迷雾碑牌"),
    ("Expedition Tablet", "先祖秘藏石板", "探险碑牌"),
    ("Overseer Tablet", "霸主石板", "霸主碑牌"),
    ("Irradiated Tablet", "能量辐照石板", "辐照碑牌"),
    ("Abyss Tablet", "深渊石板", "深渊碑牌"),
    ("Temple Tablet", "神庙石板", "神庙碑牌"),
];

type Unique = (&'static str, &'static str, &'static str);
// English name, Tencent name (empty when not listed), ordinary base.
const UNIQUE: &[Unique] = &[
    ("The Grand Project", "宏伟计划", "Irradiated Tablet"),
    ("Visions of Paradise", "乐园幻象", "Irradiated Tablet"),
    ("Unforeseen Consequences", "无常因果", "Abyss Tablet"),
    ("Freedom of Faith", "信念的自由", "Ritual Tablet"),
    ("Clear Skies", "万里晴空", "Delirium Tablet"),
    ("Season of the Hunt", "狩猎时节", "Overseer Tablet"),
    ("Wraeclast Besieged", "围困瓦尔克拉斯", "Breach Tablet"),
    ("Cruel Hegemony", "残酷霸权", "Overseer Tablet"),
    ("Mastered Domain", "疆域主宰", "Irradiated Tablet"),
    ("Forgotten By Time", "时光的埋没", "Expedition Tablet"),
    ("Anoint in Blood", "", "Irradiated Tablet"),
];

pub(super) fn unique(key: &str) -> Option<Unique> {
    let key = match key.trim() {
        "" => return None,
        "时间之遗" | "時間之遺" => "Forgotten By Time",
        key => key,
    };
    UNIQUE
        .iter()
        .copied()
        .find(|(en, cn, _)| key.eq_ignore_ascii_case(en) || key == *cn)
}

pub(super) fn localize(key: &str, cn: bool) -> Option<String> {
    if let Some((en, zh, _)) = unique(key) {
        return Some(if cn && !zh.is_empty() { zh } else { en }.to_owned());
    }
    // Avoid treating a short "T1" in unrelated equipment as a base name.
    if !key.ends_with("碑牌")
        && !key.ends_with("石板")
        && !key.to_ascii_lowercase().ends_with("tablet")
        && !key.to_ascii_lowercase().contains("waystone")
        && !["换界石", "換界石", "引路石"]
            .iter()
            .any(|v| key.contains(v))
    {
        return None;
    }
    let en = canonical_price_base(key)?;
    if !cn {
        return Some(en);
    }
    if let Some(tier) = parse_waystone_tier(&en) {
        return Some(format!("引路石（ {tier} 阶）"));
    }
    TABLETS
        .iter()
        .find(|(base, _, _)| *base == en)
        .map(|(_, zh, _)| zh.to_string())
}

/// Preserve historic search tokens but prefer the current native option.
pub(super) fn refresh_aliases(item: &mut MarketDictItem) {
    if item.g != "map" {
        return;
    }
    let Some((_, zh, old)) = TABLETS.iter().copied().find(|(en, _, _)| item.t == *en) else {
        return;
    };
    item.a = format!("{} {} {}", item.a, item.cn, old);
    item.tc = zh.to_owned();
    if let Some((_, name, _)) = unique(&item.n).filter(|(_, name, _)| !name.is_empty()) {
        item.nc = name.to_owned();
        item.cn = format!("{name} · {zh}");
    } else if item.n.is_empty() {
        item.cn = zh.to_owned();
    }
}

/// Do not silently broaden a failed translation. A deliberate category-only
/// query remains valid even when the user's client has an unknown new base.
pub(super) fn validate_search(
    params: &Value,
    body: &Value,
    realm: &str,
    idx: &OfflineMarketIndex,
) -> Result<(), String> {
    let selected = |key: &str, legacy: &str| {
        params[key]
            .as_str()
            .or_else(|| params[legacy].as_str())
            .unwrap_or("")
            .trim()
    };
    let ty = selected("item_type", "type");
    let name = selected("item_name", "name");
    let query = &body["query"];
    if (!ty.is_empty() && query["type"].is_null()) || (!name.is_empty() && query["name"].is_null())
    {
        return Err("物品名称或底材缺少对应的市集翻译，请重新选取，或关闭类型改查同类。".into());
    }
    if realm == "cn" && unique(name).is_some_and(|(_, zh, _)| zh.is_empty()) {
        return Err("当前国服市集字典中未列出该传奇石板，请核对区服。".into());
    }
    if listing::search_category(params, idx) != "map.tablet" {
        return Ok(());
    }
    if !ty.is_empty()
        && !TABLETS
            .iter()
            .any(|(en, zh, _)| query["type"] == if realm == "cn" { *zh } else { *en })
    {
        return Err("未识别该碑牌类型。请选择具体石板，或关闭「类型」改查同类。".into());
    }
    let filter_ids = |groups: &Value| {
        groups
            .as_array()
            .into_iter()
            .flatten()
            .filter(|g| g["disabled"] != true)
            .flat_map(|g| g["filters"].as_array().into_iter().flatten())
            .filter(|f| f["disabled"] != true)
            .filter_map(|f| {
                f["id"]
                    .as_str()
                    .map(|id| id.split('|').next().unwrap_or("").to_owned())
            })
            .collect::<Vec<String>>()
    };
    if filter_ids(&params["stat_groups"]) != filter_ids(&query["stats"]) {
        return Err("部分筛选项不属于该碑牌，请核对所选词缀和次数。".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::{build_trade2_search_payload, parse_item_clipboard, shared_offline_index};
    use super::*;
    use serde_json::json;

    #[test]
    fn all_eight_tablet_bases_use_native_trade_types_in_both_realms() {
        let idx = shared_offline_index();
        for (en, cn, old) in TABLETS {
            for alias in [
                en.to_owned(),
                old.to_owned(),
                cn.to_owned(),
                cn.replace("石板", "碑牌"),
                en.replace(" Tablet", " Precursor Tablet"),
            ] {
                for realm in ["cn", "global"] {
                    let params = json!({"item_category":"map.tablet","item_type":alias});
                    let body = build_trade2_search_payload(&params, realm, &idx);
                    validate_search(&params, &body, realm, &idx).unwrap();
                    assert_eq!(
                        body["query"]["type"],
                        if realm == "cn" { cn } else { en },
                        "{alias}"
                    );
                }
            }
            for term in [old, cn, en] {
                let items = idx.suggest_items(term, 5, "map.tablet");
                assert_eq!(items[0]["type"], en);
                assert_eq!(items[0]["unique"], false);
            }
        }
    }

    #[test]
    fn expedition_screen_preserves_explicit_filters_with_and_without_type() {
        let idx = shared_offline_index();
        let item = parse_item_clipboard(concat!(
            "物品类别: 石板\n稀有度: 稀有\n巨岩 计划\n[2D|探险碑牌]\n--------\n使用剩余 10 次\n--------\n",
            "{ 后缀词缀 }\n地图内的先祖秘藏有 +35% 的溢出几率复制符文怪物\n",
            "{ 后缀词缀 }\n地图内的符文怪物掉落的先祖秘藏日志数量提高 20%"
        ));
        assert_eq!(item.tablet_uses, 10);
        assert_eq!(
            item.tablet_canonical_en.as_deref(),
            Some("Expedition Tablet")
        );
        let ids: Vec<_> = item
            .explicits
            .iter()
            .map(|m| m.stat_id.as_deref())
            .collect();
        assert_eq!(
            ids,
            [
                Some("explicit.stat_779964546"),
                Some("explicit.stat_1083387327")
            ]
        );
        for realm in ["cn", "global"] {
            for use_type in [true, false] {
                let mut params = json!({
                    "item_category":"map.tablet","status":"securable","rarity":"rare",
                    "stat_groups":[{"type":"and","filters":[
                        {"id":ids[0],"min":29},{"id":ids[1],"min":17},
                        {"id":"pseudo.pseudo_number_of_uses_remaining","min":10}
                    ]}]
                });
                if use_type {
                    params["item_type"] = json!("探险碑牌");
                } else {
                    params["category"] = json!("map.tablet");
                }
                let body = build_trade2_search_payload(&params, realm, &idx);
                validate_search(&params, &body, realm, &idx).unwrap();
                let q = &body["query"];
                assert!(q["name"].is_null());
                assert_eq!(q["status"]["option"], "securable");
                assert_eq!(
                    q["type"],
                    if !use_type {
                        Value::Null
                    } else if realm == "cn" {
                        json!("先祖秘藏石板")
                    } else {
                        json!("Expedition Tablet")
                    }
                );
                assert_eq!(
                    q["filters"]["type_filters"]["filters"]["category"].is_null(),
                    use_type
                );
                assert!(q["filters"]["map_filters"].is_null());
                for (n, min) in [29., 17., 10.].into_iter().enumerate() {
                    assert_eq!(
                        q["stats"][0]["filters"][n]["value"]["min"].as_f64(),
                        Some(min)
                    );
                }
            }
        }
        let p = json!({"item_type":"未来石板","item_category":"map.tablet"});
        for realm in ["cn", "global"] {
            assert!(validate_search(
                &p,
                &build_trade2_search_payload(&p, realm, &idx),
                realm,
                &idx
            )
            .is_err());
        }
    }
}
