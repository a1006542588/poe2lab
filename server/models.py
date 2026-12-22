"""ORM 数据模型：用户、个人偏好、云端会话、模型定价池、微元账本与卡密系统。"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from server.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(48), unique=True, index=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    auth_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="user", nullable=False)  # user | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # 金额统一采用“微元”(1 元 = 1,000,000 微元) 整数存储，杜绝浮点误差
    balance_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_spent_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # 许愿池采纳奖励：永不过期 AI 文本/视觉加油包、荣誉勋章与进展邮件偏好
    bonus_text_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bonus_vision_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    badges_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    equipped_badge: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email_notify_wish: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    register_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    preference: Mapped["UserPreference | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    runtime_settings_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    custom_logic: Mapped[str | None] = mapped_column(Text, nullable=True)
    unique_tags_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="preference")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(160), default="新对话", nullable=False)
    mode: Mapped[str] = mapped_column(String(16), default="single", nullable=False)
    model_slug: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    tool_skills_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    passive_path_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    route_info_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    expert_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    model_slug: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    elapsed_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class LLMModel(Base):
    __tablename__ = "llm_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), default="openai-compatible", nullable=False)
    base_url: Mapped[str] = mapped_column(String(256), nullable=False)
    api_key: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    fast_model_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)

    # 定价：人民币元 / 每 1,000,000 tokens
    input_price_cny_per_1m: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    cached_input_price_cny_per_1m: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    output_price_cny_per_1m: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    description: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WalletLedger(Base):
    __tablename__ = "wallet_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    delta_micro_cny: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after_micro_cny: Mapped[int] = mapped_column(BigInteger, nullable=False)
    entry_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # register_bonus | chat_cost | redeem_code | admin_adjust
    ref_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    note: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BudgetHold(Base):
    """AI 请求进行中的预算占用，非实际扣款。"""
    __tablename__ = "ai_budget_holds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    model_slug: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    mode: Mapped[str] = mapped_column(String(16), default="single", nullable=False)
    calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ok", nullable=False)  # ok | cancelled | error
    error_msg: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RedeemCode(Base):
    __tablename__ = "redeem_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    # credit: 余额充值卡密；invite: 仅作注册邀请码；both: 注册邀请+赠送面额
    code_type: Mapped[str] = mapped_column(String(16), default="credit", nullable=False)
    amount_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    note: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RedeemClaim(Base):
    __tablename__ = "redeem_claims"
    __table_args__ = (UniqueConstraint("code_id", "user_id", name="uq_redeem_code_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code_id: Mapped[int] = mapped_column(ForeignKey("redeem_codes.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SharedBuild(Base):
    """玩家公开分享的构筑对话与天赋方案（支持短链 /s/{share_id} 与社区 BD 广场）。"""
    __tablename__ = "shared_builds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_id: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    author_name: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    question: Mapped[str] = mapped_column(Text, default="", nullable=False)
    answer_md: Mapped[str] = mapped_column(Text, default="", nullable=False)
    class_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    ascendancy_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    build_hash: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    guide_json: Mapped[str] = mapped_column(Text, default="", nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    likes: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SiteSetting(Base):
    """站点动态运行时配置（键值持久化，覆盖 .env 默认值，支持管理后台免重启修改）。"""
    __tablename__ = "site_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class EmailVerificationCode(Base):
    """注册 / 安全操作的邮箱 6 位验证码记录（加盐哈希存储 + 防爆破计数 + 频控）。"""
    __tablename__ = "email_verification_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(24), default="register", nullable=False)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    request_ip: Mapped[str] = mapped_column(String(64), index=True, default="", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GuestUsageLog(Base):
    """公测免登录游客每日 AI 试问用量日志（按客户端 IP + 北京时间日切统计，仅成功计次）。"""
    __tablename__ = "guest_usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guest_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    model_slug: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    mode: Mapped[str] = mapped_column(String(24), default="single", nullable=False)
    calls_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_micro_cny: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ok", nullable=False)  # ok | cancelled | error
    error_msg: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class AiFeedback(Base):
    """AI 回复点赞/纠错错题本（含完整提问、回复与工具轨迹，供后台复盘迭代知识库）。"""
    __tablename__ = "ai_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    username: Mapped[str] = mapped_column(String(48), default="游客", nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    scene: Mapped[str] = mapped_column(String(24), default="chat", nullable=False)  # chat | craft | diagnose
    rating: Mapped[str] = mapped_column(String(8), index=True, nullable=False)  # up | down
    category: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    comment: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    question: Mapped[str] = mapped_column(Text, default="", nullable=False)
    answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    model_slug: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), index=True, default="open", nullable=False)  # open | resolved | ignored
    admin_note: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class UserCloudVault(Base):
    """网页端 ↔ 桌面端云端漫游保险库（开荒进度 / 仓库财富曲线 / 刷图账本 / 价格盯盘 / PoB2 / 过滤配置，严禁存 POESESSID）。"""
    __tablename__ = "user_cloud_vaults"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    campaign_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    stash_history_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    farming_ledger_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    price_alerts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    pob_profile_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    filter_preset_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    overlay_prefs_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class FarmingStrategyReport(Base):
    """全服 1.0 搬砖策略实测众包样本（仅统计匿名策略耗时与 D/小时，供全服时薪榜汇总）。"""
    __tablename__ = "farming_strategy_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    realm: Mapped[str] = mapped_column(String(16), index=True, default="global", nullable=False)
    strategy_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    strategy_name: Mapped[str] = mapped_column(String(120), nullable=False)
    maps_run: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    avg_map_sec: Mapped[float] = mapped_column(Float, default=180.0, nullable=False)
    cost_per_map_ex: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    div_per_hour: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_divine: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class Wish(Base):
    """功能许愿池主表：玩家提需求/Bug、社区助力投票、路线图排期、重复合并与上线答谢闭环。"""
    __tablename__ = "wishes"
    __table_args__ = (
        Index("ix_wishes_public_hot", "is_hidden", "status", "is_pinned", "vote_count"),
        Index("ix_wishes_public_new", "is_hidden", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    author_name: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(24), index=True, default="desktop_overlay", nullable=False)
    realm_scope: Mapped[str] = mapped_column(String(16), index=True, default="both", nullable=False)
    source_client: Mapped[str] = mapped_column(String(16), default="web", nullable=False)
    client_version: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    client_meta_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    attachments_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    status: Mapped[str] = mapped_column(String(20), index=True, default="pending", nullable=False)
    target_version: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    shipped_version: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    add_to_credits: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    official_reply: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # 站长内部排期字段（严禁泄漏给公开接口）
    internal_priority: Mapped[str] = mapped_column(String(8), default="", nullable=False)
    internal_effort: Mapped[str] = mapped_column(String(8), default="", nullable=False)
    priority_note: Mapped[str] = mapped_column(String(600), default="", nullable=False)

    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("wishes.id", ondelete="SET NULL"), index=True, nullable=True)
    merged_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    comments_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_official_post: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    vote_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    comment_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    reward_text_bonus: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reward_vision_bonus: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reward_badge: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    reward_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    client_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, onupdate=utcnow, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WishVote(Base):
    """许愿助力投票记录（支持重复帖无损迁移与精准回退）。"""
    __tablename__ = "wish_votes"
    __table_args__ = (UniqueConstraint("wish_id", "user_id", name="uq_wish_vote_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wish_id: Mapped[int] = mapped_column(ForeignKey("wishes.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    migrated_from_wish_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WishComment(Base):
    """许愿讨论评论、官方回复与状态流转系统动态。"""
    __tablename__ = "wish_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wish_id: Mapped[int] = mapped_column(ForeignKey("wishes.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    author_name: Mapped[str] = mapped_column(String(48), nullable=False)
    is_official: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_system_event: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    intent_tag: Mapped[str] = mapped_column(String(20), default="scenario", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class WishRewardLog(Base):
    """许愿采纳与上线激励审计流水（支持 Target-Delta 幂等发放与 30 天内频控观察）。"""
    __tablename__ = "wish_reward_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wish_id: Mapped[int] = mapped_column(ForeignKey("wishes.id", ondelete="CASCADE"), index=True, nullable=False)
    recipient_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    delta_text_quota: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delta_vision_quota: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    badge_code: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    reason: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class UserNotification(Base):
    """站内通知中心与上线/采纳高光弹窗队列。"""
    __tablename__ = "user_notifications"
    __table_args__ = (Index("ix_notif_user_unread", "user_id", "is_read", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(String(800), default="", nullable=False)
    link: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    wish_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    ref_id: Mapped[str] = mapped_column(String(96), index=True, default="", nullable=False)
    meta_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    popup_shown: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class AdminRewardLog(Base):
    """站长手动发放永不过期 AI 加油包与共创荣誉徽章的审计流水。"""
    __tablename__ = "admin_reward_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operator_name: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    delta_text_quota: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delta_vision_quota: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    granted_badges_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    revoked_badges_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    equipped_badge_after: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    notified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emailed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)


class DamageFormula(Base):
    """玩家与社区共建的 PoE2 自定义伤害乘区公式（支持天赋树词条实时联动、社区点赞分享与 RAG 知识库沉淀）。"""
    __tablename__ = "damage_formulas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    author_name: Mapped[str] = mapped_column(String(48), default="匿名流放者", nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    skill_name: Mapped[str] = mapped_column(String(80), index=True, default="", nullable=False)
    damage_type: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    base_value: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    buckets_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    formula_expr: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    upvotes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CommunityShare(Base):
    """社区玩家自由分享广场：国服物价表 / 补丁配置 / 掉落过滤 / BD 构筑 / 引路石正则 / 伤害公式。"""
    __tablename__ = "community_shares"
    __table_args__ = (
        Index("ix_community_shares_public_hot", "status", "is_pinned", "is_featured", "likes_count"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    author_name: Mapped[str] = mapped_column(String(48), nullable=False)
    category: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    realm: Mapped[str] = mapped_column(String(16), index=True, default="cn", nullable=False)
    game_version: Mapped[str] = mapped_column(String(24), default="1.0", nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    meta_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    likes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imports_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    views_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    report_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, default="active", nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    takedown_reason: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    moderated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    client_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CommunityShareLike(Base):
    """社区分享点赞记录（单用户对单分享幂等切换）。"""
    __tablename__ = "community_share_likes"
    __table_args__ = (UniqueConstraint("share_id", "user_id", name="uq_community_share_like_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_id: Mapped[int] = mapped_column(ForeignKey("community_shares.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CommunityShareReport(Base):
    """社区分享纠错/异常反馈记录（累计 3 条自动进入待核查预警状态，供站长后台快速处理）。"""
    __tablename__ = "community_share_reports"
    __table_args__ = (UniqueConstraint("share_id", "user_id", name="uq_community_share_report_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_id: Mapped[int] = mapped_column(ForeignKey("community_shares.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    reporter_name: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    detail: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow, nullable=False)
