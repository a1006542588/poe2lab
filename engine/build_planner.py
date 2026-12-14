"""Request-local 1.0 build candidates. Only Atlas records, never generated item stats."""
from __future__ import annotations

import itertools
import re


_GOALS = {"速刷": ("清图", "范围", "连锁", "分叉", "扩散", "击败", "额外投射物"),
          "攻坚": ("攻坚", "冷却回复", "中毒强度", "攻击速度", "额外物理", "额外火焰", "额外闪电"),
          "开荒": ("开荒", "消耗降低", "生命偷取")}

# The guide identifies its path, but its catalog entry is indexed by base class.
_GUIDE_PATHS = {"ref10-blade_of_night": ("暗影大师", ["步入阴影", "死神之触"])}


def _level(skill, level):
    table = skill.get("level_effect") or {}
    rows = [dict(zip(table.get("headers", []), row)) for row in table.get("rows", [])]
    rows = [r for r in rows if r.get("Requires 等级", "").isdigit() and r.get("等级", "").isdigit()
            and int(r["等级"]) <= 20]
    if not rows:
        return None
    eligible = [r for r in rows if int(r["Requires 等级"]) <= level]
    row = (eligible or rows[:1])[-1]
    return {"unlock": max(1, int(rows[0]["Requires 等级"])), "gem_level": int(row["等级"]),
            "requires": {k: int(row[k]) for k in ("力量", "敏捷", "智慧") if row.get(k, "").isdigit()}}


def _category(gem):
    return next((s for s in gem.get("properties", []) if s.startswith("类别:")), re.sub(r" [IV]+$", "", gem["name"]))


def _choose_links(db, main, goal, slots, tier, *, keep=()):
    """Enumerate small sets from the curated tiers, not every possible gem in the game."""
    pool = {}
    if not slots:
        return [], 0
    used = {_category(g) for g in keep}
    for group in main.get("recommended_supports") or []:
        rank = int(group.get("tier") or 0)
        if not 1 <= rank <= tier:
            continue
        for record in group.get("gems", []):
            slug = record.get("slug")
            gem = db.skills_by_slug.get(slug)
            if not gem or slug not in main.get("supported_by", []) or gem["category"] != "辅助宝石":
                continue
            if "血统" in gem.get("tags", "") or _category(gem) in used:
                continue  # Don't assume the player owns a unique support or has its slot free.
            text = "；".join(gem.get("explicit_mods", []))
            value = sum(5 for word in _GOALS[goal] if word in text and word + "速度总降" not in text)
            if "冷却回复速度总降" in text or "无法造成" in text:
                value -= 6
            if goal == "攻坚" and any(word in text for word in ("击败", "满血", "击杀", "连锁后")):
                value -= 8
            pool[slug] = (gem, value + (5 - rank if goal == "开荒" else rank / 10))
    choices = []
    for n in range(1, min(slots, len(pool)) + 1):
        for combo in itertools.combinations(list(pool.values())[:16], n):
            if len({_category(gem) for gem, _ in combo}) != n:
                continue
            choices.append((sum(score + 1 for _, score in combo), [gem for gem, _ in combo]))
    choices.sort(key=lambda item: -item[0])
    for score, gems in choices[:8]:
        if score <= 0:
            break
        result = db.validate_skill_links(main["slug"], [g["slug"] for g in (*keep, *gems)])
        if result.get("all_valid"):
            return gems, len(choices)
    return [], len(choices)


def checked_links(db, main_skill, support_gems):
    result = db.validate_skill_links(main_skill, support_gems)
    if result.get("invalid_count"):
        repair = repair_links(db, main_skill, support_gems, result)
        if repair:
            result["repair"] = repair
    return result


