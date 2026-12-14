"""多用户公网版全局配置加载。"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from engine.agent import ROOT, load_dotenv

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

# 若未显式提供 JWT_SECRET，则在 data/.jwt_secret 持久化一份随机密钥，重启不踢下线
_JWT_SECRET_FILE = DATA_DIR / ".jwt_secret"


def _resolve_jwt_secret() -> str:
    env_secret = (os.environ.get("JWT_SECRET") or "").strip()
    if env_secret:
        return env_secret
    if _JWT_SECRET_FILE.exists():
        saved = _JWT_SECRET_FILE.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    generated = secrets.token_urlsafe(48)
    _JWT_SECRET_FILE.write_text(generated, encoding="utf-8")
    return generated


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


@dataclass
class Settings:
    # 基础服务
    host: str = os.environ.get("HOST", "0.0.0.0")
    port: int = _env_int("PORT", 8765)
    site_name: str = os.environ.get("SITE_NAME", "PoE2 Lab · 流放实验室")
    database_url: str = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{(DATA_DIR / 'poe2_foundry.db').as_posix()}",
    )

    # 认证与安全
    jwt_secret: str = _resolve_jwt_secret()
    jwt_expire_hours: int = _env_int("JWT_EXPIRE_HOURS", 168)  # 7 天
    cookie_secure: bool = _env_bool("COOKIE_SECURE", False)  # 上 HTTPS 后置 true
    enable_captcha: bool = _env_bool("ENABLE_CAPTCHA", True)
    require_invite_code: bool = _env_bool("REQUIRE_INVITE_CODE", False)
    require_email_verification: bool = _env_bool("REQUIRE_EMAIL_VERIFICATION", False)
    allow_registration: bool = _env_bool("ALLOW_REGISTRATION", True)
    ip_register_limit_per_day: int = _env_int("IP_REGISTER_LIMIT_PER_DAY", 5)

    # SMTP 邮件发信配置（默认适配 GoDaddy / Titan 企业邮箱，也可在 /admin 在线修改）
    smtp_host: str = os.environ.get("SMTP_HOST", "smtpout.secureserver.net")
    smtp_port: int = _env_int("SMTP_PORT", 465)
    smtp_use_ssl: bool = _env_bool("SMTP_USE_SSL", True)
    smtp_user: str = os.environ.get("SMTP_USER", "")
    smtp_password: str = os.environ.get("SMTP_PASSWORD", "")
    smtp_from_email: str = os.environ.get("SMTP_FROM_EMAIL", "")
    smtp_from_name: str = os.environ.get("SMTP_FROM_NAME", "PoE2 Lab · 流放实验室")
    email_code_expire_minutes: int = _env_int("EMAIL_CODE_EXPIRE_MINUTES", 10)
    email_code_cooldown_seconds: int = _env_int("EMAIL_CODE_COOLDOWN_SECONDS", 60)
    email_code_ip_daily_limit: int = _env_int("EMAIL_CODE_IP_DAILY_LIMIT", 20)
    email_code_addr_daily_limit: int = _env_int("EMAIL_CODE_ADDR_DAILY_LIMIT", 8)

    # 额度与风控（公测免费按次模式 + 人民币后台安全天花板）
    free_beta_mode: bool = _env_bool("FREE_BETA_MODE", True)
    daily_free_ai_calls: int = _env_int("DAILY_FREE_AI_CALLS", 20)
    guest_daily_free_ai_calls: int = _env_int("GUEST_DAILY_FREE_AI_CALLS", 3)
    new_user_quota_cny: float = _env_float("NEW_USER_QUOTA_CNY", 5.0)
    min_balance_to_chat_cny: float = _env_float("MIN_BALANCE_TO_CHAT_CNY", 0.01)
    max_concurrent_chats_per_user: int = _env_int("MAX_CONCURRENT_CHATS_PER_USER", 1)
    ai_request_cny: float = _env_float("AI_REQUEST_CNY", 2.0)
    ai_user_daily_cny: float = _env_float("AI_USER_DAILY_CNY", 15.0)
    ai_site_daily_cny: float = _env_float("AI_SITE_DAILY_CNY", 150.0)

    # 初始管理员（首次启动自动创建）
    admin_username: str = os.environ.get("ADMIN_USERNAME", "admin")
    admin_password: str = os.environ.get("ADMIN_PASSWORD", "")
    admin_email: str = os.environ.get("ADMIN_EMAIL", "admin@local.dev")

    # 首次启动自动导入的默认上游模型配置
    default_api_key: str = os.environ.get("API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    default_base_url: str = os.environ.get("BASE_URL") or os.environ.get(
        "OPENAI_BASE_URL", "https://api.deepseek.com/v1"
    )
    default_model: str = os.environ.get("MODEL", "deepseek-chat")
    default_fast_model: str = os.environ.get("FAST_MODEL", "")
    default_input_price_cny_per_1m: float = _env_float("DEFAULT_INPUT_PRICE_CNY_PER_1M", 2.0)
    default_cached_input_price_cny_per_1m: float = _env_float("DEFAULT_CACHED_INPUT_PRICE_CNY_PER_1M", 0.5)
    default_output_price_cny_per_1m: float = _env_float("DEFAULT_OUTPUT_PRICE_CNY_PER_1M", 8.0)

    # 多租户用户可调参数的安全天花板（防止恶意拉满烧 Token）
    max_user_single_steps: int = _env_int("MAX_USER_SINGLE_STEPS", 15)
    max_user_expert_steps: int = _env_int("MAX_USER_EXPERT_STEPS", 8)
    max_user_context_window: int = _env_int("MAX_USER_CONTEXT_WINDOW", 128000)


settings = Settings()
