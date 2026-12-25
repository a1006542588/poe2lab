use super::*;
use serde_json::json;

fn snapshot(items: Vec<Value>) -> MarketUpdatedPayload {
    MarketUpdatedPayload {
        source: "poe.ninja".into(),
        source_mode: String::new(),
        available: true,
        stale: false,
        cached_item_count: 0,
        realm: "global".into(),
        league: "Lab".into(),
        updated_at: chrono::Utc::now().to_rfc3339(),
        d2e: 240.0,
        d2c: 20.0,
        is_custom_rate: false,
        item_count: items.len(),
        items,
        ticker_items: vec![],
        watchlist_items: vec![],
    }
}

fn paste(s: &str, m: &MarketUpdatedPayload) -> Vec<Quote> {
    identify(s, m, "global", "Lab").unwrap()
}

#[test]
fn windows_clipboard_strips_prices_and_does_not_quote_flavor_text() {
    let market = snapshot(vec![json!({"name_en":"Divine Orb","exalted":240})]);
    let q = paste(
        concat!(
            "\u{feff}物品種類：可堆疊通貨\r\n稀有度：通貨\r\n◆[L1]神聖石=999D\r\n",
            "--------\r\n堆疊數量：3／10\r\n--------\r\n右鍵點擊使用\r\n",
            "Item Class: Stackable Currency\r\nRarity: Currency\r\nExalted Orb [500D]\r\n",
            "--------\r\nStack Size: 12/20\r\n--------\r\nNote: ~price 5 divine",
        ),
        &market,
    );
    assert_eq!(q.len(), 2);
    assert_eq!((q[0].quantity, q[0].unit_ex), (3, Some(240.0)));
    assert_eq!((q[1].quantity, q[1].unit_ex), (12, Some(1.0)));
}

#[test]
fn a_price_badge_is_neither_a_currency_stack_nor_an_item_variant() {
    let m = snapshot(vec![
        json!({"name_en":"Expedition Tablet","exalted":6}),
        json!({"name_en":"Headhunter","name_cn":"猎首","category":"Unique","exalted":100}),
    ]);
    let q = paste(
        "【探险碑牌】 12E\n◆【探险碑牌】 99D ×3\n[未鉴定]猎首\n神圣石 [500D] ×5",
        &m,
    );
    assert_eq!((q[0].quantity, q[0].unit_ex), (1, Some(6.)));
    assert_eq!((q[1].quantity, q[1].unit_ex), (3, Some(6.)));
    assert_eq!(q[2].unit_ex, None);
    assert_eq!((q[3].quantity, q[3].unit_ex), (5, Some(240.)));
    let title = "Rarity: Currency\nDivine Orb ×4\n--------\nStack Size: 4/10";
    assert_eq!(paste(title, &m)[0].quantity, 4);
    assert!(identify(&title.replace("4/10", "3/10"), &m, "global", "Lab").is_err());
}

#[test]
fn short_lines_currency_aliases_and_exact_dictionary_names() {
    let m = snapshot(vec![
        json!({"name_en":"Regal Orb","exalted":3.25}),
        json!({"name_en":"My Custom","name_cn":"本地物品","price_source":"custom_item","is_custom":true,"exalted":12.5}),
    ]);
    let q = paste("2D\r\n3 x Exalted Orb\n混沌石 × 4\n富豪石 ×5\nx6 本地物品\n本地物品=9E ×7\nExtra Regal Orb", &m);
    let expected = [
        (2, 240.),
        (3, 1.),
        (4, 12.),
        (5, 3.25),
        (6, 12.5),
        (7, 12.5),
    ];
    for (item, (n, value)) in q.iter().zip(expected) {
        assert_eq!((item.quantity, item.unit_ex), (n, Some(value)), "{item:?}");
    }
    assert_eq!(q[4].source, "custom_item");
    assert!(q[6].unit_ex.is_none());
}

