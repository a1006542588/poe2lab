"""流放实验室 v2.10.5 · 纯本地零限流词缀价值拆解与灵魂之井（Well of Souls）双维决策引擎。

设计原则：
1. 纯 Python 标准库实现，零网络请求、零第三方依赖，单次估价 < 5ms，灵魂之井打分 < 2ms。
2. 支持中/英双语词缀、稀有/魔法装备、珠宝、引路石、先驱碑牌以及聊天频道链接装备。
3. 尊重国际服与国服自定义汇率（divine_to_exalted / divine_to_chaos），产出透明可解释的：
   - 本地参考价格区间（min/max E & D）与可信度分级（高 / 中 / 低）
   - 逐条词缀贡献拆解（boost / neutral / drag、权重占比、标签与中文原因）
   - 空前缀 / 空后缀做装潜力提示
4. 为灵魂之井（亵渎揭秘）的 2–4 个候选词缀提供双维评分：
   - market_score (0–100)：全服通用市集溢价价值（💰 最值钱推荐）
   - build_score  (0–100)：与当前角色流派（pob_class / pob_skill）的乘区契合度（⚔ 最配当前BD）
"""
from __future__ import annotations

import math
import re
from typing import Any

# ---------------------------------------------------------------------------
# Hotfix-safe feature module flag reader (compatible with v2.10.3 base EXEs)
# ---------------------------------------------------------------------------

def get_feature_modules(cfg: Any) -> dict[str, Any]:
    """安全读取功能模块开关，兼容 v2.10.3 底座配置与 price_patch_options 嵌套存储。"""
    if cfg is None:
        return {}
    getter = cfg.get if hasattr(cfg, "get") else (lambda _k, _d=None: _d)
    top_fm = getter("feature_modules")
    ppo = getter("price_patch_options")
    nested_fm = ppo.get("feature_modules") if isinstance(ppo, dict) else None
    merged: dict[str, Any] = {}
    if isinstance(nested_fm, dict):
        merged.update(nested_fm)
    if isinstance(top_fm, dict):
        merged.update(top_fm)
    return merged


def is_feature_module_enabled(cfg: Any, module_key: str, default: bool = True) -> bool:
    """判断指定功能模块是否启用；未显式设为 False 时默认返回 default (True)。"""
    fm = get_feature_modules(cfg)
    if module_key not in fm:
        return default
    val = fm.get(module_key)
    if val is None:
        return default
    return bool(val)


# ---------------------------------------------------------------------------
# Constants & Shared Helpers
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:to|[-–—~至])\s*(\d+(?:\.\d+)?)", re.I)
_TIER_TAG_RE = re.compile(r"(?:^|\b)([PSps])(\d+)(?:\b|$)|(?:^|\b)[Tt](\d+)(?:\b|$)|(?:等阶|等階|Tier)\s*[:：]?\s*(\d+)", re.I)

_ATTACK_WEAPON_CATS = frozenset({
    "weapon.bow", "weapon.crossbow", "weapon.spear", "weapon.warstaff",
    "weapon.claw", "weapon.dagger", "weapon.onesword", "weapon.oneaxe",
    "weapon.onemace", "weapon.flail", "weapon.twosword", "weapon.twoaxe",
    "weapon.twomace",
})
_TWO_HAND_WEAPON_CATS = frozenset({
    "weapon.bow", "weapon.crossbow", "weapon.warstaff", "weapon.staff",
    "weapon.twosword", "weapon.twoaxe", "weapon.twomace",
})
_CASTER_WEAPON_CATS = frozenset({
    "weapon.wand", "weapon.staff", "weapon.sceptre", "armour.focus",
})
_ARMOUR_DEF_CATS = frozenset({
    "armour.helmet", "armour.chest", "armour.gloves", "armour.boots",
    "armour.shield", "armour.buckler", "armour.focus",
})

_NON_VALUABLE_RARITIES = frozenset({
    "通货", "currency", "传奇", "unique", "宝石", "gem", "quest", "任务",
})
_NON_VALUABLE_CAT_PREFIXES = ("currency", "gem.", "flask.")
_NON_VALUABLE_EXACT_CATS = frozenset({
    "currency", "sanctum.relic", "map.logbook", "map.barya", "map.ultimatum",
})


def _resolve_rates(rates: dict[str, Any] | None) -> tuple[float, float]:
    """解析有效汇率 (divine_to_exalted, divine_to_chaos)。"""
    d2e = 270.0
    d2c = 20.0
    if isinstance(rates, dict):
        for k in ("divine_to_exalted", "d2e", "de_rate"):
            v = rates.get(k)
            if v is not None:
                try:
                    fv = float(v)
                    if fv >= 5.0:
                        d2e = fv
                        break
                except (TypeError, ValueError):
                    pass
        for k in ("divine_to_chaos", "d2c", "dc_rate"):
            v = rates.get(k)
            if v is not None:
                try:
                    fv = float(v)
                    if fv >= 1.0:
                        d2c = fv
                        break
                except (TypeError, ValueError):
                    pass
    return d2e, d2c


def _extract_primary_number(text: str) -> float | None:
    """从词缀文本中提取主数值；若为 'A to B' / 'A - B' 区间则取中值。"""
    if not text:
        return None
    m_rng = _RANGE_RE.search(text)
    if m_rng:
        try:
            return (float(m_rng.group(1)) + float(m_rng.group(2))) / 2.0
        except ValueError:
            pass
    nums = _NUM_RE.findall(text)
    if not nums:
        return None
    try:
        return abs(float(nums[0]))
    except ValueError:
        return None


def _parse_tier_and_side(mod: dict[str, Any]) -> tuple[int | None, str, str]:
    """从词缀对象提取 (tier_num, affix_side '前'|'后'|'', tier_label 'P1'|'S2'|'T1'|...)。"""
    kind = str(mod.get("kind") or "explicit").lower()
    affix = str(mod.get("affix") or "").strip()
    if affix.lower() in ("prefix", "p", "前", "前缀"):
        affix = "前"
    elif affix.lower() in ("suffix", "s", "后", "后缀"):
        affix = "后"

    tier_num: int | None = None
    raw_tier = mod.get("tier")
    if isinstance(raw_tier, int) and raw_tier > 0:
        tier_num = raw_tier
    elif isinstance(raw_tier, str) and raw_tier.strip():
        m = _TIER_TAG_RE.search(raw_tier.strip())
        if m:
            if m.group(1) and m.group(2):
                side_ch = m.group(1).upper()
                affix = affix or ("前" if side_ch == "P" else "后")
                tier_num = int(m.group(2))
            elif m.group(3):
                tier_num = int(m.group(3))
            elif m.group(4):
                tier_num = int(m.group(4))
        elif raw_tier.strip().isdigit():
            tier_num = int(raw_tier.strip())

    badge = str(mod.get("tier_badge") or "").strip()
    if tier_num is None and badge:
        m_b = _TIER_TAG_RE.search(badge)
        if m_b:
            if m_b.group(1) and m_b.group(2):
                side_ch = m_b.group(1).upper()
                affix = affix or ("前" if side_ch == "P" else "后")
                tier_num = int(m_b.group(2))
            elif m_b.group(3):
                tier_num = int(m_b.group(3))
            elif m_b.group(4):
                tier_num = int(m_b.group(4))
        if not affix:
            if "前" in badge:
                affix = "前"
            elif "后" in badge:
                affix = "后"

    # 构造紧凑 tier_label
    if kind == "fractured":
        t_lbl = f"裂T{tier_num}" if tier_num else "破裂"
    elif kind == "desecrated":
        t_lbl = f"亵T{tier_num}" if tier_num else "亵渎"
    elif kind == "implicit":
        t_lbl = "基底"
    elif kind == "enchant":
        t_lbl = "附魔"
    elif tier_num:
        prefix_ch = "P" if affix == "前" else ("S" if affix == "后" else "T")
        t_lbl = f"{prefix_ch}{tier_num}"
    elif badge:
        t_lbl = badge[:6]
    else:
        t_lbl = ""

    return tier_num, affix, t_lbl


def _infer_category(parsed: dict[str, Any]) -> str:
    """推导装备类别（兼容标准解析 dict 与聊天链接/缺 Item Class 物品）。"""
    cat = str(parsed.get("trade2_category") or "").strip().lower()
    if cat:
        return cat
    ic = str(parsed.get("item_class") or "").strip().lower()
    bt = str(parsed.get("base_type") or parsed.get("name") or "").strip().lower()
    blob = f"{ic} {bt}"
    checks: list[tuple[str, tuple[str, ...]]] = [
        ("map.waystone", ("waystone", "引路石", "换界石", "換界石")),
        ("map.tablet", ("tablet", "碑牌", "石板")),
        ("jewel", ("jewel", "珠宝", "珠寶")),
        ("weapon.crossbow", ("crossbow", "战弩", "戰弩", "十字弓")),
        ("weapon.bow", ("bow", "长弓", "雙弦弓", "双弦弓", "复合弓", "弓")),
        ("weapon.wand", ("wand", "法杖", "魔杖")),
        ("weapon.warstaff", ("quarterstaff", "细杖", "細杖", "战杖", "节杖")),
        ("weapon.sceptre", ("sceptre", "权杖", "權杖", "短杖")),
        ("weapon.staff", ("staff", "长杖", "長杖")),
        ("weapon.spear", ("spear", "战矛", "长矛", "长锋")),
        ("weapon.dagger", ("dagger", "匕首")),
        ("weapon.claw", ("claw", "爪")),
        ("weapon.twomace", ("two hand mace", "双手锤", "雙手錘")),
        ("weapon.onemace", ("mace", "单手锤", "锤")),
        ("weapon.twosword", ("two hand sword", "双手剑", "雙手劍")),
        ("weapon.onesword", ("sword", "单手剑", "剑")),
        ("weapon.twoaxe", ("two hand axe", "双手斧", "雙手斧")),
        ("weapon.oneaxe", ("axe", "单手斧", "斧")),
        ("weapon.flail", ("flail", "连枷", "链锤")),
        ("armour.quiver", ("quiver", "箭袋")),
        ("armour.focus", ("focus", "法器")),
        ("armour.buckler", ("buckler", "轻盾")),
        ("armour.shield", ("shield", "盾")),
        ("armour.boots", ("boots", "靴", "鞋")),
        ("armour.gloves", ("gloves", "手套", "护手")),
        ("armour.helmet", ("helmet", "头盔", "頭盔", "兜帽", "面具", "王冠")),
        ("armour.chest", ("body armour", "胸甲", "护甲", "法袍", "皮甲", "板甲")),
        ("accessory.amulet", ("amulet", "项链", "項鍊", "护身符")),
        ("accessory.ring", ("ring", "戒指", "指环")),
        ("accessory.belt", ("belt", "腰带", "腰帶")),
    ]
    for c_id, kws in checks:
        if any(k in blob for k in kws):
            return c_id
    if parsed.get("waystone_tier") or parsed.get("waystone_stats"):
        return "map.waystone"
    if parsed.get("tablet_uses"):
        return "map.tablet"
    # 聊天链接缺失底材时，根据本地面板推断大致品类
    ls = parsed.get("local_stats") or {}
    if float(ls.get("total_dps") or parsed.get("dps") or parsed.get("pdps") or 0) >= 40:
        return "weapon.bow"
    if float(ls.get("energy_shield") or parsed.get("es") or 0) >= 80 or float(ls.get("evasion") or parsed.get("evasion") or 0) >= 120 or float(ls.get("armour") or parsed.get("armour") or 0) >= 120:
        return "armour.chest"
    return "equipment.generic"


