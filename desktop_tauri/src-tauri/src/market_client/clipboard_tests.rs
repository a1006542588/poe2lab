use super::*;

#[test]
fn price_annotations_are_not_tablet_rolls() {
    for label in ["约1.2D~2.5D*", "约魔35E*", "约稀80E", "约0.2C", "T0·收益", "约<1E"] {
        let text = format!("Item Class: Tablets\nRarity: Rare\nTest\nExpedition Tablet\n--------\n地图内的符文怪物掉落的先祖秘藏日志数量提高 20% {label}");
        let item = parse_item_clipboard(&text);
        let line = &item.explicits[0];
        assert_eq!(line.stat_id.as_deref(),Some("explicit.stat_1083387327"),"{label}");
        assert_eq!(line.roll_val,Some(20.));
    }
    assert!(strip_all_patch_tags("Header\n--------\n保留约35E 包含数字").ends_with("保留约35E 包含数字"));
}

#[test]
fn clipboard_preserves_colons_inside_stat_text() {
    let item = parse_item_clipboard(concat!(
        "Item Class: Rings\nRarity: Unique\nTest\nGold Ring\n--------\n",
        "Item Level: 80\n--------\nRight ring slot: Projectiles from Spells Chain +1 times\n",
        "--------\nNote: ~price 5 divine",
    ));
    assert_eq!(item.explicits.len(), 1);
    assert!(item.explicits[0].clean.starts_with("Right ring slot:"));
    assert_eq!(item.explicits[0].affix, None);
}

#[test]
fn clipboard_class_uses_whole_words_and_supported_aliases() {
    for (class, category) in [
        ("Quarterstaff", "weapon.warstaff"),
        ("One-Handed Maces", "weapon.onemace"),
        ("Tower Shields", "armour.shield"),
        ("Focus", "armour.focus"),
        ("护手", "armour.gloves"),
        ("先祖秘藏日志", "map.logbook"),
        ("巨灵之币", "map.barya"),
        ("Precursor Tablets", "map.tablet"),
        ("Uncut Support Gems", "gem"),
        ("Drawstrings", ""),
    ] {
        assert_eq!(infer_trade2_category(class, ""), category, "{class}");
    }
}

#[test]
fn alternate_clipboard_formats_keep_magic_base_and_separate_skill_blocks() {
    let item = parse_item_clipboard(concat!(
        "\u{feff}channel message\rItem Class ： Bows\rRarity： Magic\r",
        "Sharp Gemini Bow of Haste\r\u{200b}————\rBow\r",
        "Physical Damage: 100 to 200 (augmented)\rElemental Damage: 10-30, 20–40\r",
        "Attacks per Second: 1.50\rWeapon Range: 1.4 metres\r",
        "Armour: 123\rWaystone Tier: 13\r10 Uses Remaining\r",
        "--------\rGrants Skill: Level 12 Volley\rAttack, Projectile\r",
        "Physical Damage: 1000-2000\rDeals 200% of Attack Damage\r",
        "--------\rItem Level: 82\r--------\r18% increased Attack Speed\r",
        "--------\rMirrored\rNote: ~price 1 divine",
    ));
    assert!(item.ok);
    assert_eq!(item.name, "Sharp Gemini Bow of Haste");
    assert_eq!(item.base_type, "Gemini Bow");
    assert_eq!(item.trade2_category, "weapon.bow");
    assert_eq!(
        (item.waystone_tier, item.tablet_uses, item.ilvl),
        (0, 0, 82)
    );
    assert_eq!(item.local_stats.armour, 0);
    assert_eq!(
        (item.local_stats.pdps, item.local_stats.edps),
        (225.0, 75.0)
    );
    assert_eq!(item.explicits.len(), 1);
    assert_eq!(item.explicits[0].roll_val, Some(18.0));
}

