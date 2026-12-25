use super::*;
use crate::{config::ConfigStore, market_client::MarketService};
use poe2lab_engines::font_vfx_engine::decode_utf16le_or_utf8;

fn fixture() -> Value {
    let rates = json!({"divine_to_exalted": 500, "divine_to_chaos": 20});
    json!({
        "source":"poe.ninja/poe2", "league":"GL", "updated_at":1797927062,
        "rates":{"divine_to_exalted":300, "divine_to_chaos":25},
        "items":[
            {"name_en":"Shared","exalted":12, "stale":true},
            {"name_en":"Only Global","exalted":99},
            {"name_en":"Foreign","exalted":123,"price_source":"poe2scout"}
        ],
        "cn_live":{
            "available":true,"provider":"cn_live_api", "source_host":"poecurrency.top",
            "league":"CN", "rates":rates, "updated_at_ts":1797927062000_i64,
            "items":[
                {"name_en":"Shared","name_cn":"同名","category":"通货","exalted":38,
                    "aliases":["别名"],"price_basis":"buy_avg_12h_fallback"},
                {"name_cn":"仅国服","exalted":11},
                {"name_en":"Foreign","exalted":200,"price_source":"poe.ninja"}
            ]
        },
        "tablet_market":{"cn":{
            "realm":"cn","league":"CN","rates":rates,
            "base_prices":{"Breach":{"source":"poe.ninja_scaled_cn"}},
            "affix_prices":{"Breach":{
                "map_item_drop_quantity_+%":{"source":"calibrated","tier":"T0","magic_ex":1500,"rare_ex":7800},
                "invalid":{"stat_id":"wrong","magic_ex":5},
                "other":{"tablet_kind":"Temple","lo_ex":40}
            }}
        }}
    })
}

#[test]
fn realm_quotes_do_not_mix_and_only_matching_tablets_are_priced() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let svc = MarketService::from_cache(cfg, fixture());
    let (gl, gl_tablets) = svc.patch_snapshot("global");
    let (cn, tablets) = svc.patch_snapshot("cn");
    assert_eq!(gl.source, "poe.ninja");
    assert_eq!(cn.source, "poecurrency.top");
    assert_eq!(gl.updated_at, "2026-12-22 16:11:02");
    assert_eq!(gl.updated_at, cn.updated_at);
    assert_eq!(
        (gl.item_count, cn.item_count, gl.cached_item_count),
        (2, 2, 1)
    );
    assert_eq!(gl.items[0]["exalted"], 12.0);
    assert_eq!(cn.items[0]["exalted"], 38.0);
    assert_eq!(cn.items[0]["price_basis"], "buy_avg_12h_fallback");
    let (index, _) = build_price_lookup_from_snapshot(&cn.items, cn.d2e, cn.d2c);
    assert_eq!(index["别名"], 38.0);
    assert_eq!(index["仅国服"], 11.0);
    assert!(!index.contains_key("only global"));
    assert_eq!(gl_tablets["source"], "offline_tiers");
    assert_eq!(gl_tablets["live_override_count"], 0);
    assert_eq!(gl_tablets["affix_prices"].as_object().unwrap().len(), 8);
    let mut message = String::new();
    assert!(price_plan(&cn, &tablets, "global", "CN", true, &mut message).is_err());
    assert!(price_plan(&cn, &tablets, "cn", "GL", true, &mut message).is_err());
    assert!(price_plan(&cn, &gl_tablets, "cn", "CN", true, &mut message).is_err());
    price_plan(&cn, &tablets, "cn", "CN", true, &mut message).unwrap();
    assert!(message.contains("只标注 T0–T2") && !message.contains("收到 1 项碑牌词缀参考价"));
    assert!(tablets["base_prices"]["Breach"].is_null());
    assert!(tablets["affix_prices"]["Breach"]["map_item_drop_quantity_+%"]["magic_ex"].is_null());
    let quotes = parse_tablet_prices_map(&tablets);
    assert!(!quotes["Breach"].contains_key("invalid") && !quotes["Breach"].contains_key("other"));
    assert_eq!(quotes["Breach"]["map_item_drop_quantity_+%"], TabletLabel::Priority(0));
    let th = compute_price_color_thresholds(&[], cn.d2e, cn.d2c, None);
    let csd = "description\n  1 map_item_drop_quantity_+%\n  lang \"Simplified Chinese\"\n  1\n  # \"物品数量\"\n  lang \"Traditional Chinese\"\n  1\n  # \"物品數量\"\n";
    let (files, matched) = build_priced_tablet_resources(csd.as_bytes(), None, &quotes, &th);
    assert_eq!(matched, 8); // one shared stat, eight independent qualitative labels
    let text = |kind| {
        decode_utf16le_or_utf8(
            &files[&format!("data/statdescriptions/poe2lab/{kind}_tablet_stat_descriptions.csd")],
        )
    };
    assert_eq!(text("breach").matches("T0·收益").count(), 2);
    assert!(!text("breach").contains("3.0D"));
    assert!(text("temple").contains("T0·收益") && !text("temple").contains("3.0D"));
}