def _extract_panel_metrics(parsed: dict[str, Any]) -> dict[str, float]:
    """统一读取 local_stats 与顶层 shorthand 字段（pdps/edps/dps/es/armour/evasion/spirit）。"""
    ls = parsed.get("local_stats") if isinstance(parsed.get("local_stats"), dict) else {}

    def _pick(*keys: str) -> float:
        for k in keys:
            v = ls.get(k)
            if v is not None:
                try:
                    fv = float(v)
                    if fv > 0:
                        return fv
                except (TypeError, ValueError):
                    pass
            v2 = parsed.get(k)
            if v2 is not None:
                try:
                    fv2 = float(v2)
                    if fv2 > 0:
                        return fv2
                except (TypeError, ValueError):
                    pass
        return 0.0

    pdps = _pick("pdps", "phys_dps")
    edps = _pick("edps", "ele_dps")
    cdps = _pick("cdps", "chaos_dps")
    total_dps = _pick("total_dps", "dps")
    if total_dps <= 0 and (pdps > 0 or edps > 0 or cdps > 0):
        total_dps = pdps + edps + cdps
    return {
        "pdps": round(pdps, 1),
        "edps": round(edps, 1),
        "cdps": round(cdps, 1),
        "total_dps": round(total_dps, 1),
        "es": round(_pick("energy_shield", "es"), 0),
        "evasion": round(_pick("evasion", "ev"), 0),
        "armour": round(_pick("armour", "ar"), 0),
        "spirit": round(_pick("spirit",), 0),
        "crit": round(_pick("crit",), 2),
        "aps": round(_pick("aps",), 2),
    }