#[test]
fn same_realm_league_source_and_freshness_required_for_rates_and_rows() {
    let mut m = snapshot(vec![
        json!({"name_en":"Foreign","realm":"global","exalted":100}),
        json!({"name_en":"Legacy","league":"Other","exalted":200}),
        json!({"name_en":"Wrong","price_source":"global","exalted":400}),
        json!({"name_en":"Here","price_source":"cn_live","exalted":3}),
    ]);
    m.realm = "cn".into();
    m.source = "poecurrency.top".into();
    assert_eq!(valid_rate(&m, "cn", "Lab"), None);
    m.source_mode = "validated".into();
    assert_eq!(valid_rate(&m, "cn", "Lab"), Some(240.));
    let q = identify("Foreign\nLegacy\nWrong\nHere", &m, "cn", "lab").unwrap();
    assert!(q[..3].iter().all(|i| i.unit_ex.is_none()));
    assert_eq!(q[3].unit_ex, Some(3.));
    for (realm, league) in [("cn", "Last"), ("global", "Lab"), ("cn", "")] {
        assert_eq!(valid_rate(&m, realm, league), None);
        assert!(identify("D\nHere", &m, realm, league)
            .unwrap()
            .iter()
            .all(|i| i.unit_ex.is_none()));
    }
    m.stale = true;
    assert_eq!(valid_rate(&m, "cn", "Lab"), None);
    assert!(identify("Here", &m, "cn", "Lab").unwrap()[0]
        .reason
        .contains("过期"));
}

#[test]
fn variants_do_not_inherit_base_price_or_match_neighboring_tier() {
    let m = snapshot(vec![
        json!({"name_en":"Uncut Skill Gem","exalted":9}),
        json!({"name_en":"Uncut Skill Gem (Level 19)","aliases":["Uncut Skill Gem"],"exalted":30}),
        json!({"name_en":"Waystone (Tier 15)","aliases":["T16"],"exalted":15}),
        json!({"name_en":"Expedition Tablet","exalted":4}),
    ]);
    let q = paste("未切割的技能宝石（等级 19）\nUncut Skill Gem (Level 18)\nT16\n換界石（階級 15）\n先祖秘藏石板\nT1.5",&m);
    assert_eq!(
        q.iter().map(|i| i.unit_ex).collect::<Vec<_>>(),
        [Some(30.), None, None, Some(15.), Some(4.), None]
    );
    for (level, price) in [(19, Some(30.)), (18, None)] {
        let text = format!(
            "Item Class: Uncut Skill Gems\nRarity: Gem\nUncut Skill Gem\n--------\nLevel: {level}"
        );
        assert_eq!(paste(&text, &m)[0].unit_ex, price);
    }
}

#[test]
fn rare_magic_unidentified_and_unique_do_not_borrow_a_base_quote() {
    let m = snapshot(vec![
        json!({"name_en":"Gold Ring","exalted":1}),
        json!({"name_en":"Named Unique","aliases":["Gold Ring"],"category":"Unique","exalted":80}),
    ]);
    for (title, extra) in [
        ("Rare\nRandom Name\nGold Ring", "+20 to maximum Life"),
        ("Magic\nGold Ring", "Unidentified"),
        ("Normal\nGold Ring", "+30% to Fire Resistance"),
        ("Unique\nGold Ring", "Unidentified"),
        ("Unique\nOther Unique\nGold Ring", "+1 to Spirit"),
        ("Unique\nNamed Unique\nGold Ring", "Corrupted"),
    ] {
        let text = format!("Item Class: Rings\nRarity: {title}\n--------\n{extra}");
        assert!(paste(&text, &m)[0].unit_ex.is_none(), "{title}");
    }
    let q = paste(
        "Item Class: Rings\nRarity: Unique\nNamed Unique\nGold Ring\n--------\n+1 to Spirit",
        &m,
    );
    assert_eq!(q[0].unit_ex, Some(80.));
    assert_eq!(paste("Gold Ring", &m)[0].unit_ex, Some(1.));
}

