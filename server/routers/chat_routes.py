"""AI 对话接口（SSE 流式进度 + 同步回退 + 取消 + 并发锁 + 公测免费每日次数与游客试问）。"""
from __future__ import annotations

import asyncio
import json
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.ai_budget import (
    get_user_daily_quota,
    guest_cancel_uid,
    mode_call_weight,
    reserve,
    reserve_guest,
)
from server.auth import get_client_ip, get_optional_user
from server.billing import (
    concurrency_guard,
    guest_concurrency_guard,
    micro_to_cny,
    precheck_user_balance,
    settle_chat_usage,
)
from server.chat_service import (
    LocalPreferences,
    execute_agent_chat,
    mark_request_cancelled,
)
from server.database import SessionLocal, get_db
from server.model_display import mask_public_model_label, mask_public_model_slug
from server.models import LLMModel, User

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    preferences: LocalPreferences = Field(default_factory=LocalPreferences)
    conversation_id: str | None = None
    messages: list[dict] = Field(default_factory=list)
    model_slug: str = ""
    mode: str = "single"  # single | multi | auto
    concise: bool = True
    request_id: str = ""
    tree_context: dict | None = None


class CancelRequest(BaseModel):
    request_id: str = ""


def _resolve_model(db: Session, slug: str) -> LLMModel:
    s = (slug or "").strip()
    model: LLMModel | None = None
    if s:
        model = db.execute(select(LLMModel).where(LLMModel.slug == s, LLMModel.enabled.is_(True))).scalar_one_or_none()
        if not model:
            enabled = db.execute(
                select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order, LLMModel.id)
            ).scalars().all()
            model = next((m for m in enabled if mask_public_model_slug(m.slug) == s), None)
    if not model:
        model = db.execute(
            select(LLMModel).where(LLMModel.enabled.is_(True), LLMModel.is_default.is_(True))
        ).scalar_one_or_none()
    if not model:
        model = db.execute(
            select(LLMModel).where(LLMModel.enabled.is_(True)).order_by(LLMModel.sort_order, LLMModel.id)
        ).scalars().first()
    if not model:
        raise HTTPException(status_code=503, detail="站点暂未启用任何可用模型，请联系管理员在后台配置")
    if not (model.api_key or "").strip():
        raise HTTPException(
            status_code=503,
            detail=f"模型「{mask_public_model_label(model.display_name)}」尚未配置上游接口密钥，请联系管理员在后台完成配置",
        )
    return model


def _clean_messages(messages: list[dict]) -> list[dict]:
    if not messages:
        raise HTTPException(status_code=400, detail="消息列表不能为空")
    clean_msgs: list[dict] = []
    for m in messages[-40:]:
        role = m.get("role")
        content = m.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            clean_msgs.append({"role": role, "content": content[:20000]})
    if not clean_msgs or clean_msgs[-1]["role"] != "user":
        raise HTTPException(status_code=400, detail="最后一条消息必须是用户输入")
    if not clean_msgs[-1]["content"].strip():
        raise HTTPException(status_code=400, detail="消息内容不能为空")
    return clean_msgs


def _prepare_chat_context(db: Session, user: User | None, guest_ip: str, req: ChatRequest):
    clean_msgs = _clean_messages(req.messages)
    model_cfg = _resolve_model(db, req.model_slug)
    rs, custom_logic, unique_tags = req.preferences.unpack()
    rs = dict(rs)
    eff_mode = (req.mode if req.mode in ("single", "multi", "auto") else "single") if user is not None else "single"

    if user is not None:
        ok_bal, bal_micro = precheck_user_balance(db, user.id)
        if not ok_bal:
            raise HTTPException(
                status_code=402,
                detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}），请在账户中兑换卡密或联系管理员充值",
            )
        rs["single_max_steps"] = min(int(rs.get("single_max_steps") or 6), 6)
        rs["expert_max_steps"] = min(int(rs.get("expert_max_steps") or 4), 4)
        budget = reserve(db, user.id, model_cfg, mode=eff_mode)
        db.commit()
    else:
        # 公测游客免登体验：最多携带最近 8 条上下文，单智能体快速响应
        clean_msgs = clean_msgs[-8:]
        rs["single_max_steps"] = min(int(rs.get("single_max_steps") or 5), 5)
        budget = reserve_guest(db, guest_ip, model_cfg, mode="single")
    return clean_msgs, model_cfg, uuid.uuid4().hex, rs, custom_logic, unique_tags, budget