def _collect_mods(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """统一抽取显性（及关键基底）词缀列表，兼容 dict 与纯字符串列表。"""
    out: list[dict[str, Any]] = []
    raw_exps = parsed.get("explicits")
    if not raw_exps and isinstance(parsed.get("mods"), list):
        raw_exps = parsed.get("mods")
    for item in (raw_exps or []):
        if isinstance(item, dict):
            txt_zh = str(item.get("zh") or "").strip()
            txt_raw = str(item.get("raw") or item.get("text") or "").strip()
            disp = txt_zh or txt_raw
            if not disp:
                continue
            m = dict(item)
            m["_disp"] = disp
            m["_blob"] = f"{txt_zh} {txt_raw}".lower()
            out.append(m)
        elif isinstance(item, str) and item.strip():
            s = item.strip()
            out.append({"raw": s, "zh": s, "kind": "explicit", "_disp": s, "_blob": s.lower()})
    return out


def _detect_open_affixes(parsed: dict[str, Any], mods: list[dict[str, Any]], cat: str) -> tuple[int | None, int | None]:
    """检测稀有物品的空前缀/空后缀数量。"""
    rarity = str(parsed.get("rarity") or "").strip().lower()
    if rarity not in ("稀有", "rare", ""):
        return None, None
    if cat == "map.waystone":
        return None, None

    op = parsed.get("open_prefixes")
    os_ = parsed.get("open_suffixes")
    if isinstance(op, int) or isinstance(os_, int):
        return (int(op) if isinstance(op, int) else None), (int(os_) if isinstance(os_, int) else None)

    # 优先读取伪词缀中已统计的空前后缀
    for ps in (parsed.get("pseudos") or []):
        if not isinstance(ps, dict):
            continue
        sid = str(ps.get("stat_id") or "")
        rv = ps.get("roll_val")
        if sid == "pseudo.pseudo_number_of_empty_prefix_mods" and rv is not None:
            op = int(round(float(rv)))
        elif sid == "pseudo.pseudo_number_of_empty_suffix_mods" and rv is not None:
            os_ = int(round(float(rv)))
    if op is not None or os_ is not None:
        return (int(op) if op is not None else 0), (int(os_) if os_ is not None else 0)

    max_side = 2 if cat in ("map.tablet", "jewel") else 3
    pre_cnt = 0
    suf_cnt = 0
    for m in mods:
        kind = str(m.get("kind") or "explicit").lower()
        if kind in ("implicit", "enchant", "rune"):
            continue
        _, side, _ = _parse_tier_and_side(m)
        if side == "前":
            pre_cnt += 1
        elif side == "后":
            suf_cnt += 1

    total_exp = sum(1 for m in mods if str(m.get("kind") or "explicit").lower() not in ("implicit", "enchant", "rune"))
    if (pre_cnt + suf_cnt) >= max(1, total_exp - 1) and total_exp > 0:
        return max(0, max_side - pre_cnt), max(0, max_side - suf_cnt)
    return None, None


def _short_mod_text(disp: str, fallback_tag: str = "", rv: float | None = None) -> str:
    """将冗长词缀精简成 12 字以内紧凑芯片文案。"""
    s = re.sub(r"\s+", " ", (disp or "").strip())
    if len(s) <= 13:
        return s
    return s[:12] + "…"


def _fmt_num(v: float | None) -> str:
    if v is None:
        return ""
    if float(v).is_integer():
        return str(int(v))
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Per-Mod Attribution Classifier (Bilingual CN + EN)
# ---------------------------------------------------------------------------

def _classify_single_mod(
    mod: dict[str, Any],
    cat: str,
    *,
    has_wep_dps_metric: bool = False,
    has_armour_def_metric: bool = False,
) -> dict[str, Any]:
    """对单条词缀进行估值打分 (-30..+100)、分档 (boost/neutral/drag) 与中文归因。"""
    disp = str(mod.get("_disp") or mod.get("zh") or mod.get("raw") or "").strip()
    blob = str(mod.get("_blob") or disp).lower()
    kind = str(mod.get("kind") or "explicit").lower()
    tier_num, affix_side, tier_label = _parse_tier_and_side(mod)

    rv = mod.get("roll_val")
    if rv is not None:
        try:
            rv = abs(float(rv))
        except (TypeError, ValueError):
            rv = _extract_primary_number(disp)
    else:
        rv = _extract_primary_number(disp)
    v = float(rv or 0.0)
    v_str = _fmt_num(rv)

    score = 0
    tag = "常规词缀"
    short_txt = _short_mod_text(disp)
    reason = "基础属性词缀，对市价影响中性"
    recognized = False

    # === 1. 先驱碑牌专属词缀规则 ===
    if cat == "map.tablet":
        is_sub_qty = any(k in blob for k in (
            "map boss", "首领", "頭目", "waystone", "引路石", "換界石", "splinter", "裂片", "碎片",
            "artifact", "神器", "文物", "wombgift", "孕育赠礼", "hiveblood", "虫巢之血", "logbook", "日志", "gold", "金币",
        ))
        if (not is_sub_qty) and any(k in blob for k in ("quantity of items found", "获取物品的数量", "掉落的物品数量", "找到的物品数量", "物品数量提高", "物品數量提高")):
            score = 88 if v >= 6 else 74
            tag, short_txt = "数量核心", f"物品数量 +{v_str}%" if v_str else "物品数量提高"
            reason = "碑牌最稀缺全域物品数量词缀，市集溢价极高"
            recognized = True
        elif any(k in blob for k in ("chance to be omens", "预兆", "預兆", "twice as many times", "次数变为两倍", "cost no tribute", "不消耗贡品", "rerolling favours an additional time", "额外重置恩典")):
            score = 84
            tag, short_txt = "祭祀核心", _short_mod_text(disp)
            reason = "高价值祭祀/预兆机制词缀，单条即可拉升数倍底价"
            recognized = True
        elif any(k in blob for k in ("additional breach", "three additional breaches", "额外的裂隙", "三个额外的裂隙", "additional abyss", "额外的深渊", "area level", "区域等级", "怪物等级", "never dissipates", "永不消散", "adds irradiation", "能量辐照")):
            score = 82
            tag, short_txt = "顶级机制", _short_mod_text(disp)
            reason = "顶级异界产图机制词缀，刷图党刚需溢价词"
            recognized = True
        elif any(k in blob for k in ("rare monsters", "稀有怪物", "pack size", "怪物群规模", "怪物群落规模", "logbook", "探险日志", "先祖秘藏日志", "surpassing", "满溢", "desecrated currency", "渎灵通货", "mirror shard", "破溃之镜", "simulacrum splinter", "breach splinter", "wombgift", "孕育赠礼")):
            score = 66
            tag, short_txt = "高收益词", _short_mod_text(disp)
            reason = "直接扩大怪物密度或高价值通货/日志掉落产出"
            recognized = True
        elif any(k in blob for k in ("rarity of items", "物品稀有度", "shrine", "神龛", "strongbox", "保险箱", "essence", "精华", "rogue exile", "盗贼流放者", "delirium", "惊悸迷雾")):
            score = 44
            tag, short_txt = "打宝加成", _short_mod_text(disp)
            reason = "稳定的异界额外收益机制词缀，具备一定加价"
            recognized = True
        elif any(k in blob for k in ("gold found", "金币", "experience", "经验", "waystone", "引路石", "magic monster", "魔法怪物")):
            score = 16
            tag, short_txt = "常规收益", _short_mod_text(disp)
            reason = "常规辅助收益词缀，溢价有限"
            recognized = True
        else:
            score = 8
            tag, short_txt = "普通词缀", _short_mod_text(disp)
            reason = "边缘机制词缀，主要按同底材碑牌均价走量"

    # === 2. 通用/装备/珠宝 废词与负向拖累规则（优先拦截，避免误命中正向关键词） ===
    elif any(k in blob for k in ("照亮范围", "light radius")):
        score = -16
        tag = "废词拖累"
        short_txt = f"照亮范围 +{v_str}%" if v_str else "照亮范围"
        reason = "照亮范围无实战增伤或防御价值，占用宝贵词缀槽位"
        recognized = True
    elif any(k in blob for k in ("荆棘", "反伤", "thorns", "reflects")):
        score = -18
        tag = "废词拖累"
        short_txt = "荆棘反伤"
        reason = "荆棘/反伤词缀极冷门，显著拉低成品溢价"
        recognized = True
    elif any(k in blob for k in ("属性需求降低", "attribute requirements", "需求降低")):
        score = -15
        tag = "废词拖累"
        short_txt = "属性需求降低"
        reason = "降需求词缀不提供有效属性，浪费后缀/前缀位置"
        recognized = True
    elif any(k in blob for k in ("眩晕门槛", "眩晕回复", "格挡恢复", "stun threshold", "stun recovery", "block recovery")):
        score = -13
        tag = "低收益词"
        short_txt = "眩晕/格挡恢复"
        reason = "边缘防御词缀，市集议价权低"
        recognized = True
    elif any(k in blob for k in ("药剂充能", "flask charges", "药剂回复", "flask life recovery", "flask mana recovery")):
        score = -11
        tag = "边缘词缀"
        short_txt = "药剂充能/回复"
        reason = "药剂类词缀对装备成交价拉动极弱"
        recognized = True
    elif any(k in blob for k in ("击杀时回复", "life on kill", "mana on kill", "life gained on kill", "mana gained on kill")):
        if v < 35:
            score = -12
            tag = "低效词缀"
            short_txt = f"击杀回复 +{v_str}" if v_str else "击杀回复"
            reason = "低数值击杀回复攻坚无效，属于拖累型词条"
            recognized = True
        else:
            score = 6
            tag = "刷图续航"
            short_txt = f"击杀回复 +{v_str}"
            reason = "高数值击杀回复有一定刷图手感价值"
            recognized = True
    elif any(k in blob for k in ("每秒回复", "regenerate", "life regeneration")) and ("生命" in blob or "life" in blob) and "%" not in blob:
        if v <= 18:
            score = -14
            tag = "低效回复"
            short_txt = f"生命秒回 {v_str}" if v_str else "低级生命回复"
            reason = "低数值生命秒回占槽且无明显增益，拖累整体估值"
            recognized = True
        else:
            score = 12
            tag = "生命回复"
            short_txt = f"生命秒回 {v_str}"
            reason = "高数值生命秒回对生存有一定辅助作用"
            recognized = True

    # === 3. 顶级 S 阶核心加价词缀 ===
    elif any(k in blob for k in ("技能等级", "技能的等级", "技能宝石等级", "level of all", "level of socketed")):
        recognized = True
        sk_kind = "全技能"
        if any(k in blob for k in ("投射物", "projectile")):
            sk_kind = "投射物技能"
        elif any(k in blob for k in ("法术", "spell")):
            sk_kind = "法术技能"
        elif any(k in blob for k in ("近战", "melee")):
            sk_kind = "近战技能"
        elif any(k in blob for k in ("召唤物", "召唤生物", "minion")):
            sk_kind = "召唤技能"
        elif any(k in blob for k in ("攻击技能", "attack skills")):
            sk_kind = "攻击技能"
        elif any(k in blob for k in ("元素技能", "elemental skills")):
            sk_kind = "元素技能"
        elif any(k in blob for k in ("闪电", "lightning")):
            sk_kind = "闪电技能"
        elif any(k in blob for k in ("冰霜", "冰冷", "cold")):
            sk_kind = "冰霜技能"
        elif any(k in blob for k in ("火焰", "fire")):
            sk_kind = "火焰技能"
        elif any(k in blob for k in ("混沌", "chaos")):
            sk_kind = "混沌技能"
        elif any(k in blob for k in ("物理", "physical")):
            sk_kind = "物理技能"
        lvl_n = max(1, int(round(v))) if v > 0 else 1
        short_txt = f"+{lvl_n} {sk_kind}"
        tag = "核心技能"
        if cat == "accessory.amulet":
            score = 92 if lvl_n >= 3 else (74 if lvl_n == 2 else 46)
        elif cat in _TWO_HAND_WEAPON_CATS:
            score = 94 if lvl_n >= 5 else (84 if lvl_n == 4 else (68 if lvl_n == 3 else (48 if lvl_n == 2 else 30)))
        elif cat in ("weapon.wand", "weapon.sceptre", "armour.focus", "armour.quiver", "armour.gloves", "armour.helmet"):
            score = 92 if lvl_n >= 4 else (82 if lvl_n == 3 else (66 if lvl_n == 2 else 42))
        else:
            score = 88 if lvl_n >= 4 else (76 if lvl_n == 3 else (58 if lvl_n == 2 else 36))
        reason = f"+{lvl_n} 技能等级属于 PoE2 核心独立倍率乘区，是市集第一梯队溢价词缀"

    elif any(k in blob for k in ("额外发射", "additional arrow", "additional projectile")):
        recognized = True
        arr_n = max(1, int(round(v))) if v > 0 else 1
        score = 95 if arr_n >= 2 else 78
        tag = "额外投射"
        short_txt = f"额外 +{arr_n} 箭矢"
        reason = "额外投射物直接倍增清图与单点输出，弓/箭袋顶级追梦词缀"

    elif any(k in blob for k in ("移动速度", "movement speed")):
        recognized = True
        is_boots = "boots" in cat
        short_txt = f"{v_str}% 移速" if v_str else "移动速度"
        tag = "移速刚需"
        if is_boots:
            if v >= 35:
                score = 90
                reason = "T1 满阶 35% 移速，鞋子最核心刚需与溢价基石"
            elif v >= 30:
                score = 72
                reason = "30% 高阶移速，中高端成品鞋核心门槛"
            elif v >= 25:
                score = 48
                reason = "25% 移速可用，适合过渡或中端价位"
            elif v >= 20:
                score = 26
                reason = "20% 偏低移速，对后期高价鞋有压制"
            else:
                score = 8
                reason = "移速数值偏低，仅具备基础过渡价值"
        else:
            score = 62 if v >= 8 else 40
            reason = "非鞋部位稀缺移速加成，通用流派均愿买单"

    elif any(k in blob for k in ("精魂", "spirit")) and not any(k in blob for k in ("技能宝石", "spirit gem")):
        recognized = True
        tag = "精魂核心"
        is_pct = "%" in blob
        short_txt = f"精魂 +{v_str}%" if is_pct else (f"+{v_str} 精魂" if v_str else "精魂加成")
        if cat == "weapon.sceptre":
            score = 78 if (v >= 50 if is_pct else v >= 150) else 52
        elif cat in ("accessory.amulet", "armour.chest", "armour.helmet"):
            score = 84 if v >= 45 else (66 if v >= 30 else 44)
        else:
            score = 58 if v >= 30 else 36
        reason = "精魂直接决定光环/召唤/触发体系上限，高数值溢价极强"

    elif any(k in blob for k in ("获得相当于", "额外火焰伤害", "额外冰霜伤害", "额外闪电伤害", "额外混沌伤害", "as extra")):
        recognized = True
        tag = "额外增伤"
        short_txt = f"额外 +{v_str}% 伤" if v_str else "额外元素/混沌伤"
        score = 74 if v >= 22 else (56 if v >= 12 else 36)
        reason = "额外获得伤害属于独立增伤乘区，武器/法杖/法器高溢价词条"

    elif any(k in blob for k in ("物品稀有度", "rarity of items found", "increased rarity of items")):
        recognized = True
        tag = "打宝稀有度"
        short_txt = f"稀有度 +{v_str}%" if v_str else "物品稀有度"
        if v >= 38:
            score = 74
            reason = "顶级物品稀有度（IIR），PoE2 打宝与高阶通货掉落核心溢价词"
        elif v >= 24:
            score = 54
            reason = "中高阶物品稀有度，全流派刷图均愿加价"
        elif v >= 14:
            score = 32
            reason = "中档稀有度加成，具备稳定实用加价"
        else:
            score = 14
            reason = "低档稀有度，轻微加分"

    # === 4. 核心进攻与防御 A 阶词缀 ===
    elif any(k in blob for k in ("攻击速度", "attack speed")):
        recognized = True
        tag = "攻速乘区"
        short_txt = f"攻速 +{v_str}%" if v_str else "攻击速度"
        score = 68 if v >= 20 else (52 if v >= 13 else (34 if v >= 8 else 18))
        reason = "攻击速度直接提升秒伤与手感，物理/元素攻击流派硬通货"

    elif any(k in blob for k in ("施法速度", "cast speed")):
        recognized = True
        tag = "施速乘区"
        short_txt = f"施速 +{v_str}%" if v_str else "施法速度"
        score = 70 if v >= 25 else (54 if v >= 16 else (36 if v >= 10 else 18))
        reason = "施法速度是法系核心输出与刷图流畅度乘区"

    elif any(k in blob for k in ("暴击伤害", "critical damage bonus", "critical strike multiplier")):
        recognized = True
        tag = "爆伤乘区"
        short_txt = f"爆伤 +{v_str}%" if v_str else "暴击伤害"
        score = 72 if v >= 32 else (56 if v >= 20 else 36)
        reason = "暴击伤害加成是后期双爆流派最核心的增伤来源之一"

    elif any(k in blob for k in ("暴击几率", "暴击率", "critical hit chance", "critical strike chance")):
        recognized = True
        tag = "暴击核心"
        is_flat_local = ("+" in disp and v <= 6.0 and cat.startswith("weapon."))
        short_txt = f"基础暴击 +{v_str}%" if is_flat_local else (f"暴击 +{v_str}%" if v_str else "暴击几率")
        if is_flat_local:
            score = 76 if v >= 3.5 else (58 if v >= 2.2 else 38)
            reason = "武器本地基础暴击率直接放大全身暴击收益，极高溢价"
        else:
            score = 64 if v >= 45 else (46 if v >= 25 else 28)
            reason = "暴击几率提升双爆成型效率，受中后期流派青睐"

    elif any(k in blob for k in ("穿透", "penetrates")):
        recognized = True
        tag = "抗性穿透"
        pen_el = ""
        if any(k in blob for k in ("闪电", "lightning")):
            pen_el = "闪电"
        elif any(k in blob for k in ("冰霜", "冰冷", "cold")):
            pen_el = "冰霜"
        elif any(k in blob for k in ("火焰", "fire")):
            pen_el = "火焰"
        elif any(k in blob for k in ("混沌", "chaos")):
            pen_el = "混沌"
        short_txt = f"{pen_el}穿透 {v_str}%" if (pen_el and v_str) else (f"抗性穿透 {v_str}%" if v_str else "元素抗性穿透")
        score = 62 if v >= 12 else 42
        reason = "元素穿透对高抗首领收益极高，显著提升实战伤害"

    elif any(k in blob for k in ("所有元素抗性", "全元素抗性", "all elemental resistances")):
        recognized = True
        tag = "全元素抗"
        short_txt = f"全抗 +{v_str}%" if v_str else "全元素抗性"
        score = 62 if v >= 14 else (46 if v >= 10 else (28 if v >= 6 else 14))
        reason = "单条提供三倍元素总抗，大幅缓解全身配装抗性压力"

    elif any(k in blob for k in ("混沌抗性", "chaos resistance")) and not any(k in blob for k in ("最大", "maximum")):
        recognized = True
        tag = "混沌抗性"
        short_txt = f"混沌抗 +{v_str}%" if v_str else "混沌抗性"
        score = 64 if v >= 24 else (48 if v >= 17 else (30 if v >= 11 else 14))
        reason = "混沌抗性来源稀缺且终局致命伤极多，市集溢价高于普通单抗"

    elif any(k in blob for k in ("火焰抗性", "冰霜抗性", "冰冷抗性", "闪电抗性", "fire resistance", "cold resistance", "lightning resistance")) and not any(k in blob for k in ("最大", "maximum")):
        recognized = True
        res_name = "抗性"
        if any(k in blob for k in ("火", "fire")) and any(k in blob for k in ("冰", "cold", "闪", "lightning")):
            res_name = "双元素抗"
        elif any(k in blob for k in ("冰", "cold")) and any(k in blob for k in ("闪", "lightning")):
            res_name = "双元素抗"
        elif any(k in blob for k in ("火", "fire")):
            res_name = "火抗"
        elif any(k in blob for k in ("冰", "cold")):
            res_name = "冰抗"
        elif any(k in blob for k in ("闪", "lightning")):
            res_name = "电抗"
        short_txt = f"{res_name} +{v_str}%" if v_str else res_name
        tag = "元素抗性"
        is_dual = res_name == "双元素抗"
        eff_res = v * 2.0 if is_dual else v
        if eff_res >= 38:
            score = 48
            reason = f"高阶 {res_name}，配合其他抗性/生命可成高价毕业件"
        elif eff_res >= 28:
            score = 34
            reason = f"中高档 {res_name}，配装刚需实用词条"
        elif eff_res >= 18:
            score = 20
            reason = f"中档 {res_name}，提供稳定抗性支撑"
        else:
            score = 6
            reason = f"低阶 {res_name}，对成交价助力较小"

    elif any(k in blob for k in ("最大生命", "maximum life")) and "%" not in blob:
        recognized = True
        tag = "高生命"
        short_txt = f"+{v_str} 最大生命" if v_str else "最大生命"
        if v >= 120:
            score = 64
            reason = "T1-T2 顶级高生命，血量流派核心生存基石"
        elif v >= 85:
            score = 48
            reason = "高数值最大生命，显著提升装备泛用性与成交速度"
        elif v >= 55:
            score = 30
            reason = "中档最大生命，实用有效前缀"
        else:
            score = 10
            reason = "偏低数值最大生命，加价有限"

    elif any(k in blob for k in ("最大能量护盾", "能量护盾提高", "maximum energy shield", "increased energy shield")):
        recognized = True
        is_pct = "%" in blob
        tag = "护盾防御"
        short_txt = f"护盾 +{v_str}%" if is_pct else (f"+{v_str} 护盾" if v_str else "能量护盾")
        if has_armour_def_metric:
            score = 32 if (v >= 70 if is_pct else v >= 50) else 20
            reason = "高阶护盾词条（核心防御价值已汇总至面板能量护盾）"
        else:
            score = 60 if (v >= 75 if is_pct else v >= 60) else (42 if (v >= 45 if is_pct else v >= 35) else 24)
            reason = "PoE2 护盾体系热门，高护盾词缀流通性极佳"

    elif any(k in blob for k in ("法术伤害", "spell damage", "攻击元素伤害", "elemental damage with attacks", "投射物伤害", "projectile damage", "召唤物伤害", "minion damage", "在场的友军", "allies in your presence")):
        recognized = True
        tag = "核心增伤"
        if any(k in blob for k in ("法术", "spell")):
            short_txt = f"法伤 +{v_str}%" if v_str else "法术伤害"
        elif any(k in blob for k in ("召唤", "minion", "友军", "allies")):
            short_txt = f"召唤/友军 +{v_str}%" if v_str else "召唤/友军增伤"
        elif any(k in blob for k in ("投射物", "projectile")):
            short_txt = f"投射物伤 +{v_str}%" if v_str else "投射物伤害"
        else:
            short_txt = f"攻击元伤 +{v_str}%" if v_str else "攻击元素伤害"
        score = 60 if v >= 75 else (44 if v >= 40 else (28 if v >= 20 else 16))
        reason = "高数值核心伤害乘区词缀，直接拉动流派输出上限"

    elif any(k in blob for k in ("物理伤害提高", "increased physical damage")) or (
        any(k in blob for k in ("附加", "adds ")) and any(k in blob for k in ("伤害", "damage"))
    ):
        recognized = True
        is_phys_pct = any(k in blob for k in ("物理伤害提高", "increased physical damage"))
        if is_phys_pct:
            short_txt = f"物理伤 +{v_str}%" if v_str else "物理伤害提高"
        elif any(k in blob for k in ("物理", "physical")):
            short_txt = f"物理点伤 ~{v_str}" if v_str else "附加物理伤害"
        elif any(k in blob for k in ("闪电", "lightning")):
            short_txt = f"闪电点伤 ~{v_str}" if v_str else "附加闪电伤害"
        elif any(k in blob for k in ("冰霜", "冰冷", "cold")):
            short_txt = f"冰霜点伤 ~{v_str}" if v_str else "附加冰霜伤害"
        elif any(k in blob for k in ("火焰", "fire")):
            short_txt = f"火焰点伤 ~{v_str}" if v_str else "附加火焰伤害"
        else:
            short_txt = _short_mod_text(disp)
        if has_wep_dps_metric:
            tag = "秒伤构成"
            score = 34 if (v >= 130 if is_phys_pct else v >= 35) else (22 if (v >= 80 if is_phys_pct else v >= 18) else 10)
            reason = "武器本地伤害词缀（核心溢价已汇总于武器秒伤面板）"
        else:
            tag = "高额点伤"
            score = 58 if (v >= 140 if is_phys_pct else v >= 28) else (40 if (v >= 80 if is_phys_pct else v >= 15) else 22)
            reason = "高阶点伤/物理增伤显著放大攻击类流派基础伤害"

    elif any(k in blob for k in ("最大魔力", "maximum mana")) and "%" not in blob:
        recognized = True
        tag = "魔力上限"
        short_txt = f"+{v_str} 最大魔力" if v_str else "最大魔力"
        score = 52 if v >= 130 else (34 if v >= 85 else (18 if v >= 50 else 6))
        reason = "大法师/电法体系高魔力即伤害与护盾，高数值颇具溢价"

    elif any(k in blob for k in ("魔力回复", "mana regeneration")):
        recognized = True
        tag = "蓝量续航"
        short_txt = f"回蓝 +{v_str}%" if v_str else "魔力回复"
        score = 46 if v >= 50 else (30 if v >= 30 else 14)
        reason = "法系高耗蓝流派刚需续航词条"

    elif any(k in blob for k in ("所有属性", "全属性", "all attributes")):
        recognized = True
        tag = "全属性"
        short_txt = f"全属性 +{v_str}" if v_str else "全属性"
        score = 54 if v >= 20 else (38 if v >= 13 else 20)
        reason = "全属性大幅缓解技能与装备需求，属性堆叠流派高溢价"

    elif any(k in blob for k in ("力量", "敏捷", "智慧", "strength", "dexterity", "intelligence")) and not any(k in blob for k in ("需求", "requirement")):
        recognized = True
        a_name = "属性"
        if any(k in blob for k in ("力量", "strength")) and any(k in blob for k in ("敏捷", "dexterity", "智慧", "intelligence")):
            a_name = "双属性"
        elif any(k in blob for k in ("力量", "strength")):
            a_name = "力量"
        elif any(k in blob for k in ("敏捷", "dexterity")):
            a_name = "敏捷"
        elif any(k in blob for k in ("智慧", "intelligence")):
            a_name = "智慧"
        tag = "核心属性"
        short_txt = f"{a_name} +{v_str}" if v_str else a_name
        score = 44 if v >= 28 else (28 if v >= 18 else 12)
        reason = f"高阶 {a_name} 帮助满足高阶宝石需求并转化为生存/伤害"

    elif any(k in blob for k in ("冷却回复", "cooldown recovery", "格挡几率", "block chance", "技能范围", "area of effect", "投射物速度", "projectile speed")):
        recognized = True
        tag = "实用乘区"
        short_txt = _short_mod_text(disp)
        score = 42 if v >= 15 else 24
        reason = "高实用度机制/手感词缀，对对应流派有明确加价"

    elif any(k in blob for k in ("闪避值", "evasion", "护甲", "armour")):
        recognized = True
        tag = "防御面板"
        short_txt = _short_mod_text(disp)
        if has_armour_def_metric:
            score = 18
            reason = "防具本地防御词缀（核心价值已计入面板护甲/闪避）"
        else:
            score = 26 if v >= 55 else 12
            reason = "基础防具防御词缀，辅助提升生存面板"

    elif any(k in blob for k in ("命中值", "accuracy")):
        recognized = True
        tag = "命中词缀"
        short_txt = f"命中 +{v_str}" if v_str else "命中值"
        score = 22 if v >= 300 else 6
        reason = "基础命中加成，除亚马逊/暴击命中流外溢价一般"

    else:
        # 未专门收录的词缀：依据是否有已解析的高 T 阶或默认勾选项给予温和评分
        short_txt = _short_mod_text(disp)
        if mod.get("default_checked"):
            score = 26
            tag = "有效词缀"
            reason = "已识别的有效交易词缀"
            recognized = True
        else:
            score = 6
            tag = "常规词缀"
            reason = "常规或冷门词缀，对市价影响相对中性"

    # === 5. T 阶修正与特殊词缀（破裂 / 亵渎）加成 ===
    if tier_num is not None and cat != "map.tablet":
        if score > 0:
            if tier_num == 1:
                score += 14
            elif tier_num == 2:
                score += 8
            elif tier_num == 3:
                score += 3
            elif tier_num >= 6:
                score = min(score - 12, 8)
                if score < 0:
                    tag = "低阶拖累"
                    reason = f"T{tier_num} 低阶数值偏弱，拖累同部位成品定价"
        elif score < 0 and tier_num >= 5:
            score -= 3

    if kind == "fractured":
        if score >= 25:
            score += 20
            reason = f"破裂锁定高阶词缀：{reason}"
        elif score <= 0:
            score -= 8
            reason = "破裂锁定了低价值词缀，反而限制做装上限"
    elif kind == "desecrated" and score >= 25:
        score += 6

    score = max(-30, min(100, int(round(score))))
    if score >= 20:
        grade = "boost"
    elif score <= -8:
        grade = "drag"
    else:
        grade = "neutral"

    return {
        "text": disp,
        "short_text": short_txt,
        "tier_label": tier_label,
        "grade": grade,
        "score": score,
        "weight_pct": 0,
        "tag": tag,
        "reason": reason,
        "_recognized": recognized,
        "_tier_num": tier_num,
        "_kind": kind,
    }


def _format_range_label(min_ex: float, max_ex: float, min_div: float, max_div: float) -> str:
    """将估值区间格式化为紧凑易读标签（如 '1.2–2.4 D' 或 '25–45 E'）。"""
    if min_div >= 0.5:
        lo = f"{min_div:.1f}" if min_div < 10 else f"{int(round(min_div))}"
        hi = f"{max_div:.1f}" if max_div < 10 else f"{int(round(max_div))}"
        if lo == hi:
            return f"约 {hi} D"
        return f"{lo}–{hi} D"
    if max_div >= 1.0:
        lo_e = max(1, int(round(min_ex)))
        hi_d = f"{max_div:.1f}" if max_div < 10 else f"{int(round(max_div))}"
        return f"{lo_e}E–{hi_d}D"
    lo_e = max(1, int(round(min_ex)))
    hi_e = max(lo_e + 1, int(round(max_ex)))
    return f"{lo_e}–{hi_e} E"


def _assign_weights(attributions: list[dict[str, Any]]) -> None:
    """按绝对影响值计算每条词缀的带符号百分比权重 weight_pct，并排序。"""
    if not attributions:
        return
    attributions.sort(
        key=lambda a: (
            abs(int(a.get("score") or 0)),
            1 if a.get("grade") == "boost" else (0 if a.get("grade") == "drag" else -1),
        ),
        reverse=True,
    )
    total_abs = sum(max(1, abs(int(a.get("score") or 0))) for a in attributions)
    for a in attributions:
        sc = int(a.get("score") or 0)
        if sc == 0:
            a["weight_pct"] = 0
        else:
            raw_pct = int(round((sc / max(1, total_abs)) * 100.0))
            if sc > 0:
                a["weight_pct"] = max(1, raw_pct)
            else:
                a["weight_pct"] = min(-1, raw_pct)


def _strip_internal_fields(attributions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "text": a["text"],
            "short_text": a["short_text"],
            "tier_label": a["tier_label"],
            "grade": a["grade"],
            "score": a["score"],
            "weight_pct": a["weight_pct"],
            "tag": a["tag"],
            "reason": a["reason"],
        }
        for a in attributions
    ]


