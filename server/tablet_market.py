"""Realm-local tablet quotes. Missing prices are absent, never modelled.

Optional tablet_affix_market.json: realm -> kind -> stat_id ->
{league, updated_at, magic_samples_div: [...], rare_samples_div: [...]}.
Legacy medians require a positive sample count and the same scope/freshness.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
import json
import time
from pathlib import Path
from typing import Any

from engine.agent import ROOT, ModDatabase
from server.poe_ninja import CACHE_TTL_SEC, _finite, load_cn_market_cache, load_poe_ninja_cache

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

# 8 大先驱碑牌元数据
TABLET_BASE_SPECS: dict[str, dict[str, Any]] = {
    "Breach": {
        "name_en": "Breach Tablet",
        "name_cn": "裂隙石板",
        "aliases": ("Breach Precursor Tablet", "裂隙碑牌", "裂隙石板"),
        "uses": 10,
    },
    "Expedition": {
        "name_en": "Expedition Tablet",
        "name_cn": "先祖秘藏石板",
        "aliases": ("Expedition Precursor Tablet", "探险碑牌", "先祖秘藏碑牌"),
        "uses": 10,
    },
    "Delirium": {
        "name_en": "Delirium Tablet",
        "name_cn": "惊悸迷雾石板",
        "aliases": ("Delirium Precursor Tablet", "迷雾碑牌", "惊悸迷雾石板"),
        "uses": 10,
    },
    "Ritual": {
        "name_en": "Ritual Tablet",
        "name_cn": "驱灵仪式石板",
        "aliases": ("Ritual Precursor Tablet", "祭祀碑牌", "驱灵仪式石板"),
        "uses": 10,
    },
    "Irradiated": {
        "name_en": "Irradiated Tablet",
        "name_cn": "能量辐照石板",
        "aliases": ("Irradiated Precursor Tablet", "Precursor Tablet", "辐照碑牌", "能量辐照石板"),
        "uses": 10,
    },
    "Overseer": {
        "name_en": "Overseer Tablet",
        "name_cn": "霸主石板",
        "aliases": ("Overseer Precursor Tablet", "霸主碑牌", "霸主石板"),
        "uses": 10,
    },
    "Abyss": {
        "name_en": "Abyss Tablet",
        "name_cn": "深渊石板",
        "aliases": ("Abyss Precursor Tablet", "深渊碑牌", "深渊石板"),
        "uses": 10,
    },
    "Temple": {
        "name_en": "Temple Tablet",
        "name_cn": "神庙石板",
        "aliases": ("Temple Precursor Tablet", "神庙碑牌", "神庙石板"),
        "uses": 10,
    },
}

# 传奇碑牌元数据，不与普通底材共用报价。
UNIQUE_TABLET_SPECS: tuple[dict[str, Any], ...] = (
    {"name_en": "The Grand Project", "name_cn": "宏伟计划", "base_kind": "Irradiated", "uses": 1},
    {"name_en": "Visions of Paradise", "name_cn": "乐园幻象", "base_kind": "Irradiated", "uses": 1},
    {"name_en": "Unforeseen Consequences", "name_cn": "无常因果", "base_kind": "Abyss", "uses": 1},
    {"name_en": "Freedom of Faith", "name_cn": "信念的自由", "base_kind": "Ritual", "uses": 5},
    {"name_en": "Clear Skies", "name_cn": "万里晴空", "base_kind": "Delirium", "uses": 5},
    {"name_en": "Wraeclast Besieged", "name_cn": "围困瓦尔克拉斯", "base_kind": "Breach", "uses": 5},
    {"name_en": "Cruel Hegemony", "name_cn": "残酷霸权", "base_kind": "Overseer", "uses": 5},
    {"name_en": "Season of the Hunt", "name_cn": "狩猎时节", "base_kind": "Overseer", "uses": 5},
    {"name_en": "Mastered Domain", "name_cn": "疆域主宰", "base_kind": "Irradiated", "uses": 1},
)

# 全牌种共享收益档。仅使用在游戏描述表中核实的 ID。
# (stat_id, label_cn, label_en, tier, max_roll_threshold)
_SHARED_TABLET_STATS: tuple[tuple[str, str, str, str, int | None], ...] = (
    ("map_item_drop_quantity_+%", "物品数量", "Quantity of Items found", "T0", 7),
    ("map_monster_potency_+%", "怪物效用", "Monster Effectiveness", "T0", 14),
    ("map_number_of_rare_packs_+%", "稀有怪物数量", "Number of Rare Monsters", "T0", 32),
    ("map_rare_monster_additional_modifier_chance_%_with_rollover", "稀有怪额外词缀", "Rare Monsters Additional Modifier", "T1", None),
    ("map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%", "怪物稀有度", "Monster Rarity", "T1", None),
    ("map_pack_size_+%", "怪物群规模", "Pack Size", "T1", 7),
    ("map_item_drop_rarity_+%", "物品稀有度", "Rarity of Items found", "T1", 11),
    ("map_number_of_magic_packs_+%", "魔法怪物数量", "Magic Monsters", "T2", None),
    ("map_experience_gain_+%", "经验值获取", "Experience Gain", "T2", None),
    ("map_extra_gold_piles_chance_%", "金币掉落", "Gold Found", "T2", None),
    ("map_map_item_drop_chance_+%", "引路石掉率", "Waystone Drop Quantity", "T2", None),
    ("map_extra_monoliths", "额外精华", "Additional Essence", "T2", None),
    ("map_num_extra_strongboxes", "额外保险箱", "Additional Strongbox", "T2", None),
    ("map_num_extra_shrines", "额外神龛", "Additional Shrine", "T2", None),
    ("map_spawn_extra_exiles", "额外盗贼流放者", "Additional Rogue Exile", "T2", None),
    ("map_spawn_extra_torment_spirits", "额外阿兹莫里之灵", "Additional Azmeri Spirit", "T2", None),
    ("map_number_of_additional_mods", "额外随机图词", "Additional Random Modifier", "T2", None),
)

# 各碑牌机制专属词缀池（全部源自 PoE2 1.0 tablet_stat_descriptions.csd）：
# tablet_kind -> tuple[(stat_id, label_cn, label_en, tier, max_roll_threshold)]
_EXCLUSIVE_TABLET_STATS: dict[str, tuple[tuple[str, str, str, str, int | None], ...]] = {
    "Breach": (
        ("map_unstable_breach_additional_x_seconds_before_collapse", "不稳定裂隙延时", "Unstable Breach Collapse Delay", "T2", None),
        ("map_breach_wombgift_quantity_+%", "孕育赠礼数量", "Quantity of Wombgifts", "T0", 50),
        ("map_breach_%_chance_for_3_additional_breach", "3 额外裂隙几率", "Chance for 3 Additional Breaches", "T0", None),
        ("map_breach_%_chance_for_1_additional_breach", "额外裂隙几率", "Chance for Additional Breach", "T0", None),
        ("map_chance_for_breaches_to_contain_boss_+%", "裂隙王出现几率", "Chance for Breaches to contain Vruun", "T0", None),
        ("map_breach_wombgift_additional_item_level_chance_%", "孕育赠礼高一级", "Wombgifts Drop One Level Higher", "T0", None),
        ("map_breach_monster_quantity_+%", "裂隙怪群规模", "Breach Pack Size", "T1", None),
        ("map_breach_rare_monster_potency_+%", "稀有裂隙怪效用", "Rare Breach Monster Effectiveness", "T1", None),
        ("map_breach_hiveblood_quantity_+%", "虫巢之血数量", "Quantity of Hiveblood", "T1", None),
        ("map_unstable_breach_enrage_x_additional_rare_monsters", "稳定裂隙额外稀有怪", "Unstable Breach Additional Rare Monster", "T1", None),
        ("map_breach_monster_splinter_quantity_+%", "裂隙碎片数量", "Quantity of Breach Splinters", "T1", None),
        ("map_breach_X_additional_rare_monsters", "裂隙额外稀有怪", "Breaches Spawn Additional Rare Monster", "T2", None),
        ("map_breach_hives_additional_waves_+", "裂隙巢穴额外波次", "Breach Hive Additional Wave", "T2", None),
        ("map_breaches_num_additional_chests_to_spawn", "额外紧握之手", "Additional Clasped Hands", "T2", None),
        ("map_breach_number_of_magic_packs_+%", "裂隙魔法怪数量", "Breaches Spawn Magic Monsters", "T2", None),
    ),
    "Ritual": (
        ("map_ritual_omen_chance_+%", "预兆出现几率", "Ritual Favours Chance to be Omens", "T0", 60),
        ("map_ritual_additional_reward_rerolls", "额外重骰恩典次数", "Ritual Additional Reroll", "T0", None),
        ("map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_cost_no_tribute", "免费重骰几率", "Rerolled Favours Cost No Tribute", "T0", None),
        ("map_ritual_rewards_reroll_cost_+%_final", "重骰贡品减费", "Reduced Reroll Tribute Cost", "T0", None),
        ("map_ritual_offered_rewards_amount_+%", "祭坛恩典数量", "Increased Number of Favours", "T1", None),
        ("map_ritual_defer_reward_tribute_cost_+%", "延后贡品减费", "Reduced Deferral Tribute Cost", "T1", None),
        ("map_ritual_rare_monsters_+%", "仪式稀有怪几率", "Revived Monsters Chance to be Rare", "T1", None),
        ("map_ritual_tribute_+%", "献祭贡品数量", "Increased Tribute Granted", "T1", None),
        ("map_ritual_deferred_rewards_are_offered_again_+%_sooner", "延后重现加速", "Deferred Favours Reappear Sooner", "T2", None),
        ("map_ritual_magic_monsters_+%", "仪式魔法怪几率", "Revived Monsters Chance to be Magic", "T2", None),
    ),
    "Delirium": (
        ("map_affliction_secondary_wave_delay_ms_+", "迷雾额外持续时间", "Additional Delirium Duration", "T2", None),
        ("map_delirium_splinter_stack_size_+%", "拟像裂片堆叠", "Simulacrum Splinter Stack Size", "T0", None),
        ("map_delirium_special_event_all_chance_+%", "破溃之镜碎片", "Delirium Fog Mirror Shards", "T0", None),
        ("map_delirium_doodads_+%_final", "破溃之镜数量", "Delirium Fog Fracturing Mirrors", "T1", None),
        ("map_affliction_encounter_boss_chance_+%", "迷雾传奇首领", "Delirium Unique Boss Chance", "T1", None),
        ("map_delirium_additional_reward_type_chance_%", "迷雾额外奖励类型", "Delirium Additional Reward Type", "T1", None),
        ("map_affliction_pack_size_+%", "惊悸怪群规模", "Delirium Monster Pack Size", "T1", None),
        ("map_affliction_encounter_monster_depth_+%", "惊悸亢奋度", "Increased Deliriousness", "T1", None),
        ("map_killing_rare_monsters_pauses_delirium_mirror_timer_for_x_seconds", "杀稀有怪停雾", "Slaying Rares Pauses Mirror Timer", "T2", None),
        ("map_affliction_secondary_wave_acceleration_+%", "迷雾消散减慢", "Delirium Fog Dissipates Slower", "T2", None),
        ("map_affliction_reward_progress_on_kill_+%", "惊悸奖励进度", "Delirium Reward Progress on Kill", "T2", None),
        ("map_affliction_secondary_wave_delay_seconds_+", "迷雾额外持续秒数", "Delirium Fog Lasts Longer", "T2", None),
    ),
    "Expedition": (
        ("map_expedition_explosion_area_of_effect_+%", "爆炸范围", "Explosion Area of Effect", "T2", None),
        ("map_expedition_first_X_unearthed_runic_monsters_are_rare", "首批符文怪物为稀有", "First Runic Monsters Are Rare", "T1", None),
        ("map_expedition_maximum_placement_distance_+%", "炸药放置范围", "Explosive Placement Distance", "T2", None),
        ("map_expedition_relics_+", "额外残骸", "Additional Remnants", "T1", None),
        ("expedition_monsters_logbook_chance_+%", "探险日志掉率", "Expedition Logbook Quantity", "T0", 22),
        ("map_expedition_twinned_elites_surpassing_chance_%", "符文怪溢出复制", "Surpassing Chance to Duplicate Runic Monsters", "T0", None),
        ("map_expedition_twinned_elites", "符文怪双倍复制", "Runic Monsters are Duplicated", "T0", None),
        ("map_expedition_elite_marker_count_+%", "符文怪标记数量", "Runic Monster Markers", "T1", None),
        ("map_expedition_remnants_surpassing_chance_%", "额外维金残片", "Additional Verisium Remnant", "T1", None),
        ("map_expedition_remnants_pass_2_runic_modifiers_chance_%", "残片额外符文词缀", "Verisium Remnant Additional Runic Mod", "T1", None),
        ("map_expedition_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%", "先祖怪物稀有度", "Expedition Monster Rarity", "T1", None),
        ("map_expedition_num_vaal_relics_+", "瓦尔遗物数量", "Expedition Vaal Relic", "T1", None),
        ("map_expedition_rare_monsters_+%", "稀有先祖怪物", "Rare Expedition Monsters", "T1", None),
        ("map_expedition_num_frozen_bosses_+", "冰封首领", "Additional Boss Encased in Ice", "T1", None),
        ("map_expedition_artifact_quantity_+%", "先祖神器数量", "Expedition Artifact Quantity", "T1", None),
        ("map_expedition_relic_mod_effect_+%", "残骸效果提高", "Effect of Expedition Remnants", "T2", None),
        ("map_expedition_num_buried_strongboxes_+", "埋藏保险箱", "Buried Strongbox in Expedition", "T2", None),
        ("map_expedition_num_sentinels_+", "维金哨兵", "Additional Verisium Sentry", "T2", None),
        ("map_expedition_explosion_radius_+%", "炸药爆炸范围", "Expedition Explosive Radius", "T2", None),
    ),
    "Abyss": (
        ("map_abyss_monsters_enhanced_per_chasm_closed", "关闭巨坑提高奖励与难度", "Rewards and Difficulty per Closed Chasm", "T2", None),
        ("map_chance_for_4_additional_abysses_%", "4 额外深渊几率", "Chance for 4 Additional Abysses", "T0", None),
        ("map_abyss_ticket_chance_+%", "渎灵通货掉率", "Desecrated Currency Chance", "T0", None),
        ("map_abyss_no_reward_chance_+%", "深渊巨坑双倍奖励", "Abyss Pits Twice as Likely to Have Rewards", "T0", None),
        ("map_abyss_overrun_extra_pits", "额外深渊巨坑", "Additional Abyss Pit", "T0", None),
        ("map_num_extra_abysses", "额外深渊数量", "Additional Abyss", "T0", None),
        ("map_abyss_depths_chance_+%", "绝望深渊几率", "Chance to Lead to Abyssal Depths", "T1", None),
        ("map_abyss_num_additional_rare_monsters", "深渊额外稀有怪", "Abyss Additional Rare Monsters", "T1", None),
        ("map_abyss_monster_spawn_amount_+%", "深渊产怪数量", "Abyss Monster Spawn Amount", "T1", None),
        ("map_abyss_monster_potency_+%_per_chasm_closed", "闭坑深渊怪效用", "Abyssal Monster Effectiveness per Closed Pit", "T1", None),
        ("map_abyss_monster_abyssal_modifier_chance_+%", "深渊词缀几率", "Abyssal Modifier Chance", "T1", None),
        ("map_abyss_monster_lichborn_modifier_chance_+%", "巫妖血脉词缀几率", "Lichborn Modifier Chance", "T2", None),
    ),
    "Overseer": (
        ("map_boss_dropped_item_quantity_+%", "首领物品数量", "Map Boss Item Quantity", "T0", 18),
        ("map_boss_item_rarity_+%", "首领物品稀有度", "Map Boss Item Rarity", "T1", None),
        ("map_map_boss_bonus_map_drop_chance_+%", "首领掉落引路石", "Map Boss Waystone Quantity", "T2", None),
        ("map_boss_experience_+%_final", "首领经验值", "Map Boss Experience", "T2", None),
        ("maps_with_powerful_bosses_additional_strongbox_+", "首领图额外保险箱", "Powerful Boss Map Additional Strongbox", "T2", None),
        ("maps_with_powerful_bosses_additional_essence_+", "首领图额外精华", "Powerful Boss Map Additional Essence", "T2", None),
        ("maps_with_powerful_bosses_additional_spirit_+", "首领图额外阿兹莫里", "Powerful Boss Map Additional Azmeri Spirit", "T2", None),
        ("maps_with_powerful_bosses_additional_shrine_+", "首领图额外神龛", "Powerful Boss Map Additional Shrine", "T2", None),
    ),
    "Temple": (
        ("map_incursion_token_chance_+%", "瓦尔灯塔额外水晶", "Additional Crystal from Vaal Beacons", "T0", None),
        ("map_incursion_vaal_beacon_boss_added_to_area_chance_%", "瓦尔灯塔传奇怪", "Vaal Beacon Unique Monster Chance", "T1", None),
        ("map_incursion_vaal_beacon_pack_size_+%", "瓦尔灯塔怪群规模", "Vaal Beacon Monster Pack Size", "T1", None),
        ("map_incursion_vaal_beacon_chest_rare_chance_+%", "瓦尔灯塔稀有宝箱", "Vaal Beacon Chests Rare Chance", "T2", None),
        ("map_incursion_vaal_beacon_extra_packs_+", "瓦尔灯塔额外怪群", "Extra Packs around Vaal Beacons", "T2", None),
        ("map_incursion_vaal_beacon_extra_packs_chance_%", "灯塔额外怪群几率", "Chance for Extra Packs around Vaal Beacons", "T2", None),
        ("map_incursion_vaal_beacon_secondary_encounter_chance_+%", "灯塔召唤额外怪", "Vaal Beacons Summon Additional Monsters", "T2", None),
    ),
    "Irradiated": (
        ("map_addtional_rare_chest_amount", "额外稀有宝箱", "Additional Rare Chest", "T2", None),
        ("map_strongbox_chance_+%", "保险箱出现几率", "Chance to Contain Strongboxes", "T2", None),
        ("map_monolith_chance_+%", "精华出现几率", "Chance to Contain Essences", "T2", None),
        ("map_tormented_spirit_chance_+%", "阿兹莫里出现几率", "Chance to Contain Azmeri Spirits", "T2", None),
        ("map_rogue_exile_chance_+%", "盗贼流放者几率", "Chance to Contain Rogue Exiles", "T2", None),
        ("map_shrine_chance_+%", "神龛出现几率", "Chance to Contain Shrines", "T2", None),
        ("map_num_extra_stone_circles", "额外召唤法阵", "Additional Summoning Circle", "T2", None),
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


def _extract_div_price(rec: dict[str, Any] | None, d2e: float, d2c: float) -> float:
    if not isinstance(rec, dict):
        return 0.0
    div_v = _finite(rec.get("divine"))
    if div_v > 0:
        return div_v
    ex_v = _finite(rec.get("exalted"))
    if ex_v > 0 and d2e > 0:
        return ex_v / d2e
    ch_v = _finite(rec.get("chaos"))
    if ch_v > 0 and d2c > 0:
        return ch_v / d2c
    return 0.0


def _sample_time(value: Any) -> float:
    ts = _finite(value)
    if ts > 0:
        return ts / 1000 if ts >= 1e12 else ts
    try:
        dt = datetime.fromisoformat(str(value))
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone(timedelta(hours=8)))
        return dt.timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def _side_price(sample: dict[str, Any], side: str) -> tuple[float, int]:
    key = f"{side}_samples_div"
    if key in sample:
        raw = sample[key]
        values = [n for v in raw if not isinstance(v, bool) and (n := _finite(v)) > 0] if isinstance(raw, list) else []
        return (median(values), len(values)) if values else (0, 0)
    # Old partial rows might include a calculated second side. Do not accept it.
    count = int(_finite(sample.get(f"{side}_count", sample.get("sample_count"))))
    amount = _finite(sample.get(f"{side}_div"))
    if (sample.get("source") == "trade2_partial" or sample.get("estimated")) and f"{side}_count" not in sample:
        return 0, 0
    return (amount, count) if amount > 0 and count > 0 else (0, 0)


def build_tablet_market_payload(
    realm: str = "global",
    db: ModDatabase | None = None,
    *,
    override_path: Path | None = None,
) -> dict[str, Any]:
    """构建分牌种估价矩阵，并区分整牌行情、词缀实采和收益档位。"""
    norm_realm = "cn" if str(realm or "global").strip().lower() in ("cn", "cn_zh", "qq") else "global"
    snap = (load_cn_market_cache() if norm_realm == "cn" else load_poe_ninja_cache(db, auto_refresh=False)) or {}
    rates = snap.get("rates") or {}
    d2e = max(0.0, _finite(rates.get("divine_to_exalted")))
    d2c = max(0.0, _finite(rates.get("divine_to_chaos")))
    c2e = max(0.0, _finite(rates.get("chaos_to_exalted")))
    if c2e:
        d2e = d2e or d2c * c2e
        d2c = d2c or d2e / c2e
    league = str(snap.get("league") or "")
    updated_at = str(snap.get("updated_at_iso") or "")
    stale = bool(snap.get("stale")) or time.time() - _finite(snap.get("updated_at")) > CACHE_TTL_SEC
    items = [it for it in (snap.get("items") or []) if isinstance(it, dict)]
    pre_en, pre_cn = _index_market_items([it for it in items if it.get("api_type") in (None, "", "PrecursorTablets")])
    uniq_en, uniq_cn = _index_market_items([it for it in items if it.get("api_type") in (None, "", "UniqueTablets")])
    market_source = "cn_live" if norm_realm == "cn" else "poe.ninja"

    def quote_values(hit: dict[str, Any] | None) -> dict[str, Any]:
        # Keep the original quote's currency values. Recomputing an old item at
        # a newly refreshed exchange rate would silently change its price.
        value = _extract_div_price(hit, d2e, d2c)
        estimated = value <= 0
        if estimated:
            return {"source": "missing", "estimated": True, "updated_at": "", "stale": True}
        rec = hit if hit and not estimated else {}
        return {
            "divine": round(value, 8),
            "exalted": max(0.0, _finite(rec.get("exalted"))) or round(value * d2e, 2),
            "chaos": max(0.0, _finite(rec.get("chaos"))) or round(value * d2c, 2),
            "source": market_source,
            "estimated": estimated,
            "updated_at": rec.get("updated_at", updated_at) if not estimated else "",
            "stale": stale or bool(rec.get("stale")),
        }

    # 1) 提取 8 大整牌底价
    base_prices: dict[str, dict[str, Any]] = {}
    for kind in TABLET_KINDS:
        spec = TABLET_BASE_SPECS[kind]
        hit = None
        lookup_names = (spec["name_en"], spec["name_cn"], *spec["aliases"])
        for nm in lookup_names:
            hit = pre_en.get(nm.lower()) or pre_cn.get(nm)
            if _extract_div_price(hit, d2e, d2c) > 0:
                break

        base_prices[kind] = {
            "kind": kind,
            "name_en": spec["name_en"],
            "name_cn": spec["name_cn"],
            "uses": int(spec["uses"]),
            **quote_values(hit),
        }

    # 2) 提取 9 块传奇碑牌价格
    unique_tablets: dict[str, dict[str, Any]] = {}
    for uspec in UNIQUE_TABLET_SPECS:
        u_en = uspec["name_en"]
        u_cn = uspec["name_cn"]
        hit = uniq_en.get(u_en.lower()) or uniq_cn.get(u_cn)

        unique_tablets[u_en] = {
            "name_en": u_en,
            "name_cn": u_cn,
            "base_kind": uspec["base_kind"],
            "uses": int(uspec["uses"]),
            **quote_values(hit),
        }

    # Only the stat definitions are shared; prices never cross kinds or realms.
    affix_prices: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in TABLET_KINDS}
    for kind, bucket in affix_prices.items():
        for shared, definitions in ((True, _SHARED_TABLET_STATS), (False, _EXCLUSIVE_TABLET_STATS.get(kind, ()))):
            for sid, cn, en, tier, max_roll in definitions:
                bucket[sid] = {
                    "stat_id": sid, "tablet_kind": kind, "label_cn": cn, "label_en": en,
                    "tier": tier, "shared": shared, "max_roll_threshold": max_roll,
                    "source": "tier_only", "estimated": True, "sample_count": 0,
                }

    _, overrides_doc = _load_trade2_affix_overrides(override_path)
    realm_overrides = overrides_doc.get(norm_realm)
    live_override_count = 0
    now = time.time()
    if isinstance(realm_overrides, dict):
        for raw_kind, stat_map in realm_overrides.items():
            kind = _TABLET_KIND_LOWER_MAP.get(str(raw_kind).strip().lower())
            if not kind or not isinstance(stat_map, dict):
                continue
            for sid, sample in stat_map.items():
                if not isinstance(sample, dict) or not sid.strip():
                    continue
                row = affix_prices[kind].setdefault(sid, {
                    "stat_id": sid, "tablet_kind": kind, "source": "missing", "estimated": True,
                    "sample_count": 0,
                })
                ts = _sample_time(sample.get("updated_at"))
                if (row["source"] != "tier_only" or not league or sample.get("league") != league
                        or sample.get("realm", norm_realm) != norm_realm or sample.get("stale")
                        or sample.get("stat_id", sid) != sid or sample.get("tablet_kind", kind) != kind
                        or sample.get("source") not in (None, "trade2_live", "trade2_partial", "trade2_sample")
                        or not -300 <= now - ts < CACHE_TTL_SEC or d2e <= 0 or d2c <= 0):
                    continue
                counts = []
                for side in ("magic", "rare"):
                    price, count = _side_price(sample, side)
                    if count:
                        counts.append(count)
                        row[f"{side}_div"] = round(price, 8)
                        row[f"{side}_ex"] = round(price * d2e, 6)
                        row[f"{side}_chaos"] = round(price * d2c, 6)
                        row[f"{side}_count"] = count
                if not counts:
                    continue
                legacy = all(f"{side}_samples_div" not in sample and f"{side}_count" not in sample
                             for side in ("magic", "rare"))
                row.update({
                    "source": "trade2_live" if len(counts) == 2 else "trade2_partial",
                    "estimated": False, "stale": False, "sample_count": max(counts) if legacy else sum(counts),
                    "low_sample": min(counts) < 5 or bool(sample.get("low_sample")),
                    "updated_at": ts, "league": league, "realm": norm_realm,
                })
                live_override_count += 1

    affix_count = sum(len(v) for v in affix_prices.values())
    return {
        "ok": True,
        "realm": norm_realm,
        "source": snap.get("source") or "",
        "stale": stale,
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
    snap = (load_cn_market_cache() if norm_realm == "cn" else load_poe_ninja_cache(db, auto_refresh=False)) or {}
    file_sig, _ = _load_trade2_affix_overrides()
    cache_sig = (
        norm_realm,
        snap.get("league"),
        snap.get("updated_at"),
        bool(snap.get("stale")) or time.time() - _finite(snap.get("updated_at")) > CACHE_TTL_SEC,
        file_sig,
    )
    if not force_refresh:
        cached = _TABLET_MARKET_CACHE.get(norm_realm)
        if cached and cached[0] == cache_sig and not cached[1]["live_override_count"]:
            return cached[1]
    payload = build_tablet_market_payload(realm=norm_realm, db=db)
    _TABLET_MARKET_CACHE[norm_realm] = (cache_sig, payload)
    return payload
