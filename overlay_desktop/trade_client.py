"""流放实验室桌面悬浮助手 · 双区服查价、词缀解析与 Trade2 直连引擎。

支持：
1. 国际服 Global（poe2lab.cc 每 30 分钟自动同步行情 + pathofexile.com/api/trade2 实时在售挂单）
2. 腾讯国服 CN（poe.game.qq.com/api/trade2 本机 POESESSID 直连实时挂单 + 汇率折算兜底）
3. 装备词缀 EN/CN 双语解析 + 对接 poe2lab.cc/api/pob/compare_item 获取 1.0 词缀 T 级与换装 DPS/EHP 差值
4. 管理员可选：一键本机采集国服核心通货/预兆均价并推送至 poe2lab.cc/api/market/cn_push
"""
from __future__ import annotations

import concurrent.futures
import ctypes
from ctypes import wintypes
import email.message
import fnmatch
import http.client
import io
import json
import math
import re
import socket
import ssl
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from config_store import APP_VERSION, DEFAULT_CONFIG, ConfigStore, MARKET_CACHE_PATH
try:
    from ssl_helper import create_ssl_context
except Exception:
    def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
        return ssl.create_default_context()

# 确保热更新后老底座 ConfigStore.update() 原生支持持久化查价网络、代理与功能模块配置
DEFAULT_CONFIG.setdefault("trade_net_mode", "auto")
DEFAULT_CONFIG.setdefault("trade_proxy_url", "")
DEFAULT_CONFIG.setdefault("trade_prefer_ipv4", True)
DEFAULT_CONFIG.setdefault("trade_cloud_fallback", True)
DEFAULT_CONFIG.setdefault("feature_modules", {})
from price_engine import (
    TradeRateLimiter,
    analyze_craft_potential,
    analyze_map_hazards,
    build_tier_brackets,
    compute_pseudo_stats,
    denoise_trade_listings,
    score_item_mods,
)
try:
    from affix_valuation import (
        estimate_item_affix_valuation,
        is_feature_module_enabled,
    )
except ImportError:
    from overlay_desktop.affix_valuation import (
        estimate_item_affix_valuation,
        is_feature_module_enabled,
    )
try:
    from custom_price_engine import (
        TOP25_CN_HOT_ITEMS_EN,
        find_custom_item_override,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )
except ImportError:
    from overlay_desktop.custom_price_engine import (
        TOP25_CN_HOT_ITEMS_EN,
        find_custom_item_override,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )

USER_AGENT = f"PoE2LabOverlay/{APP_VERSION} (Windows NT 10.0; Win64; x64)"

# 官方 PoE2 1.0 Trade2 物品类别 ID 映射（实测验证自 EN / TW / CN /api/trade2/data/filters）
ITEM_CLASS_TO_TRADE2_CATEGORY: dict[str, str] = {
    # 武器 (Weapons)
    "bows": "weapon.bow", "弓": "weapon.bow", "弓类": "weapon.bow", "弓類": "weapon.bow",
    "crossbows": "weapon.crossbow", "战弩": "weapon.crossbow", "戰弩": "weapon.crossbow", "十字弓": "weapon.crossbow", "弩": "weapon.crossbow",
    "wands": "weapon.wand", "法杖": "weapon.wand",
    "staves": "weapon.staff", "长杖": "weapon.staff", "長杖": "weapon.staff",
    "quarterstaves": "weapon.warstaff", "细杖": "weapon.warstaff", "細杖": "weapon.warstaff", "节杖": "weapon.warstaff", "節杖": "weapon.warstaff", "战杖": "weapon.warstaff",
    "sceptres": "weapon.sceptre", "短杖": "weapon.sceptre", "权杖": "weapon.sceptre", "權杖": "weapon.sceptre",
    "one hand maces": "weapon.onemace", "单手锤": "weapon.onemace", "單手錘": "weapon.onemace",
    "two hand maces": "weapon.twomace", "双手锤": "weapon.twomace", "雙手錘": "weapon.twomace",
    "one hand swords": "weapon.onesword", "单手剑": "weapon.onesword", "單手劍": "weapon.onesword",
    "two hand swords": "weapon.twosword", "双手剑": "weapon.twosword", "雙手劍": "weapon.twosword",
    "one hand axes": "weapon.oneaxe", "单手斧": "weapon.oneaxe", "單手斧": "weapon.oneaxe",
    "two hand axes": "weapon.twoaxe", "双手斧": "weapon.twoaxe", "雙手斧": "weapon.twoaxe",
    "spears": "weapon.spear", "战矛": "weapon.spear", "长矛": "weapon.spear", "长锋": "weapon.spear", "長鋒": "weapon.spear",
    "flails": "weapon.flail", "连枷": "weapon.flail", "链锤": "weapon.flail", "鏈錘": "weapon.flail",
    "claws": "weapon.claw", "爪": "weapon.claw", "爪类": "weapon.claw", "爪類": "weapon.claw",
    "daggers": "weapon.dagger", "匕首": "weapon.dagger",
    "talismans": "weapon.talisman", "魔符": "weapon.talisman",
    "traps": "weapon.trap", "陷阱": "weapon.trap",
    # 护甲与副手 (Armour)
    "helmets": "armour.helmet", "头盔": "armour.helmet", "頭盔": "armour.helmet", "头部": "armour.helmet",
    "body armours": "armour.chest", "胸甲": "armour.chest", "护甲": "armour.chest", "護甲": "armour.chest",
    "gloves": "armour.gloves", "手套": "armour.gloves", "护手": "armour.gloves", "護手": "armour.gloves",
    "boots": "armour.boots", "鞋子": "armour.boots", "鞋": "armour.boots",
    "quivers": "armour.quiver", "箭袋": "armour.quiver",
    "shields": "armour.shield", "盾": "armour.shield", "盾牌": "armour.shield",
    "tower shields": "armour.shield", "塔盾": "armour.shield",
    "crest shields": "armour.shield", "纹章盾": "armour.shield", "紋章盾": "armour.shield",
    "targes": "armour.shield", "圆盾": "armour.shield", "圓盾": "armour.shield",
    "foci": "armour.focus", "法器": "armour.focus",
    "bucklers": "armour.buckler", "轻盾": "armour.buckler", "輕盾": "armour.buckler",
    # 首饰 (Accessories)
    "amulets": "accessory.amulet", "项链": "accessory.amulet", "項鍊": "accessory.amulet", "护身符": "accessory.amulet", "護身符": "accessory.amulet",
    "rings": "accessory.ring", "戒指": "accessory.ring",
    "belts": "accessory.belt", "腰带": "accessory.belt", "腰帶": "accessory.belt",
    # 珠宝 / 药剂 / 终局 (Jewel / Flask / Map)
    "jewels": "jewel", "珠宝": "jewel", "珠寶": "jewel",
    "life flasks": "flask.life", "生命药剂": "flask.life", "生命藥劑": "flask.life",
    "mana flasks": "flask.mana", "魔力药剂": "flask.mana", "魔力藥劑": "flask.mana",
    "charms": "flask.charm", "咒符": "flask.charm", "护符": "flask.charm", "護符": "flask.charm",
    "waystones": "map.waystone", "引路石": "map.waystone", "换界石": "map.waystone", "換界石": "map.waystone",
    "tablet": "map.tablet", "tablets": "map.tablet", "石板": "map.tablet", "先驱石板": "map.tablet", "碑牌": "map.tablet",
    "relics": "sanctum.relic", "遗物": "sanctum.relic", "古典": "sanctum.relic",
    "omen": "currency.omen", "omens": "currency.omen", "预兆": "currency.omen", "預兆": "currency.omen",
    # 宝石与未切割宝石 (Gems / Uncut Gems)
    "skill gems": "gem.activegem", "skill gem": "gem.activegem", "技能宝石": "gem.activegem", "技能寶石": "gem.activegem", "主动技能宝石": "gem.activegem",
    "support gems": "gem.supportgem", "support gem": "gem.supportgem", "辅助宝石": "gem.supportgem", "輔助寶石": "gem.supportgem",
    "spirit gems": "gem.metagem", "spirit gem": "gem.metagem", "meta gems": "gem.metagem", "精魂宝石": "gem.metagem", "精魂寶石": "gem.metagem",
    "uncut skill gems": "currency", "uncut skill gem": "currency", "未切割的技能宝石": "currency", "未切割的技能寶石": "currency", "未雕刻技能宝石": "currency",
    "uncut spirit gems": "currency", "uncut spirit gem": "currency", "未切割的精魂宝石": "currency", "未切割的精魂寶石": "currency", "未雕刻精魂宝石": "currency",
    "uncut support gems": "currency", "uncut support gem": "currency", "未切割的辅助宝石": "currency", "未切割的輔助寶石": "currency", "未雕刻辅助宝石": "currency",
    # 探险日志与试炼门票 (Logbooks / Trial Coins / Ultimatum)
    "expedition logbooks": "map.logbook", "expedition logbook": "map.logbook", "探险日志": "map.logbook", "先祖秘藏日志": "map.logbook", "探險日誌": "map.logbook",
    "trial coins": "map.barya", "trial coin": "map.barya", "试炼币": "map.barya", "試煉幣": "map.barya", "试炼硬币": "map.barya", "巨灵之币": "map.barya", "巨靈之幣": "map.barya",
    "inscribed ultimatum": "map.ultimatum", "inscribed ultimatums": "map.ultimatum", "最后通牒雕刻": "map.ultimatum", "最後通牒雕刻": "map.ultimatum",
}

_ATTACK_WEAPON_CATS = {
    "weapon.bow", "weapon.crossbow", "weapon.warstaff", "weapon.onemace", "weapon.twomace",
    "weapon.onesword", "weapon.twosword", "weapon.oneaxe", "weapon.twoaxe",
    "weapon.spear", "weapon.flail", "weapon.claw", "weapon.dagger",
}

_TRADE_CUR_SHORT = {
    "divine": "D",
    "exalted": "E",
    "chaos": "C",
    "alch": "点金",
    "regal": "富豪",
    "vaal": "瓦尔",
    "annul": "剥离",
    "mirror": "魔镜",
    "chance": "机会",
    "transmute": "蜕变",
    "aug": "增幅",
    "scroll": "鉴定",
    "wisdom": "鉴定",
    "greater-exalted": "高崇高",
    "greater-exalted-orb": "高崇高",
    "perfect-exalted": "完崇高",
    "perfect-exalted-orb": "完崇高",
    "greater-chaos": "高混沌",
    "greater-chaos-orb": "高混沌",
    "perfect-chaos": "完混沌",
    "perfect-chaos-orb": "完混沌",
    "fracturing": "破裂",
    "fracturing-orb": "破裂",
    "hinekoras-lock": "发丝",
    "gcp": "棱镜",
    "perfect-jewellers-orb": "完匠",
    "greater-jewellers-orb": "高匠",
}

_ITEM_CLASS_SUBSTR_SORTED = sorted(ITEM_CLASS_TO_TRADE2_CATEGORY.items(), key=lambda kv: len(kv[0]), reverse=True)


def _infer_trade2_category(item_class: str, base_type: str = "") -> str:
    ic = (item_class or "").strip().lower()
    if ic in ITEM_CLASS_TO_TRADE2_CATEGORY:
        return ITEM_CLASS_TO_TRADE2_CATEGORY[ic]
    for k, v in _ITEM_CLASS_SUBSTR_SORTED:
        if k in ic:
            return v
    bt = (base_type or "").strip().lower()
    if any(w in bt for w in ("uncut skill", "uncut spirit", "uncut support", "未切割的技能", "未切割的精魂", "未切割的辅助", "未切割的輔助", "未雕刻技能", "未雕刻精魂", "未雕刻辅助")):
        return "currency"
    if any(w in bt for w in ("crossbow", "战弩", "戰弩", "十字弓", "重弩", "连弩")):
        return "weapon.crossbow"
    if any(w in bt for w in ("bow", "长弓", "長弓", "双弦弓", "雙弦弓", "短弓", "复合弓", "合成弓")):
        return "weapon.bow"
    if any(w in bt for w in ("amulet", "护身符", "護身符", "项链", "項鍊")):
        return "accessory.amulet"
    if any(w in bt for w in ("ring", "戒指", "指环")):
        return "accessory.ring"
    if any(w in bt for w in ("belt", "腰带", "腰帶")):
        return "accessory.belt"
    if any(w in bt for w in ("boots", "靴", "鞋")):
        return "armour.boots"
    if any(w in bt for w in ("gloves", "手套", "护手", "護手")):
        return "armour.gloves"
    if any(w in bt for w in ("helmet", "头盔", "頭盔", "兜帽", "面具", "王冠")):
        return "armour.helmet"
    if any(w in bt for w in ("quiver", "箭袋")):
        return "armour.quiver"
    if any(w in bt for w in ("dagger", "knife", "小刀", "匕首", "短刃")):
        return "weapon.dagger"
    if any(w in bt for w in ("claw", "爪")):
        return "weapon.claw"
    if any(w in bt for w in ("wand", "法杖", "魔杖")):
        return "weapon.wand"
    if any(w in bt for w in ("quarterstaff", "细杖", "細杖", "节杖", "節杖", "战杖")):
        return "weapon.warstaff"
    if any(w in bt for w in ("sceptre", "短杖", "权杖", "權杖")):
        return "weapon.sceptre"
    if any(w in bt for w in ("staff", "长杖", "長杖")):
        return "weapon.staff"
    if any(w in bt for w in ("spear", "战矛", "长矛", "长锋", "長鋒")):
        return "weapon.spear"
    if any(w in bt for w in ("focus", "法器", "聚能器")):
        return "armour.focus"
    if any(w in bt for w in ("buckler", "轻盾", "輕盾")):
        return "armour.buckler"
    if any(w in bt for w in ("shield", "盾")):
        return "armour.shield"
    if any(w in bt for w in ("waystone", "引路石", "换界石", "換界石")):
        return "map.waystone"
    if any(w in bt for w in ("tablet", "石板", "碑牌")):
        return "map.tablet"
    if any(w in bt for w in ("logbook", "探险日志", "先祖秘藏日志", "探險日誌")):
        return "map.logbook"
    if any(w in bt for w in ("barya", "巨灵之币", "巨靈之幣", "测试代币", "測試代幣")):
        return "map.barya"
    if any(w in bt for w in ("inscribed ultimatum", "最后通牒雕刻", "最後通牒雕刻")):
        return "map.ultimatum"
    return ""


def _extract_local_stats(meta_lines: list[str]) -> dict[str, Any]:
    """零延迟从剪贴板基础属性行直接计算本地武器 pDPS/eDPS/总DPS 与护甲三维。"""
    rng_re = re.compile(r"(\d+(?:\.\d+)?)\s*[-–—~]\s*(\d+(?:\.\d+)?)")
    phys_avg = ele_avg = chaos_avg = 0.0
    aps = crit = reload_time = 0.0
    armour = evasion = energy_shield = block = spirit = 0.0
    for raw_ln in meta_lines or []:
        ln = _strip_roll_ranges(raw_ln)
        if not ln:
            continue
        nums = [float(x) for x in _NUM_RE.findall(ln)]
        if re.match(r"^(?:物理伤害|物理傷害|Physical Damage)\s*[:：]", ln, re.I):
            for rm in rng_re.finditer(ln):
                phys_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:元素伤害|元素傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|闪电伤害|閃電傷害|Elemental Damage|Fire Damage|Cold Damage|Lightning Damage)\s*[:：]", ln, re.I):
            for rm in rng_re.finditer(ln):
                ele_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:混沌伤害|混沌傷害|Chaos Damage)\s*[:：]", ln, re.I):
            for rm in rng_re.finditer(ln):
                chaos_avg += (float(rm.group(1)) + float(rm.group(2))) / 2.0
        elif re.match(r"^(?:每秒攻击次数|每秒攻擊次數|攻击速度|Attacks per Second)\s*[:：]", ln, re.I) and nums:
            aps = max(aps, nums[0])
        elif re.match(r"^(?:暴击率|暴擊率|暴击几率|暴擊機率|基础暴击率|基礎暴擊率|Critical Hit Chance)\s*[:：]", ln, re.I) and nums:
            crit = max(crit, nums[0])
        elif re.match(r"^(?:装填时间|裝填時間|Reload Time)\s*[:：]", ln, re.I) and nums:
            reload_time = max(reload_time, nums[0])
        elif re.match(r"^(?:护甲|護甲|Armour)\s*[:：]", ln, re.I) and nums:
            armour = max(armour, nums[0])
        elif re.match(r"^(?:闪避值?|閃避值?|Evasion Rating|Evasion)\s*[:：]", ln, re.I) and nums:
            evasion = max(evasion, nums[0])
        elif re.match(r"^(?:能量护盾|能量護盾|Energy Shield)\s*[:：]", ln, re.I) and nums:
            energy_shield = max(energy_shield, nums[0])
        elif re.match(r"^(?:格挡几率|格擋機率|Block chance)\s*[:：]", ln, re.I) and nums:
            block = max(block, nums[0])
        elif re.match(r"^(?:精魂|Spirit)\s*[:：]", ln, re.I) and nums:
            spirit = max(spirit, nums[0])

    eff_aps = aps if aps > 0 else (round(1.0 / max(0.35, reload_time), 2) if reload_time > 0 else 0.0)
    pdps = round(phys_avg * eff_aps, 1) if (phys_avg > 0 and eff_aps > 0) else 0.0
    edps = round(ele_avg * eff_aps, 1) if (ele_avg > 0 and eff_aps > 0) else 0.0
    cdps = round(chaos_avg * eff_aps, 1) if (chaos_avg > 0 and eff_aps > 0) else 0.0
    total_dps = round(pdps + edps + cdps, 1)
    return {
        "pdps": pdps,
        "edps": edps,
        "cdps": cdps,
        "total_dps": total_dps,
        "aps": round(aps, 2),
        "reload_time": round(reload_time, 2),
        "crit": round(crit, 2),
        "armour": int(round(armour)),
        "evasion": int(round(evasion)),
        "energy_shield": int(round(energy_shield)),
        "block": round(block, 1),
        "spirit": int(round(spirit)),
    }

# 官盘 Trade2 Stat 索引 + CN/TW <-> EN 物品映射缓存（完整支持国际服英文 / 国际服汉化(繁/简中) / 腾讯国服）
_STAT_INDEX_LOADED = False
_STAT_INDEX: dict[tuple[str, str], dict[str, Any]] = {}
_STAT_COLLISIONS: dict[tuple[str, str], list[dict[str, Any]]] = {}
_STAT_SCOPED_INDEX: dict[tuple[str, str, str], dict[str, Any]] = {}
_STAT_ANY_INDEX: dict[str, dict[str, Any]] = {}
_STAT_LOOSE_INDEX: dict[str, dict[str, Any]] = {}
_STAT_TABLET_LOOSE_INDEX: dict[str, dict[str, Any]] = {}
_STAT_ID_TO_CN: dict[str, str] = {}
_MULTILINE_PREFIX_SKS: set[str] = set()

# PoE2 1.0 8 大先驱碑牌官方底材规范表（EN/CN 官盘精确底材 + 0.1~1.0 全别名）
_CANONICAL_TABLET_EN_TO_CN: dict[str, str] = {
    "Breach Tablet": "裂隙碑牌",
    "Ritual Tablet": "祭祀碑牌",
    "Delirium Tablet": "迷雾碑牌",
    "Expedition Tablet": "探险碑牌",
    "Overseer Tablet": "霸主碑牌",
    "Irradiated Tablet": "辐照碑牌",
    "Abyss Tablet": "深渊碑牌",
    "Temple Tablet": "神庙碑牌",
}
_CANONICAL_TABLET_EN_LOW: frozenset[str] = frozenset(k.lower() for k in _CANONICAL_TABLET_EN_TO_CN)
_CANONICAL_TABLET_CN_SET: frozenset[str] = frozenset(_CANONICAL_TABLET_EN_TO_CN.values())
_EN_TABLET_ALIASES: dict[str, str] = {
    "breach precursor tablet": "Breach Tablet",
    "breach tablet": "Breach Tablet",
    "ritual precursor tablet": "Ritual Tablet",
    "ritual tablet": "Ritual Tablet",
    "delirium precursor tablet": "Delirium Tablet",
    "delirium tablet": "Delirium Tablet",
    "expedition precursor tablet": "Expedition Tablet",
    "expedition tablet": "Expedition Tablet",
    "overseer precursor tablet": "Overseer Tablet",
    "overseer tablet": "Overseer Tablet",
    "irradiated precursor tablet": "Irradiated Tablet",
    "irradiated tablet": "Irradiated Tablet",
    "abyss precursor tablet": "Abyss Tablet",
    "abyssal precursor tablet": "Abyss Tablet",
    "abyss tablet": "Abyss Tablet",
    "abyssal tablet": "Abyss Tablet",
    "temple precursor tablet": "Temple Tablet",
    "vaal temple precursor tablet": "Temple Tablet",
    "vaal precursor tablet": "Temple Tablet",
    "vaal temple tablet": "Temple Tablet",
    "temple tablet": "Temple Tablet",
    "precursor tablet": "Irradiated Tablet",
}
_TABLET_IMPLICIT_STAT_TO_BASE: dict[str, tuple[str, str]] = {
    "implicit.stat_2219129443": ("Breach Tablet", "裂隙碑牌"),
    "implicit.stat_3166002380": ("Ritual Tablet", "祭祀碑牌"),
    "implicit.stat_3879011313": ("Delirium Tablet", "迷雾碑牌"),
    "implicit.stat_1714888636": ("Expedition Tablet", "探险碑牌"),
    "implicit.stat_3376302538": ("Overseer Tablet", "霸主碑牌"),
    "implicit.stat_4041853756": ("Irradiated Tablet", "辐照碑牌"),
    "implicit.stat_2369421690": ("Abyss Tablet", "深渊碑牌"),
    "implicit.stat_3035440454": ("Temple Tablet", "神庙碑牌"),
}
_TABLET_ZH_BASE_KEYS: tuple[str, ...] = ()
_ITEM_MAP_LOADED = False
_ZH_TO_EN: dict[str, str] = {}
_ZH_TO_EN_COMPACT: dict[str, str] = {}
_EN_TO_CN: dict[str, str] = {}
_CN_KNOWN_VALUES: set[str] = set()
# P0-2: 权威 1.0 官盘词典分库（严格分离 暗金 vs 底材/通货/宝石，消除跨底材同名暗金串台！）
_BASE_ZH_TO_EN: dict[str, str] = {}
_BASE_ZH_TO_EN_COMPACT: dict[str, str] = {}
_BASE_EN_TO_CN: dict[str, str] = {}
_BASE_EN_GROUP: dict[str, str] = {}
_UNIQUE_BY_PAIR: dict[tuple[str, str], dict[str, Any]] = {}
_UNIQUE_BY_ZH: dict[str, list[dict[str, Any]]] = {}
_UNIQUE_BY_EN: dict[str, list[dict[str, Any]]] = {}
_UNIQUE_EN_TO_CN: dict[str, str] = {}
_UNIQUE_AMBIGUOUS_ZH: set[str] = set()
_T2S_TABLE: dict[int, str] = {}
_GLOSSARY_PHRASES: list[tuple[str, str]] = []
_GENERIC_ITEM_CLASSES_EN: set[str] = {
    "tablet", "tablets", "waystone", "waystones", "crossbow", "crossbows", "bow", "bows",
    "spear", "spears", "quarterstaff", "quarterstaves", "sceptre", "sceptres", "wand", "wands",
    "staff", "staves", "ring", "rings", "amulet", "amulets", "belt", "belts", "jewel", "jewels",
    "flask", "flasks", "charm", "charms", "helmet", "helmets", "gloves", "boots", "body armours",
    "shields", "foci", "quivers", "relics", "currency",
}
_GENERIC_ITEM_CLASSES_ZH: set[str] = {
    "碑牌", "石板", "引路石", "换界石", "換界石", "战弩", "十字弓", "弓", "长锋", "细杖", "节杖", "权杖",
    "法杖", "长杖", "戒指", "项链", "腰带", "珠宝", "药剂", "咒符", "护符", "头盔", "手套", "鞋子",
    "胸甲", "盾牌", "法器", "箭袋", "圣物", "通货",
}
_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_INVISIBLE_AND_PUA_RE = re.compile(
    r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u00ad"
    r"\u200b-\u200f\u2028-\u202f\u2060-\u206f\ue000-\uf8ff\ufe00-\ufe0f\ufeff\ufffc]+"
)
_MARKUP_UNWRAP_RE = re.compile(r"<[a-zA-Z0-9_:(),\-\s]+>\{\{?(.*?)\}?\}")
_UNPAIRED_ANGLE_TAG_RE = re.compile(r"<[a-zA-Z][a-zA-Z0-9_:(),\-\s/\.]{0,60}>")
_UNSCALABLE_SUFFIX_RE = re.compile(
    r"\s*[-–—]\s*(?:数值不可调整|數值不可調整|不可缩放|不可縮放|unscalable(?:\s+value)?)\s*$",
    re.I,
)
_MOD_TAG_RE = re.compile(
    r"\s*[\(（](?:implicit|fractured|desecrated|enchant|crafted|rune|augmented|unmet|mutated|sanctified|"
    r"lightning|fire|cold|chaos|physical|"
    r"基底|固定|破裂|破碎|亵渎|褻瀆|渎灵|瀆靈|附魔|工艺|工藝|符文|强化|強化|已强化|已強化|圣化|聖化|锁定|鎖定|未满足|未滿足)[\)）]\s*",
    re.I,
)
# PoE2 高级说明行内数值区间，例如 "物理伤害提高 16 (15-19)%" / "附加 3 (1-3) - 37 (28-40) 闪电伤害"
_ROLL_RANGE_RE = re.compile(r"\s*[\(（]\s*[+-]?\d+(?:\.\d+)?\s*(?:[-–—~至到]\s*[+-]?\d+(?:\.\d+)?)\s*[\)）]")
_TIER_NUM_RE = re.compile(r"(?:等阶|等階|阶层|階層|阶级|階級|tier)\s*[:：]?\s*(\d+)", re.I)

# 武器/护甲/药剂/引路石的基础属性行（绝不当作可查价词缀显示，完整覆盖 EN + 简中 + 繁中，含无冒号 Requires Level N / 需要 等级 N）
_PROP_LINE_RE = re.compile(
    r"^(?:"
    r"requires\s+(?:level|str|dex|int)\b|"
    r"需要\s*(?:等级|等級|力量|敏捷|智慧|智能)\b|"
    r"(?:"
    r"requirements|requires|level|str|dex|int|sockets|item level|stack size|quality|"
    r"skill gem level|spirit gem level|support gem level|"
    r"physical damage|elemental damage|lightning damage|fire damage|cold damage|chaos damage|"
    r"critical hit chance|attacks per second|reload time|weapon range|"
    r"armour|evasion rating|energy shield|block chance|spirit|charm slots|"
    r"waystone tier|waystone drop chance|item rarity|monster pack size|pack size|monster rarity|rare monsters|monster effectiveness|magic monsters|revives available|available revives|monster level|area level|grants skill|note|"
    r"需求|需要|等级|等級|技能宝石等级|技能寶石等級|精魂宝石等级|辅助宝石等级|力量|敏捷|智慧|智能|插槽|物品等级|物品等級|堆叠数量|堆疊數量|品质|品質|"
    r"物理伤害|物理傷害|元素伤害|元素傷害|闪电伤害|閃電傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|冰冷傷害|混沌伤害|混沌傷害|"
    r"暴击率|暴擊率|暴击几率|暴擊機率|基础暴击率|基礎暴擊率|攻击速度|攻擊速度|每秒攻击次数|每秒攻擊次數|装填时间|裝填時間|武器范围|武器範圍|射程|"
    r"护甲|護甲|闪避值|閃避值|闪避|閃避|能量护盾|能量護盾|格挡几率|格擋機率|精魂|护符栏位|護符欄位|魔力消耗|充能|持续时间|持續時間|恢复|恢復|"
    r"引路石阶数|換界石階級|换界石阶级|引路石掉落几率|引路石掉落機率|引路石掉落率|换界石掉落几率|换界石掉落機率|換界石掉落几率|換界石掉落機率|換界石掉落率|"
    r"物品稀有度|怪物群规模|怪物群規模|怪物群落规模|怪物群落規模|怪物群大小|怪物稀有度|稀有怪物|怪物效能|魔法怪物|复活次数|復活次數|可用复活次数|可用復活次數|"
    r"怪物等级|怪物等級|区域等级|區域等級|赋予技能|給予技能|备注|備註"
    r")\s*(?:[:：]|$)"
    r")",
    re.I,
)

# 完整句子类说明/帮助文案/状态行/仓库标价备注（无冒号，必须单独过滤以免漏成前缀！）
_NON_MOD_SENTENCE_RE = re.compile(
    r"^(?:"
    r"right\s*click|shift\s*click|place\s+into|can\s+be\s+used\b|can\s+be\s+socketed\b|"
    r"creates\s+a\s+(?:skill|spirit|support)\s+gem\b|engraves?\s+a\b|"
    r"travel\s+to\s+this\s+map\b|hold\s+(?:ctrl|alt|shift)\b|"
    r"lasts\s+\d|consumes\s+\d|currently\s+has\s+\d|recovers\s+\d|"
    r"~(?:b/o|price)\b|"
    r"可以在|可於|可于|可以使用于|可使用于|可以使用於|可使用於|放入|放置於|放置于|可镶嵌|可鑲嵌|右键点击|右鍵點擊|按住|"
    r"制造一个.*宝石|製造一個.*寶石|刻印.*宝石|刻印.*寶石|"
    r"持续\s*\d|持續\s*\d|使用时消耗|使用時消耗|当前拥有|當前擁有|回复\s*\d+[\s\d]*(?:点)?(?:生命|魔力)"
    r")",
    re.I,
)
_NON_MOD_STATE_RE = re.compile(
    r"^(?:corrupted|unidentified|mirrored|split|sanctified|unmodifiable|cannot be traded|"
    r"已腐化|已汙染|已污染|未鉴定|未鑑定|已镜像|已複製|已分裂|已圣化|已聖化|无法修改|無法修改|无法交易|無法交易)$",
    re.I,
)


def _locate_data_file(filename: str) -> Path | None:
    """优先从当前模块目录及同级 hotfix/assets/（支持热更新覆盖全量官方词典！）查找数据文件，再回退到 PyInstaller _MEIPASS。"""
    mod_dir = Path(__file__).resolve().parent
    meipass = Path(getattr(sys, "_MEIPASS", mod_dir))
    cands: list[Path] = [
        mod_dir / filename,
        mod_dir / "assets" / filename,
        mod_dir.parent / "assets" / filename,
        meipass / "assets" / filename,
        meipass / filename,
    ]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        cands.extend([exe_dir / "assets" / filename, exe_dir / filename])
    for cand in cands:
        if cand.is_file():
            return cand
    return None


def _compact_zh_key(text: str) -> str:
    """将繁简与全角括号/空格归一化，兼容「引路石（15 阶）」/「引路石（ 15 阶）」/「換界石（階級 15）」等细微排版差异。"""
    s = (text or "").strip()
    if not s:
        return ""
    if _T2S_TABLE:
        s = s.translate(_T2S_TABLE)
    s = s.replace("（", "(").replace("）", ")").replace("：", ":").replace("·", "")
    s = re.sub(r"\s+", "", s)
    return s.lower()


def _cat_to_item_group(trade2_category: str) -> str:
    cat = (trade2_category or "").strip().lower()
    if not cat:
        return ""
    return cat.split(".", 1)[0]


def _ensure_item_map() -> None:
    global _ITEM_MAP_LOADED, _ZH_TO_EN, _ZH_TO_EN_COMPACT, _EN_TO_CN, _CN_KNOWN_VALUES
    global _BASE_ZH_TO_EN, _BASE_ZH_TO_EN_COMPACT, _BASE_EN_TO_CN, _BASE_EN_GROUP
    global _UNIQUE_BY_PAIR, _UNIQUE_BY_ZH, _UNIQUE_BY_EN, _UNIQUE_EN_TO_CN, _UNIQUE_AMBIGUOUS_ZH
    global _T2S_TABLE, _GLOSSARY_PHRASES, _TABLET_ZH_BASE_KEYS
    if _ITEM_MAP_LOADED:
        return
    _ITEM_MAP_LOADED = True

    t2s_chars: dict[str, str] = {}
    phrases_map: dict[str, str] = {}
    zm_obj: dict[str, Any] = {}
    gloss_dicts: list[dict[str, Any]] = []

    # Step 1: 先加载繁简字符表与短语表，确保后续全部紧凑键与简体化键一次到位
    p_zm = _locate_data_file("item_zh_en_map.json")
    if p_zm:
        try:
            zm_obj = json.loads(p_zm.read_text(encoding="utf-8"))
            if isinstance(zm_obj.get("t2s"), dict):
                for k, v in zm_obj["t2s"].items():
                    if len(str(k)) == 1 and len(str(v)) == 1:
                        t2s_chars[str(k)] = str(v)
        except Exception:
            zm_obj = {}

    p_gloss = _locate_data_file("poe2_t2s_glossary.json")
    if p_gloss:
        try:
            gobj = json.loads(p_gloss.read_text(encoding="utf-8"))
            cmap = gobj.get("char_map")
            if isinstance(cmap, dict):
                for k, v in cmap.items():
                    if len(str(k)) == 1 and len(str(v)) == 1:
                        t2s_chars[str(k)] = str(v)
            for p_sec in ("var_len_phrases", "equal_len_phrases"):
                pm = gobj.get(p_sec)
                if isinstance(pm, dict):
                    for pk, pv in pm.items():
                        pk_s, pv_s = str(pk or ""), str(pv or "")
                        if len(pk_s) >= 2 and pv_s and pk_s != pv_s:
                            phrases_map[pk_s] = pv_s
            for section_key in ("exact_en_basetypes", "exact_en_words"):
                sec = gobj.get(section_key)
                if isinstance(sec, dict):
                    gloss_dicts.append(sec)
        except Exception:
            pass

    if t2s_chars:
        _T2S_TABLE = str.maketrans(t2s_chars)
    if phrases_map:
        _GLOSSARY_PHRASES = sorted(phrases_map.items(), key=lambda kv: len(kv[0]), reverse=True)

    # 辅助登记函数：不覆盖更高优先级权威映射
    def _reg_base(zh: str, en: str, group: str = "", *, overwrite: bool = False) -> None:
        z = (zh or "").strip()
        e = (en or "").strip()
        if not z or not e:
            return
        sc = z.translate(_T2S_TABLE) if _T2S_TABLE else z
        ck = _compact_zh_key(sc)
        if overwrite or z not in _BASE_ZH_TO_EN:
            _BASE_ZH_TO_EN[z] = e
        if sc and (overwrite or sc not in _BASE_ZH_TO_EN):
            _BASE_ZH_TO_EN[sc] = e
        if ck and (overwrite or ck not in _BASE_ZH_TO_EN_COMPACT):
            _BASE_ZH_TO_EN_COMPACT[ck] = e
        if overwrite or z not in _ZH_TO_EN:
            _ZH_TO_EN[z] = e
        if sc and (overwrite or sc not in _ZH_TO_EN):
            _ZH_TO_EN[sc] = e
        el = e.lower()
        if overwrite or el not in _BASE_EN_TO_CN:
            _BASE_EN_TO_CN[el] = sc or z
        if overwrite or el not in _EN_TO_CN:
            _EN_TO_CN[el] = sc or z
        if group and (overwrite or el not in _BASE_EN_GROUP):
            _BASE_EN_GROUP[el] = group

    canonical_en_no_apos: dict[str, str] = {}
    official_uncut_sing = {
        "uncut skill gems": "Uncut Skill Gem",
        "uncut spirit gems": "Uncut Spirit Gem",
        "uncut support gems": "Uncut Support Gem",
    }

    # Step 2: 单一权威底座 —— 加载 assets/trade2_items_map.json（4,381 件 1.0 官盘正版数据）
    p_t2 = _locate_data_file("trade2_items_map.json")
    if p_t2:
        try:
            raw_items = json.loads(p_t2.read_text(encoding="utf-8"))
            if isinstance(raw_items, list):
                for it in raw_items:
                    if not isinstance(it, dict):
                        continue
                    en_n = str(it.get("n") or "").strip()
                    en_t = str(it.get("t") or "").strip()
                    cn = str(it.get("cn") or "").strip()
                    nc = str(it.get("nc") or "").strip()
                    tc = str(it.get("tc") or "").strip()
                    g = str(it.get("g") or "").strip().lower()
                    is_u = bool(it.get("u"))
                    if "[dnt]" in en_t.lower() or "[dnt]" in en_n.lower() or en_n == "INCOMPLETE":
                        continue
                    if en_t:
                        canonical_en_no_apos.setdefault(en_t.replace("'", "").lower(), en_t)
                    if en_n:
                        canonical_en_no_apos.setdefault(en_n.replace("'", "").lower(), en_n)

                    if not is_u:
                        if en_t and cn:
                            _reg_base(cn, en_t, g, overwrite=False)
                        elif en_t:
                            _BASE_EN_GROUP.setdefault(en_t.lower(), g)
                    else:
                        if not en_n or not en_t:
                            continue
                        rec = {"n": en_n, "t": en_t, "nc": nc, "tc": tc, "g": g}
                        _UNIQUE_BY_EN.setdefault(en_n.lower(), []).append(rec)
                        if nc:
                            ck_n = _compact_zh_key(nc)
                            if ck_n:
                                _UNIQUE_BY_ZH.setdefault(ck_n, []).append(rec)
                                if tc:
                                    ck_t = _compact_zh_key(tc)
                                    if ck_t:
                                        _UNIQUE_BY_PAIR.setdefault((ck_n, ck_t), rec)
                                _UNIQUE_BY_PAIR.setdefault((ck_n, en_t.lower()), rec)
                            _UNIQUE_EN_TO_CN.setdefault(en_n.lower(), nc)
                            _EN_TO_CN.setdefault(en_n.lower(), nc)
                        if tc and en_t:
                            _reg_base(tc, en_t, g, overwrite=False)
                        if en_n == "Pale Sovereign's Demand":
                            for _alias_zh in ("苍白王谕", "玉珀", "苍白君主的号令"):
                                _ck_al = _compact_zh_key(_alias_zh)
                                if _ck_al:
                                    _UNIQUE_BY_ZH.setdefault(_ck_al, []).append(rec)
                                    _UNIQUE_BY_PAIR.setdefault((_ck_al, en_t.lower()), rec)
                                    if tc:
                                        _UNIQUE_BY_PAIR.setdefault((_ck_al, _compact_zh_key(tc)), rec)
                            _UNIQUE_EN_TO_CN[en_n.lower()] = "苍白王谕"
                            _EN_TO_CN[en_n.lower()] = "苍白王谕"
        except Exception:
            pass

    # 计算同名跨底材冲突暗金集合（如 夜临 -> Darkness Enthroned vs Nightfall；阿兹里的蔑视 -> Atziri's Disdain vs Atziri's Contempt）
    for ck_n, recs in _UNIQUE_BY_ZH.items():
        distinct_en = {r["n"] for r in recs if r.get("n")}
        if len(distinct_en) > 1:
            _UNIQUE_AMBIGUOUS_ZH.add(ck_n)
        elif len(distinct_en) == 1:
            r0 = recs[0]
            nc0 = r0.get("nc") or ""
            if nc0 and nc0 not in _BASE_ZH_TO_EN:
                _ZH_TO_EN.setdefault(nc0, r0["n"])
                sc0 = nc0.translate(_T2S_TABLE) if _T2S_TABLE else nc0
                if sc0:
                    _ZH_TO_EN.setdefault(sc0, r0["n"])

    # Step 3: 补齐官方繁中暗金别名、国服 8 大碑牌官名、未切割宝石/秘术溶剂、及 8 项官译漂移别名
    def _reg_unique_alias(alias_zh: str, en_unique: str) -> None:
        ck_a = _compact_zh_key(alias_zh)
        if not ck_a:
            return
        recs = _UNIQUE_BY_EN.get(en_unique.lower())
        if recs:
            bucket = _UNIQUE_BY_ZH.setdefault(ck_a, [])
            existing_pairs = {(r["n"], r["t"]) for r in bucket}
            for r in recs:
                if (r["n"], r["t"]) not in existing_pairs:
                    bucket.append(r)
                    existing_pairs.add((r["n"], r["t"]))
                    ck_t = _compact_zh_key(r.get("tc") or "")
                    if ck_t:
                        _UNIQUE_BY_PAIR.setdefault((ck_a, ck_t), r)
                    _UNIQUE_BY_PAIR.setdefault((ck_a, r["t"].lower()), r)
        if alias_zh not in _BASE_ZH_TO_EN:
            _ZH_TO_EN.setdefault(alias_zh, en_unique)
            sc_a = alias_zh.translate(_T2S_TABLE) if _T2S_TABLE else alias_zh
            if sc_a:
                _ZH_TO_EN.setdefault(sc_a, en_unique)

    tw_unique_aliases: dict[str, str] = {
        "星芒": "Astramentis",
        "均衡之符": "Astramentis",
        "獨創": "Ingenuity",
        "独创": "Ingenuity",
        "奇思妙想": "Ingenuity",
        "夢境碎片": "Dream Fragments",
        "梦境碎片": "Dream Fragments",
        "梦语之痕": "Dream Fragments",
        "獵首": "Headhunter",
        "猎首": "Headhunter",
        "時空之物": "Temporalis",
        "时空之物": "Temporalis",
        "時空之肌": "Temporalis",
        "时空之肌": "Temporalis",
        "智行之手": "Hand of Wisdom and Action",
        "卡蘭德之觸": "Kalandra's Touch",
        "卡兰德之触": "Kalandra's Touch",
        "無盡之衣": "Tabula Rasa",
        "无尽之衣": "Tabula Rasa",
        "悉妮蔻拉之志": "Hinekora's Will",
    }
    for u_zh, u_en in tw_unique_aliases.items():
        _reg_unique_alias(u_zh, u_en)

    # 国服 8 大碑牌官名 + 繁中 + 民间石板名 + 常见官译别名
    tw_sc_base_aliases: list[tuple[str, str, str]] = [
        # 8 大碑牌（完整覆盖 0.1~1.0 国服官译 / 台服繁中 / zh_cn_full 石板译名）
        ("裂隙碑牌", "Breach Tablet", "map"),
        ("裂痕碑牌", "Breach Tablet", "map"),
        ("裂隙先驱碑牌", "Breach Tablet", "map"),
        ("裂隙先驱石板", "Breach Tablet", "map"),
        ("裂痕先驱碑牌", "Breach Tablet", "map"),
        ("裂痕先驱石板", "Breach Tablet", "map"),
        ("裂隙石板", "Breach Tablet", "map"),
        ("裂痕石板", "Breach Tablet", "map"),
        ("祭祀碑牌", "Ritual Tablet", "map"),
        ("儀式碑牌", "Ritual Tablet", "map"),
        ("仪式碑牌", "Ritual Tablet", "map"),
        ("祭祀先驱碑牌", "Ritual Tablet", "map"),
        ("祭祀先驱石板", "Ritual Tablet", "map"),
        ("祭祀石板", "Ritual Tablet", "map"),
        ("仪式先驱碑牌", "Ritual Tablet", "map"),
        ("仪式先驱石板", "Ritual Tablet", "map"),
        ("仪式石板", "Ritual Tablet", "map"),
        ("驱灵仪式石板", "Ritual Tablet", "map"),
        ("驱灵仪式碑牌", "Ritual Tablet", "map"),
        ("驱灵仪式先驱碑牌", "Ritual Tablet", "map"),
        ("驱灵先驱碑牌", "Ritual Tablet", "map"),
        ("驱灵碑牌", "Ritual Tablet", "map"),
        ("驱灵石板", "Ritual Tablet", "map"),
        ("迷雾碑牌", "Delirium Tablet", "map"),
        ("迷霧碑牌", "Delirium Tablet", "map"),
        ("譫妄碑牌", "Delirium Tablet", "map"),
        ("谵妄碑牌", "Delirium Tablet", "map"),
        ("谵妄先驱碑牌", "Delirium Tablet", "map"),
        ("谵妄先驱石板", "Delirium Tablet", "map"),
        ("谵妄石板", "Delirium Tablet", "map"),
        ("迷雾先驱碑牌", "Delirium Tablet", "map"),
        ("迷雾先驱石板", "Delirium Tablet", "map"),
        ("惊悸先驱碑牌", "Delirium Tablet", "map"),
        ("惊悸碑牌", "Delirium Tablet", "map"),
        ("惊悸石板", "Delirium Tablet", "map"),
        ("迷雾石板", "Delirium Tablet", "map"),
        ("惊悸迷雾石板", "Delirium Tablet", "map"),
        ("惊悸迷雾碑牌", "Delirium Tablet", "map"),
        ("惊悸迷雾先驱碑牌", "Delirium Tablet", "map"),
        ("探险碑牌", "Expedition Tablet", "map"),
        ("探險碑牌", "Expedition Tablet", "map"),
        ("探险先驱碑牌", "Expedition Tablet", "map"),
        ("探险先驱石板", "Expedition Tablet", "map"),
        ("探险石板", "Expedition Tablet", "map"),
        ("先祖石板", "Expedition Tablet", "map"),
        ("先祖碑牌", "Expedition Tablet", "map"),
        ("先祖先驱碑牌", "Expedition Tablet", "map"),
        ("先祖秘藏石板", "Expedition Tablet", "map"),
        ("先祖秘藏碑牌", "Expedition Tablet", "map"),
        ("先祖秘藏先驱碑牌", "Expedition Tablet", "map"),
        ("霸主碑牌", "Overseer Tablet", "map"),
        ("霸主先驱碑牌", "Overseer Tablet", "map"),
        ("霸主先驱石板", "Overseer Tablet", "map"),
        ("總督碑牌", "Overseer Tablet", "map"),
        ("总督碑牌", "Overseer Tablet", "map"),
        ("总督先驱碑牌", "Overseer Tablet", "map"),
        ("总督先驱石板", "Overseer Tablet", "map"),
        ("总督石板", "Overseer Tablet", "map"),
        ("首领石板", "Overseer Tablet", "map"),
        ("首领碑牌", "Overseer Tablet", "map"),
        ("首领先驱碑牌", "Overseer Tablet", "map"),
        ("霸主石板", "Overseer Tablet", "map"),
        ("辐照碑牌", "Irradiated Tablet", "map"),
        ("輻照碑牌", "Irradiated Tablet", "map"),
        ("辐照先驱碑牌", "Irradiated Tablet", "map"),
        ("辐照先驱石板", "Irradiated Tablet", "map"),
        ("辐照石板", "Irradiated Tablet", "map"),
        ("先驱石板", "Irradiated Tablet", "map"),
        ("先驱碑牌", "Irradiated Tablet", "map"),
        ("先驅碑牌", "Irradiated Tablet", "map"),
        ("能量辐照石板", "Irradiated Tablet", "map"),
        ("能量辐照碑牌", "Irradiated Tablet", "map"),
        ("能量辐照先驱碑牌", "Irradiated Tablet", "map"),
        ("深渊碑牌", "Abyss Tablet", "map"),
        ("深淵碑牌", "Abyss Tablet", "map"),
        ("深渊先驱碑牌", "Abyss Tablet", "map"),
        ("深渊先驱石板", "Abyss Tablet", "map"),
        ("深渊石板", "Abyss Tablet", "map"),
        ("神庙碑牌", "Temple Tablet", "map"),
        ("神廟碑牌", "Temple Tablet", "map"),
        ("神庙先驱碑牌", "Temple Tablet", "map"),
        ("神庙先驱石板", "Temple Tablet", "map"),
        ("瓦尔神庙石板", "Temple Tablet", "map"),
        ("瓦尔神庙碑牌", "Temple Tablet", "map"),
        ("瓦尔神庙先驱碑牌", "Temple Tablet", "map"),
        ("瓦尔碑牌", "Temple Tablet", "map"),
        ("瓦尔石板", "Temple Tablet", "map"),
        ("神庙石板", "Temple Tablet", "map"),
        # 未切割宝石 & 秘术溶剂（严禁复数 Gems！）
        ("未切割的技能宝石", "Uncut Skill Gem", "gem"),
        ("未切割的技能寶石", "Uncut Skill Gem", "gem"),
        ("未雕刻技能宝石", "Uncut Skill Gem", "gem"),
        ("未切割的精魂宝石", "Uncut Spirit Gem", "gem"),
        ("未切割的精魂寶石", "Uncut Spirit Gem", "gem"),
        ("未雕刻精魂宝石", "Uncut Spirit Gem", "gem"),
        ("未切割的辅助宝石", "Uncut Support Gem", "gem"),
        ("未切割的輔助寶石", "Uncut Support Gem", "gem"),
        ("未雕刻辅助宝石", "Uncut Support Gem", "gem"),
        ("秘术溶剂", "Thaumaturgic Flux", "currency"),
        ("秘術溶劑", "Thaumaturgic Flux", "currency"),
        # 8 项官译/市集库别名 + 常见底材别名
        ("叉戟长矛", "Pronged Spear", "weapon"),
        ("翔鹰魔偶", "Hawk Idol", "currency"),
        ("翔鹰雕像", "Hawk Idol", "currency"),
        ("花豹魔偶", "Panther Idol", "currency"),
        ("花豹雕像", "Panther Idol", "currency"),
        ("白鼬魔偶", "Stoat Idol", "currency"),
        ("白鼬雕像", "Stoat Idol", "currency"),
        ("泽洛克的克制", "Zarokh's Refrain", "gem"),
        ("扎洛卡的克制", "Zarokh's Refrain", "gem"),
        ("奥尔罗斯的傲慢", "Olroth's Hubris", "gem"),
        ("欧罗什的傲慢", "Olroth's Hubris", "gem"),
        ("卡莉莎的渐强", "Kalisa's Crescendo", "gem"),
        ("卡莉莎的强音", "Kalisa's Crescendo", "gem"),
        ("海尔宾姆的躲藏", "Helbrym's Hide", "gem"),
        ("赫尔布林的隐瞒", "Helbrym's Hide", "gem"),
        ("塔赫亚的照顾", "Tawhoa's Tending", "gem"),
        ("塔赫亚的照料", "Tawhoa's Tending", "gem"),
        ("巨灵之币", "Djinn Barya", "map"),
        ("巨靈之幣", "Djinn Barya", "map"),
        ("最后通牒雕刻", "Inscribed Ultimatum", "map"),
        ("最後通牒雕刻", "Inscribed Ultimatum", "map"),
        ("探险日志", "Expedition Logbook", "map"),
        ("先祖秘藏日志", "Expedition Logbook", "map"),
    ]
    for z_a, e_a, g_a in tw_sc_base_aliases:
        _reg_base(z_a, e_a, g_a, overwrite=False)

    # 预构建按长度降序排列的中文碑牌底材键（优先匹配具体碑牌，最后才匹配泛称 先驱碑牌/先驱石板）
    _tab_zh_set: set[str] = set()
    for z_a, e_a, _ in tw_sc_base_aliases:
        if e_a in _CANONICAL_TABLET_EN_TO_CN:
            sc_a = z_a.translate(_T2S_TABLE) if _T2S_TABLE else z_a
            if sc_a and sc_a not in _GENERIC_ITEM_CLASSES_ZH:
                _tab_zh_set.add(sc_a)
    _TABLET_ZH_BASE_KEYS = tuple(
        sorted(
            _tab_zh_set,
            key=lambda x: (x in ("先驱碑牌", "先驱石板"), -len(x), x),
        )
    )

    for t_num in range(1, 17):
        en_ws = f"Waystone (Tier {t_num})"
        for alias in (
            f"引路石（{t_num} 阶）",
            f"引路石（ {t_num} 阶）",
            f"引路石({t_num}阶)",
            f"換界石（階級 {t_num}）",
            f"换界石（阶级 {t_num}）",
        ):
            _reg_base(alias, en_ws, "map", overwrite=False)

    for lv in range(1, 21):
        for cn_pref, en_pref, grp in (
            ("未切割的技能宝石", "Uncut Skill Gem", "gem"),
            ("未雕刻技能宝石", "Uncut Skill Gem", "gem"),
            ("未切割的精魂宝石", "Uncut Spirit Gem", "gem"),
            ("未雕刻精魂宝石", "Uncut Spirit Gem", "gem"),
            ("未切割的辅助宝石", "Uncut Support Gem", "gem"),
            ("未雕刻辅助宝石", "Uncut Support Gem", "gem"),
            ("秘术溶剂", "Thaumaturgic Flux", "currency"),
        ):
            en_lv = f"{en_pref} (Level {lv})"
            _reg_base(f"{cn_pref}（等级 {lv}）", en_lv, grp, overwrite=False)
            _reg_base(f"{cn_pref}（等级{lv}）", en_lv, grp, overwrite=False)

    # Step 4: 叠加补充 item_zh_en_map.json 与 poe2_t2s_glossary.json（绝不覆盖官盘正版表，且自动修复缺撇号/复数错译！）
    def _repair_supp_en(en_val: str) -> str:
        e = (en_val or "").strip()
        if not e:
            return ""
        el = e.lower()
        if el in official_uncut_sing:
            return official_uncut_sing[el]
        no_ap = el.replace("'", "")
        if no_ap in canonical_en_no_apos:
            return canonical_en_no_apos[no_ap]
        return e

    if isinstance(zm_obj.get("zh_to_en"), dict):
        for k_raw, v_raw in zm_obj["zh_to_en"].items():
            k = str(k_raw or "").strip()
            v = _repair_supp_en(str(v_raw or ""))
            if not k or not v:
                continue
            ck = _compact_zh_key(k)
            if ck in _UNIQUE_AMBIGUOUS_ZH:
                continue
            if v.lower() in _UNIQUE_BY_EN:
                _reg_unique_alias(k, v)
            else:
                if ck not in _BASE_ZH_TO_EN_COMPACT and k not in _ZH_TO_EN:
                    _reg_base(k, v, overwrite=False)

    if isinstance(zm_obj.get("en_to_cn"), dict):
        for k_raw, v_raw in zm_obj["en_to_cn"].items():
            e = _repair_supp_en(str(k_raw or ""))
            c = str(v_raw or "").strip()
            if e and c:
                _EN_TO_CN.setdefault(e.lower(), c)
                if e.lower() not in _UNIQUE_BY_EN:
                    _BASE_EN_TO_CN.setdefault(e.lower(), c)

    # 两轮反向索引 poe2_t2s_glossary.json：仅补充缺失条目，繁中暗金名同步注入 _UNIQUE_BY_ZH
    for pass_cased in (True, False):
        for sec in gloss_dicts:
            for en_raw, cn_raw in sec.items():
                en = _repair_supp_en(str(en_raw or ""))
                cn = str(cn_raw or "").strip()
                if not en or not cn:
                    continue
                is_cased = any(ch.isupper() for ch in en)
                if pass_cased and not is_cased:
                    continue
                if not pass_cased and is_cased:
                    continue
                ck = _compact_zh_key(cn)
                if ck in _UNIQUE_AMBIGUOUS_ZH:
                    continue
                if en.lower() in _UNIQUE_BY_EN:
                    _reg_unique_alias(cn, en)
                else:
                    if ck not in _BASE_ZH_TO_EN_COMPACT and cn not in _ZH_TO_EN:
                        _reg_base(cn, en, overwrite=False)
                _EN_TO_CN.setdefault(en.lower(), cn)

    # 同步索引简体化键与去空格紧凑键（优先保留官盘正版 & 带大写的官方英文名）
    for k, en in list(_ZH_TO_EN.items()):
        sc_k = k.translate(_T2S_TABLE) if _T2S_TABLE else k
        if sc_k and sc_k not in _ZH_TO_EN:
            _ZH_TO_EN[sc_k] = en
        ck = _compact_zh_key(k)
        if ck:
            prev_en = _ZH_TO_EN_COMPACT.get(ck)
            if prev_en is None or (not any(c.isupper() for c in prev_en) and any(c.isupper() for c in en)):
                _ZH_TO_EN_COMPACT[ck] = en

    _CN_KNOWN_VALUES = set(_EN_TO_CN.values()) | set(_BASE_EN_TO_CN.values()) | set(_UNIQUE_EN_TO_CN.values())


def _lookup_base_zh_to_en(text: str) -> str:
    """在权威底材/通货/宝石字典中查找官方英文名（绝不误命中暗金名）。"""
    _ensure_item_map()
    s = (text or "").strip()
    if not s:
        return ""
    en = _BASE_ZH_TO_EN.get(s)
    if en:
        return en
    sc = _to_sc(s)
    en = _BASE_ZH_TO_EN.get(sc)
    if en:
        return en
    ck = _compact_zh_key(sc)
    return _BASE_ZH_TO_EN_COMPACT.get(ck, "")


def _lookup_zh_to_en(text: str) -> str:
    """精确 + 繁转简 + 紧凑排版归一化查找官方英文名（优先底材/通货表，再回退全量表）。"""
    _ensure_item_map()
    s = (text or "").strip()
    if not s:
        return ""
    en = _lookup_base_zh_to_en(s)
    if en:
        return en
    en = _ZH_TO_EN.get(s)
    if en:
        return en
    sc = _to_sc(s)
    en = _ZH_TO_EN.get(sc)
    if en:
        return en
    ck = _compact_zh_key(sc)
    return _ZH_TO_EN_COMPACT.get(ck, "")


def resolve_unique_for_realm(
    raw_name: str,
    raw_base: str,
    target_realm: str,
    trade2_category: str = "",
    market_items: list[dict[str, Any]] | None = None,
) -> tuple[str, str, bool]:
    """按 (暗金名, 底材名) 二元组 + 部位分组精确消歧暗金译名，彻底消灭夜临/阿兹里的蔑视等跨底材串台！
    返回 (q_name, q_base, name_resolved)。
    """
    _ensure_item_map()
    rn = (raw_name or "").strip()
    rb = (raw_base or "").strip()
    grp = _cat_to_item_group(trade2_category)

    # 先把底材转到目标区服
    q_base, _ = translate_item_text_for_realm(rb, target_realm, market_items, base_only=True) if rb else ("", False)
    en_base = rb if (rb and not re.search(r"[\u4e00-\u9fff]", rb)) else (_lookup_base_zh_to_en(rb) if rb else "")

    if not rn:
        return "", q_base, False

    has_zh_name = bool(re.search(r"[\u4e00-\u9fff]", rn))

    if target_realm != "cn":
        if not has_zh_name:
            return rn, q_base or en_base, True
        ck_n = _compact_zh_key(rn)
        ck_b = _compact_zh_key(rb)
        # 1) (name_zh, base_zh) / (name_zh, base_en) 精确二元组消歧
        hit = _UNIQUE_BY_PAIR.get((ck_n, ck_b)) if ck_b else None
        if not hit and en_base:
            hit = _UNIQUE_BY_PAIR.get((ck_n, en_base.lower()))
        if hit:
            return hit["n"], q_base or hit["t"], True

        # 2) 按候选取样 + 部位分组消歧（兼容底材异译，如「阿兹里的蔑视」+「叉戟长矛」+ weapon.spear -> Atziri's Contempt）
        cands = _UNIQUE_BY_ZH.get(ck_n) or []
        if cands:
            filtered = cands
            if en_base:
                by_b = [r for r in filtered if r["t"].lower() == en_base.lower()]
                if by_b:
                    filtered = by_b
            if grp and len({r["n"] for r in filtered}) > 1:
                by_g = [r for r in filtered if r.get("g") == grp]
                if by_g:
                    filtered = by_g
            distinct_names = {r["n"] for r in filtered}
            if len(distinct_names) == 1:
                chosen = filtered[0]
                return chosen["n"], q_base or chosen["t"], True
            # 若仍存在多个同名暗金且无法凭底材/部位消歧，绝不猜错！
            return "", q_base, False

        # 3) 仅在非冲突且非底材时回退全表 / 市集表
        if ck_n not in _UNIQUE_AMBIGUOUS_ZH:
            en_fb = _ZH_TO_EN.get(rn) or _ZH_TO_EN.get(_to_sc(rn)) or _ZH_TO_EN_COMPACT.get(ck_n) or ""
            if en_fb and en_fb.lower() != (en_base or "").lower():
                return en_fb, q_base, True
        return "", q_base, False
    else:
        # 腾讯国服 CN
        if not has_zh_name:
            cands = _UNIQUE_BY_EN.get(rn.lower()) or []
            if cands:
                filtered = cands
                if en_base:
                    by_b = [r for r in filtered if r["t"].lower() == en_base.lower()]
                    if by_b:
                        filtered = by_b
                if grp and len({r["nc"] for r in filtered if r.get("nc")}) > 1:
                    by_g = [r for r in filtered if r.get("g") == grp]
                    if by_g:
                        filtered = by_g
                chosen = filtered[0]
                if chosen.get("nc"):
                    return chosen["nc"], q_base or chosen.get("tc") or "", True
            cn_fb = _UNIQUE_EN_TO_CN.get(rn.lower()) or _EN_TO_CN.get(rn.lower()) or ""
            return cn_fb, q_base, bool(cn_fb)
        # 已有中文暗金名：若在繁简/官译表中命中官方国服名则标准化，否则保留简体中文直接查国服
        ck_n = _compact_zh_key(rn)
        ck_b = _compact_zh_key(rb)
        hit = _UNIQUE_BY_PAIR.get((ck_n, ck_b)) if ck_b else None
        if not hit and en_base:
            hit = _UNIQUE_BY_PAIR.get((ck_n, en_base.lower()))
        if not hit:
            cands = _UNIQUE_BY_ZH.get(ck_n) or []
            if cands:
                filtered = [r for r in cands if (not grp or r.get("g") == grp)] or cands
                if len({r["nc"] for r in filtered if r.get("nc")}) == 1:
                    hit = filtered[0]
        if hit and hit.get("nc"):
            return hit["nc"], q_base or hit.get("tc") or "", True
        sc = _to_sc(rn)
        return sc, q_base, bool(sc)


def _to_sc(text: str) -> str:
    """将繁体中文字符归一化为简体中文，便于繁中/汉化国际服客户端精准查表。"""
    _ensure_item_map()
    if not text or not _T2S_TABLE:
        return text or ""
    return text.translate(_T2S_TABLE)


def translate_item_text_for_realm(
    text: str,
    target_realm: str,
    market_items: list[dict[str, Any]] | None = None,
    *,
    base_only: bool = False,
) -> tuple[str, bool]:
    """将物品名或底材名按目标区服转换为官方 Trade2 可识别语言（国际服->英文，国服->简体中文）。"""
    _ensure_item_map()
    s = (text or "").strip()
    if not s:
        return "", False
    has_zh = bool(re.search(r"[\u4e00-\u9fff]", s))
    if target_realm != "cn":
        # 国际服 pathofexile.com 必须传英文（同时将 0.1~0.2 的 `<X> Precursor Tablet` 规范为 1.0 官方 `<X> Tablet`）
        if not has_zh:
            canon_tab = _EN_TABLET_ALIASES.get(s.lower())
            if canon_tab:
                return canon_tab, (canon_tab != s)
            return s, False
        sc = _to_sc(s)
        en = _lookup_base_zh_to_en(s) if base_only else _lookup_zh_to_en(s)
        if not en and market_items:
            ck = _compact_zh_key(sc)
            for it in market_items:
                cn_m = str(it.get("name_cn") or "").strip()
                if cn_m and (cn_m == s or cn_m == sc or _compact_zh_key(cn_m) == ck):
                    en = str(it.get("name_en") or "").strip()
                    if en:
                        break
        if en:
            canon_tab = _EN_TABLET_ALIASES.get(en.lower())
            return (canon_tab or en), True
        return "", False
    else:
        # 腾讯国服 poe.game.qq.com 必须传简体中文
        if has_zh:
            sc = _to_sc(s)
            if s in _CN_KNOWN_VALUES:
                return s, False
            if sc in _CN_KNOWN_VALUES:
                return sc, False
            en = _lookup_base_zh_to_en(s) if base_only else _lookup_zh_to_en(s)
            if en:
                cn_official = (_BASE_EN_TO_CN.get(en.lower()) if base_only else _EN_TO_CN.get(en.lower())) or _EN_TO_CN.get(en.lower())
                if cn_official:
                    return cn_official, (cn_official != s)
            return sc, False
        canon_tab_en = _EN_TABLET_ALIASES.get(s.lower()) or s
        cn = (
            (_BASE_EN_TO_CN.get(canon_tab_en.lower()) if base_only else _EN_TO_CN.get(canon_tab_en.lower()))
            or _EN_TO_CN.get(canon_tab_en.lower())
            or _CANONICAL_TABLET_EN_TO_CN.get(canon_tab_en)
        )
        if not cn and market_items:
            sl = canon_tab_en.lower()
            for it in market_items:
                if str(it.get("name_en") or "").strip().lower() == sl:
                    cn = str(it.get("name_cn") or "").strip()
                    if cn:
                        break
        if cn:
            return cn, True
        return "", False


def _strip_roll_ranges(text: str) -> str:
    """剔除 PoE2 高级说明里的区间括号 (15-19)、`— 数值不可调整`、行内图标隐藏字符/超链接标签与补丁标，还原简洁干净的单条词缀文本。"""
    s = _INVISIBLE_AND_PUA_RE.sub("", text or "")
    s = _MARKUP_UNWRAP_RE.sub(r"\1", s)
    s = _UNPAIRED_ANGLE_TAG_RE.sub(" ", s)
    s = _UNSCALABLE_SUFFIX_RE.sub("", s)
    s = _ROLL_RANGE_RE.sub("", s)
    s = _MOD_TAG_RE.sub(" ", s)
    s = _PATCH_CSD_BADGE_RE.sub(" ", s)
    for _ in range(2):
        s2 = _PATCH_MOD_TRAILING_BRACKET_RE.sub("", s)
        if s2 == s:
            break
        s = s2
    s = _BRACKET_PIPE_RE.sub(r"\1", s)
    s = _UNSCALABLE_SUFFIX_RE.sub("", s)
    s = re.sub(r"\s*%", "%", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _parse_mod_header(line: str) -> dict[str, Any] | None:
    """解析 PoE2 高级词缀说明头，例如：
    - `{ 基底词缀 }` / `{ Implicit Modifier }` / `{ 固定詞綴 }`
    - `{ 破碎的 前缀属性 "捕捉的" (等阶: 8) — 伤害, 元素, 闪电, 攻击 }`
    - `{ 前缀属性 "侍从的" (等阶: 8) — 伤害, 物理, 攻击 }`
    - `{ Suffix Modifier "of the Tempest" (Tier: 2) — Resistance, Lightning }`
    """
    s = (line or "").strip()
    if not (s.startswith("{") and s.endswith("}")):
        return None
    inner = s[1:-1].strip()
    low = inner.lower()
    kind = "explicit"
    affix = ""
    if "基底" in inner or "固定" in inner or "implicit" in low:
        kind = "implicit"
        affix = "基"
    elif "附魔" in inner or "enchant" in low:
        kind = "enchant"
        affix = "附"
    elif "符文" in inner or "rune" in low:
        kind = "rune"
        affix = "符"
    elif "破碎" in inner or "破裂" in inner or "fractured" in low:
        kind = "fractured"
    elif "亵渎" in inner or "褻瀆" in inner or "渎灵" in inner or "瀆靈" in inner or "desecrated" in low:
        kind = "desecrated"
    elif "工艺" in inner or "工藝" in inner or "crafted" in low:
        kind = "crafted"

    if "前缀" in inner or "前綴" in inner or "prefix" in low:
        affix = "前"
    elif "后缀" in inner or "後綴" in inner or "suffix" in low:
        affix = "后"

    m_t = _TIER_NUM_RE.search(inner)
    tier = int(m_t.group(1)) if m_t else None
    return {"kind": kind, "affix": affix, "tier": tier}


_BRACKET_PIPE_RE = re.compile(r"\[[^\]|]+\|([^\]]+)\]")
_BRACKET_SIMPLE_RE = re.compile(r"\[([^\]]+)\]")


def _clean_poe_markup(text: str) -> str:
    """清除 PoE2 官方 Trade2 词缀里的富文本方括号（如 [Fire|Fire] / [Projectile] / <tag>{...}）。"""
    s = str(text or "")
    if not s:
        return ""
    s = _MARKUP_UNWRAP_RE.sub(r"\1", s)
    s = _BRACKET_PIPE_RE.sub(r"\1", s)
    s = _BRACKET_SIMPLE_RE.sub(r"\1", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _translate_trade_mod_text(raw_text: str, stat_hash: str = "", *, is_cn: bool = False) -> str:
    """将 Trade2 返回的词缀文本（含 [Fire|Fire] 标记）精准转译为干净中文并保留精确数值。"""
    clean = _strip_roll_ranges(_clean_poe_markup(raw_text))
    if not clean:
        return ""
    if is_cn and re.search(r"[\u4e00-\u9fff]", clean) and not re.search(r"[A-Za-z]{4,}", clean):
        return clean
    _ensure_stat_index()
    sid = stat_hash[5:] if stat_hash.startswith("stat.") else stat_hash
    tpl = _STAT_ID_TO_CN.get(sid) if sid else ""
    if tpl:
        nums = _NUM_RE.findall(clean)
        if "#" in tpl and nums:
            out_tpl = tpl.replace("\n", " · ")
            idx_n = 0
            def _sub_num(_m: re.Match[str]) -> str:
                nonlocal idx_n
                if idx_n < len(nums):
                    val = nums[idx_n]
                    idx_n += 1
                    return val.lstrip("+") if _m.start() > 0 and out_tpl[_m.start() - 1] == "+" else val
                return "#"
            rendered = re.sub(r"#", _sub_num, out_tpl)
            if "#" not in rendered:
                return rendered
        elif "#" not in tpl:
            return tpl.replace("\n", " · ")
    return translate_mod_quick(clean) if not is_cn else clean


def _infer_affix_type(zh: str, raw: str, trade2_category: str = "") -> str:
    """当剪贴板未含高级说明头（普通 Ctrl+C）时，基于 PoE2 1.0 词缀归属规则推断前/后缀以便有序排列。"""
    blob = f"{zh} {raw}".lower()
    cat = (trade2_category or "").lower()
    # 明确前缀
    if any(k in blob for k in (
        "附加", "adds ", "物理伤害提高", "increased physical damage", "法术伤害", "spell damage",
        "攻击元素伤害", "elemental damage with attacks", "最大生命", "生命上限", "maximum life",
        "最大魔力", "魔力上限", "maximum mana", "最大能量护盾", "能量护盾上限", "maximum energy shield", "能量护盾提高",
        "increased energy shield", "护甲提高", "increased armour", "闪避值提高", "increased evasion",
        "移动速度", "movement speed", "精魂", "spirit", "照亮范围", "light radius",
        "护甲值", "闪避值", "增益效果", "获得额外", "as extra",
    )):
        return "前"
    # 明确后缀
    if any(k in blob for k in (
        "攻击速度", "attack speed", "施法速度", "cast speed",
        "暴击几率", "暴击率", "critical hit chance", "暴击伤害", "critical damage",
        "元素抗性", "火焰抗性", "冰霜抗性", "冰冷抗性", "闪电抗性", "混沌抗性", "resistance",
        "力量", "敏捷", "智慧", "所有属性", "全属性", "strength", "dexterity", "intelligence", "all attributes",
        "命中值", "accuracy", "回复速率", "每秒回复", "regeneration", "regenerate",
        "眩晕门槛", "stun threshold", "击杀", "on kill", "药剂充能", "flask charges",
        "额外发射", "additional arrow", "additional projectile", "咒符栏", "护符栏", "charm slot",
    )):
        return "后"
    if any(k in blob for k in ("技能等级", "技能的等级", "技能宝石等级", "level of all")):
        if any(k in blob for k in ("法术", "spell")) and cat in ("weapon.wand", "weapon.staff", "armour.focus"):
            return "前"
        return "后" if (cat.startswith("weapon.") or cat in ("armour.gloves", "armour.focus", "armour.quiver", "accessory.amulet")) else "前"
    return ""


def _sort_parsed_explicits(explicits: list[dict[str, Any]]) -> None:
    """按 PoE2 标准装备阅读顺序排序词缀：破裂 → 前缀(T1→T9) → 后缀(T1→T9) → 其他显式 → 亵渎 → 工艺。"""
    def _key(m: dict[str, Any]) -> tuple[int, int, int]:
        kind = str(m.get("kind") or "explicit")
        affix = str(m.get("affix") or "")
        t_raw = m.get("tier")
        t_num = int(t_raw) if isinstance(t_raw, int) and t_raw > 0 else 99
        aff_ord = 0 if affix == "前" else (1 if affix == "后" else 2)
        if kind == "fractured":
            return (0, aff_ord, t_num)
        if kind == "explicit":
            if affix == "前":
                return (1, 0, t_num)
            if affix == "后":
                return (2, 0, t_num)
            return (3, 0, t_num)
        if kind == "desecrated":
            return (4, aff_ord, t_num)
        if kind == "crafted":
            return (5, aff_ord, t_num)
        return (6, aff_ord, t_num)
    explicits.sort(key=_key)


def _extract_listing_item_card(item_obj: dict[str, Any], *, is_cn: bool = False) -> dict[str, Any]:
    """从 Trade2 /fetch 返回的 item 对象中提取完整结构化装备对比卡片（修复 dict 原始串喷出并按前/后缀+T级排序）。"""
    ext = item_obj.get("extended") or {}
    frame_type = int(item_obj.get("frameType") or 0)
    rarity_map = {0: "normal", 1: "magic", 2: "rare", 3: "unique", 4: "gem", 5: "currency", 9: "unique"}
    rarity_cls = rarity_map.get(frame_type, "normal")

    props_summary: list[dict[str, str]] = []
    for k_ext, lbl in (
        ("dps", "总DPS"),
        ("pdps", "物DPS"),
        ("edps", "元DPS"),
        ("ar", "护甲"),
        ("ev", "闪避"),
        ("es", "护盾"),
        ("ward", "结界"),
        ("block", "格挡"),
    ):
        v = ext.get(k_ext)
        if v is not None:
            try:
                fv = float(v)
            except Exception:
                fv = 0.0
            if fv > 0:
                v_str = str(int(round(fv)) if fv >= 10 else round(fv, 1))
                if k_ext == "block":
                    v_str += "%"
                props_summary.append({"k": lbl, "v": v_str})

    it_qual = 0
    it_spirit = 0
    waystone_props: dict[str, int] = {}
    prop_extras: list[str] = []
    for prop in (item_obj.get("properties") or []):
        pname = _clean_poe_markup(str(prop.get("name") or "")).strip()
        pvals = prop.get("values") or []
        pval = str(pvals[0][0]) if pvals and isinstance(pvals[0], list) and pvals[0] else ""
        if not pval:
            continue
        pl = pname.lower()
        ptype = prop.get("type")
        nums_p = _NUM_RE.findall(pval)
        if "quality" in pl or "品质" in pl or "品質" in pl:
            if nums_p:
                it_qual = int(abs(float(nums_p[0])))
        elif "spirit" in pl or "精魂" in pl:
            if nums_p:
                it_spirit = int(abs(float(nums_p[0])))
            props_summary.append({"k": "精魂", "v": pval})
        elif "item rarity" in pl or "物品稀有度" in pl or ptype == 3:
            if nums_p:
                waystone_props["iir"] = int(abs(float(nums_p[0])))
            props_summary.append({"k": "稀有度", "v": pval})
        elif "pack size" in pl or "怪物群规模" in pl or "怪物群規模" in pl or "怪物群落规模" in pl or "怪物群大小" in pl or ptype == 4:
            if nums_p:
                waystone_props["packsize"] = int(abs(float(nums_p[0])))
            props_summary.append({"k": "群规模", "v": pval})
        elif "monster rarity" in pl or "rare monsters" in pl or "怪物稀有度" in pl or "稀有怪物" in pl or ptype == 103:
            if nums_p:
                waystone_props["rare_monsters"] = int(abs(float(nums_p[0])))
            props_summary.append({"k": "怪稀有", "v": pval})
        elif "waystone drop chance" in pl or "引路石掉落" in pl or "换界石掉落" in pl or "換界石掉落" in pl or ptype == 66:
            if nums_p:
                waystone_props["drop_chance"] = int(abs(float(nums_p[0])))
            props_summary.append({"k": "掉率", "v": pval})
        elif "monster effectiveness" in pl or "magic monsters" in pl or "怪物效能" in pl or "魔法怪物" in pl:
            if nums_p:
                waystone_props["magic_monsters"] = int(abs(float(nums_p[0])))
            props_summary.append({"k": "效能", "v": pval})
        elif "revives" in pl or "复活次数" in pl or "復活次數" in pl or ptype == 98:
            if nums_p:
                rv_i = int(abs(float(nums_p[0])))
                waystone_props["revives"] = rv_i
                prop_extras.append(f"复活 {rv_i}次")
        elif "attacks per second" in pl or "每秒攻击" in pl:
            prop_extras.append(f"攻速 {pval}")
        elif "critical" in pl or "暴击几率" in pl:
            prop_extras.append(f"暴击 {pval}")
        elif "waystone tier" in pl or "引路石阶数" in pl or "换界石阶级" in pl or "換界石階級" in pl:
            prop_extras.append(f"T{pval}")
        elif "monster level" in pl or "怪物等级" in pl or "怪物等級" in pl:
            prop_extras.append(f"怪Lv.{pval}")
        elif "level" in pl and frame_type == 4:
            prop_extras.append(f"Lv.{pval}")

    # 若 extended.mods 存在，构建按文本/顺序映射的备用等阶表（适配某些只返回字符串 explicitMods 的国服/旧结构）
    ext_mods_root = ext.get("mods") if isinstance(ext.get("mods"), dict) else {}
    ext_hashes_root = ext.get("hashes") if isinstance(ext.get("hashes"), dict) else {}

    p_seen: set[tuple[str, str]] = set()
    s_seen: set[tuple[str, str]] = set()
    anon_seq = 0

    def _parse_group(field_name: str, kind: str) -> list[dict[str, Any]]:
        nonlocal anon_seq
        raw_list = item_obj.get(field_name) or []
        out_items: list[dict[str, Any]] = []
        ext_kind_mods = ext_mods_root.get(kind) if isinstance(ext_mods_root.get(kind), list) else []
        ext_kind_hashes = ext_hashes_root.get(kind) if isinstance(ext_hashes_root.get(kind), list) else []

        for idx, raw_entry in enumerate(raw_list[:12]):
            stat_hash = ""
            affix = ""
            tier_rank = 99
            tier_badge = ""
            roll_range = ""
            sub_mods: list[dict[str, Any]] = []

            if isinstance(raw_entry, dict):
                raw_desc = str(raw_entry.get("description") or raw_entry.get("text") or "").strip()
                stat_hash = str(raw_entry.get("hash") or "").strip()
                sm_raw = raw_entry.get("mods") or []
                sub_mods = [sm_raw] if isinstance(sm_raw, dict) else (sm_raw if isinstance(sm_raw, list) else [])
            else:
                raw_desc = str(raw_entry or "").strip()
                if idx < len(ext_kind_hashes):
                    h_pair = ext_kind_hashes[idx]
                    if isinstance(h_pair, list) and h_pair:
                        stat_hash = str(h_pair[0] or "").strip()
                        if len(h_pair) > 1 and isinstance(h_pair[1], list):
                            for mi in h_pair[1]:
                                if isinstance(mi, int) and 0 <= mi < len(ext_kind_mods) and isinstance(ext_kind_mods[mi], dict):
                                    sub_mods.append(ext_kind_mods[mi])

            clean_en = _clean_poe_markup(raw_desc)
            if not clean_en:
                continue

            tiers: list[str] = []
            ranges: list[str] = []
            for sm in sub_mods:
                if not isinstance(sm, dict):
                    continue
                t_raw = str(sm.get("tier") or "").strip().upper()
                sm_name = str(sm.get("name") or "").strip()
                if t_raw:
                    if t_raw.startswith("P") and t_raw[1:].isdigit():
                        n = int(t_raw[1:])
                        tiers.append(f"前T{n}")
                        tier_rank = min(tier_rank, n)
                        affix = affix or "前"
                        if kind in ("explicit", "fractured", "desecrated", "crafted"):
                            anon_seq += 1
                            p_seen.add((sm_name or f"_p_{anon_seq}", t_raw))
                    elif t_raw.startswith("S") and t_raw[1:].isdigit():
                        n = int(t_raw[1:])
                        tiers.append(f"后T{n}")
                        tier_rank = min(tier_rank, n)
                        affix = affix or "后"
                        if kind in ("explicit", "fractured", "desecrated", "crafted"):
                            anon_seq += 1
                            s_seen.add((sm_name or f"_s_{anon_seq}", t_raw))
                    else:
                        tiers.append(t_raw)
                mags = sm.get("magnitudes") or []
                if isinstance(mags, dict):
                    mags = [mags]
                for mg in mags:
                    if not isinstance(mg, dict):
                        continue
                    mn_v = str(mg.get("min") or "").strip()
                    mx_v = str(mg.get("max") or "").strip()
                    if mn_v and mx_v and mn_v != mx_v:
                        ranges.append(f"{mn_v}-{mx_v}")

            disp_text = _translate_trade_mod_text(clean_en, stat_hash=stat_hash, is_cn=is_cn)
            if not affix and kind in ("explicit", "fractured"):
                affix = _infer_affix_type(disp_text, clean_en)
            if tiers:
                tier_badge = "+".join(tiers[:2])
            else:
                tier_badge = _build_tier_badge(kind, affix, None if tier_rank >= 99 else tier_rank)
            if ranges:
                roll_range = " / ".join(ranges[:2])

            out_items.append({
                "kind": kind,
                "affix": affix,
                "tier_badge": tier_badge,
                "tier_rank": tier_rank,
                "text": disp_text,
                "roll_range": roll_range,
            })
        return out_items

    ench = _parse_group("enchantMods", "enchant")
    rune = _parse_group("runeMods", "rune")
    imp = _parse_group("implicitMods", "implicit")
    frac = _parse_group("fracturedMods", "fractured")
    expl = _parse_group("explicitMods", "explicit")
    desec = _parse_group("desecratedMods", "desecrated")
    crafted = _parse_group("craftedMods", "crafted")

    # 按标准 PoE2 装备卡片分组与等阶排序：破裂 → 前缀(T1→T9) → 后缀(T1→T9) → 其他 → 亵渎 → 工艺
    def _mod_sort_key(m: dict[str, Any]) -> tuple[int, int]:
        aff = m.get("affix") or ""
        a_ord = 0 if aff == "前" else (1 if aff == "后" else 2)
        return (a_ord, int(m.get("tier_rank") or 99))

    frac.sort(key=_mod_sort_key)
    expl_pre = sorted([m for m in expl if m.get("affix") == "前"], key=lambda x: int(x.get("tier_rank") or 99))
    expl_suf = sorted([m for m in expl if m.get("affix") == "后"], key=lambda x: int(x.get("tier_rank") or 99))
    expl_oth = sorted([m for m in expl if m.get("affix") not in ("前", "后")], key=lambda x: int(x.get("tier_rank") or 99))

    affix_summary = ""
    if frame_type == 2:
        p_cnt = len(p_seen) if p_seen else sum(1 for m in (frac + expl + desec + crafted) if m.get("affix") == "前")
        s_cnt = len(s_seen) if s_seen else sum(1 for m in (frac + expl + desec + crafted) if m.get("affix") == "后")
        if p_cnt > 0 or s_cnt > 0:
            p_cnt = min(3, p_cnt)
            s_cnt = min(3, s_cnt)
            open_bits = []
            if 3 - p_cnt > 0:
                open_bits.append(f"空{3 - p_cnt}前")
            if 3 - s_cnt > 0:
                open_bits.append(f"空{3 - s_cnt}后")
            affix_summary = f"{p_cnt}前{s_cnt}后" + (f" · {'/'.join(open_bits)}" if open_bits else " · 满词缀")

    return {
        "rarity": rarity_cls,
        "quality": it_qual,
        "spirit": it_spirit,
        "waystone_props": waystone_props,
        "props_summary": props_summary[:6],
        "prop_extras": prop_extras[:3],
        "affix_summary": affix_summary,
        "groups": {
            "enchant": ench,
            "rune": rune,
            "implicit": imp,
            "fractured": frac,
            "prefix": expl_pre,
            "suffix": expl_suf,
            "other": expl_oth,
            "desecrated": desec,
            "crafted": crafted,
        },
        "plain_mods": {
            "enchant": [m["text"] for m in ench],
            "rune": [m["text"] for m in rune],
            "implicit": [m["text"] for m in imp],
            "fractured": [m["text"] for m in frac],
            "explicit": [m["text"] for m in (expl_pre + expl_suf + expl_oth)],
            "desecrated": [m["text"] for m in desec],
        },
    }


def _build_tier_badge(kind: str, affix: str, tier: int | None) -> str:
    if kind == "implicit":
        return f"基T{tier}" if tier else "基底"
    if kind == "enchant":
        return "附魔"
    if kind == "rune":
        return "符文"
    if kind == "fractured":
        return f"碎T{tier}" if tier else "破裂"
    if kind == "desecrated":
        return f"亵T{tier}" if tier else "亵渎"
    if tier:
        return f"{affix}T{tier}" if affix else f"T{tier}"
    return affix or ""

_HIGH_PRIORITY_MOD_HINTS = (
    "skill", "技能等级", "技能的等级", "技能宝石等级", "level of all",
    "spirit", "精魂", "movement speed", "移动速度",
    "maximum life", "最大生命", "生命上限", "energy shield", "能量护盾",
    "resistance", "抗性", "attack speed", "攻击速度", "cast speed", "施法速度",
    "critical", "暴击", "physical damage", "物理伤害", "spell damage", "法术伤害",
    "攻击附加", "damage to attacks", "物理攻击伤害", "火焰攻击伤害", "冰霜攻击伤害", "闪电攻击伤害", "混沌攻击伤害",
    "咒符栏", "护符栏", "charm slot", "偏转", "deflect", "额外伤害为", "as extra",
    "additional arrow", "额外发射", "rarity", "稀有度",
    "quantity of items", "物品数量", "pack size", "怪物群规模", "怪物群落规模", "怪物群大小",
    "additional essence", "额外的精华", "irradiated", "能量辐照", "additional shrine", "额外的神龛",
    "breach", "裂隙", "裂痕", "ritual", "仪式", "驱灵", "祭祀", "tribute", "贡品",
    "omen", "预兆", "twice as many times", "reroll", "abyss", "深渊",
    "wombgift", "孕育赠礼", "hiveblood", "虫巢之血", "mirror shard", "破溃之镜碎片", "裂镜碎片",
    "desecrated currency", "渎灵通货", "亵渎通货", "logbook", "日志", "vaal beacon", "瓦尔灯塔",
    "rare monsters", "稀有怪物", "map bosses", "地图首领", "simulacrum", "拟像", "runic monster", "符文怪物",
)

_SCOPE_QUALIFIER_RE = re.compile(
    r"\s*[\(（](local|global|tablets|weapons|armour|jewel|jewellery|gold\s+piles|区域|部分|全域|石板|碑牌|武器|护甲|珠宝|首饰|金币堆|金幣堆)[\)）]\s*",
    re.I,
)
_EN_PLURAL_NOUN_RE = re.compile(
    r"#\s*(uses|seconds|metres|meters|slots|charges|times|arrows|stacks|projectiles|breaches|shrines|essences|strongboxes|chests|altars|monsters|modifiers|abysses|exiles|spirits|remnants|markers|packs|beacons|pits|splinters|shards|wombgifts|crystals|hands|waves)\b",
    re.I,
)
_EN_PLURAL_TO_SING = {
    "uses": "use", "seconds": "second", "metres": "metre", "meters": "metre",
    "slots": "slot", "charges": "charge", "times": "time", "arrows": "arrow",
    "stacks": "stack", "projectiles": "projectile", "breaches": "breach",
    "shrines": "shrine", "essences": "essence", "strongboxes": "strongbox",
    "chests": "chest", "altars": "altar", "monsters": "monster", "modifiers": "modifier",
    "abysses": "abyss", "exiles": "exile", "spirits": "spirit", "remnants": "remnant",
    "markers": "marker", "packs": "pack", "beacons": "beacon", "pits": "pit",
    "splinters": "splinter", "shards": "shard", "wombgifts": "wombgift",
    "crystals": "crystal", "hands": "hand", "waves": "wave",
}
_SHIELD_LOCAL_CATS = (
    "armour.shield", "armour.buckler", "armour.towershield", "armour.targe", "armour.crestshield",
)
_ARMOUR_LOCAL_CATS = (
    "armour.helmet", "armour.chest", "armour.gloves", "armour.boots", "armour.focus",
) + _SHIELD_LOCAL_CATS
_TABLET_USES_ONLY_RE = re.compile(
    r"^(?:"
    r"(?:剩余使用次数|剩餘使用次數|剩余次数|剩餘次數)\s*[:：]?\s*(\d+)"
    r"|(?:剩餘|剩余)\s*(\d+)\s*次(?:使用(?:次数|次數)?)?"
    r"|uses?\s+remaining\s*[:：]?\s*(\d+)"
    r"|(\d+)\s*(?:uses?\s+remaining|maps?\s+in\s+range)"
    r")$",
    re.I,
)


def _apply_glossary_t2s(text: str) -> str:
    """将繁体 Trade2 Stat 文本按与 Rust zh_cn_full 完全一致的术语短语 + 字符表转为简中，消除繁简词库漂移。"""
    s = text or ""
    if not s:
        return ""
    if _GLOSSARY_PHRASES:
        for src, dst in _GLOSSARY_PHRASES:
            if src in s:
                s = s.replace(src, dst)
    return _to_sc(s)


def _classify_local_domain(text: str) -> str:
    """将 (Local)/(区域)/(部分) 精确拆分为三类：Shield-Local / Armour-Local / Weapon-Local，彻底防止手套攻速、头盔命中错映武器 (Local)！"""
    low = (text or "").lower()
    if any(k in low for k in ("block", "格挡", "格擋")):
        return "local_shield"
    if any(k in low for k in ("armour", "evasion", "energy shield", "ward", "护甲", "護甲", "闪避", "閃避", "能量护盾", "能量護盾", "结界", "結界")):
        return "local_armour"
    return "local_weapon"


def _extract_scope_and_strip(text: str) -> tuple[str, str]:
    """识别并剥离 Trade2 词条中的 (Local)/(区域)/(部分)/(Global)/(Tablets)/(Gold Piles) 等作用域括号。"""
    scope = "any"
    def _sub(m: re.Match[str]) -> str:
        nonlocal scope
        tok = m.group(1).lower()
        if tok in ("local", "区域", "部分"):
            scope = "local"
        elif tok in ("global", "全域"):
            scope = "global"
        elif tok in ("tablets", "石板", "碑牌", "gold piles", "金币堆", "金幣堆"):
            scope = "tablet"
        return " "
    cleaned = _SCOPE_QUALIFIER_RE.sub(_sub, text or "")
    if scope == "local":
        scope = _classify_local_domain(cleaned)
    return cleaned, scope


def _norm_stat_skeleton(text: str) -> str:
    s = _strip_roll_ranges(text or "")
    s, _ = _extract_scope_and_strip(s)
    s = _to_sc(s)
    # 统一中文区间 "12 到 24" / "12 至 24" 为 "12 - 24"
    s = re.sub(r"([+-]?\d+(?:\.\d+)?|#)\s*[到至]\s*([+-]?\d+(?:\.\d+)?|#)", r"\1-\2", s)
    s = _NUM_RE.sub("#", s)
    s = s.lower()
    # 英文单复数、地图/碑牌句式与 GGG 官方拼写归一化
    s = s.replace("otherworldy", "otherworldly")
    s = re.sub(r"\bin\s+(?:your|this|affected)\s+maps?\b", "in map", s)
    s = re.sub(r"\bin\s+maps\b", "in map", s)
    s = re.sub(r"\bin\s+(?:your|this|affected)\s+areas?\b", "in area", s)
    s = re.sub(r"\bin\s+areas\b", "in area", s)
    s = re.sub(r"\b(?:your|this|affected)\s+maps?\s+have\b", "map has", s)
    s = re.sub(r"\bmaps\s+have\b", "map has", s)
    s = re.sub(r"\b(?:your|this|affected)\s+maps?\s+contain\b", "map contains", s)
    s = re.sub(r"\bmaps\s+contain\b", "map contains", s)
    s = re.sub(r"\bareas?\s+have\b", "area has", s)
    s = re.sub(r"\bareas?\s+contain\b", "area contains", s)
    s = re.sub(r"\ban?\s+additional\b", "# additional", s)
    s = _EN_PLURAL_NOUN_RE.sub(lambda m: "#" + _EN_PLURAL_TO_SING.get(m.group(1).lower(), m.group(1).lower()), s)
    # 英文复合短语单复数归一化（解决 PoE2 碑牌/地图 N>=2 复数形态无法命中官盘单数模板的问题）
    for _pl, _sg in (
        ("clasped hands", "clasped hand"),
        ("rogue exiles", "rogue exile"),
        ("azmeri spirits", "azmeri spirit"),
        ("random modifiers", "random modifier"),
        ("summoning circles", "summoning circle"),
        ("buried strongboxes", "buried strongbox"),
        ("additional bosses", "additional boss"),
        ("vaal relics", "vaal relic"),
        ("verisium sentries", "verisium sentry"),
        ("rare chests", "rare chest"),
        ("rare monsters", "rare monster"),
        ("extra packs", "extra pack"),
        ("additional waves", "additional wave"),
        ("additional times", "additional time"),
        ("additional seconds", "additional second"),
        ("additional essences", "additional essence"),
        ("additional shrines", "additional shrine"),
        ("additional strongboxes", "additional strongbox"),
        ("additional breaches", "additional breach"),
        ("additional abysses", "additional abyss"),
        ("unearthed runic monsters", "unearthed runic monster"),
    ):
        if _pl in s:
            s = s.replace(_pl, _sg)
    s = re.sub(r"\bthe\s+first\s+#\s+unearthed\s+runic\s+monster\s+will\s+be\s+rare\s+monster\b", "the first unearthed runic monster will be a rare monster", s)
    # 统一简中 / 繁中 / 国际服 zh_cn_full 常见同义写法（含地图/碑牌词缀归一化）
    s = (
        s.replace("最大生命", "生命上限")
        .replace("最大魔力", "魔力上限")
        .replace("最大能量护盾", "能量护盾上限")
        .replace("冰冷", "冰霜")
        .replace("智能", "智慧")
        .replace("机率", "几率")
        .replace("暴击几率", "暴击率")
        .replace("咒符栏位", "护符栏位")
        .replace("咒符栏", "护符栏位")
        .replace("护符栏", "护符栏位")
        .replace("吸纳", "补偿")
        .replace("所受伤害", "承受伤害")
        .replace("照耀区域", "能量辐照")
        .replace("神殿", "神龛")
        .replace("神庙", "神龛")
        .replace("受影响的地图", "地图")
        .replace("你的地图", "地图")
        .replace("你地图", "地图")
        .replace("掉落的物品数量", "物品数量")
        .replace("获取物品的数量", "物品数量")
        .replace("找到的物品数量", "物品数量")
        .replace("掉落的物品稀有度", "物品稀有度")
        .replace("获取物品的稀有度", "物品稀有度")
        .replace("找到的物品稀有度", "物品稀有度")
        .replace("地图头目", "地图首领")
        .replace("有+有#", "有#")
        .replace("满溢几率", "溢出几率")
        .replace("迷雾迷雾", "惊悸迷雾")
        .replace("的几率", "几率")
        .replace("怪物的效能", "怪物效能")
        .replace("玩家的最大抗性", "玩家的抗性上限")
        .replace("玩家最大抗性", "玩家的抗性上限")
        .replace("玩家抗性上限", "玩家的抗性上限")
        .replace("怪物群落规模", "怪物群规模")
        .replace("怪物群大小", "怪物群规模")
        .replace("全元素抗性", "所有元素抗性")
        .replace("近战攻击技能", "近战技能")
        .replace("召唤物技能", "召唤生物技能")
        .replace("一个", "#个")
        .replace("一次", "#次")
        .replace("一秒", "#秒")
        .replace("一道", "#道")
        .replace("一名", "#名")
    )
    # 统一简中/繁中/补丁技能等级词缀（如「全部近战技能的等级 +2」「所有近战技能的等级 +2」「+2 近战技能等级」→「所有近战技能等级#」）
    s = re.sub(
        r"(?:至\s*)?(?:全部|所有)\s*([\u4e00-\u9fff]{0,10}技能(?:宝石)?)\s*的?\s*等级(?:\s*提高)?",
        r"所有\1等级",
        s,
    )
    s = re.sub(
        r"(?:^|(?<=#)\s*)(近战|投射物|法术|攻击|元素|召唤生物|火焰|冰霜|闪电|混沌|物理|火焰法术|冰霜法术|闪电法术|混沌法术|物理法术)技能(?:的)?等级",
        r"所有\1技能等级",
        s,
    )
    s = s.replace("所有技能宝石等级", "所有技能等级")
    # 统一手套/戒指/箭袋攻击点伤的多种中/繁/补丁句式 -> 攻击附加 ## X伤害（_NUM_RE 会将 14-26 转为 ##）
    s = re.sub(
        r"(?:为攻击)?附加\s*#(?:\s*-\s*)?#\s*(?:点|基础)?(物理|火焰|冰霜|闪电|混沌)攻击伤害",
        r"攻击附加##\1伤害",
        s,
    )
    s = re.sub(
        r"为攻击附加\s*#(?:\s*-\s*)?#\s*(?:点|基础)?(物理|火焰|冰霜|闪电|混沌)伤害",
        r"攻击附加##\1伤害",
        s,
    )
    s = re.sub(r"(?:基础|点)(物理|火焰|冰霜|闪电|混沌)伤害", r"\1伤害", s)
    # 仅保留字母/数字/#/汉字，彻底免疫行内图标 PUA 字符、零宽空格、孤立右括号 `]` 等任意非语义字符！
    s = re.sub(r"[^a-z0-9#\u3400-\u9fff]+", "", s)
    return s


def _loose_stat_skeleton(sk: str) -> str:
    """弱化地图/区域前缀差异的兜底骨架（仅精确骨架未命中时启用）。"""
    if not sk or len(sk) < 8:
        return ""
    out = sk
    for tok in (
        "你的地图中的", "你的地图中", "你的地图内的", "你的地图内",
        "你地图中的", "你地图中", "受影响的地图内的", "受影响的地图内",
        "地图内的", "地图内", "区域内的", "区域内", "本区域中", "本区域内",
        "地图中的", "地图中", "区域中的", "区域中",
        "地图具有", "地图有", "地图包含", "你地图",
        "inyourmaps", "inyourmap", "inthismap", "inthisarea", "inaffectedmap",
        "inyourareas", "inareas", "inarea", "inmaps", "inmap",
        "yourmapshave", "yourmaphas", "mapshave", "maphas",
        "mapscontain", "mapcontains", "areascontain", "areacontains", "areashave", "areahas",
    ):
        out = out.replace(tok, "")
    return out if len(out) >= 6 and out != sk else ""


_TABLET_STAT_EXCLUDED_HINTS = (
    "abyssal wasting", "glorifying the defilement", "allocates ", "profane ritual",
    "ritual cadence", "runic ward", "runic plate", "runic binding", "runic influx",
    "深渊损耗", "深渊耗散", "赞颂以", "配置 ", "不敬之礼", "仪式节律", "符文结界", "符文护板", "符文咒缚", "符文涌流",
)
_TABLET_STAT_POSITIVE_HINTS = (
    "in map", "in your map", "in this map", "in area", "in affected map",
    "map has", "maps have", "map contains", "area contains", "area has", "areas which contain",
    "map bosses", "map boss", "uses remaining", "(tablets)", "vaal beacon",
    "wombgift", "hiveblood", "desecrated currency", "mirror shard", "simulacrum splinter",
    "breach splinter", "expedition logbook", "runic monster", "ritual altar", "ritual favours",
    "abyss pit", "abyssal depths", "overrun by the abyssal", "irradiated",
    "地图内", "地图中", "地图有", "地图包含", "地图首领", "地图头目", "地图额外", "地图被",
    "区域内", "区域中", "区域有", "碑牌", "石板", "瓦尔灯塔", "瓦爾烽塔", "孕育赠礼", "胎贈",
    "虫巢之血", "巢裔之血", "渎灵通货", "褻瀆通貨", "破溃之镜碎片", "裂鏡碎片",
)


def _is_tablet_or_map_stat(raw_txt: str, row: dict[str, Any]) -> bool:
    blob = f"{raw_txt} {row.get('en') or ''} {row.get('cn') or ''}".lower()
    if any(bad in blob for bad in _TABLET_STAT_EXCLUDED_HINTS):
        return False
    return any(k in blob for k in _TABLET_STAT_POSITIVE_HINTS)


def _extract_val_for_template(clean_raw: str, template_txt: str) -> tuple[float | None, bool]:
    """按命中的官方 Stat 模板精确对齐 `#` 槽位提取数值：
    - 0 个 `#` 的布尔词缀（含固定字面数字如 '60 seconds'）返回 (None, False)
    - 含固定前缀数字的词缀（如 '每 20 敏捷使攻击速度提高 2%'）准确提取 `#` 处的 2，绝不误取 20！
    - 区间词缀（如 '附加 12 - 24 物理伤害'）取中值，同时保留单值负号（如 '-12% 最大抗性'）。
    """
    tmpl = (template_txt or "").strip()
    if tmpl:
        tmpl_clean = _strip_roll_ranges(tmpl)
        tmpl_clean, _ = _extract_scope_and_strip(tmpl_clean)
        hash_cnt = tmpl_clean.count("#")
        if hash_cnt == 0:
            return None, True
        # 收集模板中所有字面数字与 `#` 的出现次序，直接按槽位对齐提取！
        slots: list[str] = []
        for m in re.finditer(r"#|[+-]?\d+(?:\.\d+)?", tmpl_clean):
            slots.append("#" if m.group(0) == "#" else "LIT")
        raw_nums = [float(x) for x in _NUM_RE.findall(clean_raw)]
        if raw_nums and len(slots) == len(raw_nums):
            hash_vals = [v for s_kind, v in zip(slots, raw_nums) if s_kind == "#"]
            if len(hash_vals) >= 2 and re.search(r"\d\s*(?:to|至|到|-|–|—)\s*\d", clean_raw, re.I):
                return round((abs(hash_vals[0]) + abs(hash_vals[1])) / 2.0, 2), True
            if hash_vals:
                return hash_vals[0], True
        # 若模板只有一个 `#` 且前面有固定字面数字（例如 `每 20 敏捷` -> 模板含 20 与 #），剔除模板字面数字
        if hash_cnt == 1 and raw_nums:
            tmpl_lits = [float(x) for x in _NUM_RE.findall(tmpl_clean)]
            if tmpl_lits and len(raw_nums) == len(tmpl_lits) + 1:
                rem = list(raw_nums)
                for lv in tmpl_lits:
                    for i_r, rv in enumerate(rem):
                        if abs(abs(rv) - abs(lv)) < 1e-6:
                            rem.pop(i_r)
                            break
                if len(rem) == 1:
                    return rem[0], True

    # 通用回退：仅真正出现 `数字 (-/to/到/至) 数字` 时按区间取均值，不把前置负号误判成区间！
    raw_nums = [float(x) for x in _NUM_RE.findall(clean_raw)]
    if not raw_nums:
        return None, False
    if len(raw_nums) >= 2 and re.search(r"\d\s*(?:to|至|到|-|–|—)\s*\d", clean_raw, re.I):
        return round((abs(raw_nums[0]) + abs(raw_nums[1])) / 2.0, 2), False
    return raw_nums[0], False


def _ensure_stat_index() -> None:
    global _STAT_INDEX_LOADED
    if _STAT_INDEX_LOADED:
        return
    _STAT_INDEX_LOADED = True
    _ensure_item_map()
    priority = {"explicit": 6, "implicit": 5, "fractured": 4, "desecrated": 3, "enchant": 2, "rune": 2, "augment": 2, "crafted": 2, "pseudo": 1}

    def _is_local_scope(sc: str) -> bool:
        return sc.startswith("local")

    def _index_entry(stype: str, raw_txt: str, row: dict[str, Any]) -> None:
        if not raw_txt:
            return
        sid_full = str(row.get("id") or "").strip()
        cn_clean_row = str(row.get("cn") or "").strip()
        if sid_full and cn_clean_row and sid_full not in _STAT_ID_TO_CN:
            _cn_stripped, _ = _extract_scope_and_strip(cn_clean_row)
            _STAT_ID_TO_CN[sid_full] = _apply_glossary_t2s(_cn_stripped or cn_clean_row)
        _, scope = _extract_scope_and_strip(raw_txt)
        sk = _norm_stat_skeleton(raw_txt)
        if not sk:
            return
        # 统一 rune 与 augment 类型索引，消除 trade2_stats_map.json (t="augment", id="rune.stat_*") 错位！
        stypes_to_reg = ("augment", "rune") if (stype in ("augment", "rune") or str(row.get("id") or "").startswith("rune.")) else (stype,)
        is_tab_stat = (scope == "tablet") or _is_tablet_or_map_stat(raw_txt, row)
        for st in stypes_to_reg:
            skey = (st, scope, sk)
            if skey not in _STAT_SCOPED_INDEX:
                _STAT_SCOPED_INDEX[skey] = row
            if is_tab_stat:
                tkey = (st, "tablet", sk)
                if tkey not in _STAT_SCOPED_INDEX:
                    _STAT_SCOPED_INDEX[tkey] = row
            # 无 scope 索引优先写入非 local（避免全局词缀误命中 local，local 由 scoped 索引按物品部位精准优先匹配）
            key = (st, sk)
            if key not in _STAT_INDEX:
                _STAT_INDEX[key] = row
            else:
                prev_row = _STAT_INDEX[key]
                if prev_row.get("id") != row.get("id"):
                    bucket = _STAT_COLLISIONS.setdefault(key, [prev_row])
                    if not any(r.get("id") == row.get("id") for r in bucket):
                        bucket.append(row)
                if not _is_local_scope(scope) and _is_local_scope(_extract_scope_and_strip(str(prev_row.get("en") or prev_row.get("cn") or ""))[1]):
                    _STAT_INDEX[key] = row
        prev = _STAT_ANY_INDEX.get(sk)
        if prev is None:
            _STAT_ANY_INDEX[sk] = row
        else:
            p_new = priority.get(stype, 0)
            p_old = priority.get(str(prev.get("t") or ""), 0)
            old_is_loc = _is_local_scope(_extract_scope_and_strip(str(prev.get("en") or prev.get("cn") or ""))[1])
            if p_new > p_old or (p_new == p_old and not _is_local_scope(scope) and old_is_loc):
                _STAT_ANY_INDEX[sk] = row
        lsk = _loose_stat_skeleton(sk)
        if lsk:
            prev_l = _STAT_LOOSE_INDEX.get(lsk)
            if prev_l is None or priority.get(stype, 0) > priority.get(str(prev_l.get("t") or ""), 0):
                _STAT_LOOSE_INDEX[lsk] = row
            if is_tab_stat:
                prev_tl = _STAT_TABLET_LOOSE_INDEX.get(lsk)
                if prev_tl is None or priority.get(stype, 0) > priority.get(str(prev_tl.get("t") or ""), 0):
                    _STAT_TABLET_LOOSE_INDEX[lsk] = row
        # 记录多行官方词缀的首行骨架（用于无高级说明头时也能自动合并双行碑牌基底等 116 条多行词缀！）
        if "\n" in raw_txt:
            first_ln = raw_txt.split("\n", 1)[0].strip()
            fsk = _norm_stat_skeleton(first_ln)
            if fsk:
                _MULTILINE_PREFIX_SKS.add(fsk)
                # 8 大碑牌单行基底（如独立出现 `Adds an Otherworldy Breach to a Map (implicit)`）同步索引至 tablet implicit
                if stype == "implicit" and sid_full in _TABLET_IMPLICIT_STAT_TO_BASE:
                    _STAT_SCOPED_INDEX.setdefault(("implicit", "tablet", fsk), row)

    # 0) 加载苍白王谕（玉珀）97 条亲和官方中文表，保证热更新客户端也能精准翻译和查价
    aff_by_sid: dict[str, dict[str, Any]] = {}
    aff_by_en: dict[str, dict[str, Any]] = {}
    for _cand_aff in (Path(__file__).resolve().parent / "affinity_data.json", _locate_data_file("affinity_data.json")):
        if _cand_aff and Path(_cand_aff).is_file():
            try:
                _aff_raw = json.loads(Path(_cand_aff).read_text(encoding="utf-8"))
                for _ae in (_aff_raw.get("entries") or []):
                    if not isinstance(_ae, dict):
                        continue
                    if _ae.get("stat_id"):
                        aff_by_sid[str(_ae["stat_id"])] = _ae
                    if _ae.get("en"):
                        aff_by_en[str(_ae["en"]).strip().lower()] = _ae
                break
            except Exception:
                pass

    p = _locate_data_file("trade2_stats_map.json")
    id_to_row: dict[str, dict[str, Any]] = {}
    if p:
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(rows, list):
                for row in rows:
                    sid = str(row.get("id") or "").strip()
                    stype = str(row.get("t") or "explicit").strip()
                    if not sid:
                        continue
                    _en_r = str(row.get("en") or "").strip()
                    _aff_m = aff_by_sid.get(sid)
                    if not _aff_m and _en_r.startswith("Grants ") and _en_r.endswith(" Affinity"):
                        _aff_m = aff_by_en.get(_en_r[7:].strip().lower())
                    if _aff_m and _aff_m.get("cn"):
                        row = dict(row)
                        row["cn"] = f"获得 {_aff_m['cn']}"
                    id_to_row[sid] = row
                    for raw_txt in (row.get("en") or "", row.get("cn") or "", row.get("cn_alt") or ""):
                        _index_entry(stype, raw_txt, row)
        except Exception:
            pass

    # 额外加载 6,781 条官方繁体中文 (pathofexile.tw) Trade2 Stat 词条
    # 同时索引单字繁转简版 + poe2_t2s_glossary.json 完整术语短语版（一举修复 500+ 条 zh_cn_full 失配词缀！）
    p_tw = _locate_data_file("trade2_stats_tw.json")
    if p_tw:
        try:
            tw_rows = json.loads(p_tw.read_text(encoding="utf-8"))
            if isinstance(tw_rows, list):
                for item in tw_rows:
                    if not isinstance(item, list) or len(item) < 3:
                        continue
                    sid, stype, tw_txt = str(item[0]), str(item[1]), str(item[2])
                    gl_txt = _apply_glossary_t2s(tw_txt)
                    row = id_to_row.get(sid)
                    if row is None:
                        row = {"id": sid, "t": stype, "en": "", "cn": gl_txt, "tw": tw_txt}
                        id_to_row[sid] = row
                    else:
                        row.setdefault("tw", tw_txt)
                        if not row.get("cn"):
                            row["cn"] = gl_txt
                    _index_entry(stype, tw_txt, row)
                    if gl_txt and gl_txt != tw_txt:
                        _index_entry(stype, gl_txt, row)
        except Exception:
            pass


_INVERT_SWAPS: list[tuple[str, str]] = [
    ("reduced", "increased"),
    ("less", "more"),
    ("slower", "faster"),
    ("降低", "提高"),
    ("减少", "提高"),
    ("減少", "提高"),
    ("降低", "增加"),
    ("减少", "增加"),
    ("减慢", "加快"),
    ("減慢", "加快"),
    ("总降", "总增"),
    ("總降", "總增"),
    ("更少", "更多"),
]


def _disambiguate_collision(key: tuple[str, str], cand_text: str, default_hit: dict[str, Any] | None) -> dict[str, Any] | None:
    bucket = _STAT_COLLISIONS.get(key)
    if not bucket:
        return default_hit
    cand_nums = {abs(float(x)) for x in _NUM_RE.findall(_strip_roll_ranges(cand_text or ""))}
    if not cand_nums:
        return default_hit
    best_row = default_hit
    best_score = -1
    for r in bucket:
        for fld in ("cn", "en", "tw"):
            tmpl = str(r.get(fld) or "")
            if not tmpl:
                continue
            lits = [abs(float(x)) for x in _NUM_RE.findall(tmpl)]
            if lits and all(lv in cand_nums for lv in lits) and len(lits) > best_score:
                best_score = len(lits)
                best_row = r
    return best_row


def _is_tablet_stat_text(text: str) -> bool:
    low = (text or "").lower()
    return any(
        k in low
        for k in (
            "in your map", "in map", "in area", "in areas", "your maps", "map has", "map contains",
            "ritual altar", "ritual favour", "breach", "delirium", "expedition", "abyss", "vaal beacon",
            "wombgift", "hiveblood", "mirror shard", "desecrated currency", "map boss", "runic monster",
            "地图", "区域", "裂隙", "裂痕", "祭祀", "驱灵", "谵妄", "惊悸", "深渊", "瓦尔灯塔", "瓦爾烽塔",
            "孕育赠礼", "虫巢之血", "渎灵通货", "亵渎通货", "破溃之镜", "先祖秘藏", "探险日志",
        )
    )


def _build_tablet_stat_variants(cand: str, *, is_tablet_cat: bool = False) -> list[str]:
    """为 PoE2 1.0 先驱碑牌词缀生成 EN/CN/TW 规范同义变体（仅在 map.tablet 或碑牌/地图文本时调用）。"""
    s0 = _strip_roll_ranges(cand or "")
    if not s0:
        return []
    out: list[str] = []
    seen: set[str] = set()

    def _add(v: str) -> None:
        v_s = re.sub(r"\s{2,}", " ", (v or "").strip())
        if v_s and v_s not in seen:
            seen.add(v_s)
            out.append(v_s)

    _add(cand)
    if s0 != cand:
        _add(s0)

    has_zh = bool(re.search(r"[\u4e00-\u9fff]", s0))
    if not has_zh:
        # EN 规范化：in your maps <-> in map <-> in area <-> in areas 及常见碑牌句式互换
        s_map = re.sub(r"\bin\s+(?:your|this|affected)\s+maps?\b", "in Map", s0, flags=re.I)
        s_map = re.sub(r"\bin\s+(?:your|this|affected)\s+areas?\b", "in Map", s_map, flags=re.I)
        s_map = re.sub(r"\bin\s+areas?\b", "in Map", s_map, flags=re.I)
        s_map = re.sub(r"\bin\s+maps\b", "in Map", s_map, flags=re.I)
        s_map = re.sub(r"\b(?:your|this|affected)\s+maps?\s+have\b", "Map has", s_map, flags=re.I)
        s_map = re.sub(r"\bareas?\s+have\b", "Map has", s_map, flags=re.I)
        s_map = re.sub(r"\b(?:your|this|affected)\s+maps?\s+contain\b", "Map contains", s_map, flags=re.I)
        s_map = re.sub(r"\bareas?\s+contain\b", "Map contains", s_map, flags=re.I)
        _add(s_map)

        s_area = re.sub(r"\bin\s+(?:your|this|affected)\s+maps?\b", "in Area", s0, flags=re.I)
        s_area = re.sub(r"\bin\s+maps?\b", "in Area", s_area, flags=re.I)
        s_area = re.sub(r"\bin\s+areas\b", "in Area", s_area, flags=re.I)
        s_area = re.sub(r"\b(?:your|this|affected)\s+maps?\s+have\b", "Area has", s_area, flags=re.I)
        s_area = re.sub(r"\bmap\s+has\b", "Area has", s_area, flags=re.I)
        s_area = re.sub(r"\b(?:your|this|affected)\s+maps?\s+contain\b", "Area contains", s_area, flags=re.I)
        s_area = re.sub(r"\bmap\s+contains\b", "Area contains", s_area, flags=re.I)
        _add(s_area)

        s_ym = re.sub(r"\bin\s+(?:map|area|areas)\b", "in your Maps", s0, flags=re.I)
        _add(s_ym)

        # 去掉句尾多余 in Map / in Area（例如 Map Bosses / Breaches open and close / Artifacts 等官条省略后缀）
        for base_v in (s_map, s_area):
            stripped_loc = re.sub(r"\s+in\s+(?:your\s+maps?|map|areas?)\b", "", base_v, flags=re.I).strip()
            if stripped_loc != base_v:
                _add(stripped_loc)
            # Breaches monster density <-> Pack Size
            if re.search(r"monster\s+density", base_v, re.I):
                _add(re.sub(r"monster\s+density", "Pack Size", base_v, flags=re.I))
            if re.search(r"pack\s+size", base_v, re.I) and "breach" in base_v.lower():
                _add(re.sub(r"pack\s+size", "Monster density", base_v, flags=re.I))
            # Artifacts <-> Expedition Artifacts；Remnants <-> Expedition Remnants
            if re.search(r"quantity\s+of\s+artifacts\b", base_v, re.I):
                _add(re.sub(r"quantity\s+of\s+artifacts\b", "quantity of Expedition Artifacts", base_v, flags=re.I))
            if re.search(r"effect\s+of\s+remnants\b", base_v, re.I):
                _add(re.sub(r"effect\s+of\s+remnants\b", "Effect of Expedition Remnants", base_v, flags=re.I))
            # "25% increased number of Rare/Magic Monsters in Map" -> "Map has 25% increased number of Rare/Magic Monsters"
            m_rm = re.match(r"^(\d+(?:\.\d+)?%?\s+increased\s+(?:number\s+of\s+)?(?:rare|magic)\s+monsters)(?:\s+in\s+(?:your\s+maps?|map|areas?))?$", base_v, re.I)
            if m_rm:
                _add(f"Map has {m_rm.group(1)}")
        if is_tablet_cat and not re.search(r"\bin\s+(?:your\s+maps?|map|areas?)\b", s0, re.I):
            _add(f"{s0} in Map")
        # PoE2 1.0 满概率(100%)碑牌直述句映射回官盘 #% chance 模板
        s0_low = s0.lower()
        if "contains an additional breach" in s0_low and "chance" not in s0_low:
            _add("Map has 100% chance to contain an additional Breach")
        elif "contains three additional breaches" in s0_low and "chance" not in s0_low:
            _add("Map has 100% chance to contain three additional Breaches")
        elif "contains four additional abysses" in s0_low and "chance" not in s0_low:
            _add("Map has 100% chance to contain four additional Abysses")
    else:
        sc = _to_sc(s0)
        gl = _apply_glossary_t2s(s0)
        seeds = [sc]
        if gl and gl != sc:
            seeds.append(gl)
        for seed in seeds:
            # 1) 统一机制术语（裂痕<->裂隙，祭祀<->驱灵，谵妄<->惊悸，探险<->先祖秘藏，神殿<->神龛，精髓<->精华）
            c = (
                seed.replace("裂痕", "裂隙")
                .replace("祭祀神坛", "驱灵祭坛")
                .replace("祭祀祭坛", "驱灵祭坛")
                .replace("驱灵神坛", "驱灵祭坛")
                .replace("祭祀恩典", "驱灵恩典")
                .replace("祭祀", "驱灵")
                .replace("重骰", "重置")
                .replace("延后", "延时")
                .replace("延迟", "延时")
                .replace("贡礼", "贡品")
                .replace("恩赐之物", "恩典")
                .replace("恩惠之物", "恩典")
                .replace("恩惠", "恩典")
                .replace("谵妄迷雾", "惊悸迷雾")
                .replace("谵妄", "惊悸")
                .replace("裂镜碎片", "破溃之镜碎片")
                .replace("瓦尔烽塔", "瓦尔灯塔")
                .replace("深渊坑洞", "深渊巨坑")
                .replace("亵渎通货", "渎灵通货")
                .replace("胎赠", "孕育赠礼")
                .replace("巢裔之血", "虫巢之血")
                .replace("精髓", "精华")
                .replace("神殿", "神龛")
                .replace("探险日志", "先祖秘藏日志")
                .replace("符文怪物印记", "符文怪物标记")
                .replace("掉落的物品数量", "获取物品的数量")
                .replace("掉落的物品稀有度", "获取物品的稀有度")
                .replace("掉落的金币数量", "找到的金币数量")
                .replace("找到的物品数量", "获取物品的数量")
                .replace("找到的物品稀有度", "获取物品的稀有度")
                .replace("预兆出现几率", "驱灵恩典为预兆的几率")
                .replace("出现预兆的几率", "驱灵恩典为预兆的几率")
            )
            # 满概率(100%)碑牌直述句映射回官盘 #% 几率模板
            if ("额外" in c and "裂隙" in c and "几率" not in c):
                if "三个" in c or "3个" in c or "3道" in c:
                    _add("地图有 100% 的几率包含三个额外的裂隙")
                elif "一个" in c or "额外的裂隙" in c:
                    _add("地图有 100% 的几率包含一个额外的裂隙")
            if ("四个深渊" in c or "4道额外深渊" in c or "4个深渊" in c) and "几率" not in c:
                _add("地图有 100% 的几率额外包含四个深渊")
            if "最先被开掘的" in c and "符文怪物" in c:
                _add("地图内最先被开掘的符文怪物将为稀有怪物")
            if "出土的符文怪物" in c and "稀有怪物" in c:
                _add("地图内最先被开掘的符文怪物将为稀有怪物")
            if "可以额外重置" in c and "驱灵祭坛" in c:
                _add("地图内的驱灵祭坛可以额外重置恩典一次")
            if "不稳定裂隙" in c and "稀有怪物" in c and "稳定" in c:
                _add("地图中的不稳定裂隙在稳定时会生成一个额外的稀有怪物")
            # 清理「你的地图中/地图中/区域中/区域内」前缀变体，生成 地图内 / 地图中 / 区域内 互换版本
            c_no_poss = re.sub(r"(?:你的|你)(?:地图|区域)", "地图", c)
            c_in_map = re.sub(r"(?:地图中|区域中|区域内)", "地图内", c_no_poss)
            c_mid_map = re.sub(r"(?:地图内|区域中|区域内)", "地图中", c_no_poss)
            c_in_area = re.sub(r"(?:地图内|地图中|区域中)", "区域内", c_no_poss)
            for v in (c, c_no_poss, c_in_map, c_mid_map, c_in_area):
                _add(v)
                # 去掉多余“的”：地图内的 -> 地图内，地图中的 -> 地图内
                v_compact = v.replace("地图内的", "地图内").replace("地图中的", "地图内").replace("区域内的", "区域内")
                _add(v_compact)
                # 稀有怪物数量 <-> 稀有怪物；魔法怪物数量 <-> 魔法怪物
                if "稀有怪物" in v and "稀有怪物数量" not in v:
                    _add(v.replace("稀有怪物", "稀有怪物数量"))
                    _add(v_compact.replace("稀有怪物", "稀有怪物数量"))
                elif "稀有怪物数量" in v:
                    _add(v.replace("稀有怪物数量", "稀有怪物"))
                if "魔法怪物" in v and "魔法怪物数量" not in v:
                    _add(v.replace("魔法怪物", "魔法怪物数量"))
                    _add(v_compact.replace("魔法怪物", "魔法怪物数量"))
                elif "魔法怪物数量" in v:
                    _add(v.replace("魔法怪物数量", "魔法怪物"))
                # 地图内物品数量提高 -> 地图内获取物品的数量提高；物品稀有度同理
                if "物品数量" in v_compact and "获取物品的数量" not in v_compact and "首领" not in v_compact:
                    _add(v_compact.replace("物品数量", "获取物品的数量"))
                if "物品稀有度" in v_compact and "获取物品的稀有度" not in v_compact and "首领" not in v_compact:
                    _add(v_compact.replace("物品稀有度", "获取物品的稀有度"))
                # 简化「地图中的预兆...」->「地图内驱灵恩典为预兆的几率提高」
                if "驱灵恩典为预兆" in v_compact:
                    _add(re.sub(r"^.*?驱灵恩典为预兆", "地图内驱灵恩典为预兆", v_compact))
            # 无前缀简写（仅 map.tablet 下启用）：如 "物品数量提高 8%" / "物品稀有度提高 18%" / "怪物群规模提高 12%" / "稀有怪物数量提高 25%"
            if is_tablet_cat and not any(k in c_in_map for k in ("地图", "区域")):
                _add(f"地图内{c_in_map}")
                if "物品数量" in c_in_map and "首领" not in c_in_map:
                    _add(f"地图内{c_in_map.replace('物品数量', '获取物品的数量')}")
                if "物品稀有度" in c_in_map and "首领" not in c_in_map:
                    _add(f"地图内{c_in_map.replace('物品稀有度', '获取物品的稀有度')}")
                if "稀有怪物" in c_in_map and "稀有怪物数量" not in c_in_map:
                    _add(f"地图内{c_in_map.replace('稀有怪物', '稀有怪物数量')}")
                if "魔法怪物" in c_in_map and "魔法怪物数量" not in c_in_map:
                    _add(f"地图内{c_in_map.replace('魔法怪物', '魔法怪物数量')}")
    return out


def _lookup_stat_row(cand_text: str, kind: str, preferred_scopes: tuple[str, ...] | str) -> dict[str, Any] | None:
    sk = _norm_stat_skeleton(cand_text)
    if not sk:
        return None
    cands_sk = [sk]
    if sk.startswith("#") and sk.count("#") == 1:
        cands_sk.append(sk[1:] + "#")
    elif sk.endswith("#") and sk.count("#") == 1:
        cands_sk.append("#" + sk[:-1])

    scopes = (preferred_scopes,) if isinstance(preferred_scopes, str) and preferred_scopes else (tuple(preferred_scopes) if preferred_scopes else ())
    prefer_tablet = "tablet" in scopes

    if kind == "rune":
        kind_order = ["rune", "augment", "explicit"]
    elif kind == "augment":
        kind_order = ["augment", "rune", "explicit"]
    elif kind == "explicit":
        kind_order = ["explicit"]
    else:
        kind_order = [kind, "explicit"]

    # 1) 优先按物品部位作用域 (local_weapon / local_armour / local_shield / global / tablet) 精准命中
    for sc in scopes:
        if sc not in ("local_weapon", "local_armour", "local_shield", "global", "tablet"):
            continue
        for k_sk in cands_sk:
            for st in kind_order:
                hit = _STAT_SCOPED_INDEX.get((st, sc, k_sk))
                if hit:
                    return hit
            # 跨 kind 尝试同部位 local scope（例如 fractured/desecrated/enchant/rune 上的 local 护甲%或武器攻速）
            if sc.startswith("local_"):
                cross_sts = ("rune", "augment", "explicit") if kind in ("rune", "augment") else ("explicit", "fractured", "desecrated", "enchant")
                for st in cross_sts:
                    hit = _STAT_SCOPED_INDEX.get((st, sc, k_sk))
                    if hit:
                        return hit

    # 2) 标准精确骨架匹配（非 local 优先；遇同骨架多常量词缀如 每 10/20/25 敏捷 自动按字面常量精准消歧！）
    for k_sk in cands_sk:
        for st in kind_order:
            h0 = _STAT_INDEX.get((st, k_sk))
            if h0:
                return _disambiguate_collision((st, k_sk), cand_text, h0)
        hit = _STAT_ANY_INDEX.get(k_sk)
        if hit:
            return _disambiguate_collision((str(hit.get("t") or "explicit"), k_sk), cand_text, hit)

    # 3) 兜底弱化地图/区域前缀差异（碑牌优先查 tablet 专属松弛索引，严防落回装备 IIR/XP 词缀！）
    lsk = _loose_stat_skeleton(sk)
    if prefer_tablet:
        for t_sk in (lsk, sk):
            if t_sk:
                hit_t = _STAT_TABLET_LOOSE_INDEX.get(t_sk)
                if hit_t:
                    return hit_t
    if lsk:
        hit = _STAT_LOOSE_INDEX.get(lsk) or _STAT_ANY_INDEX.get(lsk)
        if hit:
            return hit
    hit_direct_loose = _STAT_LOOSE_INDEX.get(sk)
    if hit_direct_loose:
        return hit_direct_loose
    return None


def match_mod_to_trade2_stat(
    raw_line: str,
    zh_line: str = "",
    kind: str = "explicit",
    trade2_category: str = "",
) -> dict[str, Any]:
    """将游戏内粘贴的单条/多行英文/中文词缀精准映射到官方 GGG/腾讯 Trade2 Stat ID 与默认阈值。"""
    _ensure_stat_index()
    clean_raw = _strip_roll_ranges(raw_line or "")
    cat_low = (trade2_category or "").lower()
    is_tablet_cat = cat_low == "map.tablet"
    # P1-2: 本地词缀作用域严格三分类 —— Weapon-Local / Armour-Local / Shield-Local
    if cat_low.startswith("weapon."):
        preferred_scopes: tuple[str, ...] = ("local_weapon",)
    elif cat_low in _SHIELD_LOCAL_CATS:
        preferred_scopes = ("local_shield", "local_armour")
    elif cat_low in _ARMOUR_LOCAL_CATS:
        preferred_scopes = ("local_armour",)
    elif is_tablet_cat:
        preferred_scopes = ("tablet",)
    elif cat_low.startswith(("accessory.", "jewel", "flask.", "armour.quiver")):
        preferred_scopes = ("global",)
    else:
        preferred_scopes = ()

    hit: dict[str, Any] | None = None
    inverted = False

    # 0) 兜底处理单行碑牌剩余次数（如直接单行调用 match_mod_to_trade2_stat）
    m_uses = _TABLET_USES_ONLY_RE.match(clean_raw)
    if m_uses:
        u_num = next((int(g) for g in m_uses.groups() if g), None)
        pseudo_row = _STAT_ANY_INDEX.get(_norm_stat_skeleton("# uses remaining (Tablets)")) or {
            "id": "pseudo.pseudo_number_of_uses_remaining",
            "t": "pseudo",
            "en": "# uses remaining (Tablets)",
            "cn": "碑牌剩余使用次数 #",
        }
        return {
            "stat_id": str(pseudo_row.get("id") or "pseudo.pseudo_number_of_uses_remaining"),
            "stat_cn": str(pseudo_row.get("cn") or "碑牌剩余使用次数 #"),
            "roll_val": float(u_num) if u_num is not None else None,
            "min_val": max(1, u_num - 2) if (u_num is not None and u_num >= 8) else (max(3, u_num - 1) if (u_num is not None and u_num >= 4) else u_num),
            "max_val": None,
            "inverted": False,
            "default_checked": False,
        }

    # 1) 正常正向匹配（同时尝试原文、glossary 短语转简中、快捷译文；碑牌/地图文本启用规范同义变体）
    cands_in: list[str] = [raw_line]
    gl_raw = _apply_glossary_t2s(raw_line or "")
    if gl_raw and gl_raw != raw_line:
        cands_in.append(gl_raw)
    if zh_line and zh_line != raw_line:
        cands_in.append(zh_line)

    use_tablet_variants = is_tablet_cat or _is_tablet_stat_text(clean_raw) or _is_tablet_stat_text(zh_line)
    if use_tablet_variants:
        expanded: list[str] = []
        seen_c: set[str] = set()
        for base_c in cands_in:
            if not base_c:
                continue
            for v in _build_tablet_stat_variants(base_c, is_tablet_cat=is_tablet_cat):
                if v not in seen_c:
                    seen_c.add(v)
                    expanded.append(v)
        cands_in = expanded
        if not preferred_scopes and is_tablet_cat:
            preferred_scopes = ("tablet",)

    if is_tablet_cat:
        # 碑牌优先遍历全部变体命中 tablet 专属作用域（严防 "物品稀有度提高 18%" 误撞装备词缀 explicit.stat_3917489142！）
        t_kind_order = ["explicit"] if kind == "explicit" else [kind, "explicit"]
        for cand in cands_in:
            if not cand:
                continue
            sk_t = _norm_stat_skeleton(cand)
            if not sk_t:
                continue
            cands_sk_t = [sk_t]
            if sk_t.startswith("#") and sk_t.count("#") == 1:
                cands_sk_t.append(sk_t[1:] + "#")
            elif sk_t.endswith("#") and sk_t.count("#") == 1:
                cands_sk_t.append("#" + sk_t[:-1])
            for k_sk_t in cands_sk_t:
                for st_t in t_kind_order:
                    h_tab = _STAT_SCOPED_INDEX.get((st_t, "tablet", k_sk_t))
                    if h_tab:
                        hit = h_tab
                        break
                if hit:
                    break
            if hit:
                break

    if hit is None:
        for cand in cands_in:
            if not cand:
                continue
            hit = _lookup_stat_row(cand, kind, preferred_scopes)
            if hit:
                break

    # 2) 反向极性兜底（例如祭祀碑牌「消耗的贡品降低 20%」/ 引路石「冷却回复速度总降 35%」/ 装备「属性需求降低 15%」）
    if hit is None:
        for cand in cands_in:
            if not cand:
                continue
            cand_low = cand.lower()
            for neg_tok, pos_tok in _INVERT_SWAPS:
                if neg_tok in cand_low or neg_tok in cand:
                    swapped = re.sub(re.escape(neg_tok), pos_tok, cand, flags=re.I)
                    h_inv = _lookup_stat_row(swapped, kind, preferred_scopes)
                    if h_inv:
                        hit = h_inv
                        inverted = True
                        break
            if hit:
                break

    # 按命中的官方模板精确提取 `#` 槽位数值（0-`#` 布尔词缀不发 min_val；`每 20 敏捷提高 #%` 准确提取 `#` 槽值！）
    tmpl_txt = ""
    if hit:
        has_zh_in = bool(re.search(r"[\u4e00-\u9fff]", clean_raw))
        tmpl_txt = (str(hit.get("cn") or hit.get("tw") or hit.get("en") or "") if has_zh_in else str(hit.get("en") or hit.get("cn") or ""))
    roll_val, _ = _extract_val_for_template(clean_raw, tmpl_txt)

    min_val: float | None = None
    max_val: float | None = None
    if roll_val is not None:
        if is_tablet_cat:
            pos_v = abs(float(roll_val))
            if float(pos_v).is_integer():
                iv = int(pos_v)
                t_bound: int | float = iv if iv <= 3 else (max(1, iv - 1) if iv <= 15 else int(math.floor(iv * 0.88)))
            else:
                t_bound = round(pos_v, 2) if pos_v <= 3 else (round(max(0.5, pos_v - 1.0), 1) if pos_v <= 15 else int(math.floor(pos_v * 0.88)))
            if inverted or roll_val < 0:
                max_val = -t_bound
            else:
                min_val = t_bound
        elif inverted:
            pos_v = abs(float(roll_val))
            if pos_v <= 6 and float(pos_v).is_integer():
                max_val = -int(pos_v)
            elif pos_v < 5:
                max_val = -round(pos_v * 0.85, 2)
            else:
                max_val = -int(math.floor(pos_v * 0.85))
        elif roll_val < 0:
            # 本身就是负值词缀（如 "-12% 最大元素抗性"）：发送上限 max（或负值下限）保持原号
            max_val = int(math.ceil(roll_val * 0.85)) if abs(roll_val) >= 5 else round(roll_val * 0.85, 2)
        else:
            if roll_val <= 6 and float(roll_val).is_integer():
                min_val = int(roll_val)
            elif roll_val < 5:
                min_val = round(roll_val * 0.85, 2)
            else:
                min_val = int(math.floor(roll_val * 0.85))

    hit_cn = str(hit.get("cn") or "") if hit else ""
    hit_en = str(hit.get("en") or "") if hit else ""
    blob = _to_sc(f"{raw_line} {zh_line} {hit_cn} {hit_en}").lower()
    is_hi = any(h in blob for h in _HIGH_PRIORITY_MOD_HINTS)
    return {
        "stat_id": str(hit.get("id") or "") if hit else "",
        "stat_cn": str(hit.get("cn") or "") if hit else "",
        "roll_val": roll_val,
        "min_val": min_val,
        "max_val": max_val,
        "inverted": inverted,
        "default_checked": bool(hit and is_hi),
    }

RARITY_MAP = {
    "normal": "普通",
    "magic": "魔法",
    "rare": "稀有",
    "unique": "传奇",
    "currency": "通货",
    "gem": "宝石",
    "普通": "普通",
    "魔法": "魔法",
    "稀有": "稀有",
    "传奇": "传奇",
    "傳奇": "传奇",
    "暗金": "传奇",
    "通货": "通货",
    "通貨": "通货",
    "宝石": "宝石",
    "寶石": "宝石",
}

# 常用英文词缀快速中文对照表（免改客户端即可在悬浮窗秒懂国际服装备）
EN_MOD_GLOSSARY: list[tuple[str, str]] = [
    ("to Maximum Life", "最大生命"),
    ("to Maximum Mana", "最大魔力"),
    ("to Maximum Energy Shield", "最大能量护盾"),
    ("increased Energy Shield", "提高能量护盾"),
    ("increased Armour", "提高护甲"),
    ("increased Evasion Rating", "提高闪避值"),
    ("increased Physical Damage", "提高物理伤害"),
    ("Physical Damage to Attacks", "物理攻击伤害"),
    ("Lightning Damage to Attacks", "闪电攻击伤害"),
    ("Fire Damage to Attacks", "火焰攻击伤害"),
    ("Cold Damage to Attacks", "冰霜攻击伤害"),
    ("Chaos Damage to Attacks", "混沌攻击伤害"),
    ("Adds ", "附加 "),
    ("Physical Damage", "物理伤害"),
    ("Lightning Damage", "闪电伤害"),
    ("Fire Damage", "火焰伤害"),
    ("Cold Damage", "冰霜伤害"),
    ("Chaos Damage", "混沌伤害"),
    ("to Level of all Projectile Skills", "所有投射物技能等级"),
    ("to Level of all Lightning Spell Skills", "所有闪电法术技能等级"),
    ("to Level of all Cold Spell Skills", "所有冰霜法术技能等级"),
    ("to Level of all Fire Spell Skills", "所有火焰法术技能等级"),
    ("to Level of all Chaos Spell Skills", "所有混沌法术技能等级"),
    ("to Level of all Physical Spell Skills", "所有物理法术技能等级"),
    ("to Level of all Spell Skills", "所有法术技能等级"),
    ("to Level of all Melee Skills", "所有近战技能等级"),
    ("to Level of all Attack Skills", "所有攻击技能等级"),
    ("to Level of all Elemental Skills", "所有元素技能等级"),
    ("to Level of all Minion Skills", "所有召唤生物技能等级"),
    ("to Level of all Skill Gems", "所有技能宝石等级"),
    ("to Level of all Skills", "所有技能等级"),
    ("increased Attack Speed", "提高攻击速度"),
    ("increased Cast Speed", "提高施法速度"),
    ("increased Movement Speed", "提高移动速度"),
    ("increased Critical Hit Chance", "提高暴击率"),
    ("to Critical Hit Chance", "基础暴击率"),
    ("to Critical Damage Bonus", "暴击伤害加成"),
    ("increased Elemental Damage with Attacks", "攻击元素伤害提高"),
    ("increased Spell Damage", "法术伤害提高"),
    ("to Spirit", "精魂"),
    ("to all Elemental Resistances", "全元素抗性"),
    ("to Fire Resistance", "火焰抗性"),
    ("to Cold Resistance", "冰霜抗性"),
    ("to Lightning Resistance", "闪电抗性"),
    ("to Chaos Resistance", "混沌抗性"),
    ("to Strength", "力量"),
    ("to Dexterity", "敏捷"),
    ("to Intelligence", "智慧"),
    ("to all Attributes", "全属性"),
    ("increased Rarity of Items found", "物品稀有度提高"),
    ("Gain ", "获得 "),
    ("Damage as Extra ", "额外伤害为"),
    ("Leeches ", "偷取 "),
    ("Mana Regeneration Rate", "魔力回复速度"),
    ("Life Regeneration per second", "每秒生命回复"),
    ("Bow Attacks fire an additional Arrow", "弓类攻击额外发射箭矢"),
    ("(implicit)", "（基底）"),
    ("(fractured)", "（破裂）"),
    ("(desecrated)", "（亵渎）"),
    ("(enchant)", "（附魔）"),
]

CN_SYNC_CORE_ITEMS: list[tuple[str, str, str]] = [
    ("神圣石", "Divine Orb", "通货"),
    ("崇高石", "Exalted Orb", "通货"),
    ("混沌石", "Chaos Orb", "通货"),
    ("剥离石", "Orb of Annulment", "通货"),
    ("破溃宝珠", "Fracturing Orb", "通货"),
    ("瓦尔宝珠", "Vaal Orb", "通货"),
    ("机会石", "Orb of Chance", "通货"),
    ("点金石", "Orb of Alchemy", "通货"),
    ("富豪石", "Regal Orb", "通货"),
    ("完美崇高石", "Perfect Exalted Orb", "通货"),
    ("高级崇高石", "Greater Exalted Orb", "通货"),
    ("完美混沌石", "Perfect Chaos Orb", "通货"),
    ("完美工匠石(技能孔)", "Perfect Jeweller's Orb", "通货"),
    ("消减预兆", "Omen of Whittling", "预兆/仪式"),
    ("左旋崇高预兆", "Omen of Sinistral Exaltation", "预兆/仪式"),
    ("右旋崇高预兆", "Omen of Dextral Exaltation", "预兆/仪式"),
    ("左旋消抹预兆", "Omen of Sinistral Erasure", "预兆/仪式"),
    ("右旋消抹预兆", "Omen of Dextral Erasure", "预兆/仪式"),
    ("光明预兆", "Omen of Light", "预兆/仪式"),
    ("深渊回响预兆", "Omen of Abyssal Echoes", "预兆/仪式"),
]

SAMPLE_ITEMS: dict[str, str] = {
    "en_bow": """Item Class: Bows
Rarity: Rare
Storm Bite
Dualstring Bow
--------
Physical Damage: 118-246 (augmented)
Critical Hit Chance: 6.45% (augmented)
Attacks per Second: 1.48 (augmented)
--------
Requirements:
Level: 78
Dex: 174
--------
Item Level: 82
--------
Bow Attacks fire an additional Arrow (implicit)
--------
142% increased Physical Damage
Adds 24 to 48 Physical Damage
Adds 12 to 186 Lightning Damage
+4 to Level of all Projectile Skills
+1.45% to Critical Hit Chance
22% increased Attack Speed""",
    "en_omen": """Item Class: Stackable Currency
Rarity: Currency
Omen of Whittling
--------
Stack Size: 3/10
--------
While this item is active in your inventory your next Chaos Orb will remove the lowest level modifier.""",
    "cn_amulet": """物品类别: 护身符
稀 有 度: 稀有
启迪之瞳
青玉护身符
--------
物品等级: 81
--------
+26 敏捷 (implicit)
--------
+44 精魂
+88 最大生命
所有投射物技能等级 +2
+21% 全元素抗性
+34% 闪电抗性
+28 敏捷""",
    "cn_divine": """物品类别: 可堆叠通货
稀 有 度: 通货
神圣石
--------
堆叠数量: 5/20
--------
重置一件物品上随机词缀的数值""",
    "cn_waystone": """物品类别: 引路石
稀 有 度: 稀有
无尽迷途
引路石 (15 阶)
--------
引路石阶数: 15
复活次数: 1
物品稀有度: +24% (augmented)
怪物群规模: +20% (augmented)
怪物稀有度: +18% (augmented)
引路石掉落几率: +90% (augmented)
--------
物品等级: 81
--------
怪物伤害提高 25%
怪物攻击和施法速度提高 18%
怪物造成的物理伤害有 28% 额外作为闪电伤害
区域内有更多稀有怪物""",
}


def translate_mod_quick(line: str) -> str:
    txt = (line or "").strip()
    if not txt or re.search(r"[\u4e00-\u9fff]", txt):
        return txt
    out = txt
    for en, cn in EN_MOD_GLOSSARY:
        out = out.replace(en, cn)
    return out


_EN_TABLET_EXTRACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bbreach\s+(?:precursor\s+)?tablet\b", re.I), "Breach Tablet"),
    (re.compile(r"\britual\s+(?:precursor\s+)?tablet\b", re.I), "Ritual Tablet"),
    (re.compile(r"\bdelirium\s+(?:precursor\s+)?tablet\b", re.I), "Delirium Tablet"),
    (re.compile(r"\bexpedition\s+(?:precursor\s+)?tablet\b", re.I), "Expedition Tablet"),
    (re.compile(r"\boverseer\s+(?:precursor\s+)?tablet\b", re.I), "Overseer Tablet"),
    (re.compile(r"\birradiated\s+(?:precursor\s+)?tablet\b", re.I), "Irradiated Tablet"),
    (re.compile(r"\babyss(?:al)?\s+(?:precursor\s+)?tablet\b", re.I), "Abyss Tablet"),
    (re.compile(r"\b(?:vaal\s+)?temple\s+(?:precursor\s+)?tablet\b", re.I), "Temple Tablet"),
    (re.compile(r"\bvaal\s+precursor\s+tablet\b", re.I), "Temple Tablet"),
    (re.compile(r"\bprecursor\s+tablet\b", re.I), "Precursor Tablet"),
)


def _infer_tablet_base_from_implicits(implicits: list[dict[str, Any]]) -> tuple[str, str] | None:
    """根据先驱碑牌的基底词缀（stat_id 或中英关键词）精确推断 8 大碑牌官方底材 (en_base, cn_base)。"""
    for imp in (implicits or []):
        sid = str(imp.get("stat_id") or "").strip()
        if sid in _TABLET_IMPLICIT_STAT_TO_BASE:
            return _TABLET_IMPLICIT_STAT_TO_BASE[sid]
    blob = _to_sc(" ".join(f"{m.get('raw') or ''} {m.get('zh') or ''}" for m in (implicits or []))).lower()
    if not blob.strip():
        return None
    if any(k in blob for k in ("breach", "裂隙", "裂痕")):
        return ("Breach Tablet", "裂隙碑牌")
    if any(k in blob for k in ("ritual", "驱灵", "祭祀", "仪式")):
        return ("Ritual Tablet", "祭祀碑牌")
    if any(k in blob for k in ("delirium", "惊悸", "迷雾", "谵妄")):
        return ("Delirium Tablet", "迷雾碑牌")
    if any(k in blob for k in ("expedition", "kalguur", "先祖秘藏", "探险", "卡尔葛")):
        return ("Expedition Tablet", "探险碑牌")
    if any(k in blob for k in ("map boss", "overseer", "地图首领", "地图头目", "霸主", "总督")):
        return ("Overseer Tablet", "霸主碑牌")
    if any(k in blob for k in ("abyss", "深渊")):
        return ("Abyss Tablet", "深渊碑牌")
    if any(k in blob for k in ("vaal beacon", "temple", "瓦尔灯塔", "瓦尔烽塔", "神庙")):
        return ("Temple Tablet", "神庙碑牌")
    if any(k in blob for k in ("irradiated", "能量辐照", "照耀区域")):
        return ("Irradiated Tablet", "辐照碑牌")
    return None


def _extract_clean_base_type(name: str, rarity_zh: str) -> tuple[str, bool]:
    """从普通/魔法装备标题中剥离「精良的/前缀的 后缀之/of ...」，还原官方可识别的真实底材名。
    注意：通货严禁剥离 Exceptional / Superior（保护 Exceptional Verisium 等 1.0 高价变体！）。
    返回 (base_name, is_verified_known_base)。
    """
    _ensure_item_map()
    s = (name or "").strip()
    if not s:
        return "", False
    # P0-5: 通货与宝石严禁剥离 Exceptional / Superior / 卓越 / 精良前缀！
    if rarity_zh in ("通货", "宝石"):
        return s, True
    # 仅可穿戴普通/魔法/稀有底材剥离品质/合成前缀
    s_clean = re.sub(r"^(?:精良的|卓越的|品质的|高级的|Superior|Exceptional|Synthesised)\s+", "", s, flags=re.I).strip()

    has_zh = bool(re.search(r"[\u4e00-\u9fff]", s_clean))
    if has_zh:
        sc = _to_sc(s_clean)
        # 优先精确提取 8 大先驱碑牌/石板中文魔法/普通底材（绝不被魔法前后缀干扰！）
        if "碑牌" in sc or "石板" in sc:
            for tk in _TABLET_ZH_BASE_KEYS:
                if tk in sc:
                    return tk, True
        if s_clean in _BASE_ZH_TO_EN or sc in _BASE_ZH_TO_EN or _compact_zh_key(sc) in _BASE_ZH_TO_EN_COMPACT:
            return sc, True
        # 魔法装如「强固的 符锻束带外套 之火焰」「丰饶的 霸主碑牌」：优先在权威底材表中取最长匹配（排除泛物品类别名与暗金名）
        best = ""
        for k in _BASE_ZH_TO_EN.keys():
            if len(k) >= 2 and k not in _GENERIC_ITEM_CLASSES_ZH and (sc.endswith(k) or k in sc) and len(k) > len(best):
                best = k
        if best:
            return best, True
        # 兜底按中文魔法缀词特征剥离：「XX的 YY之 巫妪小刀」或「XX的 基底 之YY」
        if rarity_zh == "魔法":
            parts = [p.strip() for p in re.split(r"\s+", sc) if p.strip()]
            if len(parts) >= 2:
                # 优先检查不带 之/的 缀词的中间段（如「强力的 双弦弓 之迅捷」）
                for part in reversed(parts):
                    if part.startswith("之") or part.endswith(("的", "之")):
                        continue
                    if part in _BASE_ZH_TO_EN or _compact_zh_key(part) in _BASE_ZH_TO_EN_COMPACT:
                        return part, True
                cand = parts[-1]
                cand = re.sub(r"^.+?[之的]", "", cand).strip() or cand
                if cand and cand != sc:
                    return cand, (cand in _BASE_ZH_TO_EN or _compact_zh_key(cand) in _BASE_ZH_TO_EN_COMPACT)
            m_tail = re.search(r"(?:之|的)\s*([\u4e00-\u9fff]{2,})$", sc)
            if m_tail:
                cand = m_tail.group(1)
                return cand, (cand in _BASE_ZH_TO_EN or _compact_zh_key(cand) in _BASE_ZH_TO_EN_COMPACT)
        return sc, False
    else:
        low = s_clean.lower()
        # 优先精确提取 EN 魔法/普通先驱碑牌（兼容 0.1~0.2 `Breach Precursor Tablet` 与 1.0 `Breach Tablet`！）
        if "tablet" in low:
            no_of_tab = re.sub(r"\s+of\s+.+$", "", s_clean, flags=re.I).strip()
            for pat_t, canon_t in _EN_TABLET_EXTRACT_PATTERNS:
                if pat_t.search(no_of_tab) or pat_t.search(s_clean):
                    return canon_t, True
        if low in _BASE_EN_TO_CN or low in _BASE_EN_GROUP:
            return s_clean, True
        # 英文魔法装如 "Gleaming Dualstring Bow of the Tempest" / "Plentiful Waystone (Tier 15) of Monsters"
        no_of = re.sub(r"\s+of\s+.+$", "", s_clean, flags=re.I).strip()
        no_of_low = no_of.lower()
        best_en = ""
        for k in _BASE_EN_TO_CN.keys():
            if len(k) >= 4 and k not in _GENERIC_ITEM_CLASSES_EN and (no_of_low.endswith(k) or k in no_of_low) and len(k) > len(best_en):
                best_en = k
        if best_en:
            idx = no_of_low.find(best_en)
            return (no_of[idx : idx + len(best_en)] if idx >= 0 else best_en.title()), True
        return s_clean, False


_PATCH_ITEM_TAG_BODY = (
    r"(?:T\d{1,2}(?:·[^\[\]|]{1,12})?"
    r"|石板·[^\[\]|]{1,12}|碑牌·[^\[\]|]{1,12}"
    r"|\d+(?:\.\d+)?[DCE](?:·[^\[\]|]{1,16})?"
    r"|毕业[^\[\]|]{1,10}|热门[^\[\]|]{1,10}"
    r"|裂痕[^\[\]|]{1,10}|混抗[^\[\]|]{1,10}|三相[^\[\]|]{1,10}|打宝[^\[\]|]{1,10}|时迭[^\[\]|]{1,10}"
    r"|涂油[^\[\]|]{1,12}|增幅涂油[^\[\]|]{1,12}"
    r"|完美·[^\[\]|]{1,10}|腐化·[^\[\]|]{1,10}"
    r"|只消[^\[\]|]{1,10}|只加[^\[\]|]{1,10}|只剥[^\[\]|]{1,10}|洗最低阶"
    r"|重选亵渎|全亵渎腐化|保底[^\[\]|]{1,10}|富豪[^\[\]|]{1,10}|点金[^\[\]|]{1,10}"
    r"|精髓[^\[\]|]{1,10}|瓦尔必变|重骰基底|圣化装备|机会防炸|远古随机|重组幸运"
    r"|防掉经验|濒死[^\[\]|]{1,10}|免费赌博|图洗[^\[\]|]{1,10}|重开宝箱|双神殿效果"
    r"|卖店重随机|释放魂灵|流亡增援|同类[^\[\]|]{1,10}|耗品质[^\[\]|]{1,10}|剥离2词|崇高\+2词|深渊[^\[\]|]{1,10})"
)
_PATCH_PREFIX_TAG_RE = re.compile(rf"^\[{_PATCH_ITEM_TAG_BODY}\]\s*")
_PATCH_SUFFIX_TAG_RE = re.compile(rf"\s*\[{_PATCH_ITEM_TAG_BODY}\]$")
_PATCH_CSD_BADGE_RE = re.compile(r"\s*\[(?:T[0-3]|☠|⚠|★|✦|顶|高|优|核心|自定|BD)[^\[\]|]{1,40}\]")
_PATCH_MOD_TRAILING_BRACKET_RE = re.compile(r"\s*\[[^\[\]|]{1,40}\]\s*$")
_PATCH_LEAD_DECOR_RE = re.compile(r"^[◆★✦●▪▫•♦❖◈]+\s*")
_PATCH_HDR_BRACKET_PREFIX_RE = re.compile(r"^\[[^\[\]|]{1,40}\]\s*")
_PATCH_HDR_BRACKET_SUFFIX_RE = re.compile(r"\s*\[[^\[\]|]{1,40}\]$")
_PATCH_HDR_EQUALS_SUFFIX_RE = re.compile(r"\s*=[^=\[\]|]{1,40}$")
_PATCH_HDR_THIRD_PARTY_PREFIX_RE = re.compile(r"^【[^】]{1,24}】\s*")
_PATCH_HDR_THIRD_PARTY_SUFFIX_RE = re.compile(
    r"(?:\s*[\(（]\s*<?\d+(?:\.\d+)?[DCE]\s*[\)）]|\s*【[^】]{1,24}】)$",
    re.I,
)


def strip_all_patch_tags(text: str) -> str:
    """P0-1 统一补丁标签清洗器（全链路复用：trade_client / tablet_engine）。

    - 头部非冒号行循环清洗（最多 3 轮）：前导装饰符 `◆★✦...`、前置/后置 `[...]`（≤40字避开含`|`超链接）、
      v2.9.0 `=...` 后缀、第三方价签 `(10E)` / `【2.5D】`（严格保护 `(Tier 15)` / `（15 阶）` / `(Level 20)` / `(技能孔)`）。
    - 词缀行：剥离中间 CSD 徽章与任意末尾非超链接方括号 `[...]`（涵盖自定义徽章如 `[电箭毕业]`）。
    """
    out_lines: list[str] = []
    in_header = True
    for ln in (text or "").replace("\r\n", "\n").split("\n"):
        if re.match(r"^-{4,}$", ln.strip()):
            in_header = False
        s = _INVISIBLE_AND_PUA_RE.sub("", ln)
        s = _MARKUP_UNWRAP_RE.sub(r"\1", s)
        s = _UNPAIRED_ANGLE_TAG_RE.sub(" ", s)
        if in_header and not (":" in s or "：" in s):
            s = s.strip()
            for _ in range(3):
                prev = s
                s = _PATCH_LEAD_DECOR_RE.sub("", s)
                s = _PATCH_HDR_THIRD_PARTY_PREFIX_RE.sub("", s)
                s = _PATCH_HDR_BRACKET_PREFIX_RE.sub("", s)
                s = _PATCH_PREFIX_TAG_RE.sub("", s)
                s = _PATCH_HDR_EQUALS_SUFFIX_RE.sub("", s)
                s = _PATCH_HDR_BRACKET_SUFFIX_RE.sub("", s)
                s = _PATCH_SUFFIX_TAG_RE.sub("", s)
                s = _PATCH_HDR_THIRD_PARTY_SUFFIX_RE.sub("", s)
                s = s.strip()
                if s == prev:
                    break
        else:
            s = _PATCH_CSD_BADGE_RE.sub(" ", s)
            for _ in range(2):
                s2 = _PATCH_MOD_TRAILING_BRACKET_RE.sub("", s)
                if s2 == s:
                    break
                s = s2
            s = _BRACKET_PIPE_RE.sub(r"\1", s)
        s = re.sub(r"\s{2,}", " ", s).rstrip()
        out_lines.append(s)
    return "\n".join(out_lines).strip()


# 兼容旧内部调用名
_strip_poe2lab_patch_tags = strip_all_patch_tags


def _is_flavor_or_help_line(ln: str, has_hdr: bool) -> bool:
    s = (ln or "").strip()
    if not s:
        return True
    if _NON_MOD_STATE_RE.match(s):
        return True
    if not has_hdr:
        if _NON_MOD_SENTENCE_RE.match(s):
            return True
        # 暗金风味独白（用引号包裹且不含数值词缀）
        if ((s.startswith('"') and s.endswith('"')) or (s.startswith("“") and s.endswith("”")) or (s.startswith("「") and s.endswith("」"))) and not _NUM_RE.search(s):
            return True
    return False


def parse_item_clipboard(raw_text: str) -> dict[str, Any]:
    """解析国际服(EN)、国际服汉化(繁/简中)与腾讯国服(CN) PoE2 游戏内 Ctrl+C / Ctrl+Alt+C 装备文本。"""
    _ensure_stat_index()
    text = strip_all_patch_tags(raw_text)
    if not text:
        return {"ok": False, "error": "剪贴板为空，请将鼠标悬停在游戏装备上按 Ctrl+D"}

    # 兼容聊天频道链接/外站复制装备：统一 Unicode 分隔线与尾随空格
    text = re.sub(r"(?m)^\s*[-–—─━]{4,}\s*$", "--------", text)

    blocks = [
        [ln.strip() for ln in blk.splitlines() if ln.strip()]
        for blk in re.split(r"\n-{4,}\n", text)
        if blk.strip()
    ]
    if not blocks:
        return {"ok": False, "error": "未识别到有效的装备区块"}

    header = blocks[0]
    # 若聊天链接复制误带 1–2 行前缀聊天消息，自动对齐到 Item Class / Rarity 首行
    for h_idx, h_ln in enumerate(header[:3]):
        h_low = h_ln.lower()
        if (
            h_low.startswith(("item class:", "rarity:"))
            or h_ln.startswith(("物品类别:", "物品类别：", "物品分类:", "物品分类：", "物品種類:", "物品種類：", "物品种类:", "物品种类：", "稀 有 度:", "稀 有 度：", "稀有度:", "稀有度："))
        ):
            if h_idx > 0:
                header = header[h_idx:]
            break

    item_class = ""
    rarity_raw = ""
    name_lines: list[str] = []
    for ln in header:
        low = ln.lower()
        if low.startswith("item class:") or ln.startswith(("物品类别:", "物品类别：", "物品分类:", "物品分类：", "物品種類:", "物品種類：", "物品种类:", "物品种类：")):
            item_class = re.split(r"[:：]", ln, 1)[1].strip()
        elif low.startswith("rarity:") or ln.startswith(("稀 有 度:", "稀 有 度：", "稀有度:", "稀有度：")):
            rarity_raw = re.split(r"[:：]", ln, 1)[1].strip()
        else:
            name_lines.append(ln)

    rarity_zh = RARITY_MAP.get(rarity_raw.lower(), RARITY_MAP.get(rarity_raw, rarity_raw or "稀有"))
    name = name_lines[0] if name_lines else ""
    base_type = name_lines[1] if len(name_lines) >= 2 else (name_lines[0] if name_lines else "")
    base_type_verified = True
    if rarity_zh in ("通货", "宝石", "普通", "魔法"):
        cleaned_base, base_type_verified = _extract_clean_base_type(name, rarity_zh)
        base_type = cleaned_base or name

    # 提前推导 trade2_category，供词缀匹配精准区分 Weapon/Armour/Shield Local vs Global 与碑牌！
    trade2_category = _infer_trade2_category(item_class, base_type) or _infer_trade2_category("", name)

    hdr_check_blob = _to_sc(f"{item_class} {name} {base_type}").lower()
    is_uncut_gem = any(
        k in hdr_check_blob
        for k in (
            "uncut skill gem", "uncut spirit gem", "uncut support gem",
            "未切割的技能宝石", "未切割的精魂宝石", "未切割的辅助宝石",
            "未雕刻技能宝石", "未雕刻精魂宝石", "未雕刻辅助宝石",
        )
    )
    is_flux = any(k in hdr_check_blob for k in ("thaumaturgic flux", "秘术溶剂"))

    ilvl = 0
    stack_size = 1
    stack_max = 1
    quality = 0
    corrupted = False
    unidentified = False
    gem_level = 0
    sockets = 0
    waystone_tier = 0
    ws_iir = 0
    ws_packsize = 0
    ws_rare_monsters = 0
    ws_drop_chance = 0
    ws_magic_monsters = 0
    ws_revives: int | None = None
    tablet_uses = 0
    area_level = 0
    delirious_pct = 0
    is_cn = bool(re.search(r"[\u4e00-\u9fff]", text))

    # 从名称/底材行内括号预提取等级（仅未切割宝石 / 秘术溶剂 / 宝石）与引路石阶数
    if is_uncut_gem or is_flux or rarity_zh == "宝石":
        m_inl_lv = re.search(r"[\(（]\s*(?:Level\s*|等级\s*|等級\s*)(\d+)\s*[\)）]|[\(（]\s*(\d+)\s*(?:级|級)\s*[\)）]", f"{name} {base_type}", re.I)
        if m_inl_lv:
            gem_level = int(m_inl_lv.group(1) or m_inl_lv.group(2))
    m_ws_hdr = re.search(
        r"Waystone\s*\(\s*Tier\s*(\d+)\s*\)|(?:引路石|换界石|換界石)\s*[\(（]\s*(?:阶级|階級)?\s*(\d+)\s*(?:阶|階)?\s*[\)）]",
        f"{name} {base_type}",
        re.I,
    )
    if m_ws_hdr:
        waystone_tier = int(m_ws_hdr.group(1) or m_ws_hdr.group(2))

    implicits: list[dict[str, Any]] = []
    explicits: list[dict[str, Any]] = []
    meta_lines: list[str] = []

    skip_prefixes = (
        "requirements", "需求", "level:", "等级:", "等级：", "等級:", "等級：", "str:", "dex:", "int:",
        "力量:", "敏捷:", "智慧:", "sockets:", "插槽:", "item level:", "物品等级:", "物品等级：", "物品等級:", "物品等級：",
        "stack size:", "堆叠数量:", "堆疊數量:", "quality:", "品质:", "品質:", "corrupted", "已腐化",
        "unidentified", "未鉴定", "未鑑定", "physical damage:", "elemental damage:", "critical hit chance:",
        "attacks per second:", "armour:", "evasion rating:", "energy shield:", "block chance:",
        "物理伤害:", "元素伤害:", "暴击率:", "暴击几率:", "暴擊機率:", "每秒攻击次数:", "护甲:", "闪避值:", "能量护盾:",
        "right click", "右键点击", "shift click", "按住 shift", "place into",
        "can be used", "可以在", "可於", "可于", "放入", "放置於", "放置于",
        "note:", "备注:", "备注：", "備註:", "備註：", "grants skill:", "赋予技能:", "赋予技能：", "給予技能:", "給予技能：",
    )

    hdr_gid_counter = 0
    for idx, blk in enumerate(blocks[1:], start=1):
        blk_mods: list[tuple[str, dict[str, Any] | None, int]] = []
        is_meta_blk = False
        cur_hdr: dict[str, Any] | None = None
        cur_gid = 0
        in_req_blk = any(re.match(r"^(?:requirements|需求)\s*[:：]?$", x.strip(), re.I) for x in blk)
        for ln in blk:
            low = ln.lower()
            m_ilvl = re.match(r"^(?:item level|物品等级|物品等級)\s*[:：]\s*(\d+)", ln, re.I)
            if m_ilvl:
                ilvl = int(m_ilvl.group(1))
                is_meta_blk = True
                continue
            m_stack = re.match(r"^(?:stack size|堆叠数量|堆疊數量)\s*[:：]\s*([\d,]+)(?:\s*/\s*([\d,]+))?", ln, re.I)
            if m_stack:
                stack_size = max(1, int(m_stack.group(1).replace(",", "")))
                if m_stack.group(2):
                    stack_max = max(1, int(m_stack.group(2).replace(",", "")))
                is_meta_blk = True
                continue
            m_qual = re.match(r"^(?:quality|品质|品質)\s*[:：]\s*\+?(\d+)%", ln, re.I)
            if m_qual:
                quality = int(m_qual.group(1))
                is_meta_blk = True
                continue
            m_sock = re.match(r"^(?:sockets|插槽)\s*[:：]\s*(.+)$", ln, re.I)
            if m_sock:
                rhs = _strip_roll_ranges(m_sock.group(1))
                sock_toks = [tok for tok in re.split(r"[\s\-]+", rhs) if tok]
                sockets = max(sockets, len(sock_toks))
                is_meta_blk = True
                continue
            m_wst = re.match(r"^(?:waystone tier|引路石阶数|換界石階級|换界石阶级)\s*[:：]\s*(\d+)", ln, re.I)
            if m_wst:
                waystone_tier = max(waystone_tier, int(m_wst.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            # 引路石核心 4 维收益 + 怪物效能 + 复活次数（必须在 _PROP_LINE_RE 与冒号过滤前优先提取，支持中简/繁/英及 (augmented)/(增幅)）
            ln_ws_clean = _strip_roll_ranges(ln)
            m_ws_iir = re.match(r"^(?:item rarity|物品稀有度)\s*[:：]\s*\+?(\d+)\s*%?", ln_ws_clean, re.I)
            if m_ws_iir:
                ws_iir = max(ws_iir, int(m_ws_iir.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_ws_pack = re.match(
                r"^(?:monster pack size|pack size|怪物群规模|怪物群規模|怪物群落规模|怪物群落規模|怪物群大小)\s*[:：]\s*\+?(\d+)\s*%?",
                ln_ws_clean,
                re.I,
            )
            if m_ws_pack:
                ws_packsize = max(ws_packsize, int(m_ws_pack.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_ws_rare = re.match(
                r"^(?:monster rarity|rare monsters|怪物稀有度|稀有怪物)\s*[:：]\s*\+?(\d+)\s*%?",
                ln_ws_clean,
                re.I,
            )
            if m_ws_rare:
                ws_rare_monsters = max(ws_rare_monsters, int(m_ws_rare.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_ws_drop = re.match(
                r"^(?:waystone drop chance|引路石掉落几率|引路石掉落機率|引路石掉落率|换界石掉落几率|换界石掉落機率|換界石掉落几率|換界石掉落機率|換界石掉落率)\s*[:：]\s*\+?(\d+)\s*%?",
                ln_ws_clean,
                re.I,
            )
            if m_ws_drop:
                ws_drop_chance = max(ws_drop_chance, int(m_ws_drop.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_ws_eff = re.match(
                r"^(?:monster effectiveness|magic monsters|怪物效能|魔法怪物)\s*[:：]\s*\+?(\d+)\s*%?",
                ln_ws_clean,
                re.I,
            )
            if m_ws_eff:
                ws_magic_monsters = max(ws_magic_monsters, int(m_ws_eff.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_ws_rev = re.match(
                r"^(?:revives available|available revives|revives|复活次数|復活次數|可用复活次数|可用復活次數)\s*[:：]\s*\+?(\d+)",
                ln_ws_clean,
                re.I,
            )
            if m_ws_rev:
                ws_revives = int(m_ws_rev.group(1))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_area = re.match(r"^(?:area level|monster level|区域等级|區域等級|怪物等级|怪物等級)\s*[:：]\s*(\d+)", ln, re.I)
            if m_area:
                area_level = max(area_level, int(m_area.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            m_glv_explicit = re.match(r"^(?:skill gem level|spirit gem level|support gem level|技能宝石等级|技能寶石等級|精魂宝石等级|辅助宝石等级)\s*[:：]\s*(\d+)", ln, re.I)
            if m_glv_explicit:
                gem_level = max(gem_level, int(m_glv_explicit.group(1)))
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            if not in_req_blk and (is_uncut_gem or is_flux or rarity_zh == "宝石" or "gem" in item_class.lower() or "宝石" in item_class or "寶石" in item_class):
                m_lv = re.match(r"^(?:level|等级|等級)\s*[:：]\s*(\d+)", ln, re.I)
                if m_lv:
                    gem_level = max(gem_level, int(m_lv.group(1)))
                    meta_lines.append(ln)
                    is_meta_blk = True
                    continue
            if low in ("corrupted", "已腐化", "已汙染", "已污染"):
                corrupted = True
                is_meta_blk = True
                continue
            if low in ("unidentified", "未鉴定", "未鑑定"):
                unidentified = True
                is_meta_blk = True
                continue
            # 识别碑牌剩余使用次数（完整覆盖 Uses Remaining: N / 剩余使用次数: N / 剩餘使用次數: N / 剩余次数: N）
            m_tab_u = _TABLET_USES_ONLY_RE.match(_strip_roll_ranges(ln))
            if m_tab_u:
                u_val = next((int(g) for g in m_tab_u.groups() if g), 0)
                if u_val > 0:
                    tablet_uses = max(tablet_uses, u_val)
            # 解析 PoE2 高级词缀说明头 { 前缀属性 "..." (等阶: 8) — ... }，挂到后续词缀上而不单独占行！
            hdr = _parse_mod_header(ln)
            if hdr is not None:
                hdr_gid_counter += 1
                cur_hdr = hdr
                cur_gid = hdr_gid_counter
                continue
            # 跳过说明文案、帮助句、状态行、暗金风味独白（即使没有冒号也彻底过滤，绝不漏进词缀列表！）
            if _is_flavor_or_help_line(ln, has_hdr=(cur_hdr is not None)):
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            # 跳过武器/护甲/药剂基础属性行与提示说明行（如 闪电伤害: 3-37 / 装填时间: 0.85 / Requires Level 65）
            if _PROP_LINE_RE.match(ln) or any(low.startswith(sp) for sp in skip_prefixes):
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            # 跳过武器/底材纯冒号属性行（但保留碑牌 `Uses Remaining: 15` / `剩余使用次数: 14` 给双行基底合并或独立筛选！）
            if re.match(r"^[^+\d]{2,16}[:：]\s*\d", ln) and not cur_hdr and not m_tab_u:
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            blk_mods.append((ln, dict(cur_hdr) if cur_hdr else None, cur_gid))

        if not blk_mods or (is_meta_blk and not any(h is not None for _, h, _ in blk_mods) and not any("+" in x or "%" in x or "附加" in x or "Adds" in x or _TABLET_USES_ONLY_RE.match(_strip_roll_ranges(x)) for x, _, _ in blk_mods)):
            continue
        # 跳过纯通货说明文案
        if rarity_zh == "通货":
            continue

        # 合并多行词缀（如全部 8 种先驱碑牌双行基底「为一张地图增加能量辐照 + 剩余次数: 10」及其他 108 条多行词缀！）
        merged_mods: list[tuple[str, str, dict[str, Any] | None]] = []
        i_bm = 0
        n_bm = len(blk_mods)
        while i_bm < n_bm:
            ln0, hdr0, gid0 = blk_mods[i_bm]
            if i_bm + 1 < n_bm:
                ln1, hdr1, gid1 = blk_mods[i_bm + 1]
                same_hdr_group = (gid0 > 0 and gid0 == gid1)
                c0_sk = _norm_stat_skeleton(ln0)
                comb_raw = f"{ln0}\n{ln1}"
                comb_sk = _norm_stat_skeleton(comb_raw)
                comb_gl_sk = _norm_stat_skeleton(_apply_glossary_t2s(comb_raw))
                comb_is_known = (comb_sk in _STAT_ANY_INDEX) or (comb_gl_sk in _STAT_ANY_INDEX)
                # 同一高级说明头下的多行（且合并后命中已知多行 stat），或非高级复制中首行在多行前缀集合且合并命中
                if comb_is_known and (same_hdr_group or c0_sk in _MULTILINE_PREFIX_SKS or _TABLET_USES_ONLY_RE.match(_strip_roll_ranges(ln1))):
                    disp_comb = f"{_strip_roll_ranges(ln0)} · {_strip_roll_ranges(ln1)}"
                    merged_mods.append((comb_raw, disp_comb, hdr0))
                    i_bm += 2
                    continue
            merged_mods.append((ln0, _strip_roll_ranges(ln0), hdr0))
            i_bm += 1

        for raw_m, disp_m, hdr in merged_mods:
            # 独立成行的碑牌剩余使用次数（未合并入双行基底）严禁塞进 explicits 抢占核心词缀槽位！
            m_standalone_uses = _TABLET_USES_ONLY_RE.match(_strip_roll_ranges(raw_m))
            if m_standalone_uses:
                u_val = next((int(g) for g in m_standalone_uses.groups() if g), 0)
                if u_val > 0:
                    tablet_uses = max(tablet_uses, u_val)
                meta_lines.append(raw_m)
                continue

            tag = (hdr or {}).get("kind") or "explicit"
            affix = (hdr or {}).get("affix") or ""
            tier = (hdr or {}).get("tier")
            low_ln = raw_m.lower()
            if tag == "explicit":
                if "(implicit)" in low_ln or "（基底）" in raw_m or "(基底)" in raw_m or "(固定)" in raw_m or "（固定）" in raw_m:
                    tag = "implicit"
                    affix = affix or "基"
                elif "(fractured)" in low_ln or "(破裂)" in raw_m or "（破裂）" in raw_m or "(破碎)" in raw_m or "（破碎）" in raw_m:
                    tag = "fractured"
                elif "(desecrated)" in low_ln or "(亵渎)" in raw_m or "（亵渎）" in raw_m or "(褻瀆)" in raw_m or "(渎灵)" in raw_m:
                    tag = "desecrated"
                elif "(enchant)" in low_ln or "(附魔)" in raw_m or "（附魔）" in raw_m:
                    tag = "enchant"
                    affix = affix or "附"
                elif "(rune)" in low_ln or "(符文)" in raw_m or "（符文）" in raw_m:
                    tag = "rune"
                    affix = affix or "符"
                elif "(crafted)" in low_ln or "(工艺)" in raw_m or "(工藝)" in raw_m:
                    tag = "crafted"

            clean_ln = disp_m.strip()
            if not clean_ln:
                continue
            zh_line = translate_mod_quick(clean_ln)
            st_match = match_mod_to_trade2_stat(raw_m, zh_line, kind=tag, trade2_category=trade2_category)
            if st_match["stat_id"] == "enchant.stat_1715784068" and st_match["roll_val"]:
                delirious_pct = max(delirious_pct, int(round(float(st_match["roll_val"]))))
            else:
                m_deli = re.search(r"players\s+in\s+area\s+are\s+(\d+)%\s+delirious|(?:区域|區域)(?:里|裡)的玩家\s*(\d+)%\s*(?:亢奋|亢奮)", clean_ln, re.I)
                if m_deli:
                    delirious_pct = max(delirious_pct, int(m_deli.group(1) or m_deli.group(2)))
            rv = st_match["roll_val"]
            rv_str = str(int(rv)) if (rv is not None and float(rv).is_integer()) else (str(rv) if rv is not None else "")
            if not is_cn and st_match["stat_cn"]:
                _scn = st_match["stat_cn"].replace("\n", " · ")
                if rv is not None and "#" in _scn and _scn.count("#") == 1:
                    disp_zh = _scn.replace("#", rv_str)
                elif "#" not in _scn and re.search(r"[\u4e00-\u9fff]", _scn):
                    disp_zh = _scn
                else:
                    disp_zh = zh_line
            else:
                disp_zh = zh_line
            if not affix and tag in ("explicit", "fractured"):
                affix = _infer_affix_type(disp_zh, clean_ln, trade2_category)
            if re.search(r"[\u4e00-\u9fff]", disp_zh):
                disp_zh = re.sub(r"(\d+(?:\.\d+)?)\s+to\s+(\d+(?:\.\d+)?)", r"\1 - \2", disp_zh, flags=re.I)
            entry = {
                "raw": clean_ln,
                "zh": disp_zh,
                "kind": tag,
                "affix": affix,
                "tier": tier,
                "tier_badge": _build_tier_badge(tag, affix, tier),
                "stat_id": st_match["stat_id"],
                "roll_val": st_match["roll_val"],
                "min_val": st_match["min_val"],
                "max_val": st_match.get("max_val"),
                "inverted": bool(st_match.get("inverted", False)),
                "default_checked": st_match["default_checked"],
                "is_tablet_mod": trade2_category == "map.tablet",
            }
            if tag in ("implicit", "enchant", "rune"):
                implicits.append(entry)
            else:
                explicits.append(entry)

    _sort_parsed_explicits(explicits)

    # 先驱碑牌底材规范化：
    # 1) 稀有/普通 EN 旧名 `Breach Precursor Tablet` -> 1.0 官方 `Breach Tablet`
    # 2) 泛称 `Precursor Tablet` / `先驱碑牌` / `先驱石板` / `碑牌` / `石板` 结合基底词缀精准还原所属 8 大碑牌类型！
    if trade2_category == "map.tablet":
        bt_sc_low = _to_sc(base_type).strip().lower()
        if bt_sc_low in ("precursor tablet", "tablet", "tablets", "先驱碑牌", "先驱石板", "碑牌", "石板"):
            inferred_pair = _infer_tablet_base_from_implicits(implicits)
            if inferred_pair:
                en_tab, cn_tab = inferred_pair
                base_type = cn_tab if is_cn else en_tab
                base_type_verified = True
            elif bt_sc_low == "precursor tablet":
                base_type = "Irradiated Tablet"
                base_type_verified = True
        elif bt_sc_low in _EN_TABLET_ALIASES:
            base_type = _EN_TABLET_ALIASES[bt_sc_low]
            base_type_verified = True
        elif not base_type_verified:
            cleaned_tab, tab_ok = _extract_clean_base_type(base_type or name, rarity_zh)
            if tab_ok and cleaned_tab:
                base_type = cleaned_tab
                base_type_verified = True

    local_stats = _extract_local_stats(meta_lines)

    # P0-4: 未切割宝石 / 秘术溶剂若等级在独立行（如 Level: 20 / 等级: 20），自动将带等级规范名写入 base_type，
    # 保证 14 类市价库与任意两参调用 _find_market_item(name, base_type) 100% 精确命中！
    if (is_uncut_gem or is_flux) and gem_level > 0 and not re.search(r"(?:Level|等级|等級)\s*\d+", base_type, re.I):
        if re.search(r"[\u4e00-\u9fff]", base_type):
            base_type = f"{base_type}（等级 {gem_level}）"
        else:
            base_type = f"{base_type} (Level {gem_level})"

    # P1-6: 高防御面板护甲（ES ≥ 250 / EV ≥ 700 / AR ≥ 700）与高精魂权杖（Spirit ≥ 120）自动生成 equipment_filters（85% 下限）
    auto_equip_filters: dict[str, int] = {}
    if rarity_zh == "稀有":
        if trade2_category.startswith("armour.") and trade2_category != "armour.quiver":
            if local_stats["energy_shield"] >= 250:
                auto_equip_filters["es"] = int(math.floor(local_stats["energy_shield"] * 0.85))
            if local_stats["evasion"] >= 700:
                auto_equip_filters["ev"] = int(math.floor(local_stats["evasion"] * 0.85))
            if local_stats["armour"] >= 700:
                auto_equip_filters["ar"] = int(math.floor(local_stats["armour"] * 0.85))
        elif trade2_category == "weapon.sceptre" and local_stats["spirit"] >= 120:
            auto_equip_filters["spirit"] = int(math.floor(local_stats["spirit"] * 0.85))

    # 若剪贴板已识别出引路石阶数或掉率，但 item_class 缺失，补全 trade2_category = "map.waystone"
    if not trade2_category and (waystone_tier > 0 or ws_drop_chance > 0):
        trade2_category = "map.waystone"
    if trade2_category == "map.waystone" and waystone_tier == 0 and 65 <= area_level <= 80:
        waystone_tier = area_level - 64

    # 引路石（Waystone）4 维打宝收益评估与 auto_waystone_filters（温柔 ~85% 下限防 0 挂单）
    waystone_stats: dict[str, Any] = {}
    auto_waystone_filters: dict[str, int] = {}
    if trade2_category == "map.waystone":
        if ws_iir >= 20:
            auto_waystone_filters["map_iir"] = max(15, int(math.floor(ws_iir * 0.85)))
        if ws_packsize >= 15:
            auto_waystone_filters["map_packsize"] = max(10, int(math.floor(ws_packsize * 0.85)))
        if ws_rare_monsters >= 15:
            auto_waystone_filters["map_rare_monsters"] = max(10, int(math.floor(ws_rare_monsters * 0.85)))
        if ws_drop_chance >= 150 or (not auto_waystone_filters and ws_drop_chance >= 80):
            auto_waystone_filters["map_bonus"] = int(math.floor(ws_drop_chance * 0.85))

        hi_core_cnt = int(ws_iir >= 20) + int(ws_packsize >= 15) + int(ws_rare_monsters >= 15)
        very_hi_cnt = int(ws_iir >= 40) + int(ws_packsize >= 25) + int(ws_rare_monsters >= 25)
        juice_score = min(
            100,
            int(
                round(
                    ws_iir * 1.15
                    + ws_rare_monsters * 1.10
                    + ws_packsize * 1.05
                    + min(30.0, ws_drop_chance * 0.12)
                    + delirious_pct * 0.40
                )
            ),
        )
        if (
            very_hi_cnt >= 2
            or (ws_iir >= 50 and (ws_packsize >= 18 or ws_rare_monsters >= 18))
            or (hi_core_cnt >= 3 and juice_score >= 82)
        ):
            juice_grade = "顶配打宝图"
            juice_summary = "物品稀有度/群规模/怪物稀有度三重高乘区，通货与暗金掉落溢价极高，优先按同收益多维精查"
        elif hi_core_cnt >= 2 or ws_iir >= 35:
            juice_grade = "高收益打宝图"
            juice_summary = "核心打宝乘区（物品稀有度/群规模/怪物稀有度）突出，市价明显高于同阶普通底图"
        elif ws_drop_chance >= 180:
            juice_grade = "高续航掉图"
            juice_summary = f"引路石掉落几率高达 +{ws_drop_chance}%，适合堡垒/保图续航，按高掉率溢价查价"
        elif hi_core_cnt >= 1 or ws_drop_chance >= 100:
            juice_grade = "常规刷图"
            juice_summary = "具备基础掉宝或续航加成，价格接近同阶均价，可对比同阶底价快速定价"
        else:
            juice_grade = "普通底图"
            juice_summary = "打宝乘区较低，主要按同阶引路石底价交易"

        waystone_stats = {
            "iir": ws_iir,
            "packsize": ws_packsize,
            "rare_monsters": ws_rare_monsters,
            "drop_chance": ws_drop_chance,
            "magic_monsters": ws_magic_monsters,
            "revives": ws_revives,
            "mod_count": len(explicits),
            "juice_score": juice_score,
            "juice_grade": juice_grade,
            "juice_summary": juice_summary,
        }

    # P2-2: 统一复用 price_engine.score_item_mods() 计算词缀价值分并同步 auto_checked（杜绝两套打分逻辑分叉导致手套近战+2等顶级词条漏选！）
    is_attack_wep = trade2_category in _ATTACK_WEAPON_CATS
    auto_dps_min = round(local_stats["total_dps"] * 0.85, 1) if (rarity_zh == "稀有" and is_attack_wep and local_stats["total_dps"] >= 60) else None
    parsed_out = {
        "ok": True,
        "raw_text": text,
        "is_cn": is_cn,
        "item_class": item_class,
        "trade2_category": trade2_category,
        "rarity": rarity_zh,
        "rarity_raw": rarity_raw,
        "name": name,
        "base_type": base_type,
        "base_type_verified": base_type_verified,
        "ilvl": ilvl,
        "quality": quality,
        "stack_size": stack_size,
        "stack_max": stack_max,
        "corrupted": corrupted,
        "unidentified": unidentified,
        "gem_level": gem_level,
        "sockets": sockets,
        "waystone_tier": waystone_tier,
        "waystone_stats": waystone_stats,
        "auto_waystone_filters": auto_waystone_filters,
        "tablet_uses": tablet_uses,
        "area_level": area_level,
        "delirious_pct": delirious_pct,
        "is_uncut_gem": is_uncut_gem,
        "is_flux": is_flux,
        "auto_filter_eligible": False,
        "auto_equip_filters": auto_equip_filters,
        "local_stats": local_stats,
        "auto_dps_min": auto_dps_min,
        "meta_lines": meta_lines[:10],
        "implicits": implicits,
        "explicits": explicits,
    }
    scored_mods = score_item_mods(parsed_out)
    # 稀有装备、魔法碑牌/珠宝，以及携带顶级 S 级高价值词条（如近战技能+2、30%+移速、+3技能等，value_score >= 95）的魔法做装胚子均自动预选高价值词条！
    magic_has_stier = bool(
        rarity_zh == "魔法"
        and trade2_category not in ("map.waystone", "map.tablet", "jewel")
        and any(
            m.get("stat_id") and int(m.get("value_score") or 0) >= 95
            for m in scored_mods
        )
    )
    auto_filter_eligible = (
        (rarity_zh == "稀有" and trade2_category != "map.waystone")
        or (rarity_zh == "魔法" and trade2_category in ("map.tablet", "jewel"))
        or magic_has_stier
    )
    parsed_out["auto_filter_eligible"] = auto_filter_eligible
    picked_ids: set[int] = set()
    if auto_filter_eligible:
        cand_mods: list[dict[str, Any]] = []
        for m in scored_mods:
            if not m.get("stat_id"):
                continue
            if m.get("stat_id") == "pseudo.pseudo_number_of_uses_remaining":
                continue
            if auto_dps_min and m.get("is_wep_local_dmg"):
                continue
            if magic_has_stier and trade2_category not in ("map.tablet", "jewel"):
                if int(m.get("value_score") or 0) < 95:
                    continue
            cand_mods.append(m)
        max_auto = 1 if (auto_dps_min or magic_has_stier) else 2
        picked_ids = {id(m) for m in cand_mods[:max_auto]}
    for m in implicits + explicits:
        m["auto_checked"] = id(m) in picked_ids
    parsed_out["pseudos"] = compute_pseudo_stats(parsed_out)
    # 若装备有多条独立元素抗性且已生成「总元素抗性」伪词缀，避免同时自动勾 2 条单抗导致 0 挂单
    ele_pseudo = next((ps for ps in parsed_out["pseudos"] if ps.get("stat_id") == "pseudo.pseudo_total_elemental_resistance" and ps.get("auto_checked")), None)
    if ele_pseudo and auto_filter_eligible:
        res_auto = [
            m for m in explicits
            if m.get("auto_checked") and any(k in f"{m.get('raw','')} {m.get('zh','')}".lower() for k in ("fire resistance", "cold resistance", "lightning resistance", "火焰抗性", "冰霜抗性", "冰冷抗性", "闪电抗性"))
        ]
        if res_auto:
            for rm in res_auto:
                rm["auto_checked"] = False
        else:
            ele_pseudo["auto_checked"] = False
    return parsed_out


_TRANSIENT_HTTP_CODES = {502, 503, 504, 520, 521, 522, 523, 524, 525}

# =========================================================================
# 智能抗超时网络传输引擎 (v2.10.3.2)
# 1. IPv4 优先建连：根治国内加速器只接管 IPv4 路由、Python urllib 死磕 Cloudflare IPv6 黑洞超时
# 2. Windows 原生 PAC (WinHttpGetProxyForUrl) 解析 + 残留僵尸本地代理自动旁路
# 3. 国际服官盘直连超时自动切换 poe2lab.cc 云端应急中转（10 分钟粘性记忆，仅匿名公开查询）
# =========================================================================

_TRADE_NET_LOCK = threading.Lock()
_TRADE_NET_RUNTIME: dict[str, Any] = {
    "mode": "auto",           # auto | cloud | direct | proxy | bypass_proxy
    "proxy_url": "",
    "prefer_ipv4": True,
    "cloud_fallback": True,
    "server_url": "https://poe2lab.cc",
    "auth_token": "",
}
_RELAY_STICKY_UNTIL: float = 0.0
_PAC_CACHE: dict[str, tuple[float, str]] = {}
_VALID_TRADE_NET_MODES = frozenset({"auto", "cloud", "direct", "proxy", "bypass_proxy"})


def sync_trade_net_config_from_store(cfg: Any) -> dict[str, Any]:
    """从 ConfigStore 同步最新查价网络策略（当模式或代理变动时立即清除云端粘性记忆）。"""
    global _RELAY_STICKY_UNTIL
    if cfg is None:
        return dict(_TRADE_NET_RUNTIME)
    try:
        mode_raw = str(cfg.get("trade_net_mode") or "auto").strip().lower()
        mode = mode_raw if mode_raw in _VALID_TRADE_NET_MODES else "auto"
        proxy_url = str(cfg.get("trade_proxy_url") or "").strip()
        prefer_ipv4 = bool(cfg.get("trade_prefer_ipv4", True))
        cloud_fallback = bool(cfg.get("trade_cloud_fallback", True))
        server_url = str(cfg.get("server_url") or "https://poe2lab.cc").strip().rstrip("/") or "https://poe2lab.cc"
        auth_token = str(cfg.get("auth_token") or "").strip()
    except Exception:
        return dict(_TRADE_NET_RUNTIME)

    with _TRADE_NET_LOCK:
        changed = (
            mode != _TRADE_NET_RUNTIME["mode"]
            or proxy_url != _TRADE_NET_RUNTIME["proxy_url"]
            or prefer_ipv4 != _TRADE_NET_RUNTIME["prefer_ipv4"]
        )
        _TRADE_NET_RUNTIME.update({
            "mode": mode,
            "proxy_url": proxy_url,
            "prefer_ipv4": prefer_ipv4,
            "cloud_fallback": cloud_fallback,
            "server_url": server_url,
            "auth_token": auth_token,
        })
        if changed:
            _RELAY_STICKY_UNTIL = 0.0
        return dict(_TRADE_NET_RUNTIME)


def _get_trade_net_runtime() -> dict[str, Any]:
    with _TRADE_NET_LOCK:
        return dict(_TRADE_NET_RUNTIME)


def _create_connection_ipv4_first(
    address: tuple[str, int],
    timeout: Any = socket._GLOBAL_DEFAULT_TIMEOUT,
    source_address: tuple[str, int] | None = None,
) -> socket.socket:
    """IPv4 优先的 TCP 建连函数（严格保留 IPv6 兜底与每地址分片超时，避免单个 IPv6 黑洞吞掉整次超时）。"""
    host, port = address
    infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    if not infos:
        raise OSError(f"getaddrinfo returned empty list for {host}:{port}")
    # AF_INET (IPv4) 排前，AF_INET6 (IPv6) 排后，同族保持原顺序
    ordered = sorted(infos, key=lambda x: 0 if x[0] == socket.AF_INET else (1 if x[0] == socket.AF_INET6 else 2))
    total_t = None if (timeout is socket._GLOBAL_DEFAULT_TIMEOUT or timeout is None) else max(0.5, float(timeout))
    # 建连阶段上限 4.5s（一旦握手成功再恢复完整读取超时，既能 4.5s 秒判加速器拦截/黑洞，又不误杀晚高峰 6~8s 官盘慢响应！）
    conn_budget = min(total_t, 4.5) if total_t is not None else 4.5
    deadline = time.monotonic() + conn_budget
    last_err: Exception | None = None

    for idx, (af, socktype, proto, _, sa) in enumerate(ordered):
        sock = None
        try:
            sock = socket.socket(af, socktype, proto)
            rem = deadline - time.monotonic()
            if rem <= 0.15:
                sock.close()
                raise TimeoutError("timed out")
            per_t = min(rem, 3.2) if (idx + 1 < len(ordered) and rem > 3.2) else rem
            sock.settimeout(max(0.3, per_t))
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            if total_t is not None:
                sock.settimeout(total_t)
            return sock
        except Exception as exc:
            last_err = exc
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
    if last_err is not None:
        raise last_err
    raise OSError("failed to connect")


class _IPv4FirstHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._create_connection = _create_connection_ipv4_first


class _IPv4FirstHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._create_connection = _create_connection_ipv4_first


class _IPv4FirstHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(_IPv4FirstHTTPConnection, req)


class _IPv4FirstHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(_IPv4FirstHTTPSConnection, req, context=self._context)


def _normalize_proxy_url(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = "http://" + s
    p = urllib.parse.urlparse(s)
    if p.scheme.lower() not in ("http", "https") or not p.hostname:
        return ""
    return s


def _is_local_port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _host_matches_proxy_override(host: str, override_str: str) -> bool:
    h = (host or "").strip().lower()
    if not h or not override_str:
        return False
    for raw_pat in re.split(r"[;,\s]+", override_str):
        pat = raw_pat.strip().lower()
        if not pat:
            continue
        if pat == "<local>" and "." not in h:
            return True
        if fnmatch.fnmatch(h, pat):
            return True
    return False


def _resolve_windows_pac_proxy(target_url: str, auto_config_url: str) -> str:
    """调用 Windows 原生 WinHttpGetProxyForUrl 解析加速器/代理写入的 PAC 脚本（零额外依赖，60s 缓存）。"""
    if sys.platform != "win32" or not auto_config_url:
        return ""
    parsed = urllib.parse.urlparse(target_url)
    ck = f"{auto_config_url}|{parsed.scheme}://{parsed.netloc}"
    now = time.time()
    cached = _PAC_CACHE.get(ck)
    if cached and cached[0] > now:
        return cached[1]

    class _WINHTTP_AUTOPROXY_OPTIONS(ctypes.Structure):
        _fields_ = [
            ("dwFlags", wintypes.DWORD),
            ("dwAutoDetectFlags", wintypes.DWORD),
            ("lpszAutoConfigUrl", wintypes.LPCWSTR),
            ("lpvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD),
            ("fAutoLogonIfChallenged", wintypes.BOOL),
        ]

    class _WINHTTP_PROXY_INFO(ctypes.Structure):
        _fields_ = [
            ("dwAccessType", wintypes.DWORD),
            ("lpszProxy", wintypes.LPWSTR),
            ("lpszProxyBypass", wintypes.LPWSTR),
        ]

    result_proxy = ""
    h_sess = None
    try:
        winhttp = ctypes.windll.winhttp
        kernel32 = ctypes.windll.kernel32
        winhttp.WinHttpOpen.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        winhttp.WinHttpOpen.restype = ctypes.c_void_p
        winhttp.WinHttpGetProxyForUrl.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(_WINHTTP_AUTOPROXY_OPTIONS), ctypes.POINTER(_WINHTTP_PROXY_INFO)]
        winhttp.WinHttpGetProxyForUrl.restype = wintypes.BOOL
        winhttp.WinHttpCloseHandle.argtypes = [ctypes.c_void_p]
        winhttp.WinHttpCloseHandle.restype = wintypes.BOOL
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.restype = ctypes.c_void_p

        h_sess = winhttp.WinHttpOpen("PoE2LabOverlay/2.10", 1, None, None, 0)
        if h_sess:
            opts = _WINHTTP_AUTOPROXY_OPTIONS()
            opts.dwFlags = 0x00000002  # WINHTTP_AUTOPROXY_CONFIG_URL
            opts.lpszAutoConfigUrl = auto_config_url
            opts.fAutoLogonIfChallenged = True
            info = _WINHTTP_PROXY_INFO()
            if winhttp.WinHttpGetProxyForUrl(h_sess, target_url, ctypes.byref(opts), ctypes.byref(info)):
                raw_p = str(info.lpszProxy or "").strip()
                if raw_p:
                    # 格式可能为 "PROXY 127.0.0.1:7890; DIRECT" 或 "127.0.0.1:7890"
                    for seg in re.split(r"[;]+", raw_p):
                        seg_c = seg.strip()
                        if not seg_c or seg_c.upper().startswith("DIRECT"):
                            continue
                        if seg_c.upper().startswith("PROXY "):
                            seg_c = seg_c[6:].strip()
                        if seg_c.upper().startswith("SOCKS"):
                            continue
                        norm = _normalize_proxy_url(seg_c)
                        if norm:
                            result_proxy = norm
                            break
                # 释放 WinHTTP 分配的堆内存
                for ptr_val in (
                    ctypes.c_void_p.from_buffer(info, _WINHTTP_PROXY_INFO.lpszProxy.offset).value,
                    ctypes.c_void_p.from_buffer(info, _WINHTTP_PROXY_INFO.lpszProxyBypass.offset).value,
                ):
                    if ptr_val:
                        kernel32.GlobalFree(ptr_val)
    except Exception:
        result_proxy = ""
    finally:
        if h_sess:
            try:
                ctypes.windll.winhttp.WinHttpCloseHandle(h_sess)
            except Exception:
                pass
    _PAC_CACHE[ck] = (now + 60.0, result_proxy)
    return result_proxy


def _inspect_windows_proxy(target_url: str) -> dict[str, Any]:
    """检查 Windows 系统代理与 PAC 配置，并探测本地端口存活状态（自动识别并旁路僵尸代理）。"""
    info: dict[str, Any] = {
        "proxy_enable": False,
        "proxy_server_raw": "",
        "proxy_override": "",
        "auto_config_url": "",
        "effective_proxy": "",
        "source": "direct",
        "dead_local_proxy": False,
        "unsupported_socks": False,
        "note": "无系统代理（本机直连）",
    }
    if sys.platform != "win32":
        return info

    parsed_target = urllib.parse.urlparse(target_url)
    target_host = (parsed_target.hostname or "").lower()
    target_scheme = (parsed_target.scheme or "https").lower()

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as k:
            def _q(name: str, default: Any = "") -> Any:
                try:
                    return winreg.QueryValueEx(k, name)[0]
                except Exception:
                    return default
            info["proxy_enable"] = bool(int(_q("ProxyEnable", 0) or 0))
            info["proxy_server_raw"] = str(_q("ProxyServer", "") or "").strip()
            info["proxy_override"] = str(_q("ProxyOverride", "") or "").strip()
            info["auto_config_url"] = str(_q("AutoConfigURL", "") or "").strip()
    except Exception:
        return info

    # 1) 系统手动代理已开启
    if info["proxy_enable"] and info["proxy_server_raw"]:
        if _host_matches_proxy_override(target_host, info["proxy_override"]):
            info["source"] = "override_direct"
            info["note"] = f"命中系统代理白名单直连 ({target_host})"
            return info
        raw = info["proxy_server_raw"]
        chosen = ""
        if "=" in raw:
            kv_map: dict[str, str] = {}
            for seg in raw.split(";"):
                if "=" in seg:
                    sk, sv = seg.split("=", 1)
                    kv_map[sk.strip().lower()] = sv.strip()
            chosen = kv_map.get(target_scheme) or kv_map.get("http") or ""
            if not chosen and ("socks" in kv_map or "socks5" in kv_map):
                info["unsupported_socks"] = True
                info["note"] = f"系统代理仅配置了 SOCKS ({raw})，标准 HTTP 客户端不支持，将走直连/云端中转"
                return info
        else:
            if raw.lower().startswith("socks"):
                info["unsupported_socks"] = True
                info["note"] = f"系统代理为 SOCKS ({raw})，将走直连/云端中转"
                return info
            chosen = raw
        norm = _normalize_proxy_url(chosen)
        if norm:
            pp = urllib.parse.urlparse(norm)
            phost = (pp.hostname or "").lower()
            pport = pp.port or (443 if pp.scheme == "https" else 80)
            if phost in ("127.0.0.1", "localhost", "::1"):
                if not _is_local_port_open("127.0.0.1", pport, timeout=0.18):
                    info["dead_local_proxy"] = True
                    info["source"] = "dead_proxy_bypassed"
                    info["note"] = f"检测到残留失效系统代理 ({phost}:{pport} 未监听)，已自动旁路直连"
                    return info
            info["effective_proxy"] = norm
            info["source"] = "system_proxy"
            info["note"] = f"已使用系统代理 {phost}:{pport}"
            return info

    # 2) 自动代理 PAC 脚本 (AutoConfigURL)
    if info["auto_config_url"]:
        pac_p = _resolve_windows_pac_proxy(target_url, info["auto_config_url"])
        if pac_p:
            pp = urllib.parse.urlparse(pac_p)
            phost = (pp.hostname or "").lower()
            pport = pp.port or 80
            if phost in ("127.0.0.1", "localhost", "::1") and not _is_local_port_open("127.0.0.1", pport, timeout=0.18):
                info["dead_local_proxy"] = True
                info["source"] = "dead_pac_bypassed"
                info["note"] = f"PAC 指向的本地代理 ({phost}:{pport}) 未监听，已自动旁路直连"
                return info
            info["effective_proxy"] = pac_p
            info["source"] = "pac_proxy"
            info["note"] = f"已解析 Windows PAC 代理 {phost}:{pport}"
            return info
        info["note"] = f"PAC 脚本 ({info['auto_config_url'][:48]}) 返回直连"
    return info


def _build_smart_opener(
    url: str,
    *,
    mode: str,
    proxy_url: str,
    prefer_ipv4: bool,
    ctx: ssl.SSLContext,
) -> tuple[urllib.request.OpenerDirector, str]:
    """根据当前网络模式构造安全、抗 IPv6 黑洞与抗僵尸代理的 Opener。"""
    proxies: dict[str, str] = {}
    route_desc = "direct"

    if mode == "proxy":
        norm = _normalize_proxy_url(proxy_url)
        if norm:
            proxies = {"http": norm, "https": norm}
            route_desc = f"manual_proxy:{norm}"
        else:
            proxies = {}
            route_desc = "direct_no_proxy"
    elif mode == "bypass_proxy":
        proxies = {}
        route_desc = "bypass_proxy"
    else:
        win_p = _inspect_windows_proxy(url)
        if win_p.get("effective_proxy"):
            ep = str(win_p["effective_proxy"])
            proxies = {"http": ep, "https": ep}
            route_desc = f"{win_p.get('source', 'proxy')}:{ep}"
        else:
            proxies = {}
            route_desc = str(win_p.get("source") or "direct")

    handlers: list[Any] = [urllib.request.ProxyHandler(proxies)]
    if prefer_ipv4:
        handlers.append(_IPv4FirstHTTPHandler())
        handlers.append(_IPv4FirstHTTPSHandler(context=ctx))
    else:
        handlers.append(urllib.request.HTTPHandler())
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers), route_desc


def _parse_trade2_relay_target(
    url: str,
    method: str,
    body: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """识别可走国际服云端应急中转的匿名官方 Trade2 请求（绝不涵盖国服或非 Trade2 请求）。"""
    p = urllib.parse.urlparse(url)
    if (p.hostname or "").lower() not in ("www.pathofexile.com", "pathofexile.com"):
        return None
    m_search = re.match(r"^/api/trade2/search/poe2/([^/]+)$", p.path)
    if m_search and method.upper() == "POST" and isinstance(body, dict):
        return {
            "action": "search",
            "league": urllib.parse.unquote(m_search.group(1)),
            "body": body,
        }
    m_fetch = re.match(r"^/api/trade2/fetch/([^/]+)$", p.path)
    if m_fetch and method.upper() == "GET":
        qs = urllib.parse.parse_qs(p.query)
        qid = (qs.get("query") or [""])[0]
        ids = [x for x in m_fetch.group(1).split(",") if x][:10]
        if qid and ids:
            return {
                "action": "fetch",
                "query_id": qid,
                "ids": ids,
            }
    return None


def _is_timeout_or_conn_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout, ConnectionError, OSError)):
        return True
    if isinstance(exc, urllib.error.URLError):
        return True
    s = str(exc).lower()
    return any(k in s for k in ("timed out", "timeout", "10060", "10061", "10054", "reset", "refused", "unreachable", "getaddrinfo"))


def format_trade_network_error(exc: Exception, host_key: str = "global", *, net_mode: str = "") -> tuple[str, bool]:
    """将底层 urllib/socket 超时错误转为清晰中文诊断引导，返回 (文案, is_network_timeout)。"""
    raw = str(exc or "")[:140]
    is_net = _is_timeout_or_conn_error(exc)
    if not is_net:
        return f"直连官方市集异常：{raw}", False
    if host_key == "cn":
        return (
            f"直连腾讯国服市集超时（{raw}）：请检查本机网络或关闭干扰国服的代理，可在「设置 → 查价网络」选择「忽略系统代理直连」或点击「一键诊断」。",
            True,
        )
    if net_mode == "proxy":
        return (
            f"通过自定义代理连接国际服市集超时（{raw}）：请检查「设置 → 查价网络」中代理地址/端口是否正确监听，或切换为「智能自动 / 云端加速中转」。",
            True,
        )
    return (
        "直连国际服官方市集超时：常见原因是加速器仅加速了游戏与浏览器，未覆盖 PoE2LabOverlay.exe（或 IPv6/系统代理阻塞）。"
        "点下方「☁ 切云端中转重试」即可 1 秒出价，或在加速器中添加 PoE2LabOverlay.exe。",
        True,
    )


def _call_cloud_trade2_relay(
    relay_spec: dict[str, Any],
    *,
    server_url: str,
    auth_token: str = "",
    prefer_ipv4: bool = True,
    timeout: float = 12.0,
) -> tuple[dict[str, Any], Any]:
    """调用 poe2lab.cc/api/desktop/trade2_relay 匿名应急中转，完全兼容现有 400/429 处理逻辑。"""
    relay_url = f"{server_url.rstrip('/')}/api/desktop/trade2_relay"
    payload_bytes = json.dumps(relay_spec, ensure_ascii=False).encode("utf-8")
    hdrs: dict[str, str] = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if auth_token:
        hdrs["Authorization"] = f"Bearer {auth_token}"
    ctx = create_ssl_context()
    # 访问自家国内可直连的 poe2lab.cc 时自动检查系统代理并旁路死代理
    opener, _ = _build_smart_opener(relay_url, mode="auto", proxy_url="", prefer_ipv4=prefer_ipv4, ctx=ctx)
    req = urllib.request.Request(relay_url, data=payload_bytes, headers=hdrs, method="POST")
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        wrapped = json.loads(raw) if raw.strip() else {}

    status = int(wrapped.get("status") or (200 if wrapped.get("ok") else 502))
    data = wrapped.get("data") if isinstance(wrapped.get("data"), dict) else {}
    up_hdrs = wrapped.get("headers") if isinstance(wrapped.get("headers"), dict) else {}

    msg_hdrs = email.message.Message()
    for hk, hv in up_hdrs.items():
        msg_hdrs[str(hk)] = str(hv)
    msg_hdrs["X-PoE2Lab-Via"] = "cloud_relay"
    if wrapped.get("cached"):
        msg_hdrs["X-PoE2Lab-Relay-Cached"] = "1"

    if status != 200:
        err_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
        raise urllib.error.HTTPError(
            url=relay_url,
            code=status,
            msg=str((data.get("error") or {}).get("message") or f"Relay HTTP {status}"),
            hdrs=msg_hdrs,
            fp=io.BytesIO(err_bytes),
        )
    return data, msg_hdrs


def _http_json_with_headers(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
    max_retries: int = 2,
    allow_cloud_relay: bool = True,
) -> tuple[dict[str, Any], Any]:
    global _RELAY_STICKY_UNTIL
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)

    net = _get_trade_net_runtime()
    mode = str(net.get("mode") or "auto")
    proxy_url = str(net.get("proxy_url") or "")
    prefer_ipv4 = bool(net.get("prefer_ipv4", True))
    cloud_fb = bool(net.get("cloud_fallback", True))
    server_url = str(net.get("server_url") or "https://poe2lab.cc")
    auth_token = str(net.get("auth_token") or "")

    relay_spec = _parse_trade2_relay_target(url, method, body) if allow_cloud_relay else None
    can_relay = bool(relay_spec is not None and (mode == "cloud" or (mode == "auto" and cloud_fb)))

    # 1) 用户强制「云端加速中转」或处于直连超时后的 10 分钟粘性期 → 直走云端中转（免等 6 秒超时）
    if can_relay and (mode == "cloud" or time.time() < _RELAY_STICKY_UNTIL):
        try:
            return _call_cloud_trade2_relay(
                relay_spec,  # type: ignore[arg-type]
                server_url=server_url,
                auth_token=auth_token,
                prefer_ipv4=prefer_ipv4,
                timeout=max(16.0, float(timeout)),
            )
        except urllib.error.HTTPError:
            raise
        except Exception:
            # 云端中转偶发不可达时，仅在 auto 模式下清粘性并回退本机直连
            if mode == "cloud":
                raise
            with _TRADE_NET_LOCK:
                _RELAY_STICKY_UNTIL = 0.0

    # 2) 本机连接（IPv4 优先 + Windows PAC/系统代理 + 自动旁路僵尸本地代理）
    ctx = create_ssl_context()
    # 针对 poe2lab.cc 自身接口，不使用为国际服配置的手动/强制云端模式
    is_own_server = urllib.parse.urlparse(url).hostname == urllib.parse.urlparse(server_url).hostname
    eff_mode = "auto" if (is_own_server and mode == "cloud") else mode
    opener, _ = _build_smart_opener(url, mode=eff_mode, proxy_url=proxy_url, prefer_ipv4=prefer_ipv4, ctx=ctx)

    # 建连阶段已严格限 4.5s（被加速器漏加速会 4.5s 内秒切云端中转），读取阶段保留 >=10s 容忍 GGG 晚高峰慢响应
    eff_timeout = max(10.0, float(timeout)) if can_relay else float(timeout)
    attempts = max(1, int(max_retries) + 1)
    last_exc: Exception | None = None

    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
        try:
            with opener.open(req, timeout=eff_timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                return parsed, resp.headers
        except urllib.error.HTTPError as he:
            if he.code in _TRANSIENT_HTTP_CODES and attempt + 1 < attempts:
                try:
                    he.close()
                except Exception:
                    pass
                time.sleep(0.75 * (attempt + 1))
                continue
            if he.code in _TRANSIENT_HTTP_CODES and can_relay:
                last_exc = he
                break
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionResetError, BrokenPipeError, OSError) as exc:
            last_exc = exc
            # 超时/连接失败且具备云端中转兜底时，直接切云端中转，不再白等第 2、3 轮超时！
            if can_relay:
                break
            # 即使无云端兜底，超时最多重试 1 次（总等待 <= 2 轮而非 3 轮 32 秒）
            if attempt + 1 < min(attempts, 2):
                time.sleep(0.65 * (attempt + 1))
                continue
            raise

    # 3) 本机直连超时/被加速器漏加速 → 无缝切入 poe2lab.cc 云端应急中转！
    if can_relay and relay_spec is not None:
        try:
            data_r, hdrs_r = _call_cloud_trade2_relay(
                relay_spec,
                server_url=server_url,
                auth_token=auth_token,
                prefer_ipv4=prefer_ipv4,
                timeout=max(16.0, float(timeout)),
            )
            with _TRADE_NET_LOCK:
                _RELAY_STICKY_UNTIL = time.time() + 600.0
            return data_r, hdrs_r
        except urllib.error.HTTPError:
            raise
        except Exception:
            if last_exc is not None:
                raise last_exc
            raise

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("HTTP request failed after retries")


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> dict[str, Any]:
    data, _ = _http_json_with_headers(url, method=method, body=body, headers=headers, timeout=timeout)
    return data


def build_trade2_stat_filter(
    sid: str,
    *,
    min_val: Any = None,
    max_val: Any = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """P1-1: 构造官方 Trade2 stat filter；自动拆解 3,948 条 `stat_id|option_id` 词缀为 `{"id": base_id, "value": {"option": opt}}`。"""
    s = (sid or "").strip()
    if not s:
        return None
    val_obj: dict[str, Any] = dict(extra) if extra else {}
    if min_val not in (None, ""):
        try:
            fv = float(min_val)
            val_obj["min"] = int(fv) if fv.is_integer() else round(fv, 4)
        except Exception:
            pass
    if max_val not in (None, ""):
        try:
            fv = float(max_val)
            val_obj["max"] = int(fv) if fv.is_integer() else round(fv, 4)
        except Exception:
            pass
    if "|" in s:
        base_id, opt_raw = s.split("|", 1)
        opt_val: int | str = int(opt_raw) if opt_raw.isdigit() else opt_raw
        val_obj["option"] = opt_val
        return {"id": base_id, "value": val_obj}
    return {"id": s, "value": val_obj} if val_obj else {"id": s}


_CURRENCY_SLUG_ALIASES: dict[str, tuple[str, ...]] = {
    "divine": ("divine", "div", "divine-orb"),
    "exalted": ("exalted", "exa", "exalted-orb"),
    "chaos": ("chaos", "chaos-orb"),
    "mirror": ("mirror", "mirror-of-kalandra"),
    "annul": ("annul", "orb-of-annulment"),
    "chance": ("chance", "orb-of-chance"),
    "alch": ("alch", "orb-of-alchemy"),
    "regal": ("regal", "regal-orb"),
    "vaal": ("vaal", "vaal-orb"),
    "transmute": ("transmute", "orb-of-transmutation"),
    "aug": ("aug", "orb-of-augmentation"),
    "wisdom": ("wisdom", "scroll", "scroll-of-wisdom"),
    "greater-exalted-orb": ("greater-exalted", "greater-exalted-orb"),
    "perfect-exalted-orb": ("perfect-exalted", "perfect-exalted-orb"),
    "greater-chaos-orb": ("greater-chaos", "greater-chaos-orb"),
    "perfect-chaos-orb": ("perfect-chaos", "perfect-chaos-orb"),
    "fracturing-orb": ("fracturing", "fracturing-orb"),
    "hinekoras-lock": ("hinekoras-lock", "hinekora", "lock"),
    "perfect-jewellers-orb": ("perfect-jewellers", "perfect-jewellers-orb"),
    "greater-jewellers-orb": ("greater-jewellers", "greater-jewellers-orb"),
    "greater-regal-orb": ("greater-regal", "greater-regal-orb"),
    "perfect-regal-orb": ("perfect-regal", "perfect-regal-orb"),
    "greater-orb-of-transmutation": ("greater-transmute", "greater-orb-of-transmutation"),
    "perfect-orb-of-transmutation": ("perfect-transmute", "perfect-orb-of-transmutation"),
    "greater-orb-of-augmentation": ("greater-aug", "greater-orb-of-augmentation"),
    "perfect-orb-of-augmentation": ("perfect-aug", "perfect-orb-of-augmentation"),
    "gcp": ("gcp", "gemcutters-prism"),
    "scrap": ("scrap", "armourers-scrap"),
    "whetstone": ("whetstone", "blacksmiths-whetstone"),
    "bauble": ("bauble", "glassblowers-bauble"),
    "artificers": ("artificers", "artificers-orb"),
    "etcher": ("etcher", "arcanists-etcher"),
}

_MARKET_ALLOWED_GROUPS = frozenset({"currency", "gem", "map", "wombgift"})
_MARKET_BLOCKED_CAT_PREFIXES = ("weapon.", "armour.", "accessory.", "flask.", "sanctum.")
_MARKET_BLOCKED_CATS = frozenset({"jewel", "map.waystone", "map.tablet"})


def _normalize_uncut_or_flux_base_en(text: str) -> str:
    """将未切割技能/精魂/辅助宝石与秘术溶剂（含括号等级）归一化为标准无等级英文基底名。"""
    s = _to_sc((text or "").strip())
    low = s.lower()
    if any(k in low for k in ("uncut skill gem", "未切割的技能宝石", "未雕刻技能宝石")):
        return "Uncut Skill Gem"
    if any(k in low for k in ("uncut spirit gem", "未切割的精魂宝石", "未雕刻精魂宝石")):
        return "Uncut Spirit Gem"
    if any(k in low for k in ("uncut support gem", "未切割的辅助宝石", "未雕刻辅助宝石")):
        return "Uncut Support Gem"
    if any(k in low for k in ("thaumaturgic flux", "秘术溶剂")):
        return "Thaumaturgic Flux"
    return ""


class TradeClient:
    """统一管理国际服 + 腾讯国服实时市价、直连 Trade2 挂单、多档组合查价、一键传送藏身处与 poe2lab.cc 换装算伤。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self.market_snap: dict[str, Any] = {}
        self.last_market_fetch: float = 0.0
        self._pob_cache_code: str = ""
        self._pob_cache_profile: dict[str, Any] = {}
        self._trade_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._mkt_idx_key: tuple[int, int] = (0, 0)
        self._mkt_by_en: dict[str, dict[str, Any]] = {}
        self._mkt_by_cn: dict[str, dict[str, Any]] = {}
        self._mkt_by_cn_compact: dict[str, dict[str, Any]] = {}
        self._mkt_uniq_by_en: dict[str, dict[str, Any]] = {}
        self._mkt_uniq_by_cn: dict[str, dict[str, Any]] = {}
        self._mkt_uniq_by_cn_compact: dict[str, dict[str, Any]] = {}
        self._cur_map_key: tuple[int, int, bool, float, float] = (0, 0, False, 0.0, 0.0)
        self._cur_ex_map: dict[str, float] = {}
        self._rate_limiter = TradeRateLimiter(min_interval=0.55)
        self._last_travel_ts: float = 0.0
        sync_trade_net_config_from_store(self.cfg)
        self._migrate_legacy_cn_rate()
        self._load_disk_cache()

    def diagnose_trade_network(self) -> dict[str, Any]:
        """一键 5 项并发诊断查价网络：系统代理/PAC、DNS IPv4/IPv6、本机直连、代理通道、poe2lab.cc 云端中转。"""
        global _RELAY_STICKY_UNTIL
        net = sync_trade_net_config_from_store(self.cfg)
        server_url = str(net.get("server_url") or "https://poe2lab.cc").rstrip("/")
        poe_url = "https://www.pathofexile.com/api/trade2/data/leagues"
        relay_ping_url = f"{server_url}/api/desktop/trade2_relay/ping"
        ctx = create_ssl_context()

        win_proxy = _inspect_windows_proxy(poe_url)

        def _probe_dns() -> dict[str, Any]:
            t0 = time.perf_counter()
            v4: list[str] = []
            v6: list[str] = []
            try:
                for af, _, _, _, sa in socket.getaddrinfo("www.pathofexile.com", 443, 0, socket.SOCK_STREAM):
                    ip = str(sa[0])
                    if af == socket.AF_INET and ip not in v4:
                        v4.append(ip)
                    elif af == socket.AF_INET6 and ip not in v6:
                        v6.append(ip)
                ms = int((time.perf_counter() - t0) * 1000)
                return {
                    "id": "dns",
                    "name": "DNS 解析 (IPv4 / IPv6)",
                    "ok": bool(v4 or v6),
                    "ms": ms,
                    "detail": f"IPv4: {', '.join(v4[:2]) or '无'} · IPv6: {len(v6)} 条（当前已启用 IPv4 优先防黑洞）",
                }
            except Exception as exc:
                return {"id": "dns", "name": "DNS 解析", "ok": False, "ms": 0, "detail": f"解析失败：{str(exc)[:80]}"}

        def _probe_direct_ipv4() -> dict[str, Any]:
            t0 = time.perf_counter()
            try:
                opener, _ = _build_smart_opener(poe_url, mode="bypass_proxy", proxy_url="", prefer_ipv4=True, ctx=ctx)
                req = urllib.request.Request(poe_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with opener.open(req, timeout=5.5) as resp:
                    _ = resp.read(256)
                    ms = int((time.perf_counter() - t0) * 1000)
                    with _TRADE_NET_LOCK:
                        _RELAY_STICKY_UNTIL = 0.0
                    return {"id": "direct_v4", "name": "本机直连国际服 (IPv4 优先)", "ok": True, "ms": ms, "detail": f"直连畅通（HTTP {resp.status} · {ms}ms）"}
            except Exception as exc:
                ms = int((time.perf_counter() - t0) * 1000)
                return {
                    "id": "direct_v4",
                    "name": "本机直连国际服 (IPv4 优先)",
                    "ok": False,
                    "ms": ms,
                    "detail": f"超时或受阻（{str(exc)[:70]}）— 加速器可能仅加速了游戏与浏览器，未覆盖 PoE2LabOverlay.exe",
                }

        def _probe_proxy_route() -> dict[str, Any]:
            manual_p = _normalize_proxy_url(str(net.get("proxy_url") or ""))
            test_p = manual_p if (net.get("mode") == "proxy" and manual_p) else str(win_proxy.get("effective_proxy") or "")
            if not test_p:
                return {
                    "id": "proxy",
                    "name": "系统 / PAC / 手动代理",
                    "ok": not bool(win_proxy.get("dead_local_proxy")),
                    "skipped": True,
                    "ms": 0,
                    "detail": str(win_proxy.get("note") or "未配置代理"),
                }
            t0 = time.perf_counter()
            try:
                opener, _ = _build_smart_opener(poe_url, mode="proxy", proxy_url=test_p, prefer_ipv4=True, ctx=ctx)
                req = urllib.request.Request(poe_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with opener.open(req, timeout=5.5) as resp:
                    _ = resp.read(256)
                    ms = int((time.perf_counter() - t0) * 1000)
                    return {"id": "proxy", "name": "代理通道连接国际服", "ok": True, "ms": ms, "detail": f"代理 {test_p} 畅通（{ms}ms）"}
            except Exception as exc:
                ms = int((time.perf_counter() - t0) * 1000)
                return {"id": "proxy", "name": "代理通道连接国际服", "ok": False, "ms": ms, "detail": f"代理 {test_p} 不可用：{str(exc)[:75]}"}

        def _probe_cloud_relay() -> dict[str, Any]:
            t0 = time.perf_counter()
            try:
                opener, _ = _build_smart_opener(relay_ping_url, mode="auto", proxy_url="", prefer_ipv4=True, ctx=ctx)
                req = urllib.request.Request(relay_ping_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with opener.open(req, timeout=8.0) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(raw) if raw.strip() else {}
                    total_ms = int((time.perf_counter() - t0) * 1000)
                    up_ok = bool(data.get("upstream_ok"))
                    up_ms = int(data.get("upstream_ms") or 0)
                    if up_ok:
                        return {
                            "id": "cloud_relay",
                            "name": "流放实验室云端加速中转",
                            "ok": True,
                            "ms": total_ms,
                            "detail": f"中转畅通（端到端 {total_ms}ms · 服务器→官盘 {up_ms}ms，无需折腾加速器）",
                        }
                    return {
                        "id": "cloud_relay",
                        "name": "流放实验室云端加速中转",
                        "ok": False,
                        "ms": total_ms,
                        "detail": f"服务端暂未连通官盘（HTTP {data.get('upstream_status', 0)}）",
                    }
            except Exception as exc:
                ms = int((time.perf_counter() - t0) * 1000)
                return {"id": "cloud_relay", "name": "流放实验室云端加速中转", "ok": False, "ms": ms, "detail": f"连接 poe2lab.cc 失败：{str(exc)[:75]}"}

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            f_dns = ex.submit(_probe_dns)
            f_dir = ex.submit(_probe_direct_ipv4)
            f_prx = ex.submit(_probe_proxy_route)
            f_cld = ex.submit(_probe_cloud_relay)
            p_dns = f_dns.result()
            p_dir = f_dir.result()
            p_prx = f_prx.result()
            p_cld = f_cld.result()

        probes = [
            {
                "id": "win_proxy",
                "name": "Windows 代理与 PAC 检测",
                "ok": not bool(win_proxy.get("dead_local_proxy") or win_proxy.get("unsupported_socks")),
                "ms": 0,
                "detail": str(win_proxy.get("note") or "无系统代理"),
            },
            p_dns,
            p_dir,
            p_prx,
            p_cld,
        ]

        recommend_mode = "auto"
        if p_dir["ok"]:
            summary = f"✅ 本机直连国际服畅通（{p_dir['ms']}ms），保持「智能自动（IPv4 优先）」即可享受最快直连！"
        elif p_prx["ok"] and not p_prx.get("skipped"):
            summary = f"✅ 检测到代理通道畅通（{p_prx['ms']}ms），本工具已自动走该代理连接国际服！"
        elif p_cld["ok"]:
            recommend_mode = "cloud"
            summary = (
                f"⚡ 诊断定位：本机直连国际服超时（大概率加速器仅加速了游戏与浏览器，未覆盖 PoE2LabOverlay.exe），"
                f"但云端中转仅 {p_cld['ms']}ms 畅通！点「一键切云端加速中转」即可零配置秒出价（也可在加速器添加 PoE2LabOverlay.exe）。"
            )
        else:
            summary = "⚠️ 本机直连与云端中转均未连通，请检查本机网络或关闭冲突的代理/防火墙后重试。"

        return {
            "ok": True,
            "mode": net.get("mode"),
            "recommend_mode": recommend_mode,
            "summary": summary,
            "probes": probes,
            "win_proxy": win_proxy,
            "relay_sticky_active": time.time() < _RELAY_STICKY_UNTIL,
        }

    def _migrate_legacy_cn_rate(self) -> None:
        """热更新兼容：将老版本默认写死的 cn_de_rate=180 一次性迁移为 0（自动参考国际服实时汇率）。"""
        marker = MARKET_CACHE_PATH.parent / ".cn_de_auto_v21022"
        if marker.exists():
            return
        try:
            if float(self.cfg.get("cn_de_rate") or 0) == 180.0:
                self.cfg.update({"cn_de_rate": 0})
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("1", encoding="utf-8")
        except Exception:
            pass

    def _load_disk_cache(self) -> None:
        if MARKET_CACHE_PATH.exists():
            try:
                self.market_snap = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
                self.last_market_fetch = float(self.market_snap.get("_fetched_ts") or 0)
                items_cached = self.market_snap.get("items") or []
                if not any(str(it.get("api_type") or "") == "Forgemarks" for it in items_cached):
                    # 旧版缓存缺少 1.0 熔炉印记/先驱碑牌/传奇暗金，立即触发下一次增量拉取
                    self.last_market_fetch = 0.0
            except Exception:
                self.market_snap = {}

    _POE_NINJA_EXCHANGE_TYPES: tuple[tuple[str, str], ...] = (
        ("Currency", "通货"),
        ("Forgemarks", "熔炉/血契印记"),
        ("Ritual", "预兆/仪式"),
        ("Essences", "精华"),
        ("Abyss", "亵渎骨头"),
        ("SoulCores", "灵魂核心"),
        ("Runes", "符文"),
        ("Delirium", "液化情感"),
        ("Breach", "裂隙催化剂"),
        ("Fragments", "门票/碎片"),
        ("UncutGems", "未雕刻宝石"),
        ("LineageSupportGems", "血脉辅助"),
        ("Expedition", "先祖探险"),
        ("Idols", "雕像"),
        ("Verisium", "维金/符文合金"),
    )

    _POE_NINJA_STASH_TYPES: tuple[tuple[str, str], ...] = (
        ("PrecursorTablets", "先驱碑牌"),
        ("UniqueWeapons", "传奇武器"),
        ("UniqueArmours", "传奇护甲"),
        ("UniqueAccessories", "传奇饰品"),
        ("UniqueJewels", "传奇珠宝"),
        ("UniqueFlasks", "传奇药剂"),
        ("UniqueTablets", "传奇碑牌"),
        ("UniqueCharms", "传奇护符"),
    )

    _EXCHANGE_API_TYPE_SET: frozenset[str] = frozenset(t for t, _ in _POE_NINJA_EXCHANGE_TYPES)

    @staticmethod
    def _pick_stash_representative(api_type: str, group: list[dict[str, Any]]) -> dict[str, Any]:
        cands = [x for x in group if float(x.get("primaryValue") or 0.0) > 0]
        if not cands:
            return group[0]
        if api_type == "PrecursorTablets":
            uncorr = [x for x in cands if not x.get("corrupted")] or cands
            normals = [
                x for x in uncorr
                if str(x.get("variant") or "").lower() == "normal"
                or str(x.get("itemId") or "").lower().endswith(" normal")
            ]
            if normals:
                return max(normals, key=lambda x: int(x.get("listingCount") or 0))
            magics = [
                x for x in uncorr
                if str(x.get("variant") or "").lower() == "magic"
                or str(x.get("itemId") or "").lower().endswith(" magic")
            ]
            if magics:
                return max(magics, key=lambda x: int(x.get("listingCount") or 0))
            return max(uncorr, key=lambda x: int(x.get("listingCount") or 0))
        std_base = [
            x for x in cands
            if not str(x.get("baseType") or "").startswith(("Runemastered ", "Runeforged "))
        ]
        pool = std_base or cands
        uncorr = [x for x in pool if not x.get("corrupted")] or pool
        active = [x for x in uncorr if int(x.get("listingCount") or 0) >= 3]
        target = active or uncorr
        return max(
            target,
            key=lambda x: (int(x.get("listingCount") or 0), -float(x.get("primaryValue") or 0.0)),
        )

    @staticmethod
    def _ninja_quote_units(data: dict[str, Any]) -> dict[str, float]:
        core = data.get("core") or {}
        units = {k: float(v) for k, v in (core.get("rates") or {}).items() if v}
        units[core.get("primary") or "divine"] = 1.0
        for item in data.get("lines") or []:
            val = float(item.get("primaryValue") or 0.0)
            if item.get("id") in ("divine", "exalted", "chaos") and val > 0:
                units[item["id"]] = 1.0 / val
        return units

    def _fetch_poe_ninja_direct(self, league_hint: str = "") -> dict[str, Any]:
        """当 poe2lab.cc 不可达或返回条目过少时，快速直连 poe.ninja 拉取全部 14 类交易品兜底。"""
        _ensure_item_map()
        target_league = (league_hint or "").strip()
        avail_leagues: list[str] = []
        if not target_league or target_league.lower() == "standard":
            try:
                idx = _http_json("https://poe.ninja/poe2/api/data/index-state", timeout=5.0)
                for lg in (idx.get("economyLeagues") or []):
                    nm = str(lg.get("name") or "").strip()
                    if nm and not lg.get("hardcore") and not lg.get("isPrivate"):
                        avail_leagues.append(nm)
                        if (not target_league or target_league.lower() == "standard") and nm.lower() != "standard":
                            target_league = nm
                for lg in (idx.get("oldEconomyLeagues") or []):
                    nm = str(lg.get("name") or "").strip()
                    if nm and not lg.get("hardcore") and not lg.get("isPrivate") and nm not in avail_leagues:
                        avail_leagues.append(nm)
                        if (not target_league or target_league.lower() == "standard") and lg.get("indexed"):
                            target_league = nm
            except Exception:
                pass
        if not target_league:
            target_league = (self.cfg.get("global_league") or "").strip() or "Conquerors of Wraeclast"

        def _fetch_one(mode: str, api_type: str) -> dict[str, Any] | None:
            u = (
                f"https://poe.ninja/poe2/api/economy/{mode}/overview"
                f"?league={urllib.parse.quote(target_league)}&type={urllib.parse.quote(api_type)}"
            )
            try:
                return _http_json(u, timeout=7.0)
            except Exception:
                return None

        # 先探测 Currency；若 poe.ninja 不可达则立即中止，绝不阻塞等待超时
        first_type, first_cat = self._POE_NINJA_EXCHANGE_TYPES[0]
        first_data = _fetch_one("exchange/current", first_type)
        if not isinstance(first_data, dict) or not first_data.get("lines"):
            return {}

        ex_payloads: list[tuple[str, str, dict[str, Any]]] = [(first_type, first_cat, first_data)]
        stash_payloads: list[tuple[str, str, dict[str, Any]]] = []
        rest_jobs: list[tuple[str, str, str]] = [
            ("exchange/current", at, cz) for at, cz in self._POE_NINJA_EXCHANGE_TYPES[1:]
        ] + [
            ("stash/current/item", at, cz) for at, cz in self._POE_NINJA_STASH_TYPES
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futs = {pool.submit(_fetch_one, md, at): (md, at, cz) for md, at, cz in rest_jobs}
            for fut in concurrent.futures.as_completed(futs):
                md, at, cz = futs[fut]
                try:
                    d = fut.result()
                except Exception:
                    d = None
                if isinstance(d, dict) and d.get("lines"):
                    if md == "exchange/current":
                        ex_payloads.append((at, cz, d))
                    else:
                        stash_payloads.append((at, cz, d))

        rates: dict[str, float] = {"divine": 1.0, "exalted": 0.0, "chaos": 0.0}
        all_items: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()

        for api_type, cat_zh, data in ex_payloads:
            core = data.get("core") or {}
            units = self._ninja_quote_units(data)
            div_unit = float(units.get("divine") or 0.0)
            if div_unit <= 0:
                continue
            for rk in ("exalted", "chaos"):
                if not rates[rk] and units.get(rk):
                    rates[rk] = units[rk] / div_unit

            item_meta = {str(it.get("id") or ""): it for it in (data.get("items") or [])}
            for core_it in (core.get("items") or []):
                cid = str(core_it.get("id") or "")
                if cid and cid not in item_meta:
                    item_meta[cid] = core_it

            for ln in (data.get("lines") or []):
                iid = str(ln.get("id") or "")
                meta = item_meta.get(iid) or {}
                name_en = str(meta.get("name") or iid).strip()
                if not name_en:
                    continue
                dedup_k = (api_type, name_en.lower())
                if dedup_k in seen_keys:
                    continue
                seen_keys.add(dedup_k)

                div_val = float(ln.get("primaryValue") or 0.0) * div_unit
                ex_val = round(div_val * rates["exalted"], 2) if rates["exalted"] > 0 else 0.0
                ch_val = round(div_val * rates["chaos"], 2) if rates["chaos"] > 0 else 0.0
                vol_div = float(ln.get("volumePrimaryValue") or 0.0) * div_unit
                name_cn = _BASE_EN_TO_CN.get(name_en.lower()) or _EN_TO_CN.get(name_en.lower()) or name_en

                all_items.append({
                    "id": iid,
                    "name_en": name_en,
                    "name_cn": name_cn,
                    "category": cat_zh,
                    "api_type": api_type,
                    "divine": round(div_val, 4),
                    "chaos": ch_val,
                    "exalted": ex_val,
                    "change_7d_pct": round(float((ln.get("sparkline") or {}).get("totalChange") or 0.0), 1),
                    "volume_div": round(vol_div, 1),
                })

        for api_type, cat_zh, data in stash_payloads:
            units = self._ninja_quote_units(data)
            div_unit = float(units.get("divine") or 0.0)
            if div_unit <= 0:
                continue
            for rk in ("exalted", "chaos"):
                if not rates[rk] and units.get(rk):
                    rates[rk] = units[rk] / div_unit

            grouped: dict[str, list[dict[str, Any]]] = {}
            for ln in (data.get("lines") or []):
                nm = str(ln.get("name") or "").strip()
                if nm:
                    grouped.setdefault(nm.lower(), []).append(ln)

            for nm_low, grp in grouped.items():
                best = self._pick_stash_representative(api_type, grp)
                name_en = str(best.get("name") or "").strip()
                dedup_k = (api_type, nm_low)
                if not name_en or dedup_k in seen_keys:
                    continue
                seen_keys.add(dedup_k)
                div_val = float(best.get("primaryValue") or 0.0) * div_unit
                if div_val <= 0:
                    continue
                ex_val = round(div_val * rates["exalted"], 2) if rates["exalted"] > 0 else 0.0
                ch_val = round(div_val * rates["chaos"], 2) if rates["chaos"] > 0 else 0.0
                sp = best.get("sparkLine") or best.get("sparkline") or {}
                if api_type.startswith("Unique"):
                    name_cn = _UNIQUE_EN_TO_CN.get(nm_low) or _EN_TO_CN.get(nm_low) or name_en
                else:
                    name_cn = _BASE_EN_TO_CN.get(nm_low) or _EN_TO_CN.get(nm_low) or name_en
                all_items.append({
                    "id": str(best.get("detailsId") or best.get("id") or nm_low),
                    "name_en": name_en,
                    "name_cn": name_cn,
                    "base_type": str(best.get("baseType") or "").strip(),
                    "category": cat_zh,
                    "api_type": api_type,
                    "divine": round(div_val, 4),
                    "chaos": ch_val,
                    "exalted": ex_val,
                    "change_7d_pct": round(float(sp.get("totalChange") or 0.0), 1),
                    "volume_div": 0.0,
                    "listings": int(best.get("listingCount") or 0),
                })

        if not all_items:
            return {}
        if not any(it["name_en"].lower() == "divine orb" for it in all_items):
            all_items.insert(0, {
                "id": "divine",
                "name_en": "Divine Orb",
                "name_cn": "神圣石",
                "category": "通货",
                "api_type": "Currency",
                "divine": 1.0,
                "chaos": round(rates["chaos"], 2),
                "exalted": round(rates["exalted"], 1),
                "change_7d_pct": 0.0,
                "volume_div": 0.0,
            })

        return {
            "ok": True,
            "source": "poe.ninja/poe2 (direct)",
            "league": target_league,
            "available_leagues": avail_leagues or [target_league],
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "rates": {
                "divine_to_exalted": round(rates["exalted"], 2),
                "divine_to_chaos": round(rates["chaos"], 2),
            },
            "categories": [cz for _, cz in (self._POE_NINJA_EXCHANGE_TYPES + self._POE_NINJA_STASH_TYPES)],
            "item_count": len(all_items),
            "items": all_items,
        }

    def sync_market(self, force: bool = False) -> dict[str, Any]:
        """从 poe2lab.cc 拉取 30 分钟自动更新的实时行情（含国际服全量 + 可选国服实盘），失败或条目过少时自动回退直连 poe.ninja 14 大类。"""
        now = time.time()
        if not force and self.market_snap.get("items") and (now - self.last_market_fetch) < 1500:
            return self.get_market_summary()
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        url = f"{base}/api/market/prices?limit=2000"
        data: dict[str, Any] | None = None
        primary_err = ""
        try:
            data = _http_json(url, timeout=14.0)
        except urllib.error.HTTPError as he:
            if he.code == 422:
                # 兼容尚未升级 limit 上限的旧版远端服务端
                for fb_lim in (1500, 500):
                    try:
                        data = _http_json(f"{base}/api/market/prices?limit={fb_lim}", timeout=10.0)
                        break
                    except Exception as exc2:
                        primary_err = str(exc2)[:180]
            else:
                primary_err = str(he)[:180]
        except Exception as exc:
            primary_err = str(exc)[:180]

        items_list = (data or {}).get("items") if isinstance(data, dict) else None
        has_forgemarks = isinstance(items_list, list) and any(
            str(it.get("api_type") or "") == "Forgemarks" for it in items_list
        )
        if not isinstance(items_list, list) or len(items_list) < 100 or not has_forgemarks:
            # 远端不可达或尚未包含 1.0 熔炉印记/先驱碑牌/暗金时，回退直连 poe.ninja 全量 23 类行情
            league_hint = (
                str((data or {}).get("league") or "").strip()
                or str(self.market_snap.get("league") or "").strip()
                or str(self.cfg.get("global_league") or "").strip()
            )
            try:
                fb_data = self._fetch_poe_ninja_direct(league_hint=league_hint)
            except Exception:
                fb_data = {}
            if fb_data and len(fb_data.get("items") or []) >= max(len(items_list or []), 100):
                # 保留已有或远端返回的 cn_live 国服实盘信息
                cn_live_keep = (data or {}).get("cn_live") or self.market_snap.get("cn_live")
                if cn_live_keep:
                    fb_data["cn_live"] = cn_live_keep
                data = fb_data
                items_list = fb_data.get("items") or []
                primary_err = ""

        if isinstance(data, dict) and items_list:
            data["_fetched_ts"] = now
            self.market_snap = data
            self.last_market_fetch = now
            MARKET_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            MARKET_CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            cur_lg = (self.cfg.get("global_league") or "").strip()
            if data.get("league") and cur_lg in ("", "Standard"):
                self.cfg.update({"global_league": data["league"]})
            return self.get_market_summary()

        if primary_err:
            return {**self.get_market_summary(), "sync_error": primary_err}
        return self.get_market_summary()

    def _get_raw_intl_rates(self) -> tuple[float, float]:
        """读取国际服原始实时行情汇率 (divine_to_exalted, divine_to_chaos)，不含本地自定义覆写。"""
        rates = (self.market_snap or {}).get("rates") or {}
        intl_de = max(1.0, float(rates.get("divine_to_exalted") or 180.0))
        intl_dc = max(1.0, float(rates.get("divine_to_chaos") or 60.0))
        return intl_de, intl_dc

    @staticmethod
    def _norm_cn_live_key(s: str) -> str:
        t = str(s or "").strip().lower()
        return re.sub(r"[\s'’`\-·•_()（）\[\]【】]+", "", t)

    def _get_cn_live_context(self) -> dict[str, Any]:
        """读取 >=50 项完整国服实盘行情，构建缓存索引与真实国服汇率。"""
        cn_live = (self.market_snap or {}).get("cn_live")
        if not isinstance(cn_live, dict) or not cn_live.get("available"):
            return {"active": False, "item_count": 0, "d2e": 0.0, "d2c": 0.0, "by_norm": {}, "items": [], "provider": "", "source": "", "updated_at": ""}
        items = cn_live.get("items") if isinstance(cn_live.get("items"), list) else []
        pmap = cn_live.get("prices_map") if isinstance(cn_live.get("prices_map"), dict) else {}
        cnt = int(cn_live.get("item_count") or len(items) or 0)
        rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}
        d2e = float(rates.get("divine_to_exalted") or 0.0)
        d2c = float(rates.get("divine_to_chaos") or 0.0)
        if cnt < 50 or d2e <= 10.0:
            return {"active": False, "item_count": cnt, "d2e": 0.0, "d2c": 0.0, "by_norm": {}, "items": [], "provider": "", "source": "", "updated_at": ""}

        sig = (id(cn_live), cnt, str(cn_live.get("updated_at") or ""), round(d2e, 2))
        if getattr(self, "_cn_live_cache_sig", None) == sig and getattr(self, "_cn_live_cache_ctx", None):
            return self._cn_live_cache_ctx

        by_norm: dict[str, dict[str, Any]] = {}
        alias_pairs = (
            ("阿曼娜姆的凝视", "埃曼纳姆的凝视", "amanamu's gaze"),
            ("泰克罗德的凝视", "特克罗的凝视", "tecrod's gaze"),
            ("古加尔的凝视", "kurgal's gaze"),
            ("神圣石", "divine orb"),
            ("崇高石", "exalted orb"),
            ("混沌石", "chaos orb"),
            ("剥离石", "orb of annulment"),
            ("卡兰德的魔镜", "mirror of kalandra"),
        )
        alias_expand: dict[str, tuple[str, ...]] = {}
        for grp in alias_pairs:
            for g in grp:
                alias_expand[self._norm_cn_live_key(g)] = grp

        def _reg(rec: dict[str, Any], extra: str = ""):
            for cand in (extra, str(rec.get("name_en") or ""), str(rec.get("name_cn") or "")):
                nk = self._norm_cn_live_key(cand)
                if not nk:
                    continue
                by_norm.setdefault(nk, rec)
                for al in alias_expand.get(nk, ()):
                    by_norm.setdefault(self._norm_cn_live_key(al), rec)

        for ci in items:
            if isinstance(ci, dict):
                _reg(ci)
        for k_raw, v_rec in pmap.items():
            if isinstance(v_rec, dict):
                _reg(v_rec, str(k_raw or ""))

        if d2c <= 0.5:
            ch_rec = by_norm.get(self._norm_cn_live_key("Chaos Orb"))
            if isinstance(ch_rec, dict):
                ch_ex = float(ch_rec.get("exalted") or 0.0)
                if ch_ex > 0.2:
                    d2c = d2e / ch_ex
        if d2c <= 0.5:
            _, intl_dc = self._get_raw_intl_rates()
            d2c = intl_dc

        ctx = {
            "active": True,
            "item_count": cnt,
            "d2e": round(d2e, 2),
            "d2c": round(d2c, 2),
            "by_norm": by_norm,
            "items": items,
            "provider": str(cn_live.get("provider") or ""),
            "source": str(cn_live.get("source") or "国服实盘行情"),
            "updated_at": str(cn_live.get("updated_at") or ""),
        }
        self._cn_live_cache_sig = sig
        self._cn_live_cache_ctx = ctx
        return ctx

    def _lookup_cn_live_item(self, *names: str) -> dict[str, Any] | None:
        ctx = self._get_cn_live_context()
        if not ctx["active"]:
            return None
        by_norm = ctx["by_norm"]
        for nm in names:
            nk = self._norm_cn_live_key(nm)
            if nk and nk in by_norm:
                return by_norm[nk]
        return None

    def get_market_summary(self) -> dict[str, Any]:
        snap = self.market_snap or {}
        rates = snap.get("rates") or {}
        cn_live = snap.get("cn_live") or {}
        cn_ctx = self._get_cn_live_context()
        snap_items = snap.get("items") or []
        intl_de, intl_dc = self._get_raw_intl_rates()
        cn_base_de = cn_ctx["d2e"] if cn_ctx["active"] else intl_de
        cn_base_dc = cn_ctx["d2c"] if cn_ctx["active"] else intl_dc
        cn_cp = get_realm_custom_prices(self.cfg, "cn")
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0)
        eff_cn_de, eff_cn_dc, eff_cn_custom = resolve_effective_custom_rates(
            cn_base_de, cn_base_dc, cn_cp, legacy_cn_de=legacy_cn_de
        )

        cn_by_norm = cn_ctx["by_norm"] if cn_ctx["active"] else {}
        seen_cn_norm: set[str] = set()
        all_items_compact: list[dict[str, Any]] = []
        for it in snap_items:
            if not isinstance(it, dict):
                continue
            en_nm = str(it.get("name_en") or "")
            cn_nm = str(it.get("name_cn") or "")
            rec: dict[str, Any] = {
                "en": en_nm,
                "cn": cn_nm,
                "cat": str(it.get("category") or ""),
                "d": round(float(it.get("divine") or 0.0), 4),
                "e": round(float(it.get("exalted") or 0.0), 2),
            }
            if cn_by_norm:
                hit = cn_by_norm.get(self._norm_cn_live_key(en_nm)) or cn_by_norm.get(self._norm_cn_live_key(cn_nm))
                if hit:
                    rec["cn_d"] = round(float(hit.get("divine") or 0.0), 4)
                    rec["cn_e"] = round(float(hit.get("exalted") or 0.0), 2)
                    rec["cn_live"] = True
                    seen_cn_norm.add(self._norm_cn_live_key(str(hit.get("name_en") or hit.get("name_cn") or "")))
            all_items_compact.append(rec)

        # 补充仅在国服 577 项实盘中出现、国际服列表未收录的条目（确保自定义物价工坊可搜到全部国服实盘）
        if cn_ctx["active"]:
            for ci in cn_ctx["items"]:
                if not isinstance(ci, dict):
                    continue
                en_nm = str(ci.get("name_en") or "")
                cn_nm = str(ci.get("name_cn") or "")
                nk = self._norm_cn_live_key(en_nm or cn_nm)
                if not nk or nk in seen_cn_norm:
                    continue
                seen_cn_norm.add(nk)
                all_items_compact.append({
                    "en": en_nm,
                    "cn": cn_nm,
                    "cat": str(ci.get("category") or "通货"),
                    "d": round(float(ci.get("divine") or 0.0), 4),
                    "e": round(float(ci.get("exalted") or 0.0), 2),
                    "cn_d": round(float(ci.get("divine") or 0.0), 4),
                    "cn_e": round(float(ci.get("exalted") or 0.0), 2),
                    "cn_live": True,
                })

        top_items_out: list[dict[str, Any]] = []
        for it in snap_items[:120]:
            if not isinstance(it, dict):
                continue
            row = dict(it)
            if cn_by_norm:
                hit = cn_by_norm.get(self._norm_cn_live_key(str(it.get("name_en") or ""))) or cn_by_norm.get(self._norm_cn_live_key(str(it.get("name_cn") or "")))
                if hit:
                    row["cn_divine"] = round(float(hit.get("divine") or 0.0), 4)
                    row["cn_exalted"] = round(float(hit.get("exalted") or 0.0), 2)
                    row["cn_chaos"] = round(float(hit.get("chaos") or 0.0), 2)
                    row["cn_live"] = True
                    if hit.get("change_pct") is not None:
                        row["cn_change_pct"] = hit.get("change_pct")
            top_items_out.append(row)

        return {
            "ok": bool(snap_items),
            "league": snap.get("league") or self.cfg.get("global_league") or "Conquerors of Wraeclast",
            "league_cn": snap.get("league_cn") or "瓦尔克拉斯征服者",
            "available_leagues": snap.get("available_leagues") or [],
            "available_leagues_cn": snap.get("available_leagues_cn") or {},
            "updated_at": snap.get("updated_at") or "离线缓存",
            "rates": {
                "divine_to_exalted": float(rates.get("divine_to_exalted") or 150),
                "divine_to_chaos": float(rates.get("divine_to_chaos") or 60),
            },
            "effective_cn_rates": {
                "divine_to_exalted": round(eff_cn_de, 2),
                "divine_to_chaos": round(eff_cn_dc, 2),
                "is_custom": bool(eff_cn_custom),
                "is_cn_live": bool(cn_ctx["active"] and not eff_cn_custom),
            },
            "item_count": len(snap_items),
            "auto_refresh": snap.get("auto_refresh") or {"interval_min": 30},
            "cn_live": {
                "available": bool(cn_live.get("available")),
                "full": bool(cn_ctx["active"]),
                "provider": cn_ctx["provider"] or str(cn_live.get("provider") or ""),
                "source": cn_ctx["source"] or str(cn_live.get("source") or ""),
                "item_count": int(cn_live.get("item_count") or 0),
                "updated_at": cn_live.get("updated_at") or "",
                "rates": cn_live.get("rates") or {},
            },
            "top_items": top_items_out,
            "all_items_compact": all_items_compact,
            "top25_en": list(TOP25_CN_HOT_ITEMS_EN),
        }

    def get_effective_rates(self, is_cn: bool = False) -> tuple[float, float]:
        """获取当前区服实时 (divine_to_exalted, divine_to_chaos)；优先级：用户自定义 > 国服实盘 > 国际服参考。"""
        intl_de, intl_dc = self._get_raw_intl_rates()
        base_de, base_dc = intl_de, intl_dc
        if is_cn:
            cn_ctx = self._get_cn_live_context()
            if cn_ctx["active"]:
                base_de, base_dc = cn_ctx["d2e"], cn_ctx["d2c"]
        realm_cp = get_realm_custom_prices(self.cfg, "cn" if is_cn else "global")
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if is_cn else 0.0
        d2e, d2c, _ = resolve_effective_custom_rates(
            base_de, base_dc, realm_cp, legacy_cn_de=legacy_cn_de
        )
        return d2e, d2c

    def _get_currency_ex_map(self, is_cn: bool = False) -> dict[str, float]:
        """P1-5: 基于 market_snap['items'] 动态构建完整 Trade2 currency slug -> exalted 换算表（严禁模糊子串换算）。"""
        d2e, d2c = self.get_effective_rates(is_cn=is_cn)
        items = self.market_snap.get("items") or []
        realm_cp = get_realm_custom_prices(self.cfg, "cn" if is_cn else "global")
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if is_cn else 0.0
        legacy_cn_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0)) if is_cn else 1.0
        cp_sig = (
            bool(realm_cp.get("enabled")),
            realm_cp.get("updated_at", 0),
            len(realm_cp.get("items") or {}),
            realm_cp.get("global_mult", 1.0),
            tuple(sorted((realm_cp.get("category_mults") or {}).items())),
        )
        key = (id(items), len(items), bool(is_cn), round(d2e, 2), round(d2c, 2), cp_sig)
        if self._cur_map_key == key and self._cur_ex_map:
            return self._cur_ex_map

        c_ex = round(d2e / d2c, 4) if d2c > 0 else 4.0
        cur_map: dict[str, float] = {
            "exalted": 1.0,
            "exa": 1.0,
            "exalted-orb": 1.0,
            "divine": d2e,
            "div": d2e,
            "divine-orb": d2e,
            "chaos": c_ex,
            "chaos-orb": c_ex,
            "mirror": d2e * 1000.0,
            "mirror-of-kalandra": d2e * 1000.0,
            "annul": max(5.0, d2e * 0.20),
            "orb-of-annulment": max(5.0, d2e * 0.20),
            "chance": max(1.0, c_ex),
            "orb-of-chance": max(1.0, c_ex),
            "alch": 1.0,
            "orb-of-alchemy": 1.0,
            "regal": 0.9,
            "regal-orb": 0.9,
            "vaal": 2.0,
            "vaal-orb": 2.0,
            "transmute": 0.2,
            "orb-of-transmutation": 0.2,
            "aug": 0.2,
            "orb-of-augmentation": 0.2,
            "scroll": 0.01,
            "wisdom": 0.01,
            "scroll-of-wisdom": 0.01,
            "greater-exalted": max(5.0, d2e * 0.05),
            "greater-exalted-orb": max(5.0, d2e * 0.05),
            "perfect-exalted": max(30.0, d2e * 1.5),
            "perfect-exalted-orb": max(30.0, d2e * 1.5),
            "greater-chaos": max(5.0, c_ex * 2.5),
            "greater-chaos-orb": max(5.0, c_ex * 2.5),
            "perfect-chaos": max(30.0, d2e * 1.5),
            "perfect-chaos-orb": max(30.0, d2e * 1.5),
            "fracturing": max(30.0, d2e * 2.0),
            "fracturing-orb": max(30.0, d2e * 2.0),
            "hinekoras-lock": max(1000.0, d2e * 250.0),
            "hinekora": max(1000.0, d2e * 250.0),
            "lock": max(1000.0, d2e * 250.0),
        }

        intl_de, intl_dc = self._get_raw_intl_rates()
        cn_ctx = self._get_cn_live_context() if is_cn else {"active": False, "by_norm": {}}
        base_de = cn_ctx["d2e"] if cn_ctx["active"] else intl_de
        base_dc = cn_ctx["d2c"] if cn_ctx["active"] else intl_dc
        cn_by_norm = cn_ctx["by_norm"] if cn_ctx["active"] else {}

        for it in items:
            if not isinstance(it, dict):
                continue
            api_t = str(it.get("api_type") or "")
            cat = str(it.get("category") or "")
            if api_t not in ("Currency", "") and cat not in ("通货", ""):
                continue
            iid = str(it.get("id") or "").strip().lower()
            en_slug = re.sub(r"[^a-z0-9]+", "-", str(it.get("name_en") or "").strip().lower().replace("'", "")).strip("-")
            raw_div = it.get("divine")
            raw_ex = it.get("exalted")
            if cn_by_norm:
                cn_h = cn_by_norm.get(self._norm_cn_live_key(str(it.get("name_en") or ""))) or cn_by_norm.get(self._norm_cn_live_key(str(it.get("name_cn") or "")))
                if cn_h:
                    raw_div = cn_h.get("divine")
                    raw_ex = cn_h.get("exalted")
            res_p = resolve_item_price_with_custom(
                it.get("name_en"),
                it.get("name_cn"),
                cat,
                raw_div,
                raw_ex,
                intl_de=base_de,
                intl_dc=base_dc,
                realm_cp=realm_cp,
                legacy_cn_de=legacy_cn_de,
                legacy_cn_mult=legacy_cn_mult,
            )
            eff_ex = float(res_p.get("exalted") or 0.0)
            if eff_ex <= 0 and not res_p.get("suppressed"):
                continue
            if iid in ("exalted", "divine", "chaos"):
                eff_ex = 1.0 if iid == "exalted" else (d2e if iid == "divine" else c_ex)
            elif res_p.get("suppressed"):
                continue
            if iid:
                cur_map[iid] = eff_ex
                for alias in _CURRENCY_SLUG_ALIASES.get(iid, ()):
                    cur_map[alias] = eff_ex
                if iid.endswith("-orb"):
                    cur_map.setdefault(iid[:-4], eff_ex)
            if en_slug:
                cur_map[en_slug] = eff_ex

        cur_map["exalted"] = cur_map["exa"] = cur_map["exalted-orb"] = 1.0
        cur_map["divine"] = cur_map["div"] = cur_map["divine-orb"] = d2e
        cur_map["chaos"] = cur_map["chaos-orb"] = c_ex

        self._cur_map_key = key
        self._cur_ex_map = cur_map
        return cur_map

    def currency_to_exalted(self, cur: str, amount: float, *, is_cn: bool = False) -> float:
        """将任意官方 Trade2 标价币种 slug 精确折算为崇高石 (E)，杜绝 perfect-chaos/mirror/annul/scroll 错算！"""
        amt = float(amount or 0.0)
        if amt <= 0:
            return 0.0
        slug = (cur or "").strip().lower().replace("_", "-")
        if not slug:
            return amt
        cmap = self._get_currency_ex_map(is_cn=is_cn)
        unit = cmap.get(slug)
        if unit is None and slug.endswith("-orb"):
            unit = cmap.get(slug[:-4])
        if unit is None:
            unit = cmap.get(f"{slug}-orb")
        if unit is not None:
            return amt * unit
        return amt

    def _ensure_market_index(self) -> None:
        items = self.market_snap.get("items") or []
        key = (id(items), len(items))
        if self._mkt_idx_key == key and (self._mkt_by_en or self._mkt_uniq_by_en):
            return
        _ensure_item_map()
        by_en: dict[str, dict[str, Any]] = {}
        by_cn: dict[str, dict[str, Any]] = {}
        by_cn_c: dict[str, dict[str, Any]] = {}
        u_by_en: dict[str, dict[str, Any]] = {}
        u_by_cn: dict[str, dict[str, Any]] = {}
        u_by_cn_c: dict[str, dict[str, Any]] = {}
        for it in items:
            if not isinstance(it, dict):
                continue
            api_t = str(it.get("api_type") or "")
            cat_s = str(it.get("category") or "")
            is_u = api_t.startswith("Unique") or cat_s.startswith("传奇")
            t_en, t_cn, t_cnc = (u_by_en, u_by_cn, u_by_cn_c) if is_u else (by_en, by_cn, by_cn_c)
            en = str(it.get("name_en") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip()
            if en:
                t_en.setdefault(en, it)
            if cn:
                t_cn.setdefault(cn.lower(), it)
                sc = _to_sc(cn)
                if sc:
                    t_cn.setdefault(sc.lower(), it)
                ck = _compact_zh_key(cn)
                if ck:
                    t_cnc.setdefault(ck, it)
        self._mkt_idx_key = key
        self._mkt_by_en = by_en
        self._mkt_by_cn = by_cn
        self._mkt_by_cn_compact = by_cn_c
        self._mkt_uniq_by_en = u_by_en
        self._mkt_uniq_by_cn = u_by_cn
        self._mkt_uniq_by_cn_compact = u_by_cn_c

    def _find_market_item(
        self,
        name: str,
        base_type: str = "",
        *,
        rarity: str = "",
        item_class: str = "",
        trade2_category: str = "",
        gem_level: int = 0,
        unidentified: bool = False,
    ) -> dict[str, Any] | None:
        """P0-5: 严格分库精确匹配市价库（传奇暗金与通货/碑牌索引完全隔离，严禁普通/魔法/稀有装备或跨底材暗金误撞！）。"""
        items = self.market_snap.get("items") or []
        if not items:
            return None
        if unidentified:
            return None
        cat_low = (trade2_category or "").strip().lower()
        is_normal_tablet = bool(rarity == "普通" and cat_low == "map.tablet")
        if rarity in ("魔法", "稀有") or (rarity == "普通" and not is_normal_tablet):
            return None
        if rarity != "传奇" and not is_normal_tablet and (
            cat_low in _MARKET_BLOCKED_CATS or cat_low.startswith(_MARKET_BLOCKED_CAT_PREFIXES)
        ):
            return None

        _ensure_item_map()
        self._ensure_market_index()

        rn = (name or "").strip()
        rb = (base_type or "").strip()
        if "[dnt]" in rn.lower() or "[dnt]" in rb.lower():
            return None

        # 传奇暗金只查传奇分库；非传奇只查通货/印记/石板分库，100% 杜绝同名跨类碰撞
        is_unique_req = rarity == "传奇"
        idx_en = self._mkt_uniq_by_en if is_unique_req else self._mkt_by_en
        idx_cn = self._mkt_uniq_by_cn if is_unique_req else self._mkt_by_cn
        idx_cnc = self._mkt_uniq_by_cn_compact if is_unique_req else self._mkt_by_cn_compact

        rb_is_uncut_flux = bool(_normalize_uncut_or_flux_base_en(rb))
        is_named_distinct = bool(is_unique_req or (rn and rb and rn != rb and not rb_is_uncut_flux))
        if is_named_distinct:
            raw_cands = [rn] if rn else []
        elif rb_is_uncut_flux and rb and rb != rn:
            raw_cands = [rb, rn]
        else:
            raw_cands = [rn] if (not rb or rn == rb) else [rn, rb]
        raw_cands = [c for c in raw_cands if c]
        if not raw_cands:
            return None

        if not is_named_distinct and not rarity:
            for c in raw_cands:
                en_chk = c.lower() if not re.search(r"[\u4e00-\u9fff]", c) else _lookup_base_zh_to_en(c).lower()
                grp = _BASE_EN_GROUP.get(en_chk, "")
                if grp and grp not in _MARKET_ALLOWED_GROUPS:
                    return None

        if not is_unique_req and gem_level > 0:
            for c in raw_cands:
                uf_base = _normalize_uncut_or_flux_base_en(c)
                if uf_base:
                    leveled_en = f"{uf_base} (Level {gem_level})".lower()
                    hit_lv = idx_en.get(leveled_en)
                    if hit_lv:
                        return hit_lv

        for c in raw_cands:
            cl = c.lower()
            hit = idx_en.get(cl)
            if hit:
                return hit
            if is_named_distinct:
                en_u, _, u_ok = resolve_unique_for_realm(c, rb, "global", trade2_category=trade2_category)
                if u_ok and en_u:
                    hit = idx_en.get(en_u.lower())
                    if hit:
                        return hit
            else:
                en_m = _lookup_base_zh_to_en(c) or _lookup_zh_to_en(c)
                if en_m:
                    hit = idx_en.get(en_m.lower())
                    if hit:
                        return hit
            hit = idx_cn.get(cl)
            if hit:
                return hit
            sc = _to_sc(c)
            if sc:
                hit = idx_cn.get(sc.lower())
                if hit:
                    return hit
            ck = _compact_zh_key(c)
            if ck:
                hit = idx_cnc.get(ck)
                if hit:
                    return hit

        return None

    def _resolve_effective_realm(self, parsed: dict[str, Any]) -> tuple[str, str]:
        """严格尊重玩家在顶部手动选择的区服（绝不因为国际服打了中文汉化补丁就误跳国服！）。"""
        cfg_realm = self.cfg.get("realm") or "global"
        is_zh_txt = bool(parsed.get("is_cn"))
        if cfg_realm == "global" and is_zh_txt:
            return "global", "国际服（汉化客户端）· 已自动映射国际服官盘查价（点顶部「国际服 EN」可随时切服）"
        if cfg_realm == "cn" and not is_zh_txt:
            return "cn", "腾讯国服 · 已自动映射中文查国服集市（点顶部「国服 CN」可随时切服）"
        return cfg_realm, ""

    def query_official_trade2(
        self,
        parsed: dict[str, Any],
        realm: str,
        custom_filters: list[dict[str, Any]] | None = None,
        dps_min: float | None = None,
        equip_filters: dict[str, Any] | None = None,
        query_opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """直接请求官方 Trade2 搜索 API（国际服 pathofexile.com / 腾讯国服 poe.game.qq.com），支持 EE2 全快捷芯片、汉化国际服中英映射、暗金安全消歧、富挂单详情与按卖家去重防压价。"""
        sync_trade_net_config_from_store(self.cfg)
        qopts: dict[str, Any] = dict(query_opts) if isinstance(query_opts, dict) else (
            dict(parsed.get("_query_opts")) if isinstance(parsed.get("_query_opts"), dict) else {}
        )
        is_cn = realm == "cn"
        host = "https://poe.game.qq.com" if is_cn else "https://www.pathofexile.com"
        cfg_gl = (self.cfg.get("global_league") or "").strip()
        live_gl = (self.market_snap.get("league") or "").strip()
        league = (
            (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
            if is_cn
            else ((live_gl if cfg_gl in ("", "Standard") and live_gl else cfg_gl) or "Conquerors of Wraeclast")
        )
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()

        rarity = parsed.get("rarity") or ""
        raw_name = (parsed.get("name") or "").strip()
        raw_base = (parsed.get("base_type") or "").strip()
        ilvl = int(parsed.get("ilvl") or 0)
        quality = int(parsed.get("quality") or 0)
        gem_level = int(parsed.get("gem_level") or 0)
        sockets = int(parsed.get("sockets") or 0)
        waystone_tier = int(parsed.get("waystone_tier") or 0)
        tablet_uses = int(parsed.get("tablet_uses") or 0)
        area_level = int(parsed.get("area_level") or 0)
        delirious_pct = int(parsed.get("delirious_pct") or 0)
        corrupted = bool(parsed.get("corrupted"))
        unidentified = bool(parsed.get("unidentified"))
        is_uncut_gem = bool(parsed.get("is_uncut_gem"))
        is_flux = bool(parsed.get("is_flux"))
        stack_size = max(1, int(parsed.get("stack_size") or 1))
        cat_opt = str(parsed.get("trade2_category") or _infer_trade2_category(parsed.get("item_class") or "", raw_base)).strip()

        mkt_items = self.market_snap.get("items") or []
        unique_warning = ""

        if rarity == "传奇":
            if unidentified:
                q_name = ""
                q_base, _ = translate_item_text_for_realm(raw_base or raw_name, realm, mkt_items, base_only=True)
            else:
                q_name, q_base, u_resolved = resolve_unique_for_realm(
                    raw_name, raw_base, realm, trade2_category=cat_opt, market_items=mkt_items
                )
                if not u_resolved:
                    q_name = ""
        else:
            q_name, _ = translate_item_text_for_realm(raw_name, realm, mkt_items, base_only=True)
            q_base, _ = translate_item_text_for_realm(raw_base, realm, mkt_items, base_only=True)

        stat_filters: list[dict[str, Any]] = []
        seen_stat_ids: set[str] = set()
        for f in (custom_filters or []):
            sid = str(f.get("stat_id") or "").strip()
            sf_entry = build_trade2_stat_filter(sid, min_val=f.get("min"), max_val=f.get("max"))
            if sf_entry:
                stat_filters.append(sf_entry)
                seen_stat_ids.add(sf_entry["id"])

        if (cat_opt == "map.waystone" or waystone_tier > 0) and delirious_pct >= 20:
            if "enchant.stat_1715784068" not in seen_stat_ids:
                stat_filters.append({
                    "id": "enchant.stat_1715784068",
                    "value": {"min": int(math.floor(delirious_pct * 0.85))},
                })
                seen_stat_ids.add("enchant.stat_1715784068")

        applied_tablet_uses_min: int | None = None
        if cat_opt == "map.tablet" and "pseudo.pseudo_number_of_uses_remaining" not in seen_stat_ids:
            has_uses_opt = "tablet_uses_min" in qopts
            raw_uses_opt = qopts.get("tablet_uses_min") if has_uses_opt else None
            uses_disabled = has_uses_opt and (
                raw_uses_opt is False
                or raw_uses_opt == 0
                or (
                    raw_uses_opt is not None
                    and str(raw_uses_opt).strip().lower() in ("0", "off", "false", "none")
                )
            )
            eff_uses_min = 0
            if not uses_disabled:
                if has_uses_opt and raw_uses_opt not in (None, ""):
                    try:
                        eff_uses_min = max(0, int(float(raw_uses_opt)))
                    except Exception:
                        eff_uses_min = 0
                elif tablet_uses >= 4:
                    if tablet_uses >= 14:
                        eff_uses_min = tablet_uses - 2
                    elif tablet_uses >= 8:
                        eff_uses_min = tablet_uses - 2
                    else:
                        eff_uses_min = max(3, tablet_uses - 1)
            if eff_uses_min > 0:
                stat_filters.append({
                    "id": "pseudo.pseudo_number_of_uses_remaining",
                    "value": {"min": eff_uses_min},
                })
                seen_stat_ids.add("pseudo.pseudo_number_of_uses_remaining")
                applied_tablet_uses_min = eff_uses_min

        req_status = str(qopts.get("buyout_mode") or "").strip().lower()
        if req_status in ("securable", "available", "online", "any"):
            status_opt = req_status
        else:
            status_opt = "securable" if is_cn else "available"
        query_obj: dict[str, Any] = {
            "status": {"option": status_opt},
            "stats": [{"type": "and", "filters": stat_filters}],
        }
        filters_obj: dict[str, Any] = {}
        type_f: dict[str, Any] = {}
        equip_f: dict[str, Any] = {}
        map_f: dict[str, Any] = {}
        misc_f: dict[str, Any] = {}
        use_collapse = bool(qopts.get("collapse", True))
        trade_f: dict[str, Any] = {"collapse": {"option": "true"}} if use_collapse else {}
        cur_opt = str(qopts.get("currency_filter") or "").strip().lower()
        if cur_opt in ("exalted", "chaos", "divine"):
            trade_f["price"] = {"option": cur_opt}

        # 兜底识别魔法碑牌底材：即使调用方传入未清洗的魔法碑牌名，也绝不让 looks_like_magic_affix_name 丢弃 query_obj["type"]！
        is_recognized_tablet_base = False
        if cat_opt == "map.tablet":
            if (
                q_base.lower() in _CANONICAL_TABLET_EN_LOW
                or q_base in _CANONICAL_TABLET_CN_SET
                or _lookup_base_zh_to_en(q_base).lower() in _CANONICAL_TABLET_EN_LOW
            ):
                is_recognized_tablet_base = True
            else:
                ext_tb, ext_ok = _extract_clean_base_type(raw_base or raw_name, rarity)
                if ext_ok and ext_tb:
                    q_tb, _ = translate_item_text_for_realm(ext_tb, realm, mkt_items, base_only=True)
                    if q_tb:
                        q_base = q_tb
                        is_recognized_tablet_base = True

        looks_like_magic_affix_name = bool(
            rarity == "魔法"
            and not parsed.get("base_type_verified", False)
            and not is_recognized_tablet_base
            and (" " in q_base or "的" in q_base or "之" in q_base or " of " in q_base.lower())
        )
        eff_ws_filters: dict[str, int] = {}
        _valid_rarity_opts = ("normal", "magic", "rare", "nonunique", "unique")
        _non_base_ilvl_cats = ("map.waystone", "map.tablet", "map.logbook", "map.barya", "map.ultimatum", "sanctum.relic")
        has_explicit_rarity = "rarity_filter" in qopts
        raw_rar_opt = str(qopts.get("rarity_filter") or "").strip().lower()
        # 若原本是传奇暗金但用户在浮窗切换成「普通/魔法/稀有/非传奇/不限」，则改按同底材搜装，不强锁暗金名！
        unique_overridden_to_base = bool(
            rarity == "传奇"
            and has_explicit_rarity
            and raw_rar_opt != "unique"
        )

        if rarity == "传奇" and not unique_overridden_to_base:
            type_f["rarity"] = {"option": "unique"}
            if unidentified:
                if q_base:
                    query_obj["type"] = q_base
                elif cat_opt:
                    type_f["category"] = {"option": cat_opt}
                misc_f["identified"] = {"option": "false"}
            elif q_name and q_base and q_name != q_base:
                query_obj["name"] = q_name
                query_obj["type"] = q_base
            elif q_name and q_name != q_base:
                query_obj["name"] = q_name
            else:
                if q_base:
                    query_obj["type"] = q_base
                elif cat_opt:
                    type_f["category"] = {"option": cat_opt}
                unique_warning = "未能精确识别暗金名称，以下仅展示同底材传奇暗金参考"
        elif rarity in ("通货", "宝石"):
            uf_en_base = _normalize_uncut_or_flux_base_en(raw_base or raw_name) if (is_uncut_gem or is_flux) else ""
            if uf_en_base:
                if uf_en_base == "Thaumaturgic Flux" and gem_level > 0:
                    target_type_en = f"Thaumaturgic Flux (Level {gem_level})"
                else:
                    target_type_en = uf_en_base
                q_uf, _ = translate_item_text_for_realm(target_type_en, realm, mkt_items, base_only=True)
                query_obj["type"] = q_uf or target_type_en
                if gem_level > 0:
                    misc_f["gem_level"] = {"min": gem_level, "max": gem_level}
            else:
                if q_base or q_name:
                    query_obj["type"] = q_base or q_name
                elif cat_opt:
                    type_f["category"] = {"option": cat_opt}
                if rarity == "宝石":
                    if gem_level >= 20:
                        misc_f["gem_level"] = {"min": gem_level, "max": gem_level}
                    elif gem_level == 19:
                        misc_f["gem_level"] = {"min": 19}
                    if quality >= 15:
                        type_f["quality"] = {"min": quality}
                    if sockets >= 3:
                        misc_f["gem_sockets"] = {"min": sockets}
                    if corrupted:
                        misc_f["corrupted"] = {"option": "true"}
        else:
            if "equip_filters" in qopts and isinstance(qopts["equip_filters"], dict):
                eff_eq_f = qopts["equip_filters"]
            elif equip_filters is not None:
                eff_eq_f = equip_filters
            else:
                eff_eq_f = parsed.get("auto_equip_filters") if rarity == "稀有" else None
            if isinstance(eff_eq_f, dict):
                for ek in ("dps", "pdps", "edps", "es", "ev", "ar", "spirit", "ward", "block"):
                    ev_val = eff_eq_f.get(ek)
                    if ev_val not in (None, "") and float(ev_val) > 0:
                        fv = float(ev_val)
                        equip_f[ek] = {"min": int(fv) if fv.is_integer() else round(fv, 1)}
            if dps_min and dps_min > 0 and "dps" not in equip_f:
                equip_f["dps"] = {"min": round(float(dps_min), 1)}

            # 引路石（Waystone）4 维收益 + 怪物效能 + 复活次数 map_filters 精确装配
            _ws_filter_keys = ("map_iir", "map_packsize", "map_rare_monsters", "map_bonus", "map_magic_monsters", "map_revives")
            has_flat_ws = any(f"{wk}_min" in qopts for wk in _ws_filter_keys)
            has_nested_ws = isinstance(qopts.get("waystone_filters"), dict)
            ws_filters_explicit = bool(qopts.get("waystone_filters_explicit")) or has_flat_ws or has_nested_ws
            if cat_opt == "map.waystone" or waystone_tier > 0:
                if ws_filters_explicit:
                    if has_nested_ws:
                        for wk in _ws_filter_keys:
                            rv_w = qopts["waystone_filters"].get(wk)
                            if rv_w not in (None, "", False):
                                try:
                                    iv_w = int(float(rv_w))
                                    if iv_w > 0:
                                        eff_ws_filters[wk] = iv_w
                                except Exception:
                                    pass
                    for wk in _ws_filter_keys:
                        fk = f"{wk}_min"
                        if fk in qopts:
                            rv_w = qopts.get(fk)
                            if rv_w in (None, "", False, 0, "0"):
                                eff_ws_filters.pop(wk, None)
                            else:
                                try:
                                    iv_w = int(float(rv_w))
                                    if iv_w > 0:
                                        eff_ws_filters[wk] = iv_w
                                    else:
                                        eff_ws_filters.pop(wk, None)
                                except Exception:
                                    pass
                else:
                    for wk, rv_w in (parsed.get("auto_waystone_filters") or {}).items():
                        if wk in _ws_filter_keys and rv_w not in (None, "", False):
                            try:
                                iv_w = int(float(rv_w))
                                if iv_w > 0:
                                    eff_ws_filters[wk] = iv_w
                            except Exception:
                                pass
                for wk, iv_w in eff_ws_filters.items():
                    map_f[wk] = {"min": iv_w}

            has_smart_filter = bool(stat_filters or equip_f or eff_ws_filters)
            is_generic_cls = q_base.lower() in _GENERIC_ITEM_CLASSES_EN or q_base in _GENERIC_ITEM_CLASSES_ZH
            force_same_base = qopts.get("same_base")
            if cat_opt == "map.waystone" and force_same_base is not True:
                type_f["category"] = {"option": "map.waystone"}
            elif force_same_base is True and q_base and not is_generic_cls and not looks_like_magic_affix_name:
                query_obj["type"] = q_base
            elif force_same_base is False and cat_opt:
                type_f["category"] = {"option": cat_opt}
            elif has_smart_filter:
                if cat_opt:
                    type_f["category"] = {"option": cat_opt}
                if cat_opt == "map.tablet" and q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
                elif not cat_opt and q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
            else:
                if q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
                elif cat_opt:
                    type_f["category"] = {"option": cat_opt}
                elif q_base and not is_generic_cls:
                    query_obj["type"] = q_base

            # 底材自动带精确物品等级（普通白底材全等级自动带精确 ilvl；魔法做装底材无词缀或 ilvl>=75 自动带精确 ilvl，不再 -2 失真！）
            is_crafting_base_auto_ilvl = bool(
                ilvl > 0
                and cat_opt not in _non_base_ilvl_cats
                and (
                    rarity == "普通"
                    or (rarity == "魔法" and (not stat_filters or ilvl >= 75))
                )
            )
            if "ilvl_min" not in qopts:
                if is_crafting_base_auto_ilvl:
                    type_f["ilvl"] = {"min": ilvl}
                elif not has_smart_filter and ilvl >= 70 and cat_opt not in _non_base_ilvl_cats:
                    type_f["ilvl"] = {"min": ilvl}

            # 稀有度默认策略（未显式覆盖时：白底材锁普通、纯蓝底材锁魔法、稀有/带词魔法锁非传奇、引路石不限）
            if not has_explicit_rarity and cat_opt != "map.waystone":
                if rarity == "普通" and cat_opt not in _non_base_ilvl_cats:
                    type_f["rarity"] = {"option": "normal"}
                elif rarity == "魔法" and cat_opt not in ("map.waystone", "map.logbook", "map.barya", "map.ultimatum", "sanctum.relic"):
                    type_f["rarity"] = {"option": "nonunique" if stat_filters else "magic"}
                elif rarity == "稀有":
                    type_f["rarity"] = {"option": "nonunique"}

        # 应用 EE2 快捷芯片覆盖项（稀有度 / 物等 / 品质 / 插槽 / 腐化状态）
        if has_explicit_rarity:
            if raw_rar_opt in _valid_rarity_opts:
                type_f["rarity"] = {"option": raw_rar_opt}
            else:
                type_f.pop("rarity", None)
        if "ilvl_min" in qopts:
            raw_il = qopts.get("ilvl_min")
            if raw_il in (None, "", False, 0, "0"):
                type_f.pop("ilvl", None)
            else:
                try:
                    iv = int(float(raw_il))
                    if iv > 0:
                        type_f["ilvl"] = {"min": iv}
                    else:
                        type_f.pop("ilvl", None)
                except Exception:
                    pass
        if "quality_min" in qopts:
            raw_q = qopts.get("quality_min")
            if raw_q in (None, "", False, 0, "0"):
                type_f.pop("quality", None)
            else:
                try:
                    qv = int(float(raw_q))
                    if qv > 0:
                        type_f["quality"] = {"min": qv}
                    else:
                        type_f.pop("quality", None)
                except Exception:
                    pass
        if "sockets_min" in qopts:
            raw_s = qopts.get("sockets_min")
            if raw_s in (None, "", False, 0, "0"):
                if rarity == "宝石":
                    misc_f.pop("gem_sockets", None)
                else:
                    equip_f.pop("rune_sockets", None)
            else:
                try:
                    sv = int(float(raw_s))
                    if sv > 0:
                        if rarity == "宝石":
                            misc_f["gem_sockets"] = {"min": sv}
                        else:
                            equip_f["rune_sockets"] = {"min": sv}
                except Exception:
                    pass
        corr_opt = str(qopts.get("corrupted") or "").strip().lower()
        if corr_opt in ("true", "false"):
            misc_f["corrupted"] = {"option": corr_opt}
        elif corr_opt == "any":
            misc_f.pop("corrupted", None)

        if cat_opt == "map.waystone" or waystone_tier > 0:
            if waystone_tier > 0:
                map_f["map_tier"] = {"min": waystone_tier, "max": waystone_tier}
            if corrupted and corr_opt not in ("any", "false", "true"):
                misc_f["corrupted"] = {"option": "true"}

        if area_level > 0 and (
            cat_opt in ("map.barya", "map.ultimatum", "map.logbook")
            or any(k in f"{raw_name} {raw_base}".lower() for k in ("barya", "ultimatum", "logbook", "巨灵之币", "最后通牒", "探险日志", "先祖秘藏日志"))
        ):
            misc_f["area_level"] = {"min": area_level}

        if type_f:
            filters_obj["type_filters"] = {"filters": type_f}
        if equip_f:
            filters_obj["equipment_filters"] = {"filters": equip_f}
        if map_f:
            filters_obj["map_filters"] = {"filters": map_f}
        if misc_f:
            filters_obj["misc_filters"] = {"filters": misc_f}
        if trade_f:
            filters_obj["trade_filters"] = {"filters": trade_f}
        if filters_obj:
            query_obj["filters"] = filters_obj

        payload_body = {"query": query_obj, "sort": {"price": "asc"}}
        q_json = json.dumps(payload_body, ensure_ascii=False, separators=(",", ":"))
        q_encoded = urllib.parse.quote(q_json)
        portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={q_encoded}"

        cache_key = f"{realm}|{league}|{q_json}"
        now_ts = time.time()
        cached = self._trade_cache.get(cache_key)
        if cached and (now_ts - cached[0]) < 45.0:
            return dict(cached[1])

        if is_cn and not cookie_val:
            res_nc: dict[str, Any] = {
                "queried": False,
                "needs_cookie": True,
                "portal_url": portal_url,
                "league": league,
                "applied_mods_count": len(stat_filters),
                "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                "applied_tablet_uses_min": applied_tablet_uses_min,
                "applied_waystone_filters": eff_ws_filters,
                "applied_rarity": str((type_f.get("rarity") or {}).get("option") or ""),
                "applied_ilvl_min": int((type_f.get("ilvl") or {}).get("min") or 0),
                "category": cat_opt,
                "message": "腾讯国服官方集市需要本机 POESESSID 才能直拉精确挂单（仅存本机，在「设置」页 30 秒填入即可）。点「官盘集市 ↗」已自动带入同部位词缀条件！",
                "listings": [],
            }
            if unique_warning:
                res_nc["warning"] = unique_warning
            return res_nc

        search_url = f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        hdrs: dict[str, str] = {"Origin": host, "Referer": portal_url}
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"

        host_key = "cn" if is_cn else "global"
        fallback_note = ""
        try:
            self._rate_limiter.wait_slot(host_key)
            try:
                search_res, s_hdrs = _http_json_with_headers(
                    search_url,
                    method="POST",
                    body=payload_body,
                    headers=hdrs,
                    timeout=10.0,
                )
            except urllib.error.HTTPError as he_first:
                if he_first.code == 400:
                    retry_candidates: list[tuple[dict[str, Any], str]] = []
                    if ((query_obj.get("filters") or {}).get("trade_filters") or {}).get("filters", {}).get("collapse"):
                        rq_nc = json.loads(json.dumps(query_obj, ensure_ascii=False))
                        tf_nc = rq_nc.get("filters", {}).get("trade_filters", {}).get("filters", {})
                        tf_nc.pop("collapse", None)
                        if not tf_nc:
                            rq_nc.get("filters", {}).pop("trade_filters", None)
                        retry_candidates.append((rq_nc, ""))

                    def _preserve_critical_filters(rq: dict[str, Any]) -> None:
                        if rarity == "传奇":
                            rq.setdefault("filters", {}).setdefault("type_filters", {}).setdefault("filters", {})["rarity"] = {"option": "unique"}
                        if unidentified and rarity == "传奇":
                            rq.setdefault("filters", {}).setdefault("misc_filters", {}).setdefault("filters", {})["identified"] = {"option": "false"}
                        if waystone_tier > 0:
                            rq.setdefault("filters", {}).setdefault("map_filters", {}).setdefault("filters", {})["map_tier"] = {"min": waystone_tier, "max": waystone_tier}

                    if ("type" in query_obj or "name" in query_obj) and cat_opt:
                        rq_cat = json.loads(json.dumps(query_obj, ensure_ascii=False))
                        rq_cat.pop("type", None)
                        rq_cat.pop("name", None)
                        rq_cat.setdefault("filters", {}).setdefault("type_filters", {}).setdefault("filters", {})["category"] = {"option": cat_opt}
                        tf_c = rq_cat.get("filters", {}).get("trade_filters", {}).get("filters", {})
                        tf_c.pop("collapse", None)
                        if not tf_c:
                            rq_cat.get("filters", {}).pop("trade_filters", None)
                        _preserve_critical_filters(rq_cat)
                        retry_candidates.append((rq_cat, "已自动按同部位类型查价"))
                    elif stat_filters:
                        rq_st = json.loads(json.dumps(query_obj, ensure_ascii=False))
                        rq_st["stats"] = [{"type": "and", "filters": []}]
                        if not rq_st.get("type") and cat_opt:
                            rq_st.setdefault("filters", {}).setdefault("type_filters", {}).setdefault("filters", {})["category"] = {"option": cat_opt}
                        _preserve_critical_filters(rq_st)
                        retry_candidates.append((rq_st, "部分词缀官盘 ID 不兼容，已自动放宽为同部位查价"))

                    last_he = he_first
                    search_res = {}
                    s_hdrs = {}
                    succeeded = False
                    for rq_try, note_try in retry_candidates:
                        retry_body = {"query": rq_try, "sort": {"price": "asc"}}
                        try:
                            self._rate_limiter.wait_slot(host_key)
                            search_res, s_hdrs = _http_json_with_headers(
                                search_url,
                                method="POST",
                                body=retry_body,
                                headers=hdrs,
                                timeout=10.0,
                            )
                            q_json_r = json.dumps(retry_body, ensure_ascii=False, separators=(",", ":"))
                            portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={urllib.parse.quote(q_json_r)}"
                            fallback_note = note_try
                            succeeded = True
                            break
                        except urllib.error.HTTPError as he_next:
                            last_he = he_next
                            if he_next.code != 400:
                                raise
                    if not succeeded:
                        raise last_he
                else:
                    raise
            self._rate_limiter.observe_headers(host_key, s_hdrs)
            via_cloud_relay = bool(s_hdrs and str(s_hdrs.get("X-PoE2Lab-Via") or "").lower() == "cloud_relay")
            qid = search_res.get("id") or ""
            # 单次拉取前 10 条实盘挂单（1 次 fetch 替代 2 次，查询延迟与限流消耗直接减半！）
            ids = (search_res.get("result") or [])[:10]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url
            if not ids:
                empty_res: dict[str, Any] = {
                    "queried": True,
                    "total": total,
                    "league": league,
                    "portal_url": result_url,
                    "via_cloud_relay": via_cloud_relay,
                    "applied_mods_count": len(stat_filters),
                    "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                    "applied_tablet_uses_min": applied_tablet_uses_min,
                    "applied_waystone_filters": eff_ws_filters,
                    "applied_status": status_opt,
                    "category": cat_opt,
                    "listings": [],
                    "message": "当前条件在售 0 件（可放宽数值下限、取消次要词缀或切换快捷芯片）",
                }
                if unique_warning:
                    empty_res["warning"] = unique_warning
                self._trade_cache[cache_key] = (now_ts, empty_res)
                return empty_res

            fetched_entries: list[dict[str, Any]] = []
            fetch_url = f"{host}/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(qid)}&realm=poe2"
            self._rate_limiter.wait_slot(host_key)
            fetch_res, f_hdrs = _http_json_with_headers(fetch_url, method="GET", headers=hdrs, timeout=10.0)
            self._rate_limiter.observe_headers(host_key, f_hdrs)
            if f_hdrs and str(f_hdrs.get("X-PoE2Lab-Via") or "").lower() == "cloud_relay":
                via_cloud_relay = True
            fetched_entries.extend(fetch_res.get("result") or [])

            listings: list[dict[str, Any]] = []
            d2e, d2c = self.get_effective_rates(is_cn=is_cn)

            for entry in fetched_entries:
                lst = entry.get("listing") or {}
                price = lst.get("price") or {}
                amt = float(price.get("amount") or 0)
                cur = str(price.get("currency") or "").lower()
                if amt <= 0:
                    continue
                acct_obj = lst.get("account") or {}
                acct = acct_obj.get("name") or ""
                ign = acct_obj.get("lastCharacterName") or acct
                indexed = str(lst.get("indexed") or "")
                ex_eq = self.currency_to_exalted(cur, amt, is_cn=is_cn)
                cur_short = _TRADE_CUR_SHORT.get(cur, cur.upper()[:6])
                amt_disp = int(amt) if float(amt).is_integer() else round(amt, 2)
                hideout_token = str(lst.get("hideout_token") or "").strip()
                whisper_token = str(lst.get("whisper_token") or "").strip()
                whisper_txt = str(lst.get("whisper") or "").strip()
                fee_gold = int(lst.get("fee") or 0)
                stash_obj = lst.get("stash") or {}
                item_obj = entry.get("item") or {}
                ext_obj = item_obj.get("extended") or {}
                card_info = _extract_listing_item_card(item_obj, is_cn=is_cn)
                it_socks = len(item_obj.get("sockets") or [])
                it_qual = int(card_info.get("quality") or 0)
                it_spirit = int(card_info.get("spirit") or 0)
                ws_props = card_info.get("waystone_props") or {}
                stats_brief: list[str] = []
                if ws_props:
                    if int(ws_props.get("iir") or 0) > 0:
                        stats_brief.append(f"稀+{int(ws_props['iir'])}%")
                    if int(ws_props.get("packsize") or 0) > 0:
                        stats_brief.append(f"群+{int(ws_props['packsize'])}%")
                    if int(ws_props.get("rare_monsters") or 0) > 0:
                        stats_brief.append(f"怪+{int(ws_props['rare_monsters'])}%")
                    if int(ws_props.get("drop_chance") or 0) > 0:
                        stats_brief.append(f"掉+{int(ws_props['drop_chance'])}%")
                if float(ext_obj.get("dps") or 0) >= 30:
                    stats_brief.append(f"{int(round(float(ext_obj['dps'])))}DPS")
                if int(ext_obj.get("es") or 0) >= 50:
                    stats_brief.append(f"盾{int(ext_obj['es'])}")
                if int(ext_obj.get("ev") or 0) >= 100:
                    stats_brief.append(f"闪{int(ext_obj['ev'])}")
                if int(ext_obj.get("ar") or 0) >= 100:
                    stats_brief.append(f"甲{int(ext_obj['ar'])}")
                if it_spirit >= 40:
                    stats_brief.append(f"魂{it_spirit}")

                listings.append({
                    "id": str(entry.get("id") or ""),
                    "amount": amt_disp,
                    "currency": cur,
                    "currency_short": cur_short,
                    "exalted_eq": round(ex_eq, 1),
                    "account": acct,
                    "ign": ign,
                    "indexed": indexed[:16].replace("T", " "),
                    "indexed_iso": indexed,
                    "hideout_token": hideout_token,
                    "whisper_token": whisper_token,
                    "whisper": whisper_txt,
                    "fee": fee_gold,
                    "is_instant_buyout": bool(hideout_token or str(lst.get("method") or "").lower() == "instant"),
                    "stash_name": str(stash_obj.get("name") or ""),
                    "ilvl": int(item_obj.get("ilvl") or 0),
                    "item_name": _clean_poe_markup(str(item_obj.get("name") or "")).strip(),
                    "item_base": _clean_poe_markup(str(item_obj.get("typeLine") or item_obj.get("baseType") or "")).strip(),
                    "rarity": card_info["rarity"],
                    "corrupted": bool(item_obj.get("corrupted")),
                    "quality": it_qual,
                    "sockets": it_socks,
                    "waystone_props": ws_props,
                    "stats_brief": stats_brief[:4],
                    "item_card": {
                        "rarity": card_info["rarity"],
                        "props_summary": card_info["props_summary"],
                        "prop_extras": card_info["prop_extras"],
                        "affix_summary": card_info["affix_summary"],
                        "groups": card_info["groups"],
                    },
                    "item_mods": card_info["plain_mods"],
                })

            summary = denoise_trade_listings(listings, d2e) if listings else {}
            if summary and stack_size > 1:
                unit_med_ex = float(summary.get("fair_median_ex") or summary.get("median_ex") or 0)
                summary["stack_size"] = stack_size
                summary["stack_total_ex"] = round(unit_med_ex * stack_size, 1)
                summary["stack_total_div"] = round((unit_med_ex * stack_size) / max(1.0, d2e), 2)

            ok_res: dict[str, Any] = {
                "queried": True,
                "total": total,
                "league": league,
                "portal_url": result_url,
                "via_cloud_relay": via_cloud_relay,
                "applied_mods_count": len(stat_filters),
                "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                "applied_tablet_uses_min": applied_tablet_uses_min,
                "applied_waystone_filters": eff_ws_filters,
                "applied_rarity": str((type_f.get("rarity") or {}).get("option") or ""),
                "applied_ilvl_min": int((type_f.get("ilvl") or {}).get("min") or 0),
                "applied_status": status_opt,
                "category": cat_opt,
                "summary": summary,
                "listings": listings[:10],
            }
            if fallback_note:
                ok_res["message"] = fallback_note
            if unique_warning:
                ok_res["warning"] = unique_warning
            self._trade_cache[cache_key] = (now_ts, ok_res)
            return ok_res
        except urllib.error.HTTPError as he:
            code = he.code
            err_detail = ""
            try:
                raw_err = he.read().decode("utf-8", errors="replace").strip()
                if raw_err:
                    ej = json.loads(raw_err)
                    err_detail = str((ej.get("error") or {}).get("message") or "").strip()
            except Exception:
                pass
            if code in (401, 403):
                hint = "POESESSID 已失效或触发风控，请重新从浏览器复制登录后的 POESESSID"
            elif code == 429:
                ra = he.headers.get("Retry-After") if he.headers else ""
                self._rate_limiter.observe_429(host_key, ra)
                wait_s = f" {ra} 秒" if (ra and str(ra).isdigit()) else "片刻"
                hint = f"官方集市查询过于频繁（429 限流），请等待{wait_s}后再查"
            elif code in _TRANSIENT_HTTP_CODES:
                hint = f"官方集市或加速器/代理节点临时抖动（HTTP {code}，已自动重试仍超时），请稍候重查或切换代理节点"
            elif code == 500:
                hint = "官方集市服务器内部临时异常（HTTP 500），请稍候重查或减少部分词缀条件"
            else:
                detail_tail = f"：{err_detail[:90]}" if err_detail else f"（请检查赛区名「{league}」是否正确）"
                hint = f"官方集市接口返回 HTTP {code}{detail_tail}"
            return {"queried": False, "portal_url": portal_url, "league": league, "applied_mods_count": len(stat_filters), "error": hint, "listings": []}
        except Exception as exc:
            err_msg, is_net_to = format_trade_network_error(exc, host_key, net_mode=str(self.cfg.get("trade_net_mode") or "auto"))
            return {
                "queried": False,
                "portal_url": portal_url,
                "league": league,
                "applied_mods_count": len(stat_filters),
                "is_network_timeout": is_net_to,
                "error": err_msg,
                "listings": [],
            }

    def _ensure_pob_profile(self) -> dict[str, Any]:
        code = (self.cfg.get("pob_code") or "").strip()
        if not code or len(code) < 12:
            self._pob_cache_code = ""
            self._pob_cache_profile = {}
            return {}
        if code == self._pob_cache_code and self._pob_cache_profile:
            return self._pob_cache_profile
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        try:
            prof = _http_json(f"{base}/api/pob/import", method="POST", body={"code": code}, timeout=12.0)
            if isinstance(prof, dict) and prof.get("class_name"):
                self._pob_cache_code = code
                self._pob_cache_profile = prof
                return prof
        except Exception:
            pass
        return {}

    def compare_with_poe2lab(self, raw_text: str, effective_realm: str = "") -> dict[str, Any]:
        """调用 poe2lab.cc/api/pob/compare_item 获取 1.0 词缀解析、换装 DPS/EHP 差值与精准搜装链接。"""
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        prof = self._ensure_pob_profile()
        r_use = effective_realm or self.cfg.get("realm") or "global"
        payload: dict[str, Any] = {
            "raw_item_text": raw_text,
            "realm": "cn" if r_use == "cn" else "intl",
            "class_name": prof.get("class_name") or self.cfg.get("pob_class") or "游侠",
            "ascendancy_name": prof.get("ascendancy_name") or "",
            "selected_skill": self.cfg.get("pob_skill") or "闪电箭",
            "level": int(prof.get("level") or self.cfg.get("pob_level") or 90),
            "main_node_ids": prof.get("main_node_ids") or [],
            "asc_node_ids": prof.get("asc_node_ids") or [],
            "equipment": prof.get("equipment") or [],
            "jewels": prof.get("jewels") or [],
            "skills": prof.get("skills") or [],
        }
        try:
            return _http_json(f"{base}/api/pob/compare_item", method="POST", body=payload, timeout=10.0)
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:140]}

    def _build_market_quote_with_custom(
        self,
        parsed: dict[str, Any],
        mkt_hit: dict[str, Any] | None,
        realm: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """结合实时市价库与当前服区自定义物价（含用户手动新增未收录冷门物品）构建统一 market_quote。"""
        is_cn = realm == "cn"
        intl_de, intl_dc = self._get_raw_intl_rates()
        realm_cp = get_realm_custom_prices(self.cfg, "cn" if is_cn else "global")
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if is_cn else 0.0
        legacy_cn_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0)) if is_cn else 1.0

        eff_hit = mkt_hit
        custom_key_fallback = ""
        if eff_hit is None and realm_cp.get("enabled") and realm_cp.get("items"):
            cands: list[str] = []
            for cv in (parsed.get("name"), parsed.get("base_type")):
                cs = str(cv or "").strip()
                if cs and cs not in cands:
                    cands.append(cs)
            wt = int(parsed.get("waystone_tier") or 0)
            if 1 <= wt <= 16:
                cands.extend([f"Waystone (Tier {wt})", f"引路石 ({wt} 阶)", f"T{wt}"])
            hit_cp = find_custom_item_override(realm_cp, *cands)
            if hit_cp is not None:
                cp_k, cp_ent = hit_cp
                custom_key_fallback = cp_k
                eff_hit = {
                    "name_cn": cp_ent.get("name_cn") or parsed.get("name") or cp_k,
                    "name_en": cp_ent.get("name_en") or (cp_k if cp_k.isascii() else ""),
                    "category": cp_ent.get("category") or "自定义物价",
                    "api_type": "CustomItem",
                    "divine": 0.0,
                    "exalted": 0.0,
                    "change_7d_pct": 0.0,
                    "volume_div": 0.0,
                }

        if eff_hit is None and is_cn:
            # 若国际服列表未收录（如部分 1.0 新通货/符文/凝视），直接查国服 577 项实盘
            rarity_str = str(parsed.get("rarity") or "")
            if rarity_str not in ("稀有", "魔法"):
                cn_direct = self._lookup_cn_live_item(
                    str(parsed.get("name") or ""),
                    str(parsed.get("base_type") or ""),
                )
                if cn_direct:
                    eff_hit = {
                        "name_cn": cn_direct.get("name_cn") or parsed.get("name"),
                        "name_en": cn_direct.get("name_en") or "",
                        "category": cn_direct.get("category") or "通货",
                        "api_type": "CNLive",
                        "divine": float(cn_direct.get("divine") or 0.0),
                        "exalted": float(cn_direct.get("exalted") or 0.0),
                        "change_7d_pct": float(cn_direct.get("change_pct") or 0.0),
                        "volume_div": 0.0,
                    }

        if eff_hit is None:
            return None, None

        item_en = str(eff_hit.get("name_en") or "").strip()
        item_cn = str(eff_hit.get("name_cn") or "").strip()
        if not item_en and custom_key_fallback and custom_key_fallback.isascii():
            item_en = custom_key_fallback
        if not item_cn and custom_key_fallback and not custom_key_fallback.isascii():
            item_cn = custom_key_fallback
        if not item_en and not item_cn:
            item_cn = str(parsed.get("name") or "")

        cn_ctx = self._get_cn_live_context() if is_cn else {"active": False}
        cn_live_hit = (
            self._lookup_cn_live_item(item_en, item_cn, str(parsed.get("name") or ""))
            if (is_cn and cn_ctx["active"])
            else None
        )
        base_de_in = cn_ctx["d2e"] if (is_cn and cn_ctx["active"]) else intl_de
        base_dc_in = cn_ctx["d2c"] if (is_cn and cn_ctx["active"]) else intl_dc
        if cn_live_hit is not None:
            base_div_in = float(cn_live_hit.get("divine") or 0.0)
            base_ex_in = float(cn_live_hit.get("exalted") or 0.0)
        else:
            base_div_in = float(eff_hit.get("divine") or 0.0)
            base_ex_in = float(eff_hit.get("exalted") or 0.0)
            if is_cn and cn_ctx["active"]:
                if base_div_in <= 0 and base_ex_in > 0 and intl_de > 10:
                    base_div_in = base_ex_in / intl_de
                if base_div_in > 0:
                    base_ex_in = base_div_in * base_de_in

        res = resolve_item_price_with_custom(
            item_en,
            item_cn,
            str(eff_hit.get("category") or ""),
            base_div_in,
            base_ex_in,
            intl_de=base_de_in,
            intl_dc=base_dc_in,
            realm_cp=realm_cp,
            legacy_cn_de=legacy_cn_de,
            legacy_cn_mult=legacy_cn_mult,
        )
        d2e = float(res["d2e"])
        src = str(res["source"])
        used_cn_live = bool(is_cn and cn_live_hit is not None and not bool(res["is_custom"]))
        if src == "custom_item":
            source_tag = "国服自定义价" if is_cn else "国际服自定义价"
        elif src in ("custom_category", "custom_rate"):
            source_tag = (
                f"国服自定义汇率/倍率 (1D={int(round(d2e))}E)"
                if is_cn
                else f"国际服自定义汇率/倍率 (1D={int(round(d2e))}E)"
            )
        elif used_cn_live:
            source_tag = f"国服实盘 (1D≈{int(round(d2e))}E)"
        else:
            source_tag = (
                f"国际服参考 · 国服汇率 (1D≈{int(round(d2e))}E)"
                if (is_cn and cn_ctx["active"])
                else (
                    f"国际服实时物价参考 (1D≈{int(round(d2e))}E)"
                    if is_cn
                    else "国际服 · 30分钟实时同步"
                )
            )

        unit_d = float(res["divine"])
        unit_c = float(res["chaos"])
        unit_e = float(res["exalted"])
        stack = int(parsed.get("stack_size") or 1)
        ch_pct = float(
            cn_live_hit.get("change_pct")
            if (used_cn_live and cn_live_hit and cn_live_hit.get("change_pct") is not None)
            else (eff_hit.get("change_7d_pct") or 0)
        )
        quote = {
            "name_cn": eff_hit.get("name_cn") or parsed.get("name"),
            "name_en": eff_hit.get("name_en") or "",
            "category": eff_hit.get("category") or "",
            "source_tag": source_tag,
            "is_cn_live": used_cn_live,
            "is_global_ref": (is_cn and not bool(res["is_custom"]) and not used_cn_live),
            "is_custom": bool(res["is_custom"]),
            "custom_source": src,
            "suppressed": bool(res["suppressed"]),
            "unit_divine": round(unit_d, 4),
            "unit_chaos": round(unit_c, 2),
            "unit_exalted": round(unit_e, 2),
            "stack_size": stack,
            "total_divine": round(unit_d * stack, 3),
            "total_exalted": round(unit_e * stack, 1),
            "change_7d_pct": ch_pct,
            "volume_div": float(eff_hit.get("volume_div") or 0),
        }
        return quote, eff_hit

    def price_check_item(self, raw_text: str, *, fetch_live_trade: bool = True) -> dict[str, Any]:
        """全链路装备估价 + 智能词缀/DPS 查同款 + 1.0 换装评估 + 双区服并发查询。"""
        parsed = parse_item_clipboard(raw_text)
        if not parsed.get("ok"):
            return parsed

        realm, realm_notice = self._resolve_effective_realm(parsed)
        if not self.market_snap.get("items"):
            self.sync_market(force=False)

        # 1) 命中本地实时通货/预兆/精华/骨头/符文/未切割宝石/血脉辅助市价（严格品类守护，杜绝装备误撞）
        mkt_hit = self._find_market_item(
            parsed.get("name") or "",
            parsed.get("base_type") or "",
            rarity=parsed.get("rarity") or "",
            item_class=parsed.get("item_class") or "",
            trade2_category=parsed.get("trade2_category") or "",
            gem_level=int(parsed.get("gem_level") or 0),
            unidentified=bool(parsed.get("unidentified")),
        )
        market_quote, mkt_hit = self._build_market_quote_with_custom(parsed, mkt_hit, realm)

        # 2) 为稀有装备、引路石与魔法先驱碑牌准备多档词缀/收益组合方案（先本地毫秒级打分）
        score_item_mods(parsed)
        t2_cat = str(parsed.get("trade2_category") or "").lower()
        is_multi_tier_eligible = bool(
            parsed.get("rarity") == "稀有"
            or (parsed.get("rarity") == "魔法" and t2_cat in ("map.tablet", "map.waystone"))
            or (t2_cat == "map.waystone" and bool(parsed.get("auto_waystone_filters")))
        )
        brackets = build_tier_brackets(parsed) if (is_multi_tier_eligible and bool(self.cfg.get("auto_multi_tier", True))) else []
        use_multi_tier = bool(fetch_live_trade and is_multi_tier_eligible and len(brackets) >= 2)

        # 构造稀有装备（及魔法碑牌/珠宝/含顶级S级词条的魔法做装胚子）单档回退筛选条件（引路石由 4 维 map_filters 驱动，不带随机文字词缀）
        auto_filter_eligible = bool(parsed.get("auto_filter_eligible"))
        auto_filters: list[dict[str, Any]] = []
        auto_dps_min: float | None = None
        if auto_filter_eligible:
            auto_dps_min = parsed.get("auto_dps_min")
            for m in (parsed.get("explicits") or []):
                if m.get("auto_checked") and m.get("stat_id"):
                    item_f: dict[str, Any] = {"stat_id": m["stat_id"]}
                    if m.get("max_val") is not None:
                        item_f["max"] = m["max_val"]
                    elif m.get("min_val") is not None:
                        item_f["min"] = m["min_val"]
                    auto_filters.append(item_f)

        # 3) 并发执行：云端 1.0 换装算伤/T阶鉴定 + 官方 Trade2 多档组合实盘挂单查询
        compare_res: dict[str, Any] = {}
        trade_res: dict[str, Any] = {}
        tier_matrix: list[dict[str, Any]] = []
        premium_note: str = ""

        is_equippable_gear = bool(
            parsed.get("rarity") not in ("通货", "宝石")
            and not t2_cat.startswith(("map.", "sanctum.", "flask.", "currency."))
            and t2_cat != "jewel"
            and not any(
                k in f"{parsed.get('item_class') or ''} {parsed.get('base_type') or ''}".lower()
                for k in ("tablet", "waystone", "relic", "logbook", "barya", "ultimatum", "碑牌", "石板", "引路石", "换界石", "換界石", "圣物", "聖物", "日志", "日誌")
            )
        )

        def _do_compare() -> dict[str, Any]:
            if not is_equippable_gear:
                return {}
            # 极速查价优化：仅当未绑定 PoB2 且所有显式词缀均已解析出等阶时才跳过云端 T 阶鉴定
            has_pob = bool((self.cfg.get("pob_code") or "").strip())
            expls_list = parsed.get("explicits") or []
            mods_have_tiers = bool(expls_list) and all(m.get("tier") is not None for m in expls_list)
            if not has_pob and mods_have_tiers:
                return {}
            return self.compare_with_poe2lab(raw_text, effective_realm=realm)

        def _do_trade() -> tuple[dict[str, Any], list[dict[str, Any]], str]:
            if not fetch_live_trade:
                # 离线/演示模式下仍返回本地拆好的多档组合结构，便于 UI 直观预览
                preview_matrix = [
                    {
                        "key": b["key"],
                        "title": b["title"],
                        "subtitle": b["subtitle"],
                        "mod_labels": b["mod_labels"],
                        "filters": b["filters"],
                        "dps_min": b["dps_min"],
                        "equip_filters": b.get("equip_filters") or {},
                        **(
                            {"waystone_filters": dict(b.get("waystone_filters") or {})}
                            if "waystone_filters" in b
                            else {}
                        ),
                        **({"same_base": bool(b["same_base"])} if "same_base" in b else {}),
                        "queried": False,
                        "total": 0,
                        "summary": {},
                        "listings": [],
                        "portal_url": "",
                        "status_text": "离线预览（进游戏 Ctrl+D 实时拉取）",
                    }
                    for b in brackets
                ]
                return {}, preview_matrix, ""
            mkt_api_type = str((mkt_hit or {}).get("api_type") or "")
            is_exchange_quote = bool(
                market_quote
                and parsed.get("rarity") not in ("魔法", "稀有", "传奇")
                and (
                    parsed.get("rarity") == "通货"
                    or mkt_api_type in self._EXCHANGE_API_TYPE_SET
                )
            )
            if is_exchange_quote:
                if realm == "cn":
                    cn_lg = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
                    cn_msg = (
                        "已直接命中每 30 分钟自动同步的国服实盘行情（无需消耗官方集市频控）。"
                        if bool((market_quote or {}).get("is_cn_live"))
                        else "当前项暂未覆盖国服通货实盘，已自动参考国际服 30 分钟实时行情（装备/暗金/词缀物品仍直查国服官盘）。"
                    )
                    return (
                        {
                            "queried": False,
                            "portal_url": f"https://poe.game.qq.com/trade2/search/poe2/{urllib.parse.quote(cn_lg)}",
                            "league": cn_lg,
                            "message": cn_msg,
                            "listings": [],
                        },
                        [],
                        "",
                    )
                lg = self.market_snap.get("league") or self.cfg.get("global_league") or "Conquerors of Wraeclast"
                return (
                    {
                        "queried": False,
                        "portal_url": f"https://www.pathofexile.com/trade2/search/poe2/{urllib.parse.quote(lg)}",
                        "league": lg,
                        "message": "已直接命中每 30 分钟自动同步的国际服实时批量行情（无需消耗官方集市频控）。",
                        "listings": [],
                    },
                    [],
                    "",
                )
            if use_multi_tier:
                return self.multi_tier_price_check(parsed, realm, brackets=brackets)
            single_tr = self.query_official_trade2(
                parsed,
                realm,
                custom_filters=auto_filters if auto_filter_eligible else None,
                dps_min=auto_dps_min,
            )
            return single_tr, [], ""

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_cmp = pool.submit(_do_compare)
            fut_tr = pool.submit(_do_trade)
            compare_res = fut_cmp.result()
            trade_res, tier_matrix, premium_note = fut_tr.result()

        # 若游戏未开启高级说明（普通 Ctrl+C 不含等阶），按词缀归一化文本精准匹配云端 classified_mods（绝不按位置下标错位！）
        srv_mods = (compare_res.get("parsed_item") or {}).get("classified_mods") or []
        if isinstance(srv_mods, list) and srv_mods:
            srv_by_sk: dict[str, dict[str, Any]] = {}
            for sm in srv_mods:
                if isinstance(sm, dict) and sm.get("text"):
                    sk_s = _norm_stat_skeleton(str(sm.get("text") or ""))
                    if sk_s and sk_s not in srv_by_sk:
                        srv_by_sk[sk_s] = sm
            for m in (parsed.get("explicits") or []):
                if m.get("tier") is not None:
                    continue
                sm_hit = srv_by_sk.get(_norm_stat_skeleton(str(m.get("zh") or ""))) or srv_by_sk.get(_norm_stat_skeleton(str(m.get("raw") or "")))
                if not sm_hit:
                    continue
                st = sm_hit.get("tier")
                af_raw = str(sm_hit.get("affix_type") or "")
                if not m.get("affix") and af_raw:
                    m["affix"] = "前" if ("前" in af_raw or "prefix" in af_raw.lower()) else ("后" if ("后" in af_raw or "suffix" in af_raw.lower()) else "")
                if isinstance(st, int) and st > 0:
                    m["tier"] = st
                m["tier_badge"] = _build_tier_badge(m.get("kind") or "explicit", m.get("affix") or "", m.get("tier"))
            _sort_parsed_explicits(parsed.get("explicits") or [])
            score_item_mods(parsed)

        craft_potential = analyze_craft_potential(parsed, market_quote=market_quote)
        map_hazards = analyze_map_hazards(parsed)
        affix_val = self._build_affix_valuation(parsed, realm)

        result: dict[str, Any] = {
            "ok": True,
            "realm": realm,
            "realm_notice": realm_notice,
            "parsed": parsed,
            "market_quote": market_quote,
            "compare": compare_res,
            "trade": trade_res,
            "tier_matrix": tier_matrix,
            "premium_note": premium_note,
            "craft_potential": craft_potential,
            "map_hazards": map_hazards,
            "checked_at": time.strftime("%H:%M:%S"),
        }
        if affix_val is not None:
            result["affix_valuation"] = affix_val
        return result

    def _build_affix_valuation(self, parsed: dict[str, Any], realm: str) -> dict[str, Any] | None:
        """按 feature_modules.mod_affix_valuation 开关安全产出纯本地零限流词缀价值拆解。"""
        if not is_feature_module_enabled(self.cfg, "mod_affix_valuation", default=True):
            return None
        try:
            d2e, d2c = self.get_effective_rates(is_cn=(realm == "cn"))
            eff_rates = {"divine_to_exalted": d2e, "divine_to_chaos": d2c}
            val = estimate_item_affix_valuation(parsed, rates=eff_rates, realm=realm)
            return val if isinstance(val, dict) else None
        except Exception:
            return None

    def multi_tier_price_check(
        self,
        parsed: dict[str, Any],
        realm: str,
        brackets: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
        """自动多档词缀组合查价：先跑严格全核与核心双轴，严格档断货/极少时自动补查单核/胚子保底，返回最佳主结果 + 完整梯队矩阵。"""
        br_list = brackets if brackets is not None else build_tier_brackets(parsed)
        if not br_list:
            single = self.query_official_trade2(parsed, realm)
            return single, [], ""

        # 仅在首个自动推荐档位查价（单次请求 ~0.6s 极速出价！）；仅当首档 0~1 件挂单时才自动放宽补查次级档位，其余档位点击即查
        base_qopts = dict(parsed.get("_query_opts")) if isinstance(parsed.get("_query_opts"), dict) else {}

        def _bracket_qopts(br: dict[str, Any]) -> dict[str, Any] | None:
            qo = dict(base_qopts)
            changed = False
            if "same_base" in br:
                qo["same_base"] = bool(br["same_base"])
                changed = True
            if "waystone_filters" in br:
                qo["waystone_filters"] = dict(br.get("waystone_filters") or {})
                qo["waystone_filters_explicit"] = True
                changed = True
            return qo if (qo or changed) else None

        results_by_key: dict[str, dict[str, Any]] = {}
        first_b = br_list[0]
        first_tr = self.query_official_trade2(
            parsed,
            realm,
            custom_filters=first_b["filters"],
            dps_min=first_b["dps_min"],
            equip_filters=first_b.get("equip_filters") if "equip_filters" in first_b else None,
            query_opts=_bracket_qopts(first_b),
        )
        results_by_key[first_b["key"]] = first_tr

        # 若首档挂单极少 (<2) 且未遇限流/缺 Cookie，自动放宽补查下一档避免 0 挂单空白
        if (
            len(br_list) >= 2
            and not first_tr.get("needs_cookie")
            and "429" not in str(first_tr.get("error") or "")
            and len(first_tr.get("listings") or []) < 2
        ):
            second_b = br_list[1]
            second_tr = self.query_official_trade2(
                parsed,
                realm,
                custom_filters=second_b["filters"],
                dps_min=second_b["dps_min"],
                equip_filters=second_b.get("equip_filters") if "equip_filters" in second_b else None,
                query_opts=_bracket_qopts(second_b),
            )
            results_by_key[second_b["key"]] = second_tr
            if (
                len(br_list) >= 3
                and not second_tr.get("needs_cookie")
                and "429" not in str(second_tr.get("error") or "")
                and len(second_tr.get("listings") or []) == 0
            ):
                third_b = br_list[2]
                results_by_key[third_b["key"]] = self.query_official_trade2(
                    parsed,
                    realm,
                    custom_filters=third_b["filters"],
                    dps_min=third_b["dps_min"],
                    equip_filters=third_b.get("equip_filters") if "equip_filters" in third_b else None,
                    query_opts=_bracket_qopts(third_b),
                )

        matrix: list[dict[str, Any]] = []
        primary_trade: dict[str, Any] = {}
        active_key = ""

        for b in br_list:
            tr = results_by_key.get(b["key"])
            if tr is None:
                # 第 3 档未触发（前两档已有充足报价），仍留槽位允许用户一键点击按需补查
                matrix.append({
                    "key": b["key"],
                    "title": b["title"],
                    "subtitle": b["subtitle"],
                    "mod_labels": b["mod_labels"],
                    "filters": b["filters"],
                    "dps_min": b["dps_min"],
                    "equip_filters": b.get("equip_filters") or {},
                    **(
                        {"waystone_filters": dict(b.get("waystone_filters") or {})}
                        if "waystone_filters" in b
                        else {}
                    ),
                    **({"same_base": bool(b["same_base"])} if "same_base" in b else {}),
                    "queried": False,
                    "total": 0,
                    "summary": {},
                    "listings": [],
                    "portal_url": "",
                    "status_text": "点击查此档",
                })
                continue
            lst = tr.get("listings") or []
            sm = tr.get("summary") or {}
            tot = int(tr.get("total") or len(lst))
            if tr.get("needs_cookie"):
                st_txt = "需填本机 POESESSID"
            elif tr.get("error"):
                st_txt = "查询受限"
            elif not lst:
                st_txt = "0 件（孤品/市场断货）"
            else:
                med_d = float(sm.get("fair_median_div") or sm.get("median_div") or 0)
                med_e = float(sm.get("fair_median_ex") or sm.get("median_ex") or 0)
                st_txt = f"{med_d:.2f} D" if med_d >= 0.2 else f"{med_e:.0f} E"

            row = {
                "key": b["key"],
                "title": b["title"],
                "subtitle": b["subtitle"],
                "mod_labels": b["mod_labels"],
                "filters": b["filters"],
                "dps_min": b["dps_min"],
                "equip_filters": b.get("equip_filters") or {},
                **(
                    {"waystone_filters": dict(b.get("waystone_filters") or {})}
                    if "waystone_filters" in b
                    else {}
                ),
                **({"same_base": bool(b["same_base"])} if "same_base" in b else {}),
                "queried": bool(tr.get("queried")),
                "total": tot,
                "summary": sm,
                "listings": lst,
                "portal_url": tr.get("portal_url") or "",
                "error": tr.get("error") or "",
                "needs_cookie": bool(tr.get("needs_cookie")),
                "status_text": st_txt,
                "trade": tr,
            }
            matrix.append(row)
            if not primary_trade and lst:
                primary_trade = dict(tr)
                active_key = b["key"]

        if not primary_trade and matrix:
            for row in matrix:
                if row.get("trade"):
                    primary_trade = dict(row["trade"])
                    active_key = row["key"]
                    break
        if active_key:
            primary_trade["active_tier_key"] = active_key

        # 自动计算边际溢价提示（严格全核 vs 核心双轴）
        premium_note = ""
        strict_row = next((r for r in matrix if r["key"] == "strict" and r.get("listings")), None)
        core_row = next((r for r in matrix if r["key"] == "core" and r.get("listings")), None)
        if strict_row and core_row:
            sd = float((strict_row.get("summary") or {}).get("fair_median_div") or 0)
            cd = float((core_row.get("summary") or {}).get("fair_median_div") or 0)
            if sd > cd * 1.25 and (sd - cd) >= 0.15:
                extra_mods = [m for m in strict_row["mod_labels"] if m not in core_row["mod_labels"]]
                mod_hint = " + ".join(extra_mods[:2]) if extra_mods else "额外高阶词缀"
                premium_note = f"📈 词缀溢价：加上「{mod_hint}」使均价从 {cd:.2f} D 升至 {sd:.2f} D（净溢价 +{sd - cd:.2f} D）"
        elif next((r for r in matrix if r["key"] == "strict" and r.get("queried") and not r.get("listings")), None) and core_row:
            cd = float((core_row.get("summary") or {}).get("fair_median_div") or 0)
            ce = float((core_row.get("summary") or {}).get("fair_median_ex") or 0)
            base_str = f"{cd:.2f} D" if cd >= 0.2 else f"{ce:.0f} E"
            premium_note = f"👑 全核组合当前市场 0 挂单（孤品/极品），建议以「核心双轴 {base_str}」为底价上浮 30%–100% 挂售！"
        else:
            ws_exact_row = next((r for r in matrix if r["key"] == "ws_exact" and r.get("listings")), None)
            ws_floor_row = next((r for r in matrix if r["key"] == "ws_floor" and r.get("listings")), None)
            if ws_exact_row and ws_floor_row:
                we = float((ws_exact_row.get("summary") or {}).get("fair_median_ex") or 0)
                fe = float((ws_floor_row.get("summary") or {}).get("fair_median_ex") or 0)
                wd = float((ws_exact_row.get("summary") or {}).get("fair_median_div") or 0)
                fd = float((ws_floor_row.get("summary") or {}).get("fair_median_div") or 0)
                if we > fe * 1.35 and (we - fe) >= 2.0:
                    w_str = f"{wd:.2f} D" if wd >= 0.2 else f"{we:.0f} E"
                    f_str = f"{fd:.2f} D" if fd >= 0.2 else f"{fe:.0f} E"
                    premium_note = f"🗺️ 引路石打宝溢价：同收益均价 {w_str}，较同阶底价 ({f_str}) 明显溢价，切勿按底图价格甩卖！"

        return primary_trade, matrix, premium_note

    def travel_to_seller_hideout(
        self,
        realm: str = "global",
        hideout_token: str = "",
        whisper_token: str = "",
        whisper_text: str = "",
        portal_url: str = "",
    ) -> dict[str, Any]:
        """PoE2 1.0 一键传送卖家藏身处购买（异步商人页 hideout_token）或发送官方交易密语（单次手动点击触发，防连点）。"""
        now = time.monotonic()
        if (now - self._last_travel_ts) < 1.5:
            return {"ok": False, "error": "点击过快，请等待 1.5 秒再试（防止官方频控）"}
        self._last_travel_ts = now

        r = "cn" if realm == "cn" else "global"
        is_cn = r == "cn"
        host = "https://poe.game.qq.com" if is_cn else "https://www.pathofexile.com"
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()
        tok = (hideout_token or whisper_token or "").strip()
        is_instant = bool(hideout_token.strip())

        if not tok:
            if whisper_text:
                return {
                    "ok": True,
                    "mode": "copy_whisper",
                    "whisper_text": whisper_text,
                    "message": "该挂单为传统密语交易（非异步商人页），已准备交易密语文本。",
                }
            return {
                "ok": False,
                "needs_portal": True,
                "portal_url": portal_url,
                "error": "该挂单未携带瞬移令牌（可能刚售出或需在官盘页面点击前往藏身处）。",
            }

        if not cookie_val:
            return {
                "ok": False,
                "needs_cookie": True,
                "portal_url": portal_url,
                "whisper_text": whisper_text,
                "error": f"游戏内直连「{'传送卖家藏身处' if is_instant else '一键官方密语'}」需要在设置页填入本机{'腾讯国服' if is_cn else '国际服'} POESESSID（仅存本机硬盘）。也可点右侧先打开官盘页面直点！",
            }

        hdrs = {
            "Cookie": f"POESESSID={cookie_val}",
            "Origin": host,
            "Referer": portal_url or f"{host}/trade2/search/poe2/",
            "X-Requested-With": "XMLHttpRequest",
        }
        endpoints = (
            f"{host}/api/trade2/whisper",
            f"{host}/api/trade/whisper",
        )
        last_err = ""
        for ep in endpoints:
            try:
                self._rate_limiter.wait_slot("cn" if is_cn else "global")
                resp, r_hdrs = _http_json_with_headers(
                    ep,
                    method="POST",
                    body={"token": tok},
                    headers=hdrs,
                    timeout=10.0,
                )
                self._rate_limiter.observe_headers("cn" if is_cn else "global", r_hdrs)
                if isinstance(resp, dict) and resp.get("error"):
                    err_obj = resp.get("error")
                    msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
                    last_err = str(msg)
                    continue
                return {
                    "ok": True,
                    "mode": "hideout_travel" if is_instant else "official_whisper",
                    "endpoint": ep,
                    "message": "🚀 已通知游戏客户端传送至卖家藏身处！请切回游戏落地直接找商人 NPC 买走。" if is_instant else "💬 已通过官方接口发送交易密语，请切回游戏等待组队。",
                }
            except urllib.error.HTTPError as he:
                body_txt = ""
                try:
                    body_txt = he.read().decode("utf-8", errors="ignore")[:180]
                except Exception:
                    pass
                if he.code == 404:
                    last_err = f"404 ({ep})"
                    continue
                if he.code in (401, 403):
                    return {"ok": False, "needs_cookie": True, "error": "本机 POESESSID 已失效或无权触发传送，请重新登录集市后复制更新。"}
                if he.code == 429:
                    self._rate_limiter.observe_429("cn" if is_cn else "global", he.headers.get("Retry-After") if he.headers else None)
                    return {"ok": False, "error": "官方接口触发频控（429），请稍等几秒再点击。"}
                last_err = f"HTTP {he.code}: {body_txt}"
                break
            except Exception as exc:
                last_err = str(exc)[:140]
                break

        return {
            "ok": False,
            "portal_url": portal_url,
            "whisper_text": whisper_text,
            "error": f"触发游戏内传送失败（可能角色未在线或挂单已过期/售出）：{last_err}",
        }

    def fetch_account_public_stash(
        self,
        account_name: str,
        realm: str = "",
        max_items: int = 80,
    ) -> dict[str, Any]:
        """轨道 A：通过官方 Trade2 按卖家账号拉取自己所有公开页/商人页物品，100% 精确计算每页价值、单品市价与低价/滞销预警。"""
        acct = (account_name or "").strip()
        r = realm if realm in ("global", "cn") else (self.cfg.get("realm") or "global")
        is_cn = r == "cn"
        if not acct:
            return {"ok": False, "error": "请先输入你的游戏账号名（如 ExileName#1234 或国服通行证角色账号名）"}

        host = "https://poe.game.qq.com" if is_cn else "https://www.pathofexile.com"
        cfg_gl = (self.cfg.get("global_league") or "").strip()
        live_gl = (self.market_snap.get("league") or "").strip()
        league = (
            (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
            if is_cn
            else ((live_gl if cfg_gl in ("", "Standard") and live_gl else cfg_gl) or "Conquerors of Wraeclast")
        )
        cookie_val = (self.cfg.get("cn_poesessid") if is_cn else self.cfg.get("global_poesessid") or "").strip()
        if is_cn and not cookie_val:
            return {"ok": False, "needs_cookie": True, "error": "拉取腾讯国服公开仓库页需要先在「双服与热键设置」中填写本机 POESESSID"}

        if not self.market_snap.get("items"):
            self.sync_market(force=False)

        payload_body = {
            "query": {
                "status": {"option": "any"},
                "filters": {
                    "trade_filters": {
                        "filters": {
                            "account": {"input": acct},
                        }
                    }
                },
            },
            "sort": {"indexed": "desc"},
        }
        hdrs = {
            "Origin": host,
            "Referer": f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}",
        }
        if cookie_val:
            hdrs["Cookie"] = f"POESESSID={cookie_val}"
        host_key = "cn" if is_cn else "global"

        try:
            self._rate_limiter.wait_slot(host_key)
            sres, shdrs = _http_json_with_headers(
                f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}",
                method="POST",
                body=payload_body,
                headers=hdrs,
                timeout=12.0,
            )
            self._rate_limiter.observe_headers(host_key, shdrs)
            qid = sres.get("id") or ""
            all_ids = (sres.get("result") or [])[: max(10, min(100, int(max_items)))]
            total_indexed = int(sres.get("total") or len(all_ids))
            if not all_ids:
                return {
                    "ok": True,
                    "realm": r,
                    "league": league,
                    "account": acct,
                    "total_indexed": 0,
                    "tabs": [],
                    "total_divine": 0.0,
                    "total_exalted": 0.0,
                    "alerts": [],
                    "message": f"未在「{league}」查到账号 {acct} 的公开/商人页上架物品（请确认账号名含 #后缀 且仓库页已设为公开）。",
                }

            d2e, d2c = self.get_effective_rates(is_cn=is_cn)
            intl_de_raw, intl_dc_raw = self._get_raw_intl_rates()
            stash_cp = get_realm_custom_prices(self.cfg, "cn" if is_cn else "global")
            stash_legacy_de = float(self.cfg.get("cn_de_rate") or 0.0) if is_cn else 0.0
            stash_legacy_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0)) if is_cn else 1.0

            fetched_entries: list[dict[str, Any]] = []
            for i in range(0, len(all_ids), 10):
                chunk = all_ids[i : i + 10]
                self._rate_limiter.wait_slot(host_key)
                fres, fhdrs = _http_json_with_headers(
                    f"{host}/api/trade2/fetch/{','.join(chunk)}?query={urllib.parse.quote(qid)}&realm=poe2",
                    method="GET",
                    headers=hdrs,
                    timeout=12.0,
                )
                self._rate_limiter.observe_headers(host_key, fhdrs)
                fetched_entries.extend(fres.get("result") or [])

            tabs_map: dict[str, dict[str, Any]] = {}
            alerts: list[dict[str, Any]] = []
            grand_div = 0.0

            for ent in fetched_entries:
                lst = ent.get("listing") or {}
                item = ent.get("item") or {}
                stash_info = lst.get("stash") or {}
                tab_name = str(stash_info.get("name") or "公开仓库页").strip()
                item_name = str(item.get("name") or "").strip()
                base_type = str(item.get("baseType") or item.get("typeLine") or "").strip()
                disp_name = f"{item_name} · {base_type}" if (item_name and base_type and item_name != base_type) else (item_name or base_type or "未知物品")
                stack = max(1, int(item.get("stackSize") or 1))
                ilvl = int(item.get("ilvl") or 0)
                indexed = str(lst.get("indexed") or "")

                # 玩家当前标价折合神圣
                pr = lst.get("price") or {}
                listed_amt = float(pr.get("amount") or 0)
                listed_cur = str(pr.get("currency") or "").lower()
                listed_ex = self.currency_to_exalted(listed_cur, listed_amt, is_cn=is_cn) if listed_amt > 0 else 0.0
                listed_div = listed_ex / max(1.0, d2e)

                # 实时市价核对（按 frameType 区分稀有度避免装备误撞，同时支持自定义物价与冷门单品）
                ft = int(item.get("frameType") or 0)
                ft_rar = {0: "普通", 1: "魔法", 2: "稀有", 3: "传奇", 4: "宝石", 5: "通货", 9: "传奇"}.get(ft, "")
                mkt_hit = self._find_market_item(
                    item_name or base_type,
                    base_type,
                    rarity=ft_rar,
                    unidentified=(item.get("identified") is False),
                )
                cp_unlisted = None
                if mkt_hit is None and stash_cp.get("enabled") and stash_cp.get("items"):
                    cp_unlisted = find_custom_item_override(stash_cp, item_name, base_type)

                raw_base_unit_div = float(mkt_hit.get("divine") or 0.0) if mkt_hit else 0.0
                raw_base_unit_ex = float(mkt_hit.get("exalted") or 0.0) if mkt_hit else 0.0
                mkt_unit_div = 0.0
                mkt_is_custom = False
                mkt_custom_src = "global_ref"
                mkt_suppressed = False
                mkt_name_en = (mkt_hit.get("name_en") if mkt_hit else "") or (base_type if base_type.isascii() else "")
                mkt_name_cn = (mkt_hit.get("name_cn") if mkt_hit else "") or disp_name
                mkt_cat = (mkt_hit.get("category") if mkt_hit else "") or ""

                if mkt_hit is not None or cp_unlisted is not None:
                    if cp_unlisted is not None:
                        cp_k, cp_ent = cp_unlisted
                        mkt_name_en = cp_ent.get("name_en") or (cp_k if cp_k.isascii() else mkt_name_en)
                        mkt_name_cn = cp_ent.get("name_cn") or disp_name
                        mkt_cat = cp_ent.get("category") or "自定义物价"
                    cp_res = resolve_item_price_with_custom(
                        mkt_name_en or item_name or base_type,
                        mkt_name_cn,
                        mkt_cat,
                        raw_base_unit_div,
                        raw_base_unit_ex,
                        intl_de=intl_de_raw,
                        intl_dc=intl_dc_raw,
                        realm_cp=stash_cp,
                        legacy_cn_de=stash_legacy_de,
                        legacy_cn_mult=stash_legacy_mult,
                    )
                    mkt_unit_div = float(cp_res["divine"])
                    mkt_is_custom = bool(cp_res["is_custom"])
                    mkt_custom_src = str(cp_res["source"])
                    mkt_suppressed = bool(cp_res["suppressed"])

                mkt_total_div = mkt_unit_div * stack if mkt_unit_div > 0 else 0.0

                # 最终采用估价：通货/暗金有市价或自定义价优先采用，稀有装备采用标价
                if mkt_suppressed:
                    est_div = 0.0
                    est_ex = 0.0
                    val_source = "自定义物价 (0)"
                elif mkt_total_div > 0:
                    est_div = mkt_total_div
                    est_ex = est_div * d2e
                    val_source = "自定义物价" if mkt_is_custom else "实时市价"
                elif listed_div > 0:
                    est_div = listed_div
                    est_ex = est_div * d2e
                    val_source = "我的标价"
                else:
                    est_div = 0.0
                    est_ex = 0.0
                    val_source = "未定价"

                # 预警：摆低被秒风险 / 滞销超 24h
                alert_tag = ""
                if mkt_total_div >= 0.25 and listed_div > 0 and listed_div < mkt_total_div * 0.72:
                    alert_tag = f"⚠️ 摆低了 (标 {listed_div:.2f}D < 市价 {mkt_total_div:.2f}D)"
                    alerts.append({"kind": "underpriced", "tab": tab_name, "item": disp_name, "detail": alert_tag})
                else:
                    from price_engine import _parse_iso_age_hours
                    age_h = _parse_iso_age_hours(indexed)
                    if age_h >= 24.0 and listed_div >= 0.2:
                        alert_tag = f"⏳ 已挂 {int(age_h)}h 未售，建议调价"
                        alerts.append({"kind": "stale", "tab": tab_name, "item": disp_name, "detail": alert_tag})

                tab_bucket = tabs_map.setdefault(tab_name, {
                    "tab_name": tab_name,
                    "source": "public_trade2",
                    "item_count": 0,
                    "total_divine": 0.0,
                    "total_exalted": 0.0,
                    "items": [],
                })
                tab_bucket["item_count"] += 1
                tab_bucket["total_divine"] += est_div
                tab_bucket["total_exalted"] += est_ex
                tab_bucket["items"].append({
                    "name": disp_name,
                    "name_cn": mkt_name_cn,
                    "name_en": mkt_name_en,
                    "category": mkt_cat,
                    "stack": stack,
                    "ilvl": ilvl,
                    "unit_divine": round(est_div / stack, 4),
                    "total_divine": round(est_div, 2),
                    "total_exalted": round(est_ex, 1),
                    "_base_unit_divine": round(raw_base_unit_div, 4),
                    "_base_unit_exalted": round(raw_base_unit_ex, 2),
                    "_base_source": "实时市价" if (mkt_hit is not None) else ("我的标价" if listed_div > 0 else "未定价"),
                    "is_custom": mkt_is_custom,
                    "custom_source": mkt_custom_src,
                    "suppressed": mkt_suppressed,
                    "listed_price": f"{int(listed_amt) if float(listed_amt).is_integer() else round(listed_amt, 2)} {_TRADE_CUR_SHORT.get(listed_cur, listed_cur.upper()[:4])}" if listed_amt > 0 else "未标价",
                    "source": val_source,
                    "alert": alert_tag,
                    "indexed": indexed[:16].replace("T", " "),
                })
                grand_div += est_div

            tabs_out = []
            for tb in tabs_map.values():
                tb["total_divine"] = round(tb["total_divine"], 2)
                tb["total_exalted"] = round(tb["total_exalted"], 1)
                tb["items"].sort(key=lambda x: x["total_divine"], reverse=True)
                tabs_out.append(tb)
            tabs_out.sort(key=lambda x: x["total_divine"], reverse=True)

            return {
                "ok": True,
                "realm": r,
                "league": league,
                "account": acct,
                "total_indexed": total_indexed,
                "fetched_count": len(fetched_entries),
                "total_divine": round(grand_div, 2),
                "total_exalted": round(grand_div * d2e, 1),
                "d2e": d2e,
                "tabs": tabs_out,
                "alerts": alerts[:30],
                "synced_at": time.strftime("%Y-%m-%d %H:%M"),
            }
        except urllib.error.HTTPError as he:
            if he.code in (401, 403):
                return {"ok": False, "needs_cookie": True, "error": "POESESSID 失效或无权限，请重新复制本机集市 Cookie。"}
            if he.code == 429:
                self._rate_limiter.observe_429(host_key, he.headers.get("Retry-After") if he.headers else None)
                return {"ok": False, "error": "官方集市触发 429 频控，请稍等片刻再拉取公开仓库。"}
            return {"ok": False, "error": f"拉取公开仓库失败：HTTP {he.code}"}
        except Exception as exc:
            return {"ok": False, "error": f"拉取公开仓库异常：{str(exc)[:140]}"}

    def quick_parse_preview(self, raw_text: str) -> dict[str, Any]:
        """<10ms 零网络延迟极速解析装备、伪词缀、即时市价与档位预设，供浮窗秒开先渲染词缀面板再异步填挂单！"""
        parsed = parse_item_clipboard(raw_text)
        if not parsed.get("ok"):
            return parsed
        realm, realm_notice = self._resolve_effective_realm(parsed)
        score_item_mods(parsed)
        t2_cat_pv = str(parsed.get("trade2_category") or "").lower()
        is_mt_pv = bool(
            parsed.get("rarity") == "稀有"
            or (parsed.get("rarity") == "魔法" and t2_cat_pv in ("map.tablet", "map.waystone"))
            or (t2_cat_pv == "map.waystone" and bool(parsed.get("auto_waystone_filters")))
        )
        brackets = build_tier_brackets(parsed) if (is_mt_pv and bool(self.cfg.get("auto_multi_tier", True))) else []
        mkt_hit = self._find_market_item(
            parsed.get("name") or "",
            parsed.get("base_type") or "",
            rarity=parsed.get("rarity") or "",
            item_class=parsed.get("item_class") or "",
            trade2_category=parsed.get("trade2_category") or "",
            gem_level=int(parsed.get("gem_level") or 0),
            unidentified=bool(parsed.get("unidentified")),
        )
        market_quote, _ = self._build_market_quote_with_custom(parsed, mkt_hit, realm)
        preview_matrix = [
            {
                "key": b["key"],
                "title": b["title"],
                "subtitle": b["subtitle"],
                "mod_labels": b["mod_labels"],
                "filters": b["filters"],
                "dps_min": b["dps_min"],
                "equip_filters": b.get("equip_filters") or {},
                **(
                    {"waystone_filters": dict(b.get("waystone_filters") or {})}
                    if "waystone_filters" in b
                    else {}
                ),
                **({"same_base": bool(b["same_base"])} if "same_base" in b else {}),
                "queried": False,
                "total": 0,
                "summary": {},
                "listings": [],
                "portal_url": "",
                "status_text": "查询中…" if i == 0 else "点击查此档",
            }
            for i, b in enumerate(brackets)
        ]
        affix_val = self._build_affix_valuation(parsed, realm)
        out: dict[str, Any] = {
            "ok": True,
            "is_preview": True,
            "realm": realm,
            "realm_notice": realm_notice,
            "parsed": parsed,
            "market_quote": market_quote,
            "compare": {},
            "trade": {"loading": True, "listings": []},
            "tier_matrix": preview_matrix,
            "premium_note": "",
            "craft_potential": analyze_craft_potential(parsed, market_quote=market_quote),
            "map_hazards": analyze_map_hazards(parsed),
        }
        if affix_val is not None:
            out["affix_valuation"] = affix_val
        return out

    def price_check_filtered_mods(
        self,
        parsed: dict[str, Any],
        selected_filters: list[dict[str, Any]],
        dps_min: float | None = None,
        query_opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """按用户在查价浮窗中勾选的词缀、伪词缀与 EE2 快捷芯片，直查国际服/国服官方 Trade2 同款实盘挂单。"""
        p_in = parsed or {}
        realm, realm_notice = self._resolve_effective_realm(p_in)
        trade_res = self.query_official_trade2(
            p_in,
            realm,
            custom_filters=selected_filters or [],
            dps_min=dps_min,
            query_opts=query_opts,
        )
        return {
            "ok": True,
            "realm": realm,
            "realm_notice": realm_notice,
            "trade": trade_res,
            "checked_at": time.strftime("%H:%M:%S"),
        }

    def sync_cn_prices_to_server(self) -> dict[str, Any]:
        """使用本机国服 POESESSID 礼貌采集核心 20 项通货/预兆实盘均价并推送至 poe2lab.cc。"""
        cookie = (self.cfg.get("cn_poesessid") or "").strip()
        if not cookie:
            return {"ok": False, "error": "请先在上方填写你本机的腾讯国服 POESESSID"}
        sync_tok = (self.cfg.get("cn_sync_token") or "").strip()
        if not sync_tok:
            return {"ok": False, "error": "请填写管理员国服推送密钥（CN_MARKET_SYNC_TOKEN）"}

        league = (self.cfg.get("cn_league") or "瓦尔克拉斯征服者").strip()
        host = "https://poe.game.qq.com"
        hdrs = {
            "Cookie": f"POESESSID={cookie}",
            "Origin": host,
            "Referer": f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}",
        }
        collected: list[dict[str, Any]] = []
        d2e = float(self.cfg.get("cn_de_rate") or 180)

        for idx, (cn_name, en_name, cat_zh) in enumerate(CN_SYNC_CORE_ITEMS):
            if idx > 0:
                time.sleep(1.5)
            try:
                sres = _http_json(
                    f"{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}",
                    method="POST",
                    body={"query": {"status": {"option": "securable"}, "type": cn_name}, "sort": {"price": "asc"}},
                    headers=hdrs,
                    timeout=10.0,
                )
                ids = (sres.get("result") or [])[:8]
                qid = sres.get("id") or ""
                if not ids:
                    continue
                fres = _http_json(
                    f"{host}/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(qid)}&realm=poe2",
                    method="GET",
                    headers=hdrs,
                    timeout=10.0,
                )
                ex_vals: list[float] = []
                for ent in (fres.get("result") or []):
                    pr = (ent.get("listing") or {}).get("price") or {}
                    amt = float(pr.get("amount") or 0)
                    cur = str(pr.get("currency") or "").lower()
                    if amt <= 0:
                        continue
                    if "exalted" in cur:
                        ex_vals.append(amt)
                    elif "divine" in cur:
                        ex_vals.append(amt * d2e)
                if not ex_vals:
                    continue
                med_ex = round(statistics.median(ex_vals), 2)
                if en_name == "Divine Orb" and med_ex > 10:
                    d2e = med_ex
                collected.append({
                    "name_cn": cn_name,
                    "name_en": en_name,
                    "category": cat_zh,
                    "exalted": med_ex,
                    "divine": round(1.0 if en_name == "Divine Orb" else (med_ex / max(1.0, d2e)), 4),
                    "listings": int(sres.get("total") or len(ex_vals)),
                })
            except Exception:
                continue

        if not collected:
            return {"ok": False, "error": "未能从国服集市拉取到有效报价，请检查 POESESSID 与国服赛区名是否正确"}

        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        try:
            push_res = _http_json(
                f"{base}/api/market/cn_push",
                method="POST",
                body={
                    "league": league,
                    "rates": {"divine_to_exalted": round(d2e, 2), "divine_to_chaos": round(d2e / 2.6, 2)},
                    "items": collected,
                },
                headers={"X-CN-Sync-Token": sync_tok},
                timeout=12.0,
            )
            self.cfg.update({"cn_de_rate": round(d2e, 1)})
            self.sync_market(force=True)
            return {"ok": True, "pushed": len(collected), "d2e": round(d2e, 1), "server": push_res}
        except Exception as exc:
            return {"ok": False, "error": f"已采到 {len(collected)} 项，但推送服务器失败：{exc}"}