# ---------------------------------------------------------------------------
# Waystone Local Valuation Specialist
# ---------------------------------------------------------------------------

def _estimate_waystone_valuation(
    parsed: dict[str, Any],
    mods: list[dict[str, Any]],
    d2e: float,
    d2c: float,
    realm: str,
) -> dict[str, Any]:
    ws = parsed.get("waystone_stats") if isinstance(parsed.get("waystone_stats"), dict) else {}
    tier = int(parsed.get("waystone_tier") or 0)
    iir = int(ws.get("iir") or 0)
    pack = int(ws.get("packsize") or 0)
    rare_m = int(ws.get("rare_monsters") or 0)
    drop_c = int(ws.get("drop_chance") or 0)
    deli = int(parsed.get("delirious_pct") or 0)

    # 若调用方未预填 waystone_stats，从显性词缀文本即时补提取
    if not (iir or pack or rare_m or drop_c):
        for m in mods:
            blob = m.get("_blob") or ""
            v = int(round(_extract_primary_number(m.get("_disp") or "") or 0))
            if v <= 0:
                continue
            if any(k in blob for k in ("rarity of items", "物品稀有度")):
                iir = max(iir, v)
            elif any(k in blob for k in ("pack size", "怪物群规模", "怪物群落规模")):
                pack = max(pack, v)
            elif any(k in blob for k in ("rare monsters", "稀有怪物", "怪物稀有度")):
                rare_m = max(rare_m, v)
            elif any(k in blob for k in ("waystones found", "引路石掉落", "换界石掉落")):
                drop_c = max(drop_c, v)

    attributions: list[dict[str, Any]] = []
    if iir > 0:
        sc = 88 if iir >= 60 else (68 if iir >= 35 else (42 if iir >= 20 else 14))
        attributions.append({
            "text": f"物品稀有度 +{iir}%",
            "short_text": f"稀有度 +{iir}%",
            "tier_label": "核心" if iir >= 35 else "收益",
            "grade": "boost" if sc >= 20 else "neutral",
            "score": sc,
            "weight_pct": 0,
            "tag": "打宝乘区",
            "reason": "引路石第一核心打宝指标，直接放大通货与暗金掉落",
        })
    if rare_m > 0:
        sc = 78 if rare_m >= 40 else (56 if rare_m >= 22 else (34 if rare_m >= 12 else 12))
        attributions.append({
            "text": f"怪物稀有度 / 稀有怪 +{rare_m}%",
            "short_text": f"稀有怪 +{rare_m}%",
            "tier_label": "核心" if rare_m >= 25 else "收益",
            "grade": "boost" if sc >= 20 else "neutral",
            "score": sc,
            "weight_pct": 0,
            "tag": "稀有怪群",
            "reason": "大幅增加金怪数量与高价值通货产出",
        })
    if pack > 0:
        sc = 74 if pack >= 30 else (52 if pack >= 18 else (30 if pack >= 12 else 10))
        attributions.append({
            "text": f"怪物群规模 +{pack}%",
            "short_text": f"群规模 +{pack}%",
            "tier_label": "核心" if pack >= 20 else "收益",
            "grade": "boost" if sc >= 20 else "neutral",
            "score": sc,
            "weight_pct": 0,
            "tag": "怪群密度",
            "reason": "直接乘算整张地图总怪物基数，收益稳定",
        })
    if drop_c >= 120:
        sc = 54 if drop_c >= 240 else (36 if drop_c >= 160 else 20)
        attributions.append({
            "text": f"引路石掉落几率 +{drop_c}%",
            "short_text": f"掉图 +{drop_c}%",
            "tier_label": "续航",
            "grade": "boost",
            "score": sc,
            "weight_pct": 0,
            "tag": "保图续航",
            "reason": "高掉率适合堡垒首领或高阶引路石保图续航",
        })
    if deli >= 15:
        sc = 70 if deli >= 60 else (50 if deli >= 30 else 30)
        attributions.append({
            "text": f"惊悸亢奋 {deli}%",
            "short_text": f"惊悸 {deli}%",
            "tier_label": "附魔",
            "grade": "boost",
            "score": sc,
            "weight_pct": 0,
            "tag": "惊悸溢价",
            "reason": "已涂油惊悸附魔，自带涂油成本与额外掉落溢价",
        })

    # 检测高危折价词缀
    danger_hits = 0
    for m in mods:
        blob = m.get("_blob") or ""
        if any(k in blob for k in ("cannot regenerate", "无法回复", "无法再生")):
            danger_hits += 1
            attributions.append({
                "text": m.get("_disp") or "无法回复生命/魔力",
                "short_text": "无法回复",
                "tier_label": "高危",
                "grade": "drag",
                "score": -24,
                "weight_pct": 0,
                "tag": "挑图折价",
                "reason": "禁止回复会筛选掉大量流派，成交折价明显",
            })
        elif any(k in blob for k in ("maximum player resistances", "玩家最大抗性", "抗性上限降低")):
            danger_hits += 1
            attributions.append({
                "text": m.get("_disp") or "玩家最大抗性降低",
                "short_text": "降最大抗",
                "tier_label": "高危",
                "grade": "drag",
                "score": -22,
                "weight_pct": 0,
                "tag": "高危折价",
                "reason": "降最大抗性大幅提升猝死风险，压低市场出价",
            })
        elif any(k in blob for k in ("penetrates", "穿透元素抗性")):
            danger_hits += 1
            attributions.append({
                "text": m.get("_disp") or "怪物元素抗性穿透",
                "short_text": "怪物穿透",
                "tier_label": "高危",
                "grade": "drag",
                "score": -18,
                "weight_pct": 0,
                "tag": "高危折价",
                "reason": "怪物抗性穿透易导致翻车，略微拉低溢价",
            })

    _assign_weights(attributions)

    # 基础阶数定价（按 PoE2 1.0 终局经验曲线，单位 Exalted）
    if tier >= 16:
        base_ex = 22.0
    elif tier == 15:
        base_ex = 5.0
    elif tier >= 13:
        base_ex = 2.5
    elif tier >= 10:
        base_ex = 1.5
    else:
        base_ex = 1.0

    juice_val = iir * 1.15 + rare_m * 1.05 + pack * 1.0 + min(30.0, drop_c * 0.10) + deli * 0.55
    mult = 1.0
    if juice_val >= 145:
        mult = 8.5 + (juice_val - 145) * 0.08
    elif juice_val >= 105:
        mult = 4.2 + (juice_val - 105) * 0.10
    elif juice_val >= 70:
        mult = 2.1 + (juice_val - 70) * 0.06
    elif juice_val >= 35:
        mult = 1.35 + (juice_val - 35) * 0.02
    if deli >= 30:
        mult *= 1.35
    if danger_hits > 0:
        mult *= max(0.55, 1.0 - 0.14 * danger_hits)

    mid_ex = max(1.0, base_ex * mult)
    has_metrics = bool(iir or pack or rare_m or drop_c)
    if tier >= 14 and has_metrics:
        conf = "高"
        conf_reason = f"高可信度 · 已识别 T{tier} 阶数与多维打宝指标，零限流即时出价"
        spread_lo, spread_hi = 0.72, 1.35
    elif has_metrics or tier > 0:
        conf = "中"
        conf_reason = "中可信度 · 按图阶与打宝乘区估算，可结合同收益挂单核对"
        spread_lo, spread_hi = 0.62, 1.50
    else:
        conf = "低"
        conf_reason = "低可信度 · 缺少引路石阶数与打宝指标，仅供参考"
        spread_lo, spread_hi = 0.50, 1.75

    min_ex = max(1.0, mid_ex * spread_lo)
    max_ex = max(min_ex + 1.0, mid_ex * spread_hi)
    min_div = min_ex / max(1.0, d2e)
    max_div = max_ex / max(1.0, d2e)
    label = _format_range_label(min_ex, max_ex, min_div, max_div)

    craft_note = ""
    if not parsed.get("corrupted") and tier >= 15 and juice_val >= 85 and deli == 0:
        craft_note = "未腐化高收益 T15 图：可先涂油惊悸再瓦尔博 T16，溢价空间更大"
    elif parsed.get("corrupted") and tier >= 16 and juice_val >= 95:
        craft_note = "T16 顶配打宝成品图：切勿按普通 T15/T16 底价甩卖"

    boost_cnt = sum(1 for a in attributions if a["grade"] == "boost")
    drag_cnt = sum(1 for a in attributions if a["grade"] == "drag")
    return {
        "enabled": True,
        "ok": True,
        "category": "map.waystone",
        "realm": realm,
        "estimated_range": {
            "min_ex": round(min_ex, 1),
            "max_ex": round(max_ex, 1),
            "min_div": round(min_div, 2),
            "max_div": round(max_div, 2),
            "label": label,
        },
        "confidence": conf,
        "confidence_reason": conf_reason,
        "mod_attributions": _strip_internal_fields(attributions),
        "crafting_note": craft_note,
        "open_prefixes": None,
        "open_suffixes": None,
        "boost_count": boost_cnt,
        "drag_count": drag_cnt,
        "total_score": int(round(juice_val)),
        "rates": {"divine_to_exalted": round(d2e, 2), "divine_to_chaos": round(d2c, 2)},
    }


