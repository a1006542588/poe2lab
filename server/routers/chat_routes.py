"""AI 对话接口（SSE 流式进度 + 同步回退 + 取消 + 并发锁 + 精准微元扣费与云端落库）。"""
from __future__ import annotations

import asyncio
import json
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.auth import get_current_user
from server.billing import (
    concurrency_guard,
    micro_to_cny,
    precheck_user_balance,
    settle_chat_usage,
)
from server.chat_service import (
    execute_agent_chat,
    load_user_preferences_payload,
    mark_request_cancelled,
)
from server.database import SessionLocal, get_db
from server.model_display import mask_public_model_label, mask_public_model_slug
from server.models import Conversation, LLMModel, Message, User, UserPreference, utcnow

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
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


def _prepare_chat_context(db: Session, user: User, req: ChatRequest):
    if not req.messages:
        raise HTTPException(status_code=400, detail="消息列表不能为空")
    # 清洗消息格式，只允许 user/assistant 纯文本
    clean_msgs: list[dict] = []
    for m in req.messages[-40:]:
        role = m.get("role")
        content = m.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            clean_msgs.append({"role": role, "content": content[:20000]})
    if not clean_msgs or clean_msgs[-1]["role"] != "user":
        raise HTTPException(status_code=400, detail="最后一条消息必须是用户输入")
    if not clean_msgs[-1]["content"].strip():
        raise HTTPException(status_code=400, detail="消息内容不能为空")

    ok_bal, bal_micro = precheck_user_balance(db, user.id)
    if not ok_bal:
        raise HTTPException(
            status_code=402,
            detail=f"可用额度不足（当前余额 ¥{micro_to_cny(bal_micro):.4f}），请在账户中兑换卡密或联系管理员充值",
        )

    model_cfg = _resolve_model(db, req.model_slug)
    pref = db.execute(select(UserPreference).where(UserPreference.user_id == user.id)).scalar_one_or_none()
    rs, custom_logic, unique_tags = load_user_preferences_payload(pref)

    # 获取或自动创建云端会话
    conv: Conversation | None = None
    if req.conversation_id:
        conv = db.execute(
            select(Conversation).where(Conversation.id == req.conversation_id, Conversation.user_id == user.id)
        ).scalar_one_or_none()
    if not conv:
        title = clean_msgs[-1]["content"].strip().splitlines()[0][:28] or "新对话"
        conv = Conversation(
            user_id=user.id,
            title=title,
            mode=req.mode if req.mode in ("single", "multi", "auto") else "single",
            model_slug=model_cfg.slug,
        )
        db.add(conv)
        db.flush()
    else:
        if conv.title in ("新对话", ""):
            conv.title = clean_msgs[-1]["content"].strip().splitlines()[0][:28] or "新对话"
        conv.mode = req.mode if req.mode in ("single", "multi", "auto") else conv.mode
        conv.model_slug = model_cfg.slug
        conv.updated_at = utcnow()

    # 先落库用户提问
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=clean_msgs[-1]["content"],
        model_slug=model_cfg.slug,
    )
    db.add(user_msg)
    db.commit()
    return clean_msgs, model_cfg, conv.id, rs, custom_logic, unique_tags


def _persist_assistant_and_settle(
    *,
    user_id: int,
    conv_id: str,
    model_id: int,
    mode: str,
    res: dict,
    usage_summary: dict,
    elapsed: float,
    error_msg: str = "",
) -> dict:
    with SessionLocal() as sdb:
        model_cfg = sdb.get(LLMModel, model_id)
        status_str = "error" if error_msg else ("cancelled" if res.get("cancelled") else "ok")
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
        )
        if not error_msg and not res.get("cancelled"):
            msg = Message(
                conversation_id=conv_id,
                role="assistant",
                content=res.get("reply") or "",
                tool_trace_json=json.dumps(res.get("tool_trace") or [], ensure_ascii=False),
                tool_skills_json=json.dumps(res.get("tool_skills") or [], ensure_ascii=False),
                passive_path_json=json.dumps(res["passive_path"], ensure_ascii=False) if res.get("passive_path") else None,
                route_info_json=json.dumps(res["route_info"], ensure_ascii=False) if res.get("route_info") else None,
                expert_trace_json=json.dumps(res.get("expert_trace") or [], ensure_ascii=False),
                model_slug=model_cfg.slug,
                prompt_tokens=int(usage_summary.get("prompt_tokens") or 0),
                cached_tokens=int(usage_summary.get("cached_tokens") or 0),
                completion_tokens=int(usage_summary.get("completion_tokens") or 0),
                cost_micro_cny=cost_micro,
                elapsed_sec=elapsed,
            )
            sdb.add(msg)
            conv = sdb.get(Conversation, conv_id)
            if conv:
                conv.updated_at = utcnow()
        sdb.commit()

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
        }


