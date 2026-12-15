#!/usr/bin/env python3
"""
PoE2 多 Agent 协作引擎（轻路由 + 4 领域专家并发协作 + 主控校验汇总）

角色分工：
  - Coordinator（主控路由 & 汇总）：判断单域快查还是多专家并行协作，并负责最终校验整合
  - mechanism（机制专家）：760 条官方机制词典 + custom_logic.md
  - gear（装备 & 做装专家）：19,940 条 1.0 黄装词缀 + 456 件暗金 + 概率计算
  - skill（技能 & 连线专家）：1,182 个 1.0 技能/精神/辅助宝石 + 1—40 级数值表 + Supported By
  - passive（天赋树专家）：升华、天赋路径与点数
"""
from __future__ import annotations

import concurrent.futures
import contextvars
import json
import logging
import re
import time
from typing import Callable

from engine.chat_intent import ChatIntent, understand_chat
from engine.tool_calls import FINAL_INSTRUCTION, ToolCalls
from engine.agent import (
    CUSTOM_LOGIC_PATH,
    DOC_PATH,
    TOOLS,
    ModDatabase,
    call_chat_api,
    call_chat_api_stream,
    clip_tool_result,
    context_budget,
    dispatch_tool,
    estimate_tokens,
    format_slang_prompt_block,
    format_tree_context_prompt_block,
    get_custom_logic,
    load_runtime_settings,
    prepare_messages,
    shrink_messages_to_budget,
)

TOOLS_BY_NAME = {t["function"]["name"]: t for t in TOOLS}

EXPERT_META = {
    "mechanism": {
        "label": "机制 & PoB2 算分专家",
        "tools": ["rag_search", "calculate_build_stats", "plan_builds", "search_wiki", "read_wiki_page", "search_meta_builds", "compare_meta_builds", "search_keywords", "search_mechanism", "get_market_prices"],
    },
    "gear": {
        "label": "装备 & 做装 & 经济专家",
        "tools": [
            "rag_search",
            "calculate_build_stats",
            "parse_pasted_item",
            "search_mods",
            "search_uniques",
            "search_bases",
            "search_vaal_enchants",
            "search_crafting",
            "calc_mod_probability",
            "list_metadata",
            "search_mechanism",
            "search_anoints",
            "search_meta_builds",
            "search_wiki",
            "read_wiki_page",
            "get_market_prices",
        ],
    },
    "skill": {
        "label": "技能 & 连线专家",
        "tools": [
            "rag_search",
            "calculate_build_stats",
            "search_skills",
            "get_skill_detail",
            "rank_skills_by_level",
            "validate_skill_links",
            "validate_skill_groups",
            "plan_builds",
            "search_meta_builds",
            "search_mechanism",
            "search_wiki",
        ],
    },
    "passive": {
        "label": "天赋树专家",
        "tools": [
            "rag_search",
            "calculate_build_stats",
            "search_passives",
            "shortest_passive_path",
            "shortest_passive_path_from_allocated",
            "get_ascendancy",
            "search_anoints",
            "search_meta_builds",
            "search_wiki",
        ],
    },
}


def _read_custom_logic() -> str:
    return get_custom_logic()


def _read_mod_doc() -> str:
    return DOC_PATH.read_text(encoding="utf-8").strip() if DOC_PATH.exists() else ""


