//! Single-stat equipment rolls present in the client's common CSD. The same
//! stat can appear on different bases, so these are visual bands, not tiers.
use super::{CLR_T0_GOLD, CLR_T1_PURPLE, CLR_T2_CYAN};

type Band = (&'static str, &'static str, &'static str);
type Rule = (&'static str, &'static str, [Band; 4]);

// Keep the original selector domain: `#` also includes zero and negatives,
// while `1|#` must not claim the separate `#|-1` translation.
macro_rules! roll {
    ($id:literal, $selector:literal, $name:literal, $top:literal, $high:literal, $good:literal, $rest:literal) => {
        (
            $id,
            $selector,
            [
                ($top, CLR_T0_GOLD, concat!("顶", $name)),
                ($high, CLR_T1_PURPLE, concat!("高", $name)),
                ($good, CLR_T2_CYAN, concat!("优", $name)),
                ($rest, "", ""),
            ],
        )
    };
}

// Cutoffs use the roll ranges in poe2_affix_catalog.json. Keep aliases in
// sync with the corresponding base stats, but never infer IDs from a substring.
const RULES: &[Rule] = &[
    roll!("item_found_rarity_+%", "1|#", "稀有", "25|#", "15|24", "11|14", "1|10"),
    roll!("local_spirit", "#", "精魂", "51|#", "43|50", "35|42", "#|34"),
    roll!("local_spirit_+%", "1|#", "精魂%", "61|#", "56|60", "51|55", "1|50"),
    roll!("base_all_attributes", "#", "全属", "23|#", "15|22", "11|14", "#|10"),
    roll!("trap_skill_gem_level_+", "#", "陷阱级", "5|#", "4", "3", "#|2"),
    // Attacks, spells and critical strikes. The three caster bases have
    // separate stat IDs even though their visible Chinese text is identical.
    roll!("local_accuracy_rating", "#", "命中", "551|#", "451|550", "347|450", "#|346"),
    roll!("accuracy_rating", "#", "命中", "551|#", "451|550", "347|450", "#|346"),
    roll!("elemental_damage_with_attack_skills_+%", "1|#", "元素攻", "120|#", "87|119", "63|86", "1|62"),
    roll!("attack_critical_strike_chance_+%", "1|#", "攻暴", "35|#", "30|34", "25|29", "1|24"),
    roll!("attack_critical_strike_multiplier_+", "#", "攻暴伤", "35|#", "30|34", "25|29", "#|24"),
    roll!("local_critical_strike_multiplier_+", "#", "暴伤", "23|#", "20|22", "17|19", "#|16"),
    roll!("base_projectile_speed_+%", "1|#", "投射速", "36|#", "31|35", "26|30", "1|25"),
    roll!("damage_+%_with_bow_skills", "1|#", "弓伤", "41|#", "36|40", "31|35", "1|30"),
    roll!("spell_damage_+%", "1|#", "法伤", "39|#", "33|38", "27|32", "1|26"),
    roll!("foci_mod_all_spell_damage_+%_final", "1|#", "法术总增", "20|#", "18|19", "16|17", "1|15"),
    roll!("wand_mod_all_spell_damage_+%_final", "1|#", "法术总增", "52|#", "47|51", "42|46", "1|41"),
    roll!("staff_mod_all_spell_damage_+%_final", "1|#", "法术总增", "88|#", "77|87", "67|76", "1|66"),
    roll!("spell_critical_strike_chance_+%", "1|#", "法暴", "90|#", "60|89", "47|59", "1|46"),
    roll!("base_spell_critical_strike_multiplier_+", "1|#", "法暴伤", "53|#", "35|52", "25|34", "1|24"),
    roll!("fire_damage_+%", "1|#", "火伤", "35|#", "29|34", "23|28", "1|22"),
    roll!("cold_damage_+%", "1|#", "冰伤", "35|#", "29|34", "23|28", "1|22"),
    roll!("lightning_damage_+%", "1|#", "电伤", "35|#", "29|34", "23|28", "1|22"),
    roll!("chaos_damage_+%", "1|#", "混伤", "35|#", "29|34", "23|28", "1|22"),
    roll!("non_skill_base_all_damage_%_to_gain_as_fire", "1|#", "额外火", "55|#", "28|54", "22|27", "1|21"),
    roll!("non_skill_base_all_damage_%_to_gain_as_cold", "1|#", "额外冰", "55|#", "28|54", "22|27", "1|21"),
    roll!("non_skill_base_all_damage_%_to_gain_as_lightning", "1|#", "额外电", "55|#", "28|54", "22|27", "1|21"),
    roll!("ignite_chance_+%", "1|#", "易燃", "91|#", "71|90", "51|70", "1|50"),
    roll!("shock_chance_+%", "1|#", "感电", "91|#", "71|90", "51|70", "1|50"),
    roll!("hit_damage_freeze_multiplier_+%", "1|#", "冻结", "71|#", "51|70", "31|50", "1|30"),
    roll!("local_hit_damage_stun_multiplier_+%", "1|#", "晕眩", "71|#", "61|70", "51|60", "1|50"),
    // Flat defences and percentage modifiers have different domains.
    roll!("local_energy_shield", "#", "护盾", "91|#", "61|90", "48|60", "#|47"),
    roll!("base_maximum_energy_shield", "#", "护盾", "80|#", "71|79", "62|70", "#|61"),
    roll!("local_base_evasion_rating", "#", "闪避", "262|#", "177|261", "147|176", "#|146"),
    roll!("base_evasion_rating", "#", "闪避", "203|#", "175|202", "142|174", "#|141"),
    roll!("local_base_physical_damage_reduction_rating", "#", "护甲", "278|#", "191|277", "160|190", "#|159"),
    roll!("base_physical_damage_reduction_rating", "#", "护甲", "312|#", "268|311", "226|267", "#|225"),
    roll!("local_armour_and_evasion_+%", "1|#", "甲闪", "101|#", "92|100", "68|91", "1|67"),
    roll!("local_armour_and_energy_shield_+%", "1|#", "甲盾", "101|#", "92|100", "68|91", "1|67"),
    roll!("local_evasion_and_energy_shield_+%", "1|#", "闪盾", "101|#", "92|100", "68|91", "1|67"),
    roll!("physical_damage_reduction_rating_+%", "1|#", "护甲%", "45|#", "39|44", "33|38", "1|32"),
    roll!("evasion_rating_+%", "1|#", "闪避%", "45|#", "39|44", "33|38", "1|32"),
    roll!("maximum_energy_shield_+%", "1|#", "护盾%", "45|#", "39|44", "33|38", "1|32"),
    roll!("energy_shield_recharge_rate_+%", "1|#", "盾充", "24|#", "20|23", "16|19", "1|15"),
    roll!("local_block_chance_+%", "1|#", "格挡", "25|#", "20|24", "15|19", "1|14"),
    roll!("block_chance_+%", "1|#", "格挡", "25|#", "20|24", "15|19", "1|14"),
    roll!("stun_threshold_+", "#", "晕眩阈值", "305|#", "254|304", "207|253", "#|206"),
    roll!("armour_%_applies_to_fire_cold_lightning_damage", "#", "元素甲", "44|#", "38|43", "32|37", "#|31"),
    roll!("base_deflection_rating_%_of_evasion_rating", "#", "偏转", "24|#", "21|23", "18|20", "#|17"),
    roll!("base_additional_physical_damage_reduction_%", "#", "物减", "8|#", "7", "6", "#|5"),
    roll!("base_maximum_fire_damage_resistance_%", "#", "火抗上限", "3|#", "2", "1", "#|0"),
    roll!("base_maximum_cold_damage_resistance_%", "#", "冰抗上限", "3|#", "2", "1", "#|0"),
    roll!("base_maximum_lightning_damage_resistance_%", "#", "电抗上限", "3|#", "2", "1", "#|0"),
    roll!("base_maximum_chaos_damage_resistance_%", "#", "混抗上限", "3|#", "2", "1", "#|0"),
    // Recovery. The four leech stats use divide_by_one_hundred, and flat
    // regeneration uses per_minute_to_per_second. Select on raw values.
    roll!("maximum_life_+%", "1|#", "生命%", "7|#", "5|6", "3|4", "1|2"),
    roll!("maximum_mana_+%", "1|#", "魔力%", "7|#", "5|6", "3|4", "1|2"),
    roll!("mana_regeneration_rate_+%", "1|#", "回魔", "90|#", "60|89", "40|59", "1|39"),
    roll!("base_life_regeneration_rate_per_minute", "#", "秒回", "1746|#", "1086|1745", "786|1085", "#|785"),
    roll!("local_life_leech_from_physical_damage_permyriad", "1|#", "吸血", "900|#", "800|899", "700|799", "1|699"),
    roll!("local_mana_leech_from_physical_damage_permyriad", "1|#", "吸魔", "800|#", "700|799", "600|699", "1|599"),
    roll!("base_life_leech_from_physical_attack_damage_permyriad", "1|#", "吸血", "900|#", "800|899", "700|799", "1|699"),
    roll!("base_mana_leech_from_physical_attack_damage_permyriad", "1|#", "吸魔", "800|#", "700|799", "600|699", "1|599"),
    roll!("base_life_gained_on_enemy_death", "1|#", "击败回血", "69|#", "41|68", "29|40", "1|28"),
    roll!("base_mana_gained_on_enemy_death", "1|#", "击败回魔", "36|#", "21|35", "15|20", "1|14"),
    roll!("local_life_gain_per_target", "1|#", "击回", "5|#", "4", "3", "1|2"),
    roll!("base_life_gain_per_target", "1|#", "击回", "5|#", "4", "3", "1|2"),
    roll!("damage_taken_goes_to_life_over_4_seconds_%", "1|#", "生命吸纳", "22|#", "19|21", "16|18", "1|15"),
    roll!("damage_taken_goes_to_mana_%", "1|#", "魔力吸纳", "22|#", "19|21", "16|18", "1|15"),
    // Sceptres and minion builds.
    roll!("minion_maximum_life_+%", "1|#", "召唤生命", "46|#", "41|45", "36|40", "1|35"),
    roll!("allies_in_presence_resist_all_elements_%", "#", "友军抗", "17|#", "15|16", "12|14", "#|11"),
    roll!("allies_in_presence_damage_+%", "1|#", "友军伤", "105|#", "90|104", "75|89", "1|74"),
    roll!("allies_in_presence_attack_speed_+%", "1|#", "友军攻速", "14|#", "11|13", "8|10", "1|7"),
    roll!("allies_in_presence_cast_speed_+%", "1|#", "友军施法", "17|#", "13|16", "9|12", "1|8"),
    roll!("allies_in_presence_critical_strike_chance_+%", "1|#", "友军暴击", "35|#", "30|34", "25|29", "1|24"),
    roll!("allies_in_presence_critical_strike_multiplier_+", "1|#", "友军暴伤", "35|#", "30|34", "25|29", "1|24"),
];

pub(super) fn additional_gear_bands(stat_id: &str) -> Option<(&'static str, Vec<Band>)> {
    let (_, selector, bands) = RULES.iter().find(|(id, _, _)| *id == stat_id)?;
    Some((*selector, bands.to_vec()))
}

#[cfg(test)]
mod tests {
    use super::super::{patch_csd_content, CsdColorMode, CsdPatchConfig};
    use super::*;

    #[test]
    fn bands_partition_each_original_selector_exactly_once() {
        let mut ids = std::collections::HashSet::new();
        for &(id, selector, bands) in RULES {
            assert!(ids.insert(id), "duplicate stat {id}");
            let mut previous = i64::from(i32::MAX) + 1;
            for (range, _, badge) in bands {
                let (lo, hi) = range.split_once('|').unwrap_or((range, range));
                let lo = if lo == "#" { i32::MIN } else { lo.parse().unwrap() };
                let hi = if hi == "#" { i32::MAX } else { hi.parse().unwrap() };
                assert!(lo <= hi && i64::from(hi) + 1 == previous, "{id}: {range}");
                assert!(!badge.contains('T'));
                previous = i64::from(lo);
            }
            let first = match selector {
                "#" => i64::from(i32::MIN),
                "1|#" => 1,
                _ => panic!("unexpected selector for {id}: {selector}"),
            };
            assert_eq!(previous, first, "{id}");
        }
    }

    #[test]
    fn single_roll_bands_respect_locale_scaling_and_reapplication() {
        use super::super::GearColorScheme;
        let input = concat!(
            "description\n 1 local_energy_shield\n 1\n # \"{0:+d} Energy Shield\"\n",
            " lang \"Simplified Chinese\"\n 1\n # \"{0:+d} [EnergyShield|能量护盾]上限\"\n",
            "description\n 1 local_life_leech_from_physical_damage_permyriad\n",
            " lang \"Simplified Chinese\"\n 1\n 1|# \"[Physical|物理]伤害的 {0}% 转化为生命[LifeLeech|偷取]\" divide_by_one_hundred 1\n",
            "description\n 1 wand_mod_all_spell_damage_+%_final\n",
            " lang \"Traditional Chinese\"\n 2\n 1|# \"[Spell|法術]傷害總增 {0}%\"\n #|-1 \"法術傷害總降 {0}%\" negate 1\n",
            "description\n 2 local_minimum_added_fire_damage local_maximum_added_fire_damage\n",
            " lang \"Simplified Chinese\"\n 1\n # # \"附加 {0} - {1} [Fire|火焰]伤害\"\n",
        );
        // 1) Tier mode: highlights T1/T2/T3 bands cleanly, leaves low rolls unwrapped!
        let mut cfg = CsdPatchConfig {
            enable_gear_t1_t3: true,
            gear_color_scheme: GearColorScheme::Tier,
            enable_negative_red_alerts: false,
            ..Default::default()
        };
        for mode in [CsdColorMode::ValueOnly, CsdColorMode::LineOnly, CsdColorMode::ColorAndTag] {
            cfg.mode = mode;
            let patch = |raw: &[u8]| patch_csd_content("stat_descriptions.csd", raw, &cfg);
            let (out, n) = patch(input.as_bytes());
            assert_eq!(n, 9);
            let text = std::str::from_utf8(&out).unwrap();
            assert!(text.contains(" 1\n # \"{0:+d} Energy Shield\""));
            assert!(text.contains(" 4\n 91|# \"<nemesismod>"));
            if mode == CsdColorMode::LineOnly {
                assert!(text.contains("<nemesismod>{{{0:+d} [EnergyShield|能量护盾]上限}}"));
            } else {
                assert!(text.contains("<nemesismod>{{{0:+d}}} [EnergyShield|能量护盾]上限"));
            }
            assert!(text.contains(" #|47 \"{0:+d} [EnergyShield|能量护盾]上限\""));
            assert!(text.contains(" 4\n 900|# \""));
            assert_eq!(text.matches(" divide_by_one_hundred 1").count(), 4);
            assert!(text.contains(" 5\n 52|# \""));
            assert!(text.contains(" #|-1 \"法術傷害總降 {0}%\" negate 1"));
            assert_eq!(text.contains("[顶护盾]"), mode == CsdColorMode::ColorAndTag);
            assert_eq!(patch(&out), (out, 0));
        }

        // 2) Category mode: colors every stat (including flat fire pair) by category, no tier splitting!
        cfg.gear_color_scheme = GearColorScheme::Category;
        for mode in [CsdColorMode::ValueOnly, CsdColorMode::LineOnly, CsdColorMode::ColorAndTag] {
            cfg.mode = mode;
            let patch = |raw: &[u8]| patch_csd_content("stat_descriptions.csd", raw, &cfg);
            let (out, n) = patch(input.as_bytes());
            assert_eq!(n, 4);
            let text = std::str::from_utf8(&out).unwrap();
            assert!(!text.contains("[顶护盾]") && !text.contains("<nemesismod>"));
            if mode == CsdColorMode::LineOnly {
                assert!(text.contains(" 1|# \"<rgb(150,211,255)>{{{0:+d} [EnergyShield|能量护盾]上限}}\""));
                assert!(text.contains(" # # \"<rgb(255,138,98)>{{附加 {0} - {1} [Fire|火焰]伤害}}\""));
            } else {
                assert!(text.contains(" 1|# \"<rgb(150,211,255)>{{{0:+d}}} [EnergyShield|能量护盾]上限\""));
                assert!(text.contains(" # # \"附加 <rgb(255,138,98)>{{{0}}} - <rgb(255,138,98)>{{{1}}} [Fire|火焰]伤害\""));
            }
            assert!(text.contains(" #|0 \"{0:+d} [EnergyShield|能量护盾]上限\""));
            assert_eq!(patch(&out), (out, 0));
        }
    }
}