def _sse_pack(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/api/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not concurrency_guard.acquire(user.id):
        raise HTTPException(status_code=429, detail="你已有一条进行中的 AI 对话，请等待完成或先点击停止")

    try:
        clean_msgs, model_cfg, conv_id, rs, custom_logic, unique_tags = _prepare_chat_context(db, user, req)
    except Exception:
        concurrency_guard.release(user.id)
        raise

    req_id = (req.request_id or "").strip() or uuid.uuid4().hex
    mode = req.mode if req.mode in ("single", "multi", "auto") else "single"
    model_id = model_cfg.id
    base_url = model_cfg.base_url
    api_key = model_cfg.api_key
    model_name = model_cfg.model_name
    fast_model_name = model_cfg.fast_model_name
    user_id = user.id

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
            _push("progress", {"text": "已连接服务端，开始调用 PoE2 离线知识库…"})
            res, usage_summary, elapsed = execute_agent_chat(
                user_id=user_id,
                request_id=req_id,
                user_messages=clean_msgs,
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
            billing_info = _persist_assistant_and_settle(
                user_id=user_id,
                conv_id=conv_id,
                model_id=model_id,
                mode=mode,
                res=res,
                usage_summary=usage_summary,
                elapsed=elapsed,
            )
            res["billing"] = billing_info
            res["conversation_id"] = conv_id
            _push("done", res)
        except Exception as e:
            # 异常发生前可能已产生了部分工具步数的 Token 消耗，仍记录状态
            try:
                _persist_assistant_and_settle(
                    user_id=user_id,
                    conv_id=conv_id,
                    model_id=model_id,
                    mode=mode,
                    res={},
                    usage_summary={"calls_count": 0, "prompt_tokens": 0, "cached_tokens": 0, "completion_tokens": 0},
                    elapsed=0.0,
                    error_msg=str(e),
                )
            except Exception:
                pass
            _push("error", {"error": str(e), "conversation_id": conv_id})
        finally:
            concurrency_guard.release(user_id)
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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """非流式同步对话接口（便于自动化测试与简单客户端调用）。"""
    if not concurrency_guard.acquire(user.id):
        raise HTTPException(status_code=429, detail="你已有一条进行中的 AI 对话，请等待完成或先点击停止")
    try:
        clean_msgs, model_cfg, conv_id, rs, custom_logic, unique_tags = _prepare_chat_context(db, user, req)
        req_id = (req.request_id or "").strip() or uuid.uuid4().hex
        mode = req.mode if req.mode in ("single", "multi", "auto") else "single"
        res, usage_summary, elapsed = execute_agent_chat(
            user_id=user.id,
            request_id=req_id,
            user_messages=clean_msgs,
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
        billing_info = _persist_assistant_and_settle(
            user_id=user.id,
            conv_id=conv_id,
            model_id=model_cfg.id,
            mode=mode,
            res=res,
            usage_summary=usage_summary,
            elapsed=elapsed,
        )
        res["billing"] = billing_info
        res["conversation_id"] = conv_id
        return res
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        concurrency_guard.release(user.id)


@router.post("/api/chat_cancel")
def chat_cancel(req: CancelRequest, user: User = Depends(get_current_user)):
    mark_request_cancelled(user.id, (req.request_id or "").strip())
    return {"ok": True}
