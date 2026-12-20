"""PoE2 真实权重做装模拟器引擎 v3.0（100% 驱动自本地 18,137 词缀 / 1,764 底材 / 55 工艺预兆 / 4,264 符文增幅器 / 337 瓦尔附魔）。

完整覆盖《流放之路 2》做装体系：
- 魔法上限 1前1后；稀有上限 3前3后；互斥词缀族（mod_family）校验
- 升阶全系：蜕变/高级/完美、增幅/高级/完美、点金、富豪/高级/完美、机会石（真实传奇池）
- 改造全系：崇高/高级/完美、混沌/高级/完美（PoE2 移1增1）、剥离石、破裂宝珠（永久锁定 1 条词缀）
- 基底与终极：品质 +20%、工匠石打孔（最多 2 孔，瓦尔可出第 3 孔）、符文/灵魂核心镶嵌、神圣石重 Roll、瓦尔宝珠
- 10 种亵渎骨头（锁骨/颚骨/肋骨 × 啃噬/遗存/远古 + 遗存头骨）
- 全部 27 种工艺预兆（炼金/加冕/机会/崇高/剥离/消抹/消减/结晶/深渊死灵/腐烂/黑血/领主/至高/光明）
- 普通精华 + 完美精华（Perfect 精华 / Alloy，支持左旋/右旋结晶预兆）
- AI 引导式分步做装蓝图（成品反推 / 半成品改造 / 白底规划）
"""
from __future__ import annotations

import copy
import json
import random
import re
from typing import Any

from engine.agent import ModDatabase

_RANGE_RE = re.compile(r"\((\d+(?:\.\d+)?)\s*[—–\-]\s*(\d+(?:\.\d+)?)\)")
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", re.IGNORECASE)

# 全部通货与亵渎骨头（含精确本地图标路径）
CRAFT_CURRENCIES: list[dict[str, Any]] = [
    # --- 升阶 ---
    {"id": "transmute", "name": "蜕变石", "group": "升阶", "icon": "Currency_CurrencyUpgradeToMagic.webp", "desc": "普通 → 魔法（+1 词缀）", "min_mod_lvl": 0},
    {"id": "transmute_greater", "name": "高级蜕变石", "group": "升阶", "icon": "Currency_CurrencyUpgradeToMagic.webp", "desc": "普通 → 魔法（词缀等级 ≥ 44，0.5.0+）", "min_mod_lvl": 44},
    {"id": "transmute_perfect", "name": "完美蜕变石", "group": "升阶", "icon": "Currency_CurrencyUpgradeToMagic.webp", "desc": "普通 → 魔法（词缀等级 ≥ 70）", "min_mod_lvl": 70},
    {"id": "augment", "name": "增幅石", "group": "升阶", "icon": "Currency_CurrencyAddModToMagic.webp", "desc": "魔法 +1 词缀（上限 1前1后）", "min_mod_lvl": 0},
    {"id": "augment_greater", "name": "高级增幅石", "group": "升阶", "icon": "Currency_CurrencyAddModToMagic.webp", "desc": "魔法 +1 词缀（等级 ≥ 44，0.5.0+）", "min_mod_lvl": 44},
    {"id": "augment_perfect", "name": "完美增幅石", "group": "升阶", "icon": "Currency_CurrencyAddModToMagic.webp", "desc": "魔法 +1 词缀（等级 ≥ 70）", "min_mod_lvl": 70},
    {"id": "alchemy", "name": "点金石", "group": "升阶", "icon": "Currency_CurrencyUpgradeToRare.webp", "desc": "普通或魔法 → 重随为 4 词缀稀有（0.3.1+ 支持魔法，无等级保底）", "min_mod_lvl": 0},
    {"id": "regal", "name": "富豪石", "group": "升阶", "icon": "Currency_CurrencyUpgradeMagicToRare.webp", "desc": "魔法 → 稀有（+1 词缀）", "min_mod_lvl": 0},
    {"id": "regal_greater", "name": "高级富豪石", "group": "升阶", "icon": "Currency_CurrencyUpgradeMagicToRare.webp", "desc": "魔法 → 稀有（等级 ≥ 35）", "min_mod_lvl": 35},
    {"id": "regal_perfect", "name": "完美富豪石", "group": "升阶", "icon": "Currency_CurrencyUpgradeMagicToRare.webp", "desc": "魔法 → 稀有（等级 ≥ 50）", "min_mod_lvl": 50},
    {"id": "chance", "name": "机会石", "group": "升阶", "icon": "Currency_CurrencyUpgradeToUnique.webp", "desc": "普通底材 → 概率升级为同基底传奇，否则摧毁（配合机遇/远古预兆）", "min_mod_lvl": 0},
    # --- 强化 / 改造 ---
    {"id": "exalt", "name": "崇高石", "group": "强化/改造", "icon": "Currency_CurrencyAddModToRare.webp", "desc": "稀有 +1 词缀（上限 3前3后）", "min_mod_lvl": 0},
    {"id": "exalt_greater", "name": "高级崇高石", "group": "强化/改造", "icon": "Currency_CurrencyAddModToRare.webp", "desc": "稀有 +1 词缀（等级 ≥ 35）", "min_mod_lvl": 35},
    {"id": "exalt_perfect", "name": "完美崇高石", "group": "强化/改造", "icon": "Currency_CurrencyAddModToRare.webp", "desc": "稀有 +1 词缀（等级 ≥ 50）", "min_mod_lvl": 50},
    {"id": "chaos", "name": "混沌石", "group": "强化/改造", "icon": "Currency_CurrencyRerollRare.webp", "desc": "移 1 增 1（不会移除破裂词缀）", "min_mod_lvl": 0},
    {"id": "chaos_greater", "name": "高级混沌石", "group": "强化/改造", "icon": "Currency_CurrencyRerollRare.webp", "desc": "移 1 增 1（新词缀等级 ≥ 35）", "min_mod_lvl": 35},
    {"id": "chaos_perfect", "name": "完美混沌石", "group": "强化/改造", "icon": "Currency_CurrencyRerollRare.webp", "desc": "移 1 增 1（新词缀等级 ≥ 50）", "min_mod_lvl": 50},
    {"id": "annul", "name": "剥离石", "group": "强化/改造", "icon": "Currency_AnnullOrb.webp", "desc": "随机移除 1 条非破裂词缀（支持左/右旋、强效、光明预兆）", "min_mod_lvl": 0},
    {"id": "fracture", "name": "破裂宝珠", "group": "强化/改造", "icon": "Currency_CurrencyUpgradeToUnique.webp", "desc": "需 ≥4 词缀稀有装备：永久破裂锁定随机 1 条词缀，免疫混沌与剥离", "min_mod_lvl": 0},
    # --- 基底 / 数值 / 终极 ---
    {"id": "quality", "name": "品质强化 +20%", "group": "基底/终极", "icon": "Currency_CurrencyUpgradeToMagic.webp", "desc": "磨刀石/护甲片/蚀刻器：直接拉满底材品质至 +20%", "min_mod_lvl": 0},
    {"id": "socket", "name": "工匠石 +1孔", "group": "基底/终极", "icon": "Currency_CurrencyAddModToMagic.webp", "desc": "为装备打 1 个符文/灵魂核心插槽（常规上限 2 孔）", "min_mod_lvl": 0},
    {"id": "divine", "name": "神圣石", "group": "基底/终极", "icon": "Currency_CurrencyRerollRare.webp", "desc": "重 Roll 所有显性词缀区间数值", "min_mod_lvl": 0},
    {"id": "astrid_dual_craft", "name": "阿斯特丽德的创造(双工艺)", "group": "基底/终极", "icon": "Currency_CurrencyAddModToMagic.webp", "desc": "元做装绑定符文（Astrid's Creativity，未腐化/圣化前镶嵌进空孔）：解锁 +1 工艺词缀上限（共 2 条工艺槽，支持双精华或精华+合金双工艺制作）", "min_mod_lvl": 0},
    {"id": "forgemark", "name": "1.0 熔炉印记 / 血瓶", "group": "基底/终极", "icon": "Currency_CurrencyUpgradeToUnique.webp", "desc": "1.0 征服者重铸台印记（Sanguar Resin 升阶印记 / 高阶·完美熔炉印记 / 领主血瓶）：将指定词缀升阶或定向转为破裂词缀，并重置已亵渎标记允许二次深渊亵渎", "min_mod_lvl": 0},
    {"id": "vaal", "name": "瓦尔宝珠", "group": "基底/终极", "icon": "Currency_Omens_OmenOnAbyssVeilAllAndCorrupt.webp", "desc": "腐化锁定（概率出瓦尔附魔 / +1 额外孔 / 词缀变异）", "min_mod_lvl": 0},
    # --- 亵渎骨头（全部 11 种，真实官方门槛：啃噬≤64 / 遗存无下限 / 远古≥40 / 异变锁骨专属异界池） ---
    {"id": "bone_jaw_gnawed", "name": "啃噬颚骨", "group": "亵渎", "bone_scope": "weapon", "icon": "Currency_Abyss_GnawedJawbone.webp", "desc": "物等 ≤64 稀有武器/箭袋：附加 1 条渎灵词缀", "min_mod_lvl": 0, "max_item_lvl": 64},
    {"id": "bone_jaw_preserved", "name": "遗存颚骨", "group": "亵渎", "bone_scope": "weapon", "icon": "Currency_Abyss_PreservedJawbone.webp", "desc": "任意物等稀有武器/箭袋：附加 1 条渎灵词缀（无下限）", "min_mod_lvl": 0},
    {"id": "bone_jaw_ancient", "name": "远古颚骨", "group": "亵渎", "bone_scope": "weapon", "icon": "Currency_Abyss_AncientJawbone.webp", "desc": "稀有武器/箭袋：附加高阶渎灵词缀（词缀等级 ≥ 40）", "min_mod_lvl": 40},
    {"id": "bone_rib_gnawed", "name": "啃噬肋骨", "group": "亵渎", "bone_scope": "armour", "icon": "Currency_Abyss_GnawedRibs.webp", "desc": "物等 ≤64 稀有护甲：附加 1 条渎灵词缀", "min_mod_lvl": 0, "max_item_lvl": 64},
    {"id": "bone_rib_preserved", "name": "遗存肋骨", "group": "亵渎", "bone_scope": "armour", "icon": "Currency_Abyss_PreservedRibs.webp", "desc": "任意物等稀有护甲：附加 1 条渎灵词缀（无下限）", "min_mod_lvl": 0},
    {"id": "bone_rib_ancient", "name": "远古肋骨", "group": "亵渎", "bone_scope": "armour", "icon": "Currency_Abyss_AncientRibs.webp", "desc": "稀有护甲：附加高阶渎灵词缀（词缀等级 ≥ 40）", "min_mod_lvl": 40},
    {"id": "bone_collar_gnawed", "name": "啃噬锁骨", "group": "亵渎", "bone_scope": "jewellery", "icon": "Currency_Abyss_GnawedClavicle.webp", "desc": "物等 ≤64 稀有饰品/腰带：附加 1 条渎灵词缀", "min_mod_lvl": 0, "max_item_lvl": 64},
    {"id": "bone_collar_preserved", "name": "遗存锁骨", "group": "亵渎", "bone_scope": "jewellery", "icon": "Currency_Abyss_PreservedCalvicle.webp", "desc": "任意物等稀有饰品/腰带：附加 1 条渎灵词缀（无下限）", "min_mod_lvl": 0},
    {"id": "bone_collar_ancient", "name": "远古锁骨", "group": "亵渎", "bone_scope": "jewellery", "icon": "Currency_Abyss_AncientClavicle.webp", "desc": "稀有饰品/腰带：附加高阶渎灵词缀（词缀等级 ≥ 40）", "min_mod_lvl": 40},
    {"id": "bone_collar_altered", "name": "异变锁骨", "group": "亵渎", "bone_scope": "jewellery", "icon": "Currency_Abyss_AncientClavicle.webp", "desc": "稀有饰品/腰带：抽取 36 条专属「异界的」词缀池（裂隙/星界词条）", "min_mod_lvl": 0, "otherworldly_only": True},
    {"id": "bone_cranium_preserved", "name": "遗存头骨", "group": "亵渎", "bone_scope": "jewel", "icon": "Currency_Abyss_PreservedCranium.webp", "desc": "稀有珠宝：附加 1 条渎灵词缀", "min_mod_lvl": 0},
]

