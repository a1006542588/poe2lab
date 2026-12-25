//! Compile market data to literal filter conditions. A game filter has no runtime
//! price lookup, so each stack threshold belongs to one specific base type.
use super::*;

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct FilterStrategy {
    pub focus: String,
    pub locked_bases: Vec<String>,
    pub hidden_bases: Vec<String>,
    pub strict_hide_unknown: bool,
}

impl FilterCatalog {
    pub fn canonical_base(&self, name: &str) -> Option<String> {
        let name = name.trim();
        let en = match self.cn_to_en.get(name).map(Vec::as_slice) {
            Some([only]) => only,
            Some(_) => return None,
            None => name,
        };
        (en.is_ascii()
            && en.len() <= 120
            && !en.contains(['"', '#'])
            && !en.chars().any(char::is_control)
            && self.is_known_basetype(en, true))
        .then(|| en.to_owned())
    }

    pub fn normalize_strategy(&self, strategy: &FilterStrategy) -> Result<FilterStrategy, String> {
        let mut resolved = strategy.clone();
        for list in [&mut resolved.locked_bases, &mut resolved.hidden_bases] {
            if list.len() > 64 {
                return Err("每个过滤名单最多 64 个底材".into());
            }
            for base in list.iter_mut() {
                *base = self.canonical_base(base).ok_or_else(|| {
                    format!(
                        "未找到唯一底材「{}」，请填写完整的英文底材名。",
                        base.chars().take(48).collect::<String>()
                    )
                })?;
            }
            list.sort();
            list.dedup();
        }
        Ok(resolved)
    }
}

pub(super) struct CurrencyRule {
    pub protected: bool,
    pub reason: String,
    pub action: &'static str,
    pub conditions: Vec<String>,
    pub tier: FilterTierId,
}

// Only stackable, unambiguous items. An equipment variant, unique, or gem with
// the same label must never inherit a commodity's price or hiding threshold.
pub const STACKABLE: &[&str] = &[
    "Chaos Orb",
    "Exalted Orb",
    "Gemcutter's Prism",
    "Vaal Orb",
    "Orb of Alchemy",
    "Regal Orb",
    "Glassblower's Bauble",
    "Arcanist's Etcher",
    "Artificer's Orb",
    "Lesser Jeweller's Orb",
    "Blacksmith's Whetstone",
    "Armourer's Scrap",
    "Orb of Transmutation",
    "Orb of Augmentation",
    "Scroll of Wisdom",
    "Transmutation Shard",
    "Regal Shard",
    "Chance Shard",
    "Artificer's Shard",
    "Chaos Shard",
    "Exalted Shard",
    "Orb of Extraction",
    "Greater Regal Orb",
    "Greater Orb of Transmutation",
    "Greater Orb of Augmentation",
    "Breach Splinter",
    "Ritual Splinter",
    "Runic Splinter",
    "Adaptive Catalyst",
    "Carapace Catalyst",
    "Flesh Catalyst",
    "Neural Catalyst",
    "Reaver Catalyst",
    "Liquid Despair",
    "Liquid Paranoia",
    "Concentrated Liquid Isolation",
    "Concentrated Liquid Suffering",
];