def _settle_chat(
    *,
    user_id: int | None,
    conv_id: str,
    model_id: int,
    mode: str,
    res: dict,
    usage_summary: dict,
    elapsed: float,
    error_msg: str = "",
    budget=None,
) -> dict:
    with SessionLocal() as sdb:
        model_cfg = budget.model if budget else sdb.get(LLMModel, model_id)
        status_str = "error" if error_msg else ("cancelled" if res.get("cancelled") else "ok")
        if user_id is None:
            cost_micro, quota_info = budget.settle(
                sdb, mode=mode, usage_summary=usage_summary, status=status_str, error_msg=error_msg
            )
            return {
                "conversation_id": conv_id,
                "model_slug": mask_public_model_slug(model_cfg.slug),
                "model_display_name": mask_public_model_label(model_cfg.display_name),
                "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
                "cached_tokens": int(usage_summary.get("cached_tokens") or 0),
                "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
                "calls_count": int(usage_summary.get("calls_count") or 0),
                "cost_micro_cny": cost_micro,
                "cost_cny": micro_to_cny(cost_micro),
                "call_weight": mode_call_weight(mode) if status_str == "ok" else 0,
                "quota": quota_info,
            }

        cost_micro, new_bal = settle_chat_usage(
            sdb,
            user_id=user_id,
            conversation_id=conv_id,
            model_cfg=model_cfg,
            mode=mode,
            usage_summary=usage_summary,
            status=status_str,
            error_msg=error_msg,
            commit=False,
            budget=budget,
        )
        sdb.commit()
        quota_info = get_user_daily_quota(sdb, user_id)

        return {
            "conversation_id": conv_id,
            "model_slug": mask_public_model_slug(model_cfg.slug),
            "model_display_name": mask_public_model_label(model_cfg.display_name),
            "prompt_tokens": int(usage_summary.get("prompt_tokens") or 0),
            "cached_tokens": int(usage_summary.get("cached_tokens") or 0),
            "completion_tokens": int(usage_summary.get("completion_tokens") or 0),
            "calls_count": int(usage_summary.get("calls_count") or 0),
            "cost_micro_cny": cost_micro,
            "cost_cny": micro_to_cny(cost_micro),
            "balance_micro_cny": new_bal,
            "balance_cny": micro_to_cny(new_bal),
            "call_weight": mode_call_weight(mode) if status_str == "ok" else 0,
            "quota": quota_info,
        }