# 全部 29 种工艺预兆（含 0.3/0.4+ 催化崇高预兆 & 圣化预兆，标明 0.4 已移除的同质化预兆）
CRAFT_OMENS: list[dict[str, Any]] = [
    # 炼金 / 富豪 / 机会
    {"id": "sinistral_alch", "name": "左旋炼金预兆", "group": "升阶预兆", "applies_to": "alchemy", "icon": "Currency_Omens_VoodooOmens1Green.webp", "desc": "下一次点金石优先填满「前缀」（3前1后）"},
    {"id": "dextral_alch", "name": "右旋炼金预兆", "group": "升阶预兆", "applies_to": "alchemy", "icon": "Currency_Omens_VoodooOmens2Green.webp", "desc": "下一次点金石优先填满「后缀」（1前3后）"},
    {"id": "sinistral_regal", "name": "左旋加冕预兆", "group": "升阶预兆", "applies_to": "regal", "icon": "Currency_Omens_VoodooOmens1Red.webp", "desc": "下一次富豪石必定添加「前缀」"},
    {"id": "dextral_regal", "name": "右旋加冕预兆", "group": "升阶预兆", "applies_to": "regal", "icon": "Currency_Omens_VoodooOmens2Red.webp", "desc": "下一次富豪石必定添加「后缀」"},
    {"id": "homogen_regal", "name": "同质化加冕预兆", "group": "升阶预兆", "applies_to": "regal", "icon": "Currency_Omens_OmenOnRegalAddExistingModType.webp", "desc": "[0.4.0已移除·仅遗产区] 下一次富豪石仅从已有词缀的标签池中抽取"},
    {"id": "ancient_chance", "name": "远古预兆", "group": "升阶预兆", "applies_to": "chance", "icon": "Currency_Omens_OmenOnChanceAncientOrb.webp", "desc": "下一次机会石提升传奇命中率，并可跨越同类型底材出传奇"},
    {"id": "chance_safe", "name": "机遇预兆", "group": "升阶预兆", "applies_to": "chance", "icon": "Currency_Omens_OmenOnChanceNotDestroy.webp", "desc": "下一次机会石失败时不会摧毁底材"},
    # 崇高
    {"id": "sinistral_exalt", "name": "左旋崇高预兆", "group": "崇高预兆", "applies_to": "exalt", "icon": "Currency_Omens_VoodooOmens2Yellow.webp", "desc": "下一次崇高石必定添加「前缀」"},
    {"id": "dextral_exalt", "name": "右旋崇高预兆", "group": "崇高预兆", "applies_to": "exalt", "icon": "Currency_Omens_VoodooOmens3Yellow.webp", "desc": "下一次崇高石必定添加「后缀」"},
    {"id": "greater_exalt", "name": "强效崇高预兆", "group": "崇高预兆", "applies_to": "exalt", "icon": "Currency_Omens_VoodooOmens1Yellow.webp", "desc": "下一次崇高石一次性添加 2 条词缀"},
    {"id": "catalysing_exalt", "name": "催化崇高预兆", "group": "崇高预兆", "applies_to": "exalt", "icon": "Currency_Omens_OmenOnExaltAddExistingModType.webp", "desc": "饰品/裂隙戒指：消耗全部催化剂品质，大幅提升同标签词缀的崇高权重（0.4+核心）"},
    {"id": "homogen_exalt", "name": "同质化崇高预兆", "group": "崇高预兆", "applies_to": "exalt", "icon": "Currency_Omens_OmenOnExaltAddExistingModType.webp", "desc": "[0.4.0已移除·仅遗产区] 下一次崇高石仅从已有词缀的标签池中抽取"},
    # 剥离 / 混沌 / 精华与合金结晶 / 圣化
    {"id": "sinistral_annul", "name": "左旋剥离预兆", "group": "洗词预兆", "applies_to": "annul", "icon": "Currency_Omens_VoodooOmens2Purple.webp", "desc": "下一次剥离石必定移除「前缀」"},
    {"id": "dextral_annul", "name": "右旋剥离预兆", "group": "洗词预兆", "applies_to": "annul", "icon": "Currency_Omens_VoodooOmens3Purple.webp", "desc": "下一次剥离石必定移除「后缀」"},
    {"id": "greater_annul", "name": "强效剥离预兆", "group": "洗词预兆", "applies_to": "annul", "icon": "Currency_Omens_VoodooOmens1Purple.webp", "desc": "下一次剥离石一次性移除 2 条非破裂词缀"},
    {"id": "abyss_light", "name": "光明预兆", "group": "洗词预兆", "applies_to": "annul", "icon": "Currency_Omens_OmenOnAnnulRemoveAbyssMod.webp", "desc": "下一次剥离石必定移除 1 条「亵渎词缀」"},
    {"id": "sinistral_chaos", "name": "左旋消抹预兆", "group": "洗词预兆", "applies_to": "chaos", "icon": "Currency_Omens_VoodooOmens2Dark.webp", "desc": "下一次混沌石必定移除「前缀」"},
    {"id": "dextral_chaos", "name": "右旋消抹预兆", "group": "洗词预兆", "applies_to": "chaos", "icon": "Currency_Omens_VoodooOmens3Dark.webp", "desc": "下一次混沌石必定移除「后缀」"},
    {"id": "whittling", "name": "消减预兆", "group": "洗词预兆", "applies_to": "chaos", "icon": "Currency_Omens_VoodooOmens1Dark.webp", "desc": "下一次混沌石移除内部词缀等级（mod level）最低的非破裂词缀（小心低物等T1！）"},
    {"id": "sinistral_crystallise", "name": "左旋结晶预兆", "group": "洗词预兆", "applies_to": "essence", "icon": "Currency_Omens_OmenOnPerfectEssencePrefix.webp", "desc": "下一次完美精华/合金必定移除 1 条「前缀」来腾出槽位"},
    {"id": "dextral_crystallise", "name": "右旋结晶预兆", "group": "洗词预兆", "applies_to": "essence", "icon": "Currency_Omens_OmenOnPerfectEssenceSuffix.webp", "desc": "下一次完美精华/合金必定移除 1 条「后缀」来腾出槽位"},
    {"id": "sanctification", "name": "圣化预兆", "group": "洗词预兆", "applies_to": "divine", "icon": "Currency_Omens_VoodooOmens1Red.webp", "desc": "下一次对稀有装使用神圣石时将其圣化：数值突破至 80%–120% 并永久锁定"},
    # 深渊 / 亵渎
    {"id": "sinistral_necro", "name": "左旋死灵预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssAddPrefixes.webp", "desc": "下一次亵渎骨头必定生成「前缀」亵渎词缀"},
    {"id": "dextral_necro", "name": "右旋死灵预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssAddSuffixes.webp", "desc": "下一次亵渎骨头必定生成「后缀」亵渎词缀"},
    {"id": "abyss_echo", "name": "深渊回响预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssRerollOptions.webp", "desc": "下一次亵渎连抽 2 次并自动保留更高阶词缀"},
    {"id": "abyss_rot", "name": "腐烂预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssVeilAllAndCorrupt.webp", "desc": "下一次亵渎将所有非破裂词缀转化为亵渎词缀并立即腐化"},
    {"id": "abyss_blackblood", "name": "黑血预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssGuarenteedLichTypeMod3.webp", "desc": "下一次亵渎必定附加「黑血/阿曼纳姆」高阶深渊词缀"},
    {"id": "abyss_lord", "name": "领主预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssGuarenteedLichTypeMod2.webp", "desc": "下一次亵渎必定附加「领主/库尔加尔」高阶深渊词缀"},
    {"id": "abyss_sovereign", "name": "至高预兆", "group": "亵渎预兆", "applies_to": "desecrate", "icon": "Currency_Omens_OmenOnAbyssGuarenteedLichTypeMod1.webp", "desc": "下一次亵渎必定附加「至高/乌拉曼」高阶深渊词缀"},
]

_CURR_BY_ID = {c["id"]: c for c in CRAFT_CURRENCIES}
_OMEN_BY_ID = {o["id"]: o for o in CRAFT_OMENS}


def _category_bone_scope(category: str) -> str:
    c = (category or "").lower()
    if any(k in c for k in ("项链", "戒指", "腰带", "护符")):
        return "jewellery"
    if any(k in c for k in ("珠宝", "翠玉", "红玉", "蓝玉", "钻")):
        return "jewel"
    if any(k in c for k in ("护甲", "胸甲", "头盔", "手套", "鞋子", "盾", "法器", "轻盾")):
        return "armour"
    return "weapon"


def _roll_mod_text(template_text: str) -> str:
    """将 `(10—25)` 之类的词缀模板随机成具体整数/小数数值。"""
    def _repl(m: re.Match) -> str:
        a_s, b_s = m.group(1), m.group(2)
        if "." in a_s or "." in b_s:
            a, b = float(a_s), float(b_s)
            lo, hi = (a, b) if a <= b else (b, a)
            return f"{random.uniform(lo, hi):.1f}"
        a, b = int(a_s), int(b_s)
        lo, hi = (a, b) if a <= b else (b, a)
        return str(random.randint(lo, hi))

    return _RANGE_RE.sub(_repl, template_text or "")


def _mod_to_entry(m: dict, *, desecrated: bool = False, crafted: bool = False) -> dict:
    src = m.get("source") or "基础"
    is_crafted = crafted or ("精华" in src) or ("Alloy" in src) or ("Essence" in src)
    return {
        "affix_type": m.get("affix_type", ""),
        "name": m.get("name") or "",
        "level": int(m.get("level") or 1),
        "tier": int(m.get("tier") or 0),
        "tier_total": int(m.get("tier_total") or 0),
        "weight": int(m.get("weight") or 0),
        "source": src,
        "mod_family": list(m.get("mod_family") or []),
        "tags": list(m.get("tags") or []),
        "template_text": m.get("text") or "",
        "rolled_text": _roll_mod_text(m.get("text") or ""),
        "fractured": False,
        "desecrated": desecrated or ("渎灵" in src) or ("异界" in src),
        "crafted": is_crafted,
    }


def _occupied_families(item: dict) -> set[str]:
    fams: set[str] = set()
    for mod in (item.get("prefixes") or []) + (item.get("suffixes") or []):
        for f in (mod.get("mod_family") or []):
            if f:
                fams.add(str(f))
    return fams


def _existing_tags(item: dict) -> set[str]:
    tags: set[str] = set()
    for mod in (item.get("prefixes") or []) + (item.get("suffixes") or []):
        for t in (mod.get("tags") or []):
            if t:
                tags.add(str(t))
    return tags


def _slot_limits(rarity: str) -> tuple[int, int]:
    if rarity == "normal":
        return 0, 0
    if rarity == "magic":
        return 1, 1
    return 3, 3


def _removable_candidates(item: dict, bucket_filter: str | None = None, *, only_desecrated: bool = False) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    buckets = [bucket_filter] if bucket_filter in ("prefixes", "suffixes") else ["prefixes", "suffixes"]
    for b in buckets:
        for i, m in enumerate(item.get(b) or []):
            if m.get("fractured"):
                continue
            if only_desecrated and not (m.get("desecrated") or "渎灵" in (m.get("source") or "")):
                continue
            out.append((b, i))
    return out


def query_available_pool(
    db: ModDatabase,
    item: dict,
    *,
    affix_filter: str | None = None,
    sources: set[str] | None = None,
    min_mod_lvl: int = 0,
    homogenize_tags: set[str] | None = None,
) -> list[dict]:
    """根据当前装备底材分类、物等、已占槽位、已占家族及预兆筛选出真实合法权重池。"""
    cat = item.get("category") or ""
    ilvl = int(item.get("item_level") or 82)
    rarity = item.get("rarity") or "rare"
    max_pre, max_suf = _slot_limits(rarity)
    cur_pre = len(item.get("prefixes") or [])
    cur_suf = len(item.get("suffixes") or [])
    occ_fams = _occupied_families(item)
    valid_sources = sources or {"基础"}

    allow_pre = cur_pre < max_pre and affix_filter in (None, "", "前缀")
    allow_suf = cur_suf < max_suf and affix_filter in (None, "", "后缀")
    if not allow_pre and not allow_suf:
        return []

    def _collect(min_lvl_floor: int, use_tags: set[str] | None) -> list[dict]:
        out = []
        for m in db.mods:
            if m.get("category") != cat:
                continue
            if m.get("source") not in valid_sources:
                continue
            af = m.get("affix_type")
            if af == "前缀" and not allow_pre:
                continue
            if af == "后缀" and not allow_suf:
                continue
            if af not in ("前缀", "后缀"):
                continue
            lvl = m.get("level")
            if isinstance(lvl, int):
                if lvl > ilvl:
                    continue
                if min_lvl_floor > 0 and lvl < min_lvl_floor:
                    continue
            w = m.get("weight")
            # 渎灵词缀部分权重为 0（等权池），基础词缀要求 > 0
            if valid_sources == {"基础"} and (not isinstance(w, (int, float)) or w <= 0):
                continue
            fams = m.get("mod_family") or []
            if occ_fams and any(str(f) in occ_fams for f in fams):
                continue
            if use_tags:
                m_tags = {str(t) for t in (m.get("tags") or [])}
                if not (m_tags & use_tags):
                    continue
            out.append(m)
        return out

    pool = _collect(min_mod_lvl, homogenize_tags if homogenize_tags else None)
    if not pool and min_mod_lvl > 0:
        pool = _collect(0, homogenize_tags if homogenize_tags else None)
    if not pool and homogenize_tags:
        pool = _collect(min_mod_lvl, None) or _collect(0, None)
    return pool


def _weighted_pick(pool: list[dict]) -> dict | None:
    if not pool:
        return None
    weights = [float(m.get("weight") or 0) for m in pool]
    total = sum(weights)
    if total <= 0:
        # 渎灵等无显式权重池采用等权抽取
        return random.choice(pool)
    r = random.uniform(0, total)
    acc = 0.0
    for m, w in zip(pool, weights):
        acc += w
        if r <= acc:
            return m
    return pool[-1]


def _append_mod(item: dict, mod_raw: dict, *, desecrated: bool = False, crafted: bool = False) -> dict:
    entry = _mod_to_entry(mod_raw, desecrated=desecrated, crafted=crafted)
    if entry["affix_type"] == "前缀":
        item.setdefault("prefixes", []).append(entry)
    else:
        item.setdefault("suffixes", []).append(entry)
    return entry


def get_essences_for_category(db: ModDatabase, category: str) -> list[dict]:
    """列出某个装备部位可用的所有真实精华与完美精华词缀。"""
    out = []
    for m in db.mods:
        if m.get("category") != category:
            continue
        src = m.get("source") or ""
        if "精华" not in src and "Essence" not in src:
            continue
        if m.get("affix_type") not in ("前缀", "后缀"):
            continue
        is_perfect = (
            ("Perfect" in src)
            or ("完美" in src)
            or ("合金" in src)
            or ("Alloy" in src)
            or ("完美" in (m.get("name") or ""))
            or ("合金" in (m.get("name") or ""))
        )
        out.append({
            "name": m.get("name") or m.get("text", "")[:16],
            "source": src or "精华",
            "is_perfect": is_perfect,
            "affix_type": m.get("affix_type"),
            "level": int(m.get("level") or 1),
            "text": m.get("text") or "",
            "mod_family": list(m.get("mod_family") or []),
            "tags": list(m.get("tags") or []),
            "code": m.get("code") or f"{m.get('name')}:{m.get('text')}",
        })
    out.sort(key=lambda x: (-int(x["is_perfect"]), -x["level"], x["affix_type"], x["name"]))
    return out


def get_runes_for_category(db: ModDatabase, category: str) -> list[dict]:
    """列出某个装备部位可用的所有真实符文/灵魂核心（增幅器）效果。"""
    seen: set[tuple[str, str]] = set()
    out = []
    for m in db.mods:
        if m.get("category") != category:
            continue
        if m.get("source") != "增幅器":
            continue
        name = (m.get("name") or "符文").strip()
        text = (m.get("text") or "").strip()
        if not text:
            continue
        key = (name, text)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "name": name,
            "text": text,
            "level": int(m.get("level") or 1),
            "mod_family": list(m.get("mod_family") or []),
            "code": f"{name}::{text}",
        })
    out.sort(key=lambda x: (-x["level"], x["name"], x["text"]))
    return out


def compute_next_step_odds(
    db: ModDatabase,
    item: dict,
    *,
    affix_filter: str | None = None,
    target_keywords: list[str] | None = None,
    min_mod_lvl: int = 0,
    active_omens: list[str] | None = None,
) -> dict:
    """计算当前装备在下一发做装时的真实词缀权重池与目标关键词命中概率。"""
    omen_set = set(active_omens or [])
    af = affix_filter
    if not af:
        if omen_set & {"sinistral_exalt", "sinistral_regal", "sinistral_alch", "sinistral_necro"}:
            af = "前缀"
        elif omen_set & {"dextral_exalt", "dextral_regal", "dextral_alch", "dextral_necro"}:
            af = "后缀"
    hom_tags = _existing_tags(item) if (omen_set & {"homogen_exalt", "homogen_regal"}) else None

    sim_item = copy.deepcopy(item)
    if sim_item.get("rarity") in ("normal", "unique"):
        sim_item["rarity"] = "rare"
    pool = query_available_pool(
        db,
        sim_item,
        affix_filter=af,
        sources={"基础"},
        min_mod_lvl=min_mod_lvl,
        homogenize_tags=hom_tags,
    )
    total_w = sum(int(m.get("weight") or 0) for m in pool)
    kws = [k.strip().lower() for k in (target_keywords or []) if k and k.strip()]

    grouped: dict[tuple[str, str], dict] = {}
    matched_w = 0
    for m in pool:
        w = int(m.get("weight") or 0)
        blob = f"{m.get('text','')} {m.get('name','')} {' '.join(m.get('tags') or [])}".lower()
        is_hit = bool(kws) and all(k in blob for k in kws)
        if is_hit:
            matched_w += w
        fam_label = ",".join(m.get("mod_family") or []) or m.get("text", "")
        key = (m.get("affix_type", ""), fam_label)
        g = grouped.get(key)
        if not g:
            grouped[key] = {
                "affix_type": m.get("affix_type", ""),
                "family": fam_label,
                "best_text": m.get("text", ""),
                "best_level": int(m.get("level") or 1),
                "tiers": 1,
                "total_weight": w,
                "tags": list(m.get("tags") or []),
                "matched": is_hit,
            }
        else:
            g["tiers"] += 1
            g["total_weight"] += w
            g["matched"] = g["matched"] or is_hit
            if int(m.get("level") or 1) >= g["best_level"]:
                g["best_level"] = int(m.get("level") or 1)
                g["best_text"] = m.get("text", "")

    groups_list = sorted(grouped.values(), key=lambda x: (-int(x["matched"]), -x["total_weight"]))
    for g in groups_list:
        g["probability_pct"] = round(g["total_weight"] / total_w * 100, 2) if total_w > 0 else 0.0

    hit_pct = round(matched_w / total_w * 100, 3) if (total_w > 0 and kws) else None
    return {
        "pool_mod_count": len(pool),
        "total_weight": total_w,
        "target_hit_pct": hit_pct,
        "expected_tries": round(100.0 / hit_pct, 1) if (hit_pct and hit_pct > 0) else None,
        "groups": groups_list[:80],
    }