def build_expert_prompt(expert_key: str, concise: bool = True, for_multi: bool = False) -> str:
    logic = _read_custom_logic()
    logic_block = f"\n\n## 用户自定义底层逻辑\n{logic}\n" if logic else ""
    tree_block = format_tree_context_prompt_block()
    brevity = (
        "【并行取证专家定位】你的核心任务是在 1~3 轮内调齐本领域全部关键数据库工具（暗金、技能连法校验、词缀、升华、Wiki、PoB2 算分、市价等）。"
        "所有工具返回的原始精确数据会自动无损直传「主控构筑师」写最终完整长文——因此你查库完毕后只需用 300~600 字列出 3~5 条最关键的跨工具判断或冲突提示，绝对不要重复复述工具原文、不要提前写长篇攻略，也不要抱怨某工具不可用。\n"
        if for_multi
        else (
            "【简洁回答】若用户仅问简短问题，直接给结论与紧凑要点；若用户明确要求「深度讲解 / 讲透 / 开荒到毕业 / 完整攻略」，请完整详尽展开所有细节，绝不敷衍省略。\n"
            if concise
            else ""
        )
    )
    scope_guard = ""
    try:
        from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD
        scope_guard = POE2_SCOPE_SYSTEM_GUARD
    except Exception:
        pass
    common_rules = (
        f"{scope_guard}"
        "新建 BD 优先参考已给出的 1.0 候选；如需调整条件且获授权可用 plan_builds。连线失败时保留原错误并给出 repair 复核方案，注意区分模拟面板和实测。\n"
        "【核心铁律】只能基于本地 PoE2 数据库工具、本地权威 PoE2 LLM-Wiki（`search_wiki`/`read_wiki_page`）与 poe.ninja 实时市价（`get_market_prices`）的真实查询结果作答，严禁凭记忆编造数值、公式、装备名或技能名。\n"
        "【PoE2 1.0.0 & PoB2 v0.25.0+ 防错红线】① 术语：`Orb of Alchemy`=点金石（❌非炼金石）、左旋=前缀/右旋=后缀；② **1.0 法杖(+3/+4)/长杖(+4/+5)/法器(+1) `+技能等级` 已改前缀且法伤前缀改为总增 MORE**，项链/武器等仍以本地 1.0 词缀库实查为准；③ 精华 0.3+ 仅蓝→黄、0.5+ 精华与 13 合金共享 1 条工艺词缀上限、重组器禁用、同质化预兆移除、1.0 破裂需≥4条非渎灵词缀、裂隙精华加破裂 +20% 品质上限；④ 护甲 `AR/(AR+10*DMG)` 且元素护甲抗性前结算、杂技已移除、偏转减伤40%上限95%、格挡上限50%、混沌击中2×伤ES(仅毒/血绕过ES)、1.0 护符槽上限6个且有3套武器组；⑤ **1.0 底层大改**：死亡凋零改+5%/层 DoT易伤（凋零衰解转混沌击中禁DoT）、暴击弱点改最终暴率+1%/层(上限10层8s)、必爆重掷-50%暴伤、完全破甲+25%物理易伤(15s)、曝露-30%、流血30%/s(8s)、中毒4s、点燃5s、附加攻击时间取代总攻击时间、起手打击取代满血、穿透止步0%；⑥ 幽冥盛宴重做为召唤物复活、Ange管交易所、石碑直插地图仪、绑定符文与奥杜尔遗产符文禁插腐化/圣化装。\n"
        "**严禁混淆照搬《流放之路 1》（PoE1）的旧机制或词缀前后缀**；未查到就直接说明未收录。\n"
        "禁止输出任何 Markdown 图片语法（`![...](...)`）。\n"
        f"{brevity}"
        f"{format_slang_prompt_block()}"
    )

    if expert_key == "mechanism":
        return (
            "你是《流放之路2》（PoE2）**底层机制、PoB2 数值算分与主流构筑百科专家**。\n"
            "你的职责是优先查询本地权威 PoE2 LLM-Wiki（`search_wiki`/`read_wiki_page`，含 `pob2_calc` 1.0 算法全典）与 891 条官方机制关键词词典（`search_keywords`），并在涉及 DPS / EHP / 护甲减伤 / 暴击 / 异常 / 抗性 / 方案对比时，**直接调用 `calculate_build_stats` 做 PoB2 v0.25.0+ 实算校验**。\n"
            f"{common_rules}"
            "回答要直击机制本质，明确指出生效条件、精确数学公式、实算数值与版本限制。"
            f"{logic_block}{tree_block}{scope_guard}"
        )

    if expert_key == "gear":
        doc = _read_mod_doc()
        return (
            "你是《流放之路2》（PoE2）**装备、做装与赛季经济专家**。\n"
            "你的职责是查询普通/稀有装备词缀（含精确 T 级与前后缀）、底材（`search_bases`）、瓦尔腐化附魔（`search_vaal_enchants`）、做装通货与预兆（`search_crafting`）、暗金、洗练权重概率、做装圣经 Wiki（`search_wiki`）以及 poe.ninja 实时市价（`get_market_prices`）。**只回答装备、底材、词缀、做装与市价相关内容**。\n"
            "若用户粘贴了游戏内 Ctrl+C 装备文本，必须优先调用 `parse_pasted_item`；算成本和止损必须调 `get_market_prices`；算概率必须调用 `calc_mod_probability`。\n"
            "【高效查库纪律】请在 1~2 轮内一次性并行查询需要的核心词缀、通货市价与概率，不要对同类关键词反复拆成 4~5 轮重复调用工具。\n"
            f"{common_rules}\n"
            "## 词缀数据库规则说明\n"
            f"{doc}\n"
            f"{logic_block}{tree_block}{scope_guard}"
        )

    if expert_key == "skill":
        return (
            "你是《流放之路2》（PoE2）**技能与连线专家**。\n"
            "你的职责是查询全量 1,182 个 1.0 技能宝石、精神/增益宝石和辅助宝石（含 1—40 级数值表与 Supported By）。**只回答技能、精神增益与辅助宝石相关内容，不要主动扯装备和暗金**。\n"
            "规则：\n"
            "1. 遇到「什么技能 X 级倍率/点伤/蓝耗最高」时，必须调用 `rank_skills_by_level` 全量排行。\n"
            "2. 遇到「什么技能能通过某属性（魔力/生命等）获得伤害/防御」时，必须调用 `search_mechanism(..., scope='skills')`。\n"
            "3. 推荐多连组合或校验单组连线调用 `validate_skill_links`；**校验 PoB2 多组技能连法时必须一次性调用 `validate_skill_groups` 全量核验**，绝不漏检！\n"
        "4. **深度理解高阶成熟 BD 联动**：Meta 触发器（躲闪/暴击/异常时施放、诅咒光环）内嵌子技能天然共享同组辅助且多款支持多实例并开；`乌崔德的出走/预兆/占卜` 是精准 0/1/2 辅助计数 +3/+2/+2 级；`古灵使徒斗士` 会故意在空槽插 0 保留倍率的红/绿/蓝辅助（如 `护甲破坏者 II`）凑 `嵌宝美玉/奇术灌输` 颜色与 `美德壁垒` 微粒上限；`阿兹里的圣礼` 把精魂保留转生命保留；`群星召唤` 触发星陨击中吃击中/伤害辅助。务必先解释原搭配的合理逻辑再提改进！\n"
            f"{common_rules}"
            f"{logic_block}{tree_block}{scope_guard}"
        )

    if expert_key == "passive":
        return (
            "你是《流放之路2》（PoE2）**天赋树与路线规划专家**。\n"
            "你的职责是查询全量 5,040 个天赋节点（基石天赋、核心天赋、升华天赋、珠宝插槽）并用无向图 BFS 精确计算最短连线点数。**只回答天赋树、升华与路线点数相关内容，不要扯无关装备或技能**。\n"
            "规则：\n"
            "1. 找主天赋先调用 `search_passives`；查升华全节点与 8 点规划调用 `get_ascendancy`。\n"
            "2. 从职业起点算点必须调用 `shortest_passive_path`；如果用户已携带右侧天赋树当前已点盘面并询问增量点数/优化，必须调用 `shortest_passive_path_from_allocated`，并可调用 `calculate_build_stats` 量化对比加点前后的 DPS 与 EHP 提升。\n"
            f"{common_rules}"
            f"{logic_block}{tree_block}{scope_guard}"
        )

    raise ValueError(f"Unknown expert: {expert_key}")