#[test]
fn local_tablet_references_survive_and_labels_do_not_change_trade_stats() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let now = chrono::Utc::now().timestamp();
    for (source, age, expected) in [
        ("cn_live", 0, TabletLabel::Priority(0)),
        ("trade2_live", 0, TabletLabel::Range { magic: Some(1500.), rare: Some(7800.), low_sample: false }),
        ("trade2_partial", 0, TabletLabel::Range { magic: Some(1500.), rare: None, low_sample: true }),
        ("trade2_live", 1850, TabletLabel::Priority(0)),
        ("trade2_partial", -500, TabletLabel::Priority(0)),
    ] {
        let mut raw = fixture();
        let matrix = &mut raw["tablet_market"]["cn"];
        if source == "cn_live" {
            matrix["base_prices"]["Breach"]["source"] = source.into();
        } else {
            let row = &mut matrix["affix_prices"]["Breach"]["map_item_drop_quantity_+%"];
            row["source"] = source.into();
            row["realm"] = "cn".into();
            row["league"] = "CN".into();
            row["updated_at"] = (now - age).into();
            row["magic_count"] = if source == "trade2_live" { 5.into() } else { 2.into() };
            if source == "trade2_live" { row["rare_count"] = 5.into(); }
        }
        let (_, tab) = MarketService::from_cache(cfg.clone(), raw).patch_snapshot("cn");
        let quotes = parse_tablet_prices_map(&tab);
        assert_eq!(quotes["Breach"]["map_item_drop_quantity_+%"], expected);
    }
    let raw = "裂隙碑牌\n--------\n数量 +10% <b>{{<fire>{{<gradient:rare>{{T0·收益}}}}}}\n稀有度 +8% 约3.0D\n普通词缀 T1";
    assert_eq!(crate::market_client::strip_all_patch_tags(raw),
        "裂隙碑牌\n--------\n数量 +10%\n稀有度 +8%\n普通词缀 T1");
}

#[test]
fn global_matrix_rejects_calibrations_foreign_leagues_and_legacy_partial_prices() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let mut raw = fixture();
    raw["tablet_market"]["global"] = json!({
        "realm":"global", "league":"GL", "rates":raw["rates"],
        "affix_prices":{"Expedition":{
            "calculated":{"tier":"T1","source":"calibrated","magic_ex":9999},
            "foreign":{"tier":"T0","source":"trade2_live","realm":"cn","league":"CN","magic_ex":100,
                "magic_count":5,"updated_at":chrono::Utc::now().timestamp()},
            "old":{"tier":"T2","source":"trade2_partial","sample_count":10,"rare_ex":9999},
            "rare":{"tier":"T2","source":"trade2_partial","realm":"global","league":"GL","rare_ex":30,
                "rare_count":4,"updated_at":chrono::Utc::now().timestamp()}
        }}
    });
    let (market, tab) = MarketService::from_cache(cfg, raw).patch_snapshot("global");
    let quotes = parse_tablet_prices_map(&tab);
    let rows = &quotes["Expedition"];
    assert_eq!(rows["calculated"], TabletLabel::Priority(1));
    assert_eq!(rows["foreign"], TabletLabel::Priority(0));
    assert_eq!(rows["old"], TabletLabel::Priority(2));
    assert_eq!(rows["rare"], TabletLabel::Range { magic: None, rare: Some(30.), low_sample: true });
    assert!(patch_prices(&market, &json!({}), &json!({"price_colors":false})).thresholds.plain_text);
}