#[test]
fn clipboard_advanced_headers_reset_kind_tier_and_side_without_dropping_unknown_rolls() {
    let item = parse_item_clipboard(concat!(
        "物品分類：手套\r\n稀　有 度：稀有\r\n試樣\r\n護手\r\n--------\r\n",
        "護甲：1,235 (增幅)\n能量護盾：+108\n物品等級：80\n--------\n",
        "{ 破碎的 前綴屬性 \"試樣\" (等階：2) — 防禦 }\n+41(30-45) 試樣 A\n",
        "{ Suffix Modifier \"of Testing\" }\n−7.5% sample B\n",
        "{ 固定詞綴 }\n+23 試樣 C\n",
        "{ Enchantment Modifier }\n+3 sample D\n",
        "{ Rune Modifier }\n+8 sample E\n",
        "{ Desecrated Prefix Modifier (Tier: 4) }\n+9 sample F\n",
        "{ Crafted Suffix Modifier }\n+11 sample G\n",
    ));
    assert_eq!(item.trade2_category, "armour.gloves");
    assert_eq!(item.ilvl, 80);
    assert_eq!(
        (item.local_stats.armour, item.local_stats.energy_shield),
        (1235, 108)
    );
    assert_eq!(item.fractured.len(), 1);
    let fracture = &item.fractured[0];
    assert_eq!(
        (fracture.affix.as_deref(), fracture.tier),
        (Some("prefix"), Some(2))
    );
    assert_eq!(fracture.roll_val, Some(41.0));
    assert_eq!(fracture.stat_id, None);
    assert_eq!(
        (
            item.implicits.len(),
            item.enchants.len(),
            item.explicits.len()
        ),
        (1, 1, 5)
    );
    assert_eq!(item.implicits[0].affix, None);
    assert_eq!(item.implicits[0].tier, None);
    let suffix = item
        .explicits
        .iter()
        .find(|m| m.kind == "explicit")
        .unwrap();
    assert_eq!(
        (suffix.affix.as_deref(), suffix.tier, suffix.roll_val),
        (Some("suffix"), None, Some(-7.5))
    );
    assert!(item
        .explicits
        .iter()
        .any(|m| m.kind == "desecrated" && m.tier == Some(4)));
    assert!(item
        .explicits
        .iter()
        .any(|m| m.kind == "rune" && m.affix.is_none()));
    assert!(item
        .explicits
        .iter()
        .any(|m| m.kind == "crafted" && m.affix.as_deref() == Some("suffix")));
}

#[test]
fn advanced_tiers_are_native_fields_not_names_levels_tags_or_partial_numbers() {
    for (header, expected) in [
        (
            "{ Prefix Modifier \"Test\" (Tier: 10, Level: 72) — Life }",
            Some(10),
        ),
        (
            "｛ <rgb(139,196,255)>{前缀词缀} “试样” （阶级：2，等级：78） ｝",
            Some(2),
        ),
        ("{ 後綴屬性 「試樣」 (等階：3) — 防禦 }", Some(3)),
        ("{ 后缀属性 (阶位 4) }", Some(4)),
        ("{ Prefix Modifier (Tier: 0) }", None),
        ("{ Prefix Modifier (Tier: 1.5) }", None),
        ("{ Prefix Modifier (Tier: 2x) }", None),
        ("{ Prefix Modifier (Rank: 2, Level: 70) }", None),
        ("{ 前缀词缀 『试样 (阶级: 1)』 （等级：78） }", None),
        ("{ Suffix Modifier — Tier: 1 }", None),
        ("{ Rune Modifier (Tier: 1) }", None),
    ] {
        let item = parse_item_clipboard(&format!(
            "Item Class: Gloves\nRarity: Rare\nTest\nLinen Wraps\n--------\n{header}\n+13 sample [T1·核心]"
        ));
        assert_eq!(item.explicits[0].tier, expected, "{header}");
    }
    let unique = parse_item_clipboard(
        "Item Class: Rings\nRarity: Unique\nTest\nGold Ring\n--------\n{ Prefix Modifier (Tier: 1) }\n+13 sample",
    );
    assert_eq!(unique.explicits[0].tier, None);
}

