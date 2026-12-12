"""密码哈希、JWT 鉴权与轻量内置 SVG 图形验证码。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import random
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from server.config import settings
from server.database import get_db
from server.models import User

COOKIE_NAME = "p2f_token"


# ---------------------------------------------------------------------------
# 密码哈希（Python 标准库 scrypt，零 C 依赖兼容性风险）
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(dk).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 3 or parts[0] != "scrypt":
            return False
        salt = base64.b64decode(parts[1].encode("ascii"))
        expected = base64.b64decode(parts[2].encode("ascii"))
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# JWT 签发与校验
# ---------------------------------------------------------------------------
def create_access_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.jwt_expire_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def _extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        tok = auth_header[7:].strip()
        if tok:
            return tok
    cookie_tok = request.cookies.get(COOKIE_NAME)
    if cookie_tok:
        return cookie_tok.strip()
    return None


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = _extract_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = db.get(User, user_id)
    if not user or not user.is_active:
        return None
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录账号",
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return user


# ---------------------------------------------------------------------------
# 轻量纯后端 SVG 算术验证码（零第三方图片库依赖）
# ---------------------------------------------------------------------------
class CaptchaStore:
    def __init__(self, ttl_sec: int = 300, max_items: int = 5000):
        self._lock = threading.Lock()
        self._items: dict[str, tuple[str, float]] = {}
        self._ttl = ttl_sec
        self._max_items = max_items

    def _cleanup(self, now: float) -> None:
        expired = [k for k, (_, exp) in self._items.items() if exp <= now]
        for k in expired:
            self._items.pop(k, None)
        if len(self._items) > self._max_items:
            for k in list(self._items.keys())[: len(self._items) - self._max_items]:
                self._items.pop(k, None)

    def create(self) -> tuple[str, str]:
        a = random.randint(2, 19)
        b = random.randint(1, 15)
        op = random.choice(["+", "-"])
        if op == "-" and a < b:
            a, b = b, a
        ans = str(a + b if op == "+" else a - b)
        expr = f"{a} {op} {b} = ?"
        cid = secrets.token_urlsafe(12)
        now = time.time()
        with self._lock:
            self._cleanup(now)
            self._items[cid] = (ans, now + self._ttl)

        # 生成暗黑铸铁风格 SVG
        lines = []
        for _ in range(4):
            x1, y1 = random.randint(0, 120), random.randint(0, 40)
            x2, y2 = random.randint(0, 120), random.randint(0, 40)
            lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#C29B61" stroke-opacity="0.22" stroke-width="1"/>'
            )
        rot = random.randint(-5, 5)
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="40" viewBox="0 0 128 40">'
            '<rect width="128" height="40" rx="6" fill="#111214" stroke="#272B33"/>'
            + "".join(lines)
            + f'<text x="64" y="26" text-anchor="middle" fill="#ECEEF2" font-family="JetBrains Mono, monospace" '
            f'font-size="17" font-weight="600" transform="rotate({rot} 64 20)">{expr}</text>'
            "</svg>"
        )
        return cid, svg

    def verify(self, captcha_id: str, answer: str) -> bool:
        cid = (captcha_id or "").strip()
        ans = (answer or "").strip()
        if not cid or not ans:
            return False
        now = time.time()
        with self._lock:
            item = self._items.pop(cid, None)
        if not item:
            return False
        expected, exp = item
        return exp > now and hmac.compare_digest(ans, expected)


captcha_store = CaptchaStore()


def get_client_ip(request: Request) -> str:
    xff = request.headers.get("X-Forwarded-For")
    if xff:
        return xff.split(",")[0].strip()[:64]
    xri = request.headers.get("X-Real-IP")
    if xri:
        return xri.strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]