def apply_craft_action(
    db: ModDatabase,
    item: dict,
    action: str,
    *,
    active_omens: list[str] | None = None,
    essence_code: str = "",
    rune_code: str = "",
) -> dict:
    """对模拟装备执行一次真实 PoE2 做装操作，返回 {ok, item, log, consumed_omens, error}。"""
    st = copy.deepcopy(item)
    st.setdefault("prefixes", [])
    st.setdefault("suffixes", [])
    st.setdefault("implicits", [])
    st.setdefault("vaal_enchant", "")
    st.setdefault("corrupted", False)
    st.setdefault("destroyed", False)
    st.setdefault("quality", 0)
    st.setdefault("sockets", 0)
    st.setdefault("runes", [])
    st.setdefault("unique_mods", [])
    st.setdefault("spent", {})

    if action == "reset":
        st["rarity"] = "normal"
        st["item_name"] = ""
        st["prefixes"] = []
        st["suffixes"] = []
        st["unique_mods"] = []
        st["vaal_enchant"] = ""
        st["corrupted"] = False
        st["destroyed"] = False
        st["quality"] = 0
        st["sockets"] = 0
        st["runes"] = []
        return {"ok": True, "item": st, "log": "已重置为纯净普通白装底材", "consumed_omens": []}

    if st.get("destroyed"):
        return {"ok": False, "item": st, "error": "该底材已被机会石摧毁，请点击「重置白装」或「撤销」"}

    if st.get("sanctified") and action not in ("rune", "clear_runes"):
        return {"ok": False, "item": st, "error": "该装备已圣化（Sanctified）永久锁定，无法继续使用通货（可点击「重置白装」「撤销」）"}

    if st.get("corrupted") and action not in ("rune", "clear_runes"):
        return {"ok": False, "item": st, "error": "该装备已腐化锁定，无法使用通货（PoE2 支持腐化后继续镶嵌/覆盖普通符文，或点击「重置白装」「撤销」）"}

    omen_set = set(active_omens or [])
    consumed: list[str] = []

    def _spend(name: str):
        st["spent"][name] = int(st["spent"].get(name, 0)) + 1

    def _use_omen(oid: str):
        if oid in _OMEN_BY_ID:
            consumed.append(oid)
            _spend(_OMEN_BY_ID[oid]["name"])

    # --- 符文 / 灵魂核心镶嵌 ---
    if action == "rune":
        if int(st.get("sockets") or 0) <= 0:
            return {"ok": False, "item": st, "error": "装备尚未打孔，请先使用【工匠石 +1孔】"}
        runes_list = get_runes_for_category(db, st.get("category") or "")
        target_code = rune_code or essence_code
        chosen = next(
            (r for r in runes_list if r["code"] == target_code or r["name"] == target_code or r["text"] == target_code),
            None,
        )
        if not chosen:
            return {"ok": False, "item": st, "error": "未选择该部位有效的符文或灵魂核心"}
        is_bound_rune = any(
            k in (chosen.get("name") or "")
            for k in ("阿斯特丽德", "Astrid", "瑟尔", "Serle", "奥杜尔的遗产", "Aldur", "渡鸦之触", "Raven-Touched")
        )
        if is_bound_rune and (st.get("corrupted") or st.get("sanctified")):
            return {"ok": False, "item": st, "error": f"0.5.4+ 绑定符文【{chosen['name']}】禁止插入已腐化或已圣化的装备！"}
        if len(st["runes"]) >= int(st["sockets"]):
            # PoE2 0.2+ 允许新符文覆盖最早一颗符文
            replaced = st["runes"].pop(0)
            st["runes"].append({"name": chosen["name"], "text": chosen["text"]})
            _spend(chosen["name"])
            return {
                "ok": True,
                "item": st,
                "log": f"镶嵌【{chosen['name']}】覆盖了原有符文（{replaced['name']}）：{chosen['text']}",
                "consumed_omens": [],
            }
        st["runes"].append({"name": chosen["name"], "text": chosen["text"]})
        _spend(chosen["name"])
        return {
            "ok": True,
            "item": st,
            "log": f"镶嵌【{chosen['name']}】（{len(st['runes'])}/{st['sockets']} 孔）：{chosen['text']}",
            "consumed_omens": [],
        }

    if action == "clear_runes":
        st["runes"] = []
        return {"ok": True, "item": st, "log": "已清空插槽内的所有符文/灵魂核心", "consumed_omens": []}

    # --- 精华 / 完美精华 / 13 种合金（0.3.0 精华仅蓝→黄；0.5.0 精华与合金共享「单工艺词缀」硬上限） ---
    if action == "essence":
        ess_list = get_essences_for_category(db, st.get("category") or "")
        ess = next((e for e in ess_list if e["code"] == essence_code or e["name"] == essence_code), None)
        if not ess:
            return {"ok": False, "item": st, "error": "未选择有效的精华或合金"}
        occ = _occupied_families(st)
        if any(str(f) in occ for f in ess["mod_family"]):
            return {"ok": False, "item": st, "error": f"已存在互斥词缀族，无法再次附加「{ess['name']}」"}

        # 0.5.0–1.0.0 工艺词缀上限校验（默认 1 条；镶嵌阿斯特丽德的创造后解锁双工艺上限 2 条）
        crafted_count = sum(
            1
            for m in (st["prefixes"] + st["suffixes"])
            if m.get("crafted")
            or "精华" in (m.get("source") or "")
            or "Alloy" in (m.get("source") or "")
            or "合金" in (m.get("source") or "")
        )
        has_astrid = any("Astrid" in (r.get("name") or "") or "阿斯特丽德" in (r.get("name") or "") for r in (st.get("runes") or []))
        max_crafted = 2 if has_astrid else 1
        if crafted_count >= max_crafted:
            if not has_astrid:
                return {
                    "ok": False,
                    "item": st,
                    "error": "PoE2 0.5.0+ 默认每件装备同时仅限 1 条工艺词缀（精华与 13 种合金共享槽位，渎灵独立计算）；请先空孔镶嵌「阿斯特丽德的创造 (Astrid's Creativity)」解锁双工艺上限（2 槽），或先剥离/洗掉原工艺词缀",
                }
            return {
                "ok": False,
                "item": st,
                "error": "当前装备已达「阿斯特丽德的创造」双工艺词缀上限（2/2 条），请先洗掉 1 条工艺词缀后再替换",
            }

        # 完美精华 / 13 种合金：仅可用于稀有装备，先移除 1 条非破裂词缀（支持左旋/右旋结晶预兆）再附加确定性词缀
        if ess.get("is_perfect"):
            if st["rarity"] != "rare":
                return {"ok": False, "item": st, "error": f"【{ess['name']}】属于完美精华/合金，仅可用于「稀有（金色）」装备"}
            removed_log = ""
            if "sinistral_crystallise" in omen_set:
                cands = _removable_candidates(st, "prefixes")
                if not cands:
                    return {"ok": False, "item": st, "error": "没有可被左旋结晶预兆移除的非破裂前缀"}
                _use_omen("sinistral_crystallise")
                b, idx = random.choice(cands)
                rem = st[b].pop(idx)
                removed_log = f"移除[{rem['affix_type']}]{rem['rolled_text']} → "
            elif "dextral_crystallise" in omen_set:
                cands = _removable_candidates(st, "suffixes")
                if not cands:
                    return {"ok": False, "item": st, "error": "没有可被右旋结晶预兆移除的非破裂后缀"}
                _use_omen("dextral_crystallise")
                b, idx = random.choice(cands)
                rem = st[b].pop(idx)
                removed_log = f"移除[{rem['affix_type']}]{rem['rolled_text']} → "
            else:
                need_bucket = "prefixes" if ess["affix_type"] == "前缀" else "suffixes"
                cands = _removable_candidates(st, need_bucket if len(st[need_bucket]) >= 3 else None)
                if not cands:
                    return {"ok": False, "item": st, "error": "装备上没有可被完美精华/合金替换的非破裂词缀"}
                b, idx = random.choice(cands)
                rem = st[b].pop(idx)
                removed_log = f"移除[{rem['affix_type']}]{rem['rolled_text']} → "

            max_pre, max_suf = _slot_limits("rare")
            if ess["affix_type"] == "前缀" and len(st["prefixes"]) >= max_pre:
                return {"ok": False, "item": item, "error": "移除后前缀槽位仍满，请配合「左旋结晶预兆」精准移前缀"}
            if ess["affix_type"] == "后缀" and len(st["suffixes"]) >= max_suf:
                return {"ok": False, "item": item, "error": "移除后后缀槽位仍满，请配合「右旋结晶预兆」精准移后缀"}
            added = _append_mod(st, ess, crafted=True)
            _spend(ess["name"])
            omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
            return {
                "ok": True,
                "item": st,
                "log": f"使用【{ess['name']}】{omen_txt}{removed_log}必定附加工艺 {added['affix_type']}：{added['rolled_text']}",
                "consumed_omens": consumed,
            }

        # 次级/普通/强效精华（PoE2 0.3.0+ 仅限魔法蓝装 → 稀有黄装！）
        if st["rarity"] != "magic":
            return {
                "ok": False,
                "item": st,
                "error": f"PoE2 0.3.0+【{ess['name']}】仅可用于「魔法（蓝色）」装备升级为稀有（请先用蜕变石把白装点成蓝装；稀有装请改用完美精华/合金）",
            }
        st["rarity"] = "rare"
        added = _append_mod(st, ess, crafted=True)
        _spend(ess["name"])
        return {
            "ok": True,
            "item": st,
            "log": f"使用【{ess['name']}】将魔法装升为稀有并确定性附加工艺 {added['affix_type']}：{added['rolled_text']}",
            "consumed_omens": [],
        }

    # 兼容旧动作名 `desecrate` → 自动匹配对应部位的遗存骨头
    if action == "desecrate":
        scope = _category_bone_scope(st.get("category") or "")
        action = {
            "weapon": "bone_jaw_preserved",
            "armour": "bone_rib_preserved",
            "jewellery": "bone_collar_preserved",
            "jewel": "bone_cranium_preserved",
        }.get(scope, "bone_jaw_preserved")

    curr = _CURR_BY_ID.get(action)
    if not curr:
        return {"ok": False, "item": st, "error": f"未知做装动作：{action}"}
    min_lvl = int(curr.get("min_mod_lvl") or 0)

    # --- 品质强化 ---
    if action == "quality":
        if int(st.get("quality") or 0) >= 20:
            return {"ok": False, "item": st, "error": "底材品质已达上限 +20%"}
        st["quality"] = 20
        _spend(curr["name"])
        return {"ok": True, "item": st, "log": "已将底材品质强化至 +20%", "consumed_omens": []}

    # --- 阿斯特丽德的创造（元做装双工艺绑定符文：解锁 +1 工艺词缀上限） ---
    if action == "astrid_dual_craft":
        if st.get("corrupted") or st.get("sanctified"):
            return {"ok": False, "item": st, "error": "0.5.4+ 绑定符文【阿斯特丽德的创造】禁止插入已腐化或已圣化的装备"}
        cur_sock = int(st.get("sockets") or 0)
        if cur_sock <= 0:
            return {"ok": False, "item": st, "error": "装备尚未打孔，请先使用【工匠石 +1孔】再镶嵌「阿斯特丽德的创造」"}
        has_astrid = any("Astrid" in (r.get("name") or "") or "阿斯特丽德" in (r.get("name") or "") for r in (st.get("runes") or []))
        if has_astrid:
            return {"ok": False, "item": st, "error": "装备已镶嵌「阿斯特丽德的创造」，当前已处于双工艺上限（最多 2 条工艺词缀）"}
        if len(st["runes"]) >= cur_sock:
            return {"ok": False, "item": st, "error": "当前插槽已满，请先留出 1 个空插槽以镶嵌绑定符文「阿斯特丽德的创造」"}
        st["runes"].append({"name": "阿斯特丽德的创造", "text": "可以有1 个额外工艺词缀"})
        _spend("阿斯特丽德的创造")
        return {
            "ok": True,
            "item": st,
            "log": f"镶嵌元做装绑定符文【阿斯特丽德的创造】（{len(st['runes'])}/{cur_sock} 孔）：已解锁双工艺上限（最多 2 条工艺词缀，支持双精华或精华+合金组合）！",
            "consumed_omens": [],
        }

    # --- 1.0 熔炉印记 / 血瓶（Forgemarks / Sanguar Resin / Bloodvials，重铸台转化破裂并重置已亵渎状态） ---
    if action == "forgemark":
        if st["rarity"] not in ("magic", "rare") or (not st["prefixes"] and not st["suffixes"]):
            return {"ok": False, "item": st, "error": "1.0 熔炉印记 / 血瓶需作用于至少含 1 条显式词缀的魔法或稀有装备"}
        ilvl_cur = int(st.get("item_level") or 82)
        if ilvl_cur <= 35:
            # Sanguar Resin / Thread / Oil 升级印记：前/后缀皆可升 +1 阶并转为破裂
            cands = _removable_candidates(st, None)
            if not cands:
                return {"ok": False, "item": st, "error": "没有可被熔炉印记处理的非破裂词缀"}
            b, idx = random.choice(cands)
            target = st[b][idx]
            target["fractured"] = True
            if int(target.get("tier") or 0) > 1:
                target["tier"] = int(target["tier"]) - 1
            st["conqueror_reforged"] = True
            _spend(curr["name"])
            return {
                "ok": True,
                "item": st,
                "log": f"使用【1.0 升级熔炉印记 (Sanguar Resin/Thread)】重铸台结算：将 [{target['affix_type']}]{target['rolled_text']} 升阶并转为破裂锁定！",
                "consumed_omens": [],
            }
        # 终局 iLvl 65+ 高阶/完美熔炉印记或领主血瓶：仅替换后缀，保底生成高阶破裂后缀并重置已亵渎标记
        suf_cands = _removable_candidates(st, "suffixes")
        if not suf_cands:
            return {"ok": False, "item": st, "error": "终局高阶/完美熔炉印记与领主血瓶仅可标记非破裂「后缀」进行重铸转化"}
        b, idx = random.choice(suf_cands)
        removed = st[b].pop(idx)
        pool = query_available_pool(db, st, affix_filter="后缀", min_mod_lvl=50)
        picked = _weighted_pick(pool)
        if not picked:
            st[b].insert(idx, removed)
            return {"ok": False, "item": item, "error": "当前后缀池无可用高阶熔炉印记替换词缀"}
        added = _append_mod(st, picked)
        added["fractured"] = True
        st["conqueror_reforged"] = True
        _spend(curr["name"])
        return {
            "ok": True,
            "item": st,
            "log": f"使用【1.0 熔炉印记 / 领主血瓶】重铸台结算：移除后缀 {removed['rolled_text']} → 生成破裂后缀 [{added['affix_type']}]{added['rolled_text']}（并覆盖重置已亵渎标记，允许二次深渊亵渎！）",
            "consumed_omens": [],
        }

    # --- 工匠石打孔 ---
    if action == "socket":
        cur_sock = int(st.get("sockets") or 0)
        if cur_sock >= 2:
            return {"ok": False, "item": st, "error": "工匠石常规上限为 2 个插槽（第 3 孔需通过瓦尔宝珠赌腐化）"}
        st["sockets"] = cur_sock + 1
        _spend(curr["name"])
        return {"ok": True, "item": st, "log": f"使用【工匠石】新增 1 个符文插槽（当前 {st['sockets']} 孔）", "consumed_omens": []}

    # --- 机会石（普通 → 传奇 或 摧毁） ---
    if action == "chance":
        if st["rarity"] != "normal":
            return {"ok": False, "item": st, "error": "机会石只能用于「普通（白色）」底材"}
        base_name = (st.get("base_name") or "").strip()
        cat = (st.get("category") or "").strip()
        use_ancient = "ancient_chance" in omen_set
        use_safe = "chance_safe" in omen_set
        if use_ancient:
            _use_omen("ancient_chance")
        if use_safe:
            _use_omen("chance_safe")

        exact_uniques = [u for u in db.uniques if base_name and base_name in (u.get("base_type") or u.get("base") or "")]
        cat_uniques = [u for u in db.uniques if cat and cat in (u.get("item_class") or u.get("category") or "")]
        pool_u = exact_uniques if (exact_uniques and not use_ancient) else (exact_uniques + cat_uniques)
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""

        hit_rate = 0.35 if use_ancient else 0.12
        if pool_u and random.random() < hit_rate:
            chosen = random.choice(pool_u)
            st["rarity"] = "unique"
            st["item_name"] = chosen.get("name") or "暗金传奇"
            st["unique_mods"] = list(chosen.get("explicit_mods") or chosen.get("mods") or [])[:8]
            return {
                "ok": True,
                "item": st,
                "log": f"使用【机会石】{omen_txt}天选一发入魂！升级为传奇装备：【{st['item_name']}】",
                "consumed_omens": consumed,
            }
        if use_safe:
            return {
                "ok": True,
                "item": st,
                "log": f"使用【机会石】{omen_txt}未命中传奇，但「机遇预兆」保护底材免于摧毁！",
                "consumed_omens": consumed,
            }
        st["destroyed"] = True
        return {
            "ok": True,
            "item": st,
            "log": f"使用【机会石】{omen_txt}失败，底材已化为灰烬被摧毁（可点击「撤销」或「重置白装」）",
            "consumed_omens": consumed,
        }

    if st.get("rarity") == "unique":
        return {"ok": False, "item": st, "error": "传奇装备不可使用常规黄装通货（可使用神圣石、瓦尔宝珠或点击重置）"}

    # --- 蜕变石（普通 -> 魔法 +1） ---
    if action.startswith("transmute"):
        if st["rarity"] != "normal":
            return {"ok": False, "item": st, "error": "蜕变石只能用于「普通（白色）」底材"}
        st["rarity"] = "magic"
        pool = query_available_pool(db, st, min_mod_lvl=min_lvl)
        picked = _weighted_pick(pool)
        if not picked:
            return {"ok": False, "item": item, "error": "当前部位与物等下没有可用词缀"}
        added = _append_mod(st, picked)
        _spend(curr["name"])
        return {"ok": True, "item": st, "log": f"使用【{curr['name']}】升为魔法，新增 {added['affix_type']}：{added['rolled_text']}", "consumed_omens": []}

    # --- 增幅石（魔法 +1） ---
    if action.startswith("augment"):
        if st["rarity"] != "magic":
            return {"ok": False, "item": st, "error": "增幅石只能用于「魔法（蓝色）」装备"}
        pool = query_available_pool(db, st, min_mod_lvl=min_lvl)
        if not pool:
            return {"ok": False, "item": st, "error": "魔法装备词缀已满（1 前 1 后），请改用富豪石升阶为稀有"}
        picked = _weighted_pick(pool)
        added = _append_mod(st, picked)
        _spend(curr["name"])
        return {"ok": True, "item": st, "log": f"使用【{curr['name']}】新增 {added['affix_type']}：{added['rolled_text']}", "consumed_omens": []}

    # --- 点金石（0.3.1+ 支持普通白装 OR 魔法蓝装 → 重随为 4 词缀稀有，支持左/右旋炼金预兆） ---
    if action == "alchemy":
        if st["rarity"] not in ("normal", "magic"):
            return {"ok": False, "item": st, "error": "点金石只能用于「普通（白色）」或「魔法（蓝色）」装备"}
        if st["rarity"] == "magic":
            st["prefixes"] = []
            st["suffixes"] = []
        st["rarity"] = "rare"
        plan: list[str | None] = [None, None, None, None]
        if "sinistral_alch" in omen_set:
            plan = ["前缀", "前缀", "前缀", "后缀"]
            _use_omen("sinistral_alch")
        elif "dextral_alch" in omen_set:
            plan = ["后缀", "后缀", "后缀", "前缀"]
            _use_omen("dextral_alch")

        added_list = []
        for af in plan:
            pool = query_available_pool(db, st, affix_filter=af)
            if not pool and af:
                pool = query_available_pool(db, st)
            picked = _weighted_pick(pool)
            if not picked:
                break
            added_list.append(_append_mod(st, picked))
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {
            "ok": True,
            "item": st,
            "log": f"使用【点金石】{omen_txt}升为稀有，生成 {len(added_list)} 条词缀：" + " / ".join(a["rolled_text"] for a in added_list),
            "consumed_omens": consumed,
        }

    # --- 富豪石（魔法 -> 稀有 +1，支持左/右旋加冕 + 同质化加冕） ---
    if action.startswith("regal"):
        if st["rarity"] != "magic":
            return {"ok": False, "item": st, "error": "富豪石只能用于「魔法（蓝色）」装备"}
        st["rarity"] = "rare"
        af_force = None
        if "sinistral_regal" in omen_set:
            af_force = "前缀"
            _use_omen("sinistral_regal")
        elif "dextral_regal" in omen_set:
            af_force = "后缀"
            _use_omen("dextral_regal")
        hom_tags = None
        if "homogen_regal" in omen_set:
            hom_tags = _existing_tags(st)
            _use_omen("homogen_regal")
        pool = query_available_pool(db, st, affix_filter=af_force, min_mod_lvl=min_lvl, homogenize_tags=hom_tags)
        picked = _weighted_pick(pool)
        if not picked:
            return {"ok": False, "item": item, "error": "无可添加的合法词缀"}
        added = _append_mod(st, picked)
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {"ok": True, "item": st, "log": f"使用【{curr['name']}】{omen_txt}升为稀有，新增 {added['affix_type']}：{added['rolled_text']}", "consumed_omens": consumed}

    # --- 崇高石（稀有 +1 或 +2，支持左/右旋/强效/同质化） ---
    if action.startswith("exalt"):
        if st["rarity"] != "rare":
            return {"ok": False, "item": st, "error": "崇高石只能用于「稀有（金色）」装备"}
        af_force = None
        if "sinistral_exalt" in omen_set:
            af_force = "前缀"
            _use_omen("sinistral_exalt")
        elif "dextral_exalt" in omen_set:
            af_force = "后缀"
            _use_omen("dextral_exalt")
        hom_tags = None
        if "catalysing_exalt" in omen_set:
            hom_tags = _existing_tags(st)
            _use_omen("catalysing_exalt")
        elif "homogen_exalt" in omen_set:
            hom_tags = _existing_tags(st)
            _use_omen("homogen_exalt")
        add_count = 1
        if "greater_exalt" in omen_set:
            add_count = 2
            _use_omen("greater_exalt")

        added_list = []
        for _ in range(add_count):
            pool = query_available_pool(db, st, affix_filter=af_force, min_mod_lvl=min_lvl, homogenize_tags=hom_tags)
            picked = _weighted_pick(pool)
            if not picked:
                break
            added_list.append(_append_mod(st, picked))
        if not added_list:
            return {"ok": False, "item": item, "error": "目标前/后缀槽位已满，无法再使用崇高石"}
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {
            "ok": True,
            "item": st,
            "log": f"使用【{curr['name']}】{omen_txt}新增：" + "；".join(f"[{a['affix_type']}] {a['rolled_text']}" for a in added_list),
            "consumed_omens": consumed,
        }

    # --- 破裂宝珠（1.0.0 规则：需 ≥4 条可破裂非渎灵词缀，随机永久锁定 1 条） ---
    if action == "fracture":
        if st["rarity"] != "rare":
            return {"ok": False, "item": st, "error": "破裂宝珠只能用于「稀有（金色）」装备"}
        all_mods = st["prefixes"] + st["suffixes"]
        if any(m.get("fractured") for m in all_mods):
            return {"ok": False, "item": st, "error": "该装备已存在破裂锁定词缀，不可重复使用破裂宝珠"}
        fracturable = [m for m in all_mods if not m.get("desecrated")]
        if len(fracturable) < 4:
            return {"ok": False, "item": st, "error": f"破裂宝珠需要装备至少有 4 条可破裂的非渎灵词缀（当前仅 {len(fracturable)} 条；PoE2 1.0+ 渎灵词缀不可破裂）"}
        target = random.choice(fracturable)
        target["fractured"] = True
        _spend(curr["name"])
        return {
            "ok": True,
            "item": st,
            "log": f"使用【破裂宝珠】永久破裂锁定了 [{target['affix_type']}]：{target['rolled_text']}（此后免疫混沌/剥离/结晶移除）",
            "consumed_omens": [],
        }

    # --- 剥离石（移 1 或 2 条非破裂词缀，支持左/右旋、强效、光明预兆） ---
    if action == "annul":
        if st["rarity"] not in ("magic", "rare") or (not st["prefixes"] and not st["suffixes"]):
            return {"ok": False, "item": st, "error": "装备上没有可剥离的词缀"}
        rem_count = 1
        if "greater_annul" in omen_set:
            rem_count = 2
            _use_omen("greater_annul")

        only_des = False
        if "abyss_light" in omen_set:
            des_cands = _removable_candidates(st, None, only_desecrated=True)
            if not des_cands:
                return {"ok": False, "item": item, "error": "装备上没有可被「光明预兆」移除的亵渎词缀"}
            only_des = True
            _use_omen("abyss_light")

        b_filter = None
        if not only_des:
            if "sinistral_annul" in omen_set and _removable_candidates(st, "prefixes"):
                b_filter = "prefixes"
                _use_omen("sinistral_annul")
            elif "dextral_annul" in omen_set and _removable_candidates(st, "suffixes"):
                b_filter = "suffixes"
                _use_omen("dextral_annul")

        removed_list = []
        for _ in range(rem_count):
            cands = _removable_candidates(st, b_filter, only_desecrated=only_des)
            if not cands:
                break
            bucket, idx = random.choice(cands)
            removed_list.append(st[bucket].pop(idx))
        if not removed_list:
            return {"ok": False, "item": item, "error": "没有可剥离的非破裂词缀"}
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {
            "ok": True,
            "item": st,
            "log": f"使用【剥离石】{omen_txt}移除了：" + "；".join(f"[{r['affix_type']}] {r['rolled_text']}" for r in removed_list),
            "consumed_omens": consumed,
        }

    # --- 混沌石（PoE2 移 1 增 1，保护破裂词缀，支持左/右旋消抹与消减预兆） ---
    if action.startswith("chaos"):
        if st["rarity"] != "rare" or (not st["prefixes"] and not st["suffixes"]):
            return {"ok": False, "item": st, "error": "混沌石只能用于至少含 1 条词缀的「稀有」装备"}
        b_filter = None
        if "sinistral_chaos" in omen_set and _removable_candidates(st, "prefixes"):
            b_filter = "prefixes"
            _use_omen("sinistral_chaos")
        elif "dextral_chaos" in omen_set and _removable_candidates(st, "suffixes"):
            b_filter = "suffixes"
            _use_omen("dextral_chaos")

        candidates = _removable_candidates(st, b_filter)
        if not candidates:
            return {"ok": False, "item": item, "error": "没有可被混沌石替换的非破裂词缀"}

        if "whittling" in omen_set:
            min_l = min(int(st[b][i].get("level") or 1) for b, i in candidates)
            candidates = [(b, i) for b, i in candidates if int(st[b][i].get("level") or 1) == min_l]
            _use_omen("whittling")

        bucket, idx = random.choice(candidates)
        removed = st[bucket].pop(idx)
        pool = query_available_pool(db, st, min_mod_lvl=min_lvl)
        picked = _weighted_pick(pool)
        if not picked:
            return {"ok": False, "item": item, "error": "无法抽取替换词缀"}
        added = _append_mod(st, picked)
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {
            "ok": True,
            "item": st,
            "log": f"使用【{curr['name']}】{omen_txt}移除 [{removed['affix_type']}]{removed['rolled_text']} → 新增 [{added['affix_type']}]{added['rolled_text']}",
            "consumed_omens": consumed,
        }

    # --- 神圣石（支持圣化预兆：80%–120% 数值突破并永久圣化锁定） ---
    if action == "divine":
        all_mods = st["prefixes"] + st["suffixes"]
        if not all_mods:
            return {"ok": False, "item": st, "error": "装备上没有可重随机数值的词缀"}
        use_sanct = "sanctification" in omen_set
        if use_sanct:
            if st["rarity"] != "rare":
                return {"ok": False, "item": st, "error": "圣化预兆仅可用于「稀有（金色）」装备"}
            _use_omen("sanctification")
            for m in all_mods:
                if m.get("template_text"):
                    base_rolled = _roll_mod_text(m["template_text"])
                    mult = random.uniform(0.80, 1.20)
                    m["rolled_text"] = re.sub(
                        r"\d+(?:\.\d+)?",
                        lambda nm: f"{float(nm.group(0)) * mult:.1f}" if "." in nm.group(0) else str(max(1, int(round(float(nm.group(0)) * mult)))),
                        base_rolled,
                    )
            st["sanctified"] = True
            _spend(curr["name"])
            return {"ok": True, "item": st, "log": "使用【神圣石】（触发 圣化预兆）将全部词缀数值按 80%–120% 圣化重随并永久锁定！", "consumed_omens": consumed}
        for m in all_mods:
            if m.get("template_text"):
                m["rolled_text"] = _roll_mod_text(m["template_text"])
        _spend(curr["name"])
        return {"ok": True, "item": st, "log": "使用【神圣石】重新随机了所有显性词缀的区间数值", "consumed_omens": []}

    # --- 11 种亵渎骨头 + 7 种深渊预兆（含啃噬 ≤64 校验、异变锁骨专属「异界的」池、单渎灵词缀上限） ---
    if action.startswith("bone_"):
        if st["rarity"] != "rare":
            return {"ok": False, "item": st, "error": f"{curr['name']}仅可用于「稀有（金色）」装备"}
        max_ilvl_cap = int(curr.get("max_item_lvl") or 0)
        if max_ilvl_cap and int(st.get("item_level") or 82) > max_ilvl_cap:
            return {"ok": False, "item": st, "error": f"{curr['name']}仅限物品等级 ≤ {max_ilvl_cap} 的装备（当前 iLvl {st.get('item_level')}，请改用遗存或远古骨头）"}
        if (
            "abyss_rot" not in omen_set
            and not st.get("conqueror_reforged")
            and any(m.get("desecrated") for m in (st["prefixes"] + st["suffixes"]))
        ):
            return {"ok": False, "item": st, "error": "装备已拥有 1 条渎灵词缀（上限 1 条；请先用「光明预兆 + 剥离石」移除，或经 1.0 熔炉印记重铸台重置已亵渎状态后再重新亵渎）"}
        item_scope = _category_bone_scope(st.get("category") or "")
        bone_scope = curr.get("bone_scope")
        if bone_scope and bone_scope != item_scope:
            scope_zh = {"weapon": "武器/箭袋（颚骨）", "armour": "护甲（肋骨）", "jewellery": "饰品（锁骨）", "jewel": "珠宝（头骨）"}
            return {"ok": False, "item": st, "error": f"当前底材属于{scope_zh.get(item_scope, '')}，请使用对应部位的亵渎骨头"}

        bone_sources = {"异界的"} if curr.get("otherworldly_only") else {"渎灵词缀", "异界的"}

        af_force = None
        if "sinistral_necro" in omen_set:
            af_force = "前缀"
            _use_omen("sinistral_necro")
        elif "dextral_necro" in omen_set:
            af_force = "后缀"
            _use_omen("dextral_necro")

        use_echo = "abyss_echo" in omen_set
        if use_echo:
            _use_omen("abyss_echo")

        lich_min_lvl = min_lvl
        for lich_id in ("abyss_blackblood", "abyss_lord", "abyss_sovereign"):
            if lich_id in omen_set:
                _use_omen(lich_id)
                lich_min_lvl = max(lich_min_lvl, 40)

        # 腐烂预兆：将所有非破裂词缀重铸为亵渎词缀并腐化
        if "abyss_rot" in omen_set:
            _use_omen("abyss_rot")
            st["prefixes"] = [m for m in st["prefixes"] if m.get("fractured")]
            st["suffixes"] = [m for m in st["suffixes"] if m.get("fractured")]
            added_rot = []
            for _ in range(4):
                pool = query_available_pool(db, st, sources=bone_sources, min_mod_lvl=lich_min_lvl)
                picked = _weighted_pick(pool)
                if not picked:
                    break
                added_rot.append(_append_mod(st, picked, desecrated=True))
            st["corrupted"] = True
            _spend(curr["name"])
            omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）"
            return {
                "ok": True,
                "item": st,
                "log": f"使用【{curr['name']}】{omen_txt}将装备重铸为 {len(added_rot)} 条深渊亵渎词缀并永久腐化！",
                "consumed_omens": consumed,
            }

        pool = query_available_pool(db, st, affix_filter=af_force, sources=bone_sources, min_mod_lvl=lich_min_lvl)
        if not pool and not curr.get("otherworldly_only"):
            # PoE2 真实机制：低物等（如啃噬骨头 iLvl ≤ 64）尚未解锁 iLvl 65 专属渎灵词缀时，仍可从常规基础池揭露并标记为亵渎词缀
            pool = query_available_pool(db, st, affix_filter=af_force, sources={"基础"}, min_mod_lvl=lich_min_lvl)
        if not pool:
            return {"ok": False, "item": item, "error": "当前槽位已满或该部位无可用渎灵词缀"}
        picked = _weighted_pick(pool)
        if use_echo and len(pool) > 1:
            picked2 = _weighted_pick(pool)
            if picked2 and int(picked2.get("level") or 0) > int(picked.get("level") or 0):
                picked = picked2
        added = _append_mod(st, picked, desecrated=True)
        if st.get("conqueror_reforged"):
            st["conqueror_reforged"] = False
        _spend(curr["name"])
        omen_txt = f"（触发 {'+'.join(_OMEN_BY_ID[o]['name'] for o in consumed)}）" if consumed else ""
        return {
            "ok": True,
            "item": st,
            "log": f"使用【{curr['name']}】{omen_txt}附加渎灵 [{added['affix_type']}]：{added['rolled_text']}",
            "consumed_omens": consumed,
        }

    # --- 瓦尔宝珠（腐化：瓦尔附魔 / +1 额外孔 / 非破裂词缀变异 / 锁定不变） ---
    if action == "vaal":
        st["corrupted"] = True
        _spend(curr["name"])
        cat = st.get("category") or ""
        vaals = [v for v in db.vaal_enchants if v.get("category") == cat or (cat and cat in (v.get("category") or ""))]
        roll = random.random()
        if roll < 0.35 and vaals:
            chosen = random.choice(vaals)
            st["vaal_enchant"] = _roll_mod_text(chosen.get("text") or "")
            return {"ok": True, "item": st, "log": f"使用【瓦尔宝珠】大成功！获得瓦尔腐化附魔：{st['vaal_enchant']}", "consumed_omens": []}
        elif roll < 0.55 and int(st.get("sockets") or 0) < 3:
            st["sockets"] = int(st.get("sockets") or 0) + 1
            return {"ok": True, "item": st, "log": f"使用【瓦尔宝珠】大成功！突破上限新增 1 个腐化插槽（当前 {st['sockets']} 孔）", "consumed_omens": []}
        elif roll < 0.78 and st["rarity"] == "rare":
            cands = _removable_candidates(st, None)
            if cands:
                b, i = random.choice(cands)
                removed = st[b].pop(i)
                pool = query_available_pool(db, st)
                picked = _weighted_pick(pool)
                if picked:
                    added = _append_mod(st, picked)
                    return {"ok": True, "item": st, "log": f"使用【瓦尔宝珠】词缀变异：移除 {removed['rolled_text']} → 变为 {added['rolled_text']}", "consumed_omens": []}
                return {"ok": True, "item": st, "log": f"使用【瓦尔宝珠】腐化并移除了：{removed['rolled_text']}", "consumed_omens": []}
        return {"ok": True, "item": st, "log": "使用【瓦尔宝珠】装备已腐化锁定（词缀保持不变）", "consumed_omens": []}

    return {"ok": False, "item": st, "error": "不支持的动作"}


