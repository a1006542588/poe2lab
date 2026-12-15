"""多租户 Agent 对话执行器：请求隔离、取消控制、SSE 进度推送、精准计费与消息落库。"""
from __future__ import annotations

import json
import threading
import time
from typing import Callable

from engine.agent import (
    DEFAULT_RUNTIME_SETTINGS,
    SETTING_RANGES,
    TOOLS,
    build_system_prompt,
    call_chat_api,
    call_chat_api_stream,
    clip_tool_result,
    context_budget,
    dispatch_tool,
    prepare_messages,
    sanitize_runtime_settings,
    shrink_messages_to_budget,
)
from engine.build_planner import chat_plan, format_plans
from engine.chat_intent import understand_chat
from engine.multi_agent import _is_deep_guide_request, run_multi_agent
from engine.tool_calls import FINAL_INSTRUCTION, ToolCalls
from server.tool_summaries import _summarize_single_tool
from server.atlas import get_atlas_db
from server.config import settings
from pydantic import BaseModel, Field
from server.request_context import ToolResultCache, UsageCollector, scoped_request_context
from server.scope_guard import check_poe2_scope

_CANCEL_LOCK = threading.Lock()
# 使用 (user_id, request_id) 作为 key，彻底隔离不同用户的取消操作
_CANCELLED_KEYS: set[tuple[int, str]] = set()


def mark_request_cancelled(user_id: int, request_id: str) -> None:
    if not request_id:
        return
    with _CANCEL_LOCK:
        _CANCELLED_KEYS.add((user_id, request_id))


def is_request_cancelled(user_id: int, request_id: str) -> bool:
    if not request_id:
        return False
    with _CANCEL_LOCK:
        return (user_id, request_id) in _CANCELLED_KEYS


def clear_request_cancelled(user_id: int, request_id: str) -> None:
    if not request_id:
        return
    with _CANCEL_LOCK:
        _CANCELLED_KEYS.discard((user_id, request_id))


def get_user_clamp_ranges() -> dict:
    """多租户模式下收紧单用户可调参数上限，防止单次请求拉满步数或上下文。"""
    ranges = dict(SETTING_RANGES)
    ranges["single_max_steps"] = (1, settings.max_user_single_steps)
    ranges["expert_max_steps"] = (1, settings.max_user_expert_steps)
    ranges["context_window"] = (4000, settings.max_user_context_window)
    return ranges


class LocalPreferences(BaseModel):
    settings: dict = Field(default_factory=dict)
    custom_logic: str | None = Field(default=None, max_length=20000)
    unique_tags: dict[str, list[str]] = Field(default_factory=dict, max_length=1000)

    def unpack(self):
        rs = sanitize_runtime_settings(self.settings, base=DEFAULT_RUNTIME_SETTINGS, clamp_ranges=get_user_clamp_ranges())
        tags = {slug[:160]: [t[:32] for t in values[:20]] for slug, values in self.unique_tags.items()}
        return rs, self.custom_logic, tags