def repair_links(db, main_skill, support_gems, result):
    """Return a separately rechecked proposal. Preserve the original verdict and valid sockets."""
    main = db.skills_by_slug.get(result.get("slug"))
    if not main or result.get("is_meta_group") or not result.get("invalid_count") or len(support_gems) > 5:
        return None
    if main_skill not in (main["name"], main["slug"], main["english_name"]):
        return None
    keep, remove = [], []
    checks = list(result["checks"])
    for name in support_gems:
        gem = db.skills_by_slug.get(name) or db._find_skill_by_name(name)
        if not gem or name not in (gem["name"], gem["slug"], gem["english_name"]):
            return None  # Don't silently replace unknown names or guessed tiers.
        check = next((c for c in checks if c["input"] == name), None)
        if not check:
            return None
        checks.remove(check)
        if check["valid"]:
            keep.append(gem)
        else:
            remove.append(gem["name"])
    if not remove:
        return None
    if "没有插槽" in main["explicit_mods"]:
        return {"remove": remove, "replacement": [], "action": "该技能没有插槽，单独使用。"}
    added, _ = _choose_links(db, main, "开荒", len(remove), 5, keep=keep)
    revised = keep + added
    if not revised or not db.validate_skill_links(main["slug"], [g["slug"] for g in revised]).get("all_valid"):
        return None
    return {"remove": remove, "replacement": [g["name"] for g in revised],
            "action": "保留可用辅助后重新校验通过，仍需核对实际属性和槽数。"}


def _ascendancy(db, ref):
    name, targets = _GUIDE_PATHS.get(ref["id"], (ref.get("ascendancy"), ref.get("ascendancy_nodes", [])))
    if not name:
        return "", []
    tree = next((a for a in db.ascendancies if a["name"] == name and a["base_class"] == ref["class_name"]), None)
    if not tree:
        return None
    nodes = {n["name"]: n for n in tree["nodes"]}
    paths = []
    for target in targets:
        if target not in nodes or not all(p in nodes for p in nodes[target]["prereqs"]):
            return None
        paths.append(" → ".join([*nodes[target]["prereqs"], target]))
    return name, paths


def _next_point(db, base, asc, skill, level, gem_level, tree):
    """A/B isolated one-point changes. Do not price trap/DoT/minion damage as hits."""
    from server.pob2_calc import calculate_pob2_build

    start = db.passive_class_starts.get(base)
    if not start or skill["type_line"] != "攻击" or any(t in skill["tags"] for t in ("陷阱", "召唤", "榴弹")):
        return []
    nodes = db.passive_view(base, asc)
    allocated = {start}
    if tree and tree.get("allocated_ids"):
        if tree.get("class_name") != base or tree.get("ascendancy_name") not in (None, "", asc):
            return []
        allocated.update(str(k) for k in tree["allocated_ids"][:220])
        if any(k not in nodes or nodes[k].get("ascendancy") for k in allocated):
            return []
        seen, todo = {start}, [start]
        while todo:
            for nb in nodes[todo.pop()]["neighbors"]:
                if nb in allocated and nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        if seen != allocated:
            return []
    options = {n for k in allocated for n in nodes[k]["neighbors"] if n not in allocated}
    options = [n for n in sorted(options) if nodes.get(n, {}).get("node_type") in ("小天赋", "核心天赋")
               and not any(nodes[n].get(f) for f in ("ascendancy", "is_dnt", "is_blighted", "is_jewel_socket"))]

    def measure(ids):
        result = calculate_pob2_build(class_name=base, ascendancy_name=asc, level=level, main_node_ids=sorted(ids),
            selected_skill=skill["english_name"], skills=[{"gems": [{"name": skill["english_name"], "level": gem_level}]}])
        return result["offense"]["total_dps"], result["defense"]["ehp"]

    dps, ehp = measure(allocated)
    changes = []
    for nid in options[:12]:
        new_dps, new_ehp = measure(allocated | {nid})
        if new_dps > dps or new_ehp > ehp:
            changes.append({"name": nodes[nid]["name"], "id": nid,
                            "hit_pct": round((new_dps / max(dps, 1) - 1) * 100, 1),
                            "ehp_pct": round((new_ehp / max(ehp, 1) - 1) * 100, 1)})
    best = []
    for key in ("hit_pct", "ehp_pct"):
        top = max(changes, key=lambda c: c[key], default=None)
        if top and top[key] > 0 and top not in best:
            best.append(top)
    return best