#[test]
fn custom_fixed_only_overrides_stale_row_and_hidden_is_not_zero() {
    let m = snapshot(vec![
        json!({"name_en":"A","name_cn":"重名","exalted":20}),
        json!({"name_en":"B","name_cn":"重名","exalted":10}),
        json!({"name_en":"Fresh","price_source":"custom_item","is_custom":true,"stale":true,"exalted":3}),
        json!({"name_en":"Stale","price_source":"custom_rate","is_custom":true,"stale":true,"exalted":4}),
        json!({"name_en":"Hidden","price_source":"custom_item","is_custom":true,"exalted":0,"suppressed":true}),
        json!({"name_en":"Hidden","exalted":8}),
        json!({"name_en":"Low","sample_count":1,"exalted":7}),
    ]);
    let q = paste("重名\nFresh\nStale\nHidden\nLow", &m);
    assert!(q[0].reason.contains("同名"));
    assert_eq!(q[1].unit_ex, Some(3.));
    assert!(q[2..]
        .iter()
        .all(|i| i.unit_ex.is_none() && i.source == "unpriced"));
    assert!(q[3].reason.contains("隐藏"));
}

#[test]
fn malformed_or_out_of_bounds_stacks_fail_atomically() {
    let m = snapshot(vec![]);
    for text in [
        "",
        "D ×0",
        "1.5D",
        "D ×1,000,001",
        "D x-3",
        "2x D ×3",
        "D\nC ×1,00",
        "2D\nItem Class: Currency\nRarity: Currency\nDivine Orb",
        "1D\nRarity: Currency\nExalted Orb",
        "Item Class: Currency\nRarity: Currency\nExalted Orb\nRarity: Currency\nDivine Orb",
        "Rarity: Currency\nDivine Orb\n--------\nStack Size: 11/10",
        "Rarity: Currency\nDivine Orb\n--------\nStack Size: 0/10",
    ] {
        assert!(identify(text, &m, "global", "Lab").is_err(), "{text}");
    }
    assert!(identify(&"D\n".repeat(101), &m, "global", "Lab").is_err());
    assert!(identify(&"a".repeat(65537), &m, "global", "Lab").is_err());
    assert_eq!(paste("D ×1,000,000", &m)[0].quantity, 1_000_000);
    assert_eq!(paste(&"D\n".repeat(100), &m).len(), 100);
}

#[test]
fn duplicate_translated_unique_titles_require_the_actual_base() {
    let m = snapshot(vec![
        json!({"name_en":"Nightfall","name_cn":"夜临","base_type":"Glacial Fortress","api_type":"UniqueArmours","exalted":12}),
        json!({"name_en":"Darkness Enthroned","name_cn":"夜临","base_type":"Fine Belt","api_type":"UniqueAccessories","exalted":45}),
    ]);
    let q = paste("夜临\nNightfall\nDarkness Enthroned", &m);
    assert!(q[0].reason.contains("同名"));
    assert_eq!(q[1].unit_ex, Some(12.));
    assert_eq!(q[2].unit_ex, Some(45.));
    let q = paste(
        "Item Class: Belts\nRarity: Unique\n夜临\nFine Belt\n--------\nItem Level: 82",
        &m,
    );
    assert_eq!(q[0].unit_ex, Some(45.));
}

#[test]
fn validated_cn_listings_is_not_sample_count_and_trade_samples_expire() {
    let mut m = snapshot(vec![
        json!({"name_cn":"富豪石","price_source":"cn_live","listings":0,"price_basis":"sell_avg_12h","exalted":0.25}),
        json!({"name_en":"Waystone (Tier 16)","price_source":"trade2_sample","realm":"cn","league":"Lab",
            "d2e":240,"d2c":20,"sample_count":4,"sampled_at":chrono::Utc::now().timestamp(),"exalted":6}),
    ]);
    m.realm = "cn".into();
    m.source = "poecurrency.top".into();
    m.source_mode = "validated".into();
    let q = identify("富豪石\nT16", &m, "cn", "Lab").unwrap();
    assert_eq!(q[0].unit_ex, Some(0.25));
    assert_eq!(q[1].unit_ex, Some(6.));
    m.items[1]["sampled_at"] = json!(chrono::Utc::now().timestamp() - 1800);
    assert!(identify("T16", &m, "cn", "Lab").unwrap()[0]
        .reason
        .contains("过期"));
}