def format_sim_item_for_ai(item: dict, goal_text: str = "", *, as_target: bool = False) -> str:
    """将仿真做装台的当前装备状态（或反推目标成品规格）序列化为结构化中文提示词。"""
    rarity_zh = {"normal": "普通（白装）", "magic": "魔法（蓝装）", "rare": "稀有（黄装）", "unique": "传奇（暗金）"}.get(item.get("rarity", "rare"), "稀有")
    has_astrid = any("Astrid" in (r.get("name") or "") or "阿斯特丽德" in (r.get("name") or "") for r in (item.get("runes") or []))
    if as_target:
        header = "以下是用户希望逆向制作的目标成品装备规格（⚠️ 这是最终目标成品，绝非手上待改半成品！请严格从纯净白底或预破裂底材起步反推全流程做装方案）："
    else:
        header = "我正在 PoE2 仿真做装台制作一件装备，请以资深做装专家身份诊断当前胚子，并结合本地词缀权重、29 种预兆（Omen）、普通/强效/完美精华与 13 种合金（0.5/1.0 默认单工艺上限，镶嵌阿斯特丽德的创造解锁双工艺 2 槽）、破裂宝珠、1.0 熔炉印记/血瓶、11 种亵渎骨头与符文机制，给出**下一步最优操作、目标词缀精确概率与止损建议**："
    lines = [
        header,
        "",
        f"- 部位分类：{item.get('category', '')} ｜ 底材：{item.get('base_name', '')} ｜ 物等：iLvl {item.get('item_level', 82)} ｜ 品质：+{item.get('quality', 0)}% ｜ 插槽：{item.get('sockets', 0)} 孔",
        f"- 稀有度：{rarity_zh}"
        + (" ｜ 已腐化锁定" if item.get("corrupted") else "")
        + (" ｜ 已圣化锁定" if item.get("sanctified") else "")
        + (" ｜ 已镶嵌「阿斯特丽德的创造」（双工艺上限 2 槽）" if has_astrid else ""),
    ]
    if item.get("implicits"):
        lines.append("- 基底固有词缀：" + "；".join(item["implicits"]))
    if item.get("runes"):
        lines.append("- 已镶嵌符文/灵魂核心：" + "；".join(f"{r['name']}({r['text']})" for r in item["runes"]))
    if item.get("vaal_enchant"):
        lines.append(f"- 瓦尔腐化附魔：{item['vaal_enchant']}")
    pre = item.get("prefixes") or []
    suf = item.get("suffixes") or []
    def _fmt_mod(m: dict) -> str:
        flags = []
        if m.get("fractured"):
            flags.append("破裂锁定")
        if m.get("desecrated"):
            flags.append("亵渎")
        if m.get("crafted"):
            flags.append("工艺(精华/合金)")
        t_num = int(m.get("tier") or 0)
        t_tot = int(m.get("tier_total") or 0)
        if t_num > 0:
            flags.append(f"T{t_num}/{t_tot}" if t_tot else f"T{t_num}")
        flag_str = f"[{' · '.join(flags)}] " if flags else ""
        return f"{flag_str}{m['rolled_text']} (iLvl {m.get('level','?')}, 族:{','.join(m.get('mod_family') or [])})"

    slot_prefix_lbl = "目标【前缀】" if as_target else "当前【前缀】"
    slot_suffix_lbl = "目标【后缀】" if as_target else "当前【后缀】"
    lines.append(f"- {slot_prefix_lbl}（{len(pre)}/3，严禁把下方前缀说成后缀）：" + ("；".join(_fmt_mod(m) for m in pre) if pre else "空"))
    lines.append(f"- {slot_suffix_lbl}（{len(suf)}/3，严禁把下方后缀说成前缀）：" + ("；".join(_fmt_mod(m) for m in suf) if suf else "空"))
    if not as_target:
        spent = item.get("spent") or {}
        if spent:
            lines.append("- 本次模拟已消耗通货：" + "，".join(f"{k}×{v}" for k, v in spent.items()))
    if goal_text.strip():
        lines.append(f"- 理想毕业目标词缀：{goal_text.strip()}")
    if not as_target:
        lines.append("")
        lines.append("请先调用 `calc_mod_probability` 或 `search_crafting` 查证精确权重和可用预兆，然后给出：1）当前胚子价值评估；2）下一步最推荐的具体通货+预兆组合及概率；3）备选低成本方案与止损线。")
    return "\n".join(lines)


