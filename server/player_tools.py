"""流放实验室 · 玩家高频 0-Token 实用引擎集合 (v7.0).

包含五大确定性零 Token 商业级工具：
1. 装备单件精评 & 仓库批量鉴宝（「垃圾还是宝？」+ T 级/前后缀/S~C 评分 + 海报数据）
2. 官方市集 Weighted Sum（加权总和）一键捡漏搜装器（国际服 Global + 腾讯国服 CN 真实 Stat ID）
3. 957 涂油省钱反查器（已有液化情感反推 + 目标属性最省钱平替，联动双服实时市价）
4. PoE2 1.0 异界打金策略 ROI 计算器（6 套主流策略实时对比国际服 vs 腾讯国服每小时净收益）
5. 1.0 新手 30 秒选流派向导 & 暴毙一键体检诊室（自动生成按造价排序的 3 步改车单 + 市集搜漏链接）
"""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any

from server.meta_builds import load_meta_builds
from server.mod_intel import get_mod_intel
from server.pob2_calc import calculate_pob2_build
from server.poe_ninja import get_item_price_map, load_cn_market_cache, load_poe_ninja_cache, translate_league_cn

# 已从 GGG & 腾讯官方 /api/trade2/data/stats 实测校验的真实 PoE2 Stat ID
TRADE2_STATS: dict[str, dict[str, str]] = {
    "total_ele_res": {"id": "pseudo.pseudo_total_elemental_resistance", "label": "总元素抗性 (%)"},
    "fire_res": {"id": "pseudo.pseudo_total_fire_resistance", "label": "总火焰抗性 (%)"},
    "cold_res": {"id": "pseudo.pseudo_total_cold_resistance", "label": "总冰霜抗性 (%)"},
    "light_res": {"id": "pseudo.pseudo_total_lightning_resistance", "label": "总闪电抗性 (%)"},
    "chaos_res": {"id": "pseudo.pseudo_total_chaos_resistance", "label": "总混沌抗性 (%)"},
    "total_life": {"id": "pseudo.pseudo_total_life", "label": "最大生命"},
    "total_es": {"id": "pseudo.pseudo_total_energy_shield", "label": "最大能量护盾"},
    "total_mana": {"id": "pseudo.pseudo_total_mana", "label": "最大魔力"},
    "total_attr": {"id": "pseudo.pseudo_total_attributes", "label": "全属性总和"},
    "str": {"id": "pseudo.pseudo_total_strength", "label": "总力量"},
    "dex": {"id": "pseudo.pseudo_total_dexterity", "label": "总敏捷"},
    "int": {"id": "pseudo.pseudo_total_intelligence", "label": "总智慧"},
    "ms": {"id": "pseudo.pseudo_increased_movement_speed", "label": "移动速度 (%)"},
    "spirit": {"id": "explicit.stat_3981240776", "label": "精魂 (+Spirit)"},
    "proj_lvl": {"id": "explicit.stat_1202301673", "label": "+所有投射物技能等级"},
    "spell_lvl": {"id": "explicit.stat_124131830", "label": "+所有法术技能等级"},
    "light_spell_lvl": {"id": "explicit.stat_1545858329", "label": "+所有闪电法术等级"},
    "cold_spell_lvl": {"id": "explicit.stat_2254480358", "label": "+所有冰霜法术等级"},
    "fire_spell_lvl": {"id": "explicit.stat_591105508", "label": "+所有火焰法术等级"},
    "minion_lvl": {"id": "explicit.stat_2162097452", "label": "+所有召唤生物等级"},
    "melee_lvl": {"id": "explicit.stat_9187492", "label": "+所有近战技能等级"},
    "all_skill_lvl": {"id": "explicit.stat_4283407333", "label": "+所有技能等级"},
    "phys_pct": {"id": "explicit.stat_1509134228", "label": "% 物理伤害提高"},
    "spell_pct": {"id": "explicit.stat_2974417149", "label": "% 法术伤害提高"},
    "atk_spd": {"id": "explicit.stat_681332047", "label": "% 攻击速度"},
    "cast_spd": {"id": "explicit.stat_2891184298", "label": "% 施法速度"},
    "crit_chance": {"id": "explicit.stat_518292764", "label": "+% 基础暴击率"},
    "crit_bonus": {"id": "explicit.stat_2694482655", "label": "+% 暴击伤害加成"},
    "rarity": {"id": "explicit.stat_3917489142", "label": "% 物品稀有度"},
    "empty_suffix": {"id": "pseudo.pseudo_number_of_empty_suffix_mods", "label": "空后缀槽位"},
    "empty_prefix": {"id": "pseudo.pseudo_number_of_empty_prefix_mods", "label": "空前缀槽位"},
}

TRADE2_SLOT_OPTIONS: dict[str, dict[str, str]] = {
    "any": {"cat": "", "label": "不限部位"},
    "body": {"cat": "armour.chest", "label": "胸甲"},
    "helmet": {"cat": "armour.helmet", "label": "头盔"},
    "gloves": {"cat": "armour.gloves", "label": "手套"},
    "boots": {"cat": "armour.boots", "label": "鞋子"},
    "shield": {"cat": "armour.shield", "label": "盾牌"},
    "quiver": {"cat": "armour.quiver", "label": "箭袋"},
    "amulet": {"cat": "accessory.amulet", "label": "项链"},
    "ring": {"cat": "accessory.ring", "label": "戒指"},
    "belt": {"cat": "accessory.belt", "label": "腰带"},
    "bow": {"cat": "weapon.bow", "label": "弓"},
    "wand": {"cat": "weapon.wand", "label": "法杖"},
    "staff": {"cat": "weapon.staff", "label": "长杖"},
    "crossbow": {"cat": "weapon.crossbow", "label": "战弩"},
    "quarterstaff": {"cat": "weapon.warstaff", "label": "节杖"},
    "sceptre": {"cat": "weapon.sceptre", "label": "权杖"},
    "jewel": {"cat": "jewel", "label": "珠宝"},
}

