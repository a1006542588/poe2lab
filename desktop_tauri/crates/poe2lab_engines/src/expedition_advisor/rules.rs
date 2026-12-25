// CSD stat ID → advisor effect ID → risk/reward class → in-game label.
// The two *_currency_drop_quantity_* stats actually describe artifacts.
pub(super) const STATS: &[(&str, &str, &str, &str)] = &[
    ("physical_immunity", "immune_physical", "build", "⚠免疫物理·"),
    ("base_fire_immunity", "immune_fire", "build", "⚠免疫火焰·"),
    ("base_cold_immunity", "immune_cold", "build", "⚠免疫冰冷·"),
    ("base_lightning_immunity", "immune_lightning", "build", "⚠免疫闪电·"),
    ("chaos_immunity", "immune_chaos", "build", "⚠免疫混沌·"),
    ("never_take_critical_strike", "immune_crit", "build", "⚠免疫暴击·"),
    ("immune_to_curses", "immune_curse", "build", "⚠免疫诅咒·"),
    ("hexproof", "immune_curse", "build", "⚠无咒·"),
    ("base_cannot_have_life_leeched_from", "no_leech", "build", "⚠禁偷血·"),
    ("base_cannot_have_mana_leeched_from", "no_mana_leech", "build", "⚠禁偷蓝·"),
    ("monster_grants_no_flask_charges", "no_flask", "build", "⚠禁药剂充能·"),
    ("global_always_hit", "cannot_evade", "build", "⚠禁闪避·"),
    ("kill_enemy_on_hit_if_under_20%_life", "cull_20", "lethal", "☠20%斩杀·"),
    ("always_crit", "always_crit", "lethal", "☠怪必暴·"),
    ("apply_deathgeas_on_hit", "death_geas", "lethal", "☠致命一指·"),
    ("apply_petrification_for_X_seconds_on_hit", "petrify", "lethal", "☠石化警告·"),
    ("remove_%_of_current_energy_shield_on_hit", "drain_es", "lethal", "☠扣护盾·"),
    ("remove_%_of_current_mana_on_hit", "drain_mana", "caution", "⚠扣魔力·"),
    ("enemy_phys_reduction_%_penalty_vs_hit", "overwhelm_pdr", "caution", "⚠物理压制·"),
    ("armour_break_physical_damage_%_dealt_as_armour_break", "break_armour", "caution", "⚠破甲·"),
    ("apply_X_random_curses_on_hit", "random_curse", "caution", "⚠随机诅咒·"),
    ("monster_base_block_%", "block_100", "caution", "⚠格挡·"),
    ("guardian_gain_life_regeneration_per_minute_%_for_1_second_every_10_seconds", "missing_life_regen", "caution", "⚠再生·"),
    ("base_reduce_enemy_cold_resistance_%", "penetrate", "caution", "⚠冰穿·"),
    ("base_reduce_enemy_fire_resistance_%", "penetrate", "caution", "⚠火穿·"),
    ("base_reduce_enemy_lightning_resistance_%", "penetrate", "caution", "⚠电穿·"),
    ("reduce_enemy_chaos_resistance_%", "penetrate", "caution", "⚠混沌穿透·"),
    ("expedition_monsters_logbook_chance_+%", "logbook_drop", "premium", "★怪日志·"),
    ("expedition_chest_logbook_chance_%", "chest_logbook", "premium", "★箱日志·"),
    ("expedition_elite_%_to_drop_currency", "currency_drop", "premium", "★怪通货·"),
    ("expedition_chest_%_to_drop_currency", "chest_currency", "premium", "★箱通货·"),
    ("expedition_twinned_elites", "runic_double", "profit", "★双倍怪·"),
    ("expedition_monsters_currency_drop_quantity_+%", "artifact_quantity", "profit", "★怪神器·"),
    ("expedition_chest_currency_drop_quantity_+%", "chest_artifact", "profit", "★箱神器·"),
    ("from_league_item_quantity_+%_permyriad", "item_quantity", "profit", "★怪数量·"),
    ("from_league_item_rarity_+%_permyriad", "item_rarity", "profit", "★怪稀有·"),
    ("chest_item_quantity_+%", "chest_quantity", "profit", "★箱数量·"),
    ("chest_item_rarity_+%_final_from_mod", "chest_rarity", "profit", "★箱稀有·"),
    ("map_pack_size_+%", "pack_size", "profit", "★怪群·"),
    ("map_number_of_rare_packs_+%", "rare_monsters", "profit", "★稀有怪·"),
    ("map_number_of_magic_packs_+%", "magic_monsters", "profit", "★魔法怪·"),
    ("monster_slain_experience_+%", "monster_xp", "profit", "★怪经验·"),
];

pub fn remnant_stat_badge(stat_id: &str) -> Option<(&'static str, &'static str)> {
    if super::special_remnant_label(stat_id).is_some() {
        return Some(("premium", "★特殊·"));
    }
    STATS.iter().find(|row| row.0.eq_ignore_ascii_case(stat_id)).map(|row| (row.2, row.3))
}

/// The translated client names differ from shorthand role labels in the picker.
pub(super) const RUNES: &[(&str, &str, &str)] = &[
    ("adaptive", "自适应", "適應"), ("arcane", "奥术", "祕法"),
    ("bloodletting", "放血", "放血"), ("bond", "联结", "羈絆"),
    ("celestial", "天界", "星界"), ("cold", "冰霜", "冰冷"),
    ("cyclonic", "旋风", "旋風"), ("death", "死亡", "死亡"),
    ("earth", "大地", "大地"), ("electrocuting", "电击", "電刑"),
    ("fire", "火焰", "火焰"), ("gasp", "火山", "火山"),
    ("life", "生命", "生命"), ("lightning", "闪电", "閃電"),
    ("momentum", "动量", "動能"), ("moon", "月亮", "月亮"),
    ("oath", "誓言", "效忠"), ("opulent", "丰饶", "奢華"),
    ("power", "力量", "力量"), ("prismatic", "棱光", "稜彩"),
    ("protective", "守护", "守護"), ("enrage", "怒火", "憤怒"),
    ("rebirth", "重生", "重生"), ("sky", "天空", "天空"),
    ("soul", "灵魂", "靈魂"), ("stone", "磐石", "岩石"),
    ("tempest", "风暴", "風暴"), ("tidal", "潮汐", "浪潮"),
    ("time", "时间", "時間"), ("toxic", "毒素", "劇毒"),
    ("vision", "幻像", "視界"), ("ward", "结界", "保護"),
    ("wisdom", "智慧", "智慧"),
];
