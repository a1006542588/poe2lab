"""SMTP 邮件发信服务与注册邮箱验证码管理（支持 GoDaddy/Titan SSL 465 与 STARTTLS 587）。"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import smtplib
import socket
import ssl
from email.header import Header
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.config import settings
from server.models import SiteSetting, utcnow

_SETTING_KEYS = (
    "require_email_verification",
    "smtp_host",
    "smtp_port",
    "smtp_use_ssl",
    "smtp_user",
    "smtp_password",
    "smtp_from_email",
    "smtp_from_name",
)


def _parse_bool(val: Any, default: bool) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    s = str(val).strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    return default


def _parse_int(val: Any, default: int) -> int:
    try:
        return int(str(val).strip())
    except Exception:
        return default


def get_email_config(db: Session) -> dict[str, Any]:
    """合并 .env 默认配置与数据库动态覆盖配置。"""
    rows = db.execute(select(SiteSetting).where(SiteSetting.key.in_(_SETTING_KEYS))).scalars().all()
    kv = {r.key: r.value for r in rows}

    smtp_user = (kv.get("smtp_user") if "smtp_user" in kv else settings.smtp_user) or ""
    smtp_from = (kv.get("smtp_from_email") if "smtp_from_email" in kv else settings.smtp_from_email) or ""
    if not smtp_from.strip():
        smtp_from = smtp_user.strip()

    return {
        "require_email_verification": _parse_bool(
            kv.get("require_email_verification"), settings.require_email_verification
        ),
        "smtp_host": ((kv.get("smtp_host") if "smtp_host" in kv else settings.smtp_host) or "smtpout.secureserver.net").strip(),
        "smtp_port": _parse_int(kv.get("smtp_port"), settings.smtp_port),
        "smtp_use_ssl": _parse_bool(kv.get("smtp_use_ssl"), settings.smtp_use_ssl),
        "smtp_user": smtp_user.strip(),
        "smtp_password": (kv.get("smtp_password") if "smtp_password" in kv else settings.smtp_password) or "",
        "smtp_from_email": smtp_from.strip(),
        "smtp_from_name": ((kv.get("smtp_from_name") if "smtp_from_name" in kv else settings.smtp_from_name) or settings.site_name).strip(),
    }


def save_email_config(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    """将后台修改的 SMTP 与验证开关写入 site_settings 表。"""
    for key in _SETTING_KEYS:
        if key not in patch:
            continue
        val = patch[key]
        if key == "smtp_password" and (val is None or str(val) == ""):
            # 留空表示保持现有密码不变
            continue
        if isinstance(val, bool):
            stored = "true" if val else "false"
        else:
            stored = str(val).strip()
        row = db.get(SiteSetting, key)
        if row:
            row.value = stored
            row.updated_at = utcnow()
        else:
            db.add(SiteSetting(key=key, value=stored))
    db.commit()
    return get_email_config(db)


def generate_email_code() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"


def hash_email_code(email: str, code: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.sha256(f"{salt}:{email.strip().lower()}:{code.strip()}".encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_email_code_hash(email: str, code: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    actual = hashlib.sha256(f"{salt}:{email.strip().lower()}:{code.strip()}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(actual, expected)


def send_email_raw(
    cfg: dict[str, Any],
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    timeout: int = 18,
) -> None:
    """通过标准 SMTP(SSL 465 或 STARTTLS 587) 发送邮件。"""
    host = (cfg.get("smtp_host") or "").strip()
    port = int(cfg.get("smtp_port") or 465)
    use_ssl = bool(cfg.get("smtp_use_ssl", port == 465))
    user = (cfg.get("smtp_user") or "").strip()
    password = cfg.get("smtp_password") or ""
    from_email = (cfg.get("smtp_from_email") or user).strip()
    from_name = (cfg.get("smtp_from_name") or settings.site_name).strip()

    if not host or not user or not password or not from_email:
        raise RuntimeError("SMTP 邮件发信尚未配置完整（需填写服务器、发件邮箱与邮箱密码）")

    msg = EmailMessage()
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header(from_name, "utf-8")), from_email))
    msg["To"] = to_email.strip()
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    ctx = ssl.create_default_context()
    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=timeout, context=ctx) as server:
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=timeout) as server:
                server.ehlo()
                server.starttls(context=ctx)
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        raise RuntimeError(
            f"SMTP 认证失败（请检查邮箱账号/密码，以及 GoDaddy/Titan 后台是否已激活邮箱与 SMTP）: {e.smtp_error.decode('utf-8', 'ignore') if isinstance(e.smtp_error, bytes) else e.smtp_error}"
        ) from e
    except (smtplib.SMTPException, socket.timeout, OSError) as e:
        raise RuntimeError(f"SMTP 连接或发信失败 ({host}:{port}): {e}") from e


def send_verification_code_email(
    cfg: dict[str, Any],
    to_email: str,
    code: str,
    expire_minutes: int | None = None,
    site_name: str | None = None,
    is_test: bool = False,
) -> None:
    """发送 PoE2 瓦尔克拉斯暗金风格 HTML 注册验证码邮件。"""
    exp = expire_minutes or settings.email_code_expire_minutes
    brand = (site_name or cfg.get("smtp_from_name") or settings.site_name or "流放实验室").strip()
    title = f"【{brand}】企业邮箱发信测试成功" if is_test else f"【{brand}】你的注册邮箱验证码：{code}"
    intro = (
        "这是一封来自执政官中枢的邮箱发信连通性测试邮件，说明你的企业邮箱发信链路已畅通，可以放心开启「注册强制邮箱验证」。"
        if is_test
        else f"你正在注册 {brand} 账号。请在页面输入以下 6 位数字验证码完成身份核验："
    )
    text_body = (
        f"{brand}\n\n"
        f"{intro}\n\n"
        f"验证码：{code}\n"
        f"有效期：{exp} 分钟（单次有效，请勿泄露给他人）\n\n"
        f"如非本人操作，请忽略此邮件。"
    )
    html_body = f"""<!doctype html>