WEIGHTED_PRESETS: dict[str, dict[str, Any]] = {
    "res_life": {
        "label": "补抗补血防具捡漏（进异界满 75% 抗神器）",
        "slot": "body",
        "min_sum": 115,
        "max_div": 2,
        "weights": [
            {"key": "total_ele_res", "w": 1.0},
            {"key": "chaos_res", "w": 1.8},
            {"key": "total_life", "w": 0.45},
        ],
        "must": [],
        "open_suffix": False,
        "tip": "将三系元素抗性权重设 1、混沌抗权重设 1.8、生命设 0.45，专门淘市集被低估的高总抗高血装。",
    },
    "es_res": {
        "label": "高能量护盾 + 抗性防具（ES / 混血 / CI 优选）",
        "slot": "body",
        "min_sum": 110,
        "max_div": 3,
        "weights": [
            {"key": "total_ele_res", "w": 1.0},
            {"key": "chaos_res", "w": 1.6},
            {"key": "total_es", "w": 0.25},
        ],
        "must": [{"key": "total_es", "min": 250}],
        "open_suffix": False,
        "tip": "锁定高护盾底盘同时按总抗加权，避免硬卡单一抗性漏掉便宜一半的极品。",
    },
    "ms_boots": {
        "label": "30%+ 高移速补抗鞋（开荒/速刷必备）",
        "slot": "boots",
        "min_sum": 90,
        "max_div": 2,
        "weights": [
            {"key": "total_ele_res", "w": 1.0},
            {"key": "chaos_res", "w": 1.8},
            {"key": "total_life", "w": 0.4},
            {"key": "total_es", "w": 0.3},
        ],
        "must": [{"key": "ms", "min": 30}],
        "open_suffix": False,
        "tip": "强制锁定 30%+ 移速前缀，再用总抗+血/盾加权淘性价比最高的跑速鞋。",
    },
    "spirit_amulet": {
        "label": "高精魂 + 技能等级项链（开光环/涨伤核心）",
        "slot": "amulet",
        "min_sum": 95,
        "max_div": 5,
        "weights": [
            {"key": "spirit", "w": 1.5},
            {"key": "total_ele_res", "w": 0.8},
            {"key": "total_life", "w": 0.4},
            {"key": "total_es", "w": 0.35},
            {"key": "total_attr", "w": 0.5},
        ],
        "must": [{"key": "spirit", "min": 30}],
        "open_suffix": False,
        "tip": "强制要求 ≥30 精魂并给精魂 1.5 倍权重，可在下方手动追加对应流派的 +2/+3 技能等级。",
    },
    "caster_wand": {
        "label": "1.0 法杖（+3/+4 技能前缀 + 高法伤/施法）",
        "slot": "wand",
        "min_sum": 110,
        "max_div": 5,
        "weights": [
            {"key": "spell_pct", "w": 1.0},
            {"key": "cast_spd", "w": 2.5},
            {"key": "crit_bonus", "w": 1.4},
            {"key": "total_mana", "w": 0.25},
        ],
        "must": [{"key": "spell_lvl", "min": 3}],
        "open_suffix": False,
        "tip": "适配 1.0 法杖改版（技能等级移至前缀 + 法伤改 More），快速淘高性价比法系主手。",
    },
    "phys_bow": {
        "label": "物理/投射物双弦弓（锐眼/追猎主力武器）",
        "slot": "bow",
        "min_sum": 140,
        "max_div": 5,
        "weights": [
            {"key": "phys_pct", "w": 1.0},
            {"key": "atk_spd", "w": 2.5},
            {"key": "crit_chance", "w": 18.0},
            {"key": "proj_lvl", "w": 22.0},
        ],
        "must": [],
        "open_suffix": False,
        "tip": "综合物理百分比、攻速、基础暴击率与投射物等级加权，快速狙击市集被低估的高伤弓。",
    },
    "chaos_fix": {
        "label": "急救混沌抗性戒/腰带（专治 ES/毒池暴毙）",
        "slot": "ring",
        "min_sum": 85,
        "max_div": 2,
        "weights": [
            {"key": "chaos_res", "w": 2.2},
            {"key": "total_ele_res", "w": 0.9},
            {"key": "total_life", "w": 0.45},
            {"key": "total_es", "w": 0.4},
        ],
        "must": [{"key": "chaos_res", "min": 22}],
        "open_suffix": False,
        "tip": "强制锁定 ≥22% 混沌抗并赋予 2.2 倍高权重，低成本解决 T15 混沌 2× 伤 ES 猝死。",
    },
}


# ---------------------------------------------------------------------------
# 1. 装备单件精评 & 仓库批量鉴宝（「垃圾还是宝？」+ 海报数据）
# ---------------------------------------------------------------------------
_HIGH_VALUE_PATTERNS: list[tuple[str, float, str]] = [
    (r"(?:所有|all).*(?:技能等级|level of all)", 22.0, "核心+技能等级"),
    (r"(?:移动速度|movement speed)", 18.0, "高价值移速"),
    (r"(?:精魂|spirit)", 16.0, "稀缺精魂"),
    (r"(?:最大生命|生命上限|maximum life)", 11.0, "生存血量"),
    (r"(?:最大能量护盾|能量护盾|energy shield)", 11.5, "护盾底盘"),
    (r"(?:混沌抗性|chaos resistance)", 13.0, "稀缺混沌抗"),
    (r"(?:全元素抗性|所有元素抗性|all elemental resistances)", 14.0, "全元素抗性"),
    (r"(?:火焰抗性|冰霜抗性|闪电抗性|fire resistance|cold resistance|lightning resistance)", 8.5, "单系元素抗"),
    (r"(?:攻击速度|施法速度|attack speed|cast speed)", 12.0, "攻速/施法乘区"),
    (r"(?:暴击|critical)", 12.5, "暴击乘区"),
    (r"(?:物理伤害|法术伤害|元素伤害|physical damage|spell damage|elemental damage)", 11.5, "核心增伤"),
    (r"(?:额外发射|additional arrow|additional projectile)", 20.0, "额外投射物"),
    (r"(?:物品稀有度|rarity of items)", 11.0, "打宝稀有度"),
    (r"(?:力量|敏捷|智慧|全属性|strength|dexterity|intelligence|attributes)", 7.5, "属性达标"),
]


def _get_dual_rates(atlas) -> dict[str, Any]:
    intl_snap = load_poe_ninja_cache(atlas, auto_refresh=False)
    cn_snap = load_cn_market_cache()
    ir = intl_snap.get("rates") or {}
    cr = cn_snap.get("rates") or {}
    intl_de = float(ir.get("divine_to_exalted") or 131.0)
    intl_dc = float(ir.get("divine_to_chaos") or 22.0)
    cn_available = bool(cn_snap.get("available") and cr.get("divine_to_exalted"))
    cn_de = float(cr.get("divine_to_exalted") or intl_de)
    cn_dc = float(cr.get("divine_to_chaos") or intl_dc)
    return {
        "intl_league": intl_snap.get("league") or "Conquerors of Wraeclast",
        "intl_league_cn": translate_league_cn(intl_snap.get("league") or "Conquerors of Wraeclast"),
        "cn_league": cn_snap.get("league") or "瓦尔克拉斯征服者",
        "intl_de": round(intl_de, 1),
        "intl_dc": round(intl_dc, 1),
        "cn_available": cn_available,
        "cn_de": round(cn_de, 1),
        "cn_dc": round(cn_dc, 1),
    }