#[test]
fn fast_refresh_remembers_renaming_independently_for_each_realm() {
    let legacy = json!({"realm":"global","zero_rename":false});
    assert!(refresh_zero_rename(&legacy, "cn"));
    assert!(!refresh_zero_rename(&legacy, "global"));
    let current = json!({"realm":"global","zero_rename":true,"zero_rename_by_realm":{"cn":false,"global":true}});
    assert!(!refresh_zero_rename(&current, "cn"));
    assert!(refresh_zero_rename(&current, "global"));
    let old = json!({"icon_receipts_by_realm":null});
    let records = receipt_by_realm(&old, "cn", json!({"icon_selected":["waystone_16"]}));
    let meta = json!({"icon_receipts_by_realm":records});
    let next = receipt_by_realm(&meta, "global", json!({"icon_selected":[]}));
    assert_eq!(next["cn"], records["cn"]);
    assert_eq!(next["global"]["icon_selected"], json!([]));
}

#[test]
fn prices_follow_exact_metadata_even_when_names_are_replaced() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    cfg.update_patch(json!({"price_patch_options":{"custom_prices":{"cn":{
        "enabled":true,"items":{
            "換界石（階級 15）":{"value":0.001,"unit":"E"},
            "T16":{"value":0,"unit":"E"},
            "通用碑牌":{"value":0.25,"unit":"E"},
            "宏伟计划":{"value":2,"unit":"D","category":"传奇碑牌"}
        }
    }}}})).unwrap();
    let svc = MarketService::from_cache(cfg.clone(), fixture());
    let (market, _) = svc.patch_snapshot("cn");
    let saved = cfg.get().price_patch_options;
    let ctx = patch_prices(&market, &Value::Null, &saved);
    assert_eq!(ctx.price_map["the grand project"], 1000.);
    assert_eq!(ctx.price_map["irradiated tablet"], 0.25);
    assert_eq!(ctx.price_map["waystone (tier 15)"], 0.001);
    assert!(!ctx.price_map.contains_key("waystone (tier 16)"));
    let mut rows = Datc64Table::build_synthetic(365, 3);
    for (r, id) in ["Metadata/Items/Maps/MapKeyTier15", "Metadata/Items/Maps/MapKeyTier16",
        "Metadata/Items/TowerAugment/GenericAugment"].into_iter().enumerate() {
        rows.write_string(r, 0, id);
        rows.write_string(r, 32, "同名");
    }
    let apply = |b: &[u8], no_rename| patch_base_item_types_prices(
        b, None, &ctx.price_map, &ctx.thresholds, &ctx.currency_cfg, ctx.hide_1c, no_rename,
    ).unwrap();
    let original = rows.to_bytes();
    assert_eq!(apply(&original, true), (original.clone(), 0));
    let (priced, count) = apply(&original, false);
    assert_eq!(count, 2);
    let table = Datc64Table::parse(&priced).unwrap();
    assert!(table.read_string(0, 32).unwrap().contains("<0.01E"));
    assert_eq!(table.read_string(1, 32).as_deref(), Some("同名"));
    assert!(table.read_string(2, 32).unwrap().contains("0.25E"));
    assert_eq!(apply(&priced, false), (priced, 0));
    let mut icons = icons::plan(&json!({"icon_unique_tablets":true})).unwrap();
    let report = icons::attach_prices(&mut icons, true, &ctx.price_map, &ctx.thresholds, &ctx.currency_cfg, ctx.hide_1c);
    assert_eq!((report.priced, report.missing, report.filtered), (3, 30, 0));
    let gl = patch_prices(&svc.patch_snapshot("global").0, &Value::Null, &saved);
    assert!(!gl.price_map.contains_key("the grand project") && !gl.price_map.contains_key("waystone (tier 15)"));
}