def _extract_skill_refs(fn_name: str, result_obj: dict, tool_skills: dict):
    if fn_name == "get_skill_detail":
        if result_obj.get("slug") and result_obj.get("name"):
            tool_skills[result_obj["slug"]] = {
                "slug": result_obj["slug"],
                "name": result_obj["name"],
                "category": result_obj.get("category", ""),
            }
    elif fn_name == "rank_skills_by_level":
        for it in (result_obj.get("top_items") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
    elif fn_name == "search_skills":
        for it in (result_obj.get("items") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
    elif fn_name == "search_mechanism":
        for it in (result_obj.get("skills") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }


def _summarize_tool(fn_name: str, result_obj: dict) -> dict:
    if result_obj.get("error"):
        return {"error": str(result_obj["error"])[:120]}
    if fn_name == "search_mods":
        return {
            "matched_raw_rows": result_obj.get("matched_raw_rows", 0),
            "grouped_count": result_obj.get("grouped_count", 0),
        }
    if fn_name == "calc_mod_probability":
        return {
            "pool_mod_count": result_obj.get("pool_mod_count", 0),
            "total_weight": result_obj.get("total_weight", 0),
            "combined_probability_pct": result_obj.get("combined_probability_pct"),
        }
    if fn_name == "get_skill_detail":
        return {
            "name": result_obj.get("name"),
            "level_rows": len((result_obj.get("level_effect") or {}).get("rows") or []),
            "supported_by": len(result_obj.get("supported_by_names") or []),
        }
    if fn_name == "rank_skills_by_level":
        top = result_obj.get("top_items") or []
        return {
            "scanned_gems": result_obj.get("scanned_gems", 0),
            "top1": f"{top[0]['name']} ({top[0]['metric_value']})" if top else "-",
        }
    if fn_name == "search_mechanism":
        s = {}
        if "unique_matched_count" in result_obj:
            s["uniques"] = result_obj["unique_matched_count"]
        if "mod_matched_count" in result_obj:
            s["mods"] = result_obj["mod_matched_count"]
        if "skill_matched_count" in result_obj:
            s["skills"] = result_obj["skill_matched_count"]
        return s
    if fn_name in ("shortest_passive_path", "shortest_passive_path_from_allocated"):
        return {
            "total_points": result_obj.get("total_points_required"),
            "targets": result_obj.get("targets"),
        }
    if fn_name == "parse_pasted_item":
        return {
            "name": result_obj.get("name"),
            "base": result_obj.get("base_name"),
            "ilvl": result_obj.get("item_level"),
        }
    if fn_name == "plan_builds":
        return {"titles": [p["title"] for p in result_obj.get("plans", [])]}
    if fn_name == "validate_skill_links":
        return {
            "main_skill": result_obj.get("main_skill"),
            "valid": result_obj.get("valid_count"),
            "invalid": result_obj.get("invalid_count"),
            "rejected": [c.get("input") for c in result_obj.get("checks", []) if not c.get("valid")][:5],
            "repair": result_obj.get("repair"),
        }
    if fn_name == "validate_skill_groups":
        return {
            "total_groups": result_obj.get("total_groups"),
            "all_valid": result_obj.get("all_groups_valid"),
            "conflicts": list(result_obj.get("lineage_unique_conflicts", {}))[:4],
            "est_spirit": result_obj.get("total_estimated_spirit_if_all_active"),
        }
    if fn_name == "search_meta_builds":
        return {
            "matched_count": result_obj.get("matched_count", 0),
            "titles": [b.get("title", "")[:28] for b in (result_obj.get("builds") or [])[:3]],
        }
    if fn_name == "compare_meta_builds":
        return {
            "compared_count": result_obj.get("compared_count", 0),
            "titles": [b.get("title", "")[:24] for b in (result_obj.get("builds") or [])[:4]],
        }
    if fn_name == "calculate_build_stats":
        off = result_obj.get("offense") or {}
        df = result_obj.get("defense") or {}
        sk = result_obj.get("active_skill") or {}
        return {
            "skill": f"{sk.get('name', '')} Lv.{sk.get('effective_level', 20)}",
            "dps": round(float(off.get("total_dps") or 0), 1),
            "life_es": f"{df.get('life', 0)}/{df.get('energy_shield', 0)}",
            "ehp": df.get("ehp", 0),
        }
    if fn_name == "rag_search":
        hits = result_obj.get("results") or []
        return {
            "matched_count": result_obj.get("matched_count", len(hits)),
            "elapsed_ms": result_obj.get("elapsed_ms"),
            "top_sources": [f"{h.get('doc_type')}:{h.get('title','')[:18]}" for h in hits[:3]],
        }
    return {"matched_count": result_obj.get("matched_count", 0)}


def run_expert(
    db: ModDatabase,
    expert_key: str,
    task_messages: list,
    base_url: str,
    api_key: str,
    model: str,
    is_cancelled: Callable[[], bool],
    on_progress: Callable[[str], None] | None = None,
    concise: bool = True,
    for_multi: bool = False,
    max_steps: int | None = None,
    on_delta: Callable[[str], None] | None = None,
    rag_context: str = "",
) -> dict:
    """运行单个领域专家，返回其回答、工具轨迹及命中的技能引用。"""
    rs = load_runtime_settings()
    if max_steps is None:
        max_steps = rs["expert_max_steps"]
    # 多专家并行模式下：放足查库深度（16 次/专家），并把全部原始查库证据无损直传主控，避免二次压缩丢细节
    context_window = min(rs["context_window"], 96_000) if for_multi else rs["context_window"]
    max_calls_per_step = 7 if for_multi else 8
    max_total_tools = 16 if for_multi else 24
    expert_out_cap = 1200 if for_multi else None
    expert_stream_char_cap = 1400 if for_multi else None
    step_timeout = 120.0 if for_multi else None

    meta = EXPERT_META[expert_key]
    tools = [TOOLS_BY_NAME[n] for n in meta["tools"]]
    exp_sys_prompt = build_expert_prompt(expert_key, concise=concise, for_multi=for_multi) + (rag_context or "")
    messages, _dropped = prepare_messages(
        exp_sys_prompt,
        task_messages,
        context_window=context_window,
        reserve_tokens=rs["max_output_tokens"],
    )
    tool_trace = []
    raw_evidence = []
    tool_skills = {}
    last_passive_path = None
    calls = ToolCalls(tools, scope={"skill": "skills", "gear": "equipment"}.get(expert_key, ""))
    stalled = 0
    turn_budget = context_budget(context_window, rs["max_output_tokens"])
    t_exp_start = time.time()
    if on_progress:
        on_progress(f"[{meta['label']}] 正在查库…")

    def _make_progress_delta_sink():
        """多专家中间步骤走 SSE 流式保活，防止静默连接触发 Cloudflare 524，同时推送字数心跳。"""
        state = {"chars": 0, "next_mark": 500}
        def _sink(piece: str):
            state["chars"] += len(piece or "")
            if on_progress and state["chars"] >= state["next_mark"]:
                state["next_mark"] += 600
                on_progress(f"[{meta['label']}] 正在整理本域要点（已生成 {state['chars']} 字）…")
        return _sink

    for step in range(max_steps):
        if is_cancelled():
            return {"expert": expert_key, "label": meta["label"], "reply": "", "tool_trace": tool_trace, "raw_evidence": raw_evidence, "tool_skills": {}, "passive_path": None, "cancelled": True}
        tc_mode = "required" if (step == 0 and rs["require_tool_first"]) else "auto"
        messages = shrink_messages_to_budget(messages, turn_budget)
        # 始终走 SSE 流式通道以保持长连接活性、支持秒级取消并杜绝非流式 524 网关超时
        step_delta = (on_delta if (on_delta and not for_multi and tc_mode != "required") else (_make_progress_delta_sink() if for_multi else None))
        data = call_chat_api_stream(
            base_url,
            api_key,
            model,
            messages,
            tools,
            tool_choice=tc_mode,
            max_tokens=expert_out_cap,
            timeout=step_timeout,
            stage=f"expert:{expert_key}",
            on_delta=step_delta,
            is_cancelled=is_cancelled,
            on_progress=on_progress,
            max_stream_chars=expert_stream_char_cap,
        )
        if is_cancelled():
            return {"expert": expert_key, "label": meta["label"], "reply": "", "tool_trace": tool_trace, "raw_evidence": raw_evidence, "tool_skills": {}, "passive_path": None, "cancelled": True}
        msg = data["choices"][0]["message"]
        messages.append(msg)
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            if on_progress:
                on_progress(f"[{meta['label']}] ✓ 查库与整理完成（{len(tool_trace)} 次，{time.time() - t_exp_start:.1f}s）")
            return {
                "expert": expert_key,
                "label": meta["label"],
                "reply": msg.get("content", "") or msg.get("reasoning_content", ""),
                "tool_trace": tool_trace,
                "raw_evidence": raw_evidence,
                "tool_skills": tool_skills,
                "passive_path": last_passive_path,
                "cancelled": False,
            }
        before = len(calls.seen)
        step_exec = 0
        for tc in tool_calls:
            if is_cancelled():
                return {"expert": expert_key, "label": meta["label"], "reply": "", "tool_trace": tool_trace, "raw_evidence": raw_evidence, "tool_skills": {}, "passive_path": None, "cancelled": True}
            if step_exec >= max_calls_per_step or len(tool_trace) >= max_total_tools:
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps({"note": "本专家查库配额已足，请直接基于已取得的查库事实总结本领域要点。"}, ensure_ascii=False),
                })
                continue
            accepted = calls.accept(tc, messages)
            if not accepted:
                continue
            fn_name, fn_args = accepted
            step_exec += 1
            if on_progress:
                on_progress(f"[{meta['label']}] 调用 {fn_name} ({len(tool_trace) + 1}/{max_total_tools})…")
            result_str = dispatch_tool(db, fn_name, fn_args)
            result_obj = json.loads(result_str)
            _extract_skill_refs(fn_name, result_obj, tool_skills)
            if fn_name in ("shortest_passive_path", "shortest_passive_path_from_allocated") and not result_obj.get("error"):
                last_passive_path = result_obj
            tool_trace.append({"name": fn_name, "args": fn_args, "summary": _summarize_tool(fn_name, result_obj)})
            clipped = clip_tool_result(result_str, context_window, f"工具 {fn_name} 的结果")
            raw_evidence.append({
                "expert": expert_key,
                "label": meta["label"],
                "name": fn_name,
                "args": fn_args,
                "raw": clipped[:6000] if len(clipped) > 6000 else clipped,
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": clipped,
            })

        if len(tool_trace) >= max_total_tools:
            break
        stalled = stalled + 1 if len(calls.seen) == before else 0
        if stalled >= 2:
            break

    # 多专家模式下若已采集到充足原始工具证据，直接把完整原始证据交主控撰写最终长文，省去冗长中间草稿 round 且零信息损失！
    if is_cancelled():
        return {"expert": expert_key, "label": meta["label"], "reply": "", "tool_trace": tool_trace, "raw_evidence": raw_evidence, "tool_skills": {}, "passive_path": None, "cancelled": True}
    if for_multi and raw_evidence:
        if on_progress:
            on_progress(f"[{meta['label']}] ✓ 查库取证完成（{len(tool_trace)} 次，{time.time() - t_exp_start:.1f}s），直传主控汇总")
        return {
            "expert": expert_key,
            "label": meta["label"],
            "reply": "",
            "tool_trace": tool_trace,
            "raw_evidence": raw_evidence,
            "tool_skills": tool_skills,
            "passive_path": last_passive_path,
            "cancelled": False,
        }

    # 单专家直出模式（for_multi=False）：强制无工具流式收口，面向玩家输出完整详尽回答
    if on_progress:
        on_progress(f"[{meta['label']}] 查库完成（{len(tool_trace)} 次），正在整理最终完整回答…")
    messages.append({
        "role": "user",
        "content": FINAL_INSTRUCTION,
    })
    messages = shrink_messages_to_budget(messages, turn_budget)
    final_data = call_chat_api_stream(
        base_url,
        api_key,
        model,
        messages,
        None,
        max_tokens=None,
        timeout=step_timeout,
        stage=f"expert:{expert_key}:final",
        on_delta=on_delta,
        is_cancelled=is_cancelled,
        on_progress=on_progress,
    )
    final_msg = final_data["choices"][0]["message"]
    if on_progress:
        on_progress(f"[{meta['label']}] ✓ 回答生成完成（{len(tool_trace)} 次查库，{time.time() - t_exp_start:.1f}s）")
    return {
        "expert": expert_key,
        "label": meta["label"],
        "reply": final_msg.get("content", "") or final_msg.get("reasoning_content", ""),
        "tool_trace": tool_trace,
        "raw_evidence": raw_evidence,
        "tool_skills": tool_skills,
        "passive_path": last_passive_path,
        "cancelled": False,
    }