# ---------------------------------------------------------------------------
# Public API 1: Instant Local Affix Valuation
# ---------------------------------------------------------------------------

def estimate_item_affix_valuation(
    parsed_item: dict[str, Any],
    rates: dict[str, Any] | None = None,
    realm: str = "global",
) -> dict[str, Any]:
    """纯本地 <5ms 词缀价值拆解与价格区间估算（零网络请求，彻底规避 Trade API 429）。"""
    if not isinstance(parsed_item, dict) or parsed_item.get("ok") is False:
        return {"enabled": True, "ok": False, "reason": "invalid_item"}

    rarity_raw = str(parsed_item.get("rarity") or "").strip()
    rarity_low = rarity_raw.lower()
    if rarity_low in _NON_VALUABLE_RARITIES:
        return {"enabled": True, "ok": False, "reason": "authoritative_market_quote"}
    if parsed_item.get("is_uncut_gem") or parsed_item.get("is_flux"):
        return {"enabled": True, "ok": False, "reason": "authoritative_market_quote"}

    cat = _infer_category(parsed_item)
    if cat.startswith(_NON_VALUABLE_CAT_PREFIXES) or cat in _NON_VALUABLE_EXACT_CATS:
        return {"enabled": True, "ok": False, "reason": "authoritative_market_quote"}

    d2e, d2c = _resolve_rates(rates)
    mods = _collect_mods(parsed_item)

    if cat == "map.waystone":
        return _estimate_waystone_valuation(parsed_item, mods, d2e, d2c, realm)

    if parsed_item.get("unidentified"):
        return {"enabled": True, "ok": False, "reason": "unidentified"}

    panel = _extract_panel_metrics(parsed_item)
    has_panel_data = bool(
        panel["total_dps"] >= 180 or panel["es"] >= 160 or panel["evasion"] >= 400
        or panel["armour"] >= 450 or panel["spirit"] >= 120
    )

    if rarity_low in ("普通", "normal") and not mods:
        return {"enabled": True, "ok": False, "reason": "normal_item_no_mods"}
    if not mods and not has_panel_data:
        return {"enabled": True, "ok": False, "reason": "no_evaluable_mods"}

    is_attack_wep = cat in _ATTACK_WEAPON_CATS
    has_wep_dps_metric = bool(is_attack_wep and panel["total_dps"] >= 200)
    has_armour_def_metric = bool(
        cat in _ARMOUR_DEF_CATS and (panel["es"] >= 200 or panel["evasion"] >= 500 or panel["armour"] >= 500)
    )

    attributions: list[dict[str, Any]] = []

    # 1) 武器高秒伤面板归因
    if has_wep_dps_metric:
        is_2h = cat in _TWO_HAND_WEAPON_CATS
        pdps = panel["pdps"]
        edps = panel["edps"]
        tdps = panel["total_dps"]
        dom_val = pdps if pdps >= tdps * 0.60 else (edps if edps >= tdps * 0.60 else tdps)
        dom_lbl = "物DPS" if pdps >= tdps * 0.60 else ("元DPS" if edps >= tdps * 0.60 else "总DPS")
        hi_bar = 520.0 if is_2h else 320.0
        mid_bar = 360.0 if is_2h else 210.0
        if dom_val >= hi_bar * 1.25:
            dps_sc = 92
            dps_reason = f"顶级终局 {int(round(dom_val))} {dom_lbl}，输出天花板级别武器面板"
        elif dom_val >= hi_bar:
            dps_sc = 78
            dps_reason = f"高阶 {int(round(dom_val))} {dom_lbl}，核心高价武器面板门槛"
        elif dom_val >= mid_bar:
            dps_sc = 54
            dps_reason = f"中高 {int(round(dom_val))} {dom_lbl}，实用刷图成品输出面板"
        else:
            dps_sc = 26
            dps_reason = f"中低 {int(round(dom_val))} {dom_lbl}，偏过渡期武器面板"
        attributions.append({
            "text": f"武器面板 {int(round(dom_val))} {dom_lbl} (总 {int(round(tdps))})",
            "short_text": f"{int(round(dom_val))} {dom_lbl}",
            "tier_label": "面板",
            "grade": "boost",
            "score": dps_sc,
            "weight_pct": 0,
            "tag": "高额秒伤",
            "reason": dps_reason,
            "_recognized": True,
            "_tier_num": 1 if dps_sc >= 75 else 2,
            "_kind": "panel",
        })

    # 2) 防具高防御面板 / 权杖高精魂面板归因
    if has_armour_def_metric:
        is_chest = cat == "armour.chest"
        es_v, ev_v, ar_v = panel["es"], panel["evasion"], panel["armour"]
        es_hi = 550 if is_chest else (280 if cat in ("armour.helmet", "armour.focus", "armour.shield") else 190)
        ev_hi = 1500 if is_chest else 550
        ar_hi = 1500 if is_chest else 650
        if es_v >= es_hi * 0.72:
            sc_es = 80 if es_v >= es_hi * 1.25 else (62 if es_v >= es_hi else 38)
            attributions.append({
                "text": f"面板能量护盾 {int(es_v)}",
                "short_text": f"护盾 {int(es_v)}",
                "tier_label": "面板",
                "grade": "boost",
                "score": sc_es,
                "weight_pct": 0,
                "tag": "高盾面板",
                "reason": "高面板能量护盾直接决定护盾流派生存上限",
                "_recognized": True,
                "_tier_num": 1 if sc_es >= 62 else 2,
                "_kind": "panel",
            })
        elif ev_v >= ev_hi * 0.85:
            sc_ev = 64 if ev_v >= ev_hi * 1.3 else 42
            attributions.append({
                "text": f"面板闪避值 {int(ev_v)}",
                "short_text": f"闪避 {int(ev_v)}",
                "tier_label": "面板",
                "grade": "boost",
                "score": sc_ev,
                "weight_pct": 0,
                "tag": "高闪面板",
                "reason": "高闪避防具面板，契合游侠/武僧闪避体系",
                "_recognized": True,
                "_tier_num": 2,
                "_kind": "panel",
            })
        elif ar_v >= ar_hi * 0.85:
            sc_ar = 58 if ar_v >= ar_hi * 1.3 else 36
            attributions.append({
                "text": f"面板护甲 {int(ar_v)}",
                "short_text": f"护甲 {int(ar_v)}",
                "tier_label": "面板",
                "grade": "boost",
                "score": sc_ar,
                "weight_pct": 0,
                "tag": "高甲面板",
                "reason": "高护甲防具面板，提供扎实物理减伤",
                "_recognized": True,
                "_tier_num": 2,
                "_kind": "panel",
            })
    elif cat == "weapon.sceptre" and panel["spirit"] >= 140:
        sp_v = panel["spirit"]
        sc_sp = 82 if sp_v >= 180 else 60
        attributions.append({
            "text": f"权杖面板精魂 {int(sp_v)}",
            "short_text": f"精魂 {int(sp_v)}",
            "tier_label": "面板",
            "grade": "boost",
            "score": sc_sp,
            "weight_pct": 0,
            "tag": "高精魂权杖",
            "reason": "高精魂权杖是召唤/光环体系的核心溢价基石",
            "_recognized": True,
            "_tier_num": 1 if sp_v >= 180 else 2,
            "_kind": "panel",
        })

    # 3) 碑牌高使用次数归因
    tab_uses = int(parsed_item.get("tablet_uses") or 0)
    if cat == "map.tablet" and tab_uses >= 8:
        sc_u = 42 if tab_uses >= 10 else 28
        attributions.append({
            "text": f"先驱碑牌剩余 {tab_uses} 次使用",
            "short_text": f"剩余 {tab_uses} 次",
            "tier_label": "耐久",
            "grade": "boost",
            "score": sc_u,
            "weight_pct": 0,
            "tag": "高次数溢价",
            "reason": f"剩余 {tab_uses} 次使用摊薄单图成本，显著高于低次数碑牌",
            "_recognized": True,
            "_tier_num": None,
            "_kind": "panel",
        })

    # 4) 逐条显性词缀归因
    res_total = 0.0
    res_count = 0
    for m in mods:
        entry = _classify_single_mod(
            m,
            cat,
            has_wep_dps_metric=has_wep_dps_metric,
            has_armour_def_metric=has_armour_def_metric,
        )
        attributions.append(entry)
        # 累计抗性用于判断双抗/三抗共振溢价
        bl = m.get("_blob") or ""
        if any(k in bl for k in ("抗性", "resistance")) and not any(k in bl for k in ("最大", "maximum", "穿透", "penetrates")):
            rv_r = m.get("roll_val") or _extract_primary_number(m.get("_disp") or "") or 0.0
            try:
                rv_f = abs(float(rv_r))
            except (TypeError, ValueError):
                rv_f = 0.0
            if any(k in bl for k in ("所有元素抗性", "全元素抗性", "all elemental resistances")):
                res_total += rv_f * 3.0
                res_count += 2
            elif rv_f >= 15:
                res_total += rv_f
                res_count += 1

    # 5) 检测空前缀 / 空后缀做装潜力并生成工艺芯片
    open_p, open_s = _detect_open_affixes(parsed_item, mods, cat)
    is_corrupted = bool(parsed_item.get("corrupted"))
    ilvl = int(parsed_item.get("ilvl") or 0)
    boost_mods_pre = [a for a in attributions if a["grade"] == "boost"]
    has_fractured_boost = any(a.get("_kind") == "fractured" and a["grade"] == "boost" for a in attributions)

    crafting_note = ""
    open_slot_bonus = 0
    if not is_corrupted and (open_p or open_s):
        slot_bits: list[str] = []
        if open_p and open_p > 0:
            slot_bits.append(f"{open_p}前")
        if open_s and open_s > 0:
            slot_bits.append(f"{open_s}后")
        slot_compact = "/".join(slot_bits)
        if len(boost_mods_pre) >= 2 or has_fractured_boost:
            open_slot_bonus = 24 if len(boost_mods_pre) >= 3 else 18
            short_craft = f"空{slot_compact}可做装"
            attributions.append({
                "text": f"留空词缀槽位（空 {slot_compact}），未腐化可继续加工",
                "short_text": short_craft,
                "tier_label": "胚子",
                "grade": "boost",
                "score": open_slot_bonus,
                "weight_pct": 0,
                "tag": "做装潜力",
                "reason": f"已有 {len(boost_mods_pre)} 项核心加价词且留空 {slot_compact}，可用亵渎骨/预兆/崇高补词拉升成品价",
                "_recognized": True,
                "_tier_num": None,
                "_kind": "craft",
            })
            if open_s and not open_p:
                crafting_note = f"空 {open_s} 后缀可做装：前缀已成型，建议用亵渎骨或精准预兆补高抗/攻速/双爆后再挂售"
            elif open_p and not open_s:
                crafting_note = f"空 {open_p} 前缀可做装：后缀扎实，可用预兆/亵渎骨博高生命/移速/伤害前缀"
            else:
                crafting_note = f"空 {slot_compact} 可做装胚子：含 {len(boost_mods_pre)} 项核心加价词，建议留空按高潜胚子定价或补词冲神圣档"
        elif ilvl >= 80:
            crafting_note = f"iLvl {ilvl} 未腐化底材（空 {slot_compact}）：可按高物等胚子重铸或补词"
    elif has_fractured_boost and not is_corrupted:
        crafting_note = "含破裂锁定核心高阶词缀：适合当作长期做装底子单独溢价出售"

    _assign_weights(attributions)

    # 6) 综合估值算法：核心词缀共振 + 部位系数 + 拖累惩罚 + 做装/高物等溢价
    boost_scores = sorted([int(a["score"]) for a in attributions if a["grade"] == "boost" and a.get("_kind") != "craft"], reverse=True)
    drag_scores = [int(a["score"]) for a in attributions if a["grade"] == "drag"]
    neutral_pos = sum(max(0, int(a["score"])) for a in attributions if a["grade"] == "neutral")

    # 递减加权 + 多核心协同乘数（PoE2 装备价值核心遵循「3 条以上有效 T1-T2 词缀呈指数溢价」）
    weighted_sum = 0.0
    slot_weights = (1.0, 0.90, 0.85, 0.80, 0.72, 0.65)
    for idx, sc in enumerate(boost_scores):
        w = slot_weights[idx] if idx < len(slot_weights) else 0.55
        weighted_sum += sc * w
    weighted_sum += min(20.0, neutral_pos * 0.25)

    strong_cnt = sum(1 for sc in boost_scores if sc >= 45)
    top_cnt = sum(1 for sc in boost_scores if sc >= 72)

    # 抗性共振加分（双抗/三抗 >= 70%）
    if res_count >= 2 and res_total >= 70:
        weighted_sum += 14.0 if res_total >= 100 else 8.0

    # 综合分映射到「神圣石基准当量 div_mid」（高分段锚定 D 币防止汇率波动失真，低分段落回 E 币）
    if cat == "map.tablet":
        # 碑牌价格曲线（通常 5E ~ 3D）
        if weighted_sum >= 185:
            div_mid = 1.2 + (weighted_sum - 185) * 0.035
        elif weighted_sum >= 135:
            div_mid = 0.35 + (weighted_sum - 135) * 0.017
        elif weighted_sum >= 85:
            div_mid = 0.08 + (weighted_sum - 85) * 0.0054
        else:
            div_mid = max(2.0 / d2e, (weighted_sum / 85.0) * 0.08)
    else:
        # 装备与珠宝价格曲线（贴合 PoE2 1.0 真实经济：3核约 0.5–1.6D，4核T1-T2约 1.6–4.2D，5-6核毕业 4.5D+）
        if weighted_sum >= 300:
            div_mid = 4.2 + math.pow((weighted_sum - 300) / 42.0, 1.4) * 2.2
        elif weighted_sum >= 225:
            div_mid = 1.45 + ((weighted_sum - 225) / 75.0) * 2.75
        elif weighted_sum >= 155:
            div_mid = 0.45 + ((weighted_sum - 155) / 70.0) * 1.00
        elif weighted_sum >= 90:
            div_mid = 0.10 + ((weighted_sum - 90) / 65.0) * 0.35
        elif weighted_sum >= 45:
            div_mid = 0.03 + ((weighted_sum - 45) / 45.0) * 0.07
        else:
            div_mid = max(1.5 / d2e, (weighted_sum / 45.0) * 0.03)

    # 多核共振乘数
    if top_cnt >= 2 and strong_cnt >= 3:
        div_mid *= 1.35
    elif strong_cnt >= 3:
        div_mid *= 1.15

    # 部位经济热度系数
    slot_mult = 1.0
    if cat in ("weapon.bow", "weapon.crossbow", "weapon.wand", "accessory.amulet"):
        slot_mult = 1.15
    elif cat in ("armour.boots", "accessory.ring", "armour.focus", "armour.quiver"):
        slot_mult = 1.08
    elif cat == "jewel":
        slot_mult = 1.05
    elif cat in ("accessory.belt",):
        slot_mult = 0.92
    div_mid *= slot_mult

    # 做装留空 / 破裂 / 高物等 / 废词拖累 / 腐化修正
    if open_slot_bonus > 0:
        div_mid *= 1.18
    if has_fractured_boost and not is_corrupted:
        div_mid *= 1.38
    if ilvl >= 82 and not is_corrupted and strong_cnt >= 2:
        div_mid *= 1.12
    if drag_scores:
        drag_pen = max(0.62, 1.0 - 0.09 * len(drag_scores))
        div_mid *= drag_pen
    if is_corrupted and strong_cnt < 3:
        div_mid *= 0.84

    # 魔法装封顶合理化（除顶级单双核碑牌/做装胚子外）
    if rarity_low in ("魔法", "magic") and cat != "map.tablet":
        div_mid = min(div_mid, 1.2)

    mid_ex = max(2.0, div_mid * d2e)
    div_mid = mid_ex / max(1.0, d2e)

    # 7) 可信度判定与中文解释
    mod_only_entries = [a for a in attributions if a.get("_kind") not in ("panel", "craft")]
    rec_cnt = sum(1 for a in mod_only_entries if a.get("_recognized"))
    rec_ratio = (rec_cnt / len(mod_only_entries)) if mod_only_entries else (1.0 if has_panel_data else 0.0)
    t12_boost_cnt = sum(
        1 for a in attributions
        if a["grade"] == "boost" and a.get("_kind") != "craft"
        and (a.get("_tier_num") in (1, 2) or a["score"] >= 65)
    )
    boost_cnt = sum(1 for a in attributions if a["grade"] == "boost")
    drag_cnt = sum(1 for a in attributions if a["grade"] == "drag")

    if (t12_boost_cnt >= 2 and rec_ratio >= 0.65) or (has_panel_data and boost_cnt >= 2 and rec_ratio >= 0.6):
        confidence = "高"
        if t12_boost_cnt >= 2:
            confidence_reason = f"高可信度 · 含 {t12_boost_cnt} 条 T1-T2 核心加价词缀，本地规则匹配充分"
        else:
            confidence_reason = f"高可信度 · 面板与 {boost_cnt} 项有效词缀完整识别，估值稳定"
        spread_lo, spread_hi = 0.72, 1.35
    elif rec_ratio >= 0.50 and (boost_cnt >= 1 or len(mod_only_entries) >= 2):
        confidence = "中"
        confidence_reason = f"中可信度 · 已识别 {rec_cnt}/{max(1, len(mod_only_entries))} 条词缀，建议对照实时挂单微调"
        spread_lo, spread_hi = 0.60, 1.55
    else:
        confidence = "低"
        confidence_reason = "低可信度 · 有效核心词偏少或含冷门词条，本地估价仅供参考"
        spread_lo, spread_hi = 0.45, 1.80

    min_ex = max(1.0, mid_ex * spread_lo)
    max_ex = max(min_ex + 1.0, mid_ex * spread_hi)
    min_div = min_ex / max(1.0, d2e)
    max_div = max_ex / max(1.0, d2e)
    label = _format_range_label(min_ex, max_ex, min_div, max_div)

    return {
        "enabled": True,
        "ok": True,
        "category": cat,
        "realm": realm,
        "estimated_range": {
            "min_ex": round(min_ex, 1),
            "max_ex": round(max_ex, 1),
            "min_div": round(min_div, 2),
            "max_div": round(max_div, 2),
            "label": label,
        },
        "confidence": confidence,
        "confidence_reason": confidence_reason,
        "mod_attributions": _strip_internal_fields(attributions),
        "crafting_note": crafting_note,
        "open_prefixes": open_p,
        "open_suffixes": open_s,
        "boost_count": boost_cnt,
        "drag_count": drag_cnt,
        "total_score": int(round(weighted_sum)),
        "rates": {"divine_to_exalted": round(d2e, 2), "divine_to_chaos": round(d2c, 2)},
    }