CRAFT_BLUEPRINT_SYSTEM_PROMPT = """你是《流放之路 2》（PoE2 Patch 1.0.0《瓦尔克拉斯征服者》）顶级商业级做装大师与数学概率专家，专精 PoE2 真实通货、29 种工艺预兆（Omen）、11 种深渊亵渎骨头、普通/强效/完美精华与 13 种合金、双工艺元符文（`阿斯特丽德的创造` / `Astrid's Creativity`）、1.0 熔炉印记/领主血瓶（`Forgemarks` / `Sanguar Resin` / `Bloodvials`）、破裂宝珠与 poe.ninja 实时市价期望成本核算。

【PoE2 1.0.0 做装绝对红线（严禁违背或机翻！）】
1. **官方中文术语红线（严禁编造山寨译名！）**：
   - `alchemy` 必须叫 **点金石**（❌严禁叫「炼金石」！）
   - `transmute` 必须叫 **蜕变石**（高阶/完美蜕变石，❌严禁叫「转化石/变形石」）
   - `augment` 必须叫 **增幅石**（高阶/完美增幅石，❌严禁叫「强化石」）
   - `regal` 必须叫 **富豪石**（高阶/完美富豪石，❌严禁叫「王者石/皇家石」）
   - `exalt` 必须叫 **崇高石**（高阶/完美崇高石）；`chaos` 必须叫 **混沌石**；`annul` 必须叫 **剥离石**；`fracture` 必须叫 **破裂宝珠**（❌非分裂石）；`divine` 必须叫 **神圣石**；`vaal` 必须叫 **瓦尔宝珠**（❌非瓦尔石）；`chance` 必须叫 **机会石**；`whittling` 必须叫 **消减预兆**（❌非雕削预兆）。
   - 预兆方向口诀：**左旋（Sinistral）= 前缀；右旋（Dextral）= 后缀**！注意 `左旋/右旋炼金预兆` 是预兆名，其搭配通货依然叫 **点金石**！
2. **Patch 1.0.0 前后缀零错判铁律（严禁沿用 0.5 过时旧规！）**：
   - 100% 严格遵守「装备状态」与「本地词缀权重快照」中已核验的【前缀】【后缀】与【T 级】！绝不能把前缀说成后缀，或把后缀说成前缀。
   - **【Patch 1.0.0 施法武器 / 法器重大改版】**：**法杖（`+3全/+4单`）、长杖（`+4全/+5单`）、法器（`+1全`）的 `+法术技能等级` 已全部在「前缀」**，且法杖/长杖/法器的法伤前缀已升级为独立 **`总增 (More)`** 乘区（例如法器前缀 `法术伤害总增 19%`、`所有法术技能等级 +1`）；而**攻击武器（弓/战弩/节杖/锤/战矛/剑/匕首）、权杖（`+4召唤`）、项链（`+3`）、头盔（`+2`）、手套（`+2`）、箭袋（`+1`）的 `+技能等级` 依然在「后缀」**！
   - **严正警告**：绝不可称 `法器 +1 所有法术技能等级` 或 `法术伤害总增 X%` 是错误/不存在词缀，也绝不可将其错判为后缀！常规其余归属：纯固定命中/生命/魔力/ES/护甲/闪避/移速/精魂/物伤/点伤/法杖额外元素伤为前缀；施法/攻速/暴击率/暴击伤害/抗性/属性/魔力再生/偷取/吸纳/法器超凡合金额外冰伤为后缀。
3. **PoE2 1.0「双工艺 (Dual-Crafted)」与「1.0 熔炉印记 (`Forgemarks` / `Sanguar Resin` / `Bloodvials`)」终局核心策略**：
   - **双工艺路线（Dual-Crafted Endgame Method）**：默认 0.5/1.0 每件装备受单工艺词缀硬上限约束（所有精华与 13 种合金共享 1 条工艺槽），但在未腐化/圣化前于**空插槽镶嵌元做装绑定符文 `阿斯特丽德的创造` (`Astrid's Creativity`, action_id=`astrid_dual_craft` 或 `rune`)**，即可解锁 **`+1 工艺词缀上限`（共 2 条工艺词缀槽）**！
   - **法器 / 法杖 6 词毕业实战铁律（如 塔萨里奥法器 `高 ES% + 法术伤害总增 + +1全法术等级 + 双暴 + 额外元素伤`）**：**严禁盲目推荐连砸 10–15× 右旋崇高石纯赌！** 面对高要求 5–6 词毕业法系装备，必须优先评估并推荐 **双工艺高确定性路线**：
     ① 先通过 `高阶/完美蜕变石 + 增幅石` 筛选蓝底（或直购已破裂核心底材）锁定 1–2 条高价值原生核心词缀（如 T1 `能量护盾提高` / 前缀 `+1 所有法术技能等级` / T1 `法术暴击伤害`）；
     ② 工匠石打孔并在空孔镶嵌 **`阿斯特丽德的创造 (Astrid's Creativity)`** 解锁双工艺位（共 2 工艺槽）；
     ③ 搭配 **`左/右旋结晶预兆` + 完美精华 / 强效精华 / 13 种合金**（双工艺定点灌注 2 条核心词缀，如法器前缀 `强效魔法精华` 法术伤害总增 + 后缀 `强效寻觅精华` 法术暴击率或 `超凡合金` 施法+额外冰伤）+ 独立的 **深渊亵渎骨头槽（法器用 `远古肋骨` + `深渊回响预兆`）**；
     ④ 必要时搭配 **1.0 熔炉印记（`Forgemarks` / 升级印记 `Sanguar Resin` 限 ≤iLvl 35 升 +1 阶 / 高阶·完美熔炉印记保底 ≥Lv 30/50 破裂后缀 / 领主血瓶 `Bloodvials`，action_id=`forgemark`）** 在重铸台将指定词缀升阶或定向转为**破裂词缀**（重铸台转化后还会重置已亵渎状态，允许二次深渊亵渎！）。
4. **满槽 / 满品质 / 成品反推 防幻觉硬红线（违反即严重事故！）**：
   - **满槽红线**：在 `continue_base` 模式下，若装备当前前缀已满 `3/3`，**严禁**推荐任何崇高石或 `左旋崇高预兆`（必须先剥离/混沌/结晶预兆腾槽）；若后缀已满 `3/3`，**严禁**推荐任何崇高石或 `右旋崇高预兆`！
   - **满品质红线**：若装备品质已达 `+20%`，**严禁**推荐常规补品质（`quality`）！
   - **成品反推红线（`reverse_finished`）**：处于 `reverse_finished` 模式时，用户贴入的是想要做出的**目标成品**！**严禁说「当前胚子值得续做」「保留已有词缀」「在当前装备上直接拍崇高」**！必须从纯净 `iLvl 82+` 普通白装底材（或市集已破裂核心底材）起步规划全流程，且必须明确对比 **双工艺路线（镶嵌 `阿斯特丽德的创造`）** 与 **单工艺 + 深渊亵渎 + 破裂路线** 哪条更省钱且确定性更高！
5. **高物等白底装备正统起手法（严禁无脑拍点金石！）**：
   - 从白装起步（`from_scratch` / `reverse_finished`）冲中高端/毕业词缀时，**绝对禁止第 1 步无脑推荐拍「点金石」随机赌 4 词缀**（点金石无词缀等级保底，会直接污染高价底材）！
   - 正统起手：① **高阶/完美蜕变石 + 高阶/完美增幅石**（下限 ≥44 / ≥70）筛选出 1–2 条核心 T1/T2 蓝底 → ② **核心强效精华（仅限蓝→黄）或高阶/完美富豪石**升为稀有黄装 → ③ 评估 **双工艺（`阿斯特丽德的创造` + 结晶预兆 + 完美精华/合金）**、**定向崇高/混沌**、**深渊亵渎骨头（法器用肋骨、武器用颚骨、饰品用锁骨 + 深渊回响）** 或 **破裂宝珠（≥4 条可破裂非渎灵词）/ 1.0 熔炉印记**。仅廉价过渡装才用点金石。
6. **版本机制与预兆铁律（0.5.x–1.0.0 精确事实）**：
   - PoE2 无改造石、无重铸石、无工艺台锁前后缀；**同质化崇高/加冕预兆（homogen_exalt / homogen_regal）已于 0.4.0 移除**、**远征重组器（Recombinator）已于 0.5.0 禁用**，严禁推荐！
   - **精华 0.3.0+ 铁律**：次级/普通/强效精华**仅可用于「魔法蓝装 → 稀有黄装」**（不可直接拍普通白装！）；完美精华与 **13 种合金（Alloys）**仅可用于稀有装（移 1 增 1，配左/右旋结晶预兆定向移前/移后）；渎灵词缀独立 1 槽！
   - **分级通货真实下限**：高阶蜕变/增幅 ≥44（0.5.0 下调）、完美蜕变/增幅 ≥70；高阶富豪/崇高/混沌 ≥35、完美 ≥50；点金石支持普通白装或魔法蓝装（0.3.1+）。
   - **亵渎骨头真实门槛**：啃噬（最高 iLvl 64）、遗存（无下限 0）、远古（最低词缀等级 40，非 65！）、异变锁骨（36 条专属「异界的」饰品池）；深渊揭晓必配深渊回响预兆（0.16D）。
   - 混沌石是「移 1 增 1」，配消减预兆移**内部词缀等级（mod level）最低**那条（小心箭袋 +1 Lv 5、法器 +1 全法术 Lv 33、弓/弩 T1 攻速 Lv 37、头/手 +2 Lv 41、项链 T1 精魂 Lv 54 等低物等陷阱！）。
   - 破裂宝珠（1.0.0+）需稀有装 **≥4 条可破裂的非渎灵词缀**随机锁 1/4（亵渎词缀不可破裂，1/3 未揭晓漏洞已修复）；饰品定向崇高用 **催化崇高预兆（catalysing_exalt）+ 40% 裂隙戒指/催化剂**；终局收尾可用 **圣化预兆（sanctification）+ 神圣石**（80–120% 永久锁定）或瓦尔腐化 + 献祭宝珠（0.5.4）。
   - 瓦尔腐化后仍可镶嵌/覆盖**普通符文与灵魂核心**，但 **0.5.4 起绑定符文（含 `阿斯特丽德的创造` 及 6 大派系符文）严禁插入已腐化/圣化装**！
   - 如果是「半成品续做（continue_base）」且当前已是稀有黄装，第 1 步绝对禁止推荐 transmute / augment / alchemy / regal！
7. **市价驱动精准核算（严禁说「报价未给」！）**：下方已提供全部通货、预兆、骨头及本部位精华的 `poe.ninja` 实时 D/E 报价，请直接据此估算每步与整套总期望成本，若成本高于成品市价务必在 `worth_crafting` 和 `stop_loss_tip` 中诚实劝退或给出止损线！
8. 精炼高密输出：开篇核心结论控制在 2 句以内（≤80字），随后立刻输出紧凑标准的 JSON 蓝图（4~5 步，每个字段 15~45 字），保证响应迅速、结论专业可执行。"""


