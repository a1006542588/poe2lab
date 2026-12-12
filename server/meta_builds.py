"""PoE2 真实高阶天梯构筑（全 5 个已开服赛季 0.2–0.5.5 共 60 套蓝图 · 全 23 成熟升华 · PoB2 引擎实算 DPS/EHP）检索与对比引擎。

注：1.0《瓦尔克拉斯征服者》定于北京时间 2026-12-12 12:00 正式开服，开服前暂不虚构 1.0 天梯 BD。
让 AI Agent 与前端「多 BD 实战参考」面板能按赛季、升华、防御体系、预算档位、玩法标签、技能、暗金或机制关键词，
秒级查到真实成型 BD 的完整配装/技能连法蓝图、PoB2 实算数值分析与横向多 BD 对比。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
META_BUILDS_PATH = ROOT / "output" / "wiki" / "poe_ninja_meta_builds.json"

_LOCK = threading.Lock()
_CACHE: dict[str, Any] | None = None
_CACHE_MTIME: float = 0.0

_SYNONYMS: dict[str, list[str]] = {
    "古灵": ["古灵使徒斗士", "Gemling Legionnaire", "嵌宝美玉", "三色平票", "BD-01"],
    "gemling": ["古灵使徒斗士", "Gemling Legionnaire", "躲闪时施放", "嵌宝美玉"],
    "躲闪": ["躲闪时施放", "Cast on Dodge", "飞行法令", "灰烬连射"],
    "cod": ["躲闪时施放", "Cast on Dodge", "灰烬连射"],
    "灰烬": ["灰烬连射", "Ember Fusillade", "黑焰血誓", "西奥妮的怒火", "神主之握"],
    "群星": ["群星召唤", "The Stars Answer", "符文猎手的呼唤"],
    "黑焰": ["黑焰血誓", "Blackflame Covenant", "绝望", "凋零姿态"],
    "自爆": ["幻梦者之掌", "Palm of the Dreamer", "自爆车", "连爆"],
    "武圣": ["武圣", "Martial Artist", "符文经脉", "空明拳", "虚空魅影", "旋龙", "BD-03"],
    "灵魂行者": ["灵魂行者", "Spirit Walker", "驯服野兽", "伙伴", "信念的棱镜", "BD-07"],
    "血法": ["命源法师", "血法师", "Blood Mage", "献祭之心", "阿图鲁伊的放血术", "BD-04"],
    "血法师": ["命源法师", "Blood Mage", "献祭之心", "阿图鲁伊的放血术", "BD-04"],
    "命源": ["命源法师", "血法师", "Blood Mage", "献祭之心"],
    "萨满": ["萨满", "Shaman", "众神之智", "绑定符文", "符文猎手的呼唤", "BD-02"],
    "神谕": ["神谕者", "Oracle", "纠缠实相", "无踪之道"],
    "风暴": ["风暴编织者", "Stormweaver", "大法师", "暴击时施放", "彗星落"],
    "时空": ["塑时术师", "时空调度师", "Chronomancer", "时空之肌", "乌崔德的星图"],
    "塑时": ["塑时术师", "时空调度师", "Chronomancer", "时空之肌"],
    "瓦拉煞": ["瓦拉煞的门徒", "Disciple of Varashta", "纳薇拉之裂", "巴雅"],
    "锐眼": ["锐眼", "Deadeye", "闪电箭矢", "引雷针", "恐喙鸟坐骑", "BD-05"],
    "追猎": ["追猎者", "Pathfinder", "阿拉卡力的欲望", "毒爆箭", "中毒", "BD-06"],
    "亚马逊": ["亚马逊", "Amazon", "闪电战矛", "冰川长枪", "裂隙领主的分歧"],
    "祈求者": ["祈求者", "Invoker", "幽寒打", "风暴乱舞", "幽灵舞步"],
    "夏乌拉": ["夏乌拉追随者", "Acolyte of Chayula", "闪现打击"],
    "驱炎": ["驱炎使", "Infernalist", "魔侍焚焰使", "束缚灵体", "修罗入魔"],
    "巫妖": ["巫妖", "Lich", "深渊巫妖", "精华吸取", "黑暗塑像", "康复", "BD-09"],
    "泰坦": ["泰坦", "Titan", "巨人神力", "诸天之锤", "元素护甲"],
    "战争": ["战争使者", "Warbringer", "先祖战士图腾", "护甲破损"],
    "铁匠": ["奇塔弗匠师", "Smith of Kitava", "匠人的杰作", "盾墙", "共振护盾", "BD-10"],
    "匠师": ["奇塔弗匠师", "Smith of Kitava", "匠人的杰作", "盾墙", "BD-10"],
    "战术": ["战术家", "Tactician", "可靠的计划", "双生视界", "画师之侍", "三位一体", "BD-08"],
    "猎巫": ["猎巫人", "Witchhunter", "电光散射", "震爆弹药", "法术护盾"],
    "仪祭": ["仪祭师", "Ritualist", "奇思妙想"],
    "战弩": ["电光散射", "震爆弹药", "爆炸射击", "高爆榴弹", "战术家", "猎巫人"],
    "召唤": ["灵魂行者", "驱炎使", "巫妖", "瓦拉煞的门徒", "魔侍", "驯服野兽", "布鲁特斯之脑"],
    "开荒": ["开荒低造价", "开荒", "巫妖", "奇塔弗匠师", "驱炎使", "泰坦", "猎巫人"],
    "坦克": ["硬核坦克", "奇塔弗匠师", "泰坦", "战争使者", "巫妖"],
    "乌崔德": ["乌崔德的出走", "乌崔德的预兆", "乌崔德的占卜", "乌崔德的星图"],
    "阿兹里": ["阿兹里的圣礼", "Atziri's Communion", "低血", "处决 III"],
    "低血": ["阿兹里的圣礼", "处决 III", "苦痛灵曲"],
    "凑色": ["嵌宝美玉", "奇术灌输", "护甲破坏者 II", "三色平票"],
    "拉其塔": ["拉其塔之流", "Rakiata's Flow", "反转"],
}


def load_meta_builds() -> dict[str, Any]:
    global _CACHE, _CACHE_MTIME
    with _LOCK:
        if not META_BUILDS_PATH.exists():
            return {"version": "", "patch_scope": "", "builds": []}
        mtime = META_BUILDS_PATH.stat().st_mtime
        if _CACHE is not None and mtime == _CACHE_MTIME:
            return _CACHE
        data = json.loads(META_BUILDS_PATH.read_text(encoding="utf-8"))
        _CACHE = data
        _CACHE_MTIME = mtime
        return data


_SEASON_ORDER = ("1.0", "0.5.5", "0.5", "0.4", "0.3", "0.2")
_SEASON_META = {
    "1.0": ("1.0 瓦尔克拉斯征服者", "Conquerors of Wraeclast"),
    "0.5.5": ("0.5.5 禁忌仪式", "Forbidden Rites"),
    "0.5": ("0.5 奥杜尔秘符", "Runes of Aldur"),
    "0.4": ("0.4 瓦尔命途", "Fate of the Vaal"),
    "0.3": ("0.3 深渊崛起", "Rise of the Abyssals"),
    "0.2": ("0.2 狩猎黎明", "Dawn of the Hunt"),
}
_DEFENSE_ORDER = ("纯护盾/CI", "闪避/偏转", "护甲/格挡", "魔力 MoM", "高血/符文结界")


def get_meta_build_facets(builds: list[dict]) -> dict[str, Any]:
    asc_counts: dict[str, int] = {}
    budget_counts: dict[str, int] = {}
    style_counts: dict[str, int] = {}
    season_counts: dict[str, int] = {}
    defense_counts: dict[str, int] = {}
    for b in builds:
        a = b.get("ascendancy") or ""
        if a:
            asc_counts[a] = asc_counts.get(a, 0) + 1
        bt = b.get("budget_tier") or ""
        if bt:
            budget_counts[bt] = budget_counts.get(bt, 0) + 1
        for tag in (b.get("playstyle_tags") or []):
            style_counts[tag] = style_counts.get(tag, 0) + 1
        sc = b.get("season") or ""
        if sc:
            season_counts[sc] = season_counts.get(sc, 0) + 1
        da = b.get("defense_archetype") or ""
        if da:
            defense_counts[da] = defense_counts.get(da, 0) + 1

    seasons_list = [
        {
            "code": code,
            "name": _SEASON_META.get(code, (code, ""))[0],
            "en": _SEASON_META.get(code, (code, ""))[1],
            "count": season_counts.get(code, 0),
        }
        for code in _SEASON_ORDER
        if season_counts.get(code, 0) > 0
    ]
    defenses_list = [
        {"name": d, "count": defense_counts.get(d, 0)}
        for d in _DEFENSE_ORDER
        if defense_counts.get(d, 0) > 0
    ]
    return {
        "seasons": seasons_list,
        "defenses": defenses_list,
        "ascendancies": sorted(asc_counts.keys()),
        "ascendancy_counts": asc_counts,
        "budgets": [x for x in ("开荒", "中造价", "终局", "镜子") if x in budget_counts],
        "budget_counts": budget_counts,
        "playstyles": sorted(style_counts.keys(), key=lambda k: -style_counts[k]),
        "round1_count": sum(1 for b in builds if b.get("round1_featured")),
    }


def search_meta_builds(
    query: str = "",
    ascendancy: str = "",
    skill: str = "",
    unique: str = "",
    budget: str = "",
    playstyle: str = "",
    season: str = "",
    defense: str = "",
    sort_by: str = "",
    only_round1: bool = False,
    limit: int = 5,
) -> dict[str, Any]:
    """按赛季、升华、防御体系、预算、玩法、技能、暗金、辅助或机制关键词检索真实高阶 PoE2 构筑蓝图与 PoB2 实算结果。"""
    data = load_meta_builds()
    all_builds = data.get("builds") or []
    facets = get_meta_build_facets(all_builds)
    limit = max(1, min(int(limit or 5), 100))

    asc_l = (ascendancy or "").strip().lower()
    sk_l = (skill or "").strip().lower()
    uq_l = (unique or "").strip().lower()
    bud_l = (budget or "").strip().lower()
    sty_l = (playstyle or "").strip().lower()
    sea_l = (season or "").strip().lower()
    def_l = (defense or "").strip().lower()
    sort_l = (sort_by or "").strip().lower()

    # 硬过滤条件（前端筛选器或 Agent 明确传参时）
    pool = []
    for b in all_builds:
        if only_round1 and not b.get("round1_featured"):
            continue
        if sea_l:
            sb = f"{b.get('season','')} {b.get('season_name','')} {b.get('season_en','')}".lower()
            if sea_l not in sb:
                continue
        if def_l and def_l not in (b.get("defense_archetype") or "").lower():
            continue
        if bud_l and bud_l not in (b.get("budget_tier") or "").lower():
            continue
        if sty_l and not any(sty_l in t.lower() for t in (b.get("playstyle_tags") or [])):
            continue
        if asc_l:
            a_blob = f"{b.get('ascendancy','')} {b.get('ascendancy_en','')} {b.get('title','')}".lower()
            # 兼容常用别名（血法师 -> 命源法师，时空调度师 -> 塑时术师）
            alias_hits = [asc_l] + [s.lower() for k, syns in _SYNONYMS.items() if k in asc_l or asc_l in k for s in syns]
            if not any(ah in a_blob for ah in alias_hits):
                continue
        pool.append(b)

    def _apply_sort(items: list[dict]) -> list[dict]:
        if sort_l == "dps":
            return sorted(items, key=lambda x: -(float((x.get("pob_calc") or {}).get("total_dps") or 0)))
        if sort_l == "ehp":
            return sorted(items, key=lambda x: -(float((x.get("pob_calc") or {}).get("ehp") or 0)))
        if sort_l in ("budget", "budget_asc"):
            return sorted(items, key=lambda x: (int(x.get("budget_min_d") or 9999), -(float((x.get("pob_calc") or {}).get("total_dps") or 0))))
        if sort_l == "season":
            s_rank = {c: i for i, c in enumerate(_SEASON_ORDER)}
            return sorted(items, key=lambda x: (s_rank.get(x.get("season") or "", 9), 0 if x.get("round1_featured") else 1, -(float((x.get("pob_calc") or {}).get("total_dps") or 0))))
        return items

    raw_terms = [
        t.strip().lower()
        for t in f"{query} {skill} {unique}".replace(",", " ").replace("，", " ").split()
        if t.strip()
    ]
    expanded: list[str] = list(raw_terms)
    for t in raw_terms:
        for k, syns in _SYNONYMS.items():
            if k in t or t in k:
                expanded.extend(s.lower() for s in syns)

    if not expanded:
        s_rank = {c: i for i, c in enumerate(_SEASON_ORDER)}
        ordered = sorted(
            pool,
            key=lambda x: (
                s_rank.get(x.get("season") or "", 9),
                0 if x.get("round1_featured") else 1,
                x.get("bd_code") or "ZZ",
                -(float((x.get("pob_calc") or {}).get("total_dps") or 0)),
            ),
        )
        ordered = _apply_sort(ordered)
        return {
            "patch_scope": data.get("patch_scope", ""),
            "total_catalog": len(all_builds),
            "round1_deep_count": facets["round1_count"],
            "matched_count": len(ordered[:limit]),
            "facets": facets,
            "builds": ordered[:limit],
        }

    scored: list[tuple[float, dict]] = []
    for b in pool:
        score = 3.0 if b.get("round1_featured") else 0.0
        title_blob = f"{b.get('bd_code','')} {b.get('season','')} {b.get('season_name','')} {b.get('defense_archetype','')} {b.get('title','')} {b.get('title_en','')} {b.get('ascendancy','')} {b.get('ascendancy_en','')} {b.get('archetype_tag','')}".lower()
        skills_blob = " ".join((b.get("core_skills") or []) + (b.get("key_supports") or [])).lower()
        uniques_blob = " ".join((b.get("key_uniques") or []) + (b.get("key_bases") or [])).lower()
        ds = b.get("deep_synergy") or {}
        why_blob = " ".join(
            (b.get("why_it_works") or [])
            + (b.get("keystones") or [])
            + (b.get("ascendancy_nodes") or [])
            + (b.get("creators") or [])
            + (b.get("defense_layers") or [])
            + (b.get("playstyle_tags") or [])
            + (ds.get("upgrade_priority") or [])
            + (ds.get("anti_synergy_traps") or [])
            + [
                b.get("damage_type") or "",
                b.get("craft_vs_buy_tips") or "",
                b.get("calc_analysis") or "",
                ds.get("core_loop") or "",
                ds.get("offense_math_why") or "",
                ds.get("defense_coupling_why") or "",
                ds.get("item_keystone_why") or "",
            ]
        ).lower()
        full_blob = f"{title_blob} {skills_blob} {uniques_blob} {why_blob}"

        if sk_l and sk_l in skills_blob:
            score += 36.0
        if uq_l and uq_l in uniques_blob:
            score += 36.0

        matched_any_raw = False
        for term in raw_terms:
            if term in title_blob:
                score += 24.0
                matched_any_raw = True
            elif term in skills_blob or term in uniques_blob:
                score += 18.0
                matched_any_raw = True
            elif term in why_blob:
                score += 11.0
                matched_any_raw = True

        matched_any_syn = False
        for syn in expanded[len(raw_terms):]:
            if syn in full_blob:
                score += 4.5
                matched_any_syn = True

        if matched_any_raw or matched_any_syn:
            scored.append((round(score, 2), b))

    scored.sort(key=lambda x: -x[0])
    top = [{**b, "relevance_score": sc} for sc, b in scored[:limit]]
    if sort_l in ("dps", "ehp", "budget", "budget_asc", "season"):
        top = _apply_sort(top)
    return {
        "patch_scope": data.get("patch_scope", ""),
        "total_catalog": len(all_builds),
        "round1_deep_count": facets["round1_count"],
        "matched_count": len(top),
        "facets": facets,
        "builds": top,
    }


def compare_meta_builds(targets: list[str]) -> dict[str, Any]:
    """横向拉取 2–4 套真实成型 BD（按 ID / BD-01 编号 / 关键词匹配）生成结构化多 BD 对比矩阵，供 AI 与玩家参考决策。"""
    data = load_meta_builds()
    all_builds = data.get("builds") or []
    by_id = {b["id"]: b for b in all_builds}
    by_code = {(b.get("bd_code") or "").lower(): b for b in all_builds if b.get("bd_code")}

    picked: list[dict] = []
    seen_ids: set[str] = set()
    missing: list[str] = []

    for raw in (targets or [])[:4]:
        q = (raw or "").strip()
        if not q:
            continue
        found = by_id.get(q) or by_code.get(q.lower())
        if not found:
            res = search_meta_builds(query=q, limit=1)
            if res["builds"]:
                found = res["builds"][0]
        if found and found["id"] not in seen_ids:
            seen_ids.add(found["id"])
            picked.append(found)
        elif not found:
            missing.append(q)

    rows = []
    for b in picked:
        rows.append({
            "id": b["id"],
            "bd_code": b.get("bd_code") or "",
            "season": b.get("season") or "",
            "season_name": b.get("season_name") or "",
            "title": b["title"],
            "ascendancy": f"{b['ascendancy']} ({b.get('ascendancy_en','')})",
            "tier": b.get("tier", ""),
            "budget_tier": b.get("budget_tier", ""),
            "budget_min_d": b.get("budget_min_d", 0),
            "defense_archetype": b.get("defense_archetype", ""),
            "pob_calc": b.get("pob_calc") or {},
            "calc_analysis": b.get("calc_analysis") or "",
            "deep_synergy": b.get("deep_synergy") or {},
            "playstyle_tags": b.get("playstyle_tags") or [],
            "damage_type": b.get("damage_type", ""),
            "defense_layers": b.get("defense_layers") or [],
            "core_skills": (b.get("core_skills") or [])[:8],
            "key_supports": (b.get("key_supports") or [])[:8],
            "key_uniques": (b.get("key_uniques") or [])[:8],
            "keystones": b.get("keystones") or [],
            "why_it_works": b.get("why_it_works") or [],
            "progression_roadmap": b.get("progression_roadmap") or {},
            "craft_vs_buy_tips": b.get("craft_vs_buy_tips") or "",
            "fatal_pitfalls": b.get("common_ai_pitfalls") or [],
            "has_full_round1_blueprint": bool(b.get("round1_featured")),
        })

    return {
        "patch_scope": data.get("patch_scope", ""),
        "compared_count": len(rows),
        "missing_queries": missing,
        "builds": rows,
    }