# ---------------------------------------------------------------------------
# Public API 2: Well of Souls (Desecrated / Unveil) Dual-Score Evaluator
# ---------------------------------------------------------------------------

# 流派画像关键字 -> (正向乘区关键词表, 逆向错配关键词表, 友好中文说明)
_ARCHETYPE_PROFILES: dict[str, dict[str, Any]] = {
    "bow_proj": {
        "triggers": ("锐眼", "游侠", "闪电箭", "冰箭", "毒箭", "弓", "箭", "雇佣兵", "弩", "猎魔人", "猎人", "亚马逊", "投射物", "deadeye", "ranger", "lightning arrow", "ice shot", "gas arrow", "bow", "crossbow", "mercenary", "witchhunter", "huntress", "amazon"),
        "strong": ("投射物", "projectile", "额外发射", "additional arrow", "弓", "bow", "攻击速度", "attack speed", "暴击", "crit", "穿透", "penetrates", "攻击元素", "elemental damage with attacks", "额外闪电", "额外冰霜", "额外火焰", "as extra", "攻击伤害", "attack damage", "移动速度", "movement speed", "闪避", "evasion", "敏捷", "dexterity"),
        "mismatch": ("召唤物", "minion", "法术伤害", "spell damage", "施法速度", "cast speed", "图腾", "totem", "近战", "melee", "法术技能", "spell skills", "召唤技能", "minion skills", "近战技能", "melee skills"),
        "boost_phrase": "直接放大投射物/弓系攻击核心乘区",
    },
    "caster": {
        "triggers": ("电法", "风暴编织者", "法师", "女巫", "时空", "电火花", "火花", "电弧", "彗星", "冰墙", "火球", "大法师", "法术", "stormweaver", "sorceress", "chronomancer", "spark", "arc", "comet", "archmage", "spell"),
        "strong": ("法术", "spell", "施法速度", "cast speed", "最大魔力", "maximum mana", "魔力回复", "mana regen", "能量护盾", "energy shield", "精魂", "spirit", "暴击", "crit", "穿透", "penetrates", "获得额外", "as extra", "智慧", "intelligence", "元素伤害", "elemental damage"),
        "mismatch": ("攻击速度", "attack speed", "近战", "melee", "弓", "bow", "额外发射", "additional arrow", "召唤物", "minion", "攻击元素", "流血", "bleed", "近战技能", "melee skills", "投射物技能", "projectile skills"),
        "boost_phrase": "精准契合法系施法/蓝量/护盾增伤循环",
    },
    "melee_war": {
        "triggers": ("战士", "泰坦", "战争使者", "铁匠", "近战", "锤", "猛击", "重击", "震地", "裂地", "流血", "图腾", "warrior", "titan", "warbringer", "smith", "melee", "slam", "sunder", "mace", "totem"),
        "strong": ("近战", "melee", "物理", "physical", "攻击速度", "attack speed", "范围", "area", "晕眩", "stun", "护甲", "armour", "格挡", "block", "最大生命", "maximum life", "力量", "strength", "图腾", "totem", "火焰", "fire", "暴击", "crit", "破甲", "armour break"),
        "mismatch": ("法术", "spell", "施法速度", "cast speed", "召唤物", "minion", "弓", "bow", "能量护盾", "energy shield", "投射物", "projectile", "智慧", "intelligence"),
        "boost_phrase": "强力强化近战物理/重击与重甲生存面板",
    },
    "minion": {
        "triggers": ("召唤", "巫妖", "狱火师", "骷髅", "幽魂", "灵体", "纵火者", "亡灵", "minion", "lich", "infernalist", "summoner", "skeleton", "spectre"),
        "strong": ("召唤物", "minion", "友军", "友方", "allies in your presence", "精魂", "spirit", "能量护盾", "energy shield", "最大生命", "maximum life", "光环", "aura", "火焰", "混沌", "chaos", "格挡", "block"),
        "mismatch": ("攻击速度", "attack speed", "近战", "melee", "弓", "bow", "额外发射", "additional arrow", "物理点伤", "投射物技能", "近战技能"),
        "boost_phrase": "直接放大召唤物等级/精魂容量与友方光环乘区",
    },
    "monk_es": {
        "triggers": ("武僧", "祈求者", "侍僧", "夏乌拉", "护盾", "细杖", "冰击", "雷暴", "风暴浪涌", "monk", "invoker", "acolyte", "chayula", "quarterstaff", "ice strike", "tempest"),
        "strong": ("能量护盾", "energy shield", "闪避", "evasion", "近战", "melee", "攻击速度", "attack speed", "暴击", "crit", "冰霜", "cold", "闪电", "lightning", "精魂", "spirit", "元素伤害", "elemental damage", "获得额外", "as extra", "穿透", "penetrates"),
        "mismatch": ("召唤物", "minion", "法术伤害", "spell damage", "施法速度", "cast speed", "弓", "bow", "护甲", "armour", "图腾", "totem"),
        "boost_phrase": "契合武僧护盾/闪避与元素近战双爆体系",
    },
}