#[test]
fn low_listings_and_zero_exalted_are_not_prices_but_tiny_exalted_is() {
    let m = snapshot(vec![
        json!({"name_en":"Overseer Tablet","listings":2,"exalted":9}),
        json!({"name_en":"Zero","exalted":0,"divine":2}),
        json!({"name_en":"Tiny","exalted":0.0002,"divine":0,"chaos":0}),
        json!({"name_en":"Large","exalted":1000000001}),
    ]);
    let q = paste("霸主石板\nZero\nTiny\nLarge", &m);
    assert!(q[0].reason.contains("不足"));
    assert_eq!(q[1].unit_ex, None);
    assert_eq!(q[2].unit_ex, Some(0.0002));
    assert_eq!(q[3].unit_ex, None);
}

#[test]
#[ignore = "replays local market data at a synthetic feed timestamp in memory"]
fn local_snapshot_replay() {
    use crate::{config::ConfigStore, market_client::MarketService};
    let dir = std::path::PathBuf::from(std::env::var_os("APPDATA").unwrap()).join("PoE2LabOverlay");
    let cfg = ConfigStore::from_path(dir.join("config.json"));
    let raw = std::fs::read(dir.join("market_cache.json")).unwrap();
    let mut replay: Value = serde_json::from_slice(&raw).unwrap();
    // Overwrite only the two in-memory feed clocks. Per-item stale
    // flags, listings, timestamps, aliases, rates, and prices are real.
    if std::env::var_os("POE2_TEST_FRESH_FEED").is_none() {
        let now = chrono::Utc::now().timestamp();
        replay["updated_at_ts"] = json!(now);
        replay["cn_live"]["updated_at_ts"] = json!(now);
    } else {
        println!("Fresh feed validation: actual server timestamps, no expiry overrides");
    }
    let svc = MarketService::from_cache(cfg.clone(), replay);
    let cases = [
        ("2D", "Divine Orb", 2),
        ("崇高石 ×3", "Exalted Orb", 3),
        ("4C", "Chaos Orb", 4),
        ("卡蘭德的魔鏡 ×5", "Mirror of Kalandra", 5),
        ("6x 光明预兆", "Omen of Light", 6),
        ("增幅石 ×7", "Orb of Augmentation", 7),
        ("剝離石 ×8", "Orb of Annulment", 8),
        ("富豪石 ×9", "Regal Orb", 9),
        ("探险碑牌 ×10", "Expedition Tablet", 10),
        ("裂隙碑牌 ×11", "Breach Tablet", 11),
        (
            "未切割的技能宝石（等级 20） ×12",
            "Uncut Skill Gem (Level 20)",
            12,
        ),
        ("獵首 ×13", "Headhunter", 13),
        ("T16 ×14", "Waystone (Tier 16)", 14),
        ("霸主碑牌 ×15", "Overseer Tablet", 15),
        (
            "Omen of Answered Prayers ×16",
            "Omen of Answered Prayers",
            16,
        ),
        ("夜临 ×17", "Nightfall", 17),
        ("赤红之革 ×18", "Sanguar Thread", 18),
    ];
    let text = cases.iter().map(|c| c.0).collect::<Vec<_>>().join("\n");
    for realm in ["global", "cn"] {
        let m = svc.build_effective_snapshot(Some(realm));
        let league = cfg.get().active_league(Some(realm));
        let rate = valid_rate(&m, realm, &league);
        assert!(rate.is_some());
        assert_eq!(
            rate,
            valid_rate(&svc.farm_rate_snapshot(realm), realm, &league)
        );
        let q = identify(&text, &m, realm, &league).unwrap();
        assert_eq!(q.len(), cases.len());
        let mut missing = vec![];
        for (i, (quote, (_, expected, n))) in q.iter().zip(cases).enumerate() {
            assert_eq!(quote.quantity, n);
            if let Some(price) = quote.unit_ex {
                let row = m.items.iter().find(|r| r["name_en"] == expected).unwrap();
                assert!(row["exalted"].as_f64() == Some(price));
            } else {
                missing.push((i + 1, quote.reason.as_str()));
            }
        }
        println!(
            "replay {realm} representative {}/{}; unpriced by index: {missing:?}",
            q.len() - missing.len(),
            q.len()
        );
        let mut priced = 0;
        let mut tiny = 0;
        for batch in m.items.chunks(100) {
            let input = batch
                .iter()
                .map(|r| r["name_en"].as_str().unwrap())
                .collect::<Vec<_>>()
                .join("\n");
            let all = identify(&input, &m, realm, &league).unwrap();
            assert_eq!(all.len(), batch.len());
            for (row, quote) in batch.iter().zip(all) {
                if let Some(value) = quote.unit_ex {
                    assert_eq!(quote.quantity, 1);
                    assert!(Some(value) == row["exalted"].as_f64());
                    assert!(value > 0.0);
                    priced += 1;
                    if row["divine"] == 0.0 || row["chaos"] == 0.0 {
                        tiny += 1;
                    }
                }
            }
        }
        assert!(priced > 0);
        println!("replay {realm} exact-English priced {priced}/{}; fresh positive E with zero displayed D or C {tiny}",m.items.len());
    }
}

