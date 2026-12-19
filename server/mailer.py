"""SMTP 邮件发信服务与注册邮箱验证码管理（支持 GoDaddy/Titan SSL 465 与 STARTTLS 587）。"""
from __future__ import annotations

import hashlib
import hmac
import html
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


def is_smtp_configured(cfg: dict[str, Any] | None) -> bool:
    if not cfg:
        return False
    host = (cfg.get("smtp_host") or "").strip()
    user = (cfg.get("smtp_user") or "").strip()
    password = (cfg.get("smtp_password") or "").strip()
    from_email = (cfg.get("smtp_from_email") or user).strip()
    return bool(host and user and password and from_email)


def send_wish_milestone_email(
    cfg: dict[str, Any],
    to_email: str,
    *,
    username: str,
    wish_id: int,
    wish_title: str,
    milestone_label: str,
    version: str = "",
    official_reply: str = "",
    reward_summary: str = "",
    badge_label: str = "",
    wish_url: str = "",
    unsub_url: str = "",
    site_name: str | None = None,
) -> bool:
    """发送功能许愿池采纳 / 上线 / 奖励到账暗金风格 HTML 邮件；若 SMTP 未配置则安全静默跳过。"""
    addr = (to_email or "").strip()
    if not addr or not is_smtp_configured(cfg):
        return False

    brand = (site_name or cfg.get("smtp_from_name") or settings.site_name or "流放实验室").strip()
    ver_tag = f"（{version.strip()}）" if (version or "").strip() else ""
    subject = f"【{brand}】你的许愿 #{wish_id}「{milestone_label}」{ver_tag}"

    safe_brand = html.escape(brand)
    safe_user = html.escape((username or "流放者").strip())
    safe_title = html.escape((wish_title or "").strip())
    safe_milestone = html.escape((milestone_label or "").strip())
    safe_version = html.escape((version or "").strip())
    safe_reply = html.escape((official_reply or "").strip()).replace("\n", "<br/>")
    safe_reward = html.escape((reward_summary or "").strip())
    safe_badge = html.escape((badge_label or "").strip())
    safe_wish_url = html.escape((wish_url or "").strip(), quote=True)
    safe_unsub_url = html.escape((unsub_url or "").strip(), quote=True)

    text_lines = [
        f"{brand} · 功能许愿池进展播报",
        "",
        f"流放者 {username}，你好！",
        f"你在许愿池提交的提案 #{wish_id}「{wish_title}」迎来新里程碑：{milestone_label}{ver_tag}",
    ]
    if official_reply.strip():
        text_lines += ["", f"官方回复：{official_reply.strip()}"]
    if reward_summary.strip() or badge_label.strip():
        parts = [p for p in (reward_summary.strip(), f"荣誉勋章：{badge_label.strip()}" if badge_label.strip() else "") if p]
        text_lines += ["", f"已为你发放共创奖励（永不过期）：{' · '.join(parts)}"]
    if wish_url.strip():
        text_lines += ["", f"查看详情：{wish_url.strip()}"]
    if unsub_url.strip():
        text_lines += ["", f"如不再接收许愿进展邮件，可点击退订：{unsub_url.strip()}"]
    text_body = "\n".join(text_lines)

    ver_pill = (
        f'<span style="display:inline-block;margin-left:8px;padding:2px 10px;border-radius:999px;background:rgba(216,168,90,0.18);border:1px solid rgba(216,168,90,0.45);color:#F5D492;font-size:12px;">{safe_version}</span>'
        if safe_version
        else ""
    )
    reply_block = (
        f"""<div style="margin:16px 0;padding:14px 16px;background:#0D0B10;border-left:3px solid #D8A85A;border-radius:8px;">
        <div style="font-size:11px;letter-spacing:0.14em;color:#C89B54;margin-bottom:6px;">官方回复</div>
        <div style="font-size:13px;line-height:1.7;color:#E4DEC8;">{safe_reply}</div>
      </div>"""
        if safe_reply
        else ""
    )
    reward_parts_html = []
    if safe_reward:
        reward_parts_html.append(f"<div style='font-size:14px;font-weight:700;color:#F5D492;'>{safe_reward}</div>")
    if safe_badge:
        reward_parts_html.append(f"<div style='margin-top:6px;font-size:13px;color:#E8C37D;'>荣誉勋章已解锁：{safe_badge}</div>")
    reward_block = (
        f"""<div style="margin:18px 0;padding:16px;background:linear-gradient(135deg,rgba(216,168,90,0.14),rgba(13,11,16,0.9));border:1px solid rgba(216,168,90,0.5);border-radius:10px;text-align:center;">
        <div style="font-size:11px;letter-spacing:0.18em;color:#C89B54;margin-bottom:8px;">共创致谢奖励 · 永不过期</div>
        {''.join(reward_parts_html)}
      </div>"""
        if reward_parts_html
        else ""
    )
    cta_block = (
        f"""<div style="margin:22px 0 8px;text-align:center;">
        <a href="{safe_wish_url}" style="display:inline-block;padding:11px 26px;background:linear-gradient(180deg,#E5BE75 0%,#B8863B 100%);color:#120E14;text-decoration:none;font-weight:700;font-size:14px;border-radius:8px;letter-spacing:0.06em;">前往许愿池查看详情</a>
      </div>"""
        if safe_wish_url
        else ""
    )
    unsub_html = (
        f' · <a href="{safe_unsub_url}" style="color:#A59A88;text-decoration:underline;">退订许愿进展邮件</a>'
        if safe_unsub_url
        else ""
    )

    html_body = f"""<!doctype html>
<html lang="zh-CN">
<body style="margin:0;padding:24px;background:#0A080C;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;color:#E8E2D6;">
  <div style="max-width:560px;margin:0 auto;background:#141118;border:1px solid rgba(216,168,90,0.42);border-radius:12px;overflow:hidden;box-shadow:0 16px 40px rgba(0,0,0,0.55);">
    <div style="padding:20px 26px;background:linear-gradient(180deg,#1F1925 0%,#141118 100%);border-bottom:1px solid rgba(216,168,90,0.28);text-align:center;">
      <div style="font-size:11px;letter-spacing:0.24em;color:#C89B54;margin-bottom:6px;">瓦尔克拉斯圣殿 · 功能许愿池</div>
      <div style="font-size:20px;font-weight:700;letter-spacing:0.08em;color:#F2D296;">{safe_brand}</div>
    </div>
    <div style="padding:26px 28px;">
      <p style="margin:0 0 14px;font-size:14px;line-height:1.7;color:#D8D1C4;">流放者 <strong style="color:#F2D296;">{safe_user}</strong>，感谢你与流放实验室共创！</p>
      <div style="margin:14px 0 16px;padding:16px 18px;background:#0D0B10;border:1px solid rgba(216,168,90,0.36);border-radius:10px;">
        <div style="margin-bottom:8px;">
          <span style="display:inline-block;padding:2px 10px;border-radius:999px;background:rgba(216,168,90,0.25);color:#F5D492;font-size:12px;font-weight:700;">{safe_milestone}</span>{ver_pill}
        </div>
        <div style="font-size:16px;font-weight:700;color:#F6EFE0;line-height:1.5;">#{wish_id} {safe_title}</div>
      </div>
      {reply_block}
      {reward_block}
      {cta_block}
    </div>
    <div style="padding:14px 24px;background:#0F0C13;border-top:1px solid rgba(255,255,255,0.06);text-align:center;font-size:11px;color:#746C60;">
      由 {safe_brand} 功能许愿池系统自动发出 · 请勿直接回复{unsub_html}
    </div>
  </div>
</body>
</html>"""
    send_email_raw(cfg, addr, subject, html_body, text_body)
    return True


