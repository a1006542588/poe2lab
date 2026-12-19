"""功能许愿池、社区共创激励、站内高光通知中心与站长分诊管理路由。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, desc, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server import config as server_config
from server.auth import get_client_ip, get_current_user, get_optional_user, require_admin
from server.billing import CST, _lock_wallet, day_start
from server.database import get_db
from server.mailer import get_email_config, is_smtp_configured, send_wish_milestone_email
from server.models import (
    User,
    UserNotification,
    Wish,
    WishComment,
    WishRewardLog,
    WishVote,
    utcnow,
)

logger = logging.getLogger("poe2lab.wishlist")

router = APIRouter(tags=["wishlist"])
admin_router = APIRouter(prefix="/api/admin/wishes", tags=["admin-wishlist"])

# ---------------------------------------------------------------------------
# 常量字典与防刷参数（模块级常量便于测试覆盖与运维微调）
# ---------------------------------------------------------------------------
BADGE_META: list[dict[str, str]] = [
    {
        "code": "pioneer",
        "label": "先驱建言人",
        "desc": "首次许愿或功能建议被官方采纳排期解锁",
        "icon": "/static/badges/pioneer.png",
        "tone": "emerald",
        "category": "wishlist",
    },
    {
        "code": "cocreator",
        "label": "流放共创者",
        "desc": "提出的功能建议或共创方案正式实装上线",
        "icon": "/static/badges/cocreator.png",
        "tone": "gold",
        "category": "wishlist",
    },
    {
        "code": "bug_hunter",
        "label": "Bug 猎手",
        "desc": "提交关键 Bug 报错或兼容问题并协助确认修复",
        "icon": "/static/badges/bug_hunter.png",
        "tone": "crimson",
        "category": "wishlist",
    },
    {
        "code": "catalyst",
        "label": "热心助力官",
        "desc": "积极为社区高票许愿助力或深度参与交流共建",
        "icon": "/static/badges/catalyst.png",
        "tone": "teal",
        "category": "community",
    },
    {
        "code": "patch_partner",
        "label": "补丁共建者",
        "desc": "贡献物价数据、汉化校对或客户端功能补丁",
        "icon": "/static/badges/patch_partner.png",
        "tone": "sapphire",
        "category": "contributor",
    },
    {
        "code": "founder",
        "label": "创世元老",
        "desc": "流放实验室早期核心共建者与先锋成员",
        "icon": "/static/badges/founder.png",
        "tone": "amethyst",
        "category": "honor",
    },
    {
        "code": "patron",
        "label": "星火赞助人",
        "desc": "支持服务器运维与流放实验室持续迭代的赞助者",
        "icon": "/static/badges/patron.png",
        "tone": "amber",
        "category": "honor",
    },
    {
        "code": "guide_master",
        "label": "构筑宗师",
        "desc": "分享优质 PoE2 1.0 开荒/终局构筑或做装攻略",
        "icon": "/static/badges/guide_master.png",
        "tone": "cobalt",
        "category": "community",
    },
]

BADGE_META_MAP: dict[str, dict[str, str]] = {item["code"]: item for item in BADGE_META}

BADGE_CATALOG: dict[str, str] = {item["code"]: item["label"] for item in BADGE_META}

WISH_CATEGORIES: dict[str, str] = {
    "desktop_overlay": "桌面悬浮窗",
    "client_patch": "客户端与汉化补丁",
    "filter_pro": "掉落过滤工坊",
    "ai_craft_build": "AI 构筑与做装",
    "web_workshop": "网页端与实用工坊",
    "bug_compat": "Bug 反馈与兼容适配",
}

WISH_STATUSES: dict[str, str] = {
    "pending": "待评估",
    "planned": "已采纳·排期中",
    "in_progress": "开发中",
    "shipped": "已上线",
    "declined": "暂不采纳",
    "merged": "已合并",
}

REALM_SCOPES = {"both", "global", "cn"}
SOURCE_CLIENTS = {"web", "desktop", "mobile"}
USER_COMMENT_INTENT_TAGS = {"scenario", "endorse", "verified"}
ALL_COMMENT_INTENT_TAGS = {"scenario", "endorse", "verified", "official", "system"}
INTERNAL_PRIORITIES = {"", "P0", "P1", "P2", "P3"}
INTERNAL_EFFORTS = {"", "S", "M", "L"}
CELEBRATION_KINDS = ("wish_adopted", "wish_shipped", "wish_reward", "wish_voted_shipped", "admin_reward")

WISH_USER_DAILY_LIMIT = 3
WISH_USER_COOLDOWN_SEC = 60
WISH_IP_DAILY_LIMIT = 6
WISH_DUP_TITLE_HOURS = 24
COMMENT_USER_DAILY_LIMIT = 15
COMMENT_USER_COOLDOWN_SEC = 15
VOTE_DEBOUNCE_SEC = 1.5
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_WISH_EMAILS_PER_USER_PER_DAY = 2
MERGED_AUTHOR_SHIPPED_TEXT_BONUS = 10
CATALYST_SHIPPED_VOTES_THRESHOLD = 5

_SAFE_UPLOAD_NAME_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|webp)$")
_SAFE_ATTACHMENT_URL_RE = re.compile(r"^/api/wishes/uploads/[a-f0-9]{32}\.(png|jpg|webp)$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_SENSITIVE_META_KEYS = {"poesessid", "token", "password", "cookie", "api_key", "authorization"}

# 轻量进程内防抖与每日发信计数
_vote_debounce_lock = threading.Lock()
_vote_debounce_ts: dict[tuple[int, int], float] = {}

_wish_email_counter_lock = threading.Lock()
_wish_email_daily_counts: dict[tuple[str, int], int] = {}


# ---------------------------------------------------------------------------
# 通用工具函数
# ---------------------------------------------------------------------------
def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _wish_upload_dir() -> Path:
    d = server_config.DATA_DIR / "uploads" / "wishes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def parse_user_badges(raw: str | None) -> list[str]:
    try:
        arr = json.loads(raw or "[]")
        if not isinstance(arr, list):
            return []
        out: list[str] = []
        for item in arr:
            code = str(item or "").strip()
            if code in BADGE_CATALOG and code not in out:
                out.append(code)
        return out
    except Exception:
        return []


def badge_label(code: str | None) -> str:
    return BADGE_CATALOG.get((code or "").strip(), "")


def badge_icon(code: str | None) -> str:
    meta = BADGE_META_MAP.get((code or "").strip())
    return meta["icon"] if meta else ""


def _safe_json_list(raw: str | None) -> list[Any]:
    try:
        v = json.loads(raw or "[]")
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _safe_json_dict(raw: str | None) -> dict[str, Any]:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def _sanitize_meta(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return {}
    clean: dict[str, Any] = {}
    for k, v in list(obj.items())[:24]:
        ks = str(k).strip()[:40]
        if not ks or ks.lower() in _SENSITIVE_META_KEYS:
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            clean[ks] = v[:200] if isinstance(v, str) else v
    return clean


def _normalize_title_key(title: str) -> str:
    return re.sub(r"\s+", "", (title or "").strip().lower())


def _tokenize_similarity(text_str: str) -> set[str]:
    s = (text_str or "").strip().lower()
    tokens: set[str] = set()
    for w in _WORD_RE.findall(s):
        if len(w) >= 2:
            tokens.add(w)
    for seg in _CJK_RE.findall(s):
        if len(seg) == 1:
            tokens.add(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.add(seg[i : i + 2])
    return tokens


def _similarity_score(
    q_text: str,
    q_tokens: set[str],
    q_category: str,
    wish: Wish,
) -> float:
    title_low = (wish.title or "").lower()
    q_low = (q_text or "").strip().lower()
    title_tokens = _tokenize_similarity(wish.title)
    content_tokens = _tokenize_similarity((wish.content or "")[:360])
    if not q_tokens:
        return 0.0
    title_hit = len(q_tokens & title_tokens)
    content_hit = len(q_tokens & content_tokens)
    if title_hit == 0 and content_hit == 0 and (not q_low or q_low not in title_low):
        return 0.0
    denom = max(1.0, len(q_tokens) * 1.4)
    score = (title_hit * 2.0 + content_hit * 0.85) / denom
    if q_low and len(q_low) >= 2 and q_low in title_low:
        score += 0.65
    if q_category and wish.category == q_category:
        score += 0.15
    return round(score, 4)


def _detect_image_magic(data: bytes) -> str | None:
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def make_unsub_sig(uid: int) -> str:
    secret = server_config.settings.jwt_secret.encode("utf-8")
    msg = f"unsub_wish:{int(uid)}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()[:32]


def verify_unsub_sig(uid: int, sig: str) -> bool:
    expected = make_unsub_sig(uid)
    return hmac.compare_digest(expected, (sig or "").strip().lower())


def _check_vote_debounce(user_id: int, wish_id: int) -> bool:
    if VOTE_DEBOUNCE_SEC <= 0:
        return True
    now = time.monotonic()
    key = (user_id, wish_id)
    with _vote_debounce_lock:
        last = _vote_debounce_ts.get(key)
        if last is not None and (now - last) < VOTE_DEBOUNCE_SEC:
            return False
        _vote_debounce_ts[key] = now
        if len(_vote_debounce_ts) > 10000:
            cutoff = now - max(60.0, VOTE_DEBOUNCE_SEC * 10)
            stale = [k for k, ts in _vote_debounce_ts.items() if ts < cutoff]
            for k in stale:
                _vote_debounce_ts.pop(k, None)
    return True


def _try_consume_daily_wish_email_quota(user_id: int) -> bool:
    day_key = utcnow().astimezone(CST).strftime("%Y-%m-%d")
    key = (day_key, user_id)
    with _wish_email_counter_lock:
        cur = _wish_email_daily_counts.get(key, 0)
        if cur >= MAX_WISH_EMAILS_PER_USER_PER_DAY:
            return False
        _wish_email_daily_counts[key] = cur + 1
        if len(_wish_email_daily_counts) > 5000:
            stale = [k for k in _wish_email_daily_counts if k[0] != day_key]
            for k in stale:
                _wish_email_daily_counts.pop(k, None)
    return True


def _recount_wish_votes(db: Session, wish: Wish) -> int:
    cnt = int(db.scalar(select(func.count(WishVote.id)).where(WishVote.wish_id == wish.id)) or 0)
    wish.vote_count = cnt
    return cnt


def _recount_wish_comments(db: Session, wish: Wish) -> int:
    cnt = int(
        db.scalar(
            select(func.count(WishComment.id)).where(
                WishComment.wish_id == wish.id,
                WishComment.is_hidden.is_(False),
                WishComment.is_system_event.is_(False),
            )
        )
        or 0
    )
    wish.comment_count = cnt
    return cnt


def _recount_merged_children(db: Session, wish: Wish) -> int:
    cnt = int(
        db.scalar(
            select(func.count(Wish.id)).where(
                Wish.merged_into_id == wish.id,
                Wish.status == "merged",
            )
        )
        or 0
    )
    wish.merged_count = cnt
    return cnt


def _lock_wishes_sorted(db: Session, wish_ids: list[int]) -> dict[int, Wish]:
    ordered = sorted(set(wish_ids))
    is_sqlite = db.get_bind().dialect.name == "sqlite"
    found: dict[int, Wish] = {}
    for wid in ordered:
        if is_sqlite:
            db.execute(
                update(Wish)
                .where(Wish.id == wid)
                .values(vote_count=Wish.vote_count)
                .execution_options(synchronize_session=False)
            )
        row = db.execute(
            select(Wish).where(Wish.id == wid).with_for_update().execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if row is not None:
            found[wid] = row
    return found


def _unlock_user_badge(user: User, badge_code: str) -> bool:
    code = (badge_code or "").strip()
    if not code or code not in BADGE_CATALOG:
        return False
    badges = parse_user_badges(user.badges_json)
    if code in badges:
        return False
    badges.append(code)
    user.badges_json = json.dumps(badges, ensure_ascii=False)
    if not (user.equipped_badge or "").strip():
        user.equipped_badge = code
    return True


def _create_notif_once(
    db: Session,
    *,
    user_id: int,
    kind: str,
    title: str,
    body: str,
    link: str = "",
    wish_id: int | None = None,
    ref_id: str = "",
    meta: dict[str, Any] | None = None,
    popup_shown: bool = False,
) -> bool:
    if ref_id:
        exists = db.scalar(
            select(UserNotification.id).where(
                UserNotification.user_id == user_id,
                UserNotification.ref_id == ref_id,
            )
        )
        if exists is not None:
            return False
    db.add(
        UserNotification(
            user_id=user_id,
            kind=kind[:32],
            title=title[:160],
            body=body[:800],
            link=link[:240],
            wish_id=wish_id,
            ref_id=ref_id[:96],
            meta_json=json.dumps(meta or {}, ensure_ascii=False),
            is_read=False,
            popup_shown=popup_shown,
        )
    )
    return True


# ---------------------------------------------------------------------------
# 批量查询与序列化（杜绝 N+1，严格隔离内部排期字段）
# ---------------------------------------------------------------------------
def _batch_enrich_wishes(
    db: Session,
    wishes: list[Wish],
    current_user: User | None,
) -> tuple[set[int], dict[int, str], dict[int, int]]:
    if not wishes:
        return set(), {}, {}
    wish_ids = [w.id for w in wishes]
    author_ids = list({w.user_id for w in wishes if w.user_id is not None})

    voted_set: set[int] = set()
    if current_user is not None:
        voted_set = set(
            db.scalars(
                select(WishVote.wish_id).where(
                    WishVote.user_id == current_user.id,
                    WishVote.wish_id.in_(wish_ids),
                )
            ).all()
        )

    author_badges: dict[int, str] = {}
    author_adopted: dict[int, int] = {}
    if author_ids:
        for uid, eq_badge in db.execute(
            select(User.id, User.equipped_badge).where(User.id.in_(author_ids))
        ).all():
            author_badges[int(uid)] = (eq_badge or "").strip()
        for uid, cnt in db.execute(
            select(Wish.user_id, func.count(Wish.id))
            .where(
                Wish.user_id.in_(author_ids),
                Wish.status.in_(("planned", "in_progress", "shipped")),
                Wish.is_hidden.is_(False),
            )
            .group_by(Wish.user_id)
        ).all():
            if uid is not None:
                author_adopted[int(uid)] = int(cnt or 0)

    return voted_set, author_badges, author_adopted


def _serialize_public_wish(
    w: Wish,
    *,
    current_user: User | None,
    voted_set: set[int],
    author_badges: dict[int, str],
    author_adopted: dict[int, int],
) -> dict[str, Any]:
    badge = author_badges.get(w.user_id, "") if w.user_id is not None else ""
    is_author = current_user is not None and w.user_id == current_user.id
    can_delete = bool(is_author and w.status == "pending" and w.vote_count <= 1 and w.comment_count == 0)
    attachments = [
        str(u) for u in _safe_json_list(w.attachments_json) if isinstance(u, str) and _SAFE_ATTACHMENT_URL_RE.match(u)
    ][:3]
    return {
        "id": w.id,
        "user_id": w.user_id,
        "author_name": w.author_name,
        "author_badge": badge,
        "author_badge_label": badge_label(badge),
        "author_badge_icon": badge_icon(badge),
        "author_adopted_count": author_adopted.get(w.user_id, 0) if w.user_id is not None else 0,
        "is_author": is_author,
        "can_delete": can_delete,
        "title": w.title,
        "content": w.content,
        "category": w.category,
        "category_label": WISH_CATEGORIES.get(w.category, w.category),
        "realm_scope": w.realm_scope,
        "source_client": w.source_client,
        "client_version": w.client_version,
        "attachments": attachments,
        "status": w.status,
        "status_label": WISH_STATUSES.get(w.status, w.status),
        "target_version": w.target_version,
        "shipped_version": w.shipped_version,
        "add_to_credits": bool(w.add_to_credits),
        "official_reply": w.official_reply,
        "merged_into_id": w.merged_into_id,
        "merged_count": int(w.merged_count or 0),
        "is_pinned": bool(w.is_pinned),
        "comments_locked": bool(w.comments_locked),
        "is_official_post": bool(w.is_official_post),
        "vote_count": int(w.vote_count or 0),
        "comment_count": int(w.comment_count or 0),
        "has_voted": w.id in voted_set,
        "reward_text_bonus": int(w.reward_text_bonus or 0),
        "reward_vision_bonus": int(w.reward_vision_bonus or 0),
        "reward_badge": w.reward_badge or "",
        "reward_badge_label": badge_label(w.reward_badge),
        "reward_badge_icon": badge_icon(w.reward_badge),
        "reward_granted_at": _iso_utc(w.reward_granted_at),
        "created_at": _iso_utc(w.created_at),
        "updated_at": _iso_utc(w.updated_at),
        "reviewed_at": _iso_utc(w.reviewed_at),
        "shipped_at": _iso_utc(w.shipped_at),
    }


def _iso_utc(dt: datetime | None) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def _serialize_admin_wish(
    w: Wish,
    *,
    current_user: User | None,
    voted_set: set[int],
    author_badges: dict[int, str],
    author_adopted: dict[int, int],
    author_30d_bonus: dict[int, tuple[int, int]],
    author_email_map: dict[int, tuple[str, bool]],
) -> dict[str, Any]:
    out = _serialize_public_wish(
        w,
        current_user=current_user,
        voted_set=voted_set,
        author_badges=author_badges,
        author_adopted=author_adopted,
    )
    b30 = author_30d_bonus.get(w.user_id, (0, 0)) if w.user_id is not None else (0, 0)
    email_info = author_email_map.get(w.user_id, ("", False)) if w.user_id is not None else ("", False)
    out.update(
        {
            "internal_priority": w.internal_priority or "",
            "internal_effort": w.internal_effort or "",
            "priority_note": w.priority_note or "",
            "is_hidden": bool(w.is_hidden),
            "client_meta": _safe_json_dict(w.client_meta_json),
            "client_ip": w.client_ip or "",
            "author_email": email_info[0],
            "author_email_notify_wish": email_info[1],
            "author_recent_30d_bonus_text": b30[0],
            "author_recent_30d_bonus_vision": b30[1],
        }
    )
    return out


def _serialize_comment(c: WishComment, author_badges: dict[int, str], *, include_hidden_flag: bool = False) -> dict[str, Any]:
    badge = author_badges.get(c.user_id, "") if c.user_id is not None else ""
    out = {
        "id": c.id,
        "wish_id": c.wish_id,
        "user_id": c.user_id,
        "author_name": c.author_name,
        "author_badge": badge,
        "author_badge_label": badge_label(badge),
        "author_badge_icon": badge_icon(badge),
        "is_official": bool(c.is_official),
        "is_system_event": bool(c.is_system_event),
        "intent_tag": c.intent_tag,
        "content": c.content,
        "is_pinned": bool(c.is_pinned),
        "created_at": _iso_utc(c.created_at),
    }
    if include_hidden_flag:
        out["is_hidden"] = bool(c.is_hidden)
    return out


def _serialize_notification(n: UserNotification) -> dict[str, Any]:
    return {
        "id": n.id,
        "kind": n.kind,
        "title": n.title,
        "body": n.body,
        "link": n.link,
        "wish_id": n.wish_id,
        "meta": _safe_json_dict(n.meta_json),
        "is_read": bool(n.is_read),
        "popup_shown": bool(n.popup_shown),
        "created_at": _iso_utc(n.created_at),
    }


# ---------------------------------------------------------------------------
# 站内通知摘要（供 /api/auth/me 与通知接口共用）
# ---------------------------------------------------------------------------
def get_user_notification_summary(db: Session, user_id: int) -> dict[str, Any]:
    unread_count = int(
        db.scalar(
            select(func.count(UserNotification.id)).where(
                UserNotification.user_id == user_id,
                UserNotification.is_read.is_(False),
            )
        )
        or 0
    )
    top = db.execute(
        select(UserNotification)
        .where(
            UserNotification.user_id == user_id,
            UserNotification.popup_shown.is_(False),
            UserNotification.kind.in_(CELEBRATION_KINDS),
        )
        .order_by(desc(UserNotification.id))
        .limit(1)
    ).scalar_one_or_none()

    celebration: dict[str, Any] | None = None
    if top is not None:
        if top.kind == "wish_voted_shipped":
            voted_rows = db.scalars(
                select(UserNotification)
                .where(
                    UserNotification.user_id == user_id,
                    UserNotification.popup_shown.is_(False),
                    UserNotification.kind == "wish_voted_shipped",
                )
                .order_by(desc(UserNotification.id))
                .limit(30)
            ).all()
            if len(voted_rows) > 1:
                titles: list[str] = []
                wish_ids: list[int] = []
                for row in voted_rows:
                    meta = _safe_json_dict(row.meta_json)
                    if row.wish_id is not None:
                        wish_ids.append(int(row.wish_id))
                    t = str(meta.get("wish_title") or row.title or "").strip()
                    if t and t not in titles:
                        titles.append(t)
                celebration = {
                    "id": top.id,
                    "kind": "wish_voted_shipped",
                    "aggregated": True,
                    "count": len(voted_rows),
                    "title": f"你助力的 {len(voted_rows)} 条许愿已上线！",
                    "body": "、".join(titles[:4]) + (" 等" if len(titles) > 4 else ""),
                    "link": f"/#wishlist:{top.wish_id}" if top.wish_id else "/#wishlist",
                    "wish_id": top.wish_id,
                    "wish_ids": wish_ids,
                    "meta": {
                        "count": len(voted_rows),
                        "wish_ids": wish_ids,
                        "wish_titles": titles[:10],
                    },
                    "created_at": _iso_utc(top.created_at),
                }
            else:
                celebration = {
                    **_serialize_notification(top),
                    "aggregated": False,
                    "count": 1,
                }
        else:
            celebration = {
                **_serialize_notification(top),
                "aggregated": False,
                "count": 1,
            }

    return {
        "unread_count": unread_count,
        "celebration": celebration,
    }


# ---------------------------------------------------------------------------
# 公开 & 玩家端 API
# ---------------------------------------------------------------------------
class CreateWishReq(BaseModel):
    title: str = Field(..., min_length=4, max_length=120)
    content: str = Field(..., min_length=8, max_length=4000)
    category: str = Field(default="desktop_overlay", max_length=24)
    realm_scope: str = Field(default="both", max_length=16)
    source_client: str = Field(default="web", max_length=16)
    client_version: str = Field(default="", max_length=40)
    client_meta: dict[str, Any] | None = None
    attachments: list[str] = Field(default_factory=list)


class CreateCommentReq(BaseModel):
    content: str = Field(..., min_length=2, max_length=1500)
    intent_tag: str = Field(default="scenario", max_length=20)


class MarkNotificationsReadReq(BaseModel):
    ids: list[int] | None = None
    all: bool = False


class EquipBadgeReq(BaseModel):
    badge: str = Field(default="", max_length=32)


@router.get("/api/wishes/similar")
def api_similar_wishes(
    q: str = "",
    category: str = "",
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    q_clean = (q or "").strip()
    if len(q_clean) < 2:
        return {"ok": True, "items": []}
    cat = (category or "").strip()
    q_tokens = _tokenize_similarity(q_clean)
    rows = db.scalars(
        select(Wish)
        .where(
            Wish.is_hidden.is_(False),
            Wish.status.in_(("pending", "planned", "in_progress", "shipped")),
        )
        .order_by(desc(Wish.vote_count), desc(Wish.id))
        .limit(300)
    ).all()

    scored: list[tuple[float, Wish]] = []
    for w in rows:
        sc = _similarity_score(q_clean, q_tokens, cat, w)
        if sc > 0:
            scored.append((sc, w))
    scored.sort(key=lambda x: (x[0], x[1].vote_count, x[1].id), reverse=True)
    top_wishes = [w for _, w in scored[:5]]
    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, top_wishes, user)
    items = []
    for sc, w in scored[:5]:
        d = _serialize_public_wish(
            w,
            current_user=user,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
        )
        d["similarity"] = sc
        items.append(d)
    return {"ok": True, "items": items}


@router.get("/api/wishes/summary")
def api_wishes_summary(
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    status_rows = db.execute(
        select(Wish.status, func.count(Wish.id))
        .where(Wish.is_hidden.is_(False), Wish.status != "merged")
        .group_by(Wish.status)
    ).all()
    counts = {st: int(cnt or 0) for st, cnt in status_rows}
    total = sum(counts.values())
    adopted_total = counts.get("planned", 0) + counts.get("in_progress", 0) + counts.get("shipped", 0)
    total_votes = int(
        db.scalar(
            select(func.coalesce(func.sum(Wish.vote_count), 0)).where(
                Wish.is_hidden.is_(False),
                Wish.status != "merged",
            )
        )
        or 0
    )
    total_contributors = int(
        db.scalar(
            select(func.count(func.distinct(Wish.user_id))).where(
                Wish.is_hidden.is_(False),
                Wish.user_id.is_not(None),
            )
        )
        or 0
    )

    planned_rows = db.scalars(
        select(Wish)
        .where(Wish.is_hidden.is_(False), Wish.status == "planned")
        .order_by(desc(Wish.is_pinned), desc(Wish.vote_count), desc(Wish.id))
        .limit(30)
    ).all()
    in_progress_rows = db.scalars(
        select(Wish)
        .where(Wish.is_hidden.is_(False), Wish.status == "in_progress")
        .order_by(desc(Wish.is_pinned), desc(Wish.vote_count), desc(Wish.id))
        .limit(30)
    ).all()
    shipped_rows = db.scalars(
        select(Wish)
        .where(Wish.is_hidden.is_(False), Wish.status == "shipped")
        .order_by(desc(Wish.shipped_at), desc(Wish.id))
        .limit(60)
    ).all()

    all_roadmap = list(planned_rows) + list(in_progress_rows) + list(shipped_rows)
    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, all_roadmap, user)

    def _ser(rows: list[Wish]) -> list[dict[str, Any]]:
        return [
            _serialize_public_wish(
                w,
                current_user=user,
                voted_set=voted_set,
                author_badges=author_badges,
                author_adopted=author_adopted,
            )
            for w in rows
        ]

    # 按 shipped_version 聚合已上线更新墙（含合并子帖共创致谢）
    shipped_ids = [w.id for w in shipped_rows]
    merged_credits_by_target: dict[int, list[str]] = {}
    if shipped_ids:
        for mid, aname, add_cr, is_off in db.execute(
            select(Wish.merged_into_id, Wish.author_name, Wish.add_to_credits, Wish.is_official_post).where(
                Wish.merged_into_id.in_(shipped_ids),
                Wish.status == "merged",
                Wish.is_hidden.is_(False),
            )
        ).all():
            if mid is not None and add_cr and not is_off and (aname or "").strip():
                merged_credits_by_target.setdefault(int(mid), []).append(aname.strip())

    ver_groups: dict[str, dict[str, Any]] = {}
    ver_order: list[str] = []
    for w in shipped_rows:
        ver = (w.shipped_version or "").strip() or "近期上线"
        if ver not in ver_groups:
            ver_order.append(ver)
            ver_groups[ver] = {
                "version": ver,
                "shipped_at": _iso_utc(w.shipped_at or w.updated_at),
                "credits": [],
                "items": [],
            }
        grp = ver_groups[ver]
        if w.add_to_credits and not w.is_official_post and (w.author_name or "").strip():
            if w.author_name.strip() not in grp["credits"]:
                grp["credits"].append(w.author_name.strip())
        for cname in merged_credits_by_target.get(w.id, []):
            if cname not in grp["credits"]:
                grp["credits"].append(cname)
        grp["items"].append(
            _serialize_public_wish(
                w,
                current_user=user,
                voted_set=voted_set,
                author_badges=author_badges,
                author_adopted=author_adopted,
            )
        )
    changelog_versions = [
        {**ver_groups[v], "count": len(ver_groups[v]["items"])} for v in ver_order
    ]

    # 共创名人堂 Top 10
    hof_rows = db.execute(
        select(
            Wish.user_id,
            func.count(Wish.id).label("adopted_count"),
            func.sum(case((Wish.status == "shipped", 1), else_=0)).label("shipped_count"),
            func.coalesce(func.sum(Wish.vote_count), 0).label("total_votes"),
        )
        .where(
            Wish.is_hidden.is_(False),
            Wish.is_official_post.is_(False),
            Wish.user_id.is_not(None),
            Wish.status.in_(("planned", "in_progress", "shipped")),
        )
        .group_by(Wish.user_id)
        .order_by(
            desc(func.sum(case((Wish.status == "shipped", 1), else_=0))),
            desc(func.count(Wish.id)),
            desc(func.coalesce(func.sum(Wish.vote_count), 0)),
        )
        .limit(10)
    ).all()
    hof_uids = [int(r[0]) for r in hof_rows if r[0] is not None]
    hof_users: dict[int, User] = {}
    if hof_uids:
        for u in db.scalars(select(User).where(User.id.in_(hof_uids))).all():
            hof_users[u.id] = u
    hall_of_fame = []
    for uid, adopted_cnt, shipped_cnt, v_sum in hof_rows:
        u = hof_users.get(int(uid))
        if u is None:
            continue
        eq_b = (u.equipped_badge or "").strip()
        hall_of_fame.append(
            {
                "user_id": u.id,
                "username": u.username,
                "adopted_count": int(adopted_cnt or 0),
                "shipped_count": int(shipped_cnt or 0),
                "total_votes": int(v_sum or 0),
                "equipped_badge": eq_b,
                "equipped_badge_label": badge_label(eq_b),
                "equipped_badge_icon": badge_icon(eq_b),
                "badges": parse_user_badges(u.badges_json),
            }
        )

    return {
        "ok": True,
        "stats": {
            "total": total,
            "pending": counts.get("pending", 0),
            "planned": counts.get("planned", 0),
            "in_progress": counts.get("in_progress", 0),
            "shipped": counts.get("shipped", 0),
            "declined": counts.get("declined", 0),
            "adopted_total": adopted_total,
            "total_votes": total_votes,
            "total_contributors": total_contributors,
        },
        "roadmap": {
            "planned": _ser(planned_rows),
            "in_progress": _ser(in_progress_rows),
            "shipped": _ser(shipped_rows[:30]),
        },
        "changelog_versions": changelog_versions,
        "hall_of_fame": hall_of_fame,
        "categories": [{"id": k, "label": v} for k, v in WISH_CATEGORIES.items()],
        "badge_catalog": BADGE_CATALOG,
        "badge_meta": BADGE_META,
    }


def _parse_multipart_file_bytes(content_type: str, body: bytes, field_name: str = "file") -> bytes | None:
    """零依赖 RFC 7578 multipart/form-data 字节级解析，精准保留图片原始二进制流。"""
    hdr = EmailMessage()
    hdr["Content-Type"] = content_type
    boundary = hdr.get_param("boundary")
    if not boundary or not isinstance(boundary, str):
        return None
    delim = b"--" + boundary.encode("latin-1")
    parts = body.split(delim)
    fallback_bytes: bytes | None = None
    for raw_part in parts[1:]:
        if raw_part.startswith(b"--"):
            break
        if raw_part.startswith(b"\r\n"):
            raw_part = raw_part[2:]
        elif raw_part.startswith(b"\n"):
            raw_part = raw_part[1:]
        sep_idx = raw_part.find(b"\r\n\r\n")
        sep_len = 4
        if sep_idx < 0:
            sep_idx = raw_part.find(b"\n\n")
            sep_len = 2
        if sep_idx < 0:
            continue
        header_block = raw_part[:sep_idx].decode("latin-1", errors="ignore")
        payload = raw_part[sep_idx + sep_len :]
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        elif payload.endswith(b"\n"):
            payload = payload[:-1]
        disp_line = ""
        for line in header_block.splitlines():
            if line.lower().startswith("content-disposition:"):
                disp_line = line.split(":", 1)[1].strip()
                break
        if f'name="{field_name}"' in disp_line or f"name={field_name}" in disp_line:
            return payload
        if "filename=" in disp_line and fallback_bytes is None:
            fallback_bytes = payload
    return fallback_bytes


async def _extract_uploaded_image_bytes(request: Request, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """支持标准 multipart/form-data（field=file）、image/* 直传与 JSON data_url，流式限流防 OOM。"""
    content_type = (request.headers.get("content-type") or "").strip()
    ct_low = content_type.lower()
    hard_limit = max_bytes + 65536 if ct_low.startswith("multipart/") else (
        int(max_bytes * 1.45) + 4096 if ct_low.startswith("application/json") else max_bytes
    )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > hard_limit:
            raise HTTPException(status_code=413, detail="图片大小不能超过 2 MB")
        chunks.append(chunk)
    raw_body = b"".join(chunks)
    if not raw_body:
        raise HTTPException(status_code=400, detail="上传文件为空")

    if ct_low.startswith("multipart/form-data"):
        data = _parse_multipart_file_bytes(content_type, raw_body, field_name="file")
        if data is None:
            raise HTTPException(status_code=400, detail="未在表单中找到图片字段 file")
    elif ct_low.startswith("application/json"):
        try:
            obj = json.loads(raw_body.decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=400, detail="无效的 JSON 上传数据")
        data_url = str((obj or {}).get("image_data_url") or (obj or {}).get("data_url") or "").strip()
        if "," not in data_url:
            raise HTTPException(status_code=400, detail="请提供有效的图片 data_url")
        try:
            data = base64.b64decode(data_url.split(",", 1)[1], validate=True)
        except Exception:
            raise HTTPException(status_code=400, detail="图片 Base64 解码失败")
    else:
        data = raw_body

    if not data:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="图片大小不能超过 2 MB")
    return data


@router.post("/api/wishes/upload-image")
async def api_upload_wish_image(
    request: Request,
    _user: User = Depends(get_current_user),
):
    data = await _extract_uploaded_image_bytes(request, max_bytes=MAX_UPLOAD_BYTES)
    ext = _detect_image_magic(data)
    if ext is None:
        raise HTTPException(status_code=400, detail="文件格式校验失败：仅支持真实的 PNG / JPG / WEBP 图片")
    fname = f"{uuid.uuid4().hex}.{ext}"
    dest = _wish_upload_dir() / fname
    dest.write_bytes(data)
    return {
        "ok": True,
        "url": f"/api/wishes/uploads/{fname}",
        "filename": fname,
        "size": len(data),
    }


@router.get("/api/wishes/uploads/{filename}")
def api_serve_wish_upload(filename: str):
    if not _SAFE_UPLOAD_NAME_RE.match(filename or ""):
        raise HTTPException(status_code=404, detail="图片不存在")
    upload_root = _wish_upload_dir().resolve()
    target = (upload_root / filename).resolve()
    if target.parent != upload_root or not target.is_file():
        raise HTTPException(status_code=404, detail="图片不存在")
    ext = target.suffix.lower().lstrip(".")
    media_map = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
    return FileResponse(
        str(target),
        media_type=media_map.get(ext, "application/octet-stream"),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
            "Cache-Control": "public, max-age=31536000, immutable",
        },
    )


@router.get("/api/wishes")
def api_list_wishes(
    status: str = "",
    category: str = "",
    realm: str = "",
    sort: str = "hot",
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    p = max(1, int(page or 1))
    ps = max(1, min(50, int(page_size or 20)))
    sort_mode = (sort or "hot").strip().lower()
    if sort_mode not in ("hot", "votes", "new", "upcoming", "shipped", "mine"):
        sort_mode = "hot"

    if sort_mode == "mine" and user is None:
        return {"ok": True, "items": [], "total": 0, "page": p, "page_size": ps, "has_more": False}

    base_filters = [Wish.is_hidden.is_(False), Wish.status != "merged"]
    st = (status or "").strip().lower()
    if st and st != "all":
        if st == "active":
            base_filters.append(Wish.status.in_(("pending", "planned", "in_progress")))
        elif st in WISH_STATUSES and st != "merged":
            base_filters.append(Wish.status == st)
    elif sort_mode == "upcoming":
        base_filters.append(Wish.status.in_(("planned", "in_progress")))
    elif sort_mode == "shipped":
        base_filters.append(Wish.status == "shipped")

    cat = (category or "").strip().lower()
    if cat and cat in WISH_CATEGORIES:
        base_filters.append(Wish.category == cat)

    rl = (realm or "").strip().lower()
    if rl == "global":
        base_filters.append(Wish.realm_scope.in_(("global", "both")))
    elif rl == "cn":
        base_filters.append(Wish.realm_scope.in_(("cn", "both")))
    elif rl == "both":
        base_filters.append(Wish.realm_scope == "both")

    if sort_mode == "mine" and user is not None:
        base_filters.append(Wish.user_id == user.id)

    q_clean = (q or "").strip()
    if q_clean:
        like = f"%{q_clean}%"
        base_filters.append(
            (Wish.title.ilike(like))
            | (Wish.content.ilike(like))
            | (Wish.author_name.ilike(like))
            | (Wish.official_reply.ilike(like))
        )

    total = int(db.scalar(select(func.count(Wish.id)).where(*base_filters)) or 0)
    stmt = select(Wish).where(*base_filters)

    if sort_mode == "votes":
        stmt = stmt.order_by(desc(Wish.is_pinned), desc(Wish.vote_count), desc(Wish.id))
    elif sort_mode == "new":
        stmt = stmt.order_by(desc(Wish.created_at), desc(Wish.id))
    elif sort_mode == "upcoming":
        prog_rank = case((Wish.status == "in_progress", 2), (Wish.status == "planned", 1), else_=0)
        stmt = stmt.order_by(desc(prog_rank), desc(Wish.is_pinned), desc(Wish.vote_count), desc(Wish.id))
    elif sort_mode == "shipped":
        stmt = stmt.order_by(desc(Wish.shipped_at), desc(Wish.id))
    elif sort_mode == "mine":
        stmt = stmt.order_by(desc(Wish.created_at), desc(Wish.id))
    else:  # hot
        active_rank = case((Wish.status.in_(("pending", "planned", "in_progress")), 1), else_=0)
        stmt = stmt.order_by(
            desc(Wish.is_pinned),
            desc(active_rank),
            desc(Wish.vote_count * 2 + Wish.comment_count),
            desc(Wish.updated_at),
            desc(Wish.id),
        )

    wishes = db.scalars(stmt.offset((p - 1) * ps).limit(ps)).all()
    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, list(wishes), user)
    items = [
        _serialize_public_wish(
            w,
            current_user=user,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
        )
        for w in wishes
    ]
    return {
        "ok": True,
        "items": items,
        "total": total,
        "page": p,
        "page_size": ps,
        "has_more": (p * ps) < total,
    }


@router.get("/api/wishes/{wish_id}")
def api_get_wish_detail(
    wish_id: int,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    is_admin = user is not None and user.role == "admin"
    if not wish or (wish.is_hidden and not is_admin):
        raise HTTPException(status_code=404, detail="该许愿不存在或已撤回")

    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, [wish], user)
    merged_into = None
    if wish.status == "merged" and wish.merged_into_id:
        target = db.get(Wish, wish.merged_into_id)
        if target and (not target.is_hidden or is_admin):
            merged_into = {
                "id": target.id,
                "title": target.title,
                "status": target.status,
                "status_label": WISH_STATUSES.get(target.status, target.status),
                "vote_count": int(target.vote_count or 0),
                "target_version": target.target_version,
                "shipped_version": target.shipped_version,
            }

    comments = db.scalars(
        select(WishComment)
        .where(WishComment.wish_id == wish.id, WishComment.is_hidden.is_(False))
        .order_by(
            desc(WishComment.is_official),
            desc(WishComment.is_pinned),
            WishComment.created_at.asc(),
            WishComment.id.asc(),
        )
    ).all()
    c_uids = list({c.user_id for c in comments if c.user_id is not None})
    c_badges: dict[int, str] = {}
    if c_uids:
        for uid, eq_b in db.execute(select(User.id, User.equipped_badge).where(User.id.in_(c_uids))).all():
            c_badges[int(uid)] = (eq_b or "").strip()

    return {
        "ok": True,
        "wish": _serialize_public_wish(
            wish,
            current_user=user,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
        ),
        "merged_into": merged_into,
        "comments": [_serialize_comment(c, c_badges) for c in comments],
    }


@router.post("/api/wishes")
def api_create_wish(
    req: CreateWishReq,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    title = (req.title or "").strip()
    content = (req.content or "").strip()
    if len(title) < 4 or len(title) > 120:
        raise HTTPException(status_code=400, detail="标题长度需为 4–120 个字符")
    if len(content) < 8 or len(content) > 4000:
        raise HTTPException(status_code=400, detail="详细描述长度需为 8–4000 个字符")

    category = (req.category or "desktop_overlay").strip().lower()
    if category not in WISH_CATEGORIES:
        raise HTTPException(status_code=400, detail="无效的功能分类")
    realm_scope = (req.realm_scope or "both").strip().lower()
    if realm_scope not in REALM_SCOPES:
        raise HTTPException(status_code=400, detail="区服范围必须是 both / global / cn")
    source_client = (req.source_client or "web").strip().lower()
    if source_client not in SOURCE_CLIENTS:
        source_client = "web"

    clean_attachments: list[str] = []
    for raw_url in req.attachments or []:
        u = str(raw_url or "").strip()
        if not _SAFE_ATTACHMENT_URL_RE.match(u):
            raise HTTPException(status_code=400, detail="附件链接不合法，仅允许本站上传的截图附件")
        if u not in clean_attachments:
            clean_attachments.append(u)
    if len(clean_attachments) > 3:
        raise HTTPException(status_code=400, detail="单条许愿最多附带 3 张截图")

    now = utcnow()
    cst_start = day_start(now)
    client_ip = get_client_ip(request)

    # 1) 用户 60s 冷却校验
    if WISH_USER_COOLDOWN_SEC > 0:
        latest_user_wish = db.execute(
            select(Wish.created_at)
            .where(Wish.user_id == user.id)
            .order_by(desc(Wish.id))
            .limit(1)
        ).scalar_one_or_none()
        if latest_user_wish is not None:
            elapsed = (now - _as_utc(latest_user_wish)).total_seconds()
            if elapsed < WISH_USER_COOLDOWN_SEC:
                remain = max(1, int(WISH_USER_COOLDOWN_SEC - elapsed))
                raise HTTPException(status_code=429, detail=f"提交过于频繁，请 {remain} 秒后再发布新许愿")

    # 2) 用户每日 CST 上限（默认 3 条/天）
    user_today_cnt = int(
        db.scalar(
            select(func.count(Wish.id)).where(
                Wish.user_id == user.id,
                Wish.created_at >= cst_start,
            )
        )
        or 0
    )
    if user_today_cnt >= WISH_USER_DAILY_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"今日已提交 {WISH_USER_DAILY_LIMIT} 条许愿，请明日再来或先为已有许愿投票助力！",
        )

    # 3) 单 IP 每日 CST 上限（默认 6 条/天）
    ip_today_cnt = int(
        db.scalar(
            select(func.count(Wish.id)).where(
                Wish.client_ip == client_ip,
                Wish.created_at >= cst_start,
            )
        )
        or 0
    )
    if ip_today_cnt >= WISH_IP_DAILY_LIMIT:
        raise HTTPException(status_code=429, detail="当前网络今日提交许愿已达上限，请明日再试")

    # 4) 24 小时同标题重复防刷
    since_24h = now - timedelta(hours=WISH_DUP_TITLE_HOURS)
    norm_title = _normalize_title_key(title)
    recent_titles = db.scalars(
        select(Wish.title).where(
            Wish.created_at >= since_24h,
            Wish.is_hidden.is_(False),
        )
    ).all()
    if any(_normalize_title_key(t) == norm_title for t in recent_titles):
        raise HTTPException(status_code=409, detail="24 小时内已有相同标题的许愿，请直接搜索并投票助力该提案！")

    meta_str = json.dumps(_sanitize_meta(req.client_meta), ensure_ascii=False)[:2000]
    wish = Wish(
        user_id=user.id,
        author_name=user.username,
        title=title,
        content=content,
        category=category,
        realm_scope=realm_scope,
        source_client=source_client,
        client_version=(req.client_version or "").strip()[:40],
        client_meta_json=meta_str,
        attachments_json=json.dumps(clean_attachments, ensure_ascii=False),
        status="pending",
        vote_count=1,
        comment_count=0,
        client_ip=client_ip,
    )
    db.add(wish)
    db.flush()
    db.add(WishVote(wish_id=wish.id, user_id=user.id))
    db.commit()
    db.refresh(wish)

    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, [wish], user)
    return {
        "ok": True,
        "wish": _serialize_public_wish(
            wish,
            current_user=user,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
        ),
    }


@router.post("/api/wishes/{wish_id}/vote")
def api_toggle_wish_vote(
    wish_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _check_vote_debounce(user.id, wish_id):
        raise HTTPException(status_code=429, detail="点击太快啦，请稍候再试")

    wish = db.get(Wish, wish_id)
    if not wish or wish.is_hidden:
        raise HTTPException(status_code=404, detail="该许愿不存在")
    if wish.status == "merged":
        raise HTTPException(
            status_code=400,
            detail=f"该许愿已合并至主帖 #{wish.merged_into_id}，请前往主帖投票助力",
        )

    existing = db.execute(
        select(WishVote).where(WishVote.wish_id == wish.id, WishVote.user_id == user.id)
    ).scalar_one_or_none()

    if existing is not None:
        db.delete(existing)
        db.flush()
        voted = False
    else:
        try:
            db.add(WishVote(wish_id=wish.id, user_id=user.id))
            db.flush()
            voted = True
        except IntegrityError:
            db.rollback()
            wish = db.get(Wish, wish_id)
            if not wish:
                raise HTTPException(status_code=404, detail="该许愿不存在")
            voted = True

    cnt = _recount_wish_votes(db, wish)
    db.commit()
    return {
        "ok": True,
        "wish_id": wish.id,
        "voted": voted,
        "has_voted": voted,
        "vote_count": cnt,
    }


@router.post("/api/wishes/{wish_id}/comments")
def api_create_wish_comment(
    wish_id: int,
    req: CreateCommentReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = (req.content or "").strip()
    if len(content) < 2 or len(content) > 1500:
        raise HTTPException(status_code=400, detail="评论内容长度需为 2–1500 个字符")

    wish = db.get(Wish, wish_id)
    is_admin = user.role == "admin"
    if not wish or (wish.is_hidden and not is_admin):
        raise HTTPException(status_code=404, detail="该许愿不存在")
    if wish.status == "merged" and not is_admin:
        raise HTTPException(status_code=400, detail="该许愿已合并至主帖，请前往主帖参与讨论")
    if wish.comments_locked and not is_admin:
        raise HTTPException(status_code=403, detail="该许愿已锁定评论")

    now = utcnow()
    if not is_admin:
        if COMMENT_USER_COOLDOWN_SEC > 0:
            last_dt = db.execute(
                select(WishComment.created_at)
                .where(WishComment.user_id == user.id, WishComment.is_system_event.is_(False))
                .order_by(desc(WishComment.id))
                .limit(1)
            ).scalar_one_or_none()
            if last_dt is not None:
                elapsed = (now - _as_utc(last_dt)).total_seconds()
                if elapsed < COMMENT_USER_COOLDOWN_SEC:
                    remain = max(1, int(COMMENT_USER_COOLDOWN_SEC - elapsed))
                    raise HTTPException(status_code=429, detail=f"发言过快，请 {remain} 秒后再试")
        cst_start = day_start(now)
        day_cnt = int(
            db.scalar(
                select(func.count(WishComment.id)).where(
                    WishComment.user_id == user.id,
                    WishComment.is_system_event.is_(False),
                    WishComment.created_at >= cst_start,
                )
            )
            or 0
        )
        if day_cnt >= COMMENT_USER_DAILY_LIMIT:
            raise HTTPException(status_code=429, detail=f"今日评论次数已达上限（{COMMENT_USER_DAILY_LIMIT} 条/天）")

    intent_tag = "official" if is_admin else (
        req.intent_tag.strip().lower() if (req.intent_tag or "").strip().lower() in USER_COMMENT_INTENT_TAGS else "scenario"
    )
    comment = WishComment(
        wish_id=wish.id,
        user_id=user.id,
        author_name=user.username,
        is_official=is_admin,
        is_system_event=False,
        intent_tag=intent_tag,
        content=content,
    )
    db.add(comment)
    db.flush()

    cnt = _recount_wish_comments(db, wish)
    wish.updated_at = now

    if is_admin and wish.user_id is not None and wish.user_id != user.id:
        _create_notif_once(
            db,
            user_id=wish.user_id,
            kind="wish_official_reply",
            title=f"官方回复了你的许愿 #{wish.id}",
            body=f"「{wish.title}」收到官方新回复：{content[:180]}",
            link=f"/#wishlist:{wish.id}",
            wish_id=wish.id,
            ref_id=f"wish:{wish.id}:comment:{comment.id}",
            meta={"wish_title": wish.title, "comment_id": comment.id},
            popup_shown=True,
        )

    db.commit()
    db.refresh(comment)
    badge_map = {user.id: (user.equipped_badge or "").strip()}
    return {
        "ok": True,
        "comment": _serialize_comment(comment, badge_map),
        "comment_count": cnt,
    }


@router.delete("/api/wishes/{wish_id}")
def api_withdraw_wish(
    wish_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    if not wish or wish.is_hidden:
        raise HTTPException(status_code=404, detail="该许愿不存在")
    if wish.user_id != user.id:
        raise HTTPException(status_code=403, detail="只能撤回自己发布的许愿")
    if wish.status != "pending" or wish.vote_count > 1 or wish.comment_count > 0:
        raise HTTPException(status_code=400, detail="仅支持撤回「待评估」且尚无他人投票或评论的许愿")
    db.delete(wish)
    db.commit()
    return {"ok": True, "deleted_id": wish_id}


# ---------------------------------------------------------------------------
# 站内通知中心 & 荣誉勋章佩戴 & 邮件退订
# ---------------------------------------------------------------------------
@router.get("/api/notifications")
def api_list_notifications(
    limit: int = 30,
    only_unread: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lim = max(1, min(50, int(limit or 30)))
    stmt = select(UserNotification).where(UserNotification.user_id == user.id)
    if only_unread:
        stmt = stmt.where(UserNotification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(desc(UserNotification.id)).limit(lim)).all()
    unread = int(
        db.scalar(
            select(func.count(UserNotification.id)).where(
                UserNotification.user_id == user.id,
                UserNotification.is_read.is_(False),
            )
        )
        or 0
    )
    return {
        "ok": True,
        "unread_count": unread,
        "items": [_serialize_notification(n) for n in rows],
    }


@router.post("/api/notifications/read")
def api_mark_notifications_read(
    req: MarkNotificationsReadReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.all:
        db.execute(
            update(UserNotification)
            .where(UserNotification.user_id == user.id, UserNotification.is_read.is_(False))
            .values(is_read=True)
        )
    elif req.ids:
        clean_ids = [int(i) for i in req.ids[:100]]
        db.execute(
            update(UserNotification)
            .where(UserNotification.user_id == user.id, UserNotification.id.in_(clean_ids))
            .values(is_read=True)
        )
    db.commit()
    unread = int(
        db.scalar(
            select(func.count(UserNotification.id)).where(
                UserNotification.user_id == user.id,
                UserNotification.is_read.is_(False),
            )
        )
        or 0
    )
    return {"ok": True, "unread_count": unread}


@router.get("/api/notifications/unsubscribe", response_class=HTMLResponse)
def api_unsubscribe_wish_email(
    uid: int,
    sig: str = "",
    db: Session = Depends(get_db),
):
    if not verify_unsub_sig(uid, sig):
        return HTMLResponse(
            "<!doctype html><html lang='zh-CN'><body style='background:#0A080C;color:#E8E2D6;font-family:sans-serif;padding:40px;text-align:center;'><h2>退订链接无效或已失效</h2><p>请确认链接完整，或登录站点在个人设置中调整通知偏好。</p></body></html>",
            status_code=400,
        )
    user = db.get(User, uid)
    if user is not None:
        user.email_notify_wish = False
        db.commit()
    brand = html.escape(server_config.settings.site_name or "PoE2 Lab · 流放实验室")
    return HTMLResponse(
        f"""<!doctype html>
<html lang="zh-CN">
<body style="margin:0;padding:48px 20px;background:#0A080C;color:#E8E2D6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="max-width:460px;margin:0 auto;background:#141118;border:1px solid rgba(216,168,90,0.42);border-radius:12px;padding:30px;text-align:center;">
    <div style="font-size:12px;letter-spacing:0.2em;color:#C89B54;margin-bottom:8px;">{brand}</div>
    <h2 style="margin:0 0 12px;color:#F2D296;">已退订许愿进展邮件通知</h2>
    <p style="margin:0 0 20px;font-size:14px;line-height:1.7;color:#C9C1B4;">你将不再收到功能许愿池的邮件播报。站内右上角小铃铛仍会继续记录采纳、上线与奖励通知。</p>
    <a href="/" style="display:inline-block;padding:10px 22px;background:#D8A85A;color:#141118;font-weight:700;border-radius:8px;text-decoration:none;">返回流放实验室</a>
  </div>
</body>
</html>"""
    )


@router.post("/api/notifications/{notif_id}/ack-popup")
def api_ack_notification_popup(
    notif_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.execute(
        select(UserNotification).where(
            UserNotification.id == notif_id,
            UserNotification.user_id == user.id,
        )
    ).scalar_one_or_none()
    if notif is None:
        raise HTTPException(status_code=404, detail="通知不存在")
    notif.popup_shown = True
    if notif.kind == "wish_voted_shipped":
        db.execute(
            update(UserNotification)
            .where(
                UserNotification.user_id == user.id,
                UserNotification.kind == "wish_voted_shipped",
                UserNotification.popup_shown.is_(False),
            )
            .values(popup_shown=True)
        )
    db.commit()
    return {"ok": True, "notifications": get_user_notification_summary(db, user.id)}


@router.post("/api/users/me/badge")
def api_equip_user_badge(
    req: EquipBadgeReq,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = (req.badge or "").strip()
    unlocked = parse_user_badges(user.badges_json)
    if code and code not in unlocked:
        raise HTTPException(status_code=400, detail="你尚未解锁该荣誉勋章")
    user.equipped_badge = code
    db.commit()
    return {
        "ok": True,
        "equipped_badge": code,
        "equipped_badge_label": badge_label(code),
        "equipped_badge_icon": badge_icon(code),
        "badges": unlocked,
    }


# ---------------------------------------------------------------------------
# 站长管理后台 API (/api/admin/wishes)
# ---------------------------------------------------------------------------
class AdminTriageReq(BaseModel):
    status: str | None = None
    target_version: str | None = Field(default=None, max_length=32)
    shipped_version: str | None = Field(default=None, max_length=32)
    add_to_credits: bool | None = None
    official_reply: str | None = Field(default=None, max_length=4000)
    internal_priority: str | None = Field(default=None, max_length=8)
    internal_effort: str | None = Field(default=None, max_length=8)
    priority_note: str | None = Field(default=None, max_length=600)
    reward_text_bonus: int | None = Field(default=None, ge=0, le=500)
    reward_vision_bonus: int | None = Field(default=None, ge=0, le=500)
    reward_badge: str | None = Field(default=None, max_length=32)
    reward_reason: str = Field(default="", max_length=200)
    reward_merged_authors: bool = False
    notify_voters: bool = True
    send_email: bool = False


class AdminMergeWishReq(BaseModel):
    target_wish_id: int
    note: str = Field(default="", max_length=600)


class AdminModerationReq(BaseModel):
    is_pinned: bool | None = None
    comments_locked: bool | None = None
    is_hidden: bool | None = None


class AdminOfficialWishReq(BaseModel):
    title: str = Field(..., min_length=4, max_length=120)
    content: str = Field(..., min_length=4, max_length=4000)
    category: str = Field(default="desktop_overlay", max_length=24)
    realm_scope: str = Field(default="both", max_length=16)
    status: str = Field(default="planned", max_length=20)
    target_version: str = Field(default="", max_length=32)
    is_pinned: bool = True


class AdminCommentModerationReq(BaseModel):
    is_hidden: bool | None = None
    is_pinned: bool | None = None


def _send_wish_email_bg(cfg: dict[str, Any], to_email: str, kwargs: dict[str, Any]) -> None:
    try:
        send_wish_milestone_email(cfg, to_email, **kwargs)
    except Exception as exc:
        logger.warning("发送许愿进展邮件失败 to=%s wish_id=%s err=%s", to_email, kwargs.get("wish_id"), exc)


def _batch_author_30d_bonus_and_emails(
    db: Session,
    author_ids: list[int],
) -> tuple[dict[int, tuple[int, int]], dict[int, tuple[str, bool]]]:
    if not author_ids:
        return {}, {}
    since_30d = utcnow() - timedelta(days=30)
    bonus_map: dict[int, tuple[int, int]] = {}
    for uid, t_sum, v_sum in db.execute(
        select(
            WishRewardLog.recipient_user_id,
            func.coalesce(func.sum(WishRewardLog.delta_text_quota), 0),
            func.coalesce(func.sum(WishRewardLog.delta_vision_quota), 0),
        )
        .where(
            WishRewardLog.recipient_user_id.in_(author_ids),
            WishRewardLog.created_at >= since_30d,
        )
        .group_by(WishRewardLog.recipient_user_id)
    ).all():
        bonus_map[int(uid)] = (int(t_sum or 0), int(v_sum or 0))

    email_map: dict[int, tuple[str, bool]] = {}
    for uid, email, notify_wish in db.execute(
        select(User.id, User.email, User.email_notify_wish).where(User.id.in_(author_ids))
    ).all():
        email_map[int(uid)] = ((email or "").strip(), bool(notify_wish))
    return bonus_map, email_map


@admin_router.get("/summary")
def admin_wishes_summary(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    status_rows = db.execute(
        select(Wish.status, func.count(Wish.id))
        .where(Wish.is_hidden.is_(False))
        .group_by(Wish.status)
    ).all()
    counts = {st: int(cnt or 0) for st, cnt in status_rows}
    hidden_count = int(db.scalar(select(func.count(Wish.id)).where(Wish.is_hidden.is_(True))) or 0)
    cutoff_7d = utcnow() - timedelta(days=7)
    pending_over_7d = int(
        db.scalar(
            select(func.count(Wish.id)).where(
                Wish.status == "pending",
                Wish.is_hidden.is_(False),
                Wish.created_at <= cutoff_7d,
            )
        )
        or 0
    )
    reward_totals = db.execute(
        select(
            func.coalesce(func.sum(WishRewardLog.delta_text_quota), 0),
            func.coalesce(func.sum(WishRewardLog.delta_vision_quota), 0),
        )
    ).one()
    cat_rows = db.execute(
        select(Wish.category, func.count(Wish.id))
        .where(Wish.is_hidden.is_(False), Wish.status != "merged")
        .group_by(Wish.category)
    ).all()
    return {
        "ok": True,
        "summary": {
            "total": sum(counts.values()),
            "pending": counts.get("pending", 0),
            "planned": counts.get("planned", 0),
            "in_progress": counts.get("in_progress", 0),
            "shipped": counts.get("shipped", 0),
            "declined": counts.get("declined", 0),
            "merged": counts.get("merged", 0),
            "hidden": hidden_count,
            "pending_over_7d": pending_over_7d,
            "total_reward_text_granted": int(reward_totals[0] or 0),
            "total_reward_vision_granted": int(reward_totals[1] or 0),
            "by_category": {c: int(n or 0) for c, n in cat_rows},
            "smtp_configured": is_smtp_configured(get_email_config(db)),
        },
    }


@admin_router.get("/export-changelog")
def admin_export_changelog(
    version: str = "",
    format: str = "qq",
    include_merged_credits: bool = True,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    fmt = (format or "qq").strip().lower()
    if fmt not in ("qq", "md", "bbs"):
        raise HTTPException(status_code=400, detail="format 必须是 qq / md / bbs")

    avail_rows = db.execute(
        select(Wish.shipped_version, func.max(Wish.shipped_at))
        .where(Wish.status == "shipped", Wish.is_hidden.is_(False), Wish.shipped_version != "")
        .group_by(Wish.shipped_version)
        .order_by(desc(func.max(Wish.shipped_at)))
    ).all()
    available_versions = [str(v) for v, _ in avail_rows if v]

    ver = (version or "").strip()
    if not ver and available_versions:
        ver = available_versions[0]

    stmt = select(Wish).where(Wish.status == "shipped", Wish.is_hidden.is_(False))
    if ver:
        stmt = stmt.where(Wish.shipped_version == ver)
    wishes = db.scalars(stmt.order_by(desc(Wish.vote_count), Wish.id.asc())).all()

    shipped_ids = [w.id for w in wishes]
    merged_children_map: dict[int, list[Wish]] = {}
    if include_merged_credits and shipped_ids:
        for ch in db.scalars(
            select(Wish)
            .where(
                Wish.merged_into_id.in_(shipped_ids),
                Wish.status == "merged",
                Wish.is_hidden.is_(False),
            )
            .order_by(Wish.id.asc())
        ).all():
            if ch.merged_into_id is not None:
                merged_children_map.setdefault(int(ch.merged_into_id), []).append(ch)

    credits: list[str] = []
    wish_credits_map: dict[int, list[str]] = {}
    for w in wishes:
        row_credits: list[str] = []
        if w.add_to_credits and not w.is_official_post and (w.author_name or "").strip():
            name = w.author_name.strip()
            row_credits.append(name)
            if name not in credits:
                credits.append(name)
        if include_merged_credits:
            for ch in merged_children_map.get(w.id, []):
                if ch.add_to_credits and not ch.is_official_post and (ch.author_name or "").strip():
                    cname = ch.author_name.strip()
                    if cname not in row_credits:
                        row_credits.append(cname)
                    if cname not in credits:
                        credits.append(cname)
        wish_credits_map[w.id] = row_credits

    ver_label = ver or "最新更新"
    brand = server_config.settings.site_name or "PoE2 Lab · 流放实验室"

    if fmt == "md":
        lines = [f"## {brand} {ver_label} 更新日志", ""]
        by_cat: dict[str, list[Wish]] = {}
        for w in wishes:
            by_cat.setdefault(WISH_CATEGORIES.get(w.category, w.category), []).append(w)
        for cat_label, group in by_cat.items():
            lines.append(f"### {cat_label}")
            for w in group:
                cr = wish_credits_map.get(w.id, [])
                cr_str = f"（感谢 {' '.join('@' + n for n in cr)}）" if cr else ""
                lines.append(f"- **#{w.id} {w.title}**（{w.vote_count} 票助力）{cr_str}")
                if (w.official_reply or "").strip():
                    lines.append(f"  - {w.official_reply.strip().splitlines()[0][:140]}")
            lines.append("")
        if credits:
            lines.append("### 社区共创致谢")
            lines.append("感谢以下流放者在「功能许愿池」的建言献策：" + "、".join(f"@{n}" for n in credits))
        text_out = "\n".join(lines).strip()
    elif fmt == "bbs":
        lines = [f"【{brand} {ver_label} 版本更新公告】", ""]
        for idx, w in enumerate(wishes, start=1):
            cat_label = WISH_CATEGORIES.get(w.category, w.category)
            cr = wish_credits_map.get(w.id, [])
            cr_str = f" [鸣谢: {', '.join('@' + n for n in cr)}]" if cr else ""
            lines.append(f"{idx}. [{cat_label}] {w.title}（许愿 #{w.id} · {w.vote_count} 票）{cr_str}")
        if credits:
            lines += ["", "【本期共创鸣谢名单】", " ".join(f"@{n}" for n in credits)]
        lines += ["", "欢迎在流放实验室「功能许愿池」继续提交新想法，采纳上线即赠永不过期 AI 加油包与共创勋章！"]
        text_out = "\n".join(lines).strip()
    else:  # qq
        lines = [f"🔥 【{brand} {ver_label} 更新上线！】", ""]
        for idx, w in enumerate(wishes, start=1):
            cat_label = WISH_CATEGORIES.get(w.category, w.category)
            cr = wish_credits_map.get(w.id, [])
            cr_str = f"（感谢 {' '.join('@' + n for n in cr)}）" if cr else ""
            lines.append(f"{idx}. 【{cat_label}】{w.title}（{w.vote_count}人助力）{cr_str}")
        if credits:
            lines += ["", "🏆 本期功能许愿池共创致谢：", " ".join(f"@{n}" for n in credits)]
        lines += ["", "💡 有想要的新功能或 Bug 反馈？欢迎到「功能许愿池」许愿，被采纳上线直接送永不过期 AI 加油包 + 专属勋章！"]
        text_out = "\n".join(lines).strip()

    return {
        "ok": True,
        "version": ver_label,
        "format": fmt,
        "wish_count": len(wishes),
        "credits": credits,
        "text": text_out,
        "available_versions": available_versions,
    }


@admin_router.post("/official")
def admin_create_official_wish(
    req: AdminOfficialWishReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cat = (req.category or "desktop_overlay").strip().lower()
    if cat not in WISH_CATEGORIES:
        raise HTTPException(status_code=400, detail="无效的分类")
    rl = (req.realm_scope or "both").strip().lower()
    if rl not in REALM_SCOPES:
        raise HTTPException(status_code=400, detail="无效的区服范围")
    st = (req.status or "planned").strip().lower()
    if st not in ("pending", "planned", "in_progress", "shipped"):
        raise HTTPException(status_code=400, detail="官方贴状态仅支持 pending / planned / in_progress / shipped")

    now = utcnow()
    wish = Wish(
        user_id=admin.id,
        author_name=admin.username,
        title=req.title.strip(),
        content=req.content.strip(),
        category=cat,
        realm_scope=rl,
        source_client="web",
        status=st,
        target_version=(req.target_version or "").strip()[:32],
        is_pinned=bool(req.is_pinned),
        is_official_post=True,
        add_to_credits=False,
        vote_count=1,
        reviewed_at=now,
        shipped_at=now if st == "shipped" else None,
    )
    db.add(wish)
    db.flush()
    db.add(WishVote(wish_id=wish.id, user_id=admin.id))
    db.commit()
    db.refresh(wish)

    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, [wish], admin)
    bonus_map, email_map = _batch_author_30d_bonus_and_emails(db, [admin.id])
    return {
        "ok": True,
        "wish": _serialize_admin_wish(
            wish,
            current_user=admin,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
            author_30d_bonus=bonus_map,
            author_email_map=email_map,
        ),
    }


@admin_router.patch("/comments/{comment_id}")
def admin_moderate_comment(
    comment_id: int,
    req: AdminCommentModerationReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    comment = db.get(WishComment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail="评论不存在")
    if req.is_hidden is not None:
        comment.is_hidden = bool(req.is_hidden)
    if req.is_pinned is not None:
        comment.is_pinned = bool(req.is_pinned)
    db.flush()
    wish = db.get(Wish, comment.wish_id)
    cnt = _recount_wish_comments(db, wish) if wish is not None else 0
    db.commit()
    return {
        "ok": True,
        "comment_id": comment.id,
        "is_hidden": bool(comment.is_hidden),
        "is_pinned": bool(comment.is_pinned),
        "comment_count": cnt,
    }


@admin_router.get("")
def admin_list_wishes(
    status: str = "all",
    category: str = "",
    priority: str = "",
    q: str = "",
    include_hidden: bool = True,
    include_merged: bool = False,
    sort: str = "pending_first",
    page: int = 1,
    page_size: int = 30,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    p = max(1, int(page or 1))
    ps = max(1, min(100, int(page_size or 30)))
    filters = []
    if not include_hidden:
        filters.append(Wish.is_hidden.is_(False))
    st = (status or "all").strip().lower()
    if st != "all" and st in WISH_STATUSES:
        filters.append(Wish.status == st)
    elif not include_merged:
        filters.append(Wish.status != "merged")

    cat = (category or "").strip().lower()
    if cat and cat in WISH_CATEGORIES:
        filters.append(Wish.category == cat)

    pri = (priority or "").strip().upper()
    if pri in ("P0", "P1", "P2", "P3"):
        filters.append(Wish.internal_priority == pri)

    q_clean = (q or "").strip()
    if q_clean:
        if q_clean.lstrip("#").isdigit():
            wid_q = int(q_clean.lstrip("#"))
            like = f"%{q_clean}%"
            filters.append((Wish.id == wid_q) | (Wish.title.ilike(like)) | (Wish.author_name.ilike(like)))
        else:
            like = f"%{q_clean}%"
            filters.append(
                (Wish.title.ilike(like))
                | (Wish.content.ilike(like))
                | (Wish.author_name.ilike(like))
                | (Wish.priority_note.ilike(like))
            )

    total = int(db.scalar(select(func.count(Wish.id)).where(*filters)) or 0)
    stmt = select(Wish).where(*filters)

    if sort == "votes":
        stmt = stmt.order_by(desc(Wish.vote_count), desc(Wish.id))
    elif sort == "new":
        stmt = stmt.order_by(desc(Wish.created_at), desc(Wish.id))
    elif sort == "updated":
        stmt = stmt.order_by(desc(Wish.updated_at), desc(Wish.id))
    else:  # pending_first
        st_rank = case(
            (Wish.status == "pending", 4),
            (Wish.status == "in_progress", 3),
            (Wish.status == "planned", 2),
            (Wish.status == "shipped", 1),
            else_=0,
        )
        stmt = stmt.order_by(desc(st_rank), desc(Wish.vote_count), desc(Wish.id))

    wishes = db.scalars(stmt.offset((p - 1) * ps).limit(ps)).all()
    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, list(wishes), admin)
    author_ids = list({w.user_id for w in wishes if w.user_id is not None})
    bonus_map, email_map = _batch_author_30d_bonus_and_emails(db, author_ids)

    items = [
        _serialize_admin_wish(
            w,
            current_user=admin,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
            author_30d_bonus=bonus_map,
            author_email_map=email_map,
        )
        for w in wishes
    ]
    return {
        "ok": True,
        "items": items,
        "total": total,
        "page": p,
        "page_size": ps,
        "has_more": (p * ps) < total,
    }


@admin_router.get("/{wish_id}")
def admin_get_wish_detail(
    wish_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    if wish is None:
        raise HTTPException(status_code=404, detail="许愿不存在")

    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, [wish], admin)
    aids = [wish.user_id] if wish.user_id is not None else []
    bonus_map, email_map = _batch_author_30d_bonus_and_emails(db, aids)

    logs = db.scalars(
        select(WishRewardLog)
        .where(WishRewardLog.wish_id == wish.id)
        .order_by(desc(WishRewardLog.id))
    ).all()
    rec_uids = list({l.recipient_user_id for l in logs})
    rec_names: dict[int, str] = {}
    if rec_uids:
        for uid, uname in db.execute(select(User.id, User.username).where(User.id.in_(rec_uids))).all():
            rec_names[int(uid)] = uname

    merged_children = db.scalars(
        select(Wish)
        .where(Wish.merged_into_id == wish.id, Wish.status == "merged")
        .order_by(desc(Wish.vote_count), desc(Wish.id))
    ).all()
    merged_into = None
    if wish.merged_into_id:
        tgt = db.get(Wish, wish.merged_into_id)
        if tgt:
            merged_into = {"id": tgt.id, "title": tgt.title, "status": tgt.status, "vote_count": tgt.vote_count}

    comments = db.scalars(
        select(WishComment)
        .where(WishComment.wish_id == wish.id)
        .order_by(WishComment.created_at.asc(), WishComment.id.asc())
    ).all()
    c_uids = list({c.user_id for c in comments if c.user_id is not None})
    c_badges: dict[int, str] = {}
    if c_uids:
        for uid, eq_b in db.execute(select(User.id, User.equipped_badge).where(User.id.in_(c_uids))).all():
            c_badges[int(uid)] = (eq_b or "").strip()

    b30 = bonus_map.get(wish.user_id, (0, 0)) if wish.user_id is not None else (0, 0)
    return {
        "ok": True,
        "wish": _serialize_admin_wish(
            wish,
            current_user=admin,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
            author_30d_bonus=bonus_map,
            author_email_map=email_map,
        ),
        "author_recent_30d_bonus": {"text": b30[0], "vision": b30[1]},
        "reward_logs": [
            {
                "id": l.id,
                "wish_id": l.wish_id,
                "recipient_user_id": l.recipient_user_id,
                "recipient_username": rec_names.get(l.recipient_user_id, ""),
                "delta_text_quota": int(l.delta_text_quota or 0),
                "delta_vision_quota": int(l.delta_vision_quota or 0),
                "badge_code": l.badge_code or "",
                "badge_label": badge_label(l.badge_code),
                "reason": l.reason or "",
                "operator_id": l.operator_id,
                "created_at": _iso_utc(l.created_at),
            }
            for l in logs
        ],
        "merged_children": [
            {
                "id": ch.id,
                "title": ch.title,
                "author_name": ch.author_name,
                "user_id": ch.user_id,
                "vote_count": int(ch.vote_count or 0),
                "add_to_credits": bool(ch.add_to_credits),
                "created_at": _iso_utc(ch.created_at),
            }
            for ch in merged_children
        ],
        "merged_into": merged_into,
        "comments": [_serialize_comment(c, c_badges, include_hidden_flag=True) for c in comments],
        "smtp_configured": is_smtp_configured(get_email_config(db)),
    }


@admin_router.post("/{wish_id}/triage")
def admin_triage_wish(
    wish_id: int,
    req: AdminTriageReq,
    background_tasks: BackgroundTasks,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    if wish is None:
        raise HTTPException(status_code=404, detail="许愿不存在")
    if wish.status == "merged":
        raise HTTPException(status_code=400, detail="已合并的许愿请前往主帖处理，或先取消合并")

    old_status = wish.status
    old_reply = wish.official_reply or ""
    now = utcnow()

    if req.status is not None:
        new_status = req.status.strip().lower()
        if new_status not in ("pending", "planned", "in_progress", "shipped", "declined"):
            raise HTTPException(status_code=400, detail="无效的许愿状态")
        wish.status = new_status

    if req.internal_priority is not None:
        pri = req.internal_priority.strip().upper()
        if pri not in INTERNAL_PRIORITIES:
            raise HTTPException(status_code=400, detail="内部优先级仅支持 P0 / P1 / P2 / P3 或空")
        wish.internal_priority = pri

    if req.internal_effort is not None:
        eff = req.internal_effort.strip().upper()
        if eff not in INTERNAL_EFFORTS:
            raise HTTPException(status_code=400, detail="内部工作量仅支持 S / M / L 或空")
        wish.internal_effort = eff

    if req.priority_note is not None:
        wish.priority_note = req.priority_note.strip()[:600]
    if req.target_version is not None:
        wish.target_version = req.target_version.strip()[:32]
    if req.shipped_version is not None:
        wish.shipped_version = req.shipped_version.strip()[:32]
    if req.add_to_credits is not None:
        wish.add_to_credits = bool(req.add_to_credits)
    if req.official_reply is not None:
        wish.official_reply = req.official_reply.strip()[:4000]

    if wish.status != "pending" and wish.reviewed_at is None:
        wish.reviewed_at = now
    if wish.status == "shipped" and wish.shipped_at is None:
        wish.shipped_at = now
    wish.updated_at = now

    # 1) 状态变化写系统动态时间线评论
    if wish.status != old_status:
        ver_note = ""
        if wish.status == "shipped" and wish.shipped_version:
            ver_note = f"（上线版本：{wish.shipped_version}）"
        elif wish.status in ("planned", "in_progress") and wish.target_version:
            ver_note = f"（计划版本：{wish.target_version}）"
        sys_txt = f"状态变更为「{WISH_STATUSES.get(wish.status, wish.status)}」{ver_note}"
        db.add(
            WishComment(
                wish_id=wish.id,
                user_id=admin.id,
                author_name="系统动态",
                is_official=False,
                is_system_event=True,
                intent_tag="system",
                content=sys_txt,
            )
        )

    db.flush()

    # 2) Target-Delta 幂等发放激励（永不双倍发放）
    cur_text_reward = int(wish.reward_text_bonus or 0)
    cur_vision_reward = int(wish.reward_vision_bonus or 0)
    target_text = int(req.reward_text_bonus) if req.reward_text_bonus is not None else cur_text_reward
    target_vision = int(req.reward_vision_bonus) if req.reward_vision_bonus is not None else cur_vision_reward
    target_badge = (req.reward_badge or "").strip() if req.reward_badge is not None else (wish.reward_badge or "")
    if target_badge and target_badge not in BADGE_CATALOG:
        raise HTTPException(status_code=400, detail=f"无效的勋章代码：{target_badge}")

    delta_text = max(0, target_text - cur_text_reward)
    delta_vision = max(0, target_vision - cur_vision_reward)
    badge_newly_added = False
    author: User | None = None

    if wish.user_id is not None:
        author = db.get(User, wish.user_id)
    if author is not None and (delta_text > 0 or delta_vision > 0 or (target_badge and target_badge != (wish.reward_badge or ""))):
        author = _lock_wallet(db, author.id)
        if delta_text > 0:
            author.bonus_text_quota = int(author.bonus_text_quota or 0) + delta_text
        if delta_vision > 0:
            author.bonus_vision_quota = int(author.bonus_vision_quota or 0) + delta_vision
        if target_badge:
            badge_newly_added = _unlock_user_badge(author, target_badge)
            wish.reward_badge = target_badge
        wish.reward_text_bonus = max(cur_text_reward, target_text)
        wish.reward_vision_bonus = max(cur_vision_reward, target_vision)
        if delta_text > 0 or delta_vision > 0 or badge_newly_added:
            wish.reward_granted_at = now
            reason = (req.reward_reason or "").strip() or f"许愿 #{wish.id}「{WISH_STATUSES.get(wish.status, wish.status)}」共创奖励"
            db.add(
                WishRewardLog(
                    wish_id=wish.id,
                    recipient_user_id=author.id,
                    delta_text_quota=delta_text,
                    delta_vision_quota=delta_vision,
                    badge_code=target_badge if badge_newly_added else "",
                    reason=reason[:200],
                    operator_id=admin.id,
                )
            )
    elif target_badge and wish.user_id is None:
        wish.reward_badge = target_badge

    # 3) 若上线且勾选 reward_merged_authors，给被合并子帖作者幂等发放 +10 文本答谢包
    merged_authors_rewarded = 0
    if req.reward_merged_authors and wish.status == "shipped":
        child_uids = list(
            {
                int(uid)
                for uid in db.scalars(
                    select(Wish.user_id).where(
                        Wish.merged_into_id == wish.id,
                        Wish.status == "merged",
                        Wish.user_id.is_not(None),
                    )
                ).all()
                if uid is not None and int(uid) != wish.user_id
            }
        )
        if child_uids:
            already_rewarded = set(
                db.scalars(
                    select(WishRewardLog.recipient_user_id).where(
                        WishRewardLog.wish_id == wish.id,
                        WishRewardLog.recipient_user_id.in_(child_uids),
                        WishRewardLog.delta_text_quota > 0,
                    )
                ).all()
            )
            for cuid in sorted(child_uids):
                if cuid in already_rewarded:
                    continue
                cu = _lock_wallet(db, cuid)
                if not cu.is_active:
                    continue
                cu.bonus_text_quota = int(cu.bonus_text_quota or 0) + MERGED_AUTHOR_SHIPPED_TEXT_BONUS
                db.add(
                    WishRewardLog(
                        wish_id=wish.id,
                        recipient_user_id=cu.id,
                        delta_text_quota=MERGED_AUTHOR_SHIPPED_TEXT_BONUS,
                        delta_vision_quota=0,
                        badge_code="",
                        reason=f"合并许愿 #{wish.id} 上线答谢",
                        operator_id=admin.id,
                    )
                )
                _create_notif_once(
                    db,
                    user_id=cu.id,
                    kind="wish_reward",
                    title=f"你参与建言的许愿 #{wish.id} 已上线！",
                    body=f"感谢共同提出好想法，已为你发放 +{MERGED_AUTHOR_SHIPPED_TEXT_BONUS} 次永不过期 AI 文本加油包！",
                    link=f"/#wishlist:{wish.id}",
                    wish_id=wish.id,
                    ref_id=f"wish:{wish.id}:merged_reward:{cu.id}",
                    meta={
                        "wish_title": wish.title,
                        "version": wish.shipped_version,
                        "reward_text": MERGED_AUTHOR_SHIPPED_TEXT_BONUS,
                        "reward_vision": 0,
                    },
                    popup_shown=False,
                )
                merged_authors_rewarded += 1

    # 4) 上线时自动检查投票者是否达成「热心助力官 (catalyst)」勋章（助力满 5 条已上线许愿）
    catalyst_unlocked_uids: list[int] = []
    if wish.status == "shipped":
        voter_ids = list(
            set(db.scalars(select(WishVote.user_id).where(WishVote.wish_id == wish.id)).all())
        )
        if voter_ids:
            shipped_counts = db.execute(
                select(WishVote.user_id, func.count(func.distinct(WishVote.wish_id)))
                .join(Wish, Wish.id == WishVote.wish_id)
                .where(
                    WishVote.user_id.in_(voter_ids),
                    Wish.status == "shipped",
                    Wish.is_hidden.is_(False),
                )
                .group_by(WishVote.user_id)
            ).all()
            qual_uids = [int(uid) for uid, cnt in shipped_counts if int(cnt or 0) >= CATALYST_SHIPPED_VOTES_THRESHOLD]
            if qual_uids:
                for q_user in db.scalars(select(User).where(User.id.in_(qual_uids), User.is_active.is_(True))).all():
                    if _unlock_user_badge(q_user, "catalyst"):
                        catalyst_unlocked_uids.append(q_user.id)
                        db.add(
                            WishRewardLog(
                                wish_id=wish.id,
                                recipient_user_id=q_user.id,
                                delta_text_quota=0,
                                delta_vision_quota=0,
                                badge_code="catalyst",
                                reason=f"累计助力 {CATALYST_SHIPPED_VOTES_THRESHOLD} 条许愿上线，自动解锁热心助力官勋章",
                                operator_id=admin.id,
                            )
                        )
                        _create_notif_once(
                            db,
                            user_id=q_user.id,
                            kind="wish_reward",
                            title="解锁新勋章：热心助力官！",
                            body=f"你助力的许愿已累计上线满 {CATALYST_SHIPPED_VOTES_THRESHOLD} 条，专属荣誉勋章「热心助力官」已解锁！",
                            link=f"/#wishlist:{wish.id}",
                            wish_id=wish.id,
                            ref_id=f"badge:catalyst:{q_user.id}",
                            meta={"badge_code": "catalyst", "badge_label": BADGE_CATALOG["catalyst"], "wish_title": wish.title},
                            popup_shown=False,
                        )

    # 5) 幂等站内通知扇出（作者 + 上线投票助力者）
    reward_parts: list[str] = []
    if delta_text > 0:
        reward_parts.append(f"+{delta_text} 次 AI 构筑/做装加油包")
    if delta_vision > 0:
        reward_parts.append(f"+{delta_vision} 次 AI 视觉识图加油包")
    reward_summary_txt = "、".join(reward_parts)
    granted_badge_label = badge_label(target_badge) if badge_newly_added else ""

    if author is not None and author.is_active:
        author_meta = {
            "wish_title": wish.title,
            "status": wish.status,
            "version": wish.shipped_version if wish.status == "shipped" else wish.target_version,
            "official_reply": wish.official_reply,
            "reward_text": delta_text,
            "reward_vision": delta_vision,
            "total_reward_text": int(wish.reward_text_bonus or 0),
            "total_reward_vision": int(wish.reward_vision_bonus or 0),
            "badge_code": target_badge if badge_newly_added else "",
            "badge_label": granted_badge_label,
        }
        has_new_reward = delta_text > 0 or delta_vision > 0 or badge_newly_added
        if wish.status == "shipped" and old_status != "shipped":
            ver_s = f"（{wish.shipped_version}）" if wish.shipped_version else ""
            body_parts = [f"你提出的许愿「{wish.title}」已正式上线{ver_s}！"]
            if reward_summary_txt:
                body_parts.append(f"永不过期奖励已到账：{reward_summary_txt}")
            if granted_badge_label:
                body_parts.append(f"荣誉勋章解锁：{granted_badge_label}")
            if wish.official_reply:
                body_parts.append(f"官方回复：{wish.official_reply[:160]}")
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_shipped",
                title=f"你的许愿 #{wish.id} 已正式上线！",
                body=" · ".join(body_parts),
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:shipped",
                meta=author_meta,
                popup_shown=False,
            )
        elif wish.status == "planned" and old_status != "planned":
            ver_s = f"（计划版本：{wish.target_version}）" if wish.target_version else ""
            body_parts = [f"恭喜！你的许愿「{wish.title}」已被官方采纳进入排期{ver_s}！"]
            if reward_summary_txt:
                body_parts.append(f"永不过期奖励已到账：{reward_summary_txt}")
            if granted_badge_label:
                body_parts.append(f"荣誉勋章解锁：{granted_badge_label}")
            if wish.official_reply:
                body_parts.append(f"官方回复：{wish.official_reply[:160]}")
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_adopted",
                title=f"你的许愿 #{wish.id} 已被官方采纳！",
                body=" · ".join(body_parts),
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:planned",
                meta=author_meta,
                popup_shown=False,
            )
        elif has_new_reward:
            body_parts = [f"你在许愿 #{wish.id}「{wish.title}」获得新共创奖励！"]
            if reward_summary_txt:
                body_parts.append(f"永不过期加油包：{reward_summary_txt}")
            if granted_badge_label:
                body_parts.append(f"荣誉勋章：{granted_badge_label}")
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_reward",
                title=f"收到许愿 #{wish.id} 共创奖励！",
                body=" · ".join(body_parts),
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:reward:{wish.reward_text_bonus}:{wish.reward_vision_bonus}:{wish.reward_badge}",
                meta=author_meta,
                popup_shown=False,
            )
        elif wish.status == "in_progress" and old_status != "in_progress":
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_in_progress",
                title=f"你的许愿 #{wish.id} 已进入开发中",
                body=f"「{wish.title}」正在紧张开发中！" + (f" 官方说明：{wish.official_reply[:160]}" if wish.official_reply else ""),
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:in_progress",
                meta=author_meta,
                popup_shown=True,
            )
        elif wish.status == "declined" and old_status != "declined":
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_declined",
                title=f"关于你的许愿 #{wish.id} 评估说明",
                body=f"「{wish.title}」暂未纳入当前排期。" + (f" 官方说明：{wish.official_reply[:180]}" if wish.official_reply else ""),
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:declined",
                meta=author_meta,
                popup_shown=True,
            )
        elif wish.official_reply and wish.official_reply != old_reply:
            rep_hash = hashlib.sha1(wish.official_reply.encode("utf-8")).hexdigest()[:12]
            _create_notif_once(
                db,
                user_id=author.id,
                kind="wish_official_reply",
                title=f"官方更新了许愿 #{wish.id} 的回复",
                body=wish.official_reply[:240],
                link=f"/#wishlist:{wish.id}",
                wish_id=wish.id,
                ref_id=f"wish:{wish.id}:reply:{rep_hash}",
                meta=author_meta,
                popup_shown=True,
            )

    voters_notified = 0
    if req.notify_voters and wish.status == "shipped":
        voter_uids = [
            int(uid)
            for uid in set(
                db.scalars(
                    select(WishVote.user_id)
                    .join(User, User.id == WishVote.user_id)
                    .where(WishVote.wish_id == wish.id, User.is_active.is_(True))
                ).all()
            )
            if int(uid) != wish.user_id
        ]
        if voter_uids:
            ref_voted = f"wish:{wish.id}:voted_shipped"
            existing_voter_notifs = set(
                db.scalars(
                    select(UserNotification.user_id).where(
                        UserNotification.ref_id == ref_voted,
                        UserNotification.user_id.in_(voter_uids),
                    )
                ).all()
            )
            ver_s = f"（{wish.shipped_version}）" if wish.shipped_version else ""
            meta_json = json.dumps(
                {"wish_title": wish.title, "version": wish.shipped_version},
                ensure_ascii=False,
            )
            new_notifs = []
            for vuid in voter_uids:
                if vuid in existing_voter_notifs:
                    continue
                new_notifs.append(
                    UserNotification(
                        user_id=vuid,
                        kind="wish_voted_shipped",
                        title=f"你助力的许愿 #{wish.id} 已上线！",
                        body=f"「{wish.title}」已随版本上线{ver_s}，快去体验吧！",
                        link=f"/#wishlist:{wish.id}",
                        wish_id=wish.id,
                        ref_id=ref_voted,
                        meta_json=meta_json,
                        is_read=False,
                        popup_shown=False,
                    )
                )
            if new_notifs:
                db.add_all(new_notifs)
                voters_notified = len(new_notifs)

    db.commit()

    # 6) 可选异步邮件播报（SMTP 未配置、用户退订或超过每日 2 封上限时安全跳过）
    email_queued = False
    if req.send_email and author is not None and author.is_active and (author.email or "").strip() and author.email_notify_wish:
        email_cfg = get_email_config(db)
        if is_smtp_configured(email_cfg) and _try_consume_daily_wish_email_quota(author.id):
            base_url = str(request.base_url).rstrip("/")
            wish_url = f"{base_url}/#wishlist:{wish.id}"
            unsub_url = f"{base_url}/api/notifications/unsubscribe?uid={author.id}&sig={make_unsub_sig(author.id)}"
            milestone_label = WISH_STATUSES.get(wish.status, wish.status)
            ver_for_mail = wish.shipped_version if wish.status == "shipped" else wish.target_version
            background_tasks.add_task(
                _send_wish_email_bg,
                email_cfg,
                author.email.strip(),
                {
                    "username": author.username,
                    "wish_id": wish.id,
                    "wish_title": wish.title,
                    "milestone_label": milestone_label,
                    "version": ver_for_mail,
                    "official_reply": wish.official_reply,
                    "reward_summary": reward_summary_txt,
                    "badge_label": granted_badge_label,
                    "wish_url": wish_url,
                    "unsub_url": unsub_url,
                },
            )
            email_queued = True

    voted_set, author_badges, author_adopted = _batch_enrich_wishes(db, [wish], admin)
    aids = [wish.user_id] if wish.user_id is not None else []
    bonus_map, email_map = _batch_author_30d_bonus_and_emails(db, aids)
    return {
        "ok": True,
        "wish": _serialize_admin_wish(
            wish,
            current_user=admin,
            voted_set=voted_set,
            author_badges=author_badges,
            author_adopted=author_adopted,
            author_30d_bonus=bonus_map,
            author_email_map=email_map,
        ),
        "reward_delta": {
            "text": delta_text,
            "vision": delta_vision,
            "badge_unlocked": target_badge if badge_newly_added else "",
            "merged_authors_rewarded": merged_authors_rewarded,
            "catalyst_unlocked_count": len(catalyst_unlocked_uids),
        },
        "voters_notified": voters_notified,
        "email_queued": email_queued,
    }


@admin_router.get("/{wish_id}/similar")
def admin_similar_merge_candidates(
    wish_id: int,
    q: str = "",
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    source = db.get(Wish, wish_id)
    if source is None:
        raise HTTPException(status_code=404, detail="许愿不存在")

    q_clean = (q or "").strip()
    exact_id: int | None = None
    if q_clean and q_clean.lstrip("#").isdigit():
        exact_id = int(q_clean.lstrip("#"))

    query_text = q_clean if q_clean else f"{source.title} {(source.content or '')[:180]}"
    q_tokens = _tokenize_similarity(query_text)

    candidates = db.scalars(
        select(Wish)
        .where(
            Wish.id != source.id,
            Wish.is_hidden.is_(False),
            Wish.status != "merged",
        )
        .order_by(desc(Wish.vote_count), desc(Wish.id))
        .limit(400)
    ).all()

    scored: list[tuple[float, Wish]] = []
    for cand in candidates:
        if exact_id is not None and cand.id == exact_id:
            scored.append((10.0, cand))
            continue
        sc = _similarity_score(query_text, q_tokens, source.category, cand)
        if sc > 0:
            scored.append((sc, cand))
    scored.sort(key=lambda x: (x[0], x[1].vote_count, x[1].id), reverse=True)
    top8 = scored[:8]

    source_voters = set(db.scalars(select(WishVote.user_id).where(WishVote.wish_id == source.id)).all())
    cand_ids = [c.id for _, c in top8]
    cand_voters_map: dict[int, set[int]] = {cid: set() for cid in cand_ids}
    if cand_ids:
        for wid, uid in db.execute(
            select(WishVote.wish_id, WishVote.user_id).where(WishVote.wish_id.in_(cand_ids))
        ).all():
            cand_voters_map.setdefault(int(wid), set()).add(int(uid))

    items = []
    for sc, cand in top8:
        t_voters = cand_voters_map.get(cand.id, set())
        net_new = len(source_voters - t_voters)
        overlap = len(source_voters & t_voters)
        items.append(
            {
                "id": cand.id,
                "title": cand.title,
                "author_name": cand.author_name,
                "category": cand.category,
                "category_label": WISH_CATEGORIES.get(cand.category, cand.category),
                "status": cand.status,
                "status_label": WISH_STATUSES.get(cand.status, cand.status),
                "vote_count": int(cand.vote_count or 0),
                "net_new_votes": net_new,
                "overlap_votes": overlap,
                "projected_vote_count": int(cand.vote_count or 0) + net_new,
                "score": sc,
            }
        )
    return {
        "ok": True,
        "source_vote_count": len(source_voters),
        "items": items,
    }


@admin_router.post("/{wish_id}/merge")
def admin_merge_wish(
    wish_id: int,
    req: AdminMergeWishReq,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target_id = int(req.target_wish_id)
    if wish_id == target_id:
        raise HTTPException(status_code=400, detail="不能将许愿合并到自身")

    locked = _lock_wishes_sorted(db, [wish_id, target_id])
    source = locked.get(wish_id)
    target = locked.get(target_id)
    if source is None or target is None:
        raise HTTPException(status_code=404, detail="源许愿或目标主帖不存在")
    if source.status == "merged":
        raise HTTPException(status_code=400, detail="源许愿已经处于已合并状态")
    if target.status == "merged":
        raise HTTPException(status_code=400, detail="目标许愿本身已被合并，请直接合并到最终主帖")
    if int(source.merged_count or 0) > 0:
        raise HTTPException(status_code=400, detail="源许愿已有合并子帖，请反向合并或先取消子帖合并")

    # 防环检测
    seen_ids = {source.id}
    cur: Wish | None = target
    while cur is not None and cur.merged_into_id is not None:
        if cur.merged_into_id in seen_ids:
            raise HTTPException(status_code=400, detail="检测到合并循环引用，操作已拒绝")
        seen_ids.add(cur.merged_into_id)
        cur = db.get(Wish, cur.merged_into_id)

    source_voter_ids = list(
        set(db.scalars(select(WishVote.user_id).where(WishVote.wish_id == source.id)).all())
    )
    target_voter_ids = set(
        db.scalars(select(WishVote.user_id).where(WishVote.wish_id == target.id)).all()
    )

    migrated_votes = 0
    for uid in source_voter_ids:
        if uid not in target_voter_ids:
            db.add(WishVote(wish_id=target.id, user_id=uid, migrated_from_wish_id=source.id))
            migrated_votes += 1

    now = utcnow()
    source.status = "merged"
    source.merged_into_id = target.id
    source.comments_locked = True
    source.reviewed_at = source.reviewed_at or now
    source.updated_at = now
    note_extra = f"（备注：{req.note.strip()}）" if (req.note or "").strip() else ""
    source.official_reply = (
        f"感谢你的好建议！你的提案与主帖 #{target.id}「{target.title}」方向一致，"
        f"已合并集中票数共同推进（净迁移 {migrated_votes} 票助力），欢迎前往主帖继续关注后续进度！{note_extra}"
    )

    db.flush()
    target_votes = _recount_wish_votes(db, target)
    target_merged_cnt = _recount_merged_children(db, target)
    target.updated_at = now

    db.add(
        WishComment(
            wish_id=source.id,
            user_id=admin.id,
            author_name="系统动态",
            is_official=False,
            is_system_event=True,
            intent_tag="system",
            content=f"已合并至主帖 #{target.id}「{target.title}」（净迁移 {migrated_votes} 票）",
        )
    )
    db.add(
        WishComment(
            wish_id=target.id,
            user_id=admin.id,
            author_name="系统动态",
            is_official=False,
            is_system_event=True,
            intent_tag="system",
            content=f"合并了同类许愿 #{source.id}「{source.title}」（净增 {migrated_votes} 票助力）",
        )
    )

    if source.user_id is not None and source.user_id != target.user_id:
        _create_notif_once(
            db,
            user_id=source.user_id,
            kind="wish_merged",
            title=f"你的许愿 #{source.id} 已并入主帖 #{target.id}",
            body=f"你的提案「{source.title}」已与高票主帖「{target.title}」合并集中推进，点击前往主帖追踪排期！",
            link=f"/#wishlist:{target.id}",
            wish_id=target.id,
            ref_id=f"wish:{source.id}:merged:{target.id}",
            meta={"source_wish_id": source.id, "target_wish_id": target.id, "target_title": target.title},
            popup_shown=True,
        )

    db.commit()
    return {
        "ok": True,
        "source_wish_id": source.id,
        "target_wish_id": target.id,
        "migrated_votes": migrated_votes,
        "target_vote_count": target_votes,
        "target_merged_count": target_merged_cnt,
    }


@admin_router.post("/{wish_id}/unmerge")
def admin_unmerge_wish(
    wish_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    src_peek = db.get(Wish, wish_id)
    if src_peek is None:
        raise HTTPException(status_code=404, detail="许愿不存在")
    if src_peek.status != "merged" or src_peek.merged_into_id is None:
        raise HTTPException(status_code=400, detail="该许愿未处于已合并状态")

    target_id = int(src_peek.merged_into_id)
    locked = _lock_wishes_sorted(db, [wish_id, target_id])
    source = locked.get(wish_id)
    target = locked.get(target_id)
    if source is None:
        raise HTTPException(status_code=404, detail="许愿不存在")

    del_res = db.execute(
        delete(WishVote).where(
            WishVote.wish_id == target_id,
            WishVote.migrated_from_wish_id == source.id,
        )
    )
    rolled_back_votes = int(del_res.rowcount or 0)

    now = utcnow()
    source.status = "pending"
    source.merged_into_id = None
    source.comments_locked = False
    source.updated_at = now
    db.flush()

    src_votes = _recount_wish_votes(db, source)
    tgt_votes = 0
    tgt_merged = 0
    if target is not None:
        tgt_votes = _recount_wish_votes(db, target)
        tgt_merged = _recount_merged_children(db, target)
        target.updated_at = now

    db.add(
        WishComment(
            wish_id=source.id,
            user_id=admin.id,
            author_name="系统动态",
            is_official=False,
            is_system_event=True,
            intent_tag="system",
            content=f"已取消合并，状态恢复为「待评估」（已从原主帖 #{target_id} 精准回退 {rolled_back_votes} 票）",
        )
    )
    db.commit()
    return {
        "ok": True,
        "wish_id": source.id,
        "former_target_id": target_id,
        "rolled_back_votes": rolled_back_votes,
        "source_vote_count": src_votes,
        "target_vote_count": tgt_votes,
        "target_merged_count": tgt_merged,
    }


@admin_router.patch("/{wish_id}/moderation")
def admin_moderate_wish(
    wish_id: int,
    req: AdminModerationReq,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    if wish is None:
        raise HTTPException(status_code=404, detail="许愿不存在")
    if req.is_pinned is not None:
        wish.is_pinned = bool(req.is_pinned)
    if req.comments_locked is not None:
        wish.comments_locked = bool(req.comments_locked)
    if req.is_hidden is not None:
        wish.is_hidden = bool(req.is_hidden)
    wish.updated_at = utcnow()
    db.commit()
    return {
        "ok": True,
        "wish_id": wish.id,
        "is_pinned": bool(wish.is_pinned),
        "comments_locked": bool(wish.comments_locked),
        "is_hidden": bool(wish.is_hidden),
    }


@admin_router.delete("/{wish_id}")
def admin_delete_wish(
    wish_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    wish = db.get(Wish, wish_id)
    if wish is None:
        raise HTTPException(status_code=404, detail="许愿不存在")
    parent_id = wish.merged_into_id
    if parent_id is not None:
        db.execute(
            delete(WishVote).where(
                WishVote.wish_id == parent_id,
                WishVote.migrated_from_wish_id == wish.id,
            )
        )
    db.delete(wish)
    db.flush()
    if parent_id is not None:
        parent = db.get(Wish, parent_id)
        if parent is not None:
            _recount_wish_votes(db, parent)
            _recount_merged_children(db, parent)
    db.commit()
    return {"ok": True, "deleted_id": wish_id}