#[test]
fn tier_groups_keep_hybrid_lines_but_stop_on_a_source_change() {
    let item = parse_item_clipboard(concat!(
        "物品类别：戒指\n稀有度：稀有\n试样\n三相戒指\n--------\n",
        "{ 后缀词缀 “考古之” (等阶: 1) }\n物品稀有度提高 16(15—18)%\n",
        "物品稀有度提高 16(15—18)% (工艺)\n",
        "{ Prefix Modifier (Tier: 3) }\n+4 sample A (fractured)\n+8 sample B (fractured)\n",
        "+12 sample C\n"
    ));
    assert_eq!(item.fractured.len(), 2);
    assert!(item.fractured.iter().all(|m| m.tier == Some(3)));
    let natural = item.explicits.iter().find(|m| m.tier == Some(1)).unwrap();
    assert_eq!(natural.stat_id.as_deref(), Some("explicit.stat_3917489142"));
    let craft = item.explicits.iter().find(|m| m.kind == "crafted").unwrap();
    assert_eq!(craft.stat_id.as_deref(), Some("crafted.stat_3917489142"));
    assert_eq!(craft.tier, None);
    let untagged = item
        .explicits
        .iter()
        .find(|m| m.clean == "+12 sample C")
        .unwrap();
    assert_eq!((untagged.tier, untagged.affix.as_deref()), (None, None));
}

#[test]
fn corrupted_headers_only_mark_their_own_stat_without_changing_trade_sources() {
    let item = parse_item_clipboard(concat!(
        "Item Class: Gloves\nRarity: Rare\nTest\nGloves\n--------\n",
        "{ Corrupted Implicit Modifier }\n+42 to maximum Life\n",
        "+18 to maximum Life (implicit)\n",
        "{ 腐化固定词缀 }\n+23 试样 A\n",
        "{ Implicit Modifier \"Corrupted\" }\n+4 sample B\n",
        "{ 腐化附魔 }\n+5 试样 C\n",
        "{ Enchantment Modifier }\n+6 sample D\n",
        "{ Corrupted Enchantment Modifier }\n+7 sample E (rune)\n",
        "{ 腐化附魔 }\n{ Prefix Modifier }\n+8 sample F\n",
        "--------\nCorrupted",
    ));
    assert!(item.corrupted);
    assert_eq!(item.implicits.len(), 4);
    let first = &item.implicits[0];
    assert_eq!(first.kind, "implicit");
    assert_eq!(first.stat_id.as_deref(), Some("implicit.stat_3299347043"));
    assert_eq!(first.roll_val, Some(42.0));
    assert_eq!(first.display_source.as_deref(), Some("corrupted"));
    assert_eq!(item.implicits[1].display_source, None);
    assert_eq!(item.implicits[2].display_source.as_deref(), Some("corrupted"));
    assert_eq!(item.implicits[3].display_source, None);
    assert_eq!(item.enchants.len(), 2);
    assert_eq!(item.enchants[0].kind, "enchant");
    assert_eq!(item.enchants[0].display_source.as_deref(), Some("corrupted"));
    assert_eq!(item.enchants[1].display_source, None);
    assert_eq!(item.explicits.len(), 2);
    assert!(item.explicits.iter().all(|m| m.display_source.is_none()));

    assert_eq!(serde_json::to_value(first).unwrap()["display_source"], "corrupted");
    let legacy = serde_json::to_value(&item.implicits[1]).unwrap();
    assert!(legacy.get("display_source").is_none());
    let restored: ParsedModLine = serde_json::from_value(legacy).unwrap();
    assert_eq!(restored.display_source, None);
}