/// Developer-only, no writes, no network and no individual prices, config
/// or item names logged. Raw identity coverage is not a claim of freshness.
#[test]
#[ignore = "requires a local paired config.json / market_cache.json"]
fn local_snapshot_read_only() {
    use crate::{config::ConfigStore, market_client::MarketService};
    let dir = std::path::PathBuf::from(std::env::var_os("APPDATA").unwrap()).join("PoE2LabOverlay");
    let cfg = ConfigStore::from_path(dir.join("config.json"));
    let cache = std::fs::read(dir.join("market_cache.json")).unwrap();
    let svc = MarketService::from_cache(cfg.clone(), serde_json::from_slice(&cache).unwrap());
    for realm in ["global", "cn"] {
        let m = svc.build_effective_snapshot(Some(realm));
        let league = cfg.get().active_league(Some(realm));
        let idx = shared_offline_index();
        let keys = index(&m, &idx);
        let coverage = |field: &str| {
            let mut counts = [0; 3]; // missing, unique, ambiguous
            for name in m
                .items
                .iter()
                .filter_map(|row| row[field].as_str())
                .filter(|s| !s.is_empty())
            {
                let n = keys.get(&key(&idx, name)).map(Vec::len).unwrap_or(0);
                counts[n.min(2)] += 1;
            }
            counts
        };
        let q = identify(
            "2D\n崇高石 ×10\n混沌石\n富豪石\n猎首\n探险碑牌\nT16\n夜临",
            &m,
            realm,
            &league,
        )
        .unwrap();
        let n = q.iter().filter(|row| row.unit_ex.is_some()).count();
        println!(
            "{realm}: available={} stale={} league_match={} rows={} en={:?} cn={:?} priced={n}/{}",
            m.available,
            m.stale,
            league == m.league,
            m.items.len(),
            coverage("name_en"),
            coverage("name_cn"),
            q.len()
        );
        if m.stale || !m.available || !league.eq_ignore_ascii_case(&m.league) {
            assert_eq!(n, 0);
            assert!(valid_rate(&m, realm, &league).is_none());
        }
        assert!(identify("2D", &m, realm, "wrong_league").unwrap()[0]
            .unit_ex
            .is_none());
    }
}