_ELEMENT_HINTS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("闪电", ("闪电", "电", "感电", "lightning", "spark", "arc", "shock"), ("闪电", "感电", "lightning", "shock")),
    ("冰霜", ("冰", "寒", "霜", "冻", "cold", "ice", "frost", "comet"), ("冰霜", "冰冷", "冰冻", "冰缓", "cold", "freeze", "chill")),
    ("火焰", ("火", "燃", "爆", "fire", "ignite", "flame", "arsonist"), ("火焰", "点燃", "fire", "ignite")),
    ("混沌", ("毒", "混沌", "枯萎", "瘟疫", "夏乌拉", "chaos", "poison", "chayula", "contagion"), ("混沌", "中毒", "凋零", "chaos", "poison", "wither")),
    ("物理", ("物理", "流血", "重击", "猛击", "phys", "bleed", "slam"), ("物理", "流血", "穿刺", "physical", "bleed", "impale")),
]


def _detect_build_signature(build_profile: dict[str, Any] | None) -> dict[str, Any]:
    """将用户流派信息解析为标准化画像与元素偏好。"""
    bp = build_profile if isinstance(build_profile, dict) else {}
    p_cls = str(bp.get("pob_class") or bp.get("class") or bp.get("ascendancy") or "").strip()
    p_sk = str(bp.get("pob_skill") or bp.get("skill") or bp.get("archetype") or "").strip()
    label = " · ".join(x for x in (p_cls, p_sk) if x) or "通用终局流派"
    blob = f"{p_cls} {p_sk}".lower()

    matched_arch_keys: list[str] = []
    for ak, spec in _ARCHETYPE_PROFILES.items():
        if any(t in blob for t in spec["triggers"]):
            matched_arch_keys.append(ak)

    elements: list[tuple[str, tuple[str, ...]]] = []
    for el_name, triggers, mod_kws in _ELEMENT_HINTS:
        if any(t in blob for t in triggers):
            elements.append((el_name, mod_kws))

    return {
        "label": label,
        "has_profile": bool(p_cls or p_sk),
        "archetypes": matched_arch_keys,
        "elements": elements,
    }


