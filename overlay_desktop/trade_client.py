"""流放实验室桌面悬浮助手 · 双区服查价、词缀解析与 Trade2 直连引擎。

支持：
1. 国际服 Global（poe2lab.cc 每 30 分钟自动同步行情 + pathofexile.com/api/trade2 实时在售挂单）
2. 腾讯国服 CN（poe.game.qq.com/api/trade2 本机 POESESSID 直连实时挂单 + 汇率折算兜底）
3. 装备词缀 EN/CN 双语解析 + 对接 poe2lab.cc/api/pob/compare_item 获取 1.0 词缀 T 级与换装 DPS/EHP 差值
4. 管理员可选：一键本机采集国服核心通货/预兆均价并推送至 poe2lab.cc/api/market/cn_push
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import re
import ssl
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from config_store import APP_VERSION, ConfigStore, MARKET_CACHE_PATH
from price_engine import (
    TradeRateLimiter,
    analyze_craft_potential,
    analyze_map_hazards,
    build_tier_brackets,
    denoise_trade_listings,
    score_item_mods,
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
    "omens": "currency.omen", "预兆": "currency.omen", "預兆": "currency.omen",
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
}


def _infer_trade2_category(item_class: str, base_type: str = "") -> str:
    ic = (item_class or "").strip().lower()
    if ic in ITEM_CLASS_TO_TRADE2_CATEGORY:
        return ITEM_CLASS_TO_TRADE2_CATEGORY[ic]
    for k, v in ITEM_CLASS_TO_TRADE2_CATEGORY.items():
        if k in ic:
            return v
    bt = (base_type or "").strip().lower()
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
        elif re.match(r"^(?:暴击率|暴擊率|基础暴击率|Critical Hit Chance)\s*[:：]", ln, re.I) and nums:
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
_MULTILINE_PREFIX_SKS: set[str] = set()
_ITEM_MAP_LOADED = False
_ZH_TO_EN: dict[str, str] = {}
_ZH_TO_EN_COMPACT: dict[str, str] = {}
_EN_TO_CN: dict[str, str] = {}
_CN_KNOWN_VALUES: set[str] = set()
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
_MARKUP_UNWRAP_RE = re.compile(r"<[a-zA-Z0-9_:(),\-\s]+>\{\{?(.*?)\}?\}")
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

# 武器/护甲/药剂/引路石的基础属性行（绝不当作可查价词缀显示，完整覆盖 EN + 简中 + 繁中）
_PROP_LINE_RE = re.compile(
    r"^(?:"
    r"requirements|requires|level|str|dex|int|sockets|item level|stack size|quality|"
    r"physical damage|elemental damage|lightning damage|fire damage|cold damage|chaos damage|"
    r"critical hit chance|attacks per second|reload time|weapon range|"
    r"armour|evasion rating|energy shield|block chance|spirit|charm slots|"
    r"waystone tier|waystone drop chance|monster level|area level|grants skill|note|"
    r"需求|需要|等级|等級|力量|敏捷|智慧|智能|插槽|物品等级|物品等級|堆叠数量|堆疊數量|品质|品質|"
    r"物理伤害|物理傷害|元素伤害|元素傷害|闪电伤害|閃電傷害|火焰伤害|火焰傷害|冰霜伤害|冰冷伤害|冰冷傷害|混沌伤害|混沌傷害|"
    r"暴击率|暴擊率|暴擊機率|基础暴击率|攻击速度|攻擊速度|每秒攻击次数|每秒攻擊次數|装填时间|裝填時間|武器范围|武器範圍|射程|"
    r"护甲|護甲|闪避值|閃避值|闪避|閃避|能量护盾|能量護盾|格挡几率|格擋機率|精魂|护符栏位|護符欄位|魔力消耗|充能|持续时间|持續時間|恢复|恢復|"
    r"引路石阶数|換界石階級|换界石阶级|引路石掉落几率|換界石掉落機率|怪物等级|怪物等級|区域等级|區域等級|赋予技能|給予技能|备注|備註"
    r")\s*(?:[:：]|$)",
    re.I,
)

# 完整句子类说明/帮助文案/状态行/仓库标价备注（无冒号，必须单独过滤以免漏成前缀！）
_NON_MOD_SENTENCE_RE = re.compile(
    r"^(?:"
    r"right\s*click|shift\s*click|place\s+into|can\s+be\s+used\b|can\s+be\s+socketed\b|"
    r"travel\s+to\s+this\s+map\b|hold\s+(?:ctrl|alt|shift)\b|"
    r"lasts\s+\d|consumes\s+\d|currently\s+has\s+\d|recovers\s+\d|"
    r"~(?:b/o|price)\b|"
    r"可以在|可於|可于|放入|放置於|放置于|可镶嵌|可鑲嵌|右键点击|右鍵點擊|按住|"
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
    """优先从当前模块目录（支持 hotfix/py/ 热更新覆盖！）查找数据文件，再回退到 assets/。"""
    mod_dir = Path(__file__).resolve().parent
    meipass = Path(getattr(sys, "_MEIPASS", mod_dir))
    for cand in (mod_dir / filename, mod_dir / "assets" / filename, meipass / "assets" / filename, meipass / filename):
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


def _ensure_item_map() -> None:
    global _ITEM_MAP_LOADED, _ZH_TO_EN, _ZH_TO_EN_COMPACT, _EN_TO_CN, _CN_KNOWN_VALUES, _T2S_TABLE, _GLOSSARY_PHRASES
    if _ITEM_MAP_LOADED:
        return
    _ITEM_MAP_LOADED = True

    t2s_chars: dict[str, str] = {}
    phrases_map: dict[str, str] = {}

    p = _locate_data_file("item_zh_en_map.json")
    if p:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj.get("zh_to_en"), dict):
                _ZH_TO_EN.update({str(k): str(v) for k, v in obj["zh_to_en"].items() if k and v})
            if isinstance(obj.get("en_to_cn"), dict):
                _EN_TO_CN.update({str(k).lower(): str(v) for k, v in obj["en_to_cn"].items() if k and v})
            if isinstance(obj.get("t2s"), dict):
                for k, v in obj["t2s"].items():
                    if len(str(k)) == 1 and len(str(v)) == 1:
                        t2s_chars[str(k)] = str(v)
        except Exception:
            pass

    # 优先使用核验版 poe2_t2s_glossary.json（2,962 繁简字符 + 262 术语短语 + 7,179 底材 + 3,869 暗金/词条）
    # 注意：不再把 exact_en_classes（泛称如 Tablet/Waystones）混入底材表，避免魔法装误输出 query.type="Tablet" 报 HTTP 400！
    p_gloss = _locate_data_file("poe2_t2s_glossary.json")
    gloss_dicts: list[dict[str, Any]] = []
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

    # 两轮反向索引：第 1 轮优先写入标准大写官方英文名（如 Headhunter > headhunter），第 2 轮兜底小写键
    for pass_cased in (True, False):
        for sec in gloss_dicts:
            for en_raw, cn_raw in sec.items():
                en = str(en_raw or "").strip()
                cn = str(cn_raw or "").strip()
                if not en or not cn:
                    continue
                is_cased = any(ch.isupper() for ch in en)
                if pass_cased and not is_cased:
                    continue
                if not pass_cased and is_cased:
                    continue
                if cn not in _ZH_TO_EN:
                    _ZH_TO_EN[cn] = en
                en_low = en.lower()
                if en_low not in _EN_TO_CN:
                    _EN_TO_CN[en_low] = cn

    # 补充国际服官方繁中(TW) / 简中(SC) 常用核心译名别名（石板/碑牌、引路石/换界石、十字弓/战弩等）
    tw_sc_aliases: dict[str, str] = {
        "裂痕碑牌": "Breach Tablet",
        "裂隙碑牌": "Breach Tablet",
        "裂隙先驱石板": "Breach Tablet",
        "裂隙石板": "Breach Tablet",
        "祭祀碑牌": "Ritual Tablet",
        "儀式碑牌": "Ritual Tablet",
        "仪式碑牌": "Ritual Tablet",
        "仪式石板": "Ritual Tablet",
        "驱灵仪式石板": "Ritual Tablet",
        "譫妄碑牌": "Delirium Tablet",
        "谵妄碑牌": "Delirium Tablet",
        "惊悸石板": "Delirium Tablet",
        "迷雾石板": "Delirium Tablet",
        "惊悸迷雾石板": "Delirium Tablet",
        "探險碑牌": "Expedition Tablet",
        "探险碑牌": "Expedition Tablet",
        "探险石板": "Expedition Tablet",
        "先祖石板": "Expedition Tablet",
        "先祖秘藏石板": "Expedition Tablet",
        "輻照碑牌": "Irradiated Tablet",
        "辐照碑牌": "Irradiated Tablet",
        "辐照石板": "Irradiated Tablet",
        "先驱石板": "Irradiated Tablet",
        "先驱碑牌": "Irradiated Tablet",
        "先驅碑牌": "Irradiated Tablet",
        "能量辐照石板": "Irradiated Tablet",
        "裂隙先驱碑牌": "Breach Tablet",
        "惊悸先驱碑牌": "Delirium Tablet",
        "祭祀先驱碑牌": "Ritual Tablet",
        "探险先驱碑牌": "Expedition Tablet",
        "总督先驱碑牌": "Overseer Tablet",
        "深渊先驱碑牌": "Abyss Tablet",
        "神庙先驱碑牌": "Temple Tablet",
        "總督碑牌": "Overseer Tablet",
        "总督碑牌": "Overseer Tablet",
        "首领石板": "Overseer Tablet",
        "霸主石板": "Overseer Tablet",
        "深淵碑牌": "Abyss Tablet",
        "深渊碑牌": "Abyss Tablet",
        "深渊石板": "Abyss Tablet",
        "神廟碑牌": "Temple Tablet",
        "神庙碑牌": "Temple Tablet",
        "瓦尔神庙石板": "Temple Tablet",
        "神庙石板": "Temple Tablet",
    }
    for t_num in range(1, 17):
        en_ws = f"Waystone (Tier {t_num})"
        for alias in (
            f"引路石（{t_num} 阶）",
            f"引路石（ {t_num} 阶）",
            f"引路石({t_num}阶)",
            f"換界石（階級 {t_num}）",
            f"换界石（阶级 {t_num}）",
        ):
            tw_sc_aliases.setdefault(alias, en_ws)

    for k_alias, v_en in tw_sc_aliases.items():
        _ZH_TO_EN.setdefault(k_alias, v_en)

    # 同步索引简体化键与去空格紧凑键（优先保留带大写的官方英文名）
    snapshot_items = list(_ZH_TO_EN.items())
    for k, en in snapshot_items:
        sc_k = k.translate(_T2S_TABLE) if _T2S_TABLE else k
        if sc_k and sc_k not in _ZH_TO_EN:
            _ZH_TO_EN[sc_k] = en
        ck = _compact_zh_key(k)
        if ck:
            prev_en = _ZH_TO_EN_COMPACT.get(ck)
            if prev_en is None or (not any(c.isupper() for c in prev_en) and any(c.isupper() for c in en)):
                _ZH_TO_EN_COMPACT[ck] = en

    _CN_KNOWN_VALUES = set(_EN_TO_CN.values())


def _lookup_zh_to_en(text: str) -> str:
    """精确 + 繁转简 + 紧凑排版归一化查找官方英文名。"""
    _ensure_item_map()
    s = (text or "").strip()
    if not s:
        return ""
    en = _ZH_TO_EN.get(s)
    if en:
        return en
    sc = _to_sc(s)
    en = _ZH_TO_EN.get(sc)
    if en:
        return en
    ck = _compact_zh_key(sc)
    return _ZH_TO_EN_COMPACT.get(ck, "")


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
) -> tuple[str, bool]:
    """将物品名或底材名按目标区服转换为官方 Trade2 可识别语言（国际服->英文，国服->简体中文）。"""
    _ensure_item_map()
    s = (text or "").strip()
    if not s:
        return "", False
    has_zh = bool(re.search(r"[\u4e00-\u9fff]", s))
    if target_realm != "cn":
        # 国际服 pathofexile.com 必须传英文
        if not has_zh:
            return s, False
        sc = _to_sc(s)
        en = _lookup_zh_to_en(s)
        if not en and market_items:
            ck = _compact_zh_key(sc)
            for it in market_items:
                cn_m = str(it.get("name_cn") or "").strip()
                if cn_m and (cn_m == s or cn_m == sc or _compact_zh_key(cn_m) == ck):
                    en = str(it.get("name_en") or "").strip()
                    if en:
                        break
        if en:
            return en, True
        return "", False
    else:
        # 腾讯国服 poe.game.qq.com 必须传简体中文
        if has_zh:
            sc = _to_sc(s)
            if s in _CN_KNOWN_VALUES:
                return s, False
            if sc in _CN_KNOWN_VALUES:
                return sc, False
            en = _lookup_zh_to_en(s)
            if en:
                cn_official = _EN_TO_CN.get(en.lower())
                if cn_official:
                    return cn_official, (cn_official != s)
            return sc, False
        cn = _EN_TO_CN.get(s.lower())
        if not cn and market_items:
            sl = s.lower()
            for it in market_items:
                if str(it.get("name_en") or "").strip().lower() == sl:
                    cn = str(it.get("name_cn") or "").strip()
                    if cn:
                        break
        if cn:
            return cn, True
        return "", False


def _strip_roll_ranges(text: str) -> str:
    """剔除 PoE2 高级说明里的区间括号 (15-19)、`— 数值不可调整`、补丁标与尾部标签，还原简洁干净的单条词缀文本。"""
    s = _MARKUP_UNWRAP_RE.sub(r"\1", text or "")
    s = _UNSCALABLE_SUFFIX_RE.sub("", s)
    s = _ROLL_RANGE_RE.sub("", s)
    s = _MOD_TAG_RE.sub(" ", s)
    s = _PATCH_CSD_BADGE_RE.sub(" ", s)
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
    "skill", "技能等级", "spirit", "精魂", "movement speed", "移动速度",
    "maximum life", "最大生命", "生命上限", "energy shield", "能量护盾",
    "resistance", "抗性", "attack speed", "攻击速度", "cast speed", "施法速度",
    "critical", "暴击", "physical damage", "物理伤害", "spell damage", "法术伤害",
    "additional arrow", "额外发射", "rarity", "稀有度",
    "quantity of items", "物品数量", "pack size", "怪物群规模", "additional essence", "额外的精华",
    "irradiated", "能量辐照", "additional shrine", "额外的神龛", "breach", "裂隙", "ritual", "仪式", "tribute", "贡品",
)

_SCOPE_QUALIFIER_RE = re.compile(
    r"\s*[\(（](local|global|tablets|weapons|armour|jewel|jewellery|区域|部分|全域|石板|碑牌|武器|护甲|珠宝|首饰)[\)）]\s*",
    re.I,
)
_EN_PLURAL_NOUN_RE = re.compile(
    r"#\s*(uses|seconds|metres|meters|slots|charges|times|arrows|stacks|projectiles|breaches|shrines|essences|strongboxes|chests|altars|monsters|modifiers)\b",
    re.I,
)
_EN_PLURAL_TO_SING = {
    "uses": "use", "seconds": "second", "metres": "metre", "meters": "metre",
    "slots": "slot", "charges": "charge", "times": "time", "arrows": "arrow",
    "stacks": "stack", "projectiles": "projectile", "breaches": "breach",
    "shrines": "shrine", "essences": "essence", "strongboxes": "strongbox",
    "chests": "chest", "altars": "altar", "monsters": "monster", "modifiers": "modifier",
}
_LOCAL_CAPABLE_CATS = (
    "weapon.", "armour.helmet", "armour.chest", "armour.gloves",
    "armour.boots", "armour.shield", "armour.focus", "armour.buckler",
)
_TABLET_USES_ONLY_RE = re.compile(
    r"^(?:(?:剩余次数|剩餘次數)\s*[:：]?\s*(\d+)|(?:剩餘|剩余)\s*(\d+)\s*次(?:使用)?|(\d+)\s*uses?\s+remaining)$",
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


def _extract_scope_and_strip(text: str) -> tuple[str, str]:
    """识别并剥离 Trade2 词条中的 (Local)/(区域)/(部分)/(Global)/(Tablets) 等作用域括号。"""
    scope = "any"
    def _sub(m: re.Match[str]) -> str:
        nonlocal scope
        tok = m.group(1).lower()
        if tok in ("local", "区域", "部分"):
            scope = "local"
        elif tok in ("global", "全域"):
            scope = "global"
        elif tok in ("tablets", "石板", "碑牌"):
            scope = "tablet"
        return " "
    cleaned = _SCOPE_QUALIFIER_RE.sub(_sub, text or "")
    return cleaned, scope


def _norm_stat_skeleton(text: str) -> str:
    s = _strip_roll_ranges(text or "")
    s, _ = _extract_scope_and_strip(s)
    s = _to_sc(s)
    # 统一中文区间 "12 到 24" / "12 至 24" 为 "12 - 24"
    s = re.sub(r"([+-]?\d+(?:\.\d+)?|#)\s*[到至]\s*([+-]?\d+(?:\.\d+)?|#)", r"\1-\2", s)
    s = _NUM_RE.sub("#", s)
    s = s.lower()
    # 英文单复数与 GGG 官方拼写归一化
    s = s.replace("otherworldy", "otherworldly")
    s = re.sub(r"\ban\s+additional\b", "# additional", s)
    s = _EN_PLURAL_NOUN_RE.sub(lambda m: "#" + _EN_PLURAL_TO_SING.get(m.group(1).lower(), m.group(1).lower()), s)
    # 统一简中 / 繁中 / 国际服 zh_cn_full 常见同义写法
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
        .replace("一个", "#个")
    )
    s = re.sub(r"(?:基础|点)(物理|火焰|冰霜|闪电|混沌)伤害", r"\1伤害", s)
    s = re.sub(r"[\+\-%\s,:：·，。、；~–—\(\)（）\[\]【】\"'“”‘’「」『』]+", "", s)
    return s


def _loose_stat_skeleton(sk: str) -> str:
    """弱化地图/区域前缀差异的兜底骨架（仅精确骨架未命中时启用）。"""
    if not sk or len(sk) < 8:
        return ""
    out = sk
    for tok in (
        "你地图中的", "你地图中", "地图内的", "地图内", "区域内的", "区域内", "地图中的", "地图中",
        "inyourmaps", "inyourmap", "inthisarea", "inarea", "inmaps", "inmap",
    ):
        out = out.replace(tok, "")
    return out if len(out) >= 6 and out != sk else ""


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
    priority = {"explicit": 6, "implicit": 5, "fractured": 4, "desecrated": 3, "enchant": 2, "rune": 2, "crafted": 2, "pseudo": 1}

    def _index_entry(stype: str, raw_txt: str, row: dict[str, Any]) -> None:
        if not raw_txt:
            return
        _, scope = _extract_scope_and_strip(raw_txt)
        sk = _norm_stat_skeleton(raw_txt)
        if not sk:
            return
        skey = (stype, scope, sk)
        if skey not in _STAT_SCOPED_INDEX:
            _STAT_SCOPED_INDEX[skey] = row
        # 无 scope 索引优先写入非 local（避免全局词缀误命中 local，local 由 scoped 索引按物品部位精准优先匹配）
        key = (stype, sk)
        if key not in _STAT_INDEX:
            _STAT_INDEX[key] = row
        else:
            prev_row = _STAT_INDEX[key]
            if prev_row.get("id") != row.get("id"):
                bucket = _STAT_COLLISIONS.setdefault(key, [prev_row])
                if not any(r.get("id") == row.get("id") for r in bucket):
                    bucket.append(row)
            if scope != "local" and _extract_scope_and_strip(str(prev_row.get("en") or prev_row.get("cn") or ""))[1] == "local":
                _STAT_INDEX[key] = row
        prev = _STAT_ANY_INDEX.get(sk)
        if (prev is None) or (priority.get(stype, 0) > priority.get(str(prev.get("t") or ""), 0)):
            _STAT_ANY_INDEX[sk] = row
        lsk = _loose_stat_skeleton(sk)
        if lsk and lsk not in _STAT_LOOSE_INDEX:
            _STAT_LOOSE_INDEX[lsk] = row
        # 记录多行官方词缀的首行骨架（用于无高级说明头时也能自动合并双行碑牌基底等 116 条多行词缀！）
        if "\n" in raw_txt:
            first_ln = raw_txt.split("\n", 1)[0].strip()
            fsk = _norm_stat_skeleton(first_ln)
            if fsk:
                _MULTILINE_PREFIX_SKS.add(fsk)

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
                    id_to_row[sid] = row
                    for raw_txt in (row.get("en") or "", row.get("cn") or ""):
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
    ("降低", "提高"),
    ("减少", "提高"),
    ("減少", "提高"),
    ("降低", "增加"),
    ("减少", "增加"),
    ("总降", "总增"),
    ("總降", "總增"),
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


def _lookup_stat_row(cand_text: str, kind: str, preferred_scope: str) -> dict[str, Any] | None:
    sk = _norm_stat_skeleton(cand_text)
    if not sk:
        return None
    cands_sk = [sk]
    if sk.startswith("#") and sk.count("#") == 1:
        cands_sk.append(sk[1:] + "#")
    elif sk.endswith("#") and sk.count("#") == 1:
        cands_sk.append("#" + sk[:-1])

    # 1) 优先按物品部位作用域 (local / global / tablet) 精准命中
    kind_order = [kind] if kind == "explicit" else [kind, "explicit"]
    if preferred_scope in ("local", "global", "tablet"):
        for k_sk in cands_sk:
            for st in kind_order:
                hit = _STAT_SCOPED_INDEX.get((st, preferred_scope, k_sk))
                if hit:
                    return hit
            # 跨 kind 尝试同 scope（例如 fractured/desecrated 上的 local 护甲%）
            if preferred_scope == "local":
                for st in ("explicit", "fractured", "desecrated", "enchant"):
                    hit = _STAT_SCOPED_INDEX.get((st, "local", k_sk))
                    if hit:
                        return hit

    # 2) 标准精确骨架匹配（遇同骨架多常量词缀如 每 10/20/25 敏捷 自动按字面常量精准消歧！）
    for k_sk in cands_sk:
        for st in kind_order:
            h0 = _STAT_INDEX.get((st, k_sk))
            if h0:
                return _disambiguate_collision((st, k_sk), cand_text, h0)
        hit = _STAT_ANY_INDEX.get(k_sk)
        if hit:
            return _disambiguate_collision((str(hit.get("t") or "explicit"), k_sk), cand_text, hit)

    # 3) 兜底弱化地图/区域前缀差异
    lsk = _loose_stat_skeleton(sk)
    if lsk:
        hit = _STAT_LOOSE_INDEX.get(lsk)
        if hit:
            return hit
    return None


def match_mod_to_trade2_stat(
    raw_line: str,
    zh_line: str = "",
    kind: str = "explicit",
    trade2_category: str = "",
) -> dict[str, Any]:
    """将游戏内粘贴的单条/多行英文/中文词缀精准映射到官方 GGG/腾讯 Trade2 Stat ID 与默认 85% 阈值。"""
    _ensure_stat_index()
    clean_raw = _strip_roll_ranges(raw_line or "")
    cat_low = (trade2_category or "").lower()
    if any(cat_low.startswith(p) for p in _LOCAL_CAPABLE_CATS):
        preferred_scope = "local"
    elif cat_low == "map.tablet":
        preferred_scope = "tablet"
    elif cat_low.startswith(("accessory.", "jewel", "flask.", "armour.quiver")):
        preferred_scope = "global"
    else:
        preferred_scope = "any"

    hit: dict[str, Any] | None = None
    inverted = False

    # 0) 兜底处理单行碑牌剩余次数（如未与首行合并时仍可独立勾选筛选）
    m_uses = _TABLET_USES_ONLY_RE.match(clean_raw)
    if m_uses:
        u_num = next((int(g) for g in m_uses.groups() if g), None)
        pseudo_row = _STAT_ANY_INDEX.get(_norm_stat_skeleton("# uses remaining (Tablets)")) or {
            "id": "pseudo.pseudo_number_of_uses_remaining",
            "t": "pseudo",
            "en": "# uses remaining (Tablets)",
            "cn": "使用剩余 # 次（石板）",
        }
        return {
            "stat_id": str(pseudo_row.get("id") or "pseudo.pseudo_number_of_uses_remaining"),
            "stat_cn": str(pseudo_row.get("cn") or "使用剩余 # 次（石板）"),
            "roll_val": float(u_num) if u_num is not None else None,
            "min_val": u_num,
            "max_val": None,
            "inverted": False,
            "default_checked": False,
        }

    # 1) 正常正向匹配（同时尝试原文、glossary 短语转简中、快捷译文）
    cands_in = [raw_line]
    gl_raw = _apply_glossary_t2s(raw_line or "")
    if gl_raw and gl_raw != raw_line:
        cands_in.append(gl_raw)
    if zh_line and zh_line != raw_line:
        cands_in.append(zh_line)

    for cand in cands_in:
        if not cand:
            continue
        hit = _lookup_stat_row(cand, kind, preferred_scope)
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
                    h_inv = _lookup_stat_row(swapped, kind, preferred_scope)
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
        if inverted:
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

    blob = f"{raw_line} {zh_line}".lower()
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
    ("to Level of all Spell Skills", "所有法术技能等级"),
    ("to Level of all Melee Skills", "所有近战技能等级"),
    ("to Level of all Minion Skills", "所有召唤生物技能等级"),
    ("to Level of all Skill Gems", "所有技能宝石等级"),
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
}


def translate_mod_quick(line: str) -> str:
    txt = (line or "").strip()
    if not txt or re.search(r"[\u4e00-\u9fff]", txt):
        return txt
    out = txt
    for en, cn in EN_MOD_GLOSSARY:
        out = out.replace(en, cn)
    return out


def _extract_clean_base_type(name: str, rarity_zh: str) -> tuple[str, bool]:
    """从普通/魔法装备标题中剥离「精良的/前缀的 后缀之/of ...」，还原官方可识别的真实底材名。
    返回 (base_name, is_verified_known_base)。
    """
    _ensure_item_map()
    s = (name or "").strip()
    if not s:
        return "", False
    # 先剥离常见品质/合成前缀
    s_clean = re.sub(r"^(?:精良的|卓越的|品质的|高级的|Superior|Exceptional|Synthesised)\s+", "", s, flags=re.I).strip()
    if rarity_zh in ("通货", "宝石"):
        return s_clean or s, True

    has_zh = bool(re.search(r"[\u4e00-\u9fff]", s_clean))
    if has_zh:
        sc = _to_sc(s_clean)
        if s_clean in _ZH_TO_EN or sc in _ZH_TO_EN or _compact_zh_key(sc) in _ZH_TO_EN_COMPACT:
            return sc, True
        # 魔法装如「闪烁的 吸收之 巫妪小刀」：优先取词典中最长匹配底材后缀（排除泛物品类别名如「碑牌」「引路石」）
        best = ""
        for k in _ZH_TO_EN.keys():
            if len(k) >= 2 and k not in _GENERIC_ITEM_CLASSES_ZH and (sc.endswith(k) or k in sc) and len(k) > len(best):
                best = k
        if best:
            return best, True
        # 兜底按中文魔法缀词特征剥离：「XX的 YY之 巫妪小刀」-> 取最后一段
        if rarity_zh == "魔法":
            parts = [p.strip() for p in re.split(r"\s+", sc) if p.strip()]
            if len(parts) >= 2:
                cand = parts[-1]
                cand = re.sub(r"^.+?[之的]", "", cand).strip() or cand
                if cand and cand != sc:
                    return cand, (cand in _ZH_TO_EN)
            m_tail = re.search(r"(?:之|的)\s*([\u4e00-\u9fff]{2,})$", sc)
            if m_tail:
                cand = m_tail.group(1)
                return cand, (cand in _ZH_TO_EN)
        return sc, False
    else:
        low = s_clean.lower()
        if low in _EN_TO_CN:
            return s_clean, True
        # 英文魔法装如 "Gleaming Dualstring Bow of the Tempest" -> 去掉 "of ..." 再匹配最长底材
        no_of = re.sub(r"\s+of\s+.+$", "", s_clean, flags=re.I).strip()
        no_of_low = no_of.lower()
        best_en = ""
        for k in _EN_TO_CN.keys():
            if len(k) >= 4 and (no_of_low.endswith(k) or k in no_of_low) and len(k) > len(best_en):
                best_en = k
        if best_en:
            # 保留原始大小写切片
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
_PATCH_CSD_BADGE_RE = re.compile(r"\s*\[(?:T[0-3]|☠|⚠|★|✦|顶|高|优|核心|自定|BD)[^\[\]|]{1,36}\]")
_PATCH_GENERIC_BRACKET_PREFIX_RE = re.compile(r"^\[[^\[\]|]{1,20}\]\s*")
_PATCH_GENERIC_BRACKET_SUFFIX_RE = re.compile(r"\s*\[[^\[\]|]{1,20}\]$")


def _strip_poe2lab_patch_tags(text: str) -> str:
    """兼容流放实验室客户端原生补丁（剥离物品名前/后价签与石板/碑牌/做装/符文/灵魂核心简称标，以及词缀末尾/中间 `[☠/⚠/★/✦/T0-T3/顶/高/优]` 标注，确保查价 100% 精准）。"""
    out_lines: list[str] = []
    in_header = True
    for ln in (text or "").replace("\r\n", "\n").split("\n"):
        if re.match(r"^-{4,}$", ln.strip()):
            in_header = False
        s = _MARKUP_UNWRAP_RE.sub(r"\1", ln)
        s = _PATCH_CSD_BADGE_RE.sub(" ", s)
        s = _PATCH_PREFIX_TAG_RE.sub("", s)
        s = _PATCH_SUFFIX_TAG_RE.sub("", s)
        # 物品头区块的名称/底材行兜底剥离任意补丁短标 `[+力量]` / `[全元素抗]` / `[1.2D]`（PoE2 原版物品名绝不带方括号）
        if in_header and not (":" in s or "：" in s):
            s = _PATCH_GENERIC_BRACKET_PREFIX_RE.sub("", s)
            s = _PATCH_GENERIC_BRACKET_SUFFIX_RE.sub("", s)
        s = re.sub(r"\s{2,}", " ", s).rstrip()
        out_lines.append(s)
    return "\n".join(out_lines).strip()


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
    text = _strip_poe2lab_patch_tags(raw_text)
    if not text:
        return {"ok": False, "error": "剪贴板为空，请将鼠标悬停在游戏装备上按 Ctrl+D"}

    blocks = [
        [ln.strip() for ln in blk.splitlines() if ln.strip()]
        for blk in re.split(r"\n-{4,}\n", text)
        if blk.strip()
    ]
    if not blocks:
        return {"ok": False, "error": "未识别到有效的装备区块"}

    header = blocks[0]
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

    # 提前推导 trade2_category，供词缀匹配精准区分 Local（武器/护甲/盾牌）vs Global（首饰/珠宝/药剂）与碑牌！
    trade2_category = _infer_trade2_category(item_class, base_type)

    ilvl = 0
    stack_size = 1
    stack_max = 1
    quality = 0
    corrupted = False
    is_cn = bool(re.search(r"[\u4e00-\u9fff]", text))

    implicits: list[dict[str, Any]] = []
    explicits: list[dict[str, Any]] = []
    meta_lines: list[str] = []

    skip_prefixes = (
        "requirements", "需求", "level:", "等级:", "等级：", "str:", "dex:", "int:",
        "力量:", "敏捷:", "智慧:", "sockets:", "插槽:", "item level:", "物品等级:", "物品等级：",
        "stack size:", "堆叠数量:", "quality:", "品质:", "corrupted", "已腐化",
        "unidentified", "未鉴定", "physical damage:", "elemental damage:", "critical hit chance:",
        "attacks per second:", "armour:", "evasion rating:", "energy shield:", "block chance:",
        "物理伤害:", "元素伤害:", "暴击率:", "每秒攻击次数:", "护甲:", "闪避值:", "能量护盾:",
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
            if low in ("corrupted", "已腐化", "已汙染", "已污染"):
                corrupted = True
                is_meta_blk = True
                continue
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
            # 跳过武器/护甲/药剂基础属性行与提示说明行（如 闪电伤害: 3-37 / 装填时间: 0.85）
            if _PROP_LINE_RE.match(ln) or any(low.startswith(sp) for sp in skip_prefixes):
                meta_lines.append(ln)
                is_meta_blk = True
                continue
            # 跳过武器/底材纯冒号属性行（但保留碑牌 `剩余次数: 10` 给双行基底合并！）
            if re.match(r"^[^+\d]{2,16}[:：]\s*\d", ln) and not cur_hdr and not _TABLET_USES_ONLY_RE.match(_strip_roll_ranges(ln)):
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
            rv = st_match["roll_val"]
            rv_str = str(int(rv)) if (rv is not None and float(rv).is_integer()) else (str(rv) if rv is not None else "")
            disp_zh = (
                st_match["stat_cn"].replace("\n", " · ").replace("#", rv_str)
                if (
                    not is_cn
                    and st_match["stat_cn"]
                    and rv is not None
                    and "#" in st_match["stat_cn"]
                    and st_match["stat_cn"].count("#") == 1
                )
                else zh_line
            )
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
            }
            if tag in ("implicit", "enchant", "rune"):
                implicits.append(entry)
            else:
                explicits.append(entry)

    local_stats = _extract_local_stats(meta_lines)

    # 为稀有装备（以及魔法碑牌/珠宝）智能预选核心可查价词缀（首次 Ctrl+D 秒出真实同款价格，勾选框与之 1:1 同步）
    is_attack_wep = trade2_category in _ATTACK_WEAPON_CATS
    auto_dps_min = round(local_stats["total_dps"] * 0.85, 1) if (rarity_zh == "稀有" and is_attack_wep and local_stats["total_dps"] >= 60) else None
    all_mods_for_pick: list[tuple[int, dict[str, Any]]] = []
    for m in explicits:
        if not m.get("stat_id"):
            continue
        blob = f"{m.get('raw', '')} {m.get('zh', '')}".lower()
        # 攻击武器已启用总秒伤 DPS 筛选时，跳过纯本地点伤/物理%以免与 DPS 重复叠加导致 0 挂单
        if auto_dps_min and any(k in blob for k in ("附加", "adds ", "物理伤害提高", "increased physical damage", "命中值", "accuracy")):
            continue
        score = 10
        if m.get("default_checked"):
            score += 50
        if m.get("kind") == "fractured":
            score += 20
        t_num = m.get("tier")
        if isinstance(t_num, int) and t_num > 0:
            score += max(0, (10 - t_num) * 4)
        if any(k in blob for k in ("技能等级", "level of all", "精魂", "spirit", "移动速度", "movement speed", "额外发射", "additional arrow", "物品数量", "quantity", "怪物群规模", "pack size")):
            score += 35
        all_mods_for_pick.append((score, m))
    all_mods_for_pick.sort(key=lambda x: x[0], reverse=True)
    max_auto = 1 if auto_dps_min else 2
    picked_ids = {id(m) for _, m in all_mods_for_pick[:max_auto]}
    for m in implicits + explicits:
        m["auto_checked"] = id(m) in picked_ids

    return {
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
        "local_stats": local_stats,
        "auto_dps_min": auto_dps_min,
        "meta_lines": meta_lines[:10],
        "implicits": implicits,
        "explicits": explicits,
    }


def _http_json_with_headers(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> tuple[dict[str, Any], Any]:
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
    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw) if raw.strip() else {}
        return parsed, resp.headers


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


class TradeClient:
    """统一管理国际服 + 腾讯国服实时市价、直连 Trade2 挂单、多档组合查价、一键传送藏身处与 poe2lab.cc 换装算伤。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self.market_snap: dict[str, Any] = {}
        self.last_market_fetch: float = 0.0
        self._pob_cache_code: str = ""
        self._pob_cache_profile: dict[str, Any] = {}
        self._trade_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._rate_limiter = TradeRateLimiter(min_interval=0.55)
        self._last_travel_ts: float = 0.0
        self._load_disk_cache()

    def _load_disk_cache(self) -> None:
        if MARKET_CACHE_PATH.exists():
            try:
                self.market_snap = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
                self.last_market_fetch = float(self.market_snap.get("_fetched_ts") or 0)
            except Exception:
                self.market_snap = {}

    _POE_NINJA_EXCHANGE_TYPES: tuple[tuple[str, str], ...] = (
        ("Currency", "通货"),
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

        def _fetch_one(api_type: str) -> dict[str, Any] | None:
            u = (
                "https://poe.ninja/poe2/api/economy/exchange/current/overview"
                f"?league={urllib.parse.quote(target_league)}&type={urllib.parse.quote(api_type)}"
            )
            try:
                return _http_json(u, timeout=6.0)
            except Exception:
                return None

        # 先探测 Currency；若 poe.ninja 不可达则立即中止，绝不阻塞等待 14 次超时
        first_type, first_cat = self._POE_NINJA_EXCHANGE_TYPES[0]
        first_data = _fetch_one(first_type)
        if not isinstance(first_data, dict) or not first_data.get("lines"):
            return {}

        cat_payloads: list[tuple[str, str, dict[str, Any]]] = [(first_type, first_cat, first_data)]
        rest_specs = self._POE_NINJA_EXCHANGE_TYPES[1:]
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(_fetch_one, at): (at, cz) for at, cz in rest_specs}
            for fut in concurrent.futures.as_completed(futs):
                at, cz = futs[fut]
                try:
                    d = fut.result()
                except Exception:
                    d = None
                if isinstance(d, dict) and d.get("lines"):
                    cat_payloads.append((at, cz, d))

        rates: dict[str, float] = {"divine": 1.0, "exalted": 0.0, "chaos": 0.0}
        all_items: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()

        for api_type, cat_zh, data in cat_payloads:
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
                name_cn = _EN_TO_CN.get(name_en.lower()) or name_en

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
            "categories": [cz for _, cz in self._POE_NINJA_EXCHANGE_TYPES],
            "item_count": len(all_items),
            "items": all_items,
        }

    def sync_market(self, force: bool = False) -> dict[str, Any]:
        """从 poe2lab.cc 拉取 30 分钟自动更新的实时行情（含国际服全量 + 可选国服实盘），失败或条目过少时自动回退直连 poe.ninja 14 大类。"""
        now = time.time()
        if not force and self.market_snap.get("items") and (now - self.last_market_fetch) < 1500:
            return self.get_market_summary()
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        url = f"{base}/api/market/prices?limit=1500"
        data: dict[str, Any] | None = None
        primary_err = ""
        try:
            data = _http_json(url, timeout=14.0)
        except urllib.error.HTTPError as he:
            if he.code == 422:
                # 兼容尚未升级 limit 上限的旧版远端服务端
                try:
                    data = _http_json(f"{base}/api/market/prices?limit=500", timeout=10.0)
                except Exception as exc2:
                    primary_err = str(exc2)[:180]
            else:
                primary_err = str(he)[:180]
        except Exception as exc:
            primary_err = str(exc)[:180]

        items_list = (data or {}).get("items") if isinstance(data, dict) else None
        if not isinstance(items_list, list) or len(items_list) < 100:
            # 回退直连 poe.ninja 全部 14 个 PoE2 1.0 交易品分类
            league_hint = (
                str((data or {}).get("league") or "").strip()
                or str(self.market_snap.get("league") or "").strip()
                or str(self.cfg.get("global_league") or "").strip()
            )
            try:
                fb_data = self._fetch_poe_ninja_direct(league_hint=league_hint)
            except Exception:
                fb_data = {}
            if fb_data and len(fb_data.get("items") or []) > len(items_list or []):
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

    def get_market_summary(self) -> dict[str, Any]:
        snap = self.market_snap or {}
        rates = snap.get("rates") or {}
        cn_live = snap.get("cn_live") or {}
        return {
            "ok": bool(snap.get("items")),
            "league": snap.get("league") or self.cfg.get("global_league") or "Conquerors of Wraeclast",
            "league_cn": snap.get("league_cn") or "瓦尔克拉斯征服者",
            "available_leagues": snap.get("available_leagues") or [],
            "available_leagues_cn": snap.get("available_leagues_cn") or {},
            "updated_at": snap.get("updated_at") or "离线缓存",
            "rates": {
                "divine_to_exalted": float(rates.get("divine_to_exalted") or 150),
                "divine_to_chaos": float(rates.get("divine_to_chaos") or 60),
            },
            "item_count": len(snap.get("items") or []),
            "auto_refresh": snap.get("auto_refresh") or {"interval_min": 30},
            "cn_live": {
                "available": bool(cn_live.get("available")),
                "item_count": int(cn_live.get("item_count") or 0),
                "updated_at": cn_live.get("updated_at") or "",
                "rates": cn_live.get("rates") or {},
            },
            "top_items": (snap.get("items") or [])[:40],
        }

    def _find_market_item(self, name: str, base_type: str = "") -> dict[str, Any] | None:
        items = self.market_snap.get("items") or []
        if not items:
            return None
        _ensure_item_map()
        raw_cands = [t.strip() for t in (name, base_type) if t and t.strip()]
        targets_set: set[str] = set()
        for t in raw_cands:
            targets_set.add(t.lower())
            sc = _to_sc(t)
            if sc:
                targets_set.add(sc.lower())
            en_m = _lookup_zh_to_en(t)
            if en_m:
                targets_set.add(en_m.lower())
        targets = list(targets_set)
        if not targets:
            return None
        for it in items:
            en = str(it.get("name_en") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip().lower()
            if en in targets or cn in targets:
                return it
        for it in items:
            en = str(it.get("name_en") or "").strip().lower()
            cn = str(it.get("name_cn") or "").strip().lower()
            for t in targets:
                if len(t) >= 4 and (t == en or t == cn or (en and en in t) or (cn and cn in t)):
                    return it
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
    ) -> dict[str, Any]:
        """直接请求官方 Trade2 搜索 API（国际服 pathofexile.com / 腾讯国服 poe.game.qq.com），支持汉化国际服中英映射与词缀/DPS/类别精准筛选。"""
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
        cat_opt = str(parsed.get("trade2_category") or _infer_trade2_category(parsed.get("item_class") or "", raw_base)).strip()

        mkt_items = self.market_snap.get("items") or []
        q_name, _ = translate_item_text_for_realm(raw_name, realm, mkt_items)
        q_base, _ = translate_item_text_for_realm(raw_base, realm, mkt_items)

        stat_filters: list[dict[str, Any]] = []
        for f in (custom_filters or []):
            sid = str(f.get("stat_id") or "").strip()
            if not sid:
                continue
            val_obj: dict[str, Any] = {}
            if f.get("min") not in (None, ""):
                try:
                    val_obj["min"] = float(f["min"])
                except Exception:
                    pass
            if f.get("max") not in (None, ""):
                try:
                    val_obj["max"] = float(f["max"])
                except Exception:
                    pass
            stat_filters.append({"id": sid, "value": val_obj} if val_obj else {"id": sid})

        # 腾讯国服官方过滤器仅允许 status.option = "securable"（立即购买），国际服默认 "available"
        status_opt = "securable" if is_cn else "available"
        query_obj: dict[str, Any] = {
            "status": {"option": status_opt},
            "stats": [{"type": "and", "filters": stat_filters}],
        }
        filters_obj: dict[str, Any] = {}
        type_f: dict[str, Any] = {}
        equip_f: dict[str, Any] = {}

        # 魔法装若底材未在词典验证且包含空格/的/之/of，绝不直接作为 query.type 发送（否则官盘必报 HTTP 400）
        looks_like_magic_affix_name = bool(
            rarity == "魔法"
            and not parsed.get("base_type_verified", False)
            and (" " in q_base or "的" in q_base or "之" in q_base or " of " in q_base.lower())
        )

        if rarity == "传奇":
            if q_name and q_base and q_name != q_base:
                query_obj["name"] = q_name
                query_obj["type"] = q_base
            elif q_name:
                query_obj["name"] = q_name
            elif q_base:
                query_obj["type"] = q_base
            elif cat_opt:
                type_f["category"] = {"option": cat_opt}
                type_f["rarity"] = {"option": "unique"}
        elif rarity in ("通货", "宝石"):
            if q_base or q_name:
                query_obj["type"] = q_base or q_name
            elif cat_opt:
                type_f["category"] = {"option": cat_opt}
        else:
            # 稀有/魔法/普通装备：有词缀或 DPS 筛选时按官方 Trade2 category 查同部位真实同款（完全语言无关！）
            has_smart_filter = bool(stat_filters or (dps_min and dps_min > 0))
            is_generic_cls = q_base.lower() in _GENERIC_ITEM_CLASSES_EN or q_base in _GENERIC_ITEM_CLASSES_ZH
            if has_smart_filter:
                if cat_opt:
                    type_f["category"] = {"option": cat_opt}
                # 碑牌/引路石保留具体底材类型（如 Irradiated Tablet / Waystone (Tier 15)），避免不同类型碑牌或 T1/T15 混查！
                if cat_opt in ("map.tablet", "map.waystone") and q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
                elif not cat_opt and q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
                if dps_min and dps_min > 0:
                    equip_f["dps"] = {"min": round(float(dps_min), 1)}
            else:
                # 仅查底材（无词缀/白底/魔法底材）：绝不把魔法前后缀全名或泛类名直接发给官盘触发 HTTP 400！
                if q_base and not is_generic_cls and not looks_like_magic_affix_name:
                    query_obj["type"] = q_base
                elif cat_opt:
                    type_f["category"] = {"option": cat_opt}
                elif q_base and not is_generic_cls:
                    query_obj["type"] = q_base
                if ilvl >= 70:
                    type_f["ilvl"] = {"min": max(1, ilvl - 2)}

        if type_f:
            filters_obj["type_filters"] = {"filters": type_f}
        if equip_f:
            filters_obj["equipment_filters"] = {"filters": equip_f}
        if filters_obj:
            query_obj["filters"] = filters_obj

        payload_body = {"query": query_obj, "sort": {"price": "asc"}}
        q_json = json.dumps(payload_body, ensure_ascii=False, separators=(",", ":"))
        q_encoded = urllib.parse.quote(q_json)
        portal_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}?q={q_encoded}"

        # 45 秒同查询结果缓存：防止重复按 Ctrl+D / 多档查价触发官方 429 频控，同时毫秒级响应
        cache_key = f"{realm}|{league}|{q_json}"
        now_ts = time.time()
        cached = self._trade_cache.get(cache_key)
        if cached and (now_ts - cached[0]) < 45.0:
            return dict(cached[1])

        if is_cn and not cookie_val:
            return {
                "queried": False,
                "needs_cookie": True,
                "portal_url": portal_url,
                "league": league,
                "applied_mods_count": len(stat_filters),
                "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                "category": cat_opt,
                "message": "腾讯国服官方集市需要本机 POESESSID 才能直拉精确挂单（仅存本机，在「设置」页 30 秒填入即可）。点「官盘集市 ↗」已自动带入同部位词缀条件！",
                "listings": [],
            }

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
                    # 自动降级重试：若因未知底材名（如魔法前后缀名/新版本底材译名差异）或个别无效 stat_id 触发 400，改用同部位 category 兜底重查！
                    retry_q = json.loads(json.dumps(query_obj, ensure_ascii=False))
                    did_relax = False
                    if ("type" in retry_q or "name" in retry_q) and cat_opt:
                        retry_q.pop("type", None)
                        retry_q.pop("name", None)
                        retry_q.setdefault("filters", {}).setdefault("type_filters", {}).setdefault("filters", {})["category"] = {"option": cat_opt}
                        did_relax = True
                        fallback_note = "已自动按同部位类型查价"
                    elif stat_filters:
                        retry_q["stats"] = [{"type": "and", "filters": []}]
                        if not retry_q.get("type") and cat_opt:
                            retry_q.setdefault("filters", {}).setdefault("type_filters", {}).setdefault("filters", {})["category"] = {"option": cat_opt}
                        did_relax = True
                        fallback_note = "部分词缀官盘 ID 不兼容，已自动放宽为同部位查价"
                    if did_relax:
                        retry_body = {"query": retry_q, "sort": {"price": "asc"}}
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
                    else:
                        raise
                else:
                    raise
            self._rate_limiter.observe_headers(host_key, s_hdrs)
            qid = search_res.get("id") or ""
            ids = (search_res.get("result") or [])[:10]
            total = int(search_res.get("total") or 0)
            result_url = f"{host}/trade2/search/poe2/{urllib.parse.quote(league)}/{qid}" if qid else portal_url
            if not ids:
                empty_res = {
                    "queried": True,
                    "total": total,
                    "league": league,
                    "portal_url": result_url,
                    "applied_mods_count": len(stat_filters),
                    "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                    "category": cat_opt,
                    "listings": [],
                    "message": "当前组合在售挂单数为 0（孤品或条件偏严，可切换下方次级组合档位参考）",
                }
                self._trade_cache[cache_key] = (now_ts, empty_res)
                return empty_res
            fetch_url = f"{host}/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(qid)}&realm=poe2"
            self._rate_limiter.wait_slot(host_key)
            fetch_res, f_hdrs = _http_json_with_headers(fetch_url, method="GET", headers=hdrs, timeout=10.0)
            self._rate_limiter.observe_headers(host_key, f_hdrs)
            listings: list[dict[str, Any]] = []
            rates = (self.market_snap.get("rates") or {})
            d2e = float(self.cfg.get("cn_de_rate") or rates.get("divine_to_exalted") or 180) if is_cn else float(rates.get("divine_to_exalted") or 150)
            d2c = float(rates.get("divine_to_chaos") or 60)

            for entry in (fetch_res.get("result") or []):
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
                ex_eq = amt
                if "divine" in cur:
                    ex_eq = amt * d2e
                elif "chaos" in cur and d2c > 0:
                    ex_eq = amt * (d2e / d2c)
                elif "alch" in cur or "regal" in cur or "vaal" in cur:
                    ex_eq = amt * 0.5
                cur_short = _TRADE_CUR_SHORT.get(cur, cur.upper()[:6])
                amt_disp = int(amt) if float(amt).is_integer() else round(amt, 2)
                hideout_token = str(lst.get("hideout_token") or "").strip()
                whisper_token = str(lst.get("whisper_token") or "").strip()
                whisper_txt = str(lst.get("whisper") or "").strip()
                fee_gold = int(lst.get("fee") or 0)
                stash_obj = lst.get("stash") or {}
                item_obj = entry.get("item") or {}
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
                })

            summary = denoise_trade_listings(listings, d2e) if listings else {}
            ok_res = {
                "queried": True,
                "total": total,
                "league": league,
                "portal_url": result_url,
                "applied_mods_count": len(stat_filters),
                "applied_dps_min": round(float(dps_min), 1) if (dps_min and dps_min > 0) else None,
                "category": cat_opt,
                "summary": summary,
                "listings": listings[:8],
            }
            if fallback_note:
                ok_res["message"] = fallback_note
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
            else:
                detail_tail = f"：{err_detail[:90]}" if err_detail else f"（请检查赛区名「{league}」是否正确）"
                hint = f"官方集市接口返回 HTTP {code}{detail_tail}"
            return {"queried": False, "portal_url": portal_url, "league": league, "applied_mods_count": len(stat_filters), "error": hint, "listings": []}
        except Exception as exc:
            return {"queried": False, "portal_url": portal_url, "league": league, "applied_mods_count": len(stat_filters), "error": f"直连集市超时或受限：{str(exc)[:120]}", "listings": []}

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

    def price_check_item(self, raw_text: str, *, fetch_live_trade: bool = True) -> dict[str, Any]:
        """全链路装备估价 + 智能词缀/DPS 查同款 + 1.0 换装评估 + 双区服并发查询。"""
        parsed = parse_item_clipboard(raw_text)
        if not parsed.get("ok"):
            return parsed

        realm, realm_notice = self._resolve_effective_realm(parsed)
        if not self.market_snap.get("items"):
            self.sync_market(force=False)

        rates = (self.market_snap.get("rates") or {})
        intl_de = float(rates.get("divine_to_exalted") or 150)
        intl_dc = float(rates.get("divine_to_chaos") or 60)
        cn_de = max(1.0, float(self.cfg.get("cn_de_rate") or intl_de))
        cn_mult = max(0.1, float(self.cfg.get("cn_mult") or 1.0))

        # 1) 命中本地实时通货/预兆/精华/骨头/符文市价
        mkt_hit = self._find_market_item(parsed.get("name") or "", parsed.get("base_type") or "")
        market_quote = None
        if mkt_hit:
            cn_live_map = (self.market_snap.get("cn_live") or {}).get("prices_map") or {}
            cn_real = cn_live_map.get(mkt_hit.get("name_cn") or "") or cn_live_map.get((mkt_hit.get("name_en") or "").lower())
            raw_d = float(mkt_hit.get("divine") or 0)
            if realm == "cn" and cn_real:
                unit_d = float(cn_real.get("divine") or raw_d)
                unit_e = float(cn_real.get("exalted") or unit_d * cn_de)
                unit_c = float(cn_real.get("chaos") or unit_d * intl_dc)
                source_tag = "腾讯国服 · 实盘同步"
            elif realm == "cn":
                unit_d = raw_d * cn_mult
                unit_e = unit_d * cn_de
                unit_c = unit_d * intl_dc
                source_tag = f"腾讯国服 · 折算参考 (1D={int(cn_de)}E)"
            else:
                unit_d = raw_d
                unit_e = float(mkt_hit.get("exalted") or raw_d * intl_de)
                unit_c = float(mkt_hit.get("chaos") or raw_d * intl_dc)
                source_tag = "国际服 · 30分钟实时同步"

            stack = int(parsed.get("stack_size") or 1)
            market_quote = {
                "name_cn": mkt_hit.get("name_cn") or parsed.get("name"),
                "name_en": mkt_hit.get("name_en") or "",
                "category": mkt_hit.get("category") or "",
                "source_tag": source_tag,
                "unit_divine": round(unit_d, 4),
                "unit_chaos": round(unit_c, 2),
                "unit_exalted": round(unit_e, 2),
                "stack_size": stack,
                "total_divine": round(unit_d * stack, 3),
                "total_exalted": round(unit_e * stack, 1),
                "change_7d_pct": float(mkt_hit.get("change_7d_pct") or 0),
                "volume_div": float(mkt_hit.get("volume_div") or 0),
            }

        # 2) 为稀有装备准备多档词缀组合方案（先本地毫秒级打分）
        score_item_mods(parsed)
        brackets = build_tier_brackets(parsed) if (parsed.get("rarity") == "稀有" and bool(self.cfg.get("auto_multi_tier", True))) else []
        use_multi_tier = bool(fetch_live_trade and parsed.get("rarity") == "稀有" and len(brackets) >= 2)

        # 构造稀有装备（及魔法碑牌/珠宝）单档回退筛选条件
        t2_cat = str(parsed.get("trade2_category") or "").lower()
        auto_filter_eligible = (
            parsed.get("rarity") == "稀有"
            or (parsed.get("rarity") == "魔法" and t2_cat in ("map.tablet", "jewel"))
        )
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
            if realm == "global" and market_quote and parsed.get("rarity") == "通货":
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
            score_item_mods(parsed)

        craft_potential = analyze_craft_potential(parsed, market_quote=market_quote)
        map_hazards = analyze_map_hazards(parsed)

        return {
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

        results_by_key: dict[str, dict[str, Any]] = {}
        p1 = [b for b in br_list if b.get("priority", 1) == 1][:2]
        p2 = [b for b in br_list if b.get("priority", 1) >= 2][:1]

        # 顺次走令牌桶并发控制，避免同秒狂发触发 429
        for b in p1:
            tr = self.query_official_trade2(
                parsed,
                realm,
                custom_filters=b["filters"],
                dps_min=b["dps_min"],
            )
            results_by_key[b["key"]] = tr
            # 若遇缺国服 POESESSID 或 429 限流，直接停止后续补查
            if tr.get("needs_cookie") or "429" in str(tr.get("error") or ""):
                break

        # 若严格全核档位挂单 < 3 或 0 挂单，且未遇限流/缺 Cookie，自动补查第 3 档单核/胚子保底价！
        first_res = results_by_key.get(p1[0]["key"]) if p1 else {}
        need_floor = (
            bool(p2)
            and not any(r.get("needs_cookie") or "429" in str(r.get("error") or "") for r in results_by_key.values())
            and (int(first_res.get("total") or 0) < 3 or not (first_res.get("listings") or []))
        )
        if need_floor:
            bf = p2[0]
            results_by_key[bf["key"]] = self.query_official_trade2(
                parsed,
                realm,
                custom_filters=bf["filters"],
                dps_min=bf["dps_min"],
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
                    "queried": False,
                    "total": 0,
                    "summary": {},
                    "listings": [],
                    "portal_url": "",
                    "status_text": "点击按需查保底",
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

            rates = (self.market_snap.get("rates") or {})
            d2e = float(self.cfg.get("cn_de_rate") or rates.get("divine_to_exalted") or 180) if is_cn else float(rates.get("divine_to_exalted") or 150)
            d2c = float(rates.get("divine_to_chaos") or 60)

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
                listed_ex = 0.0
                if listed_amt > 0:
                    if "divine" in listed_cur:
                        listed_ex = listed_amt * d2e
                    elif "chaos" in listed_cur and d2c > 0:
                        listed_ex = listed_amt * (d2e / d2c)
                    elif "exalted" in listed_cur:
                        listed_ex = listed_amt
                    else:
                        listed_ex = listed_amt * 0.5
                listed_div = listed_ex / max(1.0, d2e)

                # 实时市价核对
                mkt_hit = self._find_market_item(item_name or base_type, base_type)
                mkt_unit_div = float(mkt_hit.get("divine") or 0) if mkt_hit else 0.0
                mkt_total_div = mkt_unit_div * stack if mkt_unit_div > 0 else 0.0

                # 最终采用估价：通货/暗金有市价优先市价，稀有装备采用标价
                est_div = mkt_total_div if mkt_total_div > 0 else listed_div
                est_ex = est_div * d2e
                val_source = "实时市价" if mkt_total_div > 0 else ("我的标价" if listed_div > 0 else "未定价")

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
                    "name_cn": (mkt_hit.get("name_cn") if mkt_hit else "") or disp_name,
                    "stack": stack,
                    "ilvl": ilvl,
                    "unit_divine": round(est_div / stack, 3),
                    "total_divine": round(est_div, 2),
                    "total_exalted": round(est_ex, 1),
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

    def price_check_filtered_mods(
        self,
        parsed: dict[str, Any],
        selected_filters: list[dict[str, Any]],
        dps_min: float | None = None,
    ) -> dict[str, Any]:
        """按用户在查价浮窗中勾选的词缀与自定义下限值，直查国际服/国服官方 Trade2 同款实盘挂单。"""
        realm, realm_notice = self._resolve_effective_realm(parsed or {})
        trade_res = self.query_official_trade2(
            parsed or {},
            realm,
            custom_filters=selected_filters or [],
            dps_min=dps_min,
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
