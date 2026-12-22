"""数据库表初始化、默认管理员与默认上游模型导入。"""
from __future__ import annotations

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from server.auth import hash_password
from server.billing import apply_catalog, cny_to_micro
from server.config import settings
from server.database import Base, SessionLocal, engine
from server.models import LLMModel, SharedBuild, User, WalletLedger


def _migrate_schema(eng) -> None:
    """幂等增量列迁移，确保老 SQLite/PostgreSQL 库平滑升级零丢数据。"""
    with eng.begin() as conn:
        schema = inspect(conn)
        if schema.has_table("shared_builds"):
            sb_cols = {col["name"] for col in schema.get_columns("shared_builds")}
            if "guide_json" not in sb_cols:
                conn.execute(text("ALTER TABLE shared_builds ADD COLUMN guide_json TEXT NOT NULL DEFAULT ''"))
            if "likes" not in sb_cols:
                conn.execute(text("ALTER TABLE shared_builds ADD COLUMN likes INTEGER NOT NULL DEFAULT 0"))
        if schema.has_table("users"):
            user_cols = {col["name"] for col in schema.get_columns("users")}
            if "auth_version" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0"))
            if "bonus_text_quota" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN bonus_text_quota INTEGER NOT NULL DEFAULT 0"))
            if "bonus_vision_quota" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN bonus_vision_quota INTEGER NOT NULL DEFAULT 0"))
            if "badges_json" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN badges_json TEXT NOT NULL DEFAULT '[]'"))
            if "equipped_badge" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN equipped_badge VARCHAR(32) NOT NULL DEFAULT ''"))
            if "email_notify_wish" not in user_cols:
                bool_default = "1" if eng.dialect.name == "sqlite" else "TRUE"
                conn.execute(text(f"ALTER TABLE users ADD COLUMN email_notify_wish BOOLEAN NOT NULL DEFAULT {bool_default}"))
        if schema.has_table("guest_usage_logs"):
            gu_cols = {col["name"] for col in schema.get_columns("guest_usage_logs")}
            if "error_msg" not in gu_cols:
                conn.execute(text("ALTER TABLE guest_usage_logs ADD COLUMN error_msg VARCHAR(500) NOT NULL DEFAULT ''"))


def init_db_and_seed(target_engine=None, session_factory=None) -> None:
    eng = target_engine or engine
    sf = session_factory or SessionLocal
    Base.metadata.create_all(bind=eng)
    _migrate_schema(eng)

    with sf() as db:
        _ensure_admin(db)
        _ensure_default_models(db)
        for model in db.scalars(select(LLMModel)):
            apply_catalog(model)
        db.commit()
        _ensure_seed_plaza_guides(db)
        _ensure_seed_damage_formulas(db)


def _ensure_seed_plaza_guides(db: Session) -> None:
    from server.plaza_seed_guides import OFFICIAL_DEADEYE_SHARE_ID, ensure_official_plaza_guides
    exists = db.execute(select(SharedBuild.id).where(SharedBuild.share_id == OFFICIAL_DEADEYE_SHARE_ID)).first()
    if exists:
        return
    try:
        ensure_official_plaza_guides(db)
    except Exception:
        pass


def _ensure_seed_damage_formulas(db: Session) -> None:
    try:
        from server.seed_formulas import seed_default_damage_formulas
        seed_default_damage_formulas(db)
    except Exception:
        pass


def _ensure_admin(db: Session) -> None:
    existing = db.execute(select(User.id).where(User.role == "admin").limit(1)).first()
    if existing:
        return
    uname = settings.admin_username.strip() or "admin"
    by_name = db.execute(select(User).where(User.username == uname)).scalar_one_or_none()
    if by_name:
        raise RuntimeError("初始管理员用户名已被占用，请设置其他 ADMIN_USERNAME")
    password = settings.admin_password
    if len(password.strip()) < 12 or password.strip() in {"admin123456", "ChangeMe123!"}:
        raise RuntimeError("首次启动请设置至少 12 位的独立强密码 ADMIN_PASSWORD，不可使用示例值")

    initial_micro = cny_to_micro(999.0)
    admin = User(
        username=uname,
        email=(settings.admin_email or "").strip() or None,
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
        balance_micro_cny=initial_micro,
        register_ip="127.0.0.1",
    )
    db.add(admin)
    db.flush()
    db.add(
        WalletLedger(
            user_id=admin.id,
            delta_micro_cny=initial_micro,
            balance_after_micro_cny=initial_micro,
            entry_type="admin_adjust",
            ref_id="bootstrap",
            note="初始管理员测试额度",
        )
    )
    db.commit()


def _ensure_default_models(db: Session) -> None:
    count = db.execute(select(LLMModel.id)).first()
    if count is not None:
        return
    # 默认预置 DeepSeek 常用模型模板，站长可在 .env 或 /admin 后台随时修改 API Key 与单价
    default_slug = "midcode"
    models = [
        LLMModel(
            slug=default_slug,
            display_name="MidCode",
            provider="openai-compatible",
            base_url=settings.default_base_url,
            api_key=settings.default_api_key,
            model_name=settings.default_model,
            fast_model_name=settings.default_fast_model,
            input_price_cny_per_1m=settings.default_input_price_cny_per_1m,
            cached_input_price_cny_per_1m=settings.default_cached_input_price_cny_per_1m,
            output_price_cny_per_1m=settings.default_output_price_cny_per_1m,
            enabled=True,
            is_default=True,
            sort_order=10,
            description="MidCode 专属流放之路 2 推理引擎",
        ),
    ]
    if False:
        models.append(
            LLMModel(
                slug="midcode-pro",
                display_name="MidCode 深度推理",
                provider="openai-compatible",
                base_url=settings.default_base_url,
                api_key=settings.default_api_key,
                model_name="deepseek-reasoner",
                fast_model_name=settings.default_model,
                input_price_cny_per_1m=4.0,
                cached_input_price_cny_per_1m=1.0,
                output_price_cny_per_1m=16.0,
                enabled=False,
                is_default=False,
                sort_order=20,
                description="MidCode 深度推理模式",
            )
        )
    db.add_all(models)
    db.commit()