def plan_builds(db, *, class_name="", ascendancy="", main_skill="", goal="", level=90, slots=2,
                spirit=None, tree=None, limit=3):
    from server.meta_builds import load_meta_builds

    if not 1 <= level <= 100 or not 0 <= slots <= 5 or goal not in (*_GOALS, "") or (spirit is not None and spirit < 0):
        return {"error": "请输入角色等级 1–100、辅助槽数 0–5，目标选开荒、攻坚或速刷。"}
    if not (class_name or ascendancy or main_skill or goal):
        return {"error": "请指定职业、升华、主技能或玩法目标。"}
    refs = []
    for ref in load_meta_builds().get("builds", []):
        if ref.get("season") != "1.0" or not ref.get("skill_slugs"):
            continue
        if class_name and ref["class_name"] != class_name:
            continue
        route = _ascendancy(db, ref)
        if not route or (ascendancy and ascendancy != route[0]):
            continue
        skills = [db.skills_by_slug.get(slug) for slug in ref["skill_slugs"]]
        if not all(skills) or (main_skill and main_skill not in (skills[0]["name"], skills[0]["slug"], skills[0]["english_name"])):
            continue
        if main_skill == skills[0]["name"] and sum(s["name"] == main_skill for s in db.skills) > 1:
            return {"error": "主技能存在同名记录，请用英文名或技能编号区分。"}
        match = any(_GOALS[goal][0] in t for t in ref["playstyle_tags"]) if goal else True
        refs.append((match, ref, route, skills))
    ordered = sorted(refs, key=lambda r: not r[0])
    if class_name and not ascendancy:
        seen_asc, primary, secondary = set(), [], []
        for item in ordered:
            asc_name = item[2][0]
            if asc_name not in seen_asc:
                seen_asc.add(asc_name)
                primary.append(item)
            else:
                secondary.append(item)
        ordered = primary + secondary
    plans = []
    for match, ref, (asc, paths), skills in ordered:
        if len(plans) >= max(1, min(limit, 3)):
            break
        main = skills[0]
        purpose = goal or next((g for g, tags in _GOALS.items() if any(tags[0] in t for t in ref["playstyle_tags"])), "开荒")
        ready, later, missing = [], [], []
        for skill in skills:
            if skill["category"] == "辅助宝石":
                continue
            stats = _level(skill, level)
            if not stats:
                missing.append(skill["name"])
                continue
            row = {"name": skill["name"], "slug": skill["slug"], **stats}
            (ready if stats["unlock"] <= level else later).append(row)
        if not ready or ready[0]["slug"] != main["slug"]:
            continue
        tier = 1 if level < 16 else 2 if level < 33 else 3 if level < 45 else 4 if level < 55 else 5
        gems, tested = _choose_links(db, main, purpose, slots, tier)
        groups = [{"main_skill": row["slug"], "support_gems": [s["slug"] for s in gems] if i == 0 else []}
                  for i, row in enumerate(ready)]
        checked = db.validate_skill_groups(groups)
        if not checked["all_groups_valid"]:
            continue
        cost = checked["total_estimated_spirit_if_all_active"]
        warnings = []
        if missing:
            warnings.append("缺少逐级表，未纳入：" + "、".join(missing))
        if slots and not gems:
            warnings.append("当前缺少已核验的推荐辅助，主技能暂空槽。")
        if not match:
            warnings.append("该参考未标注此玩法，仅供对照。")
        deferred = []
        if spirit is not None and cost > spirit:
            warnings.append(f"原组合全开估计需 {cost} 精魂，超过预算 {spirit}。")
            for idx in range(len(groups) - 1, 0, -1):
                if not checked["groups"][idx].get("estimated_spirit_reservation"):
                    continue
                deferred.append(ready.pop(idx)["name"])
                groups.pop(idx)
                checked = db.validate_skill_groups(groups)
                cost = checked["total_estimated_spirit_if_all_active"]
                if cost <= spirit:
                    break
            if not checked["all_groups_valid"] or cost > spirit:
                continue
        if main["slug"] in ("Bind_Spectre", "Skeletal_Arsonist"):
            warnings.append("召唤物保留随种类、数量和等级变化，需单独核算。")
        plans.append({"id": ref["id"], "source": ref["reference_type"], "title": ref["title"],
                      "class_name": ref["class_name"], "ascendancy": asc, "paths": paths, "goal": purpose,
                      "tags": ref["playstyle_tags"], "matched_goal": match, "ready": ready, "later": later,
                      "supports": [{"name": g["name"], "slug": g["slug"], "effect": "；".join(g["explicit_mods"])[:120]} for g in gems],
                      "combinations": tested, "spirit_estimate": cost, "warnings": warnings, "deferred": deferred,
                      "rotation": ref["why_it_works"][0], "gear": ref["craft_vs_buy_tips"],
                      "pitfall": ref["common_ai_pitfalls"][0],
                      "point_options": _next_point(db, ref["class_name"], asc, main, level, ready[0]["gem_level"], tree)})
    if not plans:
        return {"error": "没有符合职业、升华、主技能、等级和精魂条件的 1.0 候选。请核对条件；未使用旧赛季替代。"}
    return {"level": level, "slots": slots, "plans": plans, "limits": "按玩法标签及辅助效果排序，未核实装备、价格、完整属性和实际伤害。加点对照只含主树与单技能基准。"}


