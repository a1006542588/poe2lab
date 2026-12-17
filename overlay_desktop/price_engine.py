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

# 高价值关键词加权表（中/英双语，匹配 PoE2 1.0 真实经济）
_HIGH_VALUE_PATTERNS: list[tuple[int, tuple[str, ...]]] = [
    (48, ("所有技能", "all skill", "投射物技能等级", "projectile skills", "法术技能等级", "spell skills", "近战技能等级", "melee skills", "召唤物技能等级", "minion skills", "技能等级 +", "level of all")),
    (42, ("移动速度", "movement speed")),
    (40, ("额外发射", "additional arrow", "additional projectile", "精魂", "spirit")),
    (32, ("攻击速度", "attack speed", "施法速度", "cast speed", "暴击几率", "暴击率", "critical hit chance", "暴击伤害", "critical damage bonus")),
    (28, ("所有元素抗性", "all elemental resistances", "混沌抗性", "chaos resistance")),
    (26, ("最大生命", "maximum life", "最大能量护盾", "maximum energy shield", "能量护盾提高", "increased energy shield")),
    (24, ("法术伤害", "spell damage", "元素伤害", "elemental damage with attacks", "物理伤害提高", "increased physical damage", "物品稀有度", "rarity of items")),
    (20, ("火焰抗性", "fire resistance", "冰霜抗性", "cold resistance", "闪电抗性", "lightning resistance", "魔力回复", "mana regeneration", "最大魔力", "maximum mana")),
    (16, ("闪避值", "evasion rating", "护甲", "armour", "力量", "strength", "敏捷", "dexterity", "智慧", "intelligence", "所有属性", "all attributes")),
]