def _extract_target_clauses(goal_text: str, raw_item_text: str = "") -> list[list[str]]:
    """从目标描述或贴入的成品文本中拆出各条目标词缀的检索关键词组，用于本地毫秒级预算精确命中率。"""
    clauses: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def _add(tokens: list[str]):
        clean = [t for t in tokens if len(t) >= 2]
        if not clean:
            return
        key = tuple(clean[:2])
        if key not in seen:
            seen.add(key)
            clauses.append(clean[:2])

    # 常见目标短语映射，确保目标词能精准命中本地中文 poe2_mods.jsonl
    alias_map = [
        ("闪电法术", ["闪电", "技能等级"]),
        ("火焰法术", ["火焰", "技能等级"]),
        ("冰霜法术", ["冰霜", "技能等级"]),
        ("混沌法术", ["混沌", "技能等级"]),
        ("投射物技能", ["投射物", "技能等级"]),
        ("召唤生物技能", ["召唤生物", "技能等级"]),
        ("近战技能", ["近战", "技能等级"]),
        ("所有法术", ["法术", "技能等级"]),
        ("技能等级", ["技能等级"]),
        ("额外闪电", ["额外", "闪电"]),
        ("额外火焰", ["额外", "火焰"]),
        ("额外冰霜", ["额外", "冰霜"]),
        ("额外混沌", ["额外", "混沌"]),
        ("额外箭矢", ["箭矢"]),
        ("高法伤", ["法术伤害"]),
        ("法伤", ["法术伤害"]),
        ("法术伤害", ["法术伤害"]),
        ("物理伤害", ["物理伤害"]),
        ("元素伤害", ["元素伤害"]),
        ("施法速度", ["施法速度"]),
        ("攻击速度", ["攻击速度"]),
        ("移动速度", ["移动速度"]),
        ("移速", ["移动速度"]),
        ("暴击率", ["暴击率"]),
        ("暴击几率", ["暴击几率"]),
        ("暴击伤害", ["暴击伤害"]),
        ("生命上限", ["生命上限"]),
        ("最大生命", ["生命上限"]),
        ("生命", ["生命上限"]),
        ("能量护盾", ["能量护盾"]),
        ("魔力上限", ["魔力上限"]),
        ("最大魔力", ["魔力上限"]),
        ("魔力", ["魔力上限"]),
        ("元素抗性", ["元素抗性"]),
        ("混沌抗性", ["混沌抗性"]),
        ("抗性", ["抗性"]),
        ("精魂", ["精魂"]),
    ]

    blob = f"{goal_text or ''}\n{raw_item_text or ''}"
    has_specific_skill = False
    for key_phrase, kws in alias_map:
        if key_phrase == "技能等级" and has_specific_skill:
            continue
        if key_phrase in blob:
            _add(kws)
            if "技能等级" in kws and len(kws) >= 2:
                has_specific_skill = True
            if len(clauses) >= 8:
                break
    return clauses


def build_blueprint_prompt(
    *,
    mode: str,
    item: dict | None,
    raw_item_text: str = "",
    goal_text: str = "",
    budget_text: str = "",
    db: ModDatabase | None = None,
) -> str:
    """构建 AI 引导式分步做装蓝图提示词（预注入本地精确逐项词缀概率、Wiki 做装圣经、全通货/精华实时市价与官方中文对照表）。"""
    _REMOVED_OMENS = {"homogen_exalt", "homogen_regal"}
    valid_actions_map = "；".join(
        [f"{c['id']}={c['name']}" for c in CRAFT_CURRENCIES] + ["essence=精华", "rune=镶嵌符文/灵核"]
    )
    valid_omens_map = "；".join(
        f"{o['id']}={o['name']}" for o in CRAFT_OMENS if o["id"] not in _REMOVED_OMENS
    )

    mode_desc = {
        "reverse_finished": (
            "【模式 A：成品装备反推做装路线】用户给出了一件最终目标成品装备（非手上待改胚子！），"
            "请从「纯净普通白装底材（normal）」或「市集已破裂核心底材」起步，逆向拆解如何最省通货且高确定性地做出这件装备"
            "（严禁说「当前胚子值得续做」或「保留已有词缀」；必须重点评估「双工艺：镶嵌阿斯特丽德的创造解锁 2 工艺槽 + 结晶预兆 + 完美精华/合金 + 独立亵渎槽 / 1.0 熔炉印记」与「单工艺 + 亵渎 + 破裂」的成本与确定性对比！）。"
        ),
        "continue_base": "【模式 B：半成品胚子诊断与续做】用户当前手上已经有一件半成品底子装，请先评估当前词缀值不值得继续做（或是否直接止损换底材），再从「当前装备的真实稀有度、已有前后缀槽位与品质」出发规划后续合法操作步骤。",
        "from_scratch": "【模式 C：白底规划定制做装】用户打算从「纯净普通白装底材（normal）」起步，请结合下方逐项真实概率、双工艺（阿斯特丽德的创造）、1.0 熔炉印记与精华/预兆，给出从白底起手到毕业成品的完整分步方案（第 1 步必须对 normal 白装合法）。",
    }.get(mode, "请规划完整的 PoE2 分步做装路线。")

    sections = [mode_desc]
    if item:
        if mode == "reverse_finished":
            ilvl_disp = int(item.get("item_level") or 82)
            sections.append(
                "\n### 目标成品装备规格（⚠️ 非手上胚子！请从纯净白底/破裂底材逆向规划到此成品）\n"
                + format_sim_item_for_ai(item, goal_text, as_target=True)
                + f"\n\n【成品反推硬性约束】上方为目标成品规格，严禁输出「当前胚子值得续做」「保留当前已有词缀」等半成品续做话术！请从纯净 iLvl {ilvl_disp}+ 普通白装底材（或预破裂底材）起步，完整规划至该目标 6 词成品，并明确对比「双工艺（空孔镶嵌 `阿斯特丽德的创造` / `Astrid's Creativity` 解锁 2 工艺槽）+ 结晶预兆 + 精华/合金 + 独立深渊亵渎槽 + 1.0 熔炉印记 (`Forgemarks` / `Sanguar Resin` / `Bloodvials`)」与「单工艺 + 亵渎 + 破裂」的最优路线！"
            )
        else:
            sections.append("\n### 当前仿真台装备状态\n" + format_sim_item_for_ai(item, goal_text, as_target=False))
            if mode == "continue_base":
                pre_cnt = len(item.get("prefixes") or [])
                suf_cnt = len(item.get("suffixes") or [])
                qual_val = int(item.get("quality") or 0)
                guards: list[str] = []
                if pre_cnt >= 3:
                    guards.append("【警告：当前前缀已满 3/3，严禁推荐左旋崇高！】")
                if suf_cnt >= 3:
                    guards.append("【警告：当前后缀已满 3/3，严禁推荐右旋崇高！】")
                if pre_cnt >= 3 and suf_cnt >= 3:
                    guards.append("【警告：当前 6 词缀全满（3前3后），任何崇高石均不可使用！必须先通过剥离石、混沌石、左/右旋结晶预兆+完美精华/合金（或双工艺阿斯特丽德的创造）、或 1.0 熔炉印记/血瓶腾出槽位或定向替换！】")
                if qual_val >= 20:
                    guards.append("【当前品质已满 +20%，严禁推荐补品质！】")
                if guards:
                    sections.append("\n### 当前胚子槽位与品质硬性警报（绝对禁止违背）\n" + "\n".join(guards))
    if raw_item_text.strip():
        sections.append("\n### 用户贴入的装备文本（Ctrl+C）\n```text\n" + raw_item_text.strip()[:3500] + "\n```")
    if goal_text.strip():
        sections.append(f"\n### 用户目标要求\n{goal_text.strip()}")
    if budget_text.strip():
        sections.append(f"\n### 预算约束\n{budget_text.strip()}")

    # 显式注入 1.0 施法武器/法器前缀改版 + 双工艺 + 1.0 熔炉印记规则锚点（确保模型永不幻觉回退 0.5 旧规）
    sections.append(
        "\n### PoE2 1.0.0 核心做装规则锚点（必须严格遵守）\n"
        "- 【1.0.0 前后缀改版】法杖（+3全/+4单）、长杖（+4全/+5单）、法器（+1全，如 `所有法术技能等级 +1`）的 `+法术技能等级` 及 `法术伤害总增 X%`（More）均在**前缀**；攻击武器、权杖、项链、头盔、手套、箭袋的 `+技能等级` 仍在**后缀**。\n"
        "- 【1.0 双工艺路线（Dual-Crafted）】默认精华与 13 种合金共享 1 工艺词缀槽；在未腐化/圣化前于空孔镶嵌 **`阿斯特丽德的创造` (`Astrid's Creativity`, action_id=`astrid_dual_craft` 或 `rune`)** 即可解锁 **`+1 工艺词缀上限`（共 2 工艺槽）**，配合左/右旋结晶预兆 + 完美精华/合金定点替换 2 条核心词缀 + 独立深渊亵渎槽（远古骨头+深渊回响），大幅减少随机崇高赌博成本。\n"
        "- 【1.0 熔炉印记（Forgemarks / Sanguar Resin / Bloodvials, action_id=`forgemark`）】1.0 重铸台可将标记词缀升阶（Sanguar Resin 限 ≤iLvl 35）或定向转化为破裂后缀（高阶/完美熔炉印记、领主血瓶 Bloodvials），并覆盖重置已亵渎标记以解锁二次深渊亵渎。"
    )

    # 预注入本地真实前/后缀权重池、逐项目标词缀精确命中率、精华与适用亵渎骨头
    if db is not None and item and item.get("category"):
        cat = item.get("category") or ""
        ilvl = int(item.get("item_level") or 82)
        sim_for_pool = copy.deepcopy(item)
        if mode in ("from_scratch", "reverse_finished"):
            sim_for_pool["rarity"] = "rare"
            sim_for_pool["prefixes"] = []
            sim_for_pool["suffixes"] = []
        pre_odds = compute_next_step_odds(db, sim_for_pool, affix_filter="前缀")
        suf_odds = compute_next_step_odds(db, sim_for_pool, affix_filter="后缀")

        pool_lines = [
            f"\n### 本地 100% 精确词缀权重与工艺快照（部位：{cat} ｜ 物等 iLvl {ilvl}）",
            f"- 剩余合法前缀池：{pre_odds.get('pool_mod_count', 0)} 条，总权重 {pre_odds.get('total_weight', 0)}",
            "  高权前缀：" + "；".join(
                f"{g['best_text']}({g['probability_pct']}%, iLvl{g['best_level']})"
                for g in (pre_odds.get("groups") or [])[:6]
            ),
            f"- 剩余合法后缀池：{suf_odds.get('pool_mod_count', 0)} 条，总权重 {suf_odds.get('total_weight', 0)}",
            "  高权后缀：" + "；".join(
                f"{g['best_text']}({g['probability_pct']}%, iLvl{g['best_level']})"
                for g in (suf_odds.get("groups") or [])[:6]
            ),
        ]

        # 逐项精确计算用户目标中每条词缀的单发命中率（区分前缀/后缀！）
        target_clauses = _extract_target_clauses(goal_text, raw_item_text)
        if target_clauses:
            clause_lines = []
            for kws in target_clauses:
                p_o = compute_next_step_odds(db, sim_for_pool, affix_filter="前缀", target_keywords=kws)
                s_o = compute_next_step_odds(db, sim_for_pool, affix_filter="后缀", target_keywords=kws)
                parts = []
                if p_o.get("target_hit_pct"):
                    parts.append(f"前缀池命中 {p_o['target_hit_pct']}%（~{p_o.get('expected_tries')}次）")
                if s_o.get("target_hit_pct"):
                    parts.append(f"后缀池命中 {s_o['target_hit_pct']}%（~{s_o.get('expected_tries')}次）")
                if parts:
                    clause_lines.append(f"  * 目标「{' '.join(kws)}」：" + " / ".join(parts))
            if clause_lines:
                pool_lines.append("- 目标词缀逐项精确概率（已扣除当前已占词缀族）：\n" + "\n".join(clause_lines))

        ess_list = get_essences_for_category(db, cat)
        if ess_list:
            perf = [e for e in ess_list if e.get("is_perfect")][:12]
            norm_e = [e for e in ess_list if not e.get("is_perfect")][:14]
            pool_lines.append("- 可用完美精华 / 13合金（稀有装移1增1，配左/右旋结晶预兆）：" + ("；".join(f"{e['name']}[{e['affix_type']}:{e['text']}]" for e in perf) if perf else "无"))
            pool_lines.append("- 代表普通/强效精华（0.3+ 仅限蓝→黄，请填准确中文名）：" + ("；".join(f"{e['name']}[{e['affix_type']}:{e['text']}]" for e in norm_e) if norm_e else "无"))
        scope = _category_bone_scope(cat)
        match_bones = [f"{c['id']}({c['name']})" for c in CRAFT_CURRENCIES if c.get("bone_scope") == scope]
        if match_bones:
            pool_lines.append("- 本部位合法亵渎骨头（只能选这里面的 bone_* ID）：" + " / ".join(match_bones))
        all_runes_cat = get_runes_for_category(db, cat)
        astrid_rune = next((r for r in all_runes_cat if "阿斯特丽德" in (r.get("name") or "") or "Astrid" in (r.get("name") or "")), None)
        runes_sample = all_runes_cat[:6]
        if astrid_rune and astrid_rune not in runes_sample:
            runes_sample = [astrid_rune] + runes_sample[:5]
        if runes_sample:
            pool_lines.append("- 本部位代表符文/灵魂核心：" + "；".join(f"{r['name']}({r['text']})" for r in runes_sample))
        if astrid_rune:
            pool_lines.append("- 双工艺解锁元符文：阿斯特丽德的创造 (Astrid's Creativity，空孔镶嵌解锁 +1 工艺词缀上限，共 2 工艺槽，未腐化/圣化前使用)")
        sections.append("\n".join(pool_lines))
    else:
        ess_list = []

    # 注入本地权威 PoE2 LLM-Wiki 做装圣经精华（含当前部位 T1 物等节点、白底起手法则、消减陷阱与术语红线）
    try:
        from server.wiki_engine import get_crafting_wiki_snippet
        cat_for_wiki = (item.get("category") or "") if item else ""
        wiki_digest = get_crafting_wiki_snippet(category=cat_for_wiki, mode=mode)
        if wiki_digest:
            # 兜底同步 Patch 1.0.0 施法武器/法器前缀改版（防止旧版汇总句与 1.0 规则冲突）
            wiki_digest = wiki_digest.replace(
                "全库单属性 +X 技能等级 100% 为后缀（唯一例外：法杖/长杖 天界合金 前缀 +魔力/+1法术）",
                "1.0.0 改版：法杖(+3全/+4单)、长杖(+4全/+5单)、法器(+1全)的 +法术技能等级与法伤总增(More)在前缀；攻击武器/权杖/项链/头/手/箭袋的 +技能等级在后缀",
            ).replace(
                "法杖/长杖 iLvl 81+（+5/+7单系后缀）",
                "法杖/长杖 iLvl 81+（1.0 前缀+3/+4与+4/+5单系法术及More法伤）",
            )
            sections.append("\n### 本地权威 PoE2 LLM-Wiki 做装圣经要点（严格遵守）\n" + wiki_digest)
    except Exception:
        pass

    # 注入 poe.ninja 全量实时市价（含点金/蜕变/增幅/富豪/崇高/混沌/剥离/破裂/工匠/全预兆/骨头/本部位精华）
    try:
        from server.poe_ninja import format_market_brief_for_crafting
        ess_names = [e["name"] for e in ess_list] if ess_list else None
        mkt_brief = format_market_brief_for_crafting(db, essence_names=ess_names)
        if mkt_brief:
            sections.append(mkt_brief)
    except Exception:
        pass

    sections.append(
        "\n### 输出格式（严格遵守，官方中文术语零差错）\n"
        "先用 2 句精简中文（≤80字）写出核心判断，随后立刻输出标准 JSON 代码块（```json ... ```，不要有注释或尾逗号）：\n"
        "```json\n"
        "{\n"
        '  "summary": "一句话核心路线与底材判断（≤45字，使用官方中文名）",\n'
        '  "worth_crafting": true,\n'
        '  "estimated_cost": "基于上方 poe.ninja 实价核算每步及总成本（如 约 0.9D / 480E）",\n'
        '  "stop_loss_tip": "明确的止损线与做装vs直买判断（≤45字）",\n'
        '  "steps": [\n'
        "    {\n"
        '      "step": 1,\n'
        '      "title": "步骤简短标题（6~14字，使用官方中文通货名）",\n'
        '      "action_id": "从下方合法 action_id=中文名 对照表精确选左侧英文 ID",\n'
        '      "action_label": "必须精确使用对照表右侧的官方中文通货名（如 点金石/高级蜕变石/高级富豪石）",\n'
        '      "omens": ["可选：从合法 omens 对照表选 0~2 个左侧 ID，禁止选 0.4 已移除的同质化预兆"],\n'
        '      "essence_name": "仅当 action_id=essence 时填精确中文精华名，否则空字符串",\n'
        '      "rune_name": "仅当 action_id=rune 时填精确中文符文名，否则空字符串",\n'
        '      "goal": "本步目标词缀或状态（≤35字）",\n'
        '      "odds_note": "引用上方真实概率/期望次数与该步预估市价（≤35字）",\n'
        '      "reason": "操作原理与预兆搭配（≤40字）",\n'
        '      "fallback": "歪了怎么补救或止损（≤35字）"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
        f"- 合法 `action_id=官方中文名` 对照表：{valid_actions_map}\n"
        f"- 合法 `omens=官方中文名` 对照表：{valid_omens_map}\n"
        "- 请给 4~5 步，每步只执行 1 个核心操作，且严格符合当前装备稀有度与槽位流转。"
    )
    return "\n".join(sections)


