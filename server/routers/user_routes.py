"""个人云端空间：对话历史、偏好设置、自定义逻辑、个人暗金标签、账单与卡密兑换。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from agent_demo import CUSTOM_LOGIC_PATH, DEFAULT_RUNTIME_SETTINGS, sanitize_runtime_settings
from server.auth import get_current_user, get_optional_user
from server.billing import micro_to_cny, redeem_code_for_user
from server.chat_service import get_user_clamp_ranges, load_user_preferences_payload
from server.database import get_db
from server.model_display import (
    mask_public_model_label,
    mask_public_model_note,
    mask_public_model_slug,
)
from server.models import Conversation, Message, UsageLog, User, UserPreference, WalletLedger, utcnow

router = APIRouter(tags=["user"])


def _get_or_create_pref(db: Session, user_id: int) -> UserPreference:
    pref = db.execute(select(UserPreference).where(UserPreference.user_id == user_id)).scalar_one_or_none()
    if not pref:
        pref = UserPreference(user_id=user_id)
        db.add(pref)
        db.flush()
    return pref


def _default_custom_logic_text() -> str:
    return CUSTOM_LOGIC_PATH.read_text(encoding="utf-8") if CUSTOM_LOGIC_PATH.exists() else ""


# ---------------------------------------------------------------------------
# 个人 Harness 参数（隔离，不写服务器全局文件）
# ---------------------------------------------------------------------------
@router.get("/api/settings")
def get_settings(
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    ranges = get_user_clamp_ranges()
    if not user:
        return {"settings": dict(DEFAULT_RUNTIME_SETTINGS), "defaults": DEFAULT_RUNTIME_SETTINGS, "ranges": ranges}
    pref = db.execute(select(UserPreference).where(UserPreference.user_id == user.id)).scalar_one_or_none()
    rs, _, _ = load_user_preferences_payload(pref)
    return {"settings": rs, "defaults": DEFAULT_RUNTIME_SETTINGS, "ranges": ranges}


@router.post("/api/settings")
def update_settings(
    body: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = _get_or_create_pref(db, user.id)
    ranges = get_user_clamp_ranges()
    if body.get("reset"):
        cleaned = dict(DEFAULT_RUNTIME_SETTINGS)
    else:
        cur_rs, _, _ = load_user_preferences_payload(pref)
        updates = body.get("settings") if isinstance(body.get("settings"), dict) else body
        cleaned = sanitize_runtime_settings(updates, base=cur_rs, clamp_ranges=ranges)
    pref.runtime_settings_json = json.dumps(cleaned, ensure_ascii=False)
    db.commit()
    return {"ok": True, "settings": cleaned}


# ---------------------------------------------------------------------------
# 个人自定义底层逻辑（隔离，不污染其他用户的 System Prompt）
# ---------------------------------------------------------------------------
@router.get("/api/custom_logic")
def get_user_custom_logic(
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    if not user:
        return {"content": _default_custom_logic_text(), "scope": "default", "readonly": True}
    pref = db.execute(select(UserPreference).where(UserPreference.user_id == user.id)).scalar_one_or_none()
    if pref and pref.custom_logic is not None:
        return {"content": pref.custom_logic, "scope": "user", "readonly": False}
    return {"content": _default_custom_logic_text(), "scope": "default", "readonly": False}


@router.post("/api/custom_logic")
def save_user_custom_logic(
    body: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = body.get("content")
    if not isinstance(content, str):
        raise HTTPException(status_code=400, detail="content 必须是字符串")
    if len(content) > 20000:
        raise HTTPException(status_code=400, detail="自定义逻辑长度不能超过 20,000 字")
    pref = _get_or_create_pref(db, user.id)
    if body.get("reset"):
        pref.custom_logic = None
    else:
        pref.custom_logic = content
    db.commit()
    return {"ok": True, "length": len(content)}


# ---------------------------------------------------------------------------
# 个人暗金自定义标签（隔离）
# ---------------------------------------------------------------------------
@router.post("/api/unique_tags")
def save_user_unique_tags(
    body: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    slug = (body.get("slug") or "").strip()
    tags = body.get("tags")
    if not slug or not isinstance(tags, list):
        raise HTTPException(status_code=400, detail="需要提供 slug 和 tags 列表")
    cleaned = []
    for t in tags[:20]:
        s = str(t).strip()[:32]
        if s and s not in cleaned:
            cleaned.append(s)

    pref = _get_or_create_pref(db, user.id)
    try:
        tag_map = json.loads(pref.unique_tags_json or "{}")
        if not isinstance(tag_map, dict):
            tag_map = {}
    except Exception:
        tag_map = {}

    if cleaned:
        tag_map[slug] = cleaned
    else:
        tag_map.pop(slug, None)

    pref.unique_tags_json = json.dumps(tag_map, ensure_ascii=False)
    db.commit()
    all_tags = sorted({t for ts in tag_map.values() if isinstance(ts, list) for t in ts})
    return {"slug": slug, "tags": cleaned, "all_tags": all_tags}


# ---------------------------------------------------------------------------
# 云端对话会话 CRUD
# ---------------------------------------------------------------------------
class CreateConvReq(BaseModel):
    title: str = Field(default="新对话", max_length=160)
    mode: str = Field(default="single", max_length=16)
    model_slug: str = Field(default="", max_length=64)


class UpdateConvReq(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    mode: str | None = Field(default=None, max_length=16)
    model_slug: str | None = Field(default=None, max_length=64)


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


@router.get("/api/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = db.execute(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(desc(Conversation.updated_at))
        .limit(100)
    ).scalars().all()
    return {
        "conversations": [
            {
                "id": c.id,
                "title": c.title,
                "mode": c.mode,
                "model_slug": c.model_slug,
                "created_at": c.created_at.isoformat() if c.created_at else "",
                "updated_at": c.updated_at.isoformat() if c.updated_at else "",
            }
            for c in convs
        ]
    }


@router.post("/api/conversations")
def create_conversation(
    req: CreateConvReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = Conversation(
        user_id=user.id,
        title=(req.title or "新对话").strip()[:160] or "新对话",
        mode=req.mode if req.mode in ("single", "multi", "auto") else "single",
        model_slug=(req.model_slug or "")[:64],
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "model_slug": conv.model_slug,
        "messages": [],
    }


@router.get("/api/conversations/{conv_id}")
def get_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "model_slug": conv.model_slug,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else "",
        "messages": [_serialize_message(m) for m in conv.messages],
    }


@router.patch("/api/conversations/{conv_id}")
def update_conversation(
    conv_id: str,
    req: UpdateConvReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    if req.title is not None and req.title.strip():
        conv.title = req.title.strip()[:160]
    if req.mode is not None and req.mode in ("single", "multi", "auto"):
        conv.mode = req.mode
    if req.model_slug is not None:
        conv.model_slug = req.model_slug[:64]
    conv.updated_at = utcnow()
    db.commit()
    return {"ok": True, "id": conv.id, "title": conv.title}


@router.delete("/api/conversations/{conv_id}")
def delete_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    db.delete(conv)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# 钱包余额、账单流水与卡密兑换
# ---------------------------------------------------------------------------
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