#[test]
fn augmented_stat_tags_select_runes_but_augmented_properties_stay_properties() {
    let item = parse_item_clipboard(concat!(
        "Item Class: Gloves\nRarity: Rare\nTest\nGloves\n--------\n",
        "Quality: +20% (augmented)\n护甲：473（增幅）\nEnergy Shield: 121 (augmented)\n",
        "--------\n生命上限 +42 (augmented)\n+9 试样 A （增幅）\n+8 试样 B (增幅器)\n",
    ));
    assert_eq!(item.quality, 20);
    assert_eq!(item.local_stats.armour, 473);
    assert_eq!(item.local_stats.energy_shield, 121);
    assert_eq!(item.explicits.len(), 3);
    assert!(item.explicits.iter().all(|m| m.kind == "rune" && m.affix.is_none()));
    assert_eq!(item.explicits[0].stat_id.as_deref(), Some("rune.stat_3299347043"));
    assert_eq!(item.explicits[0].clean, "生命上限 +42");
    assert_eq!(item.explicits[1].clean, "+9 试样 A");
    assert_eq!(item.explicits[2].clean, "+8 试样 B");
}

#[test]
fn colour_and_badge_roundtrip_keeps_the_crafted_rarity_trade_id_and_roll() {
    use poe2lab_engines::patch_engine::{get_patch_preset_config, patch_csd_content, PatchPresetBundle};
    let sample = "description\n 1 base_item_found_rarity_+%\n 1\n 15|19 \"[ItemRarity|物品稀有度]提高 {0}%\"\n";
    for preset in [PatchPresetBundle::StandardFull, PatchPresetBundle::CnZeroRenameV3] {
        let mut cfg = get_patch_preset_config(preset).csd_config;
        cfg.palette = "contrast".into();
        let (result, count) = patch_csd_content("stat_descriptions.csd", sample.as_bytes(), &cfg);
        assert_eq!(count, 1);
        // Resolve the CSD placeholder and escaped braces as they appear in copied text.
        let line = std::str::from_utf8(&result).unwrap().split('"').nth(1).unwrap()
            .replace("{0}", "16(15—18)").replace("{{", "{").replace("}}", "}");
        assert_eq!(line.contains("[高稀有]"), preset == PatchPresetBundle::StandardFull);
        // Only the numeric placeholder (and optional badge) is wrapped in colour markup so
        // PoE2's native Fractured (破溃) / Desecrated / Crafted line colour remains visible!
        assert!(line.contains("[ItemRarity|物品稀有度]提高 <rgb(80,220,255)>{16(15—18)}%"), "{line}");
        assert!(!line.contains("<rgb(80,220,255)>{[ItemRarity|物品稀有度]提高"), "{line}");
        let item = parse_item_clipboard(&format!(
            "物品类别：戒指\n稀有度：稀有\n魔暴 圆环\n三相戒指\n--------\n{{ <rgb(143,233,255)>{{工艺后缀}} }}\n{line}"
        ));
        assert_eq!(item.explicits.len(), 1);
        let stat = &item.explicits[0];
        assert_eq!(stat.kind, "crafted");
        assert_eq!(stat.affix.as_deref(), Some("suffix"));
        assert_eq!(stat.stat_id.as_deref(), Some("crafted.stat_3917489142"));
        assert_eq!(stat.roll_val, Some(16.0));
        assert_eq!(stat.tier, None);
    }

    // Verify CN WeGame "破溃" wording parses cleanly as fractured with non-nested Alt header
    let cn_frac = parse_item_clipboard(concat!(
        "物品类别：戒指\n稀有度：稀有\n裂魂 指环\n三相戒指\n--------\n",
        "{ <rgb(255,208,104)>{破碎的} <rgb(139,196,255)>{前缀属性 \"巨鲸之\"} (等阶：1) }\n",
        "+145 生命上限（破溃）\n",
        "--------\n破溃物品\n",
    ));
    assert_eq!(cn_frac.fractured.len(), 1);
    assert_eq!(cn_frac.fractured[0].kind, "fractured");
    assert_eq!(cn_frac.fractured[0].roll_val, Some(145.0));
}