#[test]
#[ignore = "read-only captured prices.json and global/cn data tables under POE2LAB_ICON_FIXTURE"]
fn price_names_from_local_copies() {
    let root = PathBuf::from(std::env::var_os("POE2LAB_ICON_FIXTURE").unwrap());
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let raw = serde_json::from_slice(&fs::read(root.join("prices.json")).unwrap()).unwrap();
    let svc = MarketService::from_cache(cfg.clone(), raw);
    for (realm, lang) in [("global", "traditional chinese"), ("cn", "simplified chinese")] {
        let (mut market, _) = svc.patch_snapshot(realm);
        // Replay the captured feed as of capture time, not as live quotes.
        market.stale = false;
        let ctx = patch_prices(&market, &Value::Null, &cfg.get().price_patch_options);
        assert!(market.available && ctx.currency_cfg.min_exalted == 0.);
        let base = root.join(realm).join("data/balance");
        let mut covered = HashSet::new();
        for (file, col, words) in [("baseitemtypes.datc64",32,false), ("words.datc64",48,true)] {
            let english = fs::read(base.join(file)).unwrap();
            let loc = fs::read(base.join(lang).join(file)).unwrap();
            let table = Datc64Table::parse(&english).unwrap();
            let patch = if words { patch_words_datc64 } else { patch_base_item_types_prices };
            let mut last = loc;
            for style in ["equals_suffix", "prefix", "suffix", "markup"] {
                let currency = PriceCurrencyConfig { style:style.into(), marker:"tier".into(), ..Default::default() };
                let run = |input: &[u8]| patch(input, Some(&english), &ctx.price_map,
                    &ctx.thresholds, &currency, false, false).unwrap();
                let (out, _) = run(&last);
                let (again, extra) = run(&out);
                assert!(extra == 0 && again == out, "{realm}: {file} {style}, changed twice: {extra}");
                let stamped = Datc64Table::parse(&out).unwrap();
                let mut n = 0;
                for r in 0..stamped.row_count {
                    let Some(name) = stamped.read_string(r, col) else { continue };
                    let plain = strip_price_tags_surgically(&name);
                    if name == plain { continue; }
                    covered.insert(plain.trim().to_ascii_lowercase());
                    if let Some(en) = table.read_string(r, col) {
                        covered.insert(strip_price_tags_surgically(&en).trim().to_ascii_lowercase());
                    }
                    n += 1;
                }
                assert!(n > 0);
                println!("{realm} {file} {style}: {n} stamped rows, {extra} repeated edits");
                last = out;
            }
        }
        let missing: Vec<_> = market.items.iter().filter(|item| {
            ![&item["name_en"], &item["name_cn"]].into_iter()
                .chain(item["aliases"].as_array().into_iter().flatten())
                .filter_map(Value::as_str)
                .any(|name| !name.trim().is_empty() && covered.contains(&name.trim().to_ascii_lowercase()))
        }).map(|it| &it["name_en"]).collect();
        println!("{realm}: {}/{} quotes matched to visible labels", market.items.len()-missing.len(), market.items.len());
        assert!(missing.is_empty(), "{missing:?}");
    }
}