<html lang="zh-CN">
<body style="margin:0;padding:24px;background:#0A080C;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;color:#E8E2D6;">
  <div style="max-width:520px;margin:0 auto;background:#141118;border:1px solid rgba(216,168,90,0.42);border-radius:12px;overflow:hidden;box-shadow:0 16px 40px rgba(0,0,0,0.55);">
    <div style="padding:20px 26px;background:linear-gradient(180deg,#1F1925 0%,#141118 100%);border-bottom:1px solid rgba(216,168,90,0.28);text-align:center;">
      <div style="font-size:11px;letter-spacing:0.24em;color:#C89B54;margin-bottom:6px;">瓦尔克拉斯圣殿</div>
      <div style="font-size:20px;font-weight:700;letter-spacing:0.08em;color:#F2D296;">{brand}</div>
    </div>
    <div style="padding:26px 28px;">
      <p style="margin:0 0 18px;font-size:14px;line-height:1.7;color:#D8D1C4;">{intro}</p>
      <div style="margin:18px 0 22px;padding:18px 16px;background:#0D0B10;border:1px solid rgba(216,168,90,0.55);border-radius:10px;text-align:center;">
        <div style="font-size:11px;letter-spacing:0.18em;color:#A59A88;margin-bottom:8px;">注册安全验证码</div>
        <div style="font-family:Consolas,'Courier New',monospace;font-size:34px;font-weight:800;letter-spacing:0.28em;color:#F5D492;padding-left:0.28em;">{code}</div>
      </div>
      <p style="margin:0 0 8px;font-size:13px;color:#B5AC9B;">• 验证码 <strong style="color:#E8C37D;">{exp} 分钟</strong> 内有效，单次使用后立即作废。</p>
      <p style="margin:0;font-size:12px;color:#7F776A;">• 如非本人发起注册请求，请直接忽略本邮件。</p>
    </div>
    <div style="padding:14px 24px;background:#0F0C13;border-top:1px solid rgba(255,255,255,0.06);text-align:center;font-size:11px;color:#746C60;">
      由 {brand} 安全验证系统自动发出 · 请勿直接回复
    </div>
  </div>
</body>
</html>"""
    send_email_raw(cfg, to_email, title, html_body, text_body)
