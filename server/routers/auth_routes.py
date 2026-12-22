"""账号认证、注册防刷、登录/登出与当前用户信息路由。"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from server.ai_budget import get_guest_daily_quota, get_user_daily_quota
from server.auth import (
    COOKIE_NAME,
    captcha_store,
    create_access_token,
    get_client_ip,
    get_current_user,
    get_optional_user,
    hash_password,
    verify_password,
)
from server.billing import cny_to_micro, get_quota_policy, micro_to_cny
from server.config import settings
from server.database import get_db
from server.mailer import (
    generate_email_code,
    get_email_config,
    hash_email_code,
    send_verification_code_email,
    verify_email_code_hash,
)
from server.models import (
    EmailVerificationCode,
    RedeemClaim,
    RedeemCode,
    User,
    WalletLedger,
    utcnow,
)
from server.routers.wishlist_routes import (
    BADGE_CATALOG,
    BADGE_META,
    badge_icon,
    get_user_notification_summary,
    parse_user_badges,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_\-\u4e00-\u9fa5]{3,24}$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


class SendEmailCodeReq(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    captcha_id: str = ""
    captcha_answer: str = ""


class RegisterReq(BaseModel):
    username: str = Field(..., min_length=3, max_length=24)
    password: str = Field(..., min_length=6, max_length=72)
    email: str | None = Field(default=None, max_length=120)
    email_code: str = Field(default="", max_length=12)
    captcha_id: str = ""
    captcha_answer: str = ""
    invite_code: str = ""


class LoginReq(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=72)


class ChangePasswordReq(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=6, max_length=72)


def serialize_user(user: User) -> dict:
    eq_badge = (getattr(user, "equipped_badge", "") or "").strip()
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email or "",
        "role": user.role,
        "is_active": user.is_active,
        "balance_micro_cny": user.balance_micro_cny,
        "balance_cny": micro_to_cny(user.balance_micro_cny),
        "total_spent_micro_cny": user.total_spent_micro_cny,
        "total_spent_cny": micro_to_cny(user.total_spent_micro_cny),
        "total_requests": user.total_requests,
        "bonus_text_quota": int(getattr(user, "bonus_text_quota", 0) or 0),
        "bonus_vision_quota": int(getattr(user, "bonus_vision_quota", 0) or 0),
        "badges": parse_user_badges(getattr(user, "badges_json", "[]")),
        "equipped_badge": eq_badge,
        "equipped_badge_label": BADGE_CATALOG.get(eq_badge, ""),
        "equipped_badge_icon": badge_icon(eq_badge),
        "email_notify_wish": bool(getattr(user, "email_notify_wish", True)),
        "created_at": user.created_at.isoformat() if user.created_at else "",
    }


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.jwt_expire_hours * 3600,
        path="/",
    )


def _has_active_invite_codes(db: Session) -> bool:
    now = datetime.now(timezone.utc)
    rows = db.execute(
        select(RedeemCode).where(
            RedeemCode.is_active.is_(True),
            RedeemCode.code_type.in_(("invite", "both")),
            RedeemCode.used_count < RedeemCode.max_uses,
        )
    ).scalars().all()
    for rc in rows:
        if rc.expires_at:
            exp = rc.expires_at if rc.expires_at.tzinfo else rc.expires_at.replace(tzinfo=timezone.utc)
            if exp <= now:
                continue
        return True
    return False


@router.get("/captcha")
def get_captcha(db: Session = Depends(get_db)):
    cid, svg = captcha_store.create()
    email_cfg = get_email_config(db)
    return {
        "enabled": settings.enable_captcha,
        "require_invite_code": settings.require_invite_code,
        "has_active_invite_codes": _has_active_invite_codes(db),
        "require_email_verification": bool(email_cfg["require_email_verification"]),
        "email_code_cooldown_seconds": settings.email_code_cooldown_seconds,
        "allow_registration": settings.allow_registration,
        "new_user_quota_cny": settings.new_user_quota_cny,
        "captcha_id": cid,
        "svg": svg,
    }


@router.post("/send-email-code")
def send_email_code(req: SendEmailCodeReq, request: Request, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="当前暂未开放公开注册")

    email = (req.email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="请输入有效的电子邮箱地址")

    email_cfg = get_email_config(db)
    if not email_cfg["require_email_verification"]:
        raise HTTPException(status_code=400, detail="当前站点未开启邮箱验证，可直接注册")

    if db.execute(select(User.id).where(User.email == email)).first():
        raise HTTPException(status_code=409, detail="该邮箱已被注册，请直接登录")

    if settings.enable_captcha:
        if not captcha_store.verify(req.captcha_id, req.captcha_answer):
            raise HTTPException(status_code=400, detail="图形验证码错误或已过期，请刷新后重试")

    now = datetime.now(timezone.utc)
    client_ip = get_client_ip(request)

    # 1) 同邮箱冷却期防轰炸
    latest = db.execute(
        select(EmailVerificationCode)
        .where(EmailVerificationCode.email == email, EmailVerificationCode.purpose == "register")
        .order_by(EmailVerificationCode.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest and latest.created_at:
        created = latest.created_at if latest.created_at.tzinfo else latest.created_at.replace(tzinfo=timezone.utc)
        elapsed = (now - created).total_seconds()
        if elapsed < settings.email_code_cooldown_seconds:
            remain = max(1, int(settings.email_code_cooldown_seconds - elapsed))
            raise HTTPException(status_code=429, detail=f"发送过于频繁，请 {remain} 秒后再试")

    # 2) 同邮箱与同 IP 24 小时发送上限
    since_24h = now - timedelta(days=1)
    addr_cnt = db.execute(
        select(func.count(EmailVerificationCode.id)).where(
            EmailVerificationCode.email == email,
            EmailVerificationCode.created_at >= since_24h,
        )
    ).scalar_one()
    if addr_cnt >= settings.email_code_addr_daily_limit:
        raise HTTPException(status_code=429, detail="该邮箱今日发送验证码次数已达上限，请明日再试")

    ip_cnt = db.execute(
        select(func.count(EmailVerificationCode.id)).where(
            EmailVerificationCode.request_ip == client_ip,
            EmailVerificationCode.created_at >= since_24h,
        )
    ).scalar_one()
    if ip_cnt >= settings.email_code_ip_daily_limit:
        raise HTTPException(status_code=429, detail="当前 IP 今日发送验证码次数已达上限，请明日再试")

    code = generate_email_code()
    try:
        send_verification_code_email(email_cfg, email, code, expire_minutes=settings.email_code_expire_minutes)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{e}")

    # 使该邮箱此前未使用的旧码立即失效
    db.execute(
        update(EmailVerificationCode)
        .where(
            EmailVerificationCode.email == email,
            EmailVerificationCode.purpose == "register",
            EmailVerificationCode.used.is_(False),
        )
        .values(used=True)
    )
    db.add(
        EmailVerificationCode(
            email=email,
            purpose="register",
            code_hash=hash_email_code(email, code),
            request_ip=client_ip,
            attempts=0,
            used=False,
            expires_at=now + timedelta(minutes=settings.email_code_expire_minutes),
            created_at=now,
        )
    )
    db.commit()
    return {
        "ok": True,
        "cooldown_seconds": settings.email_code_cooldown_seconds,
        "expire_minutes": settings.email_code_expire_minutes,
        "message": f"验证码已发送至 {email}，{settings.email_code_expire_minutes} 分钟内有效",
    }


@router.post("/register")
def register(req: RegisterReq, request: Request, response: Response, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="当前暂未开放公开注册")

    uname = req.username.strip()
    if not _USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="用户名需为 3–24 位中英文、数字、下划线或短横线")

    email_cfg = get_email_config(db)
    require_email = bool(email_cfg["require_email_verification"])

    email = (req.email or "").strip().lower() or None
    if require_email:
        if not email or not _EMAIL_RE.match(email):
            raise HTTPException(status_code=400, detail="请填写有效的电子邮箱地址")
    elif email and not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")

    # 校验防刷门禁：未开启邮箱验证时校验图形码；开启邮箱验证时发送邮件已校验图形码，此处强制校验 6 位邮箱验证码
    email_code_row: EmailVerificationCode | None = None
    if require_email:
        code_str = (req.email_code or "").strip()
        if not re.fullmatch(r"\d{6}", code_str):
            raise HTTPException(status_code=400, detail="请输入 6 位数字邮箱验证码")
        email_code_row = db.execute(
            select(EmailVerificationCode)
            .where(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == "register",
                EmailVerificationCode.used.is_(False),
            )
            .order_by(EmailVerificationCode.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if not email_code_row:
            raise HTTPException(status_code=400, detail="请先点击「发送验证码」获取邮箱验证码")
        exp = (
            email_code_row.expires_at
            if email_code_row.expires_at.tzinfo
            else email_code_row.expires_at.replace(tzinfo=timezone.utc)
        )
        if exp <= now:
            email_code_row.used = True
            db.commit()
            raise HTTPException(status_code=400, detail="邮箱验证码已过期，请重新发送")
        if email_code_row.attempts >= 5:
            email_code_row.used = True
            db.commit()
            raise HTTPException(status_code=400, detail="邮箱验证码错误次数过多，请重新发送")
        if not verify_email_code_hash(email, code_str, email_code_row.code_hash):
            email_code_row.attempts += 1
            remain = max(0, 5 - email_code_row.attempts)
            if remain == 0:
                email_code_row.used = True
            db.commit()
            if remain == 0:
                raise HTTPException(status_code=400, detail="邮箱验证码错误次数过多，已失效，请重新发送")
            raise HTTPException(status_code=400, detail=f"邮箱验证码错误，还可重试 {remain} 次")
    elif settings.enable_captcha:
        if not captcha_store.verify(req.captcha_id, req.captcha_answer):
            raise HTTPException(status_code=400, detail="图形验证码错误或已过期，请刷新后重试")

    client_ip = get_client_ip(request)
    if settings.ip_register_limit_per_day > 0:
        since = datetime.now(timezone.utc) - timedelta(days=1)
        ip_cnt = db.execute(
            select(func.count(User.id)).where(User.register_ip == client_ip, User.created_at >= since)
        ).scalar_one()
        if ip_cnt >= settings.ip_register_limit_per_day:
            raise HTTPException(status_code=429, detail="当前 IP 今日注册次数已达上限，请明日再试")

    if db.execute(select(User.id).where(User.username == uname)).first():
        raise HTTPException(status_code=409, detail="该用户名已被注册")
    if email and db.execute(select(User.id).where(User.email == email)).first():
        raise HTTPException(status_code=409, detail="该邮箱已被注册")

    invite_rc: RedeemCode | None = None
    invite_str = (req.invite_code or "").strip().upper()
    if settings.require_invite_code and not invite_str:
        raise HTTPException(status_code=400, detail="当前公测阶段需要填写邀请码才能注册")
    if invite_str:
        invite_rc = db.execute(select(RedeemCode).where(RedeemCode.code == invite_str)).scalar_one_or_none()
        if not invite_rc or not invite_rc.is_active or invite_rc.code_type not in ("invite", "both"):
            if not settings.require_invite_code and not _has_active_invite_codes(db):
                # 当前免费公测未开启强制邀请码且无可用邀请码：忽略浏览器自动填充或误填内容，避免拦截正常注册
                invite_rc = None
            else:
                hint = "（当前公测无需邀请码，无码请留空直接注册）" if not settings.require_invite_code else ""
                raise HTTPException(status_code=400, detail=f"邀请码无效或已停用{hint}")
        if invite_rc:
            if invite_rc.expires_at:
                exp = invite_rc.expires_at if invite_rc.expires_at.tzinfo else invite_rc.expires_at.replace(tzinfo=timezone.utc)
                if exp <= datetime.now(timezone.utc):
                    hint = "（当前公测无需邀请码，可留空直接注册）" if not settings.require_invite_code else ""
                    raise HTTPException(status_code=400, detail=f"邀请码已过期{hint}")
            if invite_rc.used_count >= invite_rc.max_uses:
                hint = "（当前公测无需邀请码，可留空直接注册）" if not settings.require_invite_code else ""
                raise HTTPException(status_code=400, detail=f"邀请码已达到使用次数上限{hint}")

    bonus_micro = cny_to_micro(settings.new_user_quota_cny)
    extra_micro = invite_rc.amount_micro_cny if (invite_rc and invite_rc.code_type == "both") else 0
    total_init_micro = bonus_micro + extra_micro

    if invite_rc:
        upd = db.execute(
            update(RedeemCode)
            .where(RedeemCode.id == invite_rc.id, RedeemCode.used_count < RedeemCode.max_uses, RedeemCode.is_active.is_(True))
            .values(used_count=RedeemCode.used_count + 1)
        )
        if upd.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=400, detail="邀请码已被领完，请更换邀请码")

    user = User(
        username=uname,
        email=email,
        password_hash=hash_password(req.password),
        role="user",
        is_active=True,
        balance_micro_cny=total_init_micro,
        register_ip=client_ip,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()

    if bonus_micro > 0:
        db.add(
            WalletLedger(
                user_id=user.id,
                delta_micro_cny=bonus_micro,
                balance_after_micro_cny=bonus_micro,
                entry_type="register_bonus",
                ref_id="welcome",
                note=f"新用户注册赠送 ¥{settings.new_user_quota_cny:.2f} 体验额度",
            )
        )
    if invite_rc:
        db.add(RedeemClaim(code_id=invite_rc.id, user_id=user.id, amount_micro_cny=extra_micro))
        if extra_micro > 0:
            db.add(
                WalletLedger(
                    user_id=user.id,
                    delta_micro_cny=extra_micro,
                    balance_after_micro_cny=total_init_micro,
                    entry_type="redeem_code",
                    ref_id=invite_rc.code,
                    note=f"注册邀请码额外赠额 {invite_rc.code}",
                )
            )
    if email_code_row is not None:
        email_code_row.used = True
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role, user.auth_version)
    _set_auth_cookie(response, token)
    return {"ok": True, "token": token, "user": serialize_user(user)}


@router.post("/login")
def login(req: LoginReq, response: Response, db: Session = Depends(get_db)):
    ident = req.username.strip()
    user = db.execute(
        select(User).where((User.username == ident) | (User.email == ident.lower()))
    ).scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该账号已被停用，请联系管理员")

    user.last_login_at = utcnow()
    db.commit()

    token = create_access_token(user.id, user.role, user.auth_version)
    _set_auth_cookie(response, token)
    return {"ok": True, "token": token, "user": serialize_user(user)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    email_cfg = get_email_config(db)
    policy = get_quota_policy(db)
    quota = get_user_daily_quota(db, user.id) if user else get_guest_daily_quota(db, get_client_ip(request))
    notifications = (
        get_user_notification_summary(db, user.id)
        if user
        else {"unread_count": 0, "celebration": None}
    )
    return {
        "authenticated": user is not None,
        "user": serialize_user(user) if user else None,
        "quota": quota,
        "notifications": notifications,
        "badge_catalog": BADGE_META,
        "site": {
            "name": settings.site_name,
            "free_beta_mode": bool(policy["free_beta_mode"]),
            "daily_free_ai_calls": int(policy["daily_free_ai_calls"]),
            "guest_daily_free_ai_calls": int(policy["guest_daily_free_ai_calls"]),
            "new_user_quota_cny": settings.new_user_quota_cny,
            "min_balance_to_chat_cny": settings.min_balance_to_chat_cny,
            "allow_registration": settings.allow_registration,
            "require_invite_code": settings.require_invite_code,
            "has_active_invite_codes": _has_active_invite_codes(db),
            "require_email_verification": bool(email_cfg["require_email_verification"]),
            "email_code_cooldown_seconds": settings.email_code_cooldown_seconds,
            "enable_captcha": settings.enable_captcha,
        },
    }


@router.post("/password")
def change_password(
    req: ChangePasswordReq,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(req.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    version = user.auth_version + 1
    updated = db.execute(
        update(User)
        .where(User.id == user.id, User.auth_version == user.auth_version)
        .values(password_hash=hash_password(req.new_password), auth_version=version)
    )
    if updated.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="账号信息已更新，请重新登录")
    db.commit()
    token = create_access_token(user.id, user.role, version)
    _set_auth_cookie(response, token)
    return {"ok": True, "token": token}