#[test]
fn incomplete_sources_and_mismatched_tablet_matrices_are_isolated() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let read = |data| MarketService::from_cache(cfg.clone(), data).patch_snapshot("cn");
    for mode in ["validated", "public"] {
        let mut data = fixture();
        data["cn_live"]["source_mode"] = mode.into();
        let (m, tab) = read(data);
        assert_eq!(m.source_mode, mode);
        let mut msg = String::new();
        price_plan(&m, &tab, "cn", "CN", true, &mut msg).unwrap();
        assert_eq!(msg.contains("公开汇总"), mode == "public");
    }
    for (key, bad) in [
        ("rates", json!({"divine_to_exalted": 5})),
        ("provider", json!("qq_trade")),
        ("source_host", json!("poecurrency.top.invalid")),
        ("items", json!([])),
        ("available", json!(false)),
    ] {
        let mut data = fixture();
        data["cn_live"][key] = bad;
        let (m, tab) = read(data);
        assert!(!m.available && m.items.is_empty() && tab.is_null());
        assert_eq!((m.d2e, m.d2c), (0.0, 0.0));
    }
    let mut data = fixture();
    data["cn_live"] = Value::Null;
    assert!(!read(data).0.available);
    let mut data = fixture();
    data["cn_live"]
        .as_object_mut()
        .unwrap()
        .remove("source_host");
    assert_eq!(read(data.clone()).0.source, "cn_live_api");
    for (key, bad) in [
        ("realm", json!("global")),
        ("league", json!("old")),
        (
            "rates",
            json!({"divine_to_exalted":500,"divine_to_chaos":25}),
        ),
    ] {
        let mut invalid = data.clone();
        invalid["tablet_market"]["cn"][key] = bad;
        let (m, tab) = read(invalid);
        assert!(m.available && tab.is_null());
    }
}

#[test]
fn custom_price_preview_is_stable_and_suppressed_prices_stay_hidden() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    cfg.update_patch(json!({"price_patch_options":{"custom_prices":{"cn":{
        "enabled":true,"items":{"别名":{"value":2,"unit":"D"},"B":{"value":3},
            "A":{"value":1},"神圣石":{"value":0,"unit":"E"}}
    }}}}))
    .unwrap();
    let svc = MarketService::from_cache(cfg, fixture());
    let plan = || {
        let (m, tab) = svc.patch_snapshot("cn");
        let (index, _) = build_price_lookup_from_snapshot(&m.items, m.d2e, m.d2c);
        assert_eq!(index["shared"], 1000.0);
        assert!(!index.contains_key("divine orb"));
        price_plan(&m, &tab, "cn", "CN", true, &mut String::new()).unwrap()
    };
    let first = plan();
    for _ in 0..8 {
        assert_eq!(plan(), first);
    }
    assert_eq!(svc.patch_snapshot("global").0.items[0]["exalted"], 12.0);
}