pub(super) fn currency_rules(req: &FilterCompileRequest, cutoff: f64) -> Vec<CurrencyRule> {
    use FilterPresetId::*;
    use FilterTierId::*;
    let strict = matches!(req.preset, EndgameMf5e | UberDivine10e);
    let progression = matches!(req.preset, Campaign | EarlyMaps);
    let mut rows = Vec::new();
    // Guard longer names first. All negative matches remain exact, even when
    // positive rules accept price tags. A new variant should never be hidden.
    let mut bases = STACKABLE.to_vec();
    bases.sort_by_key(|name| std::cmp::Reverse(name.len()));
    for base in bases {
        let price = req
            .rates
            .item_exalted_prices
            .get(base)
            .copied()
            .filter(|p| p.is_finite() && *p > 0.0);
        let mut add = |protected: bool, action: &'static str, tier, threshold, reason: String| {
            let tagged = action == "Show" && req.appearance.compat_price_patch;
            let mut conditions = vec![
                "    Class \"Stackable Currency\"".into(),
                format_basetype_cond(&[base], tagged),
            ];
            if threshold > 1 {
                conditions.push(format!("    StackSize >= {threshold}"));
            }
            rows.push(CurrencyRule {
                protected,
                action,
                tier,
                conditions,
                reason,
            });
        };
        let tier = match base {
            "Chaos Orb" | "Vaal Orb" | "Regal Orb" | "Orb of Alchemy" => T2Chaos,
            "Exalted Orb" | "Lesser Jeweller's Orb" => T3Exalt,
            _ => LowMisc,
        };
        let Some(ex) = price else {
            let hide = strict && req.appearance.strategy.strict_hide_unknown;
            add(
                false,
                if hide { "Hide" } else { "Show" },
                if progression { tier } else { LowMisc },
                1,
                if hide {
                    "严格档 - 已选择隐藏缺少可靠行情的普通通货"
                } else {
                    "行情不足 - 保留掉落，不按零价处理"
                }
                .into(),
            );
            continue;
        };
        let high = ex >= cutoff.max(10.0);
        if progression || ex >= cutoff {
            let tier = if high {
                T1HighDiv
            } else if ex >= 3.0 {
                T2Chaos
            } else {
                tier
            };
            add(
                high,
                "Show",
                tier,
                1,
                if progression {
                    format!("开荒保留 - 单价 {ex}E")
                } else {
                    format!("行情达标 - 单价 {ex}E ≥ {cutoff}E")
                },
            );
            continue;
        }
        let ratio = cutoff / ex;
        // Ignore tiny floating-point errors when the quotient is integral.
        let min_stack = (ratio - ratio * 1e-12).ceil().max(2.0);
        if !min_stack.is_finite() || min_stack > 65535.0 {
            add(false, "Show", LowMisc, 1, "单价异常 - 保留待核实".into());
            continue;
        }
        let count = min_stack as u32;
        add(
            false,
            "Show",
            if cutoff >= 5.0 { T2Chaos } else { T3Exalt },
            count,
            format!("堆叠达标 - 单价 {ex}E × 至少 {count} 个 ≥ {cutoff}E"),
        );
        add(
            false,
            "Hide",
            LowMisc,
            1,
            format!("堆叠不足 - 单价 {ex}E，少于 {count} 个未达 {cutoff}E"),
        );
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn request(preset: FilterPresetId) -> FilterCompileRequest {
        FilterCompileRequest {
            preset,
            appearance: FilterAppearanceConfig::from_theme(FilterThemeId::ObsidianGold),
            rates: MarketRates::default(),
            custom_rules: vec![],
        }
    }

    fn item(class: &str, base: &str) -> SimulatedDropItem {
        serde_json::from_value(
            json!({"class":class,"base_type":base,"rarity":"Normal","item_level":82}),
        )
        .unwrap()
    }

    #[test]
    fn protected_items_win_even_against_a_blanket_custom_hide() {
        let mut req = request(FilterPresetId::UberDivine10e);
        req.appearance.strategy.locked_bases = vec!["Scroll of Wisdom".into()];
        req.custom_rules.push(
            serde_json::from_value(json!({
                "id":"test","title":"all","action":"Hide","tier":"low_misc"
            }))
            .unwrap(),
        );
        req.rates
            .item_exalted_prices
            .insert("Vaal Orb".into(), 15.0);
        let text = compile_filter_with_uniques(&req, &["Heavy Belt".into()]).filter_text;
        for (class, base) in [
            ("Quest Items", "Quest"),
            ("Instance Local Items", "Test"),
            ("Stackable Currency", "Scroll of Wisdom"),
            ("Stackable Currency", "Divine Orb"),
            ("Stackable Currency", "Vaal Orb"),
            ("Tablet", "Expedition Tablet"),
            ("Expedition Logbook", "Expedition Logbook"),
            ("Waystones", "Waystone (Tier 15)"),
            ("Augment", "Lesser Rune"),
            ("Stackable Currency", "Olroth's Saga"),
        ] {
            let mut drop = item(class, base);
            drop.waystone_tier = 15;
            assert_eq!(
                simulate_drop(&text, &drop).action,
                FilterAction::Show,
                "{base}"
            );
        }
        let mut unique = item("Belts", "Heavy Belt");
        unique.rarity = "Unique".into();
        assert!(simulate_drop(&text, &unique)
            .final_rule_comment
            .contains("高价变体"));
        assert_eq!(
            simulate_drop(&text, &item("Gloves", "ordinary")).action,
            FilterAction::Hide
        );
    }

    #[test]
    fn salvage_does_not_swallow_craft_bases_or_unidentified_tiers() {
        for preset in [FilterPresetId::EndgameMf5e, FilterPresetId::UberDivine10e] {
            let text = compile_official_filter(&request(preset)).filter_text;
            for (sockets, quality) in [(1, 14), (2, 14), (1, 15), (2, 15)] {
                let mut drop = item("Bows", "Gemini Bow");
                drop.sockets = sockets;
                drop.quality = quality;
                assert_eq!(simulate_drop(&text, &drop).action, FilterAction::Show);
                drop.base_type = "Other Bow".into();
                drop.rarity = "Rare".into();
                drop.unidentified_item_tier = 5;
                assert!(simulate_drop(&text, &drop)
                    .final_rule_comment
                    .contains("High Tier Rare"));
            }
        }
    }

    #[test]
    fn currency_prices_are_distinct_and_stacks_round_up_at_the_boundary() {
        let mut req = request(FilterPresetId::EndgameMf5e);
        req.rates
            .item_exalted_prices
            .extend([("Chaos Orb".into(), 2.0), ("Vaal Orb".into(), 1.0)]);
        let text = compile_official_filter(&req).filter_text;
        for (base, min) in [("Chaos Orb", 3), ("Vaal Orb", 5)] {
            let mut drop = item("Stackable Currency", base);
            drop.stack_size = min - 1;
            assert_eq!(simulate_drop(&text, &drop).action, FilterAction::Hide);
            drop.stack_size += 1;
            let result = simulate_drop(&text, &drop);
            assert_eq!(result.action, FilterAction::Show);
            assert!(result.trace[0].contains(&format!("StackSize >= {min}")));
        }
        let unk = item("Stackable Currency", "Regal Orb");
        assert_eq!(simulate_drop(&text, &unk).action, FilterAction::Show);
        req.appearance.strategy.strict_hide_unknown = true;
        let text = compile_official_filter(&req).filter_text;
        assert_eq!(simulate_drop(&text, &unk).action, FilterAction::Hide);
        for name in [
            "Perfect Regal Orb",
            "Perfect Chaos Orb",
            "Greater Chaos Orb",
        ] {
            assert_eq!(
                simulate_drop(&text, &item("Stackable Currency", name)).action,
                FilterAction::Show
            );
        }
        req.preset = FilterPresetId::Campaign;
        assert_eq!(
            simulate_drop(&compile_official_filter(&req).filter_text, &unk).action,
            FilterAction::Show
        );
    }

    #[test]
    fn simulation_does_not_claim_unimplemented_conditions_and_tracks_continue() {
        let drop = item("Bows", "Gemini Bow");
        let trace = simulate_drop(
            "Show\n Class \"Bows\"\n Continue\nHide\n BaseWard >= 5\nShow\n",
            &drop,
        );
        assert!(trace.uncertain);
        assert_eq!(trace.matched_rule_indices, vec![0]);
        assert!(trace.trace[0].contains("Continue") && trace.trace[1].contains("BaseWard"));
        assert!(!simulate_drop("Hide\n Class \"Rings\"\n BaseWard >= 5\nShow\n", &drop).uncertain);
    }

    #[test]
    fn saved_catalog_resolves_chinese_names_without_guessing() {
        let file = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../../overlay_desktop/assets/filter_catalog.json");
        let catalog = FilterCatalog::load_from_json_path(&file).unwrap();
        assert_eq!(
            catalog.canonical_base("神圣石").as_deref(),
            Some("Divine Orb")
        );
        assert_eq!(catalog.canonical_base("Divine Orb\"\nHide"), None);
    }
}