def _score_to_grade(score: int) -> str:
    if score >= 82:
        return "S"
    if score >= 65:
        return "A"
    if score >= 45:
        return "B"
    return "C"


def evaluate_well_of_souls_choices(
    options: list[str],
    item_context: dict[str, Any] | None = None,
    build_profile: dict[str, Any] | None = None,
    rates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """为灵魂之井（Well of Souls / 亵渎揭秘）的 2–4 个候选词缀打双维分并给出双冠推荐。

    返回字段包含：
    - `best_market_idx`: 💰 最值钱推荐下标
    - `best_build_idx`:  ⚔ 最配当前BD下标
    - `choices`: 每个候选的 `market_score` (0–100)、`build_score` (0–100)、徽章与 1 句诚实中文理由
    """
    clean_opts: list[str] = []
    for opt in (options or []):
        if isinstance(opt, dict):
            s = str(opt.get("zh") or opt.get("text") or opt.get("raw") or "").strip()
        else:
            s = str(opt or "").strip()
        if s:
            clean_opts.append(s)

    if not clean_opts:
        return {"enabled": True, "ok": False, "error": "未提供灵魂之井候选词缀"}

    cat = _infer_category(item_context) if isinstance(item_context, dict) else "equipment.generic"
    sig = _detect_build_signature(build_profile)
    d2e, d2c = _resolve_rates(rates)

    choices: list[dict[str, Any]] = []
    for idx, opt_text in enumerate(clean_opts):
        blob = opt_text.lower()
        mod_eval = _classify_single_mod(
            {"raw": opt_text, "zh": opt_text, "kind": "desecrated", "_disp": opt_text, "_blob": blob},
            cat,
        )
        base_sc = int(mod_eval["score"])  # -30..+100

        # --- 1) 计算通用市集价值分 market_score (0..100) ---
        # 将 base_sc (-30..100) 平滑映射到 12..98，并对灵魂之井特有高溢价词给予额外辨识
        if base_sc <= -10:
            market_score = max(8, 28 + base_sc)  # ~10..18
        elif base_sc < 20:
            market_score = 32 + int(round((base_sc + 10) * 0.85))  # ~32..56
        else:
            market_score = 48 + int(round(base_sc * 0.52))  # ~58..100

        # 亵渎专属高溢价词微调（猛攻/顺风/额外伤害/全技能/双抗/高穿透）
        if any(k in blob for k in ("猛攻", "onslaught", "顺风", "tailwind", "所有技能", "all skills")):
            market_score = max(market_score, 86)
        elif any(k in blob for k in ("技能等级", "技能的等级", "技能宝石等级", "level of all")):
            market_score = max(market_score, 84)
        elif any(k in blob for k in ("额外发射", "additional arrow", "additional projectile")):
            market_score = max(market_score, 88)
        elif any(k in blob for k in ("移动速度", "movement speed")) and ("boots" in cat or (_extract_primary_number(opt_text) or 0) >= 25):
            market_score = max(market_score, 84)
        elif any(k in blob for k in ("获得相当于", "as extra", "额外火焰", "额外冰霜", "额外闪电", "额外混沌")):
            market_score = max(market_score, 78)

        market_score = max(5, min(100, int(round(market_score))))

        # 市集理由
        if market_score >= 82:
            mkt_reason = f"{mod_eval['tag']}属顶级市集溢价词，成品流通性与挂售价值最高"
        elif market_score >= 64:
            mkt_reason = f"{mod_eval['tag']}属中高需求实用词缀，具备稳定市集溢价"
        elif market_score >= 42:
            mkt_reason = f"{mod_eval['tag']}泛用度中等，溢价幅度有限"
        else:
            mkt_reason = f"{mod_eval['tag']}在交易市场需求极低，基本无溢价甚至拉低估值"

        # --- 2) 计算当前 BD 契合度分 build_score (0..100) ---
        is_universal_good = any(k in blob for k in (
            "最大生命", "maximum life", "所有元素抗性", "全元素抗性", "all elemental resistances",
            "混沌抗性", "chaos resistance", "移动速度", "movement speed", "物品稀有度", "rarity of items",
            "火焰抗性", "冰霜抗性", "冰冷抗性", "闪电抗性", "fire resistance", "cold resistance", "lightning resistance",
            "所有属性", "all attributes", "所有技能等级", "level of all skills",
        ))
        is_dead_mod = mod_eval["grade"] == "drag"

        if is_dead_mod:
            build_score = max(6, market_score - 6)
            bld_reason = f"对「{sig['label']}」几乎无实战收益，属无效废词"
        elif not sig["has_profile"]:
            build_score = market_score
            bld_reason = "未绑定特定流派，按全职业泛用强度评分"
        else:
            # 从中性基底出发，按流派正向匹配、元素匹配与逆向错配精准区分
            bld_delta = 0
            hit_reasons: list[str] = []
            strong_hits = 0
            mismatch_hits = 0

            for ak in sig["archetypes"]:
                spec = _ARCHETYPE_PROFILES[ak]
                s_cnt = sum(1 for kw in spec["strong"] if kw in blob)
                m_cnt = sum(1 for kw in spec["mismatch"] if kw in blob)
                if s_cnt > 0:
                    strong_hits += s_cnt
                    bld_delta += min(36, 18 + (s_cnt - 1) * 10)
                    if spec["boost_phrase"] not in hit_reasons:
                        hit_reasons.append(spec["boost_phrase"])
                if m_cnt > 0:
                    mismatch_hits += m_cnt
                    bld_delta -= min(46, 28 + (m_cnt - 1) * 12)

            # 元素属性匹配（如 闪电箭 遇到 闪电伤害/闪电穿透/感电）
            el_matched: list[str] = []
            el_mismatched = False
            for el_name, el_kws in sig["elements"]:
                if any(kw in blob for kw in el_kws):
                    el_matched.append(el_name)
            if el_matched:
                bld_delta += 22
                hit_reasons.insert(0, f"精准命中{'/'.join(el_matched)}核心元素乘区")
            elif sig["elements"]:
                # 检查是否明确属于其他非本流派单元素攻击/技能词（排除防御抗性词）
                is_res_line = any(k in blob for k in ("抗性", "resistance")) and not any(k in blob for k in ("穿透", "penetrates"))
                if not is_res_line:
                    my_el_names = {e[0] for e in sig["elements"]}
                    for other_el, _, other_kws in _ELEMENT_HINTS:
                        if other_el not in my_el_names and any(kw in blob for kw in other_kws):
                            el_mismatched = True
                            bld_delta -= 14
                            break

            # 通用生存/移速/全技能保底加分
            if is_universal_good and mismatch_hits == 0:
                bld_delta += 14
                if not hit_reasons:
                    hit_reasons.append("全流派通用的核心生存/功能刚需属性")

            # 基础锚点：若严重错配，不受高市集分虚高牵引
            if mismatch_hits > 0 and strong_hits == 0 and not el_matched:
                anchor = 48
            else:
                anchor = 44 + int(round(market_score * 0.34))
            build_score = max(8, min(100, int(round(anchor + bld_delta))))

            if mismatch_hits > 0 and strong_hits == 0:
                bld_reason = f"词缀方向与「{sig['label']}」不契合，自用收益极低（仅建议转卖）"
            elif hit_reasons:
                bld_reason = f"对「{sig['label']}」{hit_reasons[0]}"
            elif el_mismatched:
                bld_reason = f"元素/伤害类型与「{sig['label']}」存在错位，收益打折"
            else:
                bld_reason = f"对「{sig['label']}」提供常规面板补强"

        choices.append({
            "idx": idx,
            "text": opt_text,
            "short_text": mod_eval["short_text"],
            "market_score": market_score,
            "build_score": build_score,
            "market_grade": _score_to_grade(market_score),
            "build_grade": _score_to_grade(build_score),
            "is_best_market": False,
            "is_best_build": False,
            "badges": [],
            "market_reason": mkt_reason,
            "build_reason": bld_reason,
            "reason": "",
            "tag": mod_eval["tag"],
        })

    # 评选双冠（同分时用另一维度做平滑决胜）
    best_market_idx = max(
        range(len(choices)),
        key=lambda i: (choices[i]["market_score"], choices[i]["build_score"], -i),
    )
    best_build_idx = max(
        range(len(choices)),
        key=lambda i: (choices[i]["build_score"], choices[i]["market_score"], -i),
    )

    for i, ch in enumerate(choices):
        is_m = i == best_market_idx
        is_b = i == best_build_idx
        ch["is_best_market"] = is_m
        ch["is_best_build"] = is_b
        if is_m:
            ch["badges"].append("💰 最值钱推荐")
        if is_b:
            ch["badges"].append("⚔ 最配当前BD")

        if is_m and is_b:
            ch["reason"] = f"卖钱与自用双最优：{ch['build_reason']}，同时{ch['market_reason']}"
        elif is_m:
            ch["reason"] = f"转卖最值钱：{ch['market_reason']}（{ch['build_reason']}）"
        elif is_b:
            ch["reason"] = f"自用最契合：{ch['build_reason']}（市集分 {ch['market_score']}）"
        else:
            ch["reason"] = f"{ch['market_reason']}；{ch['build_reason']}"

    same_best = best_market_idx == best_build_idx
    if same_best:
        best_c = choices[best_market_idx]
        summary = f"推荐直接选第 {best_market_idx + 1} 项「{best_c['short_text']}」：💰 最值钱({best_c['market_score']}分) 且 ⚔ 最配「{sig['label']}」({best_c['build_score']}分)"
    else:
        bm = choices[best_market_idx]
        bb = choices[best_build_idx]
        summary = (
            f"💰 卖钱选第 {best_market_idx + 1} 项「{bm['short_text']}」({bm['market_score']}分) · "
            f"⚔ 自用({sig['label']})选第 {best_build_idx + 1} 项「{bb['short_text']}」({bb['build_score']}分)"
        )

    return {
        "enabled": True,
        "ok": True,
        "category": cat,
        "build_label": sig["label"],
        "best_market_idx": best_market_idx,
        "best_build_idx": best_build_idx,
        "same_best": same_best,
        "summary": summary,
        "choices": choices,
        "rates": {"divine_to_exalted": round(d2e, 2), "divine_to_chaos": round(d2c, 2)},
    }