#[test]
#[ignore = "read-only extraction from both local clients and a captured public gateway response"]
fn read_local_price_templates() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let raw = serde_json::from_slice(&fs::read(std::env::var_os("POE2LAB_MARKET_FIXTURE").unwrap()).unwrap()).unwrap();
    let svc = MarketService::from_cache(cfg, raw);
    for (realm, var, lang) in [
        ("global", "POE2_TEST_GLOBAL", "traditional chinese"),
        ("cn", "POE2_TEST_CN", "simplified chinese"),
    ] {
        let game = std::env::var(var).unwrap();
        validate_patch_target(&game, realm).unwrap();
        let client = BundleToolClient::new(get_bundle_tool_exe().unwrap(), game.into(), None);
        let dir = tmp.path().join(realm);
        let paths = vec![
            format!("data/balance/{lang}/baseitemtypes.datc64"),
            "data/balance/baseitemtypes.datc64".into(),
            "data/statdescriptions/tablet_stat_descriptions.csd".into(),
            "metadata/items/toweraugments/toweraugment.it".into(),
        ];
        assert_eq!(client.extract(&dir, &paths, false, |_| {}).unwrap().exit_code, 0);
        let read = |i: usize| fs::read(dir.join(&paths[i])).unwrap();
        let (localized, english) = (read(0), read(1));
        let (m, tab) = svc.patch_snapshot(realm);
        let (index, values) = build_price_lookup_from_snapshot(&m.items, m.d2e, m.d2c);
        let th = compute_price_color_thresholds(&values, m.d2e, m.d2c, None);
        for style in ["equals_suffix", "prefix", "suffix", "markup"] {
            let cfg = parse_price_currency_config(&json!({"style":style, "marker":"tier"}), &Value::Null);
            let price = |input: &[u8]| patch_base_item_types_prices(
                input, Some(&english), &index, &th, &cfg, false, false,
            ).unwrap();
            let (bytes, count) = price(&localized);
            let (twice, extra) = price(&bytes);
            println!("{realm} {style}: {count} name changes, {extra} reapplications");
            assert!(count > 0);
            assert_eq!(extra, 0);
            assert!(bytes == twice);
        }
        let (files, matched) = build_priced_tablet_resources(
            &read(2), Some(&read(3)), &parse_tablet_prices_map(&tab), &th,
        );
        println!("{realm} client: {} tablet files, {matched} stat tags", files.len());
        assert_eq!(files.len(), 16);
        assert!(matched > 0);
        if realm == "cn" && tab["base_prices"].as_object().is_some_and(|rows| rows.is_empty())
            && tab["live_override_count"] == 0 {
            let texts = files.values().map(|b| decode_utf16le_or_utf8(b)).collect::<Vec<_>>().join("\n");
            assert!(texts.contains("·收益"));
            assert!(!regex::Regex::new(r"约[0-9]+(?:\.[0-9]+)?[DCE]").unwrap().is_match(&texts));
        }
    }
}

#[test]
#[ignore = "read-only local gateway response and optional tablet description fixture"]
fn read_local_market_fixture() {
    let tmp = tempfile::tempdir().unwrap();
    let cfg = ConfigStore::from_path(tmp.path().join("config.json"));
    let raw: Value = serde_json::from_slice(
        &fs::read(std::env::var_os("POE2LAB_MARKET_FIXTURE").unwrap()).unwrap(),
    )
    .unwrap();
    let svc = MarketService::from_cache(cfg.clone(), raw.clone());
    for realm in ["global", "cn"] {
        let (m, tab) = svc.patch_snapshot(realm);
        let mut message = String::new();
        price_plan(
            &m,
            &tab,
            realm,
            &cfg.get().active_league(Some(realm)),
            true,
            &mut message,
        )
        .unwrap();
        let data = if realm == "cn" { &raw["cn_live"] } else { &raw };
        let quotes = parse_tablet_prices_map(&tab);
        let count = quotes.values().map(HashMap::len).sum::<usize>();
        let source_count = tab["affix_prices"]
            .as_object()
            .unwrap()
            .values()
            .map(|v| v.as_object().unwrap().len())
            .sum::<usize>();
        assert_eq!(count, source_count);
        assert_eq!(quotes.len(), 8);
        assert!(m.item_count > 0 && m.item_count <= data["items"].as_array().unwrap().len());
        let (_, prices) = build_price_lookup_from_snapshot(&m.items, m.d2e, m.d2c);
        let th = compute_price_color_thresholds(&prices, m.d2e, m.d2c, None);
        println!(
            "{realm}: {} items; {count}/{source_count} tablet labels; {message}",
            m.item_count
        );
        if let Some(path) = std::env::var_os("POE2LAB_TABLET_FIXTURE") {
            let csd = fs::read(path).unwrap();
            let (files, matched) = build_priced_tablet_resources(&csd, None, &quotes, &th);
            println!(
                "{realm}: {matched}/{count} distinct tags; {} in-memory files",
                files.len()
            );
            assert_eq!(files.len(), 16);
            assert_eq!(matched, count, "{realm}: every supported tablet stat must reach the Chinese CSD");
        }
    }
}
