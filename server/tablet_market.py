"""PoE2 1.0 全 8 大先驱碑牌（石板）与 9 块传奇碑牌的分牌种词缀实盘定价引擎。

设计原则：
1. 整牌底价（`PrecursorTablets`）与 9 块传奇碑牌（`UniqueTablets`）实时提取自 `load_poe_ninja_cache()`，
   国服模式叠加 `load_cn_market_cache()` 实盘汇率与已有国服覆盖项。
2. 针对全部 8 大碑牌（`Breach`, `Expedition`, `Delirium`, `Ritual`, `Irradiated`, `Overseer`, `Abyss`, `Temple`）
   构建分牌种词缀定价矩阵（覆盖 220+ `(tablet_kind, stat_id)` 精确条目）：
   - 共享核心词缀（如怪物效用 `map_monster_potency_+%`、物品数量 `map_item_drop_quantity_+%`、
     怪物稀有度 `map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%`、
     物品稀有度 `map_item_drop_rarity_+%`、怪物群规模 `map_pack_size_+%`、经验 `map_experience_gain_+%` 等）
     按各碑牌实盘底价与机制协同系数独立标价，杜绝「所有石板共用同一标价」失真。
   - 机制专属词缀严格绑定对应碑牌（裂隙/仪式/惊悸/先祖/深渊/霸主/神庙/辐照），动态随 `d2e` / `d2c` 汇率换算。
3. 无缝支持自动合并 `output/wiki/tablet_affix_market.json` 实盘 Trade2 采样中位价，
   后续离线/定时爬虫落盘即刻生效，零代码改动。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from engine.agent import ROOT, ModDatabase
from server.poe_ninja import load_cn_market_cache, load_poe_ninja_cache

TABLET_AFFIX_MARKET_PATH = ROOT / "output" / "wiki" / "tablet_affix_market.json"

TABLET_KINDS: tuple[str, ...] = (
    "Breach",
    "Expedition",
    "Delirium",
    "Ritual",
    "Irradiated",
    "Overseer",
    "Abyss",
    "Temple",
)

_TABLET_KIND_LOWER_MAP: dict[str, str] = {k.lower(): k for k in TABLET_KINDS}

# 8 大先驱碑牌元数据与离线兜底底价（单位：Divine，实时优先取 poe.ninja PrecursorTablets / CN cache）
TABLET_BASE_SPECS: dict[str, dict[str, Any]] = {
    "Breach": {
        "name_en": "Breach Tablet",
        "name_cn": "裂隙石板",
        "aliases": ("Breach Precursor Tablet", "裂隙碑牌", "裂隙石板"),
        "default_div": 0.20,
        "uses": 10,
        "base_pass_through": 0.92,
    },
    "Expedition": {
        "name_en": "Expedition Tablet",
        "name_cn": "先祖秘藏石板",
        "aliases": ("Expedition Precursor Tablet", "探险碑牌", "先祖秘藏石板"),
        "default_div": 0.05,
        "uses": 10,
        "base_pass_through": 0.85,
    },
    "Delirium": {
        "name_en": "Delirium Tablet",
        "name_cn": "惊悸迷雾石板",
        "aliases": ("Delirium Precursor Tablet", "迷雾碑牌", "惊悸迷雾石板"),
        "default_div": 0.70,
        "uses": 10,
        "base_pass_through": 0.95,
    },
    "Ritual": {
        "name_en": "Ritual Tablet",
        "name_cn": "驱灵仪式石板",
        "aliases": ("Ritual Precursor Tablet", "祭祀碑牌", "驱灵仪式石板"),
        "default_div": 0.31,
        "uses": 10,
        "base_pass_through": 0.92,
    },
    "Irradiated": {
        "name_en": "Irradiated Tablet",
        "name_cn": "能量辐照石板",
        "aliases": ("Irradiated Precursor Tablet", "Precursor Tablet", "辐照碑牌", "能量辐照石板"),
        "default_div": 0.25,
        "uses": 10,
        "base_pass_through": 0.94,
    },
    "Overseer": {
        "name_en": "Overseer Tablet",
        "name_cn": "霸主石板",
        "aliases": ("Overseer Precursor Tablet", "霸主碑牌", "霸主石板"),
        "default_div": 0.05,
        "uses": 10,
        "base_pass_through": 0.85,
    },
    "Abyss": {
        "name_en": "Abyss Tablet",
        "name_cn": "深渊石板",
        "aliases": ("Abyss Precursor Tablet", "深渊碑牌", "深渊石板"),
        "default_div": 0.35,
        "uses": 10,
        "base_pass_through": 0.94,
    },
    "Temple": {
        "name_en": "Temple Tablet",
        "name_cn": "神庙石板",
        "aliases": ("Temple Precursor Tablet", "神庙碑牌", "神庙石板"),
        "default_div": 0.05,
        "uses": 10,
        "base_pass_through": 0.85,
    },
}

# PoE2 1.0 全 9 块传奇先驱碑牌元数据与离线兜底参考价（实时优先取 poe.ninja UniqueTablets）
UNIQUE_TABLET_SPECS: tuple[dict[str, Any], ...] = (
    {"name_en": "The Grand Project", "name_cn": "宏伟计划", "base_kind": "Irradiated", "uses": 1, "default_div": 6.0},
    {"name_en": "Visions of Paradise", "name_cn": "乐园幻象", "base_kind": "Irradiated", "uses": 1, "default_div": 2.0},
    {"name_en": "Unforeseen Consequences", "name_cn": "无常因果", "base_kind": "Abyss", "uses": 1, "default_div": 1.3},
    {"name_en": "Freedom of Faith", "name_cn": "信念的自由", "base_kind": "Ritual", "uses": 5, "default_div": 0.20},
    {"name_en": "Clear Skies", "name_cn": "万里晴空", "base_kind": "Delirium", "uses": 5, "default_div": 0.05},
    {"name_en": "Wraeclast Besieged", "name_cn": "围困瓦尔克拉斯", "base_kind": "Breach", "uses": 5, "default_div": 0.02},
    {"name_en": "Cruel Hegemony", "name_cn": "残酷霸权", "base_kind": "Overseer", "uses": 5, "default_div": 0.02},
    {"name_en": "Season of the Hunt", "name_cn": "狩猎时节", "base_kind": "Overseer", "uses": 5, "default_div": 0.02},
    {"name_en": "Mastered Domain", "name_cn": "疆域主宰", "base_kind": "Irradiated", "uses": 1, "default_div": 0.02},
)

# 18 条全牌种共享词缀基准定义：
# (stat_id, label_cn, label_en, tier, magic_prem_div, rare_prem_div, max_roll_threshold)
_SHARED_TABLET_STATS: tuple[tuple[str, str, str, str, float, float, int | None], ...] = (
    ("map_item_drop_quantity_+%", "物品数量", "Quantity of Items found", "T0", 0.68, 2.35, 7),
    ("map_monster_potency_+%", "怪物效用", "Monster Effectiveness", "T0", 0.48, 1.68, 14),
    ("map_number_of_rare_packs_+%", "稀有怪物数量", "Number of Rare Monsters", "T0", 0.50, 1.75, 32),
    ("map_rare_monster_additional_modifier_chance_%_with_rollover", "稀有怪额外词缀", "Rare Monsters Additional Modifier", "T1", 0.24, 0.82, None),
    ("map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%", "怪物稀有度", "Monster Rarity", "T1", 0.22, 0.76, None),
    ("map_pack_size_+%", "怪物群规模", "Pack Size", "T1", 0.21, 0.72, 7),
    ("map_item_drop_rarity_+%", "物品稀有度", "Rarity of Items found", "T1", 0.20, 0.68, 11),
    ("map_number_of_magic_packs_+%", "魔法怪物数量", "Magic Monsters", "T2", 0.09, 0.30, None),
    ("map_experience_gain_+%", "经验值获取", "Experience Gain", "T2", 0.10, 0.34, None),
    ("map_extra_gold_piles_chance_%", "金币掉落", "Gold Found", "T2", 0.07, 0.24, None),
    ("map_map_item_drop_chance_+%", "引路石掉率", "Waystone Drop Quantity", "T2", 0.09, 0.30, None),
    ("map_extra_monoliths", "额外精华", "Additional Essence", "T2", 0.10, 0.32, None),
    ("map_num_extra_strongboxes", "额外保险箱", "Additional Strongbox", "T2", 0.11, 0.36, None),
    ("map_num_extra_shrines", "额外神龛", "Additional Shrine", "T2", 0.08, 0.26, None),
    ("map_spawn_extra_exiles", "额外盗贼流放者", "Additional Rogue Exile", "T2", 0.09, 0.30, None),
    ("map_spawn_extra_torment_spirits", "额外阿兹莫里之灵", "Additional Azmeri Spirit", "T2", 0.10, 0.32, None),
    ("map_number_of_additional_mods", "额外随机图词", "Additional Random Modifier", "T2", 0.10, 0.34, None),
    ("map_extra_content_weighting", "额外机制权重", "Extra Content Weighting", "T2", 0.09, 0.29, None),
)

# 各牌种对共享词缀的总体需求基准系数（反映 1.0 真实 Trade2 牌种溢价梯度）
_TABLET_SHARED_BASE_MULT: dict[str, float] = {
    "Delirium": 1.38,
    "Irradiated": 1.32,
    "Abyss": 1.24,
    "Breach": 1.16,
    "Ritual": 0.92,
    "Overseer": 0.72,
    "Expedition": 0.66,
    "Temple": 0.62,
}

# 特定 (tablet_kind, stat_id) 精准机制协同修正系数（确保同一共享词缀在 8 种石板上呈现真实市场差异）
_SHARED_STAT_SYNERGY_OVERRIDES: dict[tuple[str, str], float] = {
    # 怪物效用：迷雾/辐照/深渊/裂隙打宝流刚需，仪式偏预兆重骰，霸主/探险/神庙折价明显
    ("Delirium", "map_monster_potency_+%"): 1.52,
    ("Irradiated", "map_monster_potency_+%"): 1.40,
    ("Abyss", "map_monster_potency_+%"): 1.28,
    ("Breach", "map_monster_potency_+%"): 1.18,
    ("Ritual", "map_monster_potency_+%"): 0.84,
    ("Overseer", "map_monster_potency_+%"): 0.68,
    ("Expedition", "map_monster_potency_+%"): 0.60,
    ("Temple", "map_monster_potency_+%"): 0.54,
    # 物品数量：全牌第一神词，但迷雾/深渊/裂隙/辐照溢价显著高于低底价牌
    ("Delirium", "map_item_drop_quantity_+%"): 1.55,
    ("Abyss", "map_item_drop_quantity_+%"): 1.42,
    ("Irradiated", "map_item_drop_quantity_+%"): 1.38,
    ("Breach", "map_item_drop_quantity_+%"): 1.32,
    ("Ritual", "map_item_drop_quantity_+%"): 1.08,
    ("Overseer", "map_item_drop_quantity_+%"): 0.90,
    ("Expedition", "map_item_drop_quantity_+%"): 0.82,
    ("Temple", "map_item_drop_quantity_+%"): 0.74,
    # 怪物稀有度 & 物品稀有度：辐照/裂隙/迷雾/深渊打宝高需求，仪式相对偏低
    ("Irradiated", "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%"): 1.42,
    ("Delirium", "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%"): 1.36,
    ("Breach", "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%"): 1.26,
    ("Abyss", "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%"): 1.22,
    ("Ritual", "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%"): 0.88,
    ("Irradiated", "map_item_drop_rarity_+%"): 1.44,
    ("Delirium", "map_item_drop_rarity_+%"): 1.34,
    ("Breach", "map_item_drop_rarity_+%"): 1.22,
    ("Ritual", "map_item_drop_rarity_+%"): 0.82,
    ("Overseer", "map_item_drop_rarity_+%"): 0.78,
    # 怪物群规模：仪式怪越多贡品越多，裂隙/迷雾/辐照同样强协同
    ("Delirium", "map_pack_size_+%"): 1.45,
    ("Breach", "map_pack_size_+%"): 1.35,
    ("Ritual", "map_pack_size_+%"): 1.24,
    ("Irradiated", "map_pack_size_+%"): 1.28,
    ("Abyss", "map_pack_size_+%"): 1.18,
    # 稀有怪物数量：猎首裂隙/深渊/辐照极强
    ("Breach", "map_number_of_rare_packs_+%"): 1.42,
    ("Abyss", "map_number_of_rare_packs_+%"): 1.36,
    ("Delirium", "map_number_of_rare_packs_+%"): 1.38,
    ("Irradiated", "map_number_of_rare_packs_+%"): 1.30,
    ("Ritual", "map_number_of_rare_packs_+%"): 0.96,
    # 经验值：辐照(+1等级)与裂隙/迷雾冲级主力，仪式/神庙偏低
    ("Irradiated", "map_experience_gain_+%"): 1.48,
    ("Breach", "map_experience_gain_+%"): 1.34,
    ("Delirium", "map_experience_gain_+%"): 1.26,
    ("Abyss", "map_experience_gain_+%"): 1.10,
    ("Ritual", "map_experience_gain_+%"): 0.72,
    ("Temple", "map_experience_gain_+%"): 0.58,
    # 额外机制权重：百搭辐照/霸主吃香
    ("Irradiated", "map_extra_content_weighting"): 1.40,
    ("Overseer", "map_extra_content_weighting"): 1.12,
    ("Ritual", "map_extra_content_weighting"): 0.78,
}

# 各碑牌机制专属词缀池（全部源自 PoE2 1.0 tablet_stat_descriptions.csd）：
# tablet_kind -> tuple[(stat_id, label_cn, label_en, tier, magic_prem_div, rare_prem_div, max_roll_threshold)]
_EXCLUSIVE_TABLET_STATS: dict[str, tuple[tuple[str, str, str, str, float, float, int | None], ...]] = {
    "Breach": (
        ("map_breach_wombgift_quantity_+%", "孕育赠礼数量", "Quantity of Wombgifts", "T0", 0.62, 2.05, 50),
        ("map_breach_%_chance_for_3_additional_breach", "3 额外裂隙几率", "Chance for 3 Additional Breaches", "T0", 0.72, 2.35, None),
        ("map_breach_%_chance_for_1_additional_breach", "额外裂隙几率", "Chance for Additional Breach", "T0", 0.46, 1.42, None),
        ("map_chance_for_breaches_to_contain_boss_+%", "裂隙王出现几率", "Chance for Breaches to contain Vruun", "T0", 0.48, 1.50, None),
        ("map_breach_wombgift_additional_item_level_chance_%", "孕育赠礼高一级", "Wombgifts Drop One Level Higher", "T0", 0.44, 1.45, None),
        ("map_breach_monster_quantity_+%", "裂隙怪群规模", "Breach Pack Size", "T1", 0.24, 0.78, None),
        ("map_breach_rare_monster_potency_+%", "稀有裂隙怪效用", "Rare Breach Monster Effectiveness", "T1", 0.22, 0.72, None),
        ("map_breach_hiveblood_quantity_+%", "虫巢之血数量", "Quantity of Hiveblood", "T1", 0.20, 0.66, None),
        ("map_unstable_breach_enrage_x_additional_rare_monsters", "稳定裂隙额外稀有怪", "Unstable Breach Additional Rare Monster", "T1", 0.21, 0.68, None),
        ("map_breach_monster_splinter_quantity_+%", "裂隙碎片数量", "Quantity of Breach Splinters", "T1", 0.20, 0.65, None),
        ("map_breach_X_additional_rare_monsters", "裂隙额外稀有怪", "Breaches Spawn Additional Rare Monster", "T2", 0.11, 0.34, None),
        ("map_breach_hives_additional_waves_+", "裂隙巢穴额外波次", "Breach Hive Additional Wave", "T2", 0.12, 0.38, None),
        ("map_breaches_num_additional_chests_to_spawn", "额外紧握之手", "Additional Clasped Hands", "T2", 0.09, 0.28, None),
        ("map_breach_number_of_magic_packs_+%", "裂隙魔法怪数量", "Breaches Spawn Magic Monsters", "T2", 0.08, 0.25, None),
    ),
    "Ritual": (
        ("map_ritual_omen_chance_+%", "预兆出现几率", "Ritual Favours Chance to be Omens", "T0", 0.96, 3.25, 60),
        ("map_ritual_additional_reward_rerolls", "额外重骰恩典次数", "Ritual Additional Reroll", "T0", 0.80, 2.45, None),
        ("map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_cost_no_tribute", "免费重骰几率", "Rerolled Favours Cost No Tribute", "T0", 0.58, 1.85, None),
        ("map_ritual_rewards_reroll_cost_+%_final", "重骰贡品减费", "Reduced Reroll Tribute Cost", "T0", 0.55, 1.72, None),
        ("map_ritual_offered_rewards_amount_+%", "祭坛恩典数量", "Increased Number of Favours", "T1", 0.25, 0.78, None),
        ("map_ritual_defer_reward_tribute_cost_+%", "延后贡品减费", "Reduced Deferral Tribute Cost", "T1", 0.24, 0.74, None),
        ("map_ritual_rare_monsters_+%", "仪式稀有怪几率", "Revived Monsters Chance to be Rare", "T1", 0.20, 0.64, None),
        ("map_ritual_tribute_+%", "献祭贡品数量", "Increased Tribute Granted", "T1", 0.18, 0.58, None),
        ("map_ritual_deferred_rewards_are_offered_again_+%_sooner", "延后重现加速", "Deferred Favours Reappear Sooner", "T2", 0.11, 0.35, None),
        ("map_ritual_magic_monsters_+%", "仪式魔法怪几率", "Revived Monsters Chance to be Magic", "T2", 0.09, 0.28, None),
    ),
    "Delirium": (
        ("map_delirium_splinter_stack_size_+%", "拟像裂片堆叠", "Simulacrum Splinter Stack Size", "T0", 0.58, 1.85, None),
        ("map_delirium_special_event_all_chance_+%", "破溃之镜碎片", "Delirium Fog Mirror Shards", "T0", 0.54, 1.72, None),
        ("map_delirium_doodads_+%_final", "破溃之镜数量", "Delirium Fog Fracturing Mirrors", "T1", 0.28, 0.88, None),
        ("map_affliction_encounter_boss_chance_+%", "迷雾传奇首领", "Delirium Unique Boss Chance", "T1", 0.26, 0.82, None),
        ("map_delirium_additional_reward_type_chance_%", "迷雾额外奖励类型", "Delirium Additional Reward Type", "T1", 0.26, 0.84, None),
        ("map_affliction_pack_size_+%", "惊悸怪群规模", "Delirium Monster Pack Size", "T1", 0.24, 0.76, None),
        ("map_affliction_encounter_monster_depth_+%", "惊悸亢奋度", "Increased Deliriousness", "T1", 0.22, 0.70, None),
        ("map_killing_rare_monsters_pauses_delirium_mirror_timer_for_x_seconds", "杀稀有怪停雾", "Slaying Rares Pauses Mirror Timer", "T2", 0.13, 0.42, None),
        ("map_affliction_secondary_wave_acceleration_+%", "迷雾消散减慢", "Delirium Fog Dissipates Slower", "T2", 0.13, 0.40, None),
        ("map_affliction_reward_progress_on_kill_+%", "惊悸奖励进度", "Delirium Reward Progress on Kill", "T2", 0.12, 0.38, None),
        ("map_affliction_secondary_wave_delay_seconds_+", "迷雾额外持续秒数", "Delirium Fog Lasts Longer", "T2", 0.11, 0.36, None),
    ),
    "Expedition": (
        ("expedition_monsters_logbook_chance_+%", "探险日志掉率", "Expedition Logbook Quantity", "T0", 0.62, 1.92, 22),
        ("map_expedition_twinned_elites_surpassing_chance_%", "符文怪溢出复制", "Surpassing Chance to Duplicate Runic Monsters", "T0", 0.56, 1.75, None),
        ("map_expedition_twinned_elites", "符文怪双倍复制", "Runic Monsters are Duplicated", "T0", 0.54, 1.68, None),
        ("map_expedition_elite_marker_count_+%", "符文怪标记数量", "Runic Monster Markers", "T1", 0.22, 0.70, None),
        ("map_expedition_remnants_surpassing_chance_%", "额外维金残片", "Additional Verisium Remnant", "T1", 0.22, 0.72, None),
        ("map_expedition_remnants_pass_2_runic_modifiers_chance_%", "残片额外符文词缀", "Verisium Remnant Additional Runic Mod", "T1", 0.20, 0.66, None),
        ("map_expedition_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%", "先祖怪物稀有度", "Expedition Monster Rarity", "T1", 0.19, 0.62, None),
        ("map_expedition_num_vaal_relics_+", "瓦尔遗物数量", "Expedition Vaal Relic", "T1", 0.20, 0.65, None),
        ("map_expedition_rare_monsters_+%", "稀有先祖怪物", "Rare Expedition Monsters", "T1", 0.19, 0.60, None),
        ("map_expedition_num_frozen_bosses_+", "冰封首领", "Additional Boss Encased in Ice", "T1", 0.18, 0.58, None),
        ("map_expedition_artifact_quantity_+%", "先祖神器数量", "Expedition Artifact Quantity", "T1", 0.15, 0.48, None),
        ("map_expedition_relic_mod_effect_+%", "残骸效果提高", "Effect of Expedition Remnants", "T2", 0.11, 0.34, None),
        ("map_expedition_num_buried_strongboxes_+", "埋藏保险箱", "Buried Strongbox in Expedition", "T2", 0.10, 0.32, None),
        ("map_expedition_num_sentinels_+", "维金哨兵", "Additional Verisium Sentry", "T2", 0.10, 0.32, None),
        ("map_expedition_explosion_radius_+%", "炸药爆炸范围", "Expedition Explosive Radius", "T2", 0.08, 0.24, None),
    ),
    "Abyss": (
        ("map_chance_for_4_additional_abysses_%", "4 额外深渊几率", "Chance for 4 Additional Abysses", "T0", 0.68, 2.15, None),
        ("map_abyss_ticket_chance_+%", "渎灵通货掉率", "Desecrated Currency Chance", "T0", 0.60, 1.92, None),
        ("map_abyss_no_reward_chance_+%", "深渊巨坑双倍奖励", "Abyss Pits Twice as Likely to Have Rewards", "T0", 0.62, 1.95, None),
        ("map_abyss_overrun_extra_pits", "额外深渊巨坑", "Additional Abyss Pit", "T0", 0.46, 1.45, None),
        ("map_num_extra_abysses", "额外深渊数量", "Additional Abyss", "T0", 0.46, 1.45, None),
        ("map_abyss_depths_chance_+%", "绝望深渊几率", "Chance to Lead to Abyssal Depths", "T1", 0.26, 0.84, None),
        ("map_abyss_num_additional_rare_monsters", "深渊额外稀有怪", "Abyss Additional Rare Monsters", "T1", 0.24, 0.76, None),
        ("map_abyss_monster_spawn_amount_+%", "深渊产怪数量", "Abyss Monster Spawn Amount", "T1", 0.22, 0.72, None),
        ("map_abyss_monster_potency_+%_per_chasm_closed", "闭坑深渊怪效用", "Abyssal Monster Effectiveness per Closed Pit", "T1", 0.22, 0.72, None),
        ("map_abyss_monster_abyssal_modifier_chance_+%", "深渊词缀几率", "Abyssal Modifier Chance", "T1", 0.20, 0.64, None),
        ("map_abyss_monster_lichborn_modifier_chance_+%", "巫妖血脉词缀几率", "Lichborn Modifier Chance", "T2", 0.12, 0.38, None),
    ),
    "Overseer": (
        ("map_boss_dropped_item_quantity_+%", "首领物品数量", "Map Boss Item Quantity", "T0", 0.64, 2.02, 18),
        ("map_boss_item_rarity_+%", "首领物品稀有度", "Map Boss Item Rarity", "T1", 0.22, 0.70, None),
        ("map_map_boss_bonus_map_drop_chance_+%", "首领掉落引路石", "Map Boss Waystone Quantity", "T2", 0.11, 0.34, None),
        ("map_boss_experience_+%_final", "首领经验值", "Map Boss Experience", "T2", 0.08, 0.26, None),
        ("maps_with_powerful_bosses_additional_strongbox_+", "首领图额外保险箱", "Powerful Boss Map Additional Strongbox", "T2", 0.11, 0.34, None),
        ("maps_with_powerful_bosses_additional_essence_+", "首领图额外精华", "Powerful Boss Map Additional Essence", "T2", 0.10, 0.32, None),
        ("maps_with_powerful_bosses_additional_spirit_+", "首领图额外阿兹莫里", "Powerful Boss Map Additional Azmeri Spirit", "T2", 0.10, 0.32, None),
        ("maps_with_powerful_bosses_additional_shrine_+", "首领图额外神龛", "Powerful Boss Map Additional Shrine", "T2", 0.08, 0.26, None),
    ),
    "Temple": (
        ("map_incursion_token_chance_+%", "瓦尔灯塔额外水晶", "Additional Crystal from Vaal Beacons", "T0", 0.50, 1.56, None),
        ("map_incursion_vaal_beacon_boss_added_to_area_chance_%", "瓦尔灯塔传奇怪", "Vaal Beacon Unique Monster Chance", "T1", 0.20, 0.64, None),
        ("map_incursion_vaal_beacon_pack_size_+%", "瓦尔灯塔怪群规模", "Vaal Beacon Monster Pack Size", "T1", 0.18, 0.58, None),
        ("map_incursion_vaal_beacon_chest_rare_chance_+%", "瓦尔灯塔稀有宝箱", "Vaal Beacon Chests Rare Chance", "T2", 0.10, 0.32, None),
        ("map_incursion_vaal_beacon_extra_packs_+", "瓦尔灯塔额外怪群", "Extra Packs around Vaal Beacons", "T2", 0.10, 0.32, None),
        ("map_incursion_vaal_beacon_extra_packs_chance_%", "灯塔额外怪群几率", "Chance for Extra Packs around Vaal Beacons", "T2", 0.09, 0.28, None),
        ("map_incursion_vaal_beacon_secondary_encounter_chance_+%", "灯塔召唤额外怪", "Vaal Beacons Summon Additional Monsters", "T2", 0.09, 0.28, None),
    ),
    "Irradiated": (
        ("map_addtional_rare_chest_amount", "额外稀有宝箱", "Additional Rare Chest", "T2", 0.12, 0.38, None),
        ("map_strongbox_chance_+%", "保险箱出现几率", "Chance to Contain Strongboxes", "T2", 0.11, 0.35, None),
        ("map_monolith_chance_+%", "精华出现几率", "Chance to Contain Essences", "T2", 0.10, 0.32, None),
        ("map_tormented_spirit_chance_+%", "阿兹莫里出现几率", "Chance to Contain Azmeri Spirits", "T2", 0.10, 0.32, None),
        ("map_rogue_exile_chance_+%", "盗贼流放者几率", "Chance to Contain Rogue Exiles", "T2", 0.09, 0.30, None),
        ("map_shrine_chance_+%", "神龛出现几率", "Chance to Contain Shrines", "T2", 0.08, 0.26, None),
        ("map_num_extra_stone_circles", "额外召唤法阵", "Additional Summoning Circle", "T2", 0.10, 0.32, None),
    ),
}

# 内存缓存：按 realm 缓存最近快照，底层行情或 Trade2 采样文件变动时自动失效
_TABLET_MARKET_CACHE: dict[str, tuple[tuple[Any, ...], dict[str, Any]]] = {}


def invalidate_tablet_market_cache() -> None:
    """主动清空碑牌词缀市价内存缓存（供测试或行情刷新后调用）。"""
    _TABLET_MARKET_CACHE.clear()


def _load_trade2_affix_overrides(
    override_path: Path | None = None,
) -> tuple[tuple[float, int], dict[str, Any]]:
    path = override_path or TABLET_AFFIX_MARKET_PATH
    if not path.is_file():
        return (0.0, 0), {}
    try:
        st = path.stat()
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return (float(st.st_mtime), int(st.st_size)), raw
    except Exception:
        pass
    return (0.0, 0), {}


def _index_market_items(items: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_en: dict[str, dict[str, Any]] = {}
    by_cn: dict[str, dict[str, Any]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        en = str(it.get("name_en") or "").strip().lower()
        cn = str(it.get("name_cn") or "").strip()
        if en and en not in by_en:
            by_en[en] = it
        if cn and cn not in by_cn:
            by_cn[cn] = it
        if isinstance(it.get("aliases"), (list, tuple)):
            for al in it["aliases"]:
                als = str(al or "").strip()
                if als:
                    by_en.setdefault(als.lower(), it)
                    by_cn.setdefault(als, it)
    return by_en, by_cn


def _extract_div_price(rec: dict[str, Any] | None, d2e: float) -> float:
    if not isinstance(rec, dict):
        return 0.0
    div_v = float(rec.get("divine") or 0.0)
    if div_v > 0:
        return div_v
    ex_v = float(rec.get("exalted") or 0.0)
    if ex_v > 0 and d2e > 0:
        return ex_v / d2e
    return 0.0


def build_tablet_market_payload(
    realm: str = "global",
    db: ModDatabase | None = None,
    *,
    override_path: Path | None = None,
) -> dict[str, Any]:
    """构建完整 8 碑牌 + 9 传奇碑牌 + 分牌种词缀实盘定价矩阵。"""
    norm_realm = "cn" if str(realm or "global").strip().lower() in ("cn", "cn_zh", "qq") else "global"
    ninja_snap = load_poe_ninja_cache(db, auto_refresh=False) or {}
    cn_snap = load_cn_market_cache() if norm_realm == "cn" else {}

    ninja_rates = ninja_snap.get("rates") or {}
    intl_d2e = max(20.0, float(ninja_rates.get("divine_to_exalted") or 270.0))
    intl_d2c = max(5.0, float(ninja_rates.get("divine_to_chaos") or 20.0))

    if norm_realm == "cn" and cn_snap.get("available"):
        cn_rates = cn_snap.get("rates") or {}
        d2e = max(20.0, float(cn_rates.get("divine_to_exalted") or intl_d2e))
        d2c = max(5.0, float(cn_rates.get("divine_to_chaos") or intl_d2c))
        league = str(cn_snap.get("league") or "瓦尔克拉斯征服者")
        updated_at = str(cn_snap.get("updated_at_iso") or ninja_snap.get("updated_at_iso") or "")
    else:
        d2e = intl_d2e
        d2c = intl_d2c
        league = str(ninja_snap.get("league") or "Conquerors of Wraeclast")
        updated_at = str(ninja_snap.get("updated_at_iso") or "")
    if not updated_at:
        updated_at = time.strftime("%Y-%m-%d %H:%M:%S")

    ninja_items = [it for it in (ninja_snap.get("items") or []) if isinstance(it, dict)]
    precursor_items = [it for it in ninja_items if str(it.get("api_type") or "") == "PrecursorTablets"]
    unique_tablet_items = [it for it in ninja_items if str(it.get("api_type") or "") == "UniqueTablets"]
    pre_en, pre_cn = _index_market_items(precursor_items or ninja_items)
    uniq_en, uniq_cn = _index_market_items(unique_tablet_items or ninja_items)

    cn_en: dict[str, dict[str, Any]] = {}
    cn_cn: dict[str, dict[str, Any]] = {}
    if norm_realm == "cn" and cn_snap.get("available"):
        cn_en, cn_cn = _index_market_items(cn_snap.get("items") or [])

    # 1) 提取 8 大整牌底价
    base_prices: dict[str, dict[str, Any]] = {}
    for kind in TABLET_KINDS:
        spec = TABLET_BASE_SPECS[kind]
        div_val = 0.0
        src = "calibrated"
        lookup_names = (spec["name_en"], spec["name_cn"], *spec["aliases"])

        if norm_realm == "cn" and (cn_en or cn_cn):
            for nm in lookup_names:
                hit = cn_en.get(nm.lower()) or cn_cn.get(nm)
                dv = _extract_div_price(hit, d2e)
                if dv > 0:
                    div_val = dv
                    src = "cn_live"
                    break

        if div_val <= 0:
            for nm in lookup_names:
                hit = pre_en.get(nm.lower()) or pre_cn.get(nm)
                if hit and str(hit.get("api_type") or "").startswith("Unique"):
                    continue
                dv = _extract_div_price(hit, intl_d2e)
                if dv > 0:
                    div_val = dv
                    src = "poe.ninja" if norm_realm == "global" else "poe.ninja_scaled_cn"
                    break

        if div_val <= 0:
            div_val = float(spec["default_div"])

        base_prices[kind] = {
            "kind": kind,
            "name_en": spec["name_en"],
            "name_cn": spec["name_cn"],
            "uses": int(spec["uses"]),
            "divine": round(div_val, 4),
            "exalted": round(div_val * d2e, 2),
            "chaos": round(div_val * d2c, 2),
            "source": src,
        }

    # 2) 提取 9 块传奇碑牌价格
    unique_tablets: dict[str, dict[str, Any]] = {}
    for uspec in UNIQUE_TABLET_SPECS:
        u_en = uspec["name_en"]
        u_cn = uspec["name_cn"]
        div_val = 0.0
        src = "calibrated"

        if norm_realm == "cn" and (cn_en or cn_cn):
            hit = cn_en.get(u_en.lower()) or cn_cn.get(u_cn)
            dv = _extract_div_price(hit, d2e)
            if dv > 0:
                div_val = dv
                src = "cn_live"

        if div_val <= 0:
            hit = uniq_en.get(u_en.lower()) or uniq_cn.get(u_cn)
            dv = _extract_div_price(hit, intl_d2e)
            if dv > 0:
                div_val = dv
                src = "poe.ninja" if norm_realm == "global" else "poe.ninja_scaled_cn"

        if div_val <= 0:
            div_val = float(uspec["default_div"])

        unique_tablets[u_en] = {
            "name_en": u_en,
            "name_cn": u_cn,
            "base_kind": uspec["base_kind"],
            "uses": int(uspec["uses"]),
            "divine": round(div_val, 4),
            "exalted": round(div_val * d2e, 2),
            "chaos": round(div_val * d2c, 2),
            "source": src,
        }

    # 3) 构建全 8 牌种 × 词缀的动态校准定价矩阵
    affix_prices: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in TABLET_KINDS}
    for kind in TABLET_KINDS:
        base_div = float(base_prices[kind]["divine"])
        pass_through = float(TABLET_BASE_SPECS[kind]["base_pass_through"])
        kind_shared_mult = float(_TABLET_SHARED_BASE_MULT.get(kind, 1.0))

        # 3a) 共享词缀（每张碑牌独立算价，体现真实底价 + 机制协同差价）
        for stat_id, label_cn, label_en, tier, m_prem, r_prem, max_roll in _SHARED_TABLET_STATS:
            mult = float(_SHARED_STAT_SYNERGY_OVERRIDES.get((kind, stat_id), kind_shared_mult))
            magic_div = round(max(base_div * 1.12, base_div * pass_through + m_prem * mult), 4)
            rare_div = round(max(magic_div * 1.48, base_div * (pass_through + 0.35) + r_prem * mult), 4)
            affix_prices[kind][stat_id] = {
                "stat_id": stat_id,
                "tablet_kind": kind,
                "label_cn": label_cn,
                "label_en": label_en,
                "tier": tier,
                "shared": True,
                "magic_div": magic_div,
                "rare_div": rare_div,
                "magic_ex": round(magic_div * d2e, 1),
                "rare_ex": round(rare_div * d2e, 1),
                "magic_chaos": round(magic_div * d2c, 2),
                "rare_chaos": round(rare_div * d2c, 2),
                "lo_ex": round(magic_div * d2e, 1),
                "hi_ex": round(rare_div * d2e, 1),
                "max_roll_threshold": max_roll,
                "source": "calibrated",
                "sample_count": 0,
                "low_sample": False,
                "updated_at": updated_at,
            }

        # 3b) 该碑牌专属机制词缀
        for stat_id, label_cn, label_en, tier, m_prem, r_prem, max_roll in _EXCLUSIVE_TABLET_STATS.get(kind, ()):
            magic_div = round(max(base_div * 1.15, base_div * pass_through + m_prem), 4)
            rare_div = round(max(magic_div * 1.50, base_div * (pass_through + 0.35) + r_prem), 4)
            affix_prices[kind][stat_id] = {
                "stat_id": stat_id,
                "tablet_kind": kind,
                "label_cn": label_cn,
                "label_en": label_en,
                "tier": tier,
                "shared": False,
                "magic_div": magic_div,
                "rare_div": rare_div,
                "magic_ex": round(magic_div * d2e, 1),
                "rare_ex": round(rare_div * d2e, 1),
                "magic_chaos": round(magic_div * d2c, 2),
                "rare_chaos": round(rare_div * d2c, 2),
                "lo_ex": round(magic_div * d2e, 1),
                "hi_ex": round(rare_div * d2e, 1),
                "max_roll_threshold": max_roll,
                "source": "calibrated",
                "sample_count": 0,
                "low_sample": False,
                "updated_at": updated_at,
            }

    # 4) 合并可选本地实盘 Trade2 采样中位价（output/wiki/tablet_affix_market.json）
    _, overrides_doc = _load_trade2_affix_overrides(override_path)
    realm_overrides = overrides_doc.get(norm_realm) if isinstance(overrides_doc, dict) else None
    live_override_count = 0
    if isinstance(realm_overrides, dict):
        for raw_kind, stat_map in realm_overrides.items():
            canon_kind = _TABLET_KIND_LOWER_MAP.get(str(raw_kind or "").strip().lower())
            if not canon_kind or not isinstance(stat_map, dict):
                continue
            target_bucket = affix_prices[canon_kind]
            for stat_id, sample in stat_map.items():
                if not isinstance(sample, dict):
                    continue
                sid = str(stat_id or "").strip()
                if not sid:
                    continue
                m_div = float(sample.get("magic_div") or 0.0)
                r_div = float(sample.get("rare_div") or 0.0)
                if m_div <= 0 and r_div <= 0:
                    continue
                existing = target_bucket.get(sid)
                if m_div <= 0:
                    m_div = round(r_div * 0.55, 4) if r_div > 0 else (existing["magic_div"] if existing else 0.0)
                if r_div <= 0:
                    r_div = round(m_div * 1.65, 4) if m_div > 0 else (existing["rare_div"] if existing else 0.0)
                sample_cnt = int(sample.get("sample_count") or 0)
                low_sample = bool(sample.get("low_sample", sample_cnt < 5))
                upd_ts = str(sample.get("updated_at") or updated_at)

                if existing is not None:
                    merged = dict(existing)
                else:
                    merged = {
                        "stat_id": sid,
                        "tablet_kind": canon_kind,
                        "label_cn": str(sample.get("label_cn") or sid),
                        "label_en": str(sample.get("label_en") or sid),
                        "tier": str(sample.get("tier") or "T1"),
                        "shared": False,
                        "max_roll_threshold": None,
                    }
                merged.update({
                    "magic_div": round(m_div, 4),
                    "rare_div": round(r_div, 4),
                    "magic_ex": round(m_div * d2e, 1),
                    "rare_ex": round(r_div * d2e, 1),
                    "magic_chaos": round(m_div * d2c, 2),
                    "rare_chaos": round(r_div * d2c, 2),
                    "lo_ex": round(m_div * d2e, 1),
                    "hi_ex": round(r_div * d2e, 1),
                    "source": "trade2_live",
                    "sample_count": sample_cnt,
                    "low_sample": low_sample,
                    "updated_at": upd_ts,
                })
                target_bucket[sid] = merged
                live_override_count += 1

    affix_count = sum(len(v) for v in affix_prices.values())
    return {
        "ok": True,
        "realm": norm_realm,
        "league": league,
        "rates": {
            "divine_to_exalted": round(d2e, 2),
            "divine_to_chaos": round(d2c, 2),
        },
        "base_prices": base_prices,
        "unique_tablets": unique_tablets,
        "affix_prices": affix_prices,
        "affix_count": affix_count,
        "live_override_count": live_override_count,
        "updated_at": updated_at,
    }


def get_tablet_market_snapshot(
    realm: str = "global",
    db: ModDatabase | None = None,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """获取带自动失效内存缓存的碑牌词缀分牌种定价快照（供 `/api/workshop/tablet_prices` 与市场快照高速调用）。"""
    norm_realm = "cn" if str(realm or "global").strip().lower() in ("cn", "cn_zh", "qq") else "global"
    ninja_snap = load_poe_ninja_cache(db, auto_refresh=False) or {}
    cn_snap = load_cn_market_cache() if norm_realm == "cn" else {}
    file_sig, _ = _load_trade2_affix_overrides()
    cache_sig = (
        norm_realm,
        int(ninja_snap.get("updated_at") or 0),
        int(cn_snap.get("updated_at") or 0),
        file_sig,
    )
    if not force_refresh:
        cached = _TABLET_MARKET_CACHE.get(norm_realm)
        if cached and cached[0] == cache_sig:
            return cached[1]
    payload = build_tablet_market_payload(realm=norm_realm, db=db)
    _TABLET_MARKET_CACHE[norm_realm] = (cache_sig, payload)
    return payload
