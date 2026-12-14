from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from engine.agent import CUSTOM_LOGIC_PATH, DEFAULT_RUNTIME_SETTINGS, sanitize_runtime_settings
from server.ai_budget import get_user_daily_quota
from server.auth import get_client_ip, get_current_user, get_optional_user
from server.billing import micro_to_cny, redeem_code_for_user
from server.chat_service import get_user_clamp_ranges
from server.database import get_db
from server.model_display import (
    mask_public_model_label,
    mask_public_model_note,
    mask_public_model_slug,
)
from server.models import AiFeedback, Conversation, Message, UsageLog, User, UserPreference, WalletLedger

router = APIRouter(tags=["user"])


@router.get("/api/settings")
def get_settings():
    return {"settings": DEFAULT_RUNTIME_SETTINGS, "defaults": DEFAULT_RUNTIME_SETTINGS, "ranges": get_user_clamp_ranges()}


@router.post("/api/settings/validate")
def validate_settings(body: dict, user: User = Depends(get_current_user)):
    cleaned = sanitize_runtime_settings(body.get("settings", {}), base=DEFAULT_RUNTIME_SETTINGS,
                                        clamp_ranges=get_user_clamp_ranges())
    return {"ok": True, "settings": cleaned}


@router.get("/api/custom_logic")
def default_logic():
    return {"content": CUSTOM_LOGIC_PATH.read_text(encoding="utf-8") if CUSTOM_LOGIC_PATH.exists() else ""}


def _serialize_message(m: Message) -> dict:
    def _loads(raw: str | None, fallback):
        if not raw:
            return fallback
        try:
            return json.loads(raw)
        except Exception:
            return fallback

    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "tool_trace": _loads(m.tool_trace_json, []),
        "tool_skills": _loads(m.tool_skills_json, []),
        "passive_path": _loads(m.passive_path_json, None),
        "route_info": _loads(m.route_info_json, None),
        "expert_trace": _loads(m.expert_trace_json, []),
        "model_slug": m.model_slug,
        "prompt_tokens": m.prompt_tokens,
        "cached_tokens": m.cached_tokens,
        "completion_tokens": m.completion_tokens,
        "cost_micro_cny": m.cost_micro_cny,
        "cost_cny": micro_to_cny(m.cost_micro_cny),
        "elapsed_sec": m.elapsed_sec,
        "created_at": m.created_at.isoformat() if m.created_at else "",
    }


def _legacy(db, uid):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == uid)
                      .order_by(desc(Conversation.updated_at), Conversation.id)).all()
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == uid))
    prefs = {}
    if pref:
        prefs = dict(settings=json.loads(pref.runtime_settings_json or '{}'), custom_logic=pref.custom_logic,
                     unique_tags=json.loads(pref.unique_tags_json or '{}'))
    data = dict(user_id=uid, preferences=prefs, conversations=[
        dict(id=c.id, title=c.title, mode=c.mode, model_slug=c.model_slug, updated_at=c.updated_at.isoformat(),
             messages=[_serialize_message(m) for m in c.messages]) for c in rows])
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() if rows or pref else ''
    return data, digest, rows, pref