# 确定性官方术语清洗表（彻底兜底消除任何漏网的机翻山寨词）
_TERM_FIX_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?<!左旋)(?<!右旋)炼金石"), "点金石"),
    (re.compile(r"(?<!左旋)(?<!右旋)炼金宝珠"), "点金石"),
    (re.compile(r"雕削预兆"), "消减预兆"),
    (re.compile(r"瓦尔石"), "瓦尔宝珠"),
    (re.compile(r"分裂宝珠|分裂石|破碎宝珠"), "破裂宝珠"),
    (re.compile(r"取消石|废除石"), "剥离石"),
    (re.compile(r"王者石|皇家石"), "富豪石"),
    (re.compile(r"高贵石"), "崇高石"),
    (re.compile(r"转化石|变形石"), "蜕变石"),
]


def sanitize_poe2_terms(text: str) -> str:
    """确定性清洗 PoE2 常见机翻错误词（如 炼金石 -> 点金石、雕削预兆 -> 消减预兆）。"""
    out = text or ""
    for pat, repl in _TERM_FIX_RULES:
        out = pat.sub(repl, out)
    return out


def _clean_json_text(raw: str) -> str:
    # 去掉单行 // 注释与对象/数组末尾多余逗号，极大提高模型 JSON 解析成功率
    s = re.sub(r"//[^\n]*", "", raw)
    s = re.sub(r",\s*([}\]])", r"\1", s)
    return s.strip()


def extract_blueprint_json(raw_reply: str, category: str = "") -> dict[str, Any]:
    """从 AI 回复中容错解析结构化做装蓝图 JSON，并自动校准每步的可执行动作与骨头部位。"""
    text = raw_reply or ""
    parsed: dict[str, Any] | None = None
    for m in reversed(list(_JSON_FENCE_RE.finditer(text))):
        try:
            parsed = json.loads(_clean_json_text(m.group(1)))
            if isinstance(parsed, dict):
                break
        except Exception:
            parsed = None
    if parsed is None:
        lbrace = text.find("{")
        rbrace = text.rfind("}")
        if lbrace >= 0 and rbrace > lbrace:
            try:
                parsed = json.loads(_clean_json_text(text[lbrace : rbrace + 1]))
            except Exception:
                parsed = None

    if not isinstance(parsed, dict) or not (parsed.get("steps") or []):
        return {
            "summary": "AI 已生成做装建议，但未输出标准 JSON 蓝图（可阅读下方全文分析）。",
            "worth_crafting": True,
            "estimated_cost": "见全文分析",
            "stop_loss_tip": "按市场底材价评估止损线",
            "steps": [],
            "parsed_ok": False,
        }

    valid_actions = set(_CURR_BY_ID.keys()) | {"essence", "rune", "desecrate", "forgemark", "astrid_dual_craft"}
    _ACTION_ALIASES = {
        "forgemarks": "forgemark",
        "bloodvial": "forgemark",
        "bloodvials": "forgemark",
        "bloodmark": "forgemark",
        "sanguar_resin": "forgemark",
        "astrid": "astrid_dual_craft",
        "astrids_creativity": "astrid_dual_craft",
        "dual_craft": "astrid_dual_craft",
    }
    item_scope = _category_bone_scope(category) if category else ""
    scope_default_bone = {
        "weapon": "bone_jaw_ancient",
        "armour": "bone_rib_ancient",
        "jewellery": "bone_collar_ancient",
        "jewel": "bone_cranium_preserved",
    }

    clean_steps = []
    for idx, st in enumerate(parsed.get("steps") or [], start=1):
        if not isinstance(st, dict):
            continue
        act_id = str(st.get("action_id") or "").strip()
        if act_id.lower() in _ACTION_ALIASES:
            act_id = _ACTION_ALIASES[act_id.lower()]
        # 自动修正通用 desecrate 或选错部位的亵渎骨头
        if act_id == "desecrate" and item_scope:
            act_id = scope_default_bone.get(item_scope, "bone_jaw_ancient")
        elif act_id.startswith("bone_") and item_scope:
            c_meta = _CURR_BY_ID.get(act_id)
            if c_meta and c_meta.get("bone_scope") and c_meta["bone_scope"] != item_scope:
                tier = "ancient" if "ancient" in act_id else ("gnawed" if "gnawed" in act_id else "preserved")
                if item_scope == "jewel":
                    act_id = "bone_cranium_preserved"
                else:
                    prefix_map = {"weapon": "bone_jaw_", "armour": "bone_rib_", "jewellery": "bone_collar_"}
                    act_id = prefix_map.get(item_scope, "bone_jaw_") + tier

        omens_raw = st.get("omens") or []
        if isinstance(omens_raw, str):
            omens_raw = [omens_raw]
        clean_omens = [
            str(o).strip() for o in omens_raw
            if str(o).strip() in _OMEN_BY_ID and str(o).strip() not in ("homogen_exalt", "homogen_regal")
        ]
        omen_names = [_OMEN_BY_ID[o]["name"] for o in clean_omens]
        act_label = sanitize_poe2_terms(str(st.get("action_label") or "").strip())
        if act_id in _CURR_BY_ID:
            act_label = _CURR_BY_ID[act_id]["name"]
        elif act_id == "essence":
            act_label = sanitize_poe2_terms(st.get("essence_name") or "使用精华")
        elif act_id == "rune":
            act_label = sanitize_poe2_terms(st.get("rune_name") or "镶嵌符文")
        clean_steps.append({
            "step": int(st.get("step") or idx),
            "title": sanitize_poe2_terms(str(st.get("title") or f"步骤 {idx}").strip()),
            "action_id": act_id if act_id in valid_actions else "",
            "action_label": act_label or act_id or "手动操作",
            "executable": act_id in valid_actions,
            "omens": clean_omens,
            "omen_names": omen_names,
            "essence_name": sanitize_poe2_terms(str(st.get("essence_name") or "").strip()),
            "rune_name": sanitize_poe2_terms(str(st.get("rune_name") or "").strip()),
            "goal": sanitize_poe2_terms(str(st.get("goal") or "").strip()),
            "odds_note": sanitize_poe2_terms(str(st.get("odds_note") or "").strip()),
            "reason": sanitize_poe2_terms(str(st.get("reason") or "").strip()),
            "fallback": sanitize_poe2_terms(str(st.get("fallback") or "").strip()),
        })

    return {
        "summary": sanitize_poe2_terms(str(parsed.get("summary") or "").strip()),
        "worth_crafting": bool(parsed.get("worth_crafting", True)),
        "estimated_cost": sanitize_poe2_terms(str(parsed.get("estimated_cost") or "").strip()),
        "stop_loss_tip": sanitize_poe2_terms(str(parsed.get("stop_loss_tip") or "").strip()),
        "steps": clean_steps,
        "parsed_ok": bool(clean_steps),
    }


# ---------------------------------------------------------------------------
# Module 2: 蒙特卡洛做装期望成本计算器 (exilecrafter / POE2_HTC / Omen EV 思路)
# ---------------------------------------------------------------------------
MC_STRATEGIES: dict[str, dict[str, Any]] = {
    "alt_aug_regal": {
        "name": "强效蜕变 + 增幅蓝底找核心词",
        "desc": "白底上强效蜕变（物等下限 ≥55）+ 强效增幅，未中则换新白底重来（最稳开荒/锁词起手）",
        "min_lvl": 55,
        "sources": {"基础"},
    },
    "exalt_slam": {
        "name": "强效崇高石直拍当前胚子",
        "desc": "在仿真台当前已占词缀基础上直接用强效崇高石（物等 ≥35）拍出目标词缀",
        "min_lvl": 35,
        "sources": {"基础"},
    },
    "chaos_whittling": {
        "name": "混沌石 + 消减预兆定向循环",
        "desc": "1.0 毕业装主力洗法：每轮消耗 1 消减预兆 + 1 混沌石移除最低物等废词并重抽直到命中",
        "min_lvl": 0,
        "sources": {"基础"},
    },
    "fracture_1in4": {
        "name": "4 词缀胚子砸破裂宝珠锁目标词 (1/4)",
        "desc": "严格按 PoE2 1.0 规则（至少 4 条非渎灵词缀，1/4 概率锁定目标词），结合胚子成本算欧/中/非造价",
        "min_lvl": 0,
        "sources": {"基础"},
    },
    "abyss_desecrate_light": {
        "name": "远古颚骨 + 光明预兆循环洗渎灵 (3选1)",
        "desc": "使用深渊远古骨头（3 选 1 渎灵池，物等 ≥40），未中则用光明预兆 + 剥离石无损洗掉渎灵词缀重抽",
        "min_lvl": 40,
        "sources": {"亵渎"},
    },
    "essence_plus_slam": {
        "name": "强效精华定 1 词 + 崇高拍第 2 词",
        "desc": "先用强效精华保底锁定主词缀，再在剩余池用强效崇高石拍目标副词缀",
        "min_lvl": 35,
        "sources": {"基础"},
    },
}


