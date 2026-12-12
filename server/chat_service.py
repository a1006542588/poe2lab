"""多租户 Agent 对话执行器：请求隔离、取消控制、SSE 进度推送、精准计费与消息落库。"""
from __future__ import annotations

import json
import threading
import time
from typing import Callable

from agent_demo import (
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
from multi_agent import run_multi_agent
from server.atlas import get_atlas_db
from server.config import settings
from server.models import UserPreference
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


def load_user_preferences_payload(pref: UserPreference | None) -> tuple[dict, str | None, dict[str, list[str]]]:
    rs = dict(DEFAULT_RUNTIME_SETTINGS)
    custom_logic: str | None = None
    unique_tags: dict[str, list[str]] = {}
    if pref:
        try:
            saved_rs = json.loads(pref.runtime_settings_json or "{}")
            if isinstance(saved_rs, dict):
                rs = sanitize_runtime_settings(saved_rs, base=DEFAULT_RUNTIME_SETTINGS, clamp_ranges=get_user_clamp_ranges())
        except Exception:
            pass
        custom_logic = pref.custom_logic  # None 表示使用默认；"" 表示用户显式清空
        try:
            saved_tags = json.loads(pref.unique_tags_json or "{}")
            if isinstance(saved_tags, dict):
                unique_tags = {str(k): list(v) for k, v in saved_tags.items() if isinstance(v, list)}
        except Exception:
            pass
    return rs, custom_logic, unique_tags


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
    sys_prompt = custom_system_prompt if custom_system_prompt else (build_system_prompt(concise=concise) + (rag_context or ""))
    messages, _dropped = prepare_messages(
        sys_prompt,
        user_messages,
        context_window=context_window,
        reserve_tokens=rs["max_output_tokens"],
    )
    tool_trace = []
    tool_skills = {}
    last_passive_path = None
    seen_calls: set[str] = set()
    turn_budget = context_budget(context_window, rs["max_output_tokens"])

    for step in range(max_steps):
        if is_cancelled():
            return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
        tc_mode = "required" if (step == 0 and rs["require_tool_first"] and active_tools) else "auto"
        messages = shrink_messages_to_budget(messages, turn_budget)
        if on_delta and tc_mode != "required":
            data = call_chat_api_stream(
                base_url,
                api_key,
                model,
                messages,
                active_tools or None,
                tool_choice=tc_mode if active_tools else "auto",
                stage="single_agent",
                on_delta=on_delta,
                is_cancelled=is_cancelled,
                on_progress=on_progress,
            )
        else:
            data = call_chat_api(
                base_url,
                api_key,
                model,
                messages,
                active_tools or None,
                tool_choice=tc_mode if active_tools else "auto",
                stage="single_agent",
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
        for tc in tool_calls:
            if is_cancelled():
                return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
            fn_name = tc["function"]["name"]
            try:
                fn_args = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                fn_args = {}
            call_sig = f"{fn_name}:{json.dumps(fn_args, sort_keys=True, ensure_ascii=False)}"
            if call_sig in seen_calls:
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps({"note": "该完全相同的工具查询已执行过，请勿重复调用，直接综合已有数据给出最终回答。"}, ensure_ascii=False),
                })
                continue
            seen_calls.add(call_sig)
            if on_progress:
                on_progress(f"[Agent] 调用 {fn_name}…")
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

    # 强制最终收口轮（tools=None）：绝不把前面查到的精确数据扔掉而返回“已达最大轮次”！
    if is_cancelled():
        return {"reply": "", "tool_trace": tool_trace, "tool_skills": list(tool_skills.values()), "cancelled": True}
    if on_progress:
        on_progress(f"[Agent] 查库完成（{len(tool_trace)} 次），正在综合生成最终完整答案…")
    messages.append({
        "role": "user",
        "content": "你已完成全部本地数据库检索，现在禁止继续调用工具。请立刻综合上方全部精确数据，直接给出完整、准确的最终结论（如有 JSON 蓝图等格式要求请严格按要求完整输出）。",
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


def _summarize_single_tool(fn_name: str, result_obj: dict, tool_skills: dict) -> dict:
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
    if fn_name in ("search_uniques", "search_keywords"):
        return {"matched_count": result_obj.get("matched_count", 0)}
    if fn_name == "get_skill_detail":
        if result_obj.get("slug") and result_obj.get("name"):
            tool_skills[result_obj["slug"]] = {
                "slug": result_obj["slug"],
                "name": result_obj["name"],
                "category": result_obj.get("category", ""),
            }
        return {
            "name": result_obj.get("name"),
            "level_rows": len((result_obj.get("level_effect") or {}).get("rows") or []),
            "supported_by": len(result_obj.get("supported_by_names") or []),
        }
    if fn_name == "rank_skills_by_level":
        top = result_obj.get("top_items") or []
        for it in top:
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {
            "scanned_gems": result_obj.get("scanned_gems", 0),
            "matched_count": result_obj.get("matched_count", 0),
            "top1": f"{top[0]['name']} ({top[0]['metric_value']})" if top else "-",
        }
    if fn_name == "search_skills":
        for it in (result_obj.get("items") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {"matched_count": result_obj.get("matched_count", 0)}
    if fn_name == "search_mechanism":
        for it in (result_obj.get("skills") or []):
            if it.get("slug") and it.get("name"):
                tool_skills[it["slug"]] = {
                    "slug": it["slug"],
                    "name": it["name"],
                    "category": it.get("category", ""),
                }
        return {
            "unique_matched_count": result_obj.get("unique_matched_count", 0),
            "mod_matched_count": result_obj.get("mod_matched_count", 0),
            "skill_matched_count": result_obj.get("skill_matched_count", 0),
        }
    if fn_name == "validate_skill_links":
        return {
            "main_skill": result_obj.get("main_skill"),
            "valid": result_obj.get("valid_count"),
            "invalid": result_obj.get("invalid_count"),
        }
    if fn_name == "validate_skill_groups":
        return {
            "total_groups": result_obj.get("total_groups"),
            "all_valid": result_obj.get("all_groups_valid"),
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
    if fn_name == "rag_search":
        hits = result_obj.get("results") or []
        return {
            "matched_count": result_obj.get("matched_count", len(hits)),
            "elapsed_ms": result_obj.get("elapsed_ms"),
            "top_sources": [f"{h.get('doc_type')}:{h.get('title','')[:18]}" for h in hits[:3]],
        }
    return {"matched_count": result_obj.get("matched_count", 0)}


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
) -> tuple[dict, dict, float]:
    """在请求级隔离上下文中执行单 Agent 或多专家协作，返回 (result_dict, usage_summary, elapsed_sec)。"""
    collector = UsageCollector()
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
    if custom_system_prompt is None and user_messages:
        latest_text = ""
        for m in reversed(user_messages):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    latest_text = c
                elif isinstance(c, list):
                    latest_text = " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict) and p.get("type") == "text")
                break
        if latest_text:
            try:
                from server.rag_engine import build_auto_rag_context
                # 若含超长 PoB2 上下文，仅取用户主问题前 400 字做语义检索以防稀释关键词
                q_rag = latest_text.split("【当前已导入 PoB2")[0].strip()[:400] or latest_text[:400]
                rag_context = build_auto_rag_context(q_rag, top_k=5, max_chars=2600)
                if rag_context and on_progress:
                    on_progress("[Hybrid RAG] 已从全库 14 源预召回跨源事实依据…")
            except Exception:
                rag_context = ""

    with scoped_request_context(
        runtime_settings=runtime_settings,
        custom_logic=custom_logic,
        unique_tags=unique_tags,
        usage_collector=collector,
        tool_cache=tool_cache,
        tree_context=tree_context,
    ):
        try:
            if mode in ("auto", "multi"):
                res = run_multi_agent(
                    db,
                    user_messages,
                    base_url,
                    api_key,
                    model_name,
                    mode=mode,
                    fast_model=fast_model_name,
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