@router.get('/api/user/legacy')
def export_legacy(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.headers['Cache-Control'] = 'private, no-store'
    data, digest, _, _ = _legacy(db, user.id)
    return dict(**data, digest=digest)


class Receipt(BaseModel):
    digest: str = Field(min_length=64, max_length=64)


@router.post('/api/user/legacy/ack')
def finish_legacy(receipt: Receipt, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # 旧表已停止写入。仅删除此用户、此版本的已迁移记录。
    _, digest, rows, pref = _legacy(db, user.id)
    if digest and receipt.digest != digest:
        raise HTTPException(409, '旧记录已变化，请重新载入')
    for row in rows:
        db.delete(row)
    if pref:
        db.delete(pref)
    db.commit()
    return {'ok': True}


class RedeemReq(BaseModel):
    code: str = Field(..., min_length=3, max_length=64)


@router.get("/api/user/wallet")
def get_wallet(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ledgers = db.execute(
        select(WalletLedger)
        .where(WalletLedger.user_id == user.id)
        .order_by(desc(WalletLedger.id))
        .limit(50)
    ).scalars().all()
    usages = db.execute(
        select(UsageLog)
        .where(UsageLog.user_id == user.id)
        .order_by(desc(UsageLog.id))
        .limit(50)
    ).scalars().all()
    # 失败、限额截断时，上游成本和用户实付并不相等。独立查询以免被最近 50 条其他流水挤掉。
    charges = dict(db.execute(
        select(WalletLedger.ref_id, -WalletLedger.delta_micro_cny).where(
            WalletLedger.user_id == user.id, WalletLedger.entry_type == "chat_cost",
            WalletLedger.ref_id.in_([str(u.id) for u in usages]),
        )
    ).all())
    return {
        "quota": get_user_daily_quota(db, user.id),
        "balance_micro_cny": user.balance_micro_cny,
        "balance_cny": micro_to_cny(user.balance_micro_cny),
        "total_spent_micro_cny": user.total_spent_micro_cny,
        "total_spent_cny": micro_to_cny(user.total_spent_micro_cny),
        "total_requests": user.total_requests,
        "ledger": [
            {
                "id": l.id,
                "delta_cny": micro_to_cny(l.delta_micro_cny),
                "balance_after_cny": micro_to_cny(l.balance_after_micro_cny),
                "entry_type": l.entry_type,
                "ref_id": l.ref_id,
                "note": mask_public_model_note(l.note),
                "created_at": l.created_at.isoformat() if l.created_at else "",
            }
            for l in ledgers
        ],
        "usage_logs": [
            {
                "id": u.id,
                "model_slug": mask_public_model_slug(u.model_slug),
                "model_display_name": mask_public_model_label(u.model_slug),
                "mode": u.mode,
                "calls_count": u.calls_count,
                "prompt_tokens": u.prompt_tokens,
                "cached_tokens": u.cached_tokens,
                "completion_tokens": u.completion_tokens,
                "cost_cny": micro_to_cny(charges.get(str(u.id), 0)),
                "status": u.status,
                "created_at": u.created_at.isoformat() if u.created_at else "",
            }
            for u in usages
        ],
    }


@router.post("/api/user/redeem")
def redeem_credit_code(
    req: RedeemReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        added_micro, balance_micro = redeem_code_for_user(db, user, req.code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "ok": True,
        "added_cny": micro_to_cny(added_micro),
        "balance_cny": micro_to_cny(balance_micro),
        "balance_micro_cny": balance_micro,
    }


class AiFeedbackReq(BaseModel):
    scene: str = Field(default="chat", max_length=24)  # chat | craft | diagnose
    rating: str = Field(..., max_length=8)  # up | down
    category: str = Field(default="", max_length=32)
    comment: str = Field(default="", max_length=500)
    question: str = Field(default="", max_length=4000)
    answer: str = Field(default="", max_length=8000)
    tool_trace: list[dict] = Field(default_factory=list)
    model_slug: str = Field(default="", max_length=64)


@router.post("/api/ai/feedback")
def submit_ai_feedback(
    req: AiFeedbackReq,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """提交 AI 回复点赞 / 纠错反馈，写入站长错题本持续优化 1.0 知识库。"""
    rating = (req.rating or "").strip().lower()
    if rating not in ("up", "down"):
        raise HTTPException(status_code=400, detail="评分参数必须是 up 或 down")
    scene = req.scene if req.scene in ("chat", "craft", "diagnose") else "chat"
    trace_str = "[]"
    try:
        trace_str = json.dumps(req.tool_trace[:20], ensure_ascii=False)[:8000]
    except Exception:
        trace_str = "[]"
    row = AiFeedback(
        user_id=user.id if user else None,
        username=user.username if user else "游客",
        client_ip=get_client_ip(request),
        scene=scene,
        rating=rating,
        category=(req.category or "").strip()[:32],
        comment=(req.comment or "").strip()[:500],
        question=(req.question or "").strip()[:4000],
        answer=(req.answer or "").strip()[:8000],
        tool_trace_json=trace_str,
        model_slug=(req.model_slug or "").strip()[:64],
        status="resolved" if rating == "up" else "open",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "ok": True,
        "id": row.id,
        "message": "感谢反馈！已记入 1.0 公测错题本，作者会尽快核对修正。" if rating == "down" else "感谢点赞支持！",
    }