def send_admin_reward_email(
    cfg: dict[str, Any],
    to_email: str,
    *,
    username: str,
    title: str,
    reason: str = "",
    reward_summary: str = "",
    badge_labels: list[str] | None = None,
    site_url: str = "https://poe2lab.cc",
    site_name: str | None = None,
) -> bool:
    """发送管理员手动发放奖励与共创徽章的暗金致谢邮件；SMTP 未配置时静默跳过。"""
    addr = (to_email or "").strip()
    if not addr or not is_smtp_configured(cfg):
        return False

    brand = (site_name or cfg.get("smtp_from_name") or settings.site_name or "流放实验室").strip()
    subject_title = (title or "你收到一份专属共创致谢奖励").strip()
    subject = f"【{brand}】{subject_title}"

    badges_clean = [str(b).strip() for b in (badge_labels or []) if str(b).strip()]
    safe_brand = html.escape(brand)
    safe_user = html.escape((username or "流放者").strip())
    safe_title = html.escape(subject_title)
    safe_reason = html.escape((reason or "").strip()).replace("\n", "<br/>")
    safe_reward = html.escape((reward_summary or "").strip())
    safe_badges = " · ".join(html.escape(b) for b in badges_clean)
    safe_site_url = html.escape((site_url or "https://poe2lab.cc").strip(), quote=True)

    text_lines = [
        f"{brand} · 荣誉共创致谢",
        "",
        f"流放者 {username}，你好！",
        subject_title,
    ]
    if reason.strip():
        text_lines += ["", f"站长寄语：{reason.strip()}"]
    if reward_summary.strip():
        text_lines += ["", f"已发放永不过期加油包：{reward_summary.strip()}"]
    if badges_clean:
        text_lines += ["", f"已授予荣誉徽章：{' · '.join(badges_clean)}"]
    text_lines += ["", f"登录查看与佩戴：{site_url}"]
    text_body = "\n".join(text_lines)

    reason_block = (
        f"""<div style="margin:16px 0;padding:14px 16px;background:#0D0B10;border-left:3px solid #D8A85A;border-radius:8px;">
        <div style="font-size:11px;letter-spacing:0.14em;color:#C89B54;margin-bottom:6px;">站长寄语</div>
        <div style="font-size:13px;line-height:1.7;color:#E4DEC8;">{safe_reason}</div>
      </div>"""
        if safe_reason
        else ""
    )
    reward_parts_html = []
    if safe_reward:
        reward_parts_html.append(f"<div style='font-size:15px;font-weight:700;color:#F5D492;'>{safe_reward}</div>")
    if safe_badges:
        reward_parts_html.append(f"<div style='margin-top:8px;font-size:13px;color:#E8C37D;'>荣誉徽章已解锁：{safe_badges}</div>")
    reward_block = (
        f"""<div style="margin:18px 0;padding:16px;background:linear-gradient(135deg,rgba(216,168,90,0.16),rgba(13,11,16,0.92));border:1px solid rgba(216,168,90,0.5);border-radius:10px;text-align:center;">
        <div style="font-size:11px;letter-spacing:0.18em;color:#C89B54;margin-bottom:8px;">专属奖励已到账 · 永不过期</div>
        {''.join(reward_parts_html)}
      </div>"""
        if reward_parts_html
        else ""
    )

    html_body = f"""<!doctype html>
<html lang="zh-CN">
<body style="margin:0;padding:24px;background:#0A080C;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;color:#E8E2D6;">
  <div style="max-width:560px;margin:0 auto;background:#141118;border:1px solid rgba(216,168,90,0.42);border-radius:12px;overflow:hidden;box-shadow:0 16px 40px rgba(0,0,0,0.55);">
    <div style="padding:20px 26px;background:linear-gradient(180deg,#1F1925 0%,#141118 100%);border-bottom:1px solid rgba(216,168,90,0.28);text-align:center;">
      <div style="font-size:11px;letter-spacing:0.24em;color:#C89B54;margin-bottom:6px;">瓦尔克拉斯圣殿 · 荣誉共创致谢</div>
      <div style="font-size:20px;font-weight:700;letter-spacing:0.08em;color:#F2D296;">{safe_brand}</div>
    </div>
    <div style="padding:26px 28px;">
      <p style="margin:0 0 12px;font-size:14px;line-height:1.7;color:#D8D1C4;">流放者 <strong style="color:#F2D296;">{safe_user}</strong>，感谢你对流放实验室的共创与支持！</p>
      <div style="font-size:16px;font-weight:700;color:#F6EFE0;margin-bottom:10px;">{safe_title}</div>
      {reason_block}
      {reward_block}
      <div style="margin:22px 0 8px;text-align:center;">
        <a href="{safe_site_url}" style="display:inline-block;padding:11px 26px;background:linear-gradient(180deg,#E5BE75 0%,#B8863B 100%);color:#120E14;text-decoration:none;font-weight:700;font-size:14px;border-radius:8px;letter-spacing:0.06em;">前往流放实验室查看与佩戴</a>
      </div>
    </div>
    <div style="padding:14px 24px;background:#0F0C13;border-top:1px solid rgba(255,255,255,0.06);text-align:center;font-size:11px;color:#746C60;">
      由 {safe_brand} 荣誉激励系统自动发出 · 请勿直接回复
    </div>
  </div>
</body>
</html>"""
    send_email_raw(cfg, addr, subject, html_body, text_body)
    return True