def _run_single_agent(
    user_messages: list,
    base_url: str,
    api_key: str,
    model: str,
    rs: dict,
    *,
    concise: bool = True,
    is_cancelled: Callable[[], bool] = lambda: False,
    on_progress: Callable[[str], None] | None = None,
    on_delta: Callable[[str], None] | None = None,
    allowed_tools: list[str] | None = None,
    custom_system_prompt: str | None = None,
    rag_context: str = "",
) -> dict:
    db = get_atlas_db()
    max_steps = rs["single_max_steps"]
    context_window = rs["context_window"]
    active_tools = (
        [t for t in TOOLS if t.get("function", {}).get("name") in set(allowed_tools)]
        if allowed_tools is not None
        else TOOLS
    )
    latest_q = (user_messages[-1].get("content") or "") if user_messages else ""
    eff_concise = bool(concise) and not _is_deep_guide_request(latest_q)
    sys_prompt = custom_system_prompt if custom_system_prompt else (build_system_prompt(concise=eff_concise) + (rag_context or ""))
    messages, _dropped = prepare_messages(
        sys_prompt,
        user_messages,
        context_window=context_window,
        reserve_tokens=rs["max_output_tokens"],
    )
    tool_trace = []
    tool_skills = {}
    last_passive_path = None
    calls = ToolCalls(active_tools)
    stalled = 0
    turn_budget = context_budget(context_window, rs["max_output_tokens"])

    max_calls_per_step = 8
    max_total_tools = 24

    for step in range(max_steps):
        if is_cancelled():
            return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
        tc_mode = "required" if (step == 0 and rs["require_tool_first"] and active_tools) else "auto"
        messages = shrink_messages_to_budget(messages, turn_budget)
        # 统一走 SSE 流式保持连接活性并支持秒级取消（首轮 tool_choice=required 不吐正文）
        data = call_chat_api_stream(
            base_url,
            api_key,
            model,
            messages,
            active_tools or None,
            tool_choice=tc_mode if active_tools else "auto",
            stage="single_agent",
            on_delta=(on_delta if tc_mode != "required" else None),
            is_cancelled=is_cancelled,
            on_progress=on_progress,
        )
        if is_cancelled():
            return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
        msg = data["choices"][0]["message"]
        messages.append(msg)
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            return {
                "reply": msg.get("content", "") or msg.get("reasoning_content", ""),
                "tool_trace": tool_trace,
                "tool_skills": list(tool_skills.values()),
                "passive_path": last_passive_path,
            }
        before = len(calls.seen)
        step_exec = 0
        for tc in tool_calls:
            if is_cancelled():
                return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
            if step_exec >= max_calls_per_step or len(tool_trace) >= max_total_tools:
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps({"note": "本轮查库配额已足，请直接基于已取得的查库事实整理完整回答。"}, ensure_ascii=False),
                })
                continue
            accepted = calls.accept(tc, messages)
            if not accepted:
                continue
            fn_name, fn_args = accepted
            step_exec += 1
            if on_progress:
                on_progress(f"[Agent] 调用 {fn_name} ({len(tool_trace) + 1}/{max_total_tools})…")
            result_str = dispatch_tool(db, fn_name, fn_args)
            result_obj = json.loads(result_str)
            if fn_name in ("shortest_passive_path", "shortest_passive_path_from_allocated") and not result_obj.get("error"):
                last_passive_path = result_obj
            summary = _summarize_single_tool(fn_name, result_obj, tool_skills)
            tool_trace.append({"name": fn_name, "args": fn_args, "summary": summary})
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": clip_tool_result(result_str, context_window, f"工具 {fn_name} 的结果"),
            })
        if len(tool_trace) >= max_total_tools:
            break
        stalled = stalled + 1 if len(calls.seen) == before else 0
        if stalled >= 2:
            break

    # 强制最终收口轮（tools=None）：绝不把前面查到的精确数据扔掉而返回“已达最大轮次”！
    if is_cancelled():
        return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
    if on_progress:
        on_progress(f"[Agent] 查库完成（{len(tool_trace)} 次），正在综合生成最终完整答案…")
    messages.append({
        "role": "user",
        "content": FINAL_INSTRUCTION,
    })
    messages = shrink_messages_to_budget(messages, turn_budget)
    if on_delta:
        final_data = call_chat_api_stream(
            base_url,
            api_key,
            model,
            messages,
            None,
            stage="single_agent_final",
            on_delta=on_delta,
            is_cancelled=is_cancelled,
        )
    else:
        final_data = call_chat_api(base_url, api_key, model, messages, None, stage="single_agent_final")
    final_msg = final_data["choices"][0]["message"]
    return {
        "reply": final_msg.get("content", "") or final_msg.get("reasoning_content", ""),
        "tool_trace": tool_trace,
        "tool_skills": list(tool_skills.values()),
        "passive_path": last_passive_path,
    }