_LOW_VALUE_PATTERNS: tuple[str, ...] = (
    "照亮范围", "light radius", "荆棘", "thorns", "反伤", "眩晕门槛", "stun threshold",
    "属性需求", "attribute requirements", "被击杀时回复", "life on kill", "mana on kill",
    "药剂充能", "flask charges", "格挡恢复", "block recovery",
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


def score_item_mods(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """为装备每条显性词缀打价值分 (0~150) 与等级 (S/A/B/C)，并原位写回 parsed['explicits']。"""
    cat = str(parsed.get("trade2_category") or "").lower()
    is_boots = "boots" in cat
    is_amulet = "amulet" in cat
    is_attack_wep = cat in ATTACK_WEAPON_CATS
    local_stats = parsed.get("local_stats") or {}
    has_wep_dps = bool(is_attack_wep and float(local_stats.get("total_dps") or 0) >= 60)

    scored: list[dict[str, Any]] = []
    for m in (parsed.get("explicits") or []):
        blob = f"{m.get('raw') or ''} {m.get('zh') or ''}".lower()
        score = 18

        # 1) 关键词部位加权
        kw_best = 0
        for pts, kws in _HIGH_VALUE_PATTERNS:
            if any(k in blob for k in kws):
                kw_best = max(kw_best, pts)
        score += kw_best

        # 部位专属加权
        if is_boots and any(k in blob for k in ("移动速度", "movement speed")):
            score += 22
        if is_amulet and any(k in blob for k in ("技能等级", "level of all", "精魂", "spirit")):
            score += 18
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
        if is_wep_local_dmg:
            score = max(5, score - 42)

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
        scored.append(m)

    scored.sort(key=lambda x: (int(bool(x.get("stat_id"))), int(x.get("value_score") or 0)), reverse=True)
    return scored


def _to_stat_filter(m: dict[str, Any], roll_ratio: float = 0.85) -> dict[str, Any]:
    out: dict[str, Any] = {"stat_id": m["stat_id"]}
    if m.get("max_val") is not None:
        try:
            mv = float(m["max_val"])
            out["max"] = int(mv) if mv.is_integer() else round(mv, 2)
            return out
        except Exception:
            pass
    rv = m.get("roll_val")
    if rv is not None:
        try:
            v = float(rv)
            if m.get("inverted"):
                pos_v = abs(v)
                adj = pos_v * roll_ratio
                out["max"] = -(int(math.floor(adj)) if pos_v >= 10 else round(adj, 1))
                return out
            # 技能等级 (+1/+2/+3) 或极小整数保持原值，不乘 0.85 向下变松导致失真
            blob = f"{m.get('raw') or ''} {m.get('zh') or ''}".lower()
            if any(k in blob for k in ("技能等级", "level of all", "额外发射", "additional arrow")) or (0 < v <= 4 and float(v).is_integer()):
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
    """自动拆出 3 档由严到宽的词缀组合（精准全核态 / 核心双轴价 / 单核胚子保底），自动去重。"""
    if not parsed or parsed.get("rarity") != "稀有":
        return []

    scored = score_item_mods(parsed)
    filterable = [m for m in scored if m.get("stat_id") and not m.get("is_wep_local_dmg")]
    all_filterable = [m for m in scored if m.get("stat_id")]
    if not filterable:
        filterable = all_filterable

    cat = str(parsed.get("trade2_category") or "").lower()
    ls = parsed.get("local_stats") or {}
    total_dps = float(ls.get("total_dps") or 0)
    is_attack_wep = cat in ATTACK_WEAPON_CATS and total_dps >= 60

    brackets: list[dict[str, Any]] = []
    seen_sigs: set[str] = set()

    def _add_bracket(key: str, title: str, subtitle: str, mods: list[dict[str, Any]], dps_min: float | None, priority: int) -> None:
        filters = [_to_stat_filter(m) for m in mods if m.get("stat_id")]
        sig = f"{round(dps_min or 0)}|" + ",".join(sorted(f["stat_id"] for f in filters))
        if (not filters and not dps_min) or sig in seen_sigs:
            return
        seen_sigs.add(sig)
        brackets.append({
            "key": key,
            "title": title,
            "subtitle": subtitle,
            "filters": filters,
            "dps_min": round(dps_min, 1) if dps_min else None,
            "mod_labels": ([f"秒伤≥{int(round(dps_min))}"] if dps_min else []) + [_mod_short_label(m) for m in mods],
            "priority": priority,  # 1=默认并发查, 2=兜底按需补查
        })

    if is_attack_wep:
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
    """智能识别钓鱼压价单/假低价并计算去噪真实成交价与三档卖货定价。"""
    if not listings:
        return {}
    prices = [float(x.get("exalted_eq") or 0) for x in listings if float(x.get("exalted_eq") or 0) > 0]
    if not prices:
        return {}

    raw_min = min(prices)
    raw_med = statistics.median(prices)
    acct_low_counts: dict[str, int] = {}
    for row in listings:
        p = float(row.get("exalted_eq") or 0)
        acct = str(row.get("account") or "").strip().lower()
        if acct and p > 0 and p < raw_med * 0.72:
            acct_low_counts[acct] = acct_low_counts.get(acct, 0) + 1

    clean_prices: list[float] = []
    suspect_cnt = 0
    for row in listings:
        p = float(row.get("exalted_eq") or 0)
        acct = str(row.get("account") or "").strip().lower()
        age_h = _parse_iso_age_hours(row.get("indexed_iso") or row.get("indexed") or "")
        reason = ""
        if len(prices) >= 4:
            if acct and acct_low_counts.get(acct, 0) >= 2 and p < raw_med * 0.72:
                reason = "同卖家多条压价"
            elif p < raw_med * 0.45:
                reason = "离群疑似钓鱼低价"
            elif age_h >= 48.0 and p < raw_med * 0.65:
                reason = f"挂单超{int(age_h)}h未出"
        row["suspect"] = bool(reason)
        row["suspect_reason"] = reason
        if reason:
            suspect_cnt += 1
        elif p > 0:
            clean_prices.append(p)

    # 若全部被过滤掉，回退原始价格列表避免空值
    use_prices = sorted(clean_prices) if len(clean_prices) >= 2 else sorted(prices)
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
        "sell_advice": {
            "fast": {"label": "⚡ 秒出价", "price": fast_disp, "note": fast_note},
            "normal": {"label": "🎯 均价", "price": norm_disp, "note": norm_note},
            "patient": {"label": "💎 高挂", "price": high_disp, "note": high_note},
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