#[test]
fn cn_dualstring_bow_keeps_coloured_mods_and_signed_requirement_filter() {
    let text = concat!(
        "物品类别：弓类\n稀有度：稀有\n凤鸣 雷鸣\n双弦弓\n--------\n弓类\n",
        "物理伤害：45-81（增幅）\n暴击率：5.00%\n每秒攻击次数：1.15\n",
        "--------\n需求：等级 28，44 敏捷\n--------\n",
        "<rgb(80,220,255)>{弓类[Attack|攻击]有 +1% 的[Surpassing|溢出]几率发射一个额外[Projectile|投射物]}（固有词缀）\n",
        "--------\n<magic>{{物理伤害提高 61%}}\n",
        "<rgb(80,220,255)>{附加 9 - 15 物理伤害}\n",
        "<magic>{+45} [Accuracy|命中值]\n",
        "<brequelwarning>{{☠[Attributes|属性]需求降低 15%}}\n",
        "<nemesismod>{[优投射级]} <magic>{所有[Projectile|投射物]技能等级 +1}\n",
        "<magic>{+16 [Dexterity|敏捷]}"
    );
    let item = parse_item_clipboard(text);
    assert_eq!(item.trade2_category, "weapon.bow");
    assert_eq!(item.base_type, "双弦弓");
    assert_eq!(item.local_stats.pdps, round_dp(63.0 * 1.15, 1));
    assert_eq!(item.implicits.len(), 1);
    assert_eq!(item.implicits[0].stat_id.as_deref(), Some("implicit.stat_2463230181"));
    assert_eq!(item.implicits[0].roll_val, Some(1.0));
    assert_eq!(item.explicits.len(), 6);
    for (id, roll) in [
        ("explicit.stat_1509134228", 61.0),
        ("explicit.stat_1940865751", 12.0),
        ("explicit.stat_691932474", 45.0),
        ("explicit.stat_3639275092", -15.0),
        ("explicit.stat_1202301673", 1.0),
        ("explicit.stat_3261801346", 16.0),
    ] {
        let line = item.explicits.iter().find(|m| m.stat_id.as_deref() == Some(id))
            .unwrap_or_else(|| panic!("missing {id} in {}", item.raw_cleaned));
        assert_eq!(line.roll_val, Some(roll), "{id}");
        assert_eq!(line.stat_inverted, roll < 0.0, "{id}");
        assert_eq!(line.tier, None, "a patch badge is not a native tier");
    }
    assert!(!item.raw_cleaned.contains('☠'));
    let advanced = parse_item_clipboard(&text.replace(
        "<brequelwarning>{{☠[Attributes|属性]需求降低 15%}}",
        "{ 后缀词缀 “价值之” }\n<magic>{[Attributes|属性]需求降低 15%}\n{ 后缀词缀 }",
    ));
    let req = advanced.explicits.iter().find(|m| m.clean == "属性需求降低 15%").unwrap();
    assert_eq!((req.affix.as_deref(), req.tier), (Some("suffix"), Some(5)));
    let idx = shared_offline_index();
    for realm in ["cn", "global"] {
        let body = build_trade2_search_payload(&json!({
            "category": "weapon.bow", "rarity": "rare",
            "stat_groups": [{"type": "and", "filters": [{"id": req.stat_id, "max": req.roll_val}]}]
        }), realm, &idx);
        assert_eq!(body["query"]["stats"][0]["filters"],
            json!([{"id":"explicit.stat_3639275092","value":{"max":-15.0}}]));
    }
    assert!(idx.match_mod_to_stat("属性需求降低 15%", "explicit", "accessory.ring").is_none());
}