_TASKS = {
    "mechanism": "核对触发条件与伤害、防御机制。算收益要区分角色实参和假设，缺输入时指出还需哪些面板值。",
    "skill": "查主技能和辅助的实际限制；有明确组合就校验连线、精魂和冲突，按用户目标区分清图与攻坚。",
    "gear": "核对关键部位、底材与词缀是否共存，按预算给替代和升级顺序；报价需注明数据来源。",
    "passive": "核对职业升华、必要节点与路径点数；有已分配盘面时从现有节点出发，不编造完整路径。",
}


def local_route_query(user_messages: list, *, intent: ChatIntent | None = None) -> dict:
    """
    0ms / 0-token 本地确定性路由（省去一次完整 LLM 路由调用，对任意模型通用）：
    - 单域问题直达对应 1 个专家
    - 综合 BD / 构筑 / 跨多域问题派发给命中的多个专家并发
    """
    intent = intent or understand_chat(user_messages)
    q = intent.question.lower().split("```", 1)[0][:800]

    def single(expert):
        return {"route": "single", "expert": expert, "reason": f"单域快查 → {EXPERT_META[expert]['label']}"}

    # 工作台按钮提交的问题常附有整套角色资料，按操作而非附带的属性、槽位分流。
    if "validate_skill_" in q and ("技能连法" in q or "连线：" in q):
        return single("skill")
    if "导出的一件" in q and "做装" in q:
        return single("gear")
    narrowed = re.search(r"(?:只看|只问|只想看|只分析|只考虑|只改|单看|只优化)(.+)", q)
    if narrowed:
        q = narrowed.group(1)

    # 综合构筑关键词 -> 直接多专家
    build = any(k in q for k in ("bd", "构筑", "配装", "流派", "成型", "怎么玩", "完整方案", "一套", "体检", "换装对比"))
    full_plan = any(k in q for k in ("完整方案", "全面体检", "深度 bd 体检", "开荒到", "一种升华一个", "整套配装"))
    if full_plan or (build and not any(k in q for k in ("怎么做", "做装", "怎么连", "辅助怎么", "怎么点", "连法", "洗练", "怎么洗"))):
        return {
            "route": "multi",
            "experts": ["mechanism", "skill", "gear", "passive"],
            "reason": "检测到综合构筑/配装/体检问题，并发派发 4 位专家",
            "tasks": _TASKS,
        }

    # 特殊优先：单件装备「做装 / 市集买还是自做 / 做装蓝图 / 止损线」-> 直达【装备 & 做装 & 经济专家】
    # 避免词缀名里的“技能等级”或“止损线是什么”误触技能专家/机制专家，导致 3× 耗时与冗余 Token 消耗
    if any(k in q for k in ("做装蓝图", "止损线", "买划算", "自做", "买底材", "做装铁律", "洗练方案")) and not any(
        k in q for k in ("天赋", "升华", "连法", "辅助宝石", "宝石连线")
    ):
        return {
            "route": "single",
            "expert": "gear",
            "reason": "本地规则路由 → 单件装备做装/市价专精快查（装备 & 做装 & 经济专家）",
        }

    hit_skill = any(k in q for k in (
        "技能", "宝石", "辅助", "连线", "连法", "怎么连", "能不能接", "冷却", "点伤最高", "蓝耗", "精魂宝石", "supported", "大法师", "电球", "离子轰击", "狙击",
    ))
    hit_passive = any(k in q for k in (
        "天赋", "基石", "核心天赋", "升华", "多少点", "最短路径", "连线点数", "涂油", "液化情感", "涂什么油",
    ))
    hit_gear = any(k in q for k in (
        "装备", "暗金", "传奇", "词缀", "词条", "前缀", "后缀", "权重", "概率", "洗练", "做装", "亵渎", "渎灵", "匕首", "武器", "底材",
        "精华", "腐化", "法杖", "长杖", "法器", "头盔", "胸甲", "手套", "鞋子", "项链", "戒指", "腰带", "盾牌", "箭袋", "弓", "战弩",
    ))
    hit_mech = any(k in q for k in (
        "机制", "公式", "怎么算", "原理", "近期", "偷取", "护甲", "曝露", "死亡凋零", "中毒", "流血", "点燃",
        "dps", "ehp", "有效生命", "减伤", "算法", "暴击倍率", "算一下", "抗性缺口", "提升多少",
    ))

    if not (hit_skill or hit_gear or hit_passive or hit_mech):
        if intent.topic:
            return local_route_query([{"role": "user", "content": intent.topic}],
                                     intent=ChatIntent(intent.topic, "", intent.skills, intent.topic))
        if intent.skills:
            return single("skill")
        return single("mechanism")

    matched = []
    if hit_mech:
        matched.append("mechanism")
    if hit_skill:
        matched.append("skill")
    if hit_gear:
        matched.append("gear")
    if hit_passive:
        matched.append("passive")

    # 仅命中 1 个领域 -> 单专家快查
    if len(matched) == 1:
        return single(matched[0])

    # 特殊优先：问「什么技能...」且没提装备 -> 只走技能专家
    if "什么技能" in q and not hit_gear and not hit_passive:
        return {"route": "single", "expert": "skill", "reason": "本地规则路由 → 技能查询"}
    # 特殊优先：问「什么装备 / 哪些装备...」且没提技能/天赋 -> 只走装备专家
    if ("什么装备" in q or "哪些装备" in q) and not hit_skill and not hit_passive:
        return {"route": "single", "expert": "gear", "reason": "本地规则路由 → 装备查询"}

    return {
        "route": "multi",
        "experts": matched,
        "reason": "本地规则路由 → 跨领域问题（" + " + ".join(EXPERT_META[e]["label"] for e in matched) + "）",
        "tasks": {key: _TASKS[key] for key in matched},
    }


