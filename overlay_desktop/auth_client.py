"""流放实验室桌面悬浮助手 · 网页账号登录与每日免费 AI 额度同步客户端 (v1.3.0).

直接复用流放实验室网页版 (poe2lab.cc) 账号体系：
- POST /api/auth/login  -> 获取短期签名 JWT Token（本机仅保存令牌，绝不保存明文密码！）
- GET  /api/auth/me     -> 校验登录态并实时同步当前账号与今日免费 AI 次数额度
- POST /api/auth/logout -> 退出登录并清除本机令牌
"""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from typing import Any

from config_store import APP_VERSION, ConfigStore
try:
    from ssl_helper import create_ssl_context, format_ssl_network_error
except Exception:
    def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
        return ssl.create_default_context()

    def format_ssl_network_error(exc: Any, prefix: str = "网络连接失败") -> str:  # type: ignore[misc]
        return f"{prefix}：{str(exc)[:120]}"


class AuthClient:
    """桌面端账号鉴权与额度状态客户端。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self._state: dict[str, Any] = self._build_empty_state(checked=False)

    @staticmethod
    def _normalize_notifications(raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            return {"unread_count": 0, "celebration": None}
        cel = raw.get("celebration")
        try:
            unread = max(0, int(raw.get("unread_count") or 0))
        except Exception:
            unread = 0
        return {
            "unread_count": unread,
            "celebration": dict(cel) if isinstance(cel, dict) else None,
        }

    @staticmethod
    def _normalize_user(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            return None
        user = dict(raw)
        try:
            user["bonus_text_quota"] = max(0, int(user.get("bonus_text_quota") or 0))
        except Exception:
            user["bonus_text_quota"] = 0
        try:
            user["bonus_vision_quota"] = max(0, int(user.get("bonus_vision_quota") or 0))
        except Exception:
            user["bonus_vision_quota"] = 0
        badges = user.get("badges")
        user["badges"] = list(badges) if isinstance(badges, list) else []
        user["equipped_badge"] = str(user.get("equipped_badge") or "")
        user["equipped_badge_label"] = str(user.get("equipped_badge_label") or "")
        return user

    @staticmethod
    def _normalize_quota(raw: Any, bonus_text_fallback: int = 0) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            return None
        quota = dict(raw)
        try:
            bonus_rem = max(0, int(quota.get("bonus_remaining") if quota.get("bonus_remaining") is not None else bonus_text_fallback))
        except Exception:
            bonus_rem = max(0, int(bonus_text_fallback or 0))
        quota["bonus_remaining"] = bonus_rem
        if "total_available" not in quota or quota.get("total_available") is None:
            rem_today = quota.get("remaining_today")
            if isinstance(rem_today, (int, float)):
                quota["total_available"] = max(0, int(rem_today)) + bonus_rem
        return quota

    def _build_empty_state(self, *, checked: bool = True, ok: bool | None = None) -> dict[str, Any]:
        st: dict[str, Any] = {
            "authenticated": False,
            "logged_in": False,
            "user": None,
            "quota": None,
            "notifications": {"unread_count": 0, "celebration": None},
            "bonus_text_quota": 0,
            "bonus_vision_quota": 0,
            "badges": [],
            "equipped_badge": "",
            "equipped_badge_label": "",
            "checked": checked,
        }
        if ok is not None:
            st["ok"] = ok
        return st

    def _build_authed_state(
        self,
        user_raw: Any,
        quota_raw: Any = None,
        notifications_raw: Any = None,
    ) -> dict[str, Any]:
        user = self._normalize_user(user_raw)
        bonus_text = int((user or {}).get("bonus_text_quota") or 0)
        bonus_vision = int((user or {}).get("bonus_vision_quota") or 0)
        quota = self._normalize_quota(quota_raw, bonus_text_fallback=bonus_text)
        notifications = self._normalize_notifications(notifications_raw)
        return {
            "ok": True,
            "authenticated": bool(user),
            "logged_in": bool(user),
            "user": user,
            "quota": quota,
            "notifications": notifications,
            "bonus_text_quota": bonus_text,
            "bonus_vision_quota": bonus_vision,
            "badges": list((user or {}).get("badges") or []),
            "equipped_badge": str((user or {}).get("equipped_badge") or ""),
            "equipped_badge_label": str((user or {}).get("equipped_badge_label") or ""),
            "checked": True,
        }

    def update_cached_notifications(
        self,
        *,
        unread_count: int | None = None,
        clear_celebration_id: int | None = None,
    ) -> dict[str, Any]:
        notif = self._normalize_notifications(self._state.get("notifications"))
        if unread_count is not None:
            try:
                notif["unread_count"] = max(0, int(unread_count))
            except Exception:
                pass
        if clear_celebration_id is not None and isinstance(notif.get("celebration"), dict):
            try:
                if int(notif["celebration"].get("id") or 0) == int(clear_celebration_id):
                    notif["celebration"] = None
            except Exception:
                notif["celebration"] = None
        self._state["notifications"] = notif
        return dict(self._state)

    def _base_url(self) -> str:
        return (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")

    def _request_json(
        self,
        path: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        token: str = "",
        timeout: float = 12.0,
    ) -> tuple[int, dict[str, Any], str]:
        url = f"{self._base_url()}{path}"
        headers = {
            "User-Agent": f"PoE2LabOverlay/{APP_VERSION}",
            "Accept": "application/json",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        ctx = create_ssl_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, json.loads(raw) if raw.strip() else {}, ""
        except urllib.error.HTTPError as he:
            raw = ""
            try:
                raw = he.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
            except Exception:
                parsed = {}
            detail = str(parsed.get("detail") or parsed.get("error") or f"HTTP {he.code}")
            return he.code, parsed, detail
        except Exception as exc:
            return 0, {}, format_ssl_network_error(exc, "网络连接失败")

    def get_cached_state(self) -> dict[str, Any]:
        return dict(self._state)

    def refresh_me(self) -> dict[str, Any]:
        """校验本机保存的 JWT 令牌并同步账号信息、今日 AI 剩余次数、加油包、勋章与许愿通知。"""
        tok = str(self.cfg.get("auth_token") or "").strip()
        code, data, err = self._request_json("/api/auth/me", method="GET", token=tok)
        if code == 200 and isinstance(data, dict):
            authed = bool(data.get("authenticated"))
            user_raw = data.get("user") if authed else None
            quota_raw = data.get("quota")
            notif_raw = data.get("notifications") if authed else None
            if tok and not authed:
                # 令牌已过期或改密失效，自动清理本地陈旧令牌
                self.cfg.update({"auth_token": "", "auth_username": ""})
            elif authed and isinstance(user_raw, dict):
                uname = str(user_raw.get("username") or "")
                if uname and uname != self.cfg.get("auth_username"):
                    self.cfg.update({"auth_username": uname})
            if authed and isinstance(user_raw, dict):
                self._state = self._build_authed_state(user_raw, quota_raw, notif_raw)
            else:
                st = self._build_empty_state(checked=True, ok=True)
                st["quota"] = self._normalize_quota(quota_raw)
                self._state = st
            return dict(self._state)
        return {
            **self._state,
            "ok": False,
            "error": err or "无法同步账号状态",
        }

    def login(self, username: str, password: str) -> dict[str, Any]:
        ident = (username or "").strip()
        pwd = str(password or "")
        if not ident or not pwd:
            return {"ok": False, "error": "请输入流放实验室网页版用户名（或邮箱）与密码"}

        code, data, err = self._request_json(
            "/api/auth/login",
            method="POST",
            body={"username": ident, "password": pwd},
        )
        if code == 200 and data.get("ok") and data.get("token"):
            token = str(data["token"]).strip()
            user = data.get("user") or {}
            self.cfg.update({
                "auth_token": token,
                "auth_username": str(user.get("username") or ident),
            })
            # 紧接着拉一次 /api/auth/me 获取最新今日免费 AI 次数额度、加油包、勋章与上线庆贺通知
            me = self.refresh_me()
            if not me.get("authenticated"):
                self._state = self._build_authed_state(
                    user,
                    quota_raw=data.get("quota"),
                    notifications_raw=data.get("notifications"),
                )
            return {
                "ok": True,
                "account": dict(self._state),
                "message": f"欢迎回来，{user.get('username') or ident}！",
            }
        return {"ok": False, "error": err or "用户名或密码错误"}

    def logout(self) -> dict[str, Any]:
        tok = str(self.cfg.get("auth_token") or "").strip()
        if tok:
            try:
                self._request_json("/api/auth/logout", method="POST", token=tok, timeout=5.0)
            except Exception:
                pass
        self.cfg.update({"auth_token": "", "auth_username": ""})
        self._state = self._build_empty_state(checked=True, ok=True)
        return {"ok": True, "account": dict(self._state), "message": "已安全退出账号"}