def format_plans(result):
    if result.get("error"):
        return result["error"]
    lines = [f"**1.0 构筑推演 · {result['level']} 级 · 最多 {result['slots']} 个辅助槽**"]
    for p in result["plans"]:
        main = p["ready"][0]
        lines.append(f"\n### {p['ascendancy'] or p['class_name']} · {p['title']}")
        lines.append(f"{p['source']} ｜ {'、'.join(p['tags'])} ｜ 按{p['goal']}筛选")
        lines.append("\n- **主技能**：" + " + ".join([main["name"], *(g["name"] for g in p["supports"])]))
        attrs = "、".join(f"{v} {k}" for k, v in main["requires"].items())
        if attrs:
            lines.append(f"- 按等级可选至 Lv.{main['gem_level']}，主技能本体需要 {attrs}。")
        for gem in p["supports"]:
            lines.append(f"- {gem['name']}：{gem['effect']}")
        if len(p["ready"]) > 1:
            lines.append("- **独立使用**：" + "、".join(s["name"] for s in p["ready"][1:]))
        if p["later"]:
            lines.append("- **稍后解锁**：" + "、".join(f"{s['unlock']} 级 {s['name']}" for s in p["later"]))
        if p["deferred"]:
            lines.append("- **精魂不足，暂缓**：" + "、".join(p["deferred"]))
        if p["spirit_estimate"]:
            lines.append(f"- 当前组合预计保留 {p['spirit_estimate']} 精魂。")
        if p["paths"]:
            lines.append("- **升华前置**：" + "；".join(p["paths"]))
        for pt in p["point_options"]:
            lines.append(f"- 加 1 点「{pt['name']}」#{pt['id']}：基准击中 DPS {pt['hit_pct']:+g}%，EHP {pt['ehp_pct']:+g}%。")
        lines.extend([f"- **成型打法**：{p['rotation']}", f"- **装备与操作**：{p['gear']}", f"- **注意**：{p['pitfall']}"])
        lines.extend("- " + warning for warning in p["warnings"])
    lines.append("\n" + result["limits"])
    return "\n".join(lines)


def chat_plan(db, intent, tree=None):
    """Only extract closed-set facts. Never insert arbitrary text into expert instructions."""
    text = intent.question[:300]
    local = text.startswith("本地推演")
    if not local and (not re.search(r"推演|设计|推荐|规划|做[一两二三\d]套|构筑|\bbd\b", text, re.I)
                      or re.search(r"只看|只问|怎么做|体检|做装|0\.[2-9]|PoB2|排行榜", text, re.I)):
        return None
    base = next((a["base_class"] for a in db.ascendancies if a["base_class"] in text), "")
    asc = next((a["name"] for a in db.ascendancies if a["name"] in text), "")
    if not base and not asc and tree and "当前" in text:
        base, asc = tree.get("class_name", ""), tree.get("ascendancy_name", "")
    goal = next((g for g in _GOALS if g in text), "")
    main = next((s["name"] for s in intent.skills if s["category"] != "辅助宝石"), "")
    if not local and not (base or asc or goal or main):
        return None

    def number(pattern, default):
        match = re.search(pattern, text)
        return int(match[1]) if match else default

    lv = (tree or {}).get("level")
    return plan_builds(db, class_name=base, ascendancy=asc, main_skill=main, goal=goal,
                       level=number(r"(\d{1,4})\s*级", lv if type(lv) is int else 90),
                       slots=number(r"(\d+)\s*(?:个)?辅助槽", 2), spirit=number(r"(\d+)\s*精魂", None), tree=tree)