def _sse_pack(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/api/chat/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"
    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="你已有一条进行中的 AI 对话，请等待完成或先点击停止")

    budget = None
    try:
        clean_msgs, model_cfg, conv_id, rs, custom_logic, unique_tags, budget = _prepare_chat_context(
            db, user, guest_ip, req
        )
    except Exception:
        guard.release(guard_key)
        raise

    req_id = (req.request_id or "").strip() or uuid.uuid4().hex
    # 游客体验固定使用轻量单智能体，响应更快且成本可控
    mode = (req.mode if req.mode in ("single", "multi", "auto") else "single") if user is not None else "single"
    model_id = model_cfg.id
    base_url = model_cfg.base_url
    api_key = model_cfg.api_key
    model_name = model_cfg.model_name
    fast_model_name = model_cfg.fast_model_name
    user_id = user.id if user is not None else None
    exec_uid = user.id if user is not None else guest_cancel_uid(guest_ip)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    def _push(ev: str, payload: dict):
        loop.call_soon_threadsafe(queue.put_nowait, (ev, payload))

    tree_context = req.tree_context if isinstance(req.tree_context, dict) else None

    def _worker():
        try:
            _push(
                "meta",
                {
                    "conversation_id": conv_id,
                    "request_id": req_id,
                    "model_slug": mask_public_model_slug(model_cfg.slug),
                    "model_display_name": mask_public_model_label(model_cfg.display_name),
                },
            )
            _push("progress", {"text": "已连接服务端，开始检索流放之路 2（1.0）全量词缀与机制库…"})
            res, usage_summary, elapsed = execute_agent_chat(
                user_id=exec_uid,
                request_id=req_id,
                user_messages=clean_msgs,
                collector=budget,
                base_url=base_url,
                api_key=api_key,
                model_name=model_name,
                fast_model_name=fast_model_name,
                mode=mode,
                concise=req.concise,
                runtime_settings=rs,
                custom_logic=custom_logic,
                unique_tags=unique_tags,
                tree_context=tree_context,
                on_progress=lambda text: _push("progress", {"text": text}),
                on_delta=lambda text: _push("delta", {"text": text}),
            )
            billing_info = _settle_chat(
                user_id=user_id,
                conv_id=conv_id,
                model_id=model_id,
                mode=mode,
                res=res,
                usage_summary=usage_summary,
                elapsed=elapsed,
                budget=budget,
            )
            res["billing"] = billing_info
            res["conversation_id"] = conv_id
            _push("done", res)
        except Exception as e:
            err_txt = f"HTTP {e.status_code}: {e.detail}" if isinstance(e, HTTPException) else f"{type(e).__name__}: {e}"
            budget.abort(mode, conv_id, error_msg=err_txt)
            _push("error", {"error": str(e.detail if isinstance(e, HTTPException) else e), "conversation_id": conv_id})
        finally:
            guard.release(guard_key)
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=_worker, daemon=True).start()

    async def _gen():
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=15.0)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                continue
            if item is None:
                break
            ev, payload = item
            yield _sse_pack(ev, payload)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/chat")
def chat_sync(
    req: ChatRequest,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """非流式同步对话接口（便于自动化测试与简单客户端调用）。"""
    guest_ip = get_client_ip(request)
    guard = concurrency_guard if user is not None else guest_concurrency_guard
    guard_key = user.id if user is not None else f"guest:{guest_ip}"
    if not guard.acquire(guard_key):
        raise HTTPException(status_code=429, detail="你已有一条进行中的 AI 对话，请等待完成或先点击停止")
    budget = None
    conv_id = ""
    mode = "single"
    try:
        clean_msgs, model_cfg, conv_id, rs, custom_logic, unique_tags, budget = _prepare_chat_context(
            db, user, guest_ip, req
        )
        req_id = (req.request_id or "").strip() or uuid.uuid4().hex
        mode = (req.mode if req.mode in ("single", "multi", "auto") else "single") if user is not None else "single"
        exec_uid = user.id if user is not None else guest_cancel_uid(guest_ip)
        res, usage_summary, elapsed = execute_agent_chat(
            user_id=exec_uid,
            request_id=req_id,
            user_messages=clean_msgs,
            collector=budget,
            base_url=model_cfg.base_url,
            api_key=model_cfg.api_key,
            model_name=model_cfg.model_name,
            fast_model_name=model_cfg.fast_model_name,
            mode=mode,
            concise=req.concise,
            runtime_settings=rs,
            custom_logic=custom_logic,
            unique_tags=unique_tags,
            tree_context=req.tree_context if isinstance(req.tree_context, dict) else None,
        )
        billing_info = _settle_chat(
            user_id=user.id if user is not None else None,
            conv_id=conv_id,
            model_id=model_cfg.id,
            mode=mode,
            res=res,
            usage_summary=usage_summary,
            elapsed=elapsed,
            budget=budget,
        )
        res["billing"] = billing_info
        res["conversation_id"] = conv_id
        return res
    except Exception as e:
        if budget is not None:
            err_txt = f"HTTP {e.status_code}: {e.detail}" if isinstance(e, HTTPException) else f"{type(e).__name__}: {e}"
            budget.abort(mode, conv_id, error_msg=err_txt)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"AI 请求失败：{e}") from e
    finally:
        guard.release(guard_key)


@router.post("/api/chat_cancel")
def chat_cancel(
    req: CancelRequest,
    request: Request,
    user: User | None = Depends(get_optional_user),
):
    uid = user.id if user is not None else guest_cancel_uid(get_client_ip(request))
    mark_request_cancelled(uid, (req.request_id or "").strip())
    return {"ok": True}