def _is_deep_guide_request(question: str) -> bool:
    """用户明确要求深度讲解/完整拆解/从开荒到毕业时，自动解除 500 字精简限制，确保不丢细节。"""
    q = (question or "").lower()
    markers = (
        "深度", "讲透", "详细", "完整", "全部", "全套", "拆解", "原理",
        "开荒到毕业", "换装", "做装顺序", "为什么这样搭配", "避坑", "闭环", "核心技能连法",
    )
    return sum(1 for k in markers if k in q) >= 1


def _report_text(results: list[dict], char_budget: int) -> str:
    """无损传递各专家去重后的原始查库证据 + 专家分析要点，杜绝二次压缩丢失数值/词缀/连线细节。"""
    seen_ev: set[tuple[str, str]] = set()
    ev_blocks: list[str] = []
    ev_budget = int(char_budget * 0.68)
    ev_used = 0

    # 按高价值证据优先排序（天梯原版蓝图 / 技能校验 / PoB2 实算 / 升华 / Wiki / 暗金 / 市价 / 词缀）
    prio = {
        "search_meta_builds": 1, "compare_meta_builds": 1,
        "validate_skill_groups": 2, "validate_skill_links": 2, "calculate_build_stats": 2,
        "get_ascendancy": 3, "read_wiki_page": 3, "search_wiki": 4,
        "get_skill_detail": 4, "search_skills": 5, "search_uniques": 5,
        "get_market_prices": 5, "search_crafting": 6, "search_mods": 6,
        "search_bases": 6, "calc_mod_probability": 6,
        "shortest_passive_path": 6, "shortest_passive_path_from_allocated": 6,
        "search_passives": 7, "search_keywords": 7, "rag_search": 8,
    }
    all_ev: list[dict] = []
    for res in results:
        for ev in (res.get("raw_evidence") or []):
            all_ev.append(ev)
    all_ev.sort(key=lambda e: prio.get(e.get("name", ""), 9))

    for ev in all_ev:
        name = ev.get("name") or ""
        args_str = json.dumps(ev.get("args") or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        sig = (name, args_str)
        if sig in seen_ev:
            continue
        seen_ev.add(sig)
        raw = str(ev.get("raw") or "")
        if not raw:
            continue
        per_item_cap = 6000 if prio.get(name, 9) <= 3 else 3600
        if len(raw) > per_item_cap:
            raw = raw[:per_item_cap] + "…[已裁切尾部]"
        block = f"### [{ev.get('label', '')}] `{name}({args_str[:120]})`\n{raw}"
        if ev_used + len(block) > ev_budget:
            rem = ev_budget - ev_used
            if rem > 400:
                ev_blocks.append(block[:rem] + "…")
                ev_used = ev_budget
            break
        ev_blocks.append(block)
        ev_used += len(block) + 2

    # 各专家独立分析意见（若有）
    notes_budget = max(4000, char_budget - ev_used)
    with_reply = [r for r in results if (r.get("reply") or "").strip()]
    note_parts: list[str] = []
    if with_reply:
        share = max(1200, notes_budget // len(with_reply))
        for r in with_reply:
            rep = (r.get("reply") or "").strip()
            if len(rep) > share:
                rep = rep[:share] + "…"
            note_parts.append(f"【{r['label']} 领域要点】（共调用 {len(r.get('tool_trace') or [])} 次工具）\n{rep}")

    sections = []
    if ev_blocks:
        sections.append("## 一、全专家并行实查原始数据库证据（已自动去重，权威数值以此处为准）\n\n" + "\n\n".join(ev_blocks))
    if note_parts:
        sections.append("## 二、各领域专家补充分析要点\n\n" + "\n\n".join(note_parts))
    return "\n\n".join(sections) or "（无可用查库数据）"


def synthesize_reports(
    user_messages: list,
    expert_results: list[dict],
    base_url: str,
    api_key: str,
    model: str,
    concise: bool = True,
    on_delta: Callable[[str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    plan_context: str = "",
) -> str:
    """主控汇总器：基于全量去重后的原始查库证据与各专家要点，真流式撰写完整、无冲突、不丢细节的最终方案。"""
    logic = _read_custom_logic()
    tree_block = format_tree_context_prompt_block()
    latest_q = user_messages[-1]["content"] if user_messages else ""
    effective_concise = bool(concise) and not _is_deep_guide_request(latest_q)
    brevity_rule = (
        "4. **紧凑直给**：直接给结论与紧凑表格/要点（每项点明关键数值与作用），不写废话和客套。\n"
        if effective_concise
        else (
            "4. **深度完整拆解（严禁偷懒缩水！）**：请充分利用下方全部原始数据库证据，按清晰章节（`# 一、...`、`## 1.1 ...`）、数据表格、机制流程图（```text）与公式把机制闭环、每组技能连法与校验结果、核心暗金与升华协同、防御/PoB2 数值推演、从开荒到毕业的分阶段换装与做装顺序、以及实战避坑全部讲透，绝不要用三言两语敷衍省略细节！\n"
        )
    )
    scope_guard = ""
    try:
        from server.scope_guard import POE2_SCOPE_SYSTEM_GUARD
        scope_guard = POE2_SCOPE_SYSTEM_GUARD
    except Exception:
        pass
    synth_prompt = (
        "你是流放实验室 MidCode 多专家系统的《流放之路2》（PoE2 1.0）**主控构筑架构师**。\n"
        f"{scope_guard}"
        "按本轮需求延续前文的职业、预算和目标；用户已换题时以新问题为准。下方包含 4 位专家并行查到的原始数据库证据与领域要点。"
        "优先采用原始工具证据，明确区分原版实装、本地已验证机制、估算与未收录边界；冲突未解时指出分歧与需补充的数据。\n"
        "要求：\n"
        "1. 严禁编造原始证据中未出现的数值、装备名或技能名；**严禁提及、联想或引用《流放之路 1》（PoE1）的任何内容**，只基于 PoE2 本地查库事实作答。\n"
        "2. 技能连线校验结论以 `validate_skill_groups`/`validate_skill_links` 的实查结果为准，**严禁因其他领域专家没有该工具而声称『validate_skill_links 当前不可用』**！\n"
        "3. 只有 `calculate_build_stats` 成功且输入对应当前角色时才能称为角色试算。示例面板、旧版构筑及默认值不可当作用户实测。"
        "禁止输出 Markdown 图片，直接写准确中文装备名/技能名。\n"
        f"{brevity_rule}"
        + (f"\n参考用户底层逻辑：\n{logic}\n" if logic else "")
        + tree_block
        + plan_context
    )
    rs = load_runtime_settings()
    window, reserve = rs["context_window"], rs["max_output_tokens"]
    room = context_budget(window, reserve) - estimate_tokens(synth_prompt) - estimate_tokens(latest_q)
    # 放宽汇总证据预算至最高 56,000 字符，完整保留全部技能、暗金、词缀、升华、Wiki 与 PoB2 实查细节
    reports_text = _report_text(expert_results, min(56_000, max(16_000, int(room * 0.78))))
    history = [
        {"role": m["role"], "content": str(m.get("content") or "")[:600]}
        for m in user_messages[:-1][-6:] if m.get("role") in ("user", "assistant")
    ]
    history.append({"role": "user", "content": f"用户问题：{latest_q}\n\n以下是各专家并行查库取得的完整实查证据与要点：\n\n{reports_text}"})
    msgs, _ = prepare_messages(synth_prompt, history, context_window=window, reserve_tokens=reserve)
    data = call_chat_api_stream(
        base_url,
        api_key,
        model,
        msgs,
        tools=None,
        stage="synthesizer",
        on_delta=on_delta,
        is_cancelled=is_cancelled,
    )
    m = data["choices"][0]["message"]
    return (m.get("content") or "").strip() or (m.get("reasoning_content") or "").strip() or "（模型返回空内容，请重试）"


def run_multi_agent(
    db: ModDatabase,
    user_messages: list,
    base_url: str,
    api_key: str,
    model: str,
    mode: str = "auto",
    fast_model: str = "",
    concise: bool = True,
    is_cancelled: Callable[[], bool] = lambda: False,
    on_progress: Callable[[str], None] | None = None,
    on_delta: Callable[[str], None] | None = None,
    rag_context: str = "",
    intent: ChatIntent | None = None,
    plan_context: str = "",
) -> dict:
    """
    入口：
      - mode='auto' : 0ms 本地规则路由（单域直接派给 1 个专家，跨域/BD 并发派给多专家 + 主控汇总）
      - mode='multi': 强制 4 专家并行协作 + 主控汇总
      - fast_model  : 选填，不限定模型品牌；填了则专家查库用 fast_model、主控汇总用 model；留空则全部用 model
    """
    if is_cancelled():
        return {"reply": "", "tool_trace": [], "tool_skills": [], "expert_trace": [], "cancelled": True}

    expert_model = (fast_model or "").strip() or model
    if intent is None:
        intent = understand_chat(user_messages, db)
        rag_context = intent.skill_evidence() + rag_context

    if mode == "multi":
        plan = {
            "route": "multi",
            "experts": ["mechanism", "skill", "gear", "passive"],
            "reason": "多专家深度构筑模式（4 专家并发协作）",
            "tasks": _TASKS,
        }
        if on_progress:
            on_progress("启动 4 位领域专家并发协作…")
    else:
        plan = local_route_query(user_messages, intent=intent)

    if is_cancelled():
        return {"reply": "", "tool_trace": [], "tool_skills": [], "expert_trace": [], "cancelled": True}

    # --- 路径 A：单专家快查（直接用主模型一步出结果） ---
    if plan.get("route") == "single":
        exp_key = plan["expert"]
        if on_progress:
            on_progress(f"直达【{EXPERT_META[exp_key]['label']}】…")
        res = run_expert(
            db, exp_key, user_messages, base_url, api_key, model, is_cancelled,
            on_progress=on_progress, concise=concise, for_multi=False, on_delta=on_delta,
            rag_context=rag_context,
        )
        if res.get("cancelled"):
            return {"reply": "", "tool_trace": [], "tool_skills": [], "expert_trace": [], "cancelled": True}
        return {
            "reply": res["reply"],
            "tool_trace": res["tool_trace"],
            "tool_skills": list(res["tool_skills"].values()),
            "passive_path": res.get("passive_path"),
            "route_info": {
                "mode": "single_expert",
                "reason": plan.get("reason", ""),
                "experts": [res["label"]],
            },
            "expert_trace": [{
                "expert": exp_key,
                "label": res["label"],
                "task": user_messages[-1]["content"] if user_messages else "",
                "tool_count": len(res["tool_trace"]),
                "tools": res["tool_trace"],
                "summary": res["reply"][:240],
            }],
        }

    # --- 路径 B：多专家并行协作 + 主控汇总 ---
    experts = plan.get("experts") or ["mechanism", "skill", "gear"]
    tasks_map = plan.get("tasks") or {}
    latest_q = user_messages[-1]["content"] if user_messages else ""
    if on_progress:
        names = " + ".join(EXPERT_META[ek]["label"] for ek in experts if ek in EXPERT_META)
        on_progress(f"并发派发：{names}")

    def _run_one(ek: str):
        sub_task = tasks_map.get(ek) or latest_q
        sub_msgs = user_messages[:-1] + [{"role": "user", "content": f"原问题：{latest_q}\n本轮分工：{sub_task}\n仅答本领域，分清查库事实、假设与未验证项。"}]
        r = run_expert(
            db, ek, sub_msgs, base_url, api_key, expert_model, is_cancelled,
            on_progress=on_progress, concise=concise, for_multi=True,
            rag_context=rag_context,
        )
        r["task"] = sub_task
        return r

    results_by_key = {}
    failed_errors = []
    done_cnt = 0
    total_exp = len(experts)
    with concurrent.futures.ThreadPoolExecutor(max_workers=total_exp) as ex:
        # 显式拷贝当前线程的 contextvars，保证并发专家线程继承用户级设置与 UsageCollector
        futs = {ex.submit(contextvars.copy_context().run, _run_one, ek): ek for ek in experts}
        for fut in concurrent.futures.as_completed(futs):
            ek = futs[fut]
            done_cnt += 1
            try:
                results_by_key[ek] = fut.result()
                if on_progress:
                    on_progress(f"多专家进度：{done_cnt}/{total_exp} 位已完成（{EXPERT_META[ek]['label']}）")
            except Exception as exc:
                logging.getLogger("poe2lab.ai").warning("[EXPERT_FALLBACK] expert=%s err=%s", ek, exc)
                failed_errors.append((ek, exc))
                if on_progress:
                    on_progress(f"[{EXPERT_META[ek]['label']}] ⚠ 响应超时或异常，其余专家报告继续汇总（{done_cnt}/{total_exp}）")
                results_by_key[ek] = {
                    "expert": ek,
                    "label": EXPERT_META[ek]["label"],
                    "task": tasks_map.get(ek) or latest_q,
                    "reply": f"（本域专家本次请求异常：{exc}，请主控基于其他专家的实查证据补全并注明未二次核验部分）",
                    "tool_trace": [],
                    "tool_skills": {},
                    "passive_path": None,
                    "cancelled": False,
                }
    # 若全部专家都失败（例如上游全挂或预算不足），直接抛出首个真实错误，不产出空壳回答
    if len(failed_errors) >= total_exp and failed_errors:
        raise failed_errors[0][1]

    if is_cancelled():
        return {"reply": "", "tool_trace": [], "tool_skills": [], "expert_trace": [], "cancelled": True}

    ordered_results = [results_by_key[ek] for ek in experts if ek in results_by_key]
    merged_tools = []
    merged_skills = {}
    expert_trace = []
    merged_passive_path = None
    for r in ordered_results:
        for t in r["tool_trace"]:
            merged_tools.append({"name": f"[{r['label']}] {t['name']}", "args": t["args"], "summary": t["summary"]})
        merged_skills.update(r["tool_skills"])
        if r.get("passive_path"):
            merged_passive_path = r["passive_path"]
        expert_trace.append({
            "expert": r["expert"],
            "label": r["label"],
            "task": r.get("task", ""),
            "tool_count": len(r["tool_trace"]),
            "tools": r["tool_trace"],
            "summary": r["reply"],
        })

    if on_progress:
        on_progress("主控构筑师正在汇总最终方案…")
    final_reply = synthesize_reports(
        user_messages,
        ordered_results,
        base_url,
        api_key,
        model,
        concise=concise,
        on_delta=on_delta,
        is_cancelled=is_cancelled,
        plan_context=plan_context,
    )
    return {
        "reply": final_reply,
        "tool_trace": merged_tools,
        "tool_skills": list(merged_skills.values()),
        "passive_path": merged_passive_path,
        "route_info": {
            "mode": "multi_expert",
            "reason": plan.get("reason", ""),
            "experts": [r["label"] for r in ordered_results],
        },
        "expert_trace": expert_trace,
    }