def execute_agent_chat(
    *,
    user_id: int,
    request_id: str,
    user_messages: list[dict],
    base_url: str,
    api_key: str,
    model_name: str,
    fast_model_name: str,
    mode: str,
    concise: bool,
    runtime_settings: dict,
    custom_logic: str | None,
    unique_tags: dict[str, list[str]],
    tree_context: dict | None = None,
    on_progress: Callable[[str], None] | None = None,
    on_delta: Callable[[str], None] | None = None,
    allowed_tools: list[str] | None = None,
    custom_system_prompt: str | None = None,
    collector: UsageCollector | None = None,
) -> tuple[dict, dict, float]:
    """在请求级隔离上下文中执行单 Agent 或多专家协作，返回 (result_dict, usage_summary, elapsed_sec)。"""
    collector = collector or UsageCollector()
    tool_cache = ToolResultCache()
    t0 = time.time()
    db = get_atlas_db()

    def _cancelled() -> bool:
        return is_request_cancelled(user_id, request_id)

    # Layer 1 零令牌领域护栏：拦截非《流放之路 2》问题、越狱提示注入与真实模型探针（不消耗上游额度）
    if custom_system_prompt is None:
        allowed, refusal_text = check_poe2_scope(
            user_messages,
            has_tree_context=bool(
                tree_context
                and (
                    tree_context.get("allocated_ids")
                    or tree_context.get("class_name")
                    or tree_context.get("keystones")
                )
            ),
        )
        if not allowed:
            if on_delta:
                on_delta(refusal_text)
            clear_request_cancelled(user_id, request_id)
            return (
                {
                    "reply": refusal_text,
                    "tool_trace": [],
                    "tool_skills": [],
                    "scope_blocked": True,
                    "elapsed_sec": 0.0,
                },
                collector.summary(),
                0.0,
            )

    # 零轮次 Auto-RAG 预检索：自动从全量 14 源 Hybrid RAG 召回最相关 PoE2 事实依据（<150ms，不污染专用做装蓝图 Prompt）
    rag_context = ""
    plan_context = ""
    intent = None
    if custom_system_prompt is None and user_messages:
        intent = understand_chat(user_messages, db, tree_context)
        if allowed_tools is None and not _cancelled():
            direct = intent.exact_answer(db) if mode == "auto" else None
            plan = chat_plan(db, intent, tree_context) if not direct else None
            if plan:
                if on_progress:
                    on_progress(f"已核对 1.0 构筑候选：{len(plan.get('plans', []))} 套。")
                if intent.question.startswith("本地推演"):
                    refs = {s["slug"]: {"slug": s["slug"], "name": s["name"]} for p in plan.get("plans", [])
                            for s in p["ready"] + p["supports"]}
                    direct = {"reply": format_plans(plan), "tool_skills": list(refs.values()),
                              "tool_trace": [{"name": "plan_builds", "args": {}, "summary": {"matched_count": len(plan.get('plans', []))}}],
                              "route_info": {"mode": "local", "experts": [], "reason": "本地推演"}}
                else:
                    plan_context = "\n\n【1.0 候选，仅供比选。遵守用户限制，保留未满足的条件。】\n" + format_plans(plan)[:2200]
            if direct:
                try:
                    if on_delta:
                        on_delta(direct["reply"])
                    direct["elapsed_sec"] = round(time.time() - t0, 1)
                    return direct, collector.summary(), direct["elapsed_sec"]
                finally:
                    clear_request_cancelled(user_id, request_id)
        rag_context = plan_context + intent.skill_evidence()
        if intent.query and len(rag_context) < 2200:
            try:
                from server.rag_engine import build_auto_rag_context
                rag_context += build_auto_rag_context(intent.query, top_k=5, max_chars=2600 - len(rag_context))
            except Exception:
                pass  # 模糊检索不可用时仍保留本地宝石证据
        if rag_context and on_progress:
            on_progress("已查到相关本地资料，正在核对…")

    with scoped_request_context(
        runtime_settings=runtime_settings,
        custom_logic=custom_logic,
        unique_tags=unique_tags,
        usage_collector=collector,
        tool_cache=tool_cache,
        tree_context=tree_context,
    ):
        try:
            if mode in ("auto", "multi") and custom_system_prompt is None and allowed_tools is None:
                res = run_multi_agent(
                    db,
                    user_messages,
                    base_url,
                    api_key,
                    model_name,
                    mode=mode,
                    fast_model=fast_model_name,
                    intent=intent,
                    plan_context=plan_context,
                    concise=concise,
                    is_cancelled=_cancelled,
                    on_progress=on_progress,
                    on_delta=on_delta,
                    rag_context=rag_context,
                )
            else:
                if on_progress:
                    on_progress("[单 Agent] 正在查库…")
                res = _run_single_agent(
                    user_messages,
                    base_url,
                    api_key,
                    model_name,
                    runtime_settings,
                    concise=concise,
                    is_cancelled=_cancelled,
                    on_progress=on_progress,
                    on_delta=on_delta,
                    allowed_tools=allowed_tools,
                    custom_system_prompt=custom_system_prompt,
                    rag_context=rag_context,
                )
        finally:
            clear_request_cancelled(user_id, request_id)

    elapsed = round(time.time() - t0, 1)
    res["elapsed_sec"] = elapsed
    return res, collector.summary(), elapsed