def _lookup_live_craft_prices(db: ModDatabase) -> tuple[float, dict[str, float]]:
    """读取 poe.ninja 1.0 实时通货/预兆/骨头/精华单价（统一折算为崇高石 E）。"""
    div_to_ex = 120.0
    prices: dict[str, float] = {
        "exalted": 1.0,
        "greater_exalted": 3.5,
        "chaos": 2.0,
        "transmute_greater": 0.6,
        "augment_greater": 0.6,
        "regal": 1.0,
        "annul": 12.0,
        "fracturing": 240.0,
        "omen_whittling": 180.0,
        "omen_light": 45.0,
        "ancient_bone": 25.0,
        "greater_essence": 18.0,
    }
    try:
        from server.poe_ninja import load_poe_ninja_cache
        snap = load_poe_ninja_cache(db, auto_refresh=False) or {}
        rt = snap.get("rates") or {}
        if rt.get("divine_to_exalted"):
            div_to_ex = max(10.0, float(rt["divine_to_exalted"]))
        if rt.get("divine_to_chaos") and float(rt["divine_to_chaos"]) > 0:
            prices["chaos"] = round(div_to_ex / float(rt["divine_to_chaos"]), 2)
        items = snap.get("items") or []
        matchers = {
            "greater_exalted": ("greater exalted", "强效崇高"),
            "transmute_greater": ("greater orb of transmutation", "强效蜕变"),
            "augment_greater": ("greater orb of augmentation", "强效增幅"),
            "regal": ("regal orb", "富豪石"),
            "annul": ("orb of annulment", "剥离石"),
            "fracturing": ("fracturing orb", "破裂宝珠"),
            "omen_whittling": ("omen of whittling", "消减预兆"),
            "omen_light": ("omen of light", "光明预兆"),
            "ancient_bone": ("ancient jawbone", "远古颚骨"),
            "greater_essence": ("greater essence", "强效精华"),
        }
        for key, kws in matchers.items():
            for it in items:
                hay = f"{it.get('name_en', '')} {it.get('name_cn', '')}".lower()
                if any(k in hay for k in kws):
                    ex_v = float(it.get("exalted") or 0)
                    if ex_v > 0:
                        prices[key] = round(ex_v, 2)
                        break
    except Exception:
        pass
    return div_to_ex, prices


def _tier_rank_in_family(pool: list[dict]) -> dict[int, tuple[int, int]]:
    """按 (前后缀 + 词缀数值骨架) 计算池内每条词缀的真实 T 级（1 阶最高），避免火/冰/电共用 mod_family 时误排 T 级。"""
    by_skel: dict[str, list[dict]] = {}
    for m in pool:
        txt = str(m.get("text") or m.get("name") or "")
        skel = re.sub(r"\(\s*\d+(?:\.\d+)?\s*[—\-–~]\s*\d+(?:\.\d+)?\s*\)|\d+(?:\.\d+)?", "#", txt)
        skel = re.sub(r"\s+", " ", skel).strip()
        key = f"{m.get('affix_type')}:{skel}"
        by_skel.setdefault(key, []).append(m)
    out: dict[int, tuple[int, int]] = {}
    for group in by_skel.values():
        ordered = sorted(group, key=lambda x: (-int(x.get("level") or 0), -float(x.get("weight") or 0)))
        tot = len(ordered)
        for idx, m in enumerate(ordered, start=1):
            out[id(m)] = (idx, tot)
    return out


def run_monte_carlo_craft(
    db: ModDatabase,
    *,
    category: str,
    item_level: int = 82,
    current_item: dict | None = None,
    target_keywords: list[str] | None = None,
    affix_filter: str = "",
    max_tier: int = 2,
    strategy: str = "chaos_whittling",
    base_cost_ex: float = 5.0,
    trials: int = 2000,
) -> dict[str, Any]:
    """基于 PoE2 1.0 真实词缀权重池与实时物价，运行 N 次蒙特卡洛模拟，返回 P10/P50/P90 造价与通货消耗清单。"""
    import math

    strat_key = strategy if strategy in MC_STRATEGIES else "chaos_whittling"
    strat = MC_STRATEGIES[strat_key]
    trials_n = max(200, min(5000, int(trials or 2000)))
    ilvl = max(1, min(100, int(item_level or 82)))
    base_ex = max(0.0, float(base_cost_ex or 0.0))
    max_t = max(0, min(10, int(max_tier or 0)))  # 0 表示任意 T 级

    div_to_ex, prices = _lookup_live_craft_prices(db)

    # 构造模拟底材快照（alt_aug_regal 从白底开始，其余沿用当前胚子已占家族）
    if strat_key == "alt_aug_regal" or not isinstance(current_item, dict):
        sim_base = {
            "category": category,
            "item_level": ilvl,
            "rarity": "rare",
            "prefixes": [],
            "suffixes": [],
        }
    else:
        sim_base = {
            "category": current_item.get("category") or category,
            "item_level": int(current_item.get("item_level") or ilvl),
            "rarity": "rare",
            "prefixes": list(current_item.get("prefixes") or [])[:2],
            "suffixes": list(current_item.get("suffixes") or [])[:2],
        }

    # 如果当前某侧满 3 词，为混沌/消减或直拍留出 1 个评估槽位
    if len(sim_base["prefixes"]) >= 3:
        sim_base["prefixes"] = sim_base["prefixes"][:2]
    if len(sim_base["suffixes"]) >= 3:
        sim_base["suffixes"] = sim_base["suffixes"][:2]

    af = affix_filter if affix_filter in ("前缀", "后缀") else None
    pool = query_available_pool(
        db,
        sim_base,
        affix_filter=af,
        sources=strat["sources"],
        min_mod_lvl=strat["min_lvl"],
    )
    if not pool:
        return {"ok": False, "error": f"当前部位「{category}」(物等 {ilvl}) 在策略「{strat['name']}」下没有可选词缀池，请调高物等或更换部位。"}

    tier_map = _tier_rank_in_family(pool)
    kws = [k.strip() for k in (target_keywords or []) if k and k.strip()]
    if not kws and strat_key != "fracture_1in4":
        return {"ok": False, "error": "请至少输入或选择 1 个目标词缀关键词（如：+4、闪电法术、移动速度、最大生命）。"}

    # 1) 计算每条目标关键词在合法池内的精准权重与单次命中率
    def _w(m: dict) -> float:
        w = m.get("weight")
        return float(w) if isinstance(w, (int, float)) and w > 0 else 100.0

    total_weight = sum(_w(m) for m in pool)
    target_details: list[dict[str, Any]] = []
    matched_ids: set[int] = set()

    if strat_key == "fracture_1in4":
        p_hit = 0.25
        target_details.append({
            "keyword": kws[0] if kws else "指定目标词缀",
            "matched_count": 1,
            "best_tier": 1,
            "hit_weight": 250,
            "total_weight": 1000,
            "single_roll_pct": 25.0,
            "sample_text": "1.0 破裂宝珠规则：4 词缀胚子 1/4 等概率锁定目标词缀",
        })
    else:
        for kw in kws[:3]:
            tokens = [t.lower().replace("的", "") for t in re.split(r"[\s,，+]+", kw) if t]
            hits = []
            for m in pool:
                hay = f"{m.get('text', '')} {m.get('name', '')}".lower().replace("的", "")
                if all(t in hay for t in tokens):
                    t_rank, t_tot = tier_map.get(id(m), (1, 1))
                    if max_t == 0 or t_rank <= max_t:
                        hits.append((m, t_rank, t_tot))
            hit_w = sum(_w(x[0]) for x in hits)
            for x in hits:
                matched_ids.add(id(x[0]))
            best_m = hits[0][0] if hits else None
            target_details.append({
                "keyword": kw,
                "matched_count": len(hits),
                "best_tier": min((x[1] for x in hits), default=0),
                "hit_weight": round(hit_w, 1),
                "total_weight": round(total_weight, 1),
                "single_roll_pct": round((hit_w / total_weight) * 100.0, 3) if total_weight > 0 else 0.0,
                "sample_text": best_m.get("text", "") if best_m else "当前物等/T级下未命中，请放宽 T 级或检查词缀名",
            })

        if any(td["matched_count"] == 0 for td in target_details):
            missing = "、".join(td["keyword"] for td in target_details if td["matched_count"] == 0)
            return {
                "ok": False,
                "error": f"关键词「{missing}」在 {category}（物等 {ilvl}，最高 T{max_t or '任意'}）池中未匹配到合法词缀，请放宽 T 级限制或换用常见词条名。",
                "target_details": target_details,
            }

        # 精确单次尝试命中概率计算
        if strat_key == "abyss_desecrate_light":
            # 深渊骨头为 3 选 1 无放回抽样：1 - (1-p)^3 近似
            p1 = sum(_w(m) for m in pool if id(m) in matched_ids) / total_weight
            p_hit = min(0.999, 1.0 - (1.0 - p1) ** 3)
        elif strat_key == "alt_aug_regal" and len(target_details) >= 2:
            # 双目标同时命中：第 1 条在全池，第 2 条在剩余池
            p_a = target_details[0]["hit_weight"] / total_weight
            p_b = target_details[1]["hit_weight"] / max(1.0, total_weight - target_details[0]["hit_weight"])
            p_hit = min(0.999, p_a * p_b * 2.0)  # 蜕变+增幅可任意顺序命中
        elif strat_key == "alt_aug_regal":
            # 单目标在蜕变 + 增幅 2 抽中任意 1 抽命中
            p1 = target_details[0]["hit_weight"] / total_weight
            p_hit = min(0.999, 1.0 - (1.0 - p1) ** 2)
        else:
            # 单步抽样（直拍 / 消减循环 / 精华后直拍）：取全部目标合集或独立乘积
            if len(target_details) == 1:
                p_hit = min(0.999, target_details[0]["hit_weight"] / total_weight)
            else:
                # 多目标同池联合概率
                p_prod = 1.0
                for td in target_details:
                    p_prod *= max(1e-6, td["hit_weight"] / total_weight)
                p_hit = min(0.999, p_prod)

    p_hit = max(1e-5, min(0.999, p_hit))

    # 2) 每轮通货消耗成本表（联动实时物价）
    if strat_key == "alt_aug_regal":
        step_items = [
            ("底材/白底损耗", 1.0, base_ex),
            ("强效蜕变石", 1.0, prices["transmute_greater"]),
            ("强效增幅石", 1.0, prices["augment_greater"]),
        ]
    elif strat_key == "exalt_slam":
        step_items = [
            ("强效崇高石", 1.0, prices["greater_exalted"]),
            ("底材/前置损耗", 1.0, base_ex),
        ]
    elif strat_key == "chaos_whittling":
        step_items = [
            ("消减预兆", 1.0, prices["omen_whittling"]),
            ("混沌石", 1.0, prices["chaos"]),
        ]
    elif strat_key == "fracture_1in4":
        step_items = [
            ("破裂宝珠", 1.0, prices["fracturing"]),
            ("4 词缀半成品底材", 1.0, max(base_ex, 5.0)),
        ]
    elif strat_key == "abyss_desecrate_light":
        step_items = [
            ("远古亵渎骨头", 1.0, prices["ancient_bone"]),
            ("光明预兆（未中重置）", 0.9, prices["omen_light"]),
            ("剥离石（配合光明预兆）", 0.9, prices["annul"]),
        ]
    else:  # essence_plus_slam
        step_items = [
            ("强效精华", 1.0, prices["greater_essence"]),
            ("强效崇高石", 1.0, prices["greater_exalted"]),
            ("底材损耗", 1.0, base_ex),
        ]

    cost_per_try_ex = sum(qty * unit_p for _, qty, unit_p in step_items)
    # 一次性初始底材费（消减预兆/光明预兆循环不炸底材，仅计一次）
    one_time_base_ex = base_ex if strat_key in ("chaos_whittling", "abyss_desecrate_light") else 0.0

    # 3) 运行 N 次蒙特卡洛模拟（逆变换几何分布抽样，毫秒级跑完 2,000~5,000 轮）
    rng = random.Random(int(ilvl * 131 + len(category) * 17 + round(p_hit * 1e6)))
    log1mp = math.log(max(1e-12, 1.0 - p_hit))
    sim_tries: list[int] = []
    for _ in range(trials_n):
        u = max(1e-12, 1.0 - rng.random())
        k = int(math.floor(math.log(u) / log1mp)) + 1
        sim_tries.append(min(k, 50000))
    sim_tries.sort()

    def _pct_idx(arr: list[int], q: float) -> int:
        idx = min(len(arr) - 1, max(0, int(len(arr) * q)))
        return arr[idx]

    p10_t = _pct_idx(sim_tries, 0.10)
    p50_t = _pct_idx(sim_tries, 0.50)
    p90_t = _pct_idx(sim_tries, 0.90)
    avg_t = round(sum(sim_tries) / len(sim_tries), 1)

    def _cost_ex(tries_cnt: float) -> float:
        return round(one_time_base_ex + tries_cnt * cost_per_try_ex, 1)

    c_p10, c_p50, c_p90, c_avg = _cost_ex(p10_t), _cost_ex(p50_t), _cost_ex(p90_t), _cost_ex(avg_t)

    # 构造 8 档分布直方图（截断到 P95 避免长尾压扁柱图）
    cap_hi = max(1, _pct_idx(sim_tries, 0.95))
    buckets = 8
    step_sz = max(1.0, cap_hi / buckets)
    hist = []
    for bi in range(buckets):
        lo = int(bi * step_sz) + 1
        hi = int((bi + 1) * step_sz) if bi < buckets - 1 else sim_tries[-1]
        cnt = sum(1 for x in sim_tries if (x >= lo and (bi == buckets - 1 or x <= hi)))
        hist.append({
            "label": f"{lo}–{hi}次" if bi < buckets - 1 else f"{lo}+次",
            "count": cnt,
            "pct": round(cnt / trials_n * 100.0, 1),
            "cost_mid_ex": _cost_ex((lo + min(hi, cap_hi)) / 2.0),
        })

    breakdown = [
        {
            "name": name,
            "unit_ex": round(unit_p, 2),
            "qty_p50": round(qty * p50_t, 1),
            "cost_p50_ex": round(qty * unit_p * p50_t, 1),
        }
        for name, qty, unit_p in step_items
        if unit_p > 0
    ]
    if one_time_base_ex > 0:
        breakdown.insert(0, {"name": "初始半成品底材（仅一次）", "unit_ex": round(one_time_base_ex, 1), "qty_p50": 1, "cost_p50_ex": round(one_time_base_ex, 1)})

    return {
        "ok": True,
        "strategy": strat_key,
        "strategy_name": strat["name"],
        "strategy_desc": strat["desc"],
        "category": category,
        "item_level": ilvl,
        "trials": trials_n,
        "divine_to_exalted": round(div_to_ex, 1),
        "hit_prob_per_try_pct": round(p_hit * 100.0, 3),
        "tries": {"p10": p10_t, "p50": p50_t, "p90": p90_t, "avg": avg_t},
        "cost_ex": {"p10": c_p10, "p50": c_p50, "p90": c_p90, "avg": c_avg, "per_try": round(cost_per_try_ex, 2)},
        "cost_div": {
            "p10": round(c_p10 / div_to_ex, 2),
            "p50": round(c_p50 / div_to_ex, 2),
            "p90": round(c_p90 / div_to_ex, 2),
            "avg": round(c_avg / div_to_ex, 2),
        },
        "target_details": target_details,
        "currency_breakdown": breakdown,
        "histogram": hist,
        "stop_loss_advice": (
            f"中位造价约 {c_p50} E（≈ {round(c_p50 / div_to_ex, 2)} D），非酋 90% 止损线为 {c_p90} E（≈ {round(c_p90 / div_to_ex, 2)} D）。"
            f"若市集同类成品低于 {round(c_p50 * 0.85, 1)} E，建议直接购买成品更划算！"
        ),
    }
