"""流放实验室 v1.5 · 智能多档组合查价、假挂单去噪、三档定价、做装胚子潜力与异界词缀预警引擎。

设计原则：
1. 纯本地毫秒级词缀打分与组合拆分，零额外外部依赖，可在无游戏环境下完整单元测试。
2. 自适应解析官方 Trade2 X-Rate-Limit-Ip 响应头，防止多档查询触发 429 限流。
3. 自动识别钓鱼压价单（同卖家压价 / 离群低价 / 超 48h 假挂单），产出真实成交参考价与三档卖货定价标签。
"""
from __future__ import annotations

import math
import re
import statistics
import threading
import time
from datetime import datetime, timezone
from typing import Any

# 攻击武器 Trade2 类别（启用总秒伤 DPS 优先）
ATTACK_WEAPON_CATS = frozenset({
    "weapon.bow", "weapon.crossbow", "weapon.spear", "weapon.warstaff",
    "weapon.claw", "weapon.dagger", "weapon.onesword", "weapon.oneaxe",
    "weapon.onemace", "weapon.flail", "weapon.twosword", "weapon.twoaxe",
    "weapon.twomace",
})

# 顶级技能等级 Stat ID 后缀白名单（跨简中/繁中/英文与补丁措辞，100% 免疫文案差异）
_S_TIER_SKILL_STAT_SUFFIXES = frozenset({
    "stat_9187492",     # +Level of all Melee Skills
    "stat_1202301673",  # +Level of all Projectile Skills
    "stat_124131830",   # +Level of all Spell Skills
    "stat_2162097452",  # +Level of all Minion Skills
    "stat_3035140377",  # +Level of all Attack Skills
    "stat_4283407333",  # +Level of all Skills
    "stat_2901213448",  # +Level of all Elemental Skills
    "stat_599749213",   # +Level of all Fire Skills
    "stat_1078455967",  # +Level of all Cold Skills
    "stat_1147690586",  # +Level of all Lightning Skills
    "stat_591105508",   # +Level of all Fire Spell Skills
    "stat_2254480358",  # +Level of all Cold Spell Skills
    "stat_1545858329",  # +Level of all Lightning Spell Skills
    "stat_4226189338",  # +Level of all Chaos Spell Skills
    "stat_1600707273",  # +Level of all Physical Spell Skills
    "stat_493812998",   # +Level of all Skills with an Intelligence requirement
    "stat_146924886",   # +Level of all Skills with a Dexterity requirement
    "stat_2339012908",  # +Level of all Skills with a Strength requirement
})
_FLAT_ATTACK_STAT_SUFFIXES = frozenset({
    "stat_3032590688",  # Adds # to # Physical Damage to Attacks
    "stat_1573130764",  # Adds # to # Fire Damage to Attacks
    "stat_4067062424",  # Adds # to # Cold Damage to Attacks
    "stat_1754445556",  # Adds # to # Lightning Damage to Attacks
    "stat_674553446",   # Adds # to # Chaos Damage to Attacks
})
_CHARM_SLOT_STAT_SUFFIXES = frozenset({
    "stat_2582079000",  # Has # Charm Slot
    "stat_1416292992",  # Has # Charm Slot
    "stat_554899692",   # # Charm Slot (Global)
})

# 高价值关键词加权表（简中/繁中/英文三语，匹配 PoE2 1.0 真实经济）
_HIGH_VALUE_PATTERNS: list[tuple[int, tuple[str, ...]]] = [
    (72, (
        "所有技能", "全部技能", "all skill", "技能等级", "技能的等级", "技能宝石等级",
        "投射物技能", "projectile skills", "法术技能", "spell skills",
        "近战技能", "melee skills", "召唤物技能", "召唤生物技能", "minion skills",
        "攻击技能", "attack skills", "元素技能", "elemental skills", "level of all",
    )),
    (46, ("移动速度", "movement speed")),
    (44, ("额外发射", "additional arrow", "additional projectile", "精魂", "spirit", "咒符栏", "护符栏", "charm slot")),
    (38, (
        "攻击速度", "attack speed", "施法速度", "cast speed",
        "暴击几率", "暴击率", "critical hit chance", "暴击伤害", "critical damage bonus",
        "攻击附加", "damage to attacks", "额外伤害为", "as extra", "获得相当于",
    )),
    (30, ("所有元素抗性", "全元素抗性", "all elemental resistances", "混沌抗性", "chaos resistance")),
    (26, ("最大生命", "生命上限", "maximum life", "最大能量护盾", "能量护盾上限", "maximum energy shield", "能量护盾提高", "increased energy shield")),
    (24, ("法术伤害", "spell damage", "元素伤害", "elemental damage with attacks", "物理伤害提高", "increased physical damage", "物品稀有度", "rarity of items")),
    (22, ("allies in your presence", "在场的友军", "存在范围中的友方", "召唤物伤害", "召唤生物伤害", "minion damage")),
    (20, ("火焰抗性", "fire resistance", "冰霜抗性", "冰冷抗性", "cold resistance", "闪电抗性", "lightning resistance", "魔力回复", "mana regeneration", "最大魔力", "魔力上限", "maximum mana")),
    (16, ("闪避值", "evasion rating", "护甲", "armour", "力量", "strength", "敏捷", "dexterity", "智慧", "intelligence", "所有属性", "全属性", "all attributes", "偏转", "deflect")),
]

_LOW_VALUE_PATTERNS: tuple[str, ...] = (
    "照亮范围", "light radius", "荆棘", "thorns", "反伤", "眩晕门槛", "stun threshold",
    "属性需求", "attribute requirements", "被击杀时回复", "life on kill", "mana on kill",
    "药剂充能", "flask charges", "格挡恢复", "block recovery",
)

# PoE2 1.0 先驱碑牌（石板）专属高价值词缀评分表（中/英/繁三语，按真实市集溢价分级）
_TABLET_HIGH_VALUE_PATTERNS: list[tuple[int, tuple[str, ...]]] = [
    (95, (
        "quantity of items found", "获取物品的数量", "掉落的物品数量", "找到的物品数量",
        "物品数量提高", "物品數量提高",
    )),
    (85, (
        "logbook", "探险日志", "先祖秘藏日志", "探險日誌",
        "runic monsters are duplicated", "runic monsters in your maps are duplicated", "符文怪物被复制", "符文怪物被複製",
        "chance to be omens", "预兆", "預兆",
        "twice as many times", "次数变为两倍", "次數變為雙倍",
        "cost no tribute", "不消耗贡品", "不消耗貢禮",
        "rerolling favours an additional time", "额外重置恩典一次", "額外重骰一次",
        "additional breach", "three additional breaches", "额外的裂隙", "額外的裂痕", "三个额外的裂隙", "額外三個裂痕",
        "area level", "monster level", "区域等级", "區域等級", "怪物等级", "怪物等級",
        "radiant", "adds irradiation", "增加能量辐照",
        "never dissipates", "永不消散",
        "additional abyss", "four additional abysses", "额外的深渊", "额外包含一个深渊", "额外包含四个深渊",
        "額外一道深淵", "額外四道深淵", "額外4道深淵",
    )),
    (78, (
        "boss encased in ice", "bosses encased in ice", "被坚冰包裹的首领", "冰封首领", "被堅冰包裹的頭目",
        "number of rare monsters", "rare monsters", "稀有怪物",
        "surpassing chance to have an additional modifier", "满溢几率获得一条额外词缀", "滿溢機率獲得一條額外詞綴",
        "quantity of items dropped by map bosses", "地图首领掉落的物品数量", "地圖頭目的掉落物品數量",
        "abyss pits", "twice as likely to have rewards", "深渊巨坑", "深淵坑洞",
        "overrun by the abyssal", "被深渊侵占", "被深淵佔據", "abyssal depths", "绝望深渊", "無盡深淵",
        "wombgift", "孕育赠礼", "胎贈",
        "vaal relic", "瓦尔遗物", "瓦爾遺物",
        "buried strongbox", "埋藏的保险箱", "埋藏的保險箱",
        "verisium sentry", "verisium sentries", "维金哨兵", "維金哨兵",
        "runic monster", "符文怪物",
        "increased monster density", "裂隙中的怪物群落规模", "裂痕的怪物群大小",
    )),
    (70, (
        "pack size", "怪物群规模", "怪物群落规模", "怪物群大小",
        "desecrated currency", "渎灵通货", "亵渎通货", "褻瀆通貨",
        "mirror shard", "破溃之镜碎片", "裂鏡碎片", "裂镜碎片",
        "simulacrum splinter", "梦魇拟像裂片", "拟像碎片", "幻像斷片",
        "breach splinter", "裂隙碎片", "裂痕裂片",
        "hiveblood", "虫巢之血", "巢裔之血",
        "rerolling favours", "deferring favours", "重置恩典", "延时恩典", "重骰", "延遲的恩惠",
    )),
    (55, (
        "rarity of items", "物品稀有度",
        "shrine", "神龛", "神殿",
        "strongbox", "保险箱", "保險箱", "rare chest", "稀有宝箱",
        "vaal beacon", "瓦尔灯塔", "瓦爾烽塔",
        "essence", "精华", "精髓",
        "azmeri", "阿兹莫里",
        "rogue exile", "盗贼流放者", "盜賊流亡者",
        "artifact", "先祖秘藏神器", "文物",
        "abysses", "abyssal", "深渊", "深淵",
        "delirium", "delirious", "惊悸迷雾", "譫妄",
        "clasped hand", "紧握之手", "breach hive", "裂隙巢穴",
    )),
    (30, (
        "waystone", "引路石", "換界石", "magic monster", "魔法怪物",
        "gold found", "金币", "金幣", "experience", "经验", "經驗",
        "explosive", "炸药", "remnant", "残骸", "维金", "verisium",
    )),
]