def _split_batch_items(raw_blob: str) -> list[str]:
    text = (raw_blob or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    # 优先按 Item Class: / 物品类别: 切分多件复制的装备
    chunks = re.split(r"(?m)(?=^(?:Item Class:|物品类别[:：]))", text)
    items = [c.strip() for c in chunks if c and len(c.strip()) >= 12]
    if len(items) <= 1:
        # 兼容玩家用 === 或连续空行分隔多件无 Item Class 头的装备
        alt = re.split(r"\n\s*={3,}\s*\n|\n{3,}", text)
        alt_clean = [c.strip() for c in alt if c and len(c.strip()) >= 12]
        if len(alt_clean) > 1:
            items = alt_clean
    return items[:12]


def appraise_single_item(atlas, raw_text: str, realm: str = "intl") -> dict[str, Any]:
    """对单件粘贴装备执行词缀 T 级、前后缀、S+/S/A/B/C 综合鉴宝评分与双服估价。"""
    parsed = atlas.parse_pasted_item(raw_text or "")
    rates = _get_dual_rates(atlas)
    by_en, by_cn, _ = get_item_price_map(atlas)
    cn_snap = load_cn_market_cache()
    cn_map = {}
    for ci in (cn_snap.get("items") or []):
        if ci.get("name_cn"):
            cn_map[str(ci["name_cn"]).strip()] = ci
        if ci.get("name_en"):
            cn_map[str(ci["name_en"]).strip().lower()] = ci

    from server.pob2 import translate_mod_en_to_cn

    matched_base = parsed.get("matched_base") or {}
    craft_sum = parsed.get("craft_pool_summary") or {}
    name = (parsed.get("item_name") or parsed.get("name") or parsed.get("base_name") or "未命名装备").strip()
    base_raw = (parsed.get("base_name") or parsed.get("base_type") or "").strip()
    base_zh = str(matched_base.get("name") or "").strip()
    base_name = base_zh if (base_zh and base_zh != base_raw) else (base_raw or base_zh)
    category = (
        str(matched_base.get("category") or craft_sum.get("category") or parsed.get("category") or parsed.get("item_class") or "未知部位")
    ).strip()
    rarity_raw = (parsed.get("rarity") or "稀有").strip()
    _RARITY_MAP = {"rare": "稀有", "magic": "魔法", "unique": "传奇", "normal": "普通", "currency": "通货"}
    rarity = _RARITY_MAP.get(rarity_raw.lower(), rarity_raw)
    ilvl = int(parsed.get("item_level") or parsed.get("ilvl") or 0)
    corrupted = bool(parsed.get("corrupted"))

    # 先检查是否直接命中通货/预兆/精华/骨头/符文实时市价
    mkt_hit = None
    for cand in (name, base_raw, base_zh):
        if not cand:
            continue
        if cand in by_cn:
            mkt_hit = by_cn[cand]
            break
        if cand.lower() in by_en:
            mkt_hit = by_en[cand.lower()]
            break

    mi = get_mod_intel(atlas)
    raw_mods = parsed.get("explicit_mods") or parsed.get("mods") or []
    implicit_mods = [translate_mod_en_to_cn(str(x)) if re.search(r"[A-Za-z]{3,}", str(x)) else str(x) for x in (parsed.get("implicit_mods") or [])]
    slot_analysis = {str(m.get("line") or "").strip(): m for m in (parsed.get("mod_slot_analysis") or []) if isinstance(m, dict)}
    analyzed_mods: list[dict[str, Any]] = []
    t1_cnt = 0
    t2_cnt = 0
    prefix_cnt = 0
    suffix_cnt = 0
    synergy_hits: list[str] = []
    raw_score = 0.0

    for line in raw_mods:
        txt = str(line or "").strip()
        if not txt:
            continue
        mod_zh = translate_mod_en_to_cn(txt) if re.search(r"[A-Za-z]{3,}", txt) else txt
        info = mi.classify_mod_line(category, mod_zh) if (category != "未知部位" and hasattr(mi, "classify_mod_line")) else None
        if (not info or not info.get("matched")) and hasattr(mi, "classify_mod_line"):
            info = mi.classify_mod_line("", mod_zh)
        fb = slot_analysis.get(txt) or {}
        affix = (info or {}).get("affix_type") or fb.get("affix_type") or fb.get("guessed_affix_type") or ""
        tier = int((info or {}).get("tier") or fb.get("tier") or 0)
        tier_total = int((info or {}).get("tier_total") or fb.get("tier_total") or 0)
        if "前" in affix:
            prefix_cnt += 1
        elif "后" in affix:
            suffix_cnt += 1

        # 结合词缀价值权重 + T 级系数打分
        val_w = 5.0
        tag_hit = ""
        for pat, w, lbl in _HIGH_VALUE_PATTERNS:
            if re.search(pat, f"{txt} {mod_zh}", re.IGNORECASE):
                val_w = max(val_w, w)
                tag_hit = lbl
                break
        if tag_hit and tag_hit not in synergy_hits:
            synergy_hits.append(tag_hit)

        if tier == 1:
            t1_cnt += 1
            tier_mult = 1.35
        elif tier == 2:
            t2_cnt += 1
            tier_mult = 1.15
        elif tier == 3:
            tier_mult = 0.95
        elif tier > 0:
            tier_mult = 0.72
        else:
            tier_mult = 1.0
        mod_pts = round(val_w * tier_mult, 1)
        raw_score += mod_pts

        analyzed_mods.append({
            "raw": txt,
            "zh": mod_zh,
            "affix": affix or "词缀",
            "tier": tier,
            "tier_total": tier_total,
            "tier_label": f"T{tier}/{tier_total}" if tier > 0 and tier_total > 0 else (f"T{tier}" if tier > 0 else "—"),
            "tag": tag_hit,
            "pts": mod_pts,
        })

    # 物等与高阶词缀协同加分
    if ilvl >= 82:
        raw_score += 8.0
    elif ilvl >= 78:
        raw_score += 4.0
    if t1_cnt >= 3:
        raw_score += 12.0
    elif t1_cnt >= 2:
        raw_score += 6.0

    score = int(min(99, max(12, round(raw_score))))
    if mkt_hit:
        div_v = float(mkt_hit.get("divine") or 0)
        score = 96 if div_v >= 5 else (88 if div_v >= 1 else (75 if div_v >= 0.2 else 60))

    if score >= 88:
        grade, action, verdict = "S+", "keep_sell", "极品毕业级！强烈建议挂高价或自用锁装"
    elif score >= 76:
        grade, action, verdict = "S", "keep_sell", "高阶精品！多条高 T 核心词缀，市集极具流通价值"
    elif score >= 62:
        grade, action, verdict = "A", "craft_or_sell", "优质底材 / 准毕业过渡，可继续做装加工或挂市集出售"
    elif score >= 46:
        grade, action, verdict = "B", "keep_temp", "开荒 / 中期可用过渡装，价值有限不建议投入贵重预兆"
    else:
        grade, action, verdict = "C", "vendor", "有效词缀偏少或阶数较低，建议直接分解或当白底重洗"

    # 双服价格参考
    if mkt_hit:
        cn_hit = cn_map.get(mkt_hit.get("name_cn") or "") or cn_map.get((mkt_hit.get("name_en") or "").lower())
        intl_d = float(mkt_hit.get("divine") or 0)
        intl_e = float(mkt_hit.get("exalted") or intl_d * rates["intl_de"])
        cn_d = float(cn_hit.get("divine") or intl_d) if cn_hit else intl_d
        cn_e = float(cn_hit.get("exalted") or cn_d * rates["cn_de"]) if cn_hit else round(cn_d * rates["cn_de"], 1)
        price_ref = {
            "exact": True,
            "intl_text": f"{intl_d:.2f} D ({intl_e:.1f} E)",
            "cn_text": f"{cn_d:.2f} D ({cn_e:.1f} E)" + (" · 官盘" if cn_hit else " · 官盘汇率"),
        }
    else:
        # 按评分区间给出透明参考估值带 + 官方市集直查链接
        if score >= 88:
            est_d = "15 – 50+ D"
        elif score >= 76:
            est_d = "3 – 15 D"
        elif score >= 62:
            est_d = "0.5 – 3 D"
        elif score >= 46:
            est_d = "10 – 60 E"
        else:
            est_d = "< 10 E（建议分解）"
        price_ref = {
            "exact": False,
            "intl_text": f"估价带 {est_d}（国际 1D≈{rates['intl_de']:.0f}E）",
            "cn_text": f"估价带 {est_d}（国服 1D={rates['cn_de']:.0f}E）",
        }

    # 生成官方市集一键查询链接（双服：国际服优先英文底材名，国服优先中文底材名）
    def _mk_q(tname: str) -> str:
        qo: dict[str, Any] = {"query": {"status": {"option": "available"}}, "sort": {"price": "asc"}}
        if tname:
            qo["query"]["type"] = tname
        if ilvl >= 75:
            qo["query"]["filters"] = {"misc_filters": {"filters": {"ilvl": {"min": max(1, ilvl - 2)}}}}
        return urllib.parse.quote(json.dumps(qo, ensure_ascii=False, separators=(",", ":")))

    intl_type = base_raw if re.search(r"[A-Za-z]", base_raw) else str(matched_base.get("english_name") or base_raw or "")
    cn_type = base_zh or base_name
    intl_trade_url = f"https://www.pathofexile.com/trade2/search/poe2/{urllib.parse.quote(rates['intl_league'])}?q={_mk_q(intl_type)}"
    cn_trade_url = f"https://poe.game.qq.com/trade2/search/poe2/{urllib.parse.quote(rates['cn_league'])}?q={_mk_q(cn_type)}"

    return {
        "ok": True,
        "name": name,
        "base_name": base_name,
        "category": category,
        "rarity": rarity,
        "ilvl": ilvl,
        "corrupted": corrupted,
        "score": score,
        "grade": grade,
        "action": action,
        "verdict": verdict,
        "t1_count": t1_cnt,
        "t2_count": t2_cnt,
        "prefix_count": prefix_cnt,
        "suffix_count": suffix_cnt,
        "open_prefixes": max(0, 3 - prefix_cnt) if rarity == "稀有" else 0,
        "open_suffixes": max(0, 3 - suffix_cnt) if rarity == "稀有" else 0,
        "synergy_tags": synergy_hits[:6],
        "implicit_mods": [str(x) for x in implicit_mods[:4]],
        "mods": analyzed_mods,
        "price_ref": price_ref,
        "rates": rates,
        "trade_urls": {"intl": intl_trade_url, "cn": cn_trade_url},
        "raw_text": (raw_text or "").strip(),
    }


def batch_appraise_items(atlas, raw_blob: str, realm: str = "intl") -> dict[str, Any]:
    """仓库批量鉴宝：一次性粘贴 1–12 件装备，0 Token 秒分「留/卖/拆」。"""
    chunks = _split_batch_items(raw_blob)
    if not chunks:
        return {"ok": False, "error": "未识别到有效装备文本，请在游戏内对装备按 Ctrl+C 后粘贴（支持一次粘贴多件）。"}
    results = [appraise_single_item(atlas, c, realm=realm) for c in chunks]
    results.sort(key=lambda x: (-x["score"], -x["t1_count"]))
    keep_cnt = sum(1 for r in results if r["grade"] in ("S+", "S", "A"))
    vendor_cnt = sum(1 for r in results if r["grade"] == "C")
    return {
        "ok": True,
        "total": len(results),
        "keep_count": keep_cnt,
        "vendor_count": vendor_cnt,
        "items": results,
    }


# ---------------------------------------------------------------------------
# 2. 官方市集 Weighted Sum（加权总和）一键捡漏搜装器
# ---------------------------------------------------------------------------
def build_weighted_trade_search(atlas, body: dict[str, Any]) -> dict[str, Any]:
    """确定性构造 100% 合法的官方 Trade2 Weighted Sum 捡漏链接（支持国际服 + 腾讯国服）。"""
    rates = _get_dual_rates(atlas)
    realm = "cn" if str(body.get("realm") or "intl").lower() == "cn" else "intl"
    preset_key = str(body.get("preset") or "").strip()
    preset = WEIGHTED_PRESETS.get(preset_key)

    slot_key = str(body.get("slot") or (preset["slot"] if preset else "any")).strip()
    slot_info = TRADE2_SLOT_OPTIONS.get(slot_key, TRADE2_SLOT_OPTIONS["any"])

    min_sum = float(body.get("min_sum") if body.get("min_sum") not in (None, "") else (preset["min_sum"] if preset else 95))
    max_div = float(body.get("max_div") if body.get("max_div") not in (None, "") else (preset["max_div"] if preset else 0))
    min_ilvl = int(body.get("min_ilvl") or 0)
    open_suffix = bool(body.get("open_suffix"))
    open_prefix = bool(body.get("open_prefix"))
    exclude_corrupted = bool(body.get("exclude_corrupted", True))

    weights_in = body.get("weights")
    if not isinstance(weights_in, list) or not weights_in:
        weights_in = preset["weights"] if preset else WEIGHTED_PRESETS["res_life"]["weights"]

    must_in = body.get("must")
    if not isinstance(must_in, list):
        must_in = preset["must"] if preset else []

    weighted_filters = []
    human_weights = []
    for item in weights_in:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        w = float(item.get("w") or item.get("weight") or 1.0)
        st = TRADE2_STATS.get(key)
        if not st or w <= 0:
            continue
        weighted_filters.append({"id": st["id"], "value": {"weight": round(w, 2)}})
        human_weights.append(f"{st['label']} ×{w:g}")

    and_filters = []
    human_must = []
    for item in must_in:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        mn = item.get("min")
        st = TRADE2_STATS.get(key)
        if not st or mn in (None, ""):
            continue
        and_filters.append({"id": st["id"], "value": {"min": float(mn)}})
        human_must.append(f"{st['label']} ≥ {mn}")

    if open_suffix:
        and_filters.append({"id": TRADE2_STATS["empty_suffix"]["id"], "value": {"min": 1}})
        human_must.append("至少 1 个空后缀")
    if open_prefix:
        and_filters.append({"id": TRADE2_STATS["empty_prefix"]["id"], "value": {"min": 1}})
        human_must.append("至少 1 个空前缀")

    stats_groups: list[dict[str, Any]] = []
    if and_filters:
        stats_groups.append({"type": "and", "filters": and_filters})
    if weighted_filters:
        stats_groups.append({
            "type": "weight",
            "value": {"min": round(min_sum, 1)},
            "filters": weighted_filters,
        })
    if not stats_groups:
        stats_groups = [{"type": "and", "filters": []}]

    filters_obj: dict[str, Any] = {}
    if slot_info["cat"]:
        filters_obj["type_filters"] = {"filters": {"category": {"option": slot_info["cat"]}}}
    if max_div > 0:
        filters_obj["trade_filters"] = {
            "filters": {"price": {"max": max_div, "option": "divine"}}
        }
    misc_f: dict[str, Any] = {}
    if min_ilvl > 0:
        misc_f["ilvl"] = {"min": min_ilvl}
    if exclude_corrupted:
        misc_f["corrupted"] = {"option": "false"}
    if misc_f:
        filters_obj["misc_filters"] = {"filters": misc_f}

    query_payload = {
        "query": {
            "status": {"option": "available"},
            "stats": stats_groups,
            "filters": filters_obj,
        },
        "sort": {"price": "asc"},
    }
    q_str = urllib.parse.quote(json.dumps(query_payload, ensure_ascii=False, separators=(",", ":")))
    intl_lg = str(body.get("intl_league") or rates["intl_league"]).strip()
    cn_lg = str(body.get("cn_league") or rates["cn_league"]).strip()

    intl_url = f"https://www.pathofexile.com/trade2/search/poe2/{urllib.parse.quote(intl_lg)}?q={q_str}"
    cn_url = f"https://poe.game.qq.com/trade2/search/poe2/{urllib.parse.quote(cn_lg)}?q={q_str}"

    return {
        "ok": True,
        "realm": realm,
        "slot_label": slot_info["label"],
        "min_sum": min_sum,
        "max_div": max_div,
        "intl_url": intl_url,
        "cn_url": cn_url,
        "active_url": cn_url if realm == "cn" else intl_url,
        "summary": {
            "weights": human_weights,
            "must": human_must,
            "tip": (preset or {}).get("tip", "使用官方异步秒买 + 在线双态过滤，按价格从低到高直达捡漏。"),
        },
        "query_payload": query_payload,
    }


# ---------------------------------------------------------------------------
# 3. 957 涂油省钱反查器（复用实时双服液化情感市价）
# ---------------------------------------------------------------------------
def _extract_short_emotion(full_name: str) -> str:
    s = (full_name or "").strip()
    m = re.search(r"液化(.+)$", s)
    return m.group(1).strip() if m else s


def _emotion_price_index(atlas) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    rates = _get_dual_rates(atlas)
    by_en, by_cn, _ = get_item_price_map(atlas)
    cn_snap = load_cn_market_cache()
    cn_map = {str(c.get("name_en") or "").lower(): c for c in (cn_snap.get("items") or []) if c.get("name_en")}

    # 收集所有在 957 涂油配方中真正出现的液化情感名称（排除远古版）
    used_full: set[str] = set()
    for an in (atlas.anoints or []):
        for ef in (an.get("emotions_full") or []):
            if ef:
                used_full.add(str(ef).strip())

    emo_prices: dict[str, dict[str, Any]] = {}
    catalog: list[dict[str, Any]] = []
    seen_short: set[str] = set()

    for emo in (getattr(atlas, "emotions", None) or []):
        full_nm = (emo.get("name") or "").strip()
        en_nm = (emo.get("english_name") or emo.get("name_en") or "").strip()
        if not full_nm:
            continue
        if "远古" in full_nm or en_nm.lower().startswith("ancient "):
            continue
        if used_full and full_nm not in used_full:
            continue
        short_nm = _extract_short_emotion(full_nm)
        hit = by_en.get(en_nm.lower()) or by_cn.get(full_nm)
        cn_hit = cn_map.get(en_nm.lower())
        div_v = float(hit.get("divine") or 0) if hit else 0.005
        intl_e = float(hit.get("exalted") or div_v * rates["intl_de"]) if hit else round(div_v * rates["intl_de"], 1)
        cn_div = float(cn_hit.get("divine") or div_v) if cn_hit else div_v
        cn_e = float(cn_hit.get("exalted") or cn_div * rates["cn_de"]) if cn_hit else round(cn_div * rates["cn_de"], 1)
        rec = {
            "name": full_nm,
            "short": short_nm,
            "en": en_nm,
            "divine": round(div_v, 4),
            "intl_ex": round(intl_e, 1),
            "cn_ex": round(cn_e, 1),
        }
        for key in (short_nm, full_nm, en_nm.lower()):
            if key:
                emo_prices[key] = rec
        if short_nm not in seen_short:
            seen_short.add(short_nm)
            catalog.append(rec)

    catalog.sort(key=lambda x: x["intl_ex"])
    return emo_prices, catalog, rates


def lookup_anoints_with_prices(
    atlas,
    *,
    query: str = "",
    owned_emotions: list[str] | None = None,
    max_budget_ex: float = 0.0,
    realm: str = "intl",
    only_anoint_only: bool = False,
    limit: int = 40,
) -> dict[str, Any]:
    """涂油省钱反查：支持「已有液化情感能涂哪些大点」与「目标属性最省钱平替排行」。"""
    emo_prices, unique_emos, rates = _emotion_price_index(atlas)
    owned_raw = [str(x).strip() for x in (owned_emotions or []) if str(x).strip()]
    owned_set = {_extract_short_emotion(x) for x in owned_raw} | set(owned_raw)
    kws = [k.strip().lower() for k in (query or "").split() if k.strip()]
    is_cn = realm == "cn"

    out = []
    for an in (atlas.anoints or []):
        if only_anoint_only and not an.get("anoint_only"):
            continue
        nm = str(an.get("name") or "")
        en = str(an.get("english_name") or "")
        stats = [str(s) for s in (an.get("stats") or []) if s]
        emos_full = [str(e).strip() for e in (an.get("emotions_full") or []) if e]
        emos_short = [str(e).strip() for e in (an.get("emotions_short") or []) if e] or [_extract_short_emotion(e) for e in emos_full]
        if not emos_short:
            continue

        # 已有液化情感反查模式：所选情感必须覆盖配方中的所有种类
        if owned_set:
            if not all((e in owned_set) or (f in owned_set) for e, f in zip(emos_short, emos_full or emos_short)):
                continue

        blob = f"{nm} {en} {' '.join(stats)} {' '.join(emos_short)} {' '.join(emos_full)}".lower()
        if kws and not all(k in blob for k in kws):
            continue

        tot_div = 0.0
        tot_intl_e = 0.0
        tot_cn_e = 0.0
        for idx, e_short in enumerate(emos_short):
            e_full = emos_full[idx] if idx < len(emos_full) else e_short
            ep = emo_prices.get(e_full) or emo_prices.get(e_short)
            if ep:
                tot_div += ep["divine"]
                tot_intl_e += ep["intl_ex"]
                tot_cn_e += ep["cn_ex"]
            else:
                tot_div += 0.005
                tot_intl_e += 2.0
                tot_cn_e += 0.8

        eff_ex = tot_cn_e if is_cn else tot_intl_e
        if max_budget_ex > 0 and eff_ex > max_budget_ex:
            continue

        out.append({
            "name": nm,
            "english_name": en,
            "anoint_only": bool(an.get("anoint_only")),
            "emotions": emos_short,
            "emotions_full": emos_full,
            "recipe_str": " + ".join(emos_short),
            "stats": stats,
            "cost_div": round(tot_div, 3),
            "cost_intl_ex": round(tot_intl_e, 1),
            "cost_cn_ex": round(tot_cn_e, 1),
            "cost_active_ex": round(eff_ex, 1),
        })

    # 有关键词搜索时按性价比（低价在前，涂油专属略优）排序；反查已有情感时高价值大点在前
    if owned_set and not kws:
        out.sort(key=lambda x: (-int(x["anoint_only"]), -x["cost_div"], x["name"]))
    else:
        out.sort(key=lambda x: (x["cost_active_ex"], -int(x["anoint_only"]), x["name"]))

    return {
        "ok": True,
        "realm": realm,
        "rates": rates,
        "total_matched": len(out),
        "emotions_catalog": unique_emos,
        "items": out[: max(1, min(limit, 80))],
    }


# ---------------------------------------------------------------------------
# 4. PoE2 1.0 异界打金策略 ROI 计算器（国际服 vs 腾讯国服实时对比）
# ---------------------------------------------------------------------------
def compute_farming_roi(atlas, *, maps_per_hour: float = 16.0) -> dict[str, Any]:
    """基于实时双服市价，核算 6 大 1.0 主流异界打金策略的单图投入、回本线与每小时净收益(D/hr)。"""
    rates = _get_dual_rates(atlas)
    by_en, by_cn, _ = get_item_price_map(atlas)
    cn_snap = load_cn_market_cache()
    cn_map = {str(c.get("name_en") or "").lower(): c for c in (cn_snap.get("items") or []) if c.get("name_en")}

    def _p(en_name: str, default_div: float) -> tuple[float, float]:
        it = by_en.get(en_name.lower())
        intl_d = float(it.get("divine") or default_div) if it else default_div
        cn_hit = cn_map.get(en_name.lower())
        cn_d = float(cn_hit.get("divine") or intl_d) if cn_hit else intl_d
        return intl_d, cn_d

    # 动态抓取当下真实核心产出物价
    whittling_i, whittling_c = _p("Omen of Whittling", 3.1)
    light_i, light_c = _p("Omen of Light", 4.8)
    echoes_i, echoes_c = _p("Omen of Abyssal Echoes", 2.3)
    jaw_i, jaw_c = _p("Ancient Jawbone", 1.5)
    breachstone_i, breachstone_c = _p("Breachstone", 0.9)
    simu_i, simu_c = _p("Simulacrum", 1.8)
    arch_i, arch_c = _p("Architect's Orb", 8.0)
    origin_i, origin_c = _p("Origin Core", 12.0)

    mph = max(4.0, min(40.0, float(maps_per_hour or 16.0)))

    strategies_def = [
        {
            "id": "ritual_omens",
            "name": "驱灵仪式 · 三石板高阶预兆印钞流",
            "tier": "S 级 · 中后期抗通胀首选",
            "master": "贾多 (Jado) / 多里亚尼 (Doryani)",
            "tablets": "3× 驱灵先驱石板（额外祭坛 + 重骰减费 + 延迟加权）",
            "atlas_focus": "75 点核心树拉满驱灵重骰与祭坛贡品 + 异界地图数量",
            "cost_per_map_d": 0.18,
            "gross_intl_d": round(0.14 + whittling_i * 0.018 + light_i * 0.016 + echoes_i * 0.14 + 0.10, 3),
            "gross_cn_d": round(0.14 + whittling_c * 0.019 + light_c * 0.017 + echoes_c * 0.14 + 0.10, 3),
            "key_drops": [
                f"消减预兆 ({whittling_i:.2f}D)",
                f"光明预兆 ({light_i:.2f}D)",
                f"深渊回响预兆 ({echoes_i:.2f}D)",
            ],
            "regex_cn": '"!无法回复|最大抗性" "稀有度|数量|仪式"',
            "regex_en": '"!cannot reg|maximum player res" "rarity|quantity|ritual"',
            "risk": "低（节奏稳，依赖预兆出货但方差极可控）",
        },
        {
            "id": "abyss_bones",
            "name": "深渊亵渎 · 远古骨头 + 深渊凝视专线",
            "tier": "S 级 · 做装大户刚需稳定变现",
            "master": "多里亚尼 (Doryani)",
            "tablets": "3× 深渊先驱石板（额外深渊裂隙 + 深渊首领掉率）",
            "atlas_focus": "深渊骨头掉率 + 额外稀有怪词缀 + 高阶引路石续航",
            "cost_per_map_d": 0.15,
            "gross_intl_d": round(0.14 + jaw_i * 0.055 + echoes_i * 0.22 + 0.11, 3),
            "gross_cn_d": round(0.14 + jaw_c * 0.058 + echoes_c * 0.22 + 0.11, 3),
            "key_drops": [
                f"远古颚骨/肋骨/锁骨 ({jaw_i:.2f}D)",
                "深渊凝视 (阿曼娜姆/古加尔)",
                "库勒马克邀请门票",
            ],
            "regex_cn": '"!无法回复|穿透" "稀有度|怪物群"',
            "regex_en": '"!cannot reg|penetrates" "rarity|pack size"',
            "risk": "中（深渊混沌弹幕多，务必把混沌抗拉到 50%+）",
        },
        {
            "id": "breach_delirium",
            "name": "裂隙 + 迷雾灌注满油清屏流",
            "tier": "S 级 · 速刷清屏流派印钞天花板",
            "master": "希尔达 (Hilda)",
            "tablets": "3× 裂隙先驱石板（怪群密度 + 催化剂/裂片翻倍）+ 液化情感灌注",
            "atlas_focus": "裂隙怪群 + 物品稀有度/数量 + 额外稀有怪",
            "cost_per_map_d": 0.24,
            "gross_intl_d": round(0.16 + breachstone_i * 0.24 + simu_i * 0.055 + 0.16, 3),
            "gross_cn_d": round(0.16 + breachstone_c * 0.25 + simu_c * 0.055 + 0.16, 3),
            "key_drops": [
                f"裂隙石 ({breachstone_i:.2f}D) & 精炼催化剂",
                f"拟像裂片 / 门票 ({simu_i:.2f}D)",
                "40%品质裂隙戒指胚子 & 原始神圣掉落",
            ],
            "regex_cn": '"!无法回复|最大抗性|时空锁链" "怪物群|稀有度|裂隙"',
            "regex_en": '"!cannot reg|maximum player res|temporal" "pack size|rarity|breach"',
            "risk": "中高（吃清屏效率与帧率，建议配合本站 INI 团战稳帧）",
        },
        {
            "id": "expedition_logbook",
            "name": "先祖秘藏远征 · 炸坟日志 + 符文碎片流",
            "tier": "A+ 级 · 开荒中期稳赚不赔",
            "master": "贾多 (Jado)",
            "tablets": "3× 远征先驱石板（炸药范围 + 符文怪数量 + 日志掉率）",
            "atlas_focus": "远征残骸加成 + 保险箱/通货掉落",
            "cost_per_map_d": 0.09,
            "gross_intl_d": 0.36,
            "gross_cn_d": 0.35,
            "key_drops": ["远征日志 (高物等可自刷欧罗什)", "符文碎片 & 刷新通货", "稳定原生崇高/混沌"],
            "regex_cn": '"!无法回复|免疫" "数量|怪物群"',
            "regex_en": '"!cannot reg" "quantity|pack size"',
            "risk": "极低（注意炸坟别勾到免疫你主力伤害的残骸！）",
        },
        {
            "id": "pinnacle_boss",
            "name": "巅峰首领专精（阿兹里红皇后 / 双仲裁官攻坚）",
            "tier": "S 级 · 高方差暴利攻坚",
            "master": "希尔达 (Hilda)",
            "tablets": "堡垒路线速通 + 门票直冲（需高单体爆发 ≥ 300万+ DPS）",
            "atlas_focus": "地图 Boss 掉落 + 危机碎片/要塞加速",
            "cost_per_map_d": 0.70,
            "gross_intl_d": round(1.38 + arch_i * 0.25 + origin_i * 0.14, 3),
            "gross_cn_d": round(1.38 + arch_c * 0.26 + origin_c * 0.15, 3),
            "key_drops": [
                f"建筑师宝珠 ({arch_i:.2f}D) & 献祭宝珠",
                f"起源核心 ({origin_i:.2f}D) & 信念棱镜",
                "阿兹里的圣礼 / 专属追梦暗金",
            ],
            "regex_cn": '"!最大抗性|穿透|暴击"',
            "regex_en": '"!maximum player res|penetrates|critical"',
            "risk": "高（门票成本高、需熟悉机制，单次出大货即翻倍）",
        },
        {
            "id": "starter_sustain",
            "name": "1.0 开荒 T1–T15 图库续航 + 征服者据点流",
            "tier": "A 级 · 零成本起步",
            "master": "多里亚尼 (Doryani)",
            "tablets": "白捡石板即可（重点先点满 75 点核心树与解锁 3 石板槽）",
            "atlas_focus": "引路石阶数+1 / 掉率续航 + 征服者要塞据点 + 精华",
            "cost_per_map_d": 0.03,
            "gross_intl_d": 0.24,
            "gross_cn_d": 0.24,
            "key_drops": ["高阶 T15 引路石自给自足", "基础/强效精华与原生通货", "高物等 iLvl 82 热门做装白底"],
            "regex_cn": '"!无法回复|最大抗性|穿透"',
            "regex_en": '"!cannot reg|maximum player res|penetrates"',
            "risk": "极低（适合刚通关 6 章 0–3D 资金起号）",
        },
    ]

    out = []
    for s in strategies_def:
        cost = s["cost_per_map_d"]
        net_i = max(0.02, round(s["gross_intl_d"] - cost, 3))
        net_c = max(0.02, round(s["gross_cn_d"] - cost, 3))
        # Boss 攻坚每小时按 6 次，普通图按用户设定 mph
        eff_mph = 6.0 if s["id"] == "pinnacle_boss" else mph
        out.append({
            **s,
            "eff_mph": eff_mph,
            "net_per_map_intl_d": net_i,
            "net_per_map_cn_d": net_c,
            "intl_d_per_hr": round(net_i * eff_mph, 2),
            "cn_d_per_hr": round(net_c * eff_mph, 2),
            "cost_per_map_intl_e": round(cost * rates["intl_de"], 1),
            "cost_per_map_cn_e": round(cost * rates["cn_de"], 1),
        })

    out.sort(key=lambda x: -x["intl_d_per_hr"])
    return {"ok": True, "rates": rates, "maps_per_hour": mph, "strategies": out}


# ---------------------------------------------------------------------------
# 5. 1.0 新手/回归 30 秒选流派向导
# ---------------------------------------------------------------------------
def run_build_wizard(goal: str = "allround", playstyle: str = "any", budget: str = "starter") -> dict[str, Any]:
    """根据 3 个极简问题从 60+ 实战流派库精准匹配 Top 3 推荐构筑。"""
    kb = load_meta_builds()
    builds = kb.get("builds") or []
    g = (goal or "allround").lower()
    ps = (playstyle or "any").lower()
    bg = (budget or "starter").lower()

    scored = []
    for b in builds:
        s = 50.0
        reasons: list[str] = []
        tags_blob = " ".join([
            str(b.get("title") or ""),
            str(b.get("ascendancy") or ""),
            str(b.get("defense_archetype") or ""),
            str(b.get("damage_type") or ""),
            str(b.get("budget_tier") or ""),
            " ".join(b.get("playstyle_tags") or []),
            " ".join(b.get("core_skills") or []),
        ]).lower()
        b_min = float(b.get("budget_min_d") or 10)
        tier = str(b.get("tier") or "")

        if "s+" in tier.lower() or tier.upper().startswith("S"):
            s += 10
        if str(b.get("season") or "").startswith("1.0") or "1.0" in str(b.get("season_name") or ""):
            s += 8

        # 目标匹配
        if g == "speed":
            if any(k in tags_blob for k in ("速刷", "清屏", "弓", "电箭", "骑鸟", "闪电", "移速", "战矛", "电球")):
                s += 22
                reasons.append("清屏跑速极快，契合刷图搬砖节奏")
        elif g == "boss":
            if any(k in tags_blob for k in ("攻坚", "boss", "爆发", "单体", "暴击", "血法", "猛击", "毒", "图腾")):
                s += 22
                reasons.append("高单体爆发与机制容错，专攻巅峰首领")
        elif g == "tank":
            if any(k in tags_blob for k in ("硬核", "坦", "白甲", "奇塔弗", "格挡", "战争使者", "ci", "护盾", "巫妖", "盾墙", "生存")):
                s += 26
                reasons.append("硬核高承伤防御体系，极难暴毙")
        else:
            if any(k in tags_blob for k in ("开荒", "全能", "平滑", "锐眼", "巫妖", "战术家", "奇塔弗", "毒")):
                s += 16
                reasons.append("开荒到 T15 过渡丝滑，无明显卡关断档")

        # 手感匹配
        if ps == "chill":
            if any(k in tags_blob for k in ("一键", "召唤", "图腾", "自动", "触发", "伙伴", "躲闪", "巫妖", "白甲")):
                s += 22
                reasons.append("操作极简安逸，不累手")
        elif ps == "ranged":
            if any(k in tags_blob for k in ("弓", "战弩", "箭", "投射物", "锐眼", "追猎", "战术家", "战矛")):
                s += 24
                reasons.append("远程安全输出距离，走位拉扯舒适")
        elif ps == "caster":
            if any(k in tags_blob for k in ("法术", "电球", "彗星", "大法师", "血法", "巫妖", "萨满", "时空", "火")):
                s += 24
                reasons.append("法术技能华丽且清场覆盖面广")
        elif ps == "melee":
            if any(k in tags_blob for k in ("近战", "猛击", "武圣", "节杖", "奇塔弗", "泰坦", "战争使者", "剑", "锤")):
                s += 24
                reasons.append("扎实的近战打击感与高防御底盘")
        elif ps == "minion":
            if any(k in tags_blob for k in ("召唤", "魔侍", "伙伴", "灵魂行者", "图腾", "弩炮")):
                s += 28
                reasons.append("召唤/图腾自动索敌，开荒攻坚皆省心")

        # 预算匹配
        if bg == "starter":
            if b_min <= 8 or any(k in tags_blob for k in ("开荒", "低造价", "零成本", "白板")):
                s += 20
                reasons.append("开荒低造价即可直接成型跑通")
            elif b_min >= 40:
                s -= 18
        elif bg == "mid":
            if 5 <= b_min <= 45:
                s += 15
                reasons.append("中端预算性价比极高")
        elif bg == "endgame":
            if b_min >= 25 or "s+" in tier.lower():
                s += 16
                reasons.append("后期上限极高，吃投资回报爆炸")

        if not reasons:
            reasons.append("1.0 版本强度经实战检验，攻防闭环完整")

        scored.append({
            "id": b.get("id") or "",
            "title": b.get("title") or "",
            "ascendancy": b.get("ascendancy") or "",
            "tier": tier or "S",
            "budget_tier": b.get("budget_tier") or f"~{int(b_min)}D",
            "defense_archetype": b.get("defense_archetype") or "",
            "core_skills": (b.get("core_skills") or [])[:4],
            "key_uniques": (b.get("key_uniques") or [])[:3],
            "match_pct": int(min(99, max(62, round(s)))),
            "reasons": reasons[:3],
            "summary": (b.get("why_it_works") or [""])[0][:140],
        })

    scored.sort(key=lambda x: -x["match_pct"])
    # 保证 Top 3 升华尽量多样化
    picked = []
    used_asc = set()
    for item in scored:
        if len(picked) >= 3:
            break
        if item["ascendancy"] not in used_asc or len(scored) < 6:
            picked.append(item)
            used_asc.add(item["ascendancy"])
    return {"ok": True, "recommendations": picked}


# ---------------------------------------------------------------------------
# 6. 暴毙一键体检诊室（PoB2 1.0 短板硬扫描 + 按花费排序的 3 步改车单）
# ---------------------------------------------------------------------------
def run_death_checkup(atlas, body: dict[str, Any]) -> dict[str, Any]:
    """根据导入的角色面板或手动填入的攻防数值，硬核诊断 T15/巅峰暴毙根因并输出 3 步改车单。"""
    realm = "cn" if str(body.get("realm") or "intl").lower() == "cn" else "intl"
    target_tier = str(body.get("target_tier") or "t15").lower()  # t1 | t15 | pinnacle

    # 如果传入了 PoB2 数据，直接调用真实 1.0 计算引擎
    calc = None
    if body.get("main_node_ids") or body.get("equipment"):
        try:
            calc = calculate_pob2_build(
                class_name=str(body.get("class_name") or ""),
                ascendancy_name=str(body.get("ascendancy_name") or ""),
                level=int(body.get("level") or 90),
                main_node_ids=body.get("main_node_ids") or [],
                asc_node_ids=body.get("asc_node_ids") or [],
                equipment=body.get("equipment") or [],
                jewels=body.get("jewels") or [],
                skills=body.get("skills") or [],
                selected_skill=str(body.get("selected_skill") or ""),
            )
        except Exception:
            calc = None

    def _num(key: str, calc_path: tuple[str, ...], default: float) -> float:
        if body.get(key) not in (None, ""):
            return float(body[key])
        if calc:
            cur: Any = calc
            for p in calc_path:
                cur = cur.get(p) if isinstance(cur, dict) else None
            if cur is not None:
                return float(cur)
        return default

    life = _num("life", ("defense", "life"), 1800)
    es = _num("es", ("defense", "energy_shield"), 0)
    armour = _num("armour", ("defense", "armour"), 0)
    evasion = _num("evasion", ("defense", "evasion"), 0)
    deflection = _num("deflection_pct", ("defense", "deflection_chance_pct"), 0)
    fire_res = _num("fire_res", ("defense", "fire_res"), 75)
    cold_res = _num("cold_res", ("defense", "cold_res"), 75)
    light_res = _num("light_res", ("defense", "light_res"), 75)
    chaos_res = _num("chaos_res", ("defense", "chaos_res"), 0)
    spirit = _num("spirit", ("defense", "spirit"), 100)
    is_ci = bool(body.get("is_ci") or life <= 10)
    has_es_recovery = bool(body.get("has_es_recovery", False))

    issues: list[dict[str, Any]] = []
    score = 100

    # 1) 元素抗性未满 75%（头号暴毙元凶！）
    min_ele = min(fire_res, cold_res, light_res)
    if min_ele < 75:
        gap = round(75 - min_ele)
        dmg_mult = round((100 - min_ele) / 25.0, 2)
        score -= min(42, int(gap * 1.4))
        trade = build_weighted_trade_search(atlas, {"realm": realm, "preset": "res_life", "slot": "ring", "min_sum": max(80, gap * 2), "max_div": 1})
        issues.append({
            "severity": "critical",
            "title": f"三系元素抗性未满 75%（最低仅 {min_ele:.0f}%，承受元素伤高达满抗时的 {dmg_mult}×！）",
            "why": f"PoE2 通关 6 章后永久承受 -60% 元素抗惩罚，全身原始抗需各堆满 135%。你当前最低抗仅 {min_ele:.0f}%，任意 T15 蓝/黄怪元素地板就能直接秒杀。",
            "fix": f"第一步（花 10–40E 立刻解决）：用下方加权总和搜装换掉 1 枚低抗戒指/腰带，并在空插槽临时插对应元素符文把三抗顶满 75%！",
            "cost_tier": "极低 (10–40E)",
            "trade_url": trade["active_url"],
        })

    # 2) 混沌抗性严重偏低（PoE2 2× 伤 ES + 毒/流血穿透！）
    chaos_req = 60 if target_tier == "pinnacle" else (35 if target_tier == "t15" else 15)
    if (not is_ci) and chaos_res < chaos_req:
        score -= 24 if es >= 1500 else 16
        trade = build_weighted_trade_search(atlas, {"realm": realm, "preset": "chaos_fix", "slot": "ring", "max_div": 2})
        es_note = "你的能量护盾极高，而 PoE2 中混沌击中对 ES 造成 **200% 双倍伤害**，且中毒/流血直接穿透 ES 扣血！" if es >= 1200 else "深渊/驱灵仪式大量混沌弹幕与毒池会直接穿透秒杀低混抗角色。"
        issues.append({
            "severity": "critical" if (es >= 1500 or chaos_res < 10) else "high",
            "title": f"混沌抗性仅 {chaos_res:.0f}%（低于 {target_tier.upper()} 安全线 {chaos_req}%）",
            "why": es_note,
            "fix": "优先更换 1 枚带 25%+ 混沌抗的紫晶戒指或腰带，直接把混沌抗拉过 40%–75%（纯 ES 流派可考虑直接转型异灵之体 CI）。",
            "cost_tier": "低 (0.5–2D)",
            "trade_url": trade["active_url"],
        })

    # 3) 有效血+盾底盘不足
    pool = es if is_ci else (life + es)
    pool_req = 5500 if target_tier == "pinnacle" else (3200 if target_tier == "t15" else 2000)
    if pool < pool_req:
        score -= 20
        preset_pick = "es_res" if es > life else "res_life"
        trade = build_weighted_trade_search(atlas, {"realm": realm, "preset": preset_pick, "slot": "body", "max_div": 3})
        issues.append({
            "severity": "high",
            "title": f"有效血盾总池偏薄（当前 {int(pool)}，{target_tier.upper()} 建议 ≥ {pool_req}）",
            "why": "一击线不足会导致吃任何不可闪避的红光 Boss 技能或稀有怪暴击重锤直接猝死。",
            "fix": "胸甲和头盔提供全身 50%+ 本地防御基础值：直接用市集加权链接换一件高基底血/ES 胸甲（打满 20% 品质），一击线立刻暴涨 30%+。",
            "cost_tier": "中 (1–3D)",
            "trade_url": trade["active_url"],
        })

    # 4) ES 流派缺少急救恢复（康复 / 鬼舞）
    if es >= 1500 and not has_es_recovery:
        score -= 14
        issues.append({
            "severity": "high",
            "title": "高护盾构筑未开启现代 ES 急救技能（康复 / 幽灵舞步）",
            "why": "PoE2 旧版幽冥盛宴已改为召唤物复活，护盾受击打断充能后若无主动/受击急救手段，连续吃两下小怪平 A 就会空盾暴毙。",
            "fix": "零成本立解：腾出 30 精魂开启「康复 (Convalescence)」（关键时刻强制 3.5s 不可打断回满盾），EV+ES 流派同步开启「幽灵舞步 (Ghost Dance)」。",
            "cost_tier": "0 成本（改技能宝石）",
            "trade_url": "",
        })

    # 5) 护甲 / 闪避偏转减伤层偏弱
    if armour > 0 and armour < 18000 and evasion < 8000 and es < 3500:
        pdr_5k = round((armour / (armour + 50000)) * 100, 1)
        score -= 12
        issues.append({
            "severity": "medium",
            "title": f"护甲值 {int(armour)} 面对 T15 重击减伤仅 {pdr_5k}%（PoE2 护甲公式为 AR/(AR+10×DMG)）",
            "why": "PoE2 护甲公式比 1 代苛刻整整一倍，面对 5,000 原始物理重击时浅堆 1 万护甲几乎无法防秒杀。",
            "fix": "将胸甲/盾牌换成高基础护甲底材并找「护甲同样作用于元素伤害」后缀，或补足 50% 格挡上限 + 偏转层。",
            "cost_tier": "中 (2–5D)",
            "trade_url": "",
        })
    elif evasion >= 6000 and deflection < 35 and es < 3500:
        score -= 10
        issues.append({
            "severity": "medium",
            "title": f"纯闪避流偏转率仅 {deflection:.0f}%，脸黑漏闪极易一刀秒",
            "why": "0.3.0 移除移灵换影后，闪避流必须靠二段防御「偏转 (Deflection)」提供 -40% 击中减伤来兜底。",
            "fix": "在护甲/手套/鞋子后缀补「闪避值转化为偏转值」，并开启「风舞者 (Wind Dancer)」显著拔高防秒杀容错。",
            "cost_tier": "低 (0.5–2D)",
            "trade_url": "",
        })

    # 6) 精魂不足 100（大概率漏了 1.0 剧情永久精魂！）
    if spirit < 100:
        score -= 8
        issues.append({
            "severity": "medium",
            "title": f"基础精魂仅 {int(spirit)}（疑似漏拿 1.0 剧情永久 +100 精魂！）",
            "why": "通关主线可免费拿满 100 基础精魂（Act 1 迷雾之王 +30、Act 3 泥沼女巫 +30、终盘/间章首领 +40），漏掉会直接少开 1 个保命光环。",
            "fix": "0 成本立解：打开本站「实用工坊 → 1.0 开荒奖励」核对漏掉的精魂 Boss，2 分钟回去补杀立刻白嫖精魂！",
            "cost_tier": "0 成本（补支线）",
            "trade_url": "",
        })

    score = max(15, min(100, score))
    rank = "铁壁稳健" if score >= 85 else ("轻度短板" if score >= 65 else ("高危脆皮" if score >= 45 else "极度易暴毙"))
    top3_steps = issues[:3]

    ai_prompt = (
        f"请帮我做 PoE2 1.0 T15/巅峰暴毙深度改车方案：当前面板 生命 {int(life)} / 护盾 {int(es)} / "
        f"护甲 {int(armour)} / 闪避 {int(evasion)} / 偏转 {deflection:.0f}% / "
        f"四抗 火{fire_res:.0f}% 冰{cold_res:.0f}% 电{light_res:.0f}% 混{chaos_res:.0f}% / 精魂 {int(spirit)}。"
        f"体检已发现短板：{'；'.join(x['title'] for x in top3_steps) or '常规优化'}。"
        f"请按预算从低到高给出具体 3 步改车顺序（精确到部位词缀、光环调整与避坑红线）。"
    )

    return {
        "ok": True,
        "health_score": score,
        "health_rank": rank,
        "panel": {
            "life": int(life),
            "es": int(es),
            "pool": int(pool),
            "armour": int(armour),
            "evasion": int(evasion),
            "deflection_pct": round(deflection, 1),
            "fire_res": round(fire_res, 1),
            "cold_res": round(cold_res, 1),
            "light_res": round(light_res, 1),
            "chaos_res": round(chaos_res, 1),
            "spirit": int(spirit),
        },
        "issues": issues,
        "top3_plan": top3_steps,
        "ai_prompt": ai_prompt,
    }
