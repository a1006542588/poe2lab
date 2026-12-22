"""站长管理后台 API：全站概览、用户与调额、模型池定价管理、批量卡密/邀请码、消费流水与图鉴重载。"""
from __future__ import annotations

import json
import logging
import urllib.request
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from server.ai_budget import overview
from server.billing import (
    admin_adjust_balance,
    apply_catalog,
    cny_to_micro,
    generate_code_string,
    get_quota_policy,
    micro_to_cny,
    save_quota_policy,
)
from server.atlas import reload_atlas_db
from server.auth import require_admin
from server.database import get_db
from server.mailer import (
    get_email_config,
    is_smtp_configured,
    save_email_config,
    send_admin_reward_email,
    send_verification_code_email,
)
from server.models import (
    AdminRewardLog,
    AiFeedback,
    EmailVerificationCode,
    GuestUsageLog,
    LLMModel,
    RedeemCode,
    UsageLog,
    User,
    UserNotification,
    Wish,
)
from server.routers.wishlist_routes import (
    BADGE_CATALOG,
    BADGE_META,
    badge_icon,
    parse_user_badges,
)

logger = logging.getLogger("poe2lab.admin")

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "*" * len(k)
    return k[:4] + "****" + k[-4:]


@router.get("/overview")
def admin_overview(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    total_users = db.execute(select(func.count(User.id))).scalar_one()
    active_users = db.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one()
    total_balance_micro = db.execute(select(func.coalesce(func.sum(User.balance_micro_cny), 0))).scalar_one()
    total_spent_micro = db.execute(select(func.coalesce(func.sum(UsageLog.cost_micro_cny), 0))).scalar_one()
    total_requests = db.execute(select(func.count(UsageLog.id))).scalar_one()
    today_since = datetime.now(timezone.utc) - timedelta(days=1)
    today_spent_micro = db.execute(
        select(func.coalesce(func.sum(UsageLog.cost_micro_cny), 0)).where(UsageLog.created_at >= today_since)
    ).scalar_one()
    today_requests = db.execute(
        select(func.count(UsageLog.id)).where(UsageLog.created_at >= today_since)
    ).scalar_one()
    open_feedback_count = int(
        db.execute(
            select(func.count(AiFeedback.id)).where(AiFeedback.rating == "down", AiFeedback.status == "open")
        ).scalar_one()
        or 0
    )
    pending_wishes_count = int(
        db.execute(
            select(func.count(Wish.id)).where(Wish.status == "pending", Wish.is_hidden.is_(False))
        ).scalar_one()
        or 0
    )
    return {
        "ai_budget": overview(db),
        "quota_policy": get_quota_policy(db),
        "open_feedback_count": open_feedback_count,
        "pending_wishes_count": pending_wishes_count,
        "total_users": total_users,
        "active_users": active_users,
        "total_balance_cny": micro_to_cny(int(total_balance_micro)),
        "total_spent_cny": micro_to_cny(int(total_spent_micro)),
        "total_requests": total_requests,
        "today_spent_cny": micro_to_cny(int(today_spent_micro)),
        "today_requests": today_requests,
    }


# ---------------------------------------------------------------------------
# 用户管理与调额
# ---------------------------------------------------------------------------
class AdjustBalanceReq(BaseModel):
    delta_cny: float
    note: str = Field(default="管理员手动调额", max_length=256)


class UpdateUserReq(BaseModel):
    is_active: bool | None = None
    role: str | None = None


class GrantRewardReq(BaseModel):
    delta_text_quota: int = Field(default=0, ge=-1000, le=5000)
    delta_vision_quota: int = Field(default=0, ge=-1000, le=5000)
    grant_badges: list[str] = Field(default_factory=list)
    revoke_badges: list[str] = Field(default_factory=list)
    equip_badge: str | None = Field(default=None, max_length=32)
    auto_equip: bool = True
    title: str = Field(default="", max_length=120)
    reason: str = Field(default="", max_length=300)
    send_notification: bool = True
    send_email: bool = False


def _send_admin_reward_email_safe(cfg: dict, to_email: str, **kwargs) -> None:
    try:
        send_admin_reward_email(cfg, to_email, **kwargs)
    except Exception as exc:
        logger.warning("Failed to send admin reward email to %s: %s", to_email, exc)


@router.get("/badges")
def admin_list_badges(_admin: User = Depends(require_admin)):
    return {"ok": True, "badges": BADGE_META}


@router.get("/users")
def admin_list_users(q: str = "", _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(User).order_by(desc(User.id)).limit(200)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = select(User).where((User.username.ilike(like)) | (User.email.ilike(like))).order_by(desc(User.id)).limit(200)
    users = db.execute(stmt).scalars().all()
    email_cfg = get_email_config(db)
    return {
        "badge_catalog": BADGE_META,
        "smtp_configured": is_smtp_configured(email_cfg),
        "users": [
            {
                "id": u.id,
                "username": u.username,
                "email": u.email or "",
                "role": u.role,
                "is_active": u.is_active,
                "balance_cny": micro_to_cny(u.balance_micro_cny),
                "total_spent_cny": micro_to_cny(u.total_spent_micro_cny),
                "total_requests": u.total_requests,
                "bonus_text_quota": int(getattr(u, "bonus_text_quota", 0) or 0),
                "bonus_vision_quota": int(getattr(u, "bonus_vision_quota", 0) or 0),
                "badges": parse_user_badges(getattr(u, "badges_json", "[]")),
                "equipped_badge": (getattr(u, "equipped_badge", "") or "").strip(),
                "equipped_badge_label": BADGE_CATALOG.get((getattr(u, "equipped_badge", "") or "").strip(), ""),
                "equipped_badge_icon": badge_icon(getattr(u, "equipped_badge", "")),
                "register_ip": u.register_ip,
                "created_at": u.created_at.isoformat() if u.created_at else "",
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else "",
            }
            for u in users
        ],
    }


@router.post("/users/{user_id}/grant_reward")
def admin_grant_user_reward(
    user_id: int,
    req: GrantRewardReq,
    bg: BackgroundTasks,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.execute(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    grant_codes: list[str] = []
    for raw_c in req.grant_badges or []:
        c = str(raw_c or "").strip()
        if not c:
            continue
        if c not in BADGE_CATALOG:
            raise HTTPException(status_code=400, detail=f"未知荣誉徽章编码：{c}")
        if c not in grant_codes:
            grant_codes.append(c)

    revoke_codes: list[str] = []
    for raw_c in req.revoke_badges or []:
        c = str(raw_c or "").strip()
        if not c:
            continue
        if c not in BADGE_CATALOG:
            raise HTTPException(status_code=400, detail=f"未知荣誉徽章编码：{c}")
        if c not in revoke_codes and c not in grant_codes:
            revoke_codes.append(c)

    equip_req = req.equip_badge.strip() if isinstance(req.equip_badge, str) else None
    if equip_req and equip_req not in BADGE_CATALOG:
        raise HTTPException(status_code=400, detail=f"未知佩戴徽章编码：{equip_req}")

    old_text = max(0, int(getattr(target, "bonus_text_quota", 0) or 0))
    old_vision = max(0, int(getattr(target, "bonus_vision_quota", 0) or 0))
    new_text = max(0, old_text + int(req.delta_text_quota or 0))
    new_vision = max(0, old_vision + int(req.delta_vision_quota or 0))
    actual_dt = new_text - old_text
    actual_dv = new_vision - old_vision

    current_badges = parse_user_badges(getattr(target, "badges_json", "[]"))
    newly_granted: list[str] = []
    for c in grant_codes:
        if c not in current_badges:
            current_badges.append(c)
            newly_granted.append(c)

    actually_revoked: list[str] = []
    if revoke_codes:
        revoke_set = set(revoke_codes)
        kept: list[str] = []
        for c in current_badges:
            if c in revoke_set:
                actually_revoked.append(c)
            else:
                kept.append(c)
        current_badges = kept

    old_equipped = (getattr(target, "equipped_badge", "") or "").strip()
    new_equipped = old_equipped
    if new_equipped and new_equipped not in current_badges:
        new_equipped = ""

    if equip_req is not None:
        if equip_req == "":
            new_equipped = ""
        else:
            if equip_req not in current_badges:
                raise HTTPException(status_code=400, detail=f"无法佩戴未拥有的徽章：{BADGE_CATALOG.get(equip_req, equip_req)}")
            new_equipped = equip_req
    elif req.auto_equip and newly_granted and not new_equipped:
        new_equipped = newly_granted[0]

    has_change = bool(
        actual_dt != 0
        or actual_dv != 0
        or newly_granted
        or actually_revoked
        or new_equipped != old_equipped
    )
    if not has_change:
        raise HTTPException(status_code=400, detail="未检测到任何实际变更（用户可能已拥有所选徽章或额度变动为 0）")

    target.bonus_text_quota = new_text
    target.bonus_vision_quota = new_vision
    target.badges_json = json.dumps(current_badges, ensure_ascii=False)
    target.equipped_badge = new_equipped

    reason_text = (req.reason or "").strip() or "感谢你对流放实验室的共创与支持！"
    has_positive_award = bool(actual_dt > 0 or actual_dv > 0 or newly_granted)

    reward_parts: list[str] = []
    if actual_dt > 0:
        reward_parts.append(f"+{actual_dt} 次 AI 对话")
    if actual_dv > 0:
        reward_parts.append(f"+{actual_dv} 次 AI 视觉识图")
    reward_summary = " · ".join(reward_parts)
    badge_labels = [BADGE_CATALOG.get(c, c) for c in newly_granted]
    primary_badge = newly_granted[0] if newly_granted else ""

    notif_title = (req.title or "").strip()
    if not notif_title:
        if newly_granted and reward_parts:
            notif_title = f"荣获「{badge_labels[0]}」勋章与专属共创奖励"
        elif newly_granted:
            notif_title = f"恭喜解锁荣誉勋章「{' · '.join(badge_labels)}」"
        else:
            notif_title = "收到流放实验室专属 AI 加油包奖励"

    notif_body = reason_text
    notified = False
    if req.send_notification and has_positive_award:
        meta = {
            "reward_text": max(0, actual_dt),
            "reward_vision": max(0, actual_dv),
            "badge_code": primary_badge,
            "badge_label": BADGE_CATALOG.get(primary_badge, ""),
            "badge_icon": badge_icon(primary_badge),
            "badges": [
                {
                    "code": c,
                    "label": BADGE_CATALOG.get(c, c),
                    "icon": badge_icon(c),
                }
                for c in newly_granted
            ],
            "reason": reason_text,
            "operator_name": admin.username,
        }
        db.add(
            UserNotification(
                user_id=target.id,
                kind="admin_reward",
                title=notif_title[:160],
                body=notif_body[:800],
                link="/?wallet=1",
                wish_id=None,
                ref_id="",
                meta_json=json.dumps(meta, ensure_ascii=False),
                is_read=False,
                popup_shown=False,
            )
        )
        notified = True

    email_queued = False
    email_cfg = get_email_config(db) if req.send_email else None
    if req.send_email and has_positive_award and (target.email or "").strip() and is_smtp_configured(email_cfg):
        bg.add_task(
            _send_admin_reward_email_safe,
            email_cfg,
            target.email.strip(),
            username=target.username,
            title=notif_title,
            reason=reason_text,
            reward_summary=reward_summary,
            badge_labels=badge_labels,
        )
        email_queued = True

    log_row = AdminRewardLog(
        recipient_user_id=target.id,
        operator_id=admin.id,
        operator_name=admin.username,
        delta_text_quota=actual_dt,
        delta_vision_quota=actual_dv,
        granted_badges_json=json.dumps(newly_granted, ensure_ascii=False),
        revoked_badges_json=json.dumps(actually_revoked, ensure_ascii=False),
        equipped_badge_after=new_equipped,
        reason=reason_text[:300],
        notified=notified,
        emailed=email_queued,
    )
    db.add(log_row)
    db.commit()
    db.refresh(log_row)

    return {
        "ok": True,
        "log_id": log_row.id,
        "user": {
            "id": target.id,
            "username": target.username,
            "bonus_text_quota": target.bonus_text_quota,
            "bonus_vision_quota": target.bonus_vision_quota,
            "badges": current_badges,
            "equipped_badge": new_equipped,
            "equipped_badge_label": BADGE_CATALOG.get(new_equipped, ""),
            "equipped_badge_icon": badge_icon(new_equipped),
        },
        "applied": {
            "delta_text_quota": actual_dt,
            "delta_vision_quota": actual_dv,
            "newly_granted": newly_granted,
            "actually_revoked": actually_revoked,
            "notified": notified,
            "email_queued": email_queued,
        },
    }


@router.get("/reward_logs")
def admin_list_reward_logs(
    user_id: int | None = None,
    limit: int = 50,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    lim = max(1, min(200, int(limit or 50)))
    stmt = select(AdminRewardLog).order_by(desc(AdminRewardLog.id)).limit(lim)
    if user_id is not None:
        stmt = stmt.where(AdminRewardLog.recipient_user_id == int(user_id))
    rows = db.execute(stmt).scalars().all()
    uids = sorted({r.recipient_user_id for r in rows})
    uname_map: dict[int, str] = {}
    if uids:
        for uid, uname in db.execute(select(User.id, User.username).where(User.id.in_(uids))).all():
            uname_map[int(uid)] = uname

    def _load_codes(raw: str) -> list[dict[str, str]]:
        try:
            arr = json.loads(raw or "[]")
            if not isinstance(arr, list):
                return []
            return [
                {
                    "code": str(c),
                    "label": BADGE_CATALOG.get(str(c), str(c)),
                    "icon": badge_icon(str(c)),
                }
                for c in arr
                if str(c).strip()
            ]
        except Exception:
            return []

    return {
        "ok": True,
        "logs": [
            {
                "id": r.id,
                "recipient_user_id": r.recipient_user_id,
                "recipient_username": uname_map.get(r.recipient_user_id, f"#{r.recipient_user_id}"),
                "operator_name": r.operator_name,
                "delta_text_quota": r.delta_text_quota,
                "delta_vision_quota": r.delta_vision_quota,
                "granted_badges": _load_codes(r.granted_badges_json),
                "revoked_badges": _load_codes(r.revoked_badges_json),
                "equipped_badge_after": r.equipped_badge_after,
                "reason": r.reason,
                "notified": bool(r.notified),
                "emailed": bool(r.emailed),
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ],
    }


@router.post("/users/{user_id}/adjust_balance")
def admin_user_adjust_balance(
    user_id: int,
    req: AdjustBalanceReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    new_bal = admin_adjust_balance(db, user=target, delta_cny=req.delta_cny, note=req.note, operator_id=admin.id)
    return {"ok": True, "balance_cny": micro_to_cny(new_bal)}


@router.patch("/users/{user_id}")
def admin_update_user(
    user_id: int,
    req: UpdateUserReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.id == admin.id and req.is_active is False:
        raise HTTPException(status_code=400, detail="不能停用当前管理员账号")
    previous = (target.is_active, target.role)
    if req.is_active is not None:
        target.is_active = req.is_active
    if req.role in ("user", "admin"):
        if target.id == admin.id and req.role != "admin":
            raise HTTPException(status_code=400, detail="不能降级当前管理员自身权限")
        target.role = req.role
    if previous != (target.is_active, target.role):
        target.auth_version = User.auth_version + 1
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# 模型池与定价管理
# ---------------------------------------------------------------------------
class ModelPayload(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=120)
    provider: str = Field(default="openai-compatible", max_length=64)
    base_url: str = Field(..., min_length=8, max_length=256)
    api_key: str = Field(default="", max_length=256)
    model_name: str = Field(..., min_length=1, max_length=128)
    fast_model_name: str = Field(default="", max_length=128)
    input_price_cny_per_1m: float = Field(default=2.0, ge=0)
    cached_input_price_cny_per_1m: float = Field(default=0.5, ge=0)
    output_price_cny_per_1m: float = Field(default=8.0, ge=0)
    enabled: bool = True
    is_default: bool = False
    sort_order: int = 100
    description: str = Field(default="", max_length=256)


def _serialize_admin_model(m: LLMModel) -> dict:
    return {
        "id": m.id,
        "slug": m.slug,
        "display_name": m.display_name,
        "provider": m.provider,
        "base_url": m.base_url,
        "api_key_masked": _mask_key(m.api_key),
        "has_api_key": bool((m.api_key or "").strip()),
        "model_name": m.model_name,
        "fast_model_name": m.fast_model_name,
        "input_price_cny_per_1m": m.input_price_cny_per_1m,
        "cached_input_price_cny_per_1m": m.cached_input_price_cny_per_1m,
        "output_price_cny_per_1m": m.output_price_cny_per_1m,
        "enabled": m.enabled,
        "is_default": m.is_default,
        "sort_order": m.sort_order,
        "description": m.description,
    }


@router.get("/models")
def admin_list_models(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(LLMModel).order_by(LLMModel.sort_order, LLMModel.id)).scalars().all()
    return {"models": [_serialize_admin_model(m) for m in rows]}


@router.post("/models")
def admin_create_model(req: ModelPayload, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    slug = req.slug.strip().lower()
    if db.execute(select(LLMModel.id).where(LLMModel.slug == slug)).first():
        raise HTTPException(status_code=409, detail="该模型 slug 已存在")
    if req.is_default:
        for old in db.execute(select(LLMModel).where(LLMModel.is_default.is_(True))).scalars():
            old.is_default = False
    m = LLMModel(
        slug=slug,
        display_name=req.display_name.strip(),
        provider=req.provider.strip(),
        base_url=req.base_url.strip(),
        api_key=req.api_key.strip(),
        model_name=req.model_name.strip(),
        fast_model_name=req.fast_model_name.strip(),
        input_price_cny_per_1m=req.input_price_cny_per_1m,
        cached_input_price_cny_per_1m=req.cached_input_price_cny_per_1m,
        output_price_cny_per_1m=req.output_price_cny_per_1m,
        enabled=req.enabled,
        is_default=req.is_default,
        sort_order=req.sort_order,
        description=req.description.strip(),
    )
    apply_catalog(m)
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"ok": True, "model": _serialize_admin_model(m)}


@router.put("/models/{model_id}")
def admin_update_model(
    model_id: int,
    req: ModelPayload,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    m = db.get(LLMModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="模型不存在")
    if req.is_default:
        for old in db.execute(select(LLMModel).where(LLMModel.is_default.is_(True), LLMModel.id != model_id)).scalars():
            old.is_default = False
    m.slug = req.slug.strip().lower()
    m.display_name = req.display_name.strip()
    m.provider = req.provider.strip()
    m.base_url = req.base_url.strip()
    # api_key 留空表示保留原密钥，避免编辑价格时误清
    if req.api_key.strip():
        m.api_key = req.api_key.strip()
    m.model_name = req.model_name.strip()
    m.fast_model_name = req.fast_model_name.strip()
    m.input_price_cny_per_1m = req.input_price_cny_per_1m
    m.cached_input_price_cny_per_1m = req.cached_input_price_cny_per_1m
    m.output_price_cny_per_1m = req.output_price_cny_per_1m
    m.enabled = req.enabled
    m.is_default = req.is_default
    m.sort_order = req.sort_order
    m.description = req.description.strip()
    apply_catalog(m)
    db.commit()
    db.refresh(m)
    return {"ok": True, "model": _serialize_admin_model(m)}


@router.delete("/models/{model_id}")
def admin_delete_model(model_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(LLMModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="模型不存在")
    db.delete(m)
    db.commit()
    return {"ok": True}


@router.post("/models/{model_id}/test")
def admin_test_model(model_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(LLMModel, model_id)
    if not m:
        raise HTTPException(status_code=404, detail="模型不存在")
    if not (m.api_key or "").strip():
        raise HTTPException(status_code=400, detail="请先保存接口密钥再测试连接")
    try:
        req = urllib.request.Request(
            m.base_url.rstrip("/") + "/models",
            headers={"Authorization": f"Bearer {m.api_key}", "Accept": "application/json", "User-Agent": "PoE2Lab/5.4"},
            method="GET",
        )
        from engine.agent import _open_with_tls_retry
        with _open_with_tls_retry(req, timeout=15, retries=2) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        ids = sorted({x["id"] for x in (raw.get("data") or []) if isinstance(x, dict) and x.get("id")})
        return {"ok": True, "models_count": len(ids), "sample": ids[:20]}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"上游连接失败: {e}")


# ---------------------------------------------------------------------------
# 批量生成与管理卡密 / 邀请码
# ---------------------------------------------------------------------------
class BatchCodeReq(BaseModel):
    count: int = Field(default=5, ge=1, le=100)
    code_type: str = Field(default="credit")  # credit | invite | both
    amount_cny: float = Field(default=10.0, ge=0, le=10000)
    max_uses: int = Field(default=1, ge=1, le=10000)
    valid_days: int = Field(default=90, ge=0, le=3650)
    prefix: str = Field(default="P2L", max_length=6)
    note: str = Field(default="", max_length=256)


class UpdateCodeReq(BaseModel):
    is_active: bool


@router.get("/codes")
def admin_list_codes(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(RedeemCode).order_by(desc(RedeemCode.id)).limit(200)).scalars().all()
    return {
        "codes": [
            {
                "id": c.id,
                "code": c.code,
                "code_type": c.code_type,
                "amount_cny": micro_to_cny(c.amount_micro_cny),
                "max_uses": c.max_uses,
                "used_count": c.used_count,
                "is_active": c.is_active,
                "note": c.note,
                "expires_at": c.expires_at.isoformat() if c.expires_at else "",
                "created_at": c.created_at.isoformat() if c.created_at else "",
            }
            for c in rows
        ]
    }


@router.post("/codes/batch")
def admin_batch_codes(
    req: BatchCodeReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if req.code_type not in ("credit", "invite", "both"):
        raise HTTPException(status_code=400, detail="code_type 必须是 credit / invite / both")
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=req.valid_days)
        if req.valid_days > 0
        else None
    )
    amount_micro = cny_to_micro(req.amount_cny) if req.code_type in ("credit", "both") else 0
    created: list[str] = []
    for _ in range(req.count):
        code_str = generate_code_string(req.prefix)
        while db.execute(select(RedeemCode.id).where(RedeemCode.code == code_str)).first():
            code_str = generate_code_string(req.prefix)
        db.add(
            RedeemCode(
                code=code_str,
                code_type=req.code_type,
                amount_micro_cny=amount_micro,
                max_uses=req.max_uses,
                expires_at=expires_at,
                is_active=True,
                note=req.note.strip(),
                created_by=admin.id,
            )
        )
        created.append(code_str)
    db.commit()
    return {"ok": True, "codes": created}


@router.patch("/codes/{code_id}")
def admin_update_code(
    code_id: int,
    req: UpdateCodeReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rc = db.get(RedeemCode, code_id)
    if not rc:
        raise HTTPException(status_code=404, detail="兑换码不存在")
    rc.is_active = req.is_active
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# 全站调用流水 & 热重载离线知识库
# ---------------------------------------------------------------------------
def _fmt_cst(dt: datetime | None) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


@router.get("/usage_logs")
def admin_usage_logs(
    only_errors: bool = False,
    source: str = "all",
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    merged: list[dict] = []
    if source in ("all", "user"):
        q = (
            select(UsageLog, User.username)
            .join(User, User.id == UsageLog.user_id)
            .order_by(desc(UsageLog.id))
        )
        if only_errors:
            q = q.where(UsageLog.status != "ok")
        for u, uname in db.execute(q.limit(200)).all():
            merged.append(
                {
                    "id": u.id,
                    "source": "user",
                    "user_id": u.user_id,
                    "username": uname,
                    "model_slug": u.model_slug,
                    "mode": u.mode,
                    "calls_count": u.calls_count,
                    "prompt_tokens": u.prompt_tokens,
                    "cached_tokens": u.cached_tokens,
                    "completion_tokens": u.completion_tokens,
                    "cost_cny": micro_to_cny(u.cost_micro_cny),
                    "status": u.status,
                    "error_msg": u.error_msg or "",
                    "created_at": _fmt_cst(u.created_at),
                }
            )
    if source in ("all", "guest"):
        gq = select(GuestUsageLog).order_by(desc(GuestUsageLog.id))
        if only_errors:
            gq = gq.where(GuestUsageLog.status != "ok")
        for g in db.execute(gq.limit(200)).scalars().all():
            merged.append(
                {
                    "id": g.id,
                    "source": "guest",
                    "user_id": None,
                    "username": f"游客 ({g.guest_key})",
                    "model_slug": g.model_slug,
                    "mode": g.mode,
                    "calls_count": g.calls_count,
                    "prompt_tokens": g.prompt_tokens,
                    "cached_tokens": g.cached_tokens,
                    "completion_tokens": g.completion_tokens,
                    "cost_cny": micro_to_cny(g.cost_micro_cny),
                    "status": g.status,
                    "error_msg": getattr(g, "error_msg", "") or "",
                    "created_at": _fmt_cst(g.created_at),
                }
            )
    merged.sort(key=lambda x: x["created_at"], reverse=True)
    return {"logs": merged[:250]}


@router.post("/reload_atlas")
def admin_reload_atlas(_admin: User = Depends(require_admin)):
    atlas = reload_atlas_db()
    return {
        "ok": True,
        "mods": len(atlas.mods),
        "uniques": len(atlas.uniques),
        "skills": len(atlas.skills),
        "passives": len(atlas.passive_valid_list),
    }


# ---------------------------------------------------------------------------
# SMTP 邮件发信与注册邮箱验证管理
# ---------------------------------------------------------------------------
class EmailSettingsReq(BaseModel):
    require_email_verification: bool = False
    smtp_host: str = Field(default="smtpout.secureserver.net", min_length=2, max_length=160)
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_use_ssl: bool = True
    smtp_user: str = Field(default="", max_length=160)
    smtp_password: str = Field(default="", max_length=256)
    smtp_from_email: str = Field(default="", max_length=160)
    smtp_from_name: str = Field(default="PoE2 Lab", max_length=80)


class TestEmailReq(BaseModel):
    to_email: str = Field(..., min_length=5, max_length=160)
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_use_ssl: bool | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_from_name: str | None = None


def _serialize_email_cfg(cfg: dict, sent_24h: int = 0) -> dict:
    return {
        "require_email_verification": bool(cfg["require_email_verification"]),
        "smtp_host": cfg["smtp_host"],
        "smtp_port": cfg["smtp_port"],
        "smtp_use_ssl": bool(cfg["smtp_use_ssl"]),
        "smtp_user": cfg["smtp_user"],
        "smtp_password_configured": bool((cfg.get("smtp_password") or "").strip()),
        "smtp_from_email": cfg["smtp_from_email"],
        "smtp_from_name": cfg["smtp_from_name"],
        "sent_24h": sent_24h,
    }


@router.get("/email-settings")
def admin_get_email_settings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cfg = get_email_config(db)
    since_24h = datetime.now(timezone.utc) - timedelta(days=1)
    sent_24h = db.execute(
        select(func.count(EmailVerificationCode.id)).where(EmailVerificationCode.created_at >= since_24h)
    ).scalar_one()
    return _serialize_email_cfg(cfg, int(sent_24h or 0))


@router.put("/email-settings")
def admin_update_email_settings(
    req: EmailSettingsReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cur = get_email_config(db)
    eff_pwd = req.smtp_password if req.smtp_password else (cur.get("smtp_password") or "")
    eff_user = req.smtp_user.strip()
    if req.require_email_verification and (not req.smtp_host.strip() or not eff_user or not eff_pwd):
        raise HTTPException(
            status_code=400,
            detail="开启「注册强制邮箱验证」前，请先填好企业邮箱发信服务器、发件邮箱与邮箱密码",
        )
    saved = save_email_config(db, req.model_dump())
    return {"ok": True, "settings": _serialize_email_cfg(saved)}


@router.post("/email-settings/test")
def admin_test_email_settings(
    req: TestEmailReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cfg = dict(get_email_config(db))
    for k in ("smtp_host", "smtp_port", "smtp_use_ssl", "smtp_user", "smtp_from_email", "smtp_from_name"):
        v = getattr(req, k, None)
        if v is not None and (not isinstance(v, str) or v.strip() != ""):
            cfg[k] = v.strip() if isinstance(v, str) else v
    if req.smtp_password:
        cfg["smtp_password"] = req.smtp_password
    if not (cfg.get("smtp_from_email") or "").strip():
        cfg["smtp_from_email"] = cfg.get("smtp_user", "")

    to_addr = req.to_email.strip()
    if "@" not in to_addr or "." not in to_addr.split("@")[-1]:
        raise HTTPException(status_code=400, detail="测试收件邮箱格式不正确")
    try:
        send_verification_code_email(cfg, to_addr, code="886420", is_test=True)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"ok": True, "message": f"测试邮件已成功发送至 {to_addr}（验证码样例 886420），请检查收件箱或垃圾箱"}


# ---------------------------------------------------------------------------
# 公测免费按次配额配置（实时生效）
# ---------------------------------------------------------------------------
class QuotaSettingsReq(BaseModel):
    free_beta_mode: bool = True
    daily_free_ai_calls: int = Field(default=20, ge=1, le=500)
    guest_daily_free_ai_calls: int = Field(default=3, ge=0, le=50)


@router.get("/quota-settings")
def admin_get_quota_settings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_quota_policy(db)


@router.put("/quota-settings")
def admin_update_quota_settings(
    req: QuotaSettingsReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    saved = save_quota_policy(
        db,
        free_beta_mode=req.free_beta_mode,
        daily_free_ai_calls=req.daily_free_ai_calls,
        guest_daily_free_ai_calls=req.guest_daily_free_ai_calls,
    )
    return {"ok": True, "settings": saved}


# ---------------------------------------------------------------------------
# AI 错题本与公测用户反馈
# ---------------------------------------------------------------------------
class UpdateFeedbackReq(BaseModel):
    status: str = Field(..., max_length=16)  # open | resolved | ignored
    admin_note: str = Field(default="", max_length=500)


@router.get("/feedback")
def admin_list_feedback(
    rating: str = "all",
    status_filter: str = "all",
    limit: int = 100,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(AiFeedback).order_by(desc(AiFeedback.id)).limit(max(1, min(300, limit)))
    if rating in ("up", "down"):
        stmt = stmt.where(AiFeedback.rating == rating)
    if status_filter in ("open", "resolved", "ignored"):
        stmt = stmt.where(AiFeedback.status == status_filter)
    rows = db.execute(stmt).scalars().all()
    up_cnt = int(db.execute(select(func.count(AiFeedback.id)).where(AiFeedback.rating == "up")).scalar_one() or 0)
    down_cnt = int(db.execute(select(func.count(AiFeedback.id)).where(AiFeedback.rating == "down")).scalar_one() or 0)
    open_down_cnt = int(
        db.execute(
            select(func.count(AiFeedback.id)).where(AiFeedback.rating == "down", AiFeedback.status == "open")
        ).scalar_one()
        or 0
    )
    return {
        "summary": {
            "total": up_cnt + down_cnt,
            "up_count": up_cnt,
            "down_count": down_cnt,
            "open_down_count": open_down_cnt,
        },
        "items": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "username": r.username,
                "client_ip": r.client_ip,
                "scene": r.scene,
                "rating": r.rating,
                "category": r.category,
                "comment": r.comment,
                "question": r.question,
                "answer": r.answer,
                "tool_trace": r.tool_trace_json,
                "model_slug": r.model_slug,
                "status": r.status,
                "admin_note": r.admin_note,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
            for r in rows
        ],
    }


@router.patch("/feedback/{feedback_id}")
def admin_update_feedback(
    feedback_id: int,
    req: UpdateFeedbackReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(AiFeedback, feedback_id)
    if not row:
        raise HTTPException(status_code=404, detail="反馈记录不存在")
    st = (req.status or "").strip().lower()
    if st not in ("open", "resolved", "ignored"):
        raise HTTPException(status_code=400, detail="状态必须是 open / resolved / ignored")
    row.status = st
    row.admin_note = (req.admin_note or "").strip()[:500]
    db.commit()
    return {"ok": True, "id": row.id, "status": row.status, "admin_note": row.admin_note}


# ---------------------------------------------------------------------------
# 国服实盘物价源（服务端托管）密钥管理与一键同步
# ---------------------------------------------------------------------------
class CnMarketConfigReq(BaseModel):
    api_token: str = Field(default="", max_length=256)
    api_base: str = Field(default="", max_length=256)
    clear: bool = False
    sync_now: bool = True


def _build_cn_market_admin_payload(db: Session, *, force_verify: bool = False) -> dict:
    from server.cn_market import (
        check_cn_market_api_token,
        get_cn_market_api_base,
        get_cn_market_api_token,
        mask_cn_market_token,
    )
    from server.poe_ninja import load_cn_market_cache

    tok = get_cn_market_api_token(db)
    base = get_cn_market_api_base(db)
    token_status = check_cn_market_api_token(tok, base_url=base, db=db, force=force_verify) if (tok and base) else {
        "configured": bool(tok),
        "valid": False,
        "username": "",
        "expires_at": "",
        "days_left": None,
        "expiring_soon": False,
        "error": "" if not tok else "未配置国服实盘接口地址",
    }
    snap = load_cn_market_cache()
    try:
        from server.main import CN_MARKET_AUTO_STATE
        auto_state = dict(CN_MARKET_AUTO_STATE)
    except Exception:
        auto_state = {"enabled": bool(tok and base), "interval_sec": 1800, "last_error": "", "provider": ""}
    return {
        "ok": True,
        "configured": bool(tok and base),
        "masked_token": mask_cn_market_token(tok),
        "token_status": token_status,
        "cache": {
            "available": bool(snap.get("available")),
            "provider": str(snap.get("provider") or ""),
            "source": str(snap.get("source") or ""),
            "league": str(snap.get("league") or ""),
            "item_count": int(snap.get("item_count") or 0),
            "updated_at": str(snap.get("updated_at_iso") or ""),
            "rates": snap.get("rates") or {},
        },
        "auto_refresh": {
            "enabled": bool(auto_state.get("enabled") or (tok and base)),
            "provider": str(auto_state.get("provider") or snap.get("provider") or ""),
            "interval_min": max(1, int(round(float(auto_state.get("interval_sec") or 1800) / 60))),
            "last_error": str(auto_state.get("last_error") or ""),
        },
    }


@router.get("/cn_market/config")
def admin_get_cn_market_config(
    verify: bool = False,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return _build_cn_market_admin_payload(db, force_verify=verify)


@router.post("/cn_market/config")
def admin_save_cn_market_config(
    req: CnMarketConfigReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from server.cn_market import (
        CNAuthExpiredError,
        check_cn_market_api_token,
        get_cn_market_api_base,
        refresh_cn_market_from_live_api,
        save_cn_market_api_base,
        save_cn_market_api_token,
    )

    if req.clear:
        save_cn_market_api_token(db, "")
        try:
            from server.main import CN_MARKET_AUTO_STATE
            CN_MARKET_AUTO_STATE["enabled"] = False
            CN_MARKET_AUTO_STATE["provider"] = ""
            CN_MARKET_AUTO_STATE["last_error"] = ""
        except Exception:
            pass
        return _build_cn_market_admin_payload(db, force_verify=False)

    tok = (req.api_token or "").strip()
    if not tok:
        raise HTTPException(status_code=400, detail="请填写有效的国服实盘 API Key")

    eff_base = (req.api_base or "").strip().rstrip("/") or get_cn_market_api_base(db)
    if not eff_base:
        raise HTTPException(status_code=400, detail="请先配置国服实盘行情接口地址")

    status = check_cn_market_api_token(tok, base_url=eff_base, db=db, force=True)
    if not status.get("valid"):
        raise HTTPException(
            status_code=400,
            detail=f"API Key 校验未通过：{status.get('error') or 'Token 无效或已过期'}",
        )

    if req.api_base.strip():
        save_cn_market_api_base(db, eff_base)
    save_cn_market_api_token(db, tok)
    sync_error = ""
    if req.sync_now:
        try:
            refreshed = refresh_cn_market_from_live_api(token=tok, base_url=eff_base, db=db)
            try:
                from server.main import CN_MARKET_AUTO_STATE
                CN_MARKET_AUTO_STATE["enabled"] = True
                CN_MARKET_AUTO_STATE["provider"] = "cn_live_api"
                CN_MARKET_AUTO_STATE["last_auto_ok_ts"] = float(refreshed.get("updated_at") or 0)
                CN_MARKET_AUTO_STATE["cookie_expired"] = False
                CN_MARKET_AUTO_STATE["token_expires_at"] = str(status.get("expires_at") or "")
                CN_MARKET_AUTO_STATE["last_error"] = ""
            except Exception:
                pass
        except CNAuthExpiredError as ae:
            raise HTTPException(status_code=400, detail=str(ae))
        except Exception as exc:
            sync_error = str(exc)[:200]

    payload = _build_cn_market_admin_payload(db, force_verify=False)
    if sync_error:
        payload["sync_error"] = sync_error
    return payload


@router.post("/cn_market/refresh")
def admin_refresh_cn_market(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from server.cn_market import CNAuthExpiredError, refresh_cn_market_cache

    try:
        refreshed = refresh_cn_market_cache(db=db)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except CNAuthExpiredError as ae:
        raise HTTPException(status_code=401, detail=str(ae))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"同步国服实盘失败：{exc}")

    try:
        from server.main import CN_MARKET_AUTO_STATE
        CN_MARKET_AUTO_STATE["enabled"] = True
        CN_MARKET_AUTO_STATE["provider"] = str(refreshed.get("provider") or "")
        CN_MARKET_AUTO_STATE["last_auto_ok_ts"] = float(refreshed.get("updated_at") or 0)
        CN_MARKET_AUTO_STATE["cookie_expired"] = False
        CN_MARKET_AUTO_STATE["last_error"] = ""
    except Exception:
        pass

    return {
        **_build_cn_market_admin_payload(db, force_verify=False),
        "refreshed": True,
    }