_TABLET_SUB_QTY_HINTS: tuple[str, ...] = (
    "map boss", "首领", "頭目", "waystone", "引路石", "換界石",
    "splinter", "裂片", "碎片", "artifact", "神器", "文物",
    "wombgift", "孕育赠礼", "胎贈", "hiveblood", "虫巢之血", "巢裔之血",
    "logbook", "日志", "日誌", "gold", "金币", "金幣",
)

# 异界引路石 / 石板危险词缀 & 高收益词缀规则
_MAP_HAZARD_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("danger", "无法回复生命/魔力", ("cannot regenerate", "无法回复", "无法再生", "不能回复")),
    ("danger", "玩家最大抗性降低", ("maximum player resistances", "玩家最大抗性", "抗性上限降低", "最大元素抗性")),
    ("danger", "怪物元素抗性穿透", ("penetrates", "穿透元素抗性", "伤害穿透")),
    ("danger", "怪物高额暴击与爆伤", ("critical hit chance", "critical damage", "怪物暴击", "额外暴击")),
    ("danger", "生命/护盾回复速度总降", ("less recovery rate", "回复速度总降", "恢复速度降低")),
    ("warn", "护甲/闪避/护盾防御总降", ("less armour", "less evasion", "less energy shield", "护甲总降", "闪避总降", "能量护盾总降")),
    ("warn", "诅咒：元素要害 / 时空锁链", ("elemental weakness", "temporal chains", "元素要害", "时空锁链")),
    ("warn", "异常伤害地面（点燃/感电/冰缓）", ("patches of burning", "patches of shocked", "patches of chilled", "点燃地面", "感电地面", "冰缓地面")),
    ("warn", "怪物额外元素/混沌伤害", ("as extra", "额外火焰伤害", "额外冰霜伤害", "额外闪电伤害", "额外混沌伤害", "获得额外")),
    ("warn", "怪物加速 / 狂暴", ("increased monster attack", "monster movement speed", "怪物攻击速度", "怪物移动速度")),
]

_MAP_JUICE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("高物品稀有度", ("rarity of items found", "物品稀有度提高")),
    ("高物品数量", ("quantity of items found", "物品数量提高")),
    ("高怪物群规模", ("pack size", "怪物群规模")),
    ("高稀有怪物群", ("number of rare monsters", "稀有怪物数量", "稀有怪物")),
    ("裂隙/仪式/惊悸加成", ("breach", "ritual", "delirium", "delirious", "裂隙", "仪式", "惊悸", "亢奋")),
    ("高引路石掉落率", ("waystones found", "引路石掉落", "换界石掉落")),
]


class TradeRateLimiter:
    """线程安全的官方 Trade2 令牌桶节流器：解析 X-Rate-Limit-Ip 防止多档并发查价触发 429。"""

    def __init__(self, min_interval: float = 0.55):
        self._lock = threading.Lock()
        self._min_interval = min_interval
        self._next_allowed: dict[str, float] = {}

    def wait_slot(self, host_key: str) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                nxt = self._next_allowed.get(host_key, 0.0)
                if now >= nxt:
                    self._next_allowed[host_key] = now + self._min_interval
                    return
                sleep_for = min(2.5, nxt - now)
            time.sleep(max(0.05, sleep_for))

    def observe_headers(self, host_key: str, headers: Any) -> None:
        """解析 GGG / Tencent 官方 X-Rate-Limit-Ip & X-Rate-Limit-Ip-State 响应头动态减速。"""
        if not headers:
            return
        try:
            lim_raw = headers.get("X-Rate-Limit-Ip") or headers.get("x-rate-limit-ip") or ""
            st_raw = headers.get("X-Rate-Limit-Ip-State") or headers.get("x-rate-limit-ip-state") or ""
            if not lim_raw or not st_raw:
                return
            lim_rules = [p.split(":") for p in str(lim_raw).split(",") if ":" in p]
            st_rules = [p.split(":") for p in str(st_raw).split(",") if ":" in p]
            extra_delay = 0.0
            for l_parts, s_parts in zip(lim_rules, st_rules):
                max_hits = int(l_parts[0])
                period = int(l_parts[1])
                cur_hits = int(s_parts[0])
                cur_penalty = int(s_parts[2]) if len(s_parts) >= 3 else 0
                if cur_penalty > 0:
                    extra_delay = max(extra_delay, float(cur_penalty) + 0.5)
                elif max_hits > 0 and cur_hits >= max_hits - 1:
                    # 即将触顶，自动礼貌降速避免吃 60s 惩罚
                    extra_delay = max(extra_delay, min(3.5, max(1.2, period / max(1, max_hits))))
            if extra_delay > 0:
                with self._lock:
                    self._next_allowed[host_key] = max(
                        self._next_allowed.get(host_key, 0.0),
                        time.monotonic() + extra_delay,
                    )
        except Exception:
            pass

    def observe_429(self, host_key: str, retry_after: Any = None) -> None:
        wait_s = 6.0
        try:
            if retry_after is not None and str(retry_after).strip().isdigit():
                wait_s = max(2.0, min(60.0, float(int(str(retry_after).strip()))))
        except Exception:
            pass
        with self._lock:
            self._next_allowed[host_key] = max(
                self._next_allowed.get(host_key, 0.0),
                time.monotonic() + wait_s,
            )


def _mod_short_label(m: dict[str, Any]) -> str:
    txt = str(m.get("zh") or m.get("raw") or "").strip()
    txt = re.sub(r"\s+", " ", txt)
    if len(txt) > 14:
        txt = txt[:13] + "…"
    badge = str(m.get("tier_badge") or "").strip()
    return f"{badge}{txt}" if badge else txt


def _stat_id_suffix(stat_id: Any) -> str:
    s = str(stat_id or "").strip().lower()
    if "." in s:
        s = s.split(".", 1)[1]
    if "|" in s:
        s = s.split("|", 1)[0]
    return s


