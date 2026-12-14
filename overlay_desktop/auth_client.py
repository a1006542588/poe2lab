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


class AuthClient:
    """桌面端账号鉴权与额度状态客户端。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self._state: dict[str, Any] = {
            "authenticated": False,
            "user": None,
            "quota": None,
            "checked": False,
        }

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
        ctx = ssl.create_default_context()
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
            return 0, {}, f"网络连接失败：{str(exc)[:120]}"

    def get_cached_state(self) -> dict[str, Any]:
        return dict(self._state)

    def refresh_me(self) -> dict[str, Any]:
        """校验本机保存的 JWT 令牌并同步账号信息与今日 AI 剩余次数。"""
        tok = str(self.cfg.get("auth_token") or "").strip()
        code, data, err = self._request_json("/api/auth/me", method="GET", token=tok)
        if code == 200 and isinstance(data, dict):
            authed = bool(data.get("authenticated"))
            user = data.get("user") if authed else None
            quota = data.get("quota")
            if tok and not authed:
                # 令牌已过期或改密失效，自动清理本地陈旧令牌
                self.cfg.update({"auth_token": "", "auth_username": ""})
            elif authed and isinstance(user, dict):
                uname = str(user.get("username") or "")
                if uname and uname != self.cfg.get("auth_username"):
                    self.cfg.update({"auth_username": uname})
            self._state = {
                "ok": True,
                "authenticated": authed,
                "user": user,
                "quota": quota,
                "checked": True,
            }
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
            # 紧接着拉一次 /api/auth/me 获取最新今日免费 AI 次数额度
            me = self.refresh_me()
            if not me.get("authenticated"):
                self._state = {
                    "ok": True,
                    "authenticated": True,
                    "user": user,
                    "quota": None,
                    "checked": True,
                }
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
        self._state = {
            "ok": True,
            "authenticated": False,
            "user": None,
            "quota": None,
            "checked": True,
        }
        return {"ok": True, "account": dict(self._state), "message": "已安全退出账号"}