#[test]
fn only_known_good_band_badges_are_removed_from_stat_text() {
    for badge in ["良移速", "良火抗", "良冰抗", "良电抗", "良混抗", "良全抗"] {
        let text = format!("Header\n--------\n<divination>{{[{badge}]}} 移动速度提高 25%");
        let stripped = strip_all_patch_tags(&text);
        assert_eq!(stripped.lines().last().unwrap().trim(), "移动速度提高 25%");
    }
    assert_eq!(
        strip_all_patch_tags("Header\n--------\n[良性效果]持续时间提高 20%\n[良移速加成]\n[良火抗|保留]"),
        "Header\n--------\n良性效果持续时间提高 20%\n良移速加成\n保留"
    );
}

#[test]
fn clipboard_rolls_distinguish_bounds_from_actual_ranges_and_keep_signs() {
    for (text, expected) in [
        ("Adds 3 to 20 Fire Damage", 11.5),
        ("附加 3 至 20 火焰伤害", 11.5),
        ("-20 to -10 sample", -15.0),
        ("-20% to Fire Resistance", -20.0),
        ("10% chance to deal 1-4 extra damage", 10.0),
    ] {
        assert_eq!(clipboard_roll(text), Some(expected), "{text}");
    }
    let item = parse_item_clipboard(concat!(
        "Item Class: Bows\nRarity: Rare\nTest\nGemini Bow\n--------\n",
        "Adds 10(8-12) to 21(18-24) Fire Damage (fractured)\n",
        "+44(31-45) to maximum [Life] (crafted)\n",
        "+7 generic stat （符文）\n+2 generic stat (褻瀆)\n",
        "+3 generic stat (固定)\n+42 to [Fire|Fire] [Resistance]\n"
    ));
    assert_eq!(item.fractured[0].roll_val, Some(15.5));
    assert_eq!(item.fractured[0].clean, "Adds 10 to 21 Fire Damage");
    assert!(item.raw_cleaned.contains("+42 to Fire Resistance"));
    assert!(item
        .implicits
        .iter()
        .any(|m| m.kind == "implicit" && m.clean == "+3 generic stat"));
    assert!(item
        .explicits
        .iter()
        .any(|m| m.kind == "rune" && m.clean == "+7 generic stat"));
    assert!(item
        .explicits
        .iter()
        .any(|m| m.kind == "desecrated" && m.clean == "+2 generic stat"));
}

#[test]
fn clipboard_gems_tablets_and_currency_preserve_only_relevant_properties() {
    let gem = parse_item_clipboard(concat!(
        "物品種類：輔助寶石\u{2028}稀有度：寶石\u{2028}連鎖\u{2028}────\n",
        "輔助寶石等級：3\n品質：+18%\n--------\n需求：\n等級：64\n",
        "--------\n物理傷害：30-90\n每秒攻擊次數：2.5\n+20 最大生命"
    ));
    assert_eq!(gem.trade2_category, "gem.supportgem");
    assert_eq!((gem.gem_level, gem.quality), (3, 18));
    assert_eq!(gem.local_stats.total_dps, 0.0);
    assert!(gem.explicits.is_empty());

    let currency = parse_item_clipboard("Rarity: Currency\nOmen of Whittling\n--------\nStack Size: 1,000 / 5,000\n--------\nRight click to activate");
    assert_eq!(currency.trade2_category, "currency.omen");
    assert_eq!((currency.stack_size, currency.stack_max), (1000, 5000));
    let uncut = parse_item_clipboard("物品種類：可堆疊通貨\n稀有度：通貨\n未雕刻技能寶石（20 級）");
    assert_eq!(
        (uncut.trade2_category.as_str(), uncut.gem_level),
        ("gem", 20)
    );

    let tablet = parse_item_clipboard("Item Class: Tablets\nRarity: Rare\nTemple of Breach\nRitual Tablet\n--------\n剩餘 7 次\n--------\nItem Rarity: +54%\nArea Level: 63");
    assert_eq!(tablet.tablet_canonical_en.as_deref(), Some("Ritual Tablet"));
    assert_eq!(
        (
            tablet.tablet_uses,
            tablet.waystone_stats.iir,
            tablet.area_level
        ),
        (7, 0, 0)
    );
    assert!(tablet.explicits.is_empty());
}