def _is_skill_level_mod(m: dict[str, Any], blob: str) -> bool:
    suf = _stat_id_suffix(m.get("stat_id"))
    if suf in _S_TIER_SKILL_STAT_SUFFIXES or suf == "stat_448592698":
        return True
    return any(
        k in blob
        for k in (
            "技能等级", "技能的等级", "技能宝石等级", "level of all",
            "melee skills", "projectile skills", "spell skills",
            "minion skills", "attack skills", "elemental skills",
        )
    )


def score_item_mods(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """为装备每条显性词缀打价值分 (0~150) 与等级 (S/A/B/C)，并原位写回 parsed['explicits']。"""
    cat = str(parsed.get("trade2_category") or "").lower()
    is_tablet = cat == "map.tablet"
    is_boots = "boots" in cat
    is_gloves = "gloves" in cat
    is_helmet = "helmet" in cat
    is_chest = "chest" in cat
    is_amulet = "amulet" in cat
    is_ring = "ring" in cat
    is_belt = "belt" in cat
    is_quiver = "quiver" in cat
    is_focus = "focus" in cat
    is_weapon_or_focus = cat.startswith("weapon.") or is_focus or is_quiver
    is_attack_wep = cat in ATTACK_WEAPON_CATS
    local_stats = parsed.get("local_stats") or {}
    has_wep_dps = bool(is_attack_wep and float(local_stats.get("total_dps") or 0) >= 60)
    has_panel_es = bool(cat.startswith("armour.") and cat != "armour.quiver" and float(local_stats.get("energy_shield") or 0) >= 250)
    has_panel_ev = bool(cat.startswith("armour.") and cat != "armour.quiver" and float(local_stats.get("evasion") or 0) >= 700)
    has_panel_ar = bool(cat.startswith("armour.") and cat != "armour.quiver" and float(local_stats.get("armour") or 0) >= 700)
    has_panel_spirit = bool(cat == "weapon.sceptre" and float(local_stats.get("spirit") or 0) >= 120)

    scored: list[dict[str, Any]] = []
    for m in (parsed.get("explicits") or []):
        blob = f"{m.get('raw') or ''} {m.get('zh') or ''}".lower()
        score = 18

        if is_tablet:
            m["is_tablet_mod"] = True
            if m.get("stat_id") == "pseudo.pseudo_number_of_uses_remaining":
                m["value_score"] = 0
                m["value_grade"] = "C"
                m["is_wep_local_dmg"] = False
                m["is_panel_covered"] = False
                scored.append(m)
                continue
            is_sub_qty = any(k in blob for k in _TABLET_SUB_QTY_HINTS)
            kw_best = 0
            for pts, kws in _TABLET_HIGH_VALUE_PATTERNS:
                if pts == 95 and is_sub_qty:
                    continue
                if any(k in blob for k in kws):
                    kw_best = max(kw_best, pts)
            score += kw_best
            kind = str(m.get("kind") or "explicit")
            if kind == "fractured":
                score += 20
            elif kind == "desecrated":
                score += 8
            score = max(0, min(150, int(score)))
            if score >= 85:
                grade = "S"
            elif score >= 58:
                grade = "A"
            elif score >= 34:
                grade = "B"
            else:
                grade = "C"
            m["value_score"] = score
            m["value_grade"] = grade
            m["is_wep_local_dmg"] = False
            m["is_panel_covered"] = False
            scored.append(m)
            continue

        # 1) 关键词 + 规范 Stat ID 价值加权
        suf = _stat_id_suffix(m.get("stat_id"))
        is_skill_lvl = _is_skill_level_mod(m, blob)
        is_flat_atk = (suf in _FLAT_ATTACK_STAT_SUFFIXES) or any(
            k in blob for k in ("攻击附加", "damage to attacks", "物理攻击伤害", "火焰攻击伤害", "冰霜攻击伤害", "闪电攻击伤害", "混沌攻击伤害")
        )
        is_charm_slot = (suf in _CHARM_SLOT_STAT_SUFFIXES) or any(k in blob for k in ("咒符栏", "护符栏", "charm slot"))

        kw_best = 0
        for pts, kws in _HIGH_VALUE_PATTERNS:
            if any(k in blob for k in kws):
                kw_best = max(kw_best, pts)
        if is_skill_lvl:
            kw_best = max(kw_best, 72)
        if is_flat_atk:
            kw_best = max(kw_best, 38)
        if is_charm_slot:
            kw_best = max(kw_best, 44)
        score += kw_best

        # 部位专属加权（PoE2 1.0 各部位核心溢价词条稳居 S 级第一顺位）
        if is_boots and any(k in blob for k in ("移动速度", "movement speed")):
            score += 28
        if is_gloves:
            if is_skill_lvl:
                score += 26
            elif is_flat_atk or any(k in blob for k in ("攻击速度", "attack speed", "暴击伤害", "critical damage bonus", "额外伤害为", "as extra")):
                score += 14
        if is_amulet:
            if is_skill_lvl:
                score += 26
            elif any(k in blob for k in ("精魂", "spirit")):
                score += 22
            elif any(k in blob for k in ("物品稀有度", "rarity of items", "暴击", "critical")):
                score += 10
        if is_helmet:
            if is_skill_lvl:
                score += 26
            elif any(k in blob for k in ("精魂", "spirit")):
                score += 18
            elif any(k in blob for k in ("物品稀有度", "rarity of items")):
                score += 14
        if is_weapon_or_focus:
            if is_skill_lvl:
                score += 26
            elif any(k in blob for k in ("额外发射", "additional arrow", "additional projectile")):
                score += 24
            elif is_quiver and is_flat_atk:
                score += 14
        if is_ring:
            if is_flat_atk:
                score += 16
            elif any(k in blob for k in ("物品稀有度", "rarity of items")):
                score += 14
            elif any(k in blob for k in ("攻击速度", "attack speed", "施法速度", "cast speed", "所有元素抗性", "全元素抗性", "all elemental resistances", "混沌抗性", "chaos resistance")):
                score += 10
        if is_belt and is_charm_slot:
            score += 28
        if is_chest and any(k in blob for k in ("精魂", "spirit")):
            score += 24
        if any(k in blob for k in _LOW_VALUE_PATTERNS):
            score -= 26

        # 2) T 阶加成（T1 最高，T8 最低）
        t_num = m.get("tier")
        if isinstance(t_num, int) and t_num > 0:
            if t_num == 1:
                score += 36
            elif t_num == 2:
                score += 27
            elif t_num == 3:
                score += 18
            elif t_num == 4:
                score += 10
            elif t_num == 5:
                score += 4
            else:
                score -= 2
        elif m.get("default_checked"):
            score += 18

        # 3) 破碎 / 亵渎词缀特殊溢价
        kind = str(m.get("kind") or "explicit")
        if kind == "fractured":
            score += 28
        elif kind == "desecrated":
            score += 10

        # 攻击武器若已带总 DPS 过滤，压低纯本地点伤/物理%的独立筛选分，避免与总 DPS 双重叠加导致 0 挂单
        is_wep_local_dmg = has_wep_dps and any(
            k in blob for k in ("附加", "adds ", "物理伤害提高", "increased physical damage", "命中值", "accuracy")
        )
        # 高防御面板护甲 / 高精魂权杖若已带 equipment_filters，压低已被面板体现的纯本地防具/精魂%词缀
        is_panel_covered = (
            (has_panel_es and any(k in blob for k in ("energy shield", "能量护盾")))
            or (has_panel_ev and any(k in blob for k in ("evasion", "闪避")))
            or (has_panel_ar and any(k in blob for k in ("armour", "护甲")))
            or (has_panel_spirit and any(k in blob for k in ("increased spirit", "精魂提高", "增加#%精魂")))
        )
        if is_wep_local_dmg:
            score = max(5, score - 42)
        elif is_panel_covered:
            score = max(12, score - 24)

        score = max(0, min(150, int(score)))
        if score >= 85:
            grade = "S"
        elif score >= 58:
            grade = "A"
        elif score >= 34:
            grade = "B"
        else:
            grade = "C"

        m["value_score"] = score
        m["value_grade"] = grade
        m["is_wep_local_dmg"] = is_wep_local_dmg
        m["is_panel_covered"] = is_panel_covered
        scored.append(m)

    scored.sort(key=lambda x: (int(bool(x.get("stat_id"))), int(x.get("value_score") or 0)), reverse=True)
    return scored


def _tablet_bound_value(pos_v: float) -> int | float:
    """PoE2 1.0 碑牌词缀窄公差下限：<=3 精确、4..15 减 1（7%数量->6%而非5%）、>15 按 88%。"""
    if float(pos_v).is_integer():
        iv = int(pos_v)
        if iv <= 3:
            return iv
        if iv <= 15:
            return max(1, iv - 1)
        return int(math.floor(iv * 0.88))
    if pos_v <= 3:
        return round(pos_v, 2)
    if pos_v <= 15:
        return round(max(0.5, pos_v - 1.0), 1)
    return int(math.floor(pos_v * 0.88))


def _to_stat_filter(m: dict[str, Any], roll_ratio: float = 0.85, *, cat: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {"stat_id": m["stat_id"]}
    is_tablet = (str(cat or "").lower() == "map.tablet") or bool(m.get("is_tablet_mod"))
    rv = m.get("roll_val")
    if is_tablet and rv is not None:
        try:
            v = float(rv)
            if m.get("inverted"):
                out["max"] = -_tablet_bound_value(abs(v))
                return out
            if v < 0:
                out["max"] = -_tablet_bound_value(abs(v))
                return out
            out["min"] = _tablet_bound_value(v)
            return out
        except Exception:
            pass
    if m.get("max_val") is not None:
        try:
            mv = float(m["max_val"])
            out["max"] = int(mv) if mv.is_integer() else round(mv, 2)
            return out
        except Exception:
            pass
    if rv is not None:
        try:
            v = float(rv)
            if m.get("inverted"):
                pos_v = abs(v)
                adj = pos_v * roll_ratio
                out["max"] = -(int(math.floor(adj)) if pos_v >= 10 else round(adj, 1))
                return out
            # 技能等级 (+1/+2/+3) 或护符栏/额外箭矢等极小整数保持原值，不乘 0.85 向下变松导致失真
            blob = f"{m.get('raw') or ''} {m.get('zh') or ''}".lower()
            if _is_skill_level_mod(m, blob) or any(k in blob for k in ("额外发射", "additional arrow", "咒符栏", "护符栏", "charm slot")) or (0 < v <= 4 and float(v).is_integer()):
                out["min"] = int(v) if float(v).is_integer() else round(v, 1)
            else:
                adj = v * roll_ratio
                out["min"] = int(math.floor(adj)) if abs(v) >= 10 else round(adj, 1)
        except Exception:
            if m.get("min_val") is not None:
                out["min"] = m["min_val"]
    elif m.get("min_val") is not None:
        out["min"] = m["min_val"]
    return out


def build_tier_brackets(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """自动拆出 2~3 档由严到宽的词缀组合（精准全核态 / 核心双轴价 / 单核胚子保底），支持武器 DPS、防具/权杖面板、引路石 4 维收益、以及稀有与魔法先驱碑牌多档查价。"""
    if not parsed:
        return []
    cat = str(parsed.get("trade2_category") or "").lower()
    rarity = str(parsed.get("rarity") or "")
    is_tablet = cat == "map.tablet"
    is_waystone = cat == "map.waystone"
    if is_waystone:
        ws = parsed.get("waystone_stats") or {}
        ws_tier = int(parsed.get("waystone_tier") or 0)
        auto_ws_raw = parsed.get("auto_waystone_filters")
        if isinstance(auto_ws_raw, dict):
            auto_ws: dict[str, int] = {k: int(v) for k, v in auto_ws_raw.items() if v and int(v) > 0}
        else:
            auto_ws = {}
            w_iir = int(ws.get("iir") or 0)
            w_pack = int(ws.get("packsize") or 0)
            w_rare = int(ws.get("rare_monsters") or 0)
            w_drop = int(ws.get("drop_chance") or 0)
            if w_iir >= 20:
                auto_ws["map_iir"] = max(15, int(math.floor(w_iir * 0.85)))
            if w_pack >= 15:
                auto_ws["map_packsize"] = max(10, int(math.floor(w_pack * 0.85)))
            if w_rare >= 15:
                auto_ws["map_rare_monsters"] = max(10, int(math.floor(w_rare * 0.85)))
            if w_drop >= 150 or (not auto_ws and w_drop >= 80):
                auto_ws["map_bonus"] = int(math.floor(w_drop * 0.85))

        if not auto_ws:
            return []

        ws_label_names = {
            "map_iir": "稀有度",
            "map_packsize": "群规模",
            "map_rare_monsters": "怪稀有",
            "map_bonus": "掉率",
            "map_magic_monsters": "效能",
            "map_revives": "复活",
        }
        ws_prio = ("map_iir", "map_rare_monsters", "map_packsize", "map_bonus", "map_magic_monsters", "map_revives")
        ws_raw_map = {
            "map_iir": int(ws.get("iir") or 0),
            "map_rare_monsters": int(ws.get("rare_monsters") or 0),
            "map_packsize": int(ws.get("packsize") or 0),
            "map_bonus": int(ws.get("drop_chance") or 0),
            "map_magic_monsters": int(ws.get("magic_monsters") or 0),
            "map_revives": int(ws.get("revives") or 0),
        }

        def _fmt_ws_labels(wsf: dict[str, int]) -> list[str]:
            out_lbl: list[str] = []
            for k in ws_prio:
                v = wsf.get(k)
                if v and int(v) > 0:
                    suf = "" if k == "map_revives" else "%"
                    out_lbl.append(f"{ws_label_names.get(k, k)}≥{int(v)}{suf}")
            return out_lbl

        tier_prefix = [f"T{ws_tier}"] if ws_tier > 0 else []
        ws_brackets: list[dict[str, Any]] = []

        # Bracket 1: 同收益精查（全部核心收益指标 ~85%，绝不带随机显性文字词缀）
        exact_lbls = _fmt_ws_labels(auto_ws)
        ws_brackets.append({
            "key": "ws_exact",
            "title": "同收益精查",
            "subtitle": " · ".join(exact_lbls),
            "filters": [],
            "dps_min": None,
            "equip_filters": {},
            "waystone_filters": dict(auto_ws),
            "same_base": False,
            "mod_labels": tier_prefix + exact_lbls,
            "priority": 1,
        })

        # Bracket 2: 核心双维 / 核心收益（放宽至最高优先级 1~2 项指标 ~80%，或单项指标放宽至 ~75%）
        active_ordered = [k for k in ("map_iir", "map_rare_monsters", "map_packsize", "map_bonus") if k in auto_ws]
        core_ws: dict[str, int] = {}
        core_title = "核心双维"
        if len(active_ordered) >= 3:
            for k in active_ordered[:2]:
                rv = ws_raw_map.get(k) or int(round(auto_ws[k] / 0.85))
                floor_min = 10 if k != "map_bonus" else 1
                core_ws[k] = max(floor_min, int(math.floor(rv * 0.80)))
            core_title = "核心双维"
        elif len(active_ordered) == 2:
            k0 = active_ordered[0]
            rv = ws_raw_map.get(k0) or int(round(auto_ws[k0] / 0.85))
            floor_min = 10 if k0 != "map_bonus" else 1
            core_ws[k0] = max(floor_min, int(math.floor(rv * 0.80)))
            core_title = "核心收益"
        elif len(active_ordered) == 1:
            k0 = active_ordered[0]
            rv = ws_raw_map.get(k0) or int(round(auto_ws[k0] / 0.85))
            relaxed = max(5 if k0 != "map_bonus" else 10, int(math.floor(rv * 0.75)))
            if relaxed >= auto_ws[k0]:
                relaxed = max(1, auto_ws[k0] - 2)
            core_ws[k0] = relaxed
            core_title = "核心收益"

        if core_ws and core_ws != auto_ws:
            core_lbls = _fmt_ws_labels(core_ws)
            ws_brackets.append({
                "key": "ws_core",
                "title": core_title,
                "subtitle": "放宽至 " + " · ".join(core_lbls),
                "filters": [],
                "dps_min": None,
                "equip_filters": {},
                "waystone_filters": core_ws,
                "same_base": False,
                "mod_labels": tier_prefix + core_lbls,
                "priority": 1,
            })

        # Bracket 3: 同阶底价（纯 map_tier 精确底价，无任何收益词缀）
        ws_brackets.append({
            "key": "ws_floor",
            "title": "同阶底价",
            "subtitle": f"T{ws_tier} 引路石不限收益底价参考" if ws_tier > 0 else "引路石不限收益底价参考",
            "filters": [],
            "dps_min": None,
            "equip_filters": {},
            "waystone_filters": {},
            "same_base": False,
            "mod_labels": [f"T{ws_tier} 底价"] if ws_tier > 0 else ["同阶底价"],
            "priority": 2,
        })
        return ws_brackets

    if rarity != "稀有" and not (is_tablet and rarity == "魔法"):
        return []

    scored = score_item_mods(parsed)
    if is_tablet:
        filterable = [
            m for m in scored
            if m.get("stat_id") and m.get("stat_id") != "pseudo.pseudo_number_of_uses_remaining"
        ]
        all_filterable = list(filterable)
    else:
        filterable = [m for m in scored if m.get("stat_id") and not m.get("is_wep_local_dmg")]
        all_filterable = [m for m in scored if m.get("stat_id")]
        if not filterable:
            filterable = all_filterable

    ls = parsed.get("local_stats") or {}
    total_dps = float(ls.get("total_dps") or 0)
    is_attack_wep = cat in ATTACK_WEAPON_CATS and total_dps >= 60

    # P1-6: 高防御面板护甲（ES ≥ 250 / EV ≥ 700 / AR ≥ 700）与高精魂权杖（Spirit ≥ 120）
    es_v = float(ls.get("energy_shield") or 0)
    ev_v = float(ls.get("evasion") or 0)
    ar_v = float(ls.get("armour") or 0)
    sp_v = float(ls.get("spirit") or 0)
    equip_f_85: dict[str, int] = {}
    equip_f_80: dict[str, int] = {}
    if not is_attack_wep and not is_tablet:
        if cat.startswith("armour.") and cat != "armour.quiver":
            if es_v >= 250:
                equip_f_85["es"] = int(math.floor(es_v * 0.85))
                equip_f_80["es"] = int(math.floor(es_v * 0.80))
            if ev_v >= 700:
                equip_f_85["ev"] = int(math.floor(ev_v * 0.85))
                equip_f_80["ev"] = int(math.floor(ev_v * 0.80))
            if ar_v >= 700:
                equip_f_85["ar"] = int(math.floor(ar_v * 0.85))
                equip_f_80["ar"] = int(math.floor(ar_v * 0.80))
        elif cat == "weapon.sceptre" and sp_v >= 120:
            equip_f_85["spirit"] = int(math.floor(sp_v * 0.85))
            equip_f_80["spirit"] = int(math.floor(sp_v * 0.80))

    eq_label_names = {"es": "护盾", "ev": "闪避", "ar": "护甲", "spirit": "精魂"}

    def _fmt_eq_labels(eqf: dict[str, int] | None) -> list[str]:
        if not eqf:
            return []
        return [f"{eq_label_names.get(k, k)}≥{v}" for k, v in eqf.items() if v]

    brackets: list[dict[str, Any]] = []
    seen_sigs: set[str] = set()

    def _add_bracket(
        key: str,
        title: str,
        subtitle: str,
        mods: list[dict[str, Any]],
        dps_min: float | None,
        priority: int,
        equip_filters: dict[str, int] | None = None,
        same_base: bool = False,
    ) -> None:
        filters = [_to_stat_filter(m, cat=cat) for m in mods if m.get("stat_id")]
        eqf = {k: int(v) for k, v in (equip_filters or {}).items() if v}
        eq_sig = ",".join(f"{k}:{v}" for k, v in sorted(eqf.items()))
        sig = f"{round(dps_min or 0)}|{eq_sig}|" + ",".join(sorted(f["stat_id"] for f in filters))
        if (not filters and not dps_min and not eqf) or sig in seen_sigs:
            return
        seen_sigs.add(sig)
        br_item: dict[str, Any] = {
            "key": key,
            "title": title,
            "subtitle": subtitle,
            "filters": filters,
            "dps_min": round(dps_min, 1) if dps_min else None,
            "equip_filters": eqf,
            "mod_labels": ([f"秒伤≥{int(round(dps_min))}"] if dps_min else []) + _fmt_eq_labels(eqf) + [_mod_short_label(m) for m in mods],
            "priority": priority,  # 1=默认并发查, 2=兜底按需补查
        }
        if same_base:
            br_item["same_base"] = True
        brackets.append(br_item)

    if is_tablet:
        if rarity == "魔法":
            if len(filterable) >= 2:
                _add_bracket(
                    "strict",
                    "双词同款 (2词)",
                    f"{_mod_short_label(filterable[0])} + {_mod_short_label(filterable[1])}",
                    filterable[:2],
                    None,
                    priority=1,
                    same_base=True,
                )
                _add_bracket(
                    "core",
                    "单核底价参考",
                    f"单查最贵核心词 ({_mod_short_label(filterable[0])})",
                    filterable[:1],
                    None,
                    priority=1,
                    same_base=True,
                )
            elif len(filterable) == 1:
                _add_bracket(
                    "core",
                    "单核同款",
                    f"同款碑牌核心词 ({_mod_short_label(filterable[0])})",
                    filterable[:1],
                    None,
                    priority=1,
                    same_base=True,
                )
        else:
            hi_mods = [m for m in filterable if (m.get("value_score") or 0) >= 58][:4]
            if len(hi_mods) >= 3:
                _add_bracket("strict", f"精准全核 ({len(hi_mods)}词)", "同碑牌全部核心收益词缀", hi_mods, None, priority=1, same_base=True)
            elif len(filterable) >= 3:
                _add_bracket("strict", "精准全核 (3词)", "同碑牌前 3 条核心词缀", filterable[:3], None, priority=1, same_base=True)
            if len(filterable) >= 2:
                _add_bracket("core", "核心双轴 (2词)", f"{_mod_short_label(filterable[0])} + {_mod_short_label(filterable[1])}", filterable[:2], None, priority=1, same_base=True)
            if filterable:
                _add_bracket("floor", "单核底价参考", f"单查最贵核心词 ({_mod_short_label(filterable[0])})", filterable[:1], None, priority=2, same_base=True)
    elif is_attack_wep:
        dps85 = round(total_dps * 0.85, 1)
        dps80 = round(total_dps * 0.80, 1)
        # 档位 1：总 DPS + 前 2 核心副词缀
        top2 = [m for m in filterable if (m.get("value_score") or 0) >= 34][:2]
        if top2:
            _add_bracket("strict", "精准全核成品", f"总秒伤≥{int(dps85)} + {len(top2)}条高阶词缀", top2, dps85, priority=1)
        # 档位 2：总 DPS + 最强 1 条核心词缀（或纯高秒伤）
        if len(top2) >= 2:
            _add_bracket("core", "核心双轴均价", f"总秒伤≥{int(dps85)} + 最强核心词", top2[:1], dps85, priority=1)
        else:
            _add_bracket("core", "同秒伤核心价", f"同部位武器总秒伤≥{int(dps85)}", [], dps85, priority=1)
        # 档位 3：同秒伤保底价（放松到 80% DPS 或破碎词缀）
        frac_mods = [m for m in all_filterable if m.get("kind") == "fractured"]
        if frac_mods:
            _add_bracket("floor", "破碎胚子保底", f"破碎词缀底材参考 ({_mod_short_label(frac_mods[0])})", frac_mods[:1], None, priority=2)
        else:
            _add_bracket("floor", "武器秒伤保底", f"纯按总秒伤≥{int(dps80)} 保底参考", [], dps80, priority=2)
    elif equip_f_85:
        eq_desc = "/".join(_fmt_eq_labels(equip_f_85))
        eq_desc_80 = "/".join(_fmt_eq_labels(equip_f_80))
        non_panel = [m for m in filterable if not m.get("is_panel_covered")] or filterable
        top2 = [m for m in non_panel if (m.get("value_score") or 0) >= 30][:2]
        if top2:
            _add_bracket("strict", "精准全核成品", f"{eq_desc} + {len(top2)}条核心词缀", top2, None, priority=1, equip_filters=equip_f_85)
        if len(top2) >= 2:
            _add_bracket("core", "面板+核心词", f"{eq_desc} + {_mod_short_label(top2[0])}", top2[:1], None, priority=1, equip_filters=equip_f_85)
        else:
            _add_bracket("core", "同面板底价", f"同部位 {eq_desc}", [], None, priority=1, equip_filters=equip_f_85)
        frac_mods = [m for m in all_filterable if m.get("kind") == "fractured"]
        if frac_mods:
            _add_bracket("floor", "破碎胚子保底", f"破碎词缀参考 ({_mod_short_label(frac_mods[0])})", frac_mods[:1], None, priority=2)
        elif top2 and (top2[0].get("value_score") or 0) >= 95:
            _add_bracket("floor", "单核底价参考", f"单查顶级核心词 ({_mod_short_label(top2[0])})", top2[:1], None, priority=2)
        else:
            _add_bracket("floor", "面板防御保底", f"纯按 {eq_desc_80} 面板保底参考", [], None, priority=2, equip_filters=equip_f_80)
    else:
        # 档位 1：高价值前 3~4 条词缀（精准全核）
        hi_mods = [m for m in filterable if (m.get("value_score") or 0) >= 38][:4]
        if len(hi_mods) >= 3:
            _add_bracket("strict", f"精准全核 ({len(hi_mods)}词)", "全部高阶核心词缀同时满足", hi_mods, None, priority=1)
        elif len(filterable) >= 3:
            _add_bracket("strict", "精准全核 (3词)", "前 3 条主要词缀组合", filterable[:3], None, priority=1)

        # 档位 2：核心双轴（Top 2 最贵词缀）
        if len(filterable) >= 2:
            _add_bracket("core", "核心双轴 (2词)", f"{_mod_short_label(filterable[0])} + {_mod_short_label(filterable[1])}", filterable[:2], None, priority=1)

        # 档位 3：单核 / 破碎胚子保底（Top 1 或破碎词缀）
        frac_mods = [m for m in filterable if m.get("kind") == "fractured"]
        if frac_mods:
            _add_bracket("floor", "破碎胚子保底", f"单查破碎核心词 ({_mod_short_label(frac_mods[0])})", frac_mods[:1], None, priority=2)
        elif filterable:
            _add_bracket("floor", "单核底价参考", f"单查最贵核心词 ({_mod_short_label(filterable[0])})", filterable[:1], None, priority=2)

    return brackets


def _format_age_short(age_h: float) -> str:
    """将挂单时长（小时）转为紧凑中文时间标签（刚刚 / 3分 / 2时 / 4天）。"""
    mins = int(round(max(0.0, age_h) * 60.0))
    if mins < 1:
        return "刚刚"
    if mins < 60:
        return f"{mins}分"
    hrs = int(age_h)
    if hrs < 24:
        return f"{hrs}时"
    days = int(hrs // 24)
    return f"{days}天"


def compute_pseudo_stats(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """从装备全部基底+显性词缀中自动聚合 PoE2 1.0 官方伪词缀（总元素抗/总抗性/总属性/总生命/空前后缀）。"""
    if not parsed or parsed.get("rarity") in ("通货", "宝石"):
        return []
    cat = str(parsed.get("trade2_category") or "").lower()
    if cat.startswith(("map.", "sanctum.", "currency.")):
        return []

    all_mods = list(parsed.get("implicits") or []) + list(parsed.get("explicits") or [])
    if not all_mods:
        return []

    ele_res_total = 0.0
    ele_res_sources = 0
    chaos_res_total = 0.0
    attr_total = 0.0
    attr_sources = 0
    str_total = 0.0
    flat_life_total = 0.0
    life_sources = 0
    flat_es_total = 0.0
    es_sources = 0

    for m in all_mods:
        rv = m.get("roll_val")
        if rv is None:
            continue
        try:
            v = float(rv)
        except Exception:
            continue
        if v <= 0:
            continue
        blob = f"{m.get('raw') or ''} {m.get('zh') or ''}".lower()
        # 跳过“上限/穿透/怪物/区域”等非玩家抗性词缀
        is_max_res = any(k in blob for k in ("maximum fire", "maximum cold", "maximum lightning", "maximum chaos", "maximum elemental", "最大火焰抗", "最大冰", "最大闪电抗", "最大混沌抗", "最大元素抗", "抗性上限", "穿透", "penetrates"))
        if not is_max_res:
            if any(k in blob for k in ("to all elemental resistances", "全元素抗性", "所有元素抗性")):
                ele_res_total += v * 3.0
                ele_res_sources += 2
            elif any(k in blob for k in ("to fire and cold", "火焰与冰霜抗性", "火焰和冰霜抗性", "火焰与冰冷抗性")) or (
                any(k in blob for k in ("to fire and lightning", "火焰与闪电抗性", "火焰和闪电抗性"))
            ) or (
                any(k in blob for k in ("to cold and lightning", "冰霜与闪电抗性", "冰冷与闪电抗性", "冰霜和闪电抗性"))
            ):
                ele_res_total += v * 2.0
                ele_res_sources += 2
            elif any(k in blob for k in ("to fire resistance", "火焰抗性", "to cold resistance", "冰霜抗性", "冰冷抗性", "to lightning resistance", "闪电抗性")):
                ele_res_total += v
                ele_res_sources += 1
            elif any(k in blob for k in ("to chaos resistance", "混沌抗性")):
                chaos_res_total += v

        # 属性汇总（排除“需求/每 X 敏捷”等非加属性词缀）
        is_attr_req = any(k in blob for k in ("requirement", "需求", "per ", "每 "))
        if not is_attr_req and "%" not in blob:
            if any(k in blob for k in ("to all attributes", "全属性", "所有属性", "全能力")):
                attr_total += v * 3.0
                str_total += v
                attr_sources += 2
            elif any(k in blob for k in ("strength and dexterity", "strength and intelligence", "dexterity and intelligence", "力量与敏捷", "力量与智慧", "敏捷与智慧")):
                attr_total += v * 2.0
                if "strength" in blob or "力量" in blob:
                    str_total += v
                attr_sources += 2
            elif any(k in blob for k in ("to strength", "力量")):
                attr_total += v
                str_total += v
                attr_sources += 1
            elif any(k in blob for k in ("to dexterity", "敏捷", "to intelligence", "智慧")):
                attr_total += v
                attr_sources += 1

        # 生命与能量护盾汇总（排除百分比提高）
        if "%" not in blob:
            if any(k in blob for k in ("to maximum life", "最大生命", "生命上限")):
                flat_life_total += v
                life_sources += 1
            if any(k in blob for k in ("to maximum energy shield", "最大能量护盾", "能量护盾上限")):
                flat_es_total += v
                es_sources += 1

    pseudos: list[dict[str, Any]] = []

    def _add_pseudo(sid: str, label: str, total_v: float, *, auto_chk: bool = False, ratio: float = 0.85) -> None:
        iv = int(round(total_v))
        if iv <= 0:
            return
        mv = max(1, int(math.floor(iv * ratio))) if iv >= 8 else iv
        pseudos.append({
            "stat_id": sid,
            "kind": "pseudo",
            "tier_badge": "汇总",
            "zh": label.replace("#", str(iv)),
            "raw": label.replace("#", str(iv)),
            "roll_val": float(iv),
            "min_val": mv,
            "max_val": None,
            "inverted": False,
            "auto_checked": auto_chk,
            "default_checked": auto_chk,
        })

    if ele_res_sources >= 2 and ele_res_total >= 30:
        _add_pseudo("pseudo.pseudo_total_elemental_resistance", "+#% 总元素抗性", ele_res_total, auto_chk=(ele_res_total >= 55))
    if chaos_res_total >= 12 and ele_res_total >= 25:
        _add_pseudo("pseudo.pseudo_total_resistance", "+#% 总抗性（含混沌）", ele_res_total + chaos_res_total)
    if attr_sources >= 2 and attr_total >= 25:
        _add_pseudo("pseudo.pseudo_total_attributes", "+# 总属性", attr_total)
    eff_life = flat_life_total + (str_total * 2.0 if flat_life_total > 0 and str_total >= 15 else 0.0)
    if (life_sources >= 2 or (flat_life_total >= 40 and str_total >= 15)) and eff_life >= 50:
        _add_pseudo("pseudo.pseudo_total_life", "+# 总最大生命", eff_life)
    if es_sources >= 2 and flat_es_total >= 40:
        _add_pseudo("pseudo.pseudo_total_energy_shield", "+# 总最大能量护盾", flat_es_total)

    # 检测留空前后缀（仅当显性词缀已携带前/后缀标签且属于稀有装）
    if parsed.get("rarity") == "稀有":
        exps = parsed.get("explicits") or []
        pre_cnt = sum(1 for m in exps if m.get("affix") == "前")
        suf_cnt = sum(1 for m in exps if m.get("affix") == "后")
        if (pre_cnt + suf_cnt) >= 2:
            if 0 < pre_cnt < 3:
                _add_pseudo("pseudo.pseudo_number_of_empty_prefix_mods", "空前缀 ≥ # 条（留空可做装）", float(3 - pre_cnt), ratio=1.0)
            if 0 < suf_cnt < 3:
                _add_pseudo("pseudo.pseudo_number_of_empty_suffix_mods", "空后缀 ≥ # 条（留空可做装）", float(3 - suf_cnt), ratio=1.0)

    return pseudos


def _parse_iso_age_hours(indexed_str: str) -> float:
    raw = str(indexed_str or "").strip()
    if not raw:
        return 0.0
    try:
        norm = raw.replace(" ", "T")
        if not norm.endswith("Z") and "+" not in norm:
            norm += "+00:00"
        dt = datetime.fromisoformat(norm.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    except Exception:
        return 0.0


def _fmt_price_label(ex_val: float, d2e: float) -> tuple[str, str]:
    """返回 (展示价如 '3.50 D', 官方定价标签如 '~b/o 3.5 divine')。"""
    div_v = ex_val / max(1.0, d2e)
    if div_v >= 0.85:
        rounded = round(div_v * 10) / 10.0 if div_v >= 2.0 else round(div_v, 2)
        if float(rounded).is_integer():
            s = str(int(rounded))
        else:
            s = f"{rounded:.1f}" if div_v >= 2.0 else f"{rounded:.2f}"
        return f"{s} D", f"~b/o {s} divine"
    ex_r = max(1, int(round(ex_val)))
    return f"{ex_r} E", f"~b/o {ex_r} exalted"


def denoise_trade_listings(listings: list[dict[str, Any]], d2e: float) -> dict[str, Any]:
    """P1-5: 智能识别钓鱼压价单/假低价（支持 len>=3，基于中上分位 P60 防过半压价单污染中位数）并计算去噪真实成交价与三档卖货定价。"""
    if not listings:
        return {}
    prices = [float(x.get("exalted_eq") or 0) for x in listings if float(x.get("exalted_eq") or 0) > 0]
    if not prices:
        return {}

    sorted_p = sorted(prices)
    raw_min = sorted_p[0]
    raw_med = statistics.median(sorted_p)
    # 采用 P60 中上分位作为抗压价锚点（即使前 60% 挂单被压价团伙霸屏，P60 仍锚定在真实价格区间！）
    p60_idx = min(len(sorted_p) - 1, int(math.floor(len(sorted_p) * 0.60)))
    anchor_p60 = sorted_p[p60_idx]

    acct_low_counts: dict[str, int] = {}
    for row in listings:
        p = float(row.get("exalted_eq") or 0)
        acct = str(row.get("account") or "").strip().lower()
        if acct and p > 0 and p < anchor_p60 * 0.72:
            acct_low_counts[acct] = acct_low_counts.get(acct, 0) + 1

    clean_prices: list[float] = []
    suspect_cnt = 0
    for row in listings:
        p = float(row.get("exalted_eq") or 0)
        acct = str(row.get("account") or "").strip().lower()
        age_h = _parse_iso_age_hours(row.get("indexed_iso") or row.get("indexed") or "")
        row["age_hours"] = round(age_h, 2)
        row["age_text"] = _format_age_short(age_h) if (row.get("indexed_iso") or row.get("indexed")) else ""
        reason = ""
        if len(prices) >= 3 and p > 0:
            if p < anchor_p60 * 0.35:
                reason = "离群疑似钓鱼低价"
            elif len(prices) >= 4:
                if acct and acct_low_counts.get(acct, 0) >= 2 and p < anchor_p60 * 0.72:
                    reason = "同卖家多条压价"
                elif p < raw_med * 0.45:
                    reason = "离群疑似钓鱼低价"
                elif age_h >= 48.0 and p < anchor_p60 * 0.65:
                    reason = f"挂单超{int(age_h)}h未出"
        row["suspect"] = bool(reason)
        row["suspect_reason"] = reason
        if reason:
            suspect_cnt += 1
        elif p > 0:
            clean_prices.append(p)

    # 若全部被过滤掉，回退原始价格列表避免空值
    use_prices = sorted(clean_prices) if len(clean_prices) >= 2 else sorted_p
    fair_min = use_prices[0]
    fair_med = statistics.median(use_prices)
    p75_idx = min(len(use_prices) - 1, max(0, int(round((len(use_prices) - 1) * 0.75))))
    fair_p75 = use_prices[p75_idx]

    fast_disp, fast_note = _fmt_price_label(fair_min * 0.92, d2e)
    norm_disp, norm_note = _fmt_price_label(fair_med, d2e)
    high_disp, high_note = _fmt_price_label(max(fair_p75, fair_med * 1.15), d2e)

    warn = ""
    if suspect_cnt > 0:
        warn = f"已自动剔除 {suspect_cnt} 条疑似压价钓鱼单，真实成交参考约 {norm_disp}"

    # 计算 5 档紧凑价格分布柱状图（帮助玩家 0.5 秒看清真实价格聚集带）
    histogram: list[dict[str, Any]] = []
    if len(use_prices) >= 2:
        lo_p, hi_p = use_prices[0], use_prices[-1]
        if hi_p <= lo_p * 1.05:
            lbl, _ = _fmt_price_label(lo_p, d2e)
            histogram = [{"label": lbl, "count": len(use_prices), "pct": 100}]
        else:
            bins = min(5, max(3, len(use_prices)))
            step = (hi_p - lo_p) / bins
            counts = [0] * bins
            for pv in use_prices:
                bi = min(bins - 1, int((pv - lo_p) / max(1e-6, step)))
                counts[bi] += 1
            max_c = max(counts) or 1
            for i, c in enumerate(counts):
                mid_p = lo_p + step * (i + 0.5)
                lbl, _ = _fmt_price_label(mid_p, d2e)
                histogram.append({
                    "label": lbl,
                    "count": c,
                    "pct": max(14 if c > 0 else 0, int(round((c / max_c) * 100))),
                })

    return {
        "min_ex": round(raw_min, 1),
        "median_ex": round(raw_med, 1),
        "min_div": round(raw_min / max(1.0, d2e), 2),
        "median_div": round(raw_med / max(1.0, d2e), 2),
        "fair_min_ex": round(fair_min, 1),
        "fair_median_ex": round(fair_med, 1),
        "fair_min_div": round(fair_min / max(1.0, d2e), 2),
        "fair_median_div": round(fair_med / max(1.0, d2e), 2),
        "suspect_count": suspect_cnt,
        "denoise_warning": warn,
        "histogram": histogram,
        "sell_advice": {
            "fast": {"label": "秒出价", "price": fast_disp, "note": fast_note},
            "normal": {"label": "均价", "price": norm_disp, "note": norm_note},
            "patient": {"label": "高挂", "price": high_disp, "note": high_note},
        },
    }


def analyze_craft_potential(parsed: dict[str, Any], market_quote: dict[str, Any] | None = None) -> dict[str, Any]:
    """分析做装胚子留空潜力（空前/空后 + T1/破碎）以及通货整组打包提示。"""
    rarity = parsed.get("rarity") or ""
    explicits = parsed.get("explicits") or []
    hints: list[str] = []
    level = "none"  # none | info | high

    if rarity == "通货":
        stack = int(parsed.get("stack_size") or 1)
        if stack >= 10:
            hints.append(f"📦 当前整组 ×{stack}：大批量挂整组（Bulk）通常比零卖高 5%–15% 溢价")
            level = "info"
        return {"level": level, "hints": hints, "open_prefixes": None, "open_suffixes": None}

    if rarity == "传奇":
        if not parsed.get("corrupted"):
            hints.append("🔮 未腐化暗金：高 Roll 底子可对比瓦尔多孔/特殊腐化基底行情再决定是否瓦")
            level = "info"
        return {"level": level, "hints": hints, "open_prefixes": None, "open_suffixes": None}

    if rarity != "稀有":
        return {"level": level, "hints": hints, "open_prefixes": None, "open_suffixes": None}

    cat_low = str(parsed.get("trade2_category") or "").lower()
    is_non_gear = cat_low.startswith(("map.", "sanctum.", "flask.", "currency.")) or cat_low == "jewel"
    max_per_side = 2 if cat_low in ("map.tablet", "jewel") else 3
    max_total = max_per_side * 2

    pref_cnt = sum(1 for m in explicits if m.get("affix") == "前")
    suff_cnt = sum(1 for m in explicits if m.get("affix") == "后")
    total_cnt = len(explicits)
    open_p = max(0, max_per_side - pref_cnt) if (pref_cnt + suff_cnt) >= max(1, total_cnt - 1) else None
    open_s = max(0, max_per_side - suff_cnt) if (pref_cnt + suff_cnt) >= max(1, total_cnt - 1) else None
    has_frac = any(m.get("kind") == "fractured" for m in explicits)
    t1_cnt = sum(1 for m in explicits if m.get("tier") == 1 or (m.get("value_score") or 0) >= 85)
    ilvl = int(parsed.get("ilvl") or 0)

    if is_non_gear:
        if cat_low in ("map.tablet", "jewel") and not parsed.get("corrupted") and total_cnt < max_total and t1_cnt >= 2:
            slot_txt = f"空 {open_p} 前 / {open_s} 后" if (open_p is not None and open_s is not None) else f"当前 {total_cnt}/{max_total} 词缀"
            hints.append(f"✨ 高阶{'碑牌' if cat_low == 'map.tablet' else '珠宝'}胚子（{t1_cnt} 条 T1/高价值词缀 · {slot_txt}）：可直接崇高补词或按高阶双词行情定价")
            level = "info"
        return {
            "level": level,
            "hints": hints,
            "open_prefixes": open_p,
            "open_suffixes": open_s,
            "t1_count": t1_cnt,
            "has_fractured": has_frac,
        }

    if has_frac and not parsed.get("corrupted"):
        hints.append("💎 含破碎锁定词缀：属高价值做装胚子，建议对照下方「破碎胚子保底」再定价，勿按普通黄装甩卖")
        level = "high"
    if not parsed.get("corrupted") and total_cnt <= 5 and t1_cnt >= 2:
        slot_txt = f"空 {open_p} 前 / {open_s} 后" if (open_p is not None and open_s is not None) else f"当前 {total_cnt}/6 词缀（仍有空位）"
        hints.append(f"⚒️ 高潜做装胚子（{t1_cnt} 条顶级词缀 · {slot_txt}）：可用崇高/亵渎骨头/预兆补齐再卖，溢价空间大")
        level = "high"
    elif ilvl >= 82 and not parsed.get("corrupted") and total_cnt <= 4:
        hints.append(f"🧱 高物等 iLvl {ilvl} 留空底材（{total_cnt}/6 词）：适合做装或重铸")
        if level == "none":
            level = "info"

    return {
        "level": level,
        "hints": hints,
        "open_prefixes": open_p,
        "open_suffixes": open_s,
        "t1_count": t1_cnt,
        "has_fractured": has_frac,
    }


def analyze_map_hazards(parsed: dict[str, Any]) -> dict[str, Any]:
    """识别 PoE2 1.0 引路石（Waystone）与异界碑牌（Tablet）的致命危险词缀和高收益标签。"""
    cat = str(parsed.get("trade2_category") or "").lower()
    cls = str(parsed.get("item_class") or "").lower()
    base = str(parsed.get("base_type") or "").lower()
    is_map_item = (
        cat.startswith("map.")
        or any(k in cls or k in base for k in ("waystone", "tablet", "引路石", "换界石", "換界石", "石板", "碑牌"))
    )
    if not is_map_item:
        return {"is_map_item": False, "severity": "none", "hazards": [], "juices": []}

    all_lines = [f"{m.get('raw') or ''} {m.get('zh') or ''}" for m in (parsed.get("implicits") or []) + (parsed.get("explicits") or [])]
    blob = "\n".join(all_lines).lower()

    hazards: list[dict[str, str]] = []
    juices: list[str] = []
    for sev, label, kws in _MAP_HAZARD_RULES:
        if any(k in blob for k in kws):
            hazards.append({"severity": sev, "label": label})
    for label, kws in _MAP_JUICE_RULES:
        if any(k in blob for k in kws):
            juices.append(label)

    # 结合引路石头部 4 维收益指标补充高收益标签（避免遗漏仅在头部展示的增幅收益）
    ws = parsed.get("waystone_stats") or {}
    if ws:
        if int(ws.get("iir") or 0) >= 20 and "高物品稀有度" not in juices:
            juices.append("高物品稀有度")
        if int(ws.get("packsize") or 0) >= 15 and "高怪物群规模" not in juices:
            juices.append("高怪物群规模")
        if int(ws.get("rare_monsters") or 0) >= 15 and "高稀有怪物群" not in juices:
            juices.append("高稀有怪物群")
        if int(ws.get("drop_chance") or 0) >= 150 and "高引路石掉落率" not in juices:
            juices.append("高引路石掉落率")

    severity = "safe"
    if any(h["severity"] == "danger" for h in hazards):
        severity = "danger"
    elif hazards:
        severity = "warn"

    return {
        "is_map_item": True,
        "severity": severity,
        "hazards": hazards,
        "juices": juices,
    }
