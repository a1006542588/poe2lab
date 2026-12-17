"""按北京时间计费与公测免费每日次数配额控制。先在数据库中占用预算，再在同一请求的专家线程间分配。"""
from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import case, delete, func, select

from server import database
from server.billing import (
    ASTRA_MODEL,
    CST,
    SOL_MODEL,
    astra_micro,
    calculate_cost_micro_cny,
    cny_to_micro,
    day_start,
    default_status_note,
    get_quota_policy,
    lock_budget,
    micro_to_cny,
    mode_call_weight,
    sanitize_error_msg,
    settle_chat_usage,
    sol_micro,
    usage_cost,
    weighted_calls_expr as _weighted_calls_expr,
)
from server.config import settings
from server.models import BudgetHold, GuestUsageLog, UsageLog, User, utcnow
from server.request_context import UsageCollector


def next_day_start_cst(now: datetime) -> datetime:
    return (now.astimezone(CST).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1))


def guest_cancel_uid(guest_ip: str) -> int:
    """将游客 IP 稳定映射为负整数 user_id，供取消控制隔离使用（不与正数真实用户 ID 冲突）。"""
    digest = hashlib.blake2b((guest_ip or "guest").encode("utf-8"), digest_size=4).digest()
    return -(int.from_bytes(digest, "big") % 2_000_000_000 + 1)


def totals(db, now, uid=None):
    start = day_start(now)
    spent = select(func.coalesce(func.sum(UsageLog.cost_micro_cny), 0)).where(UsageLog.created_at >= start)
    held = select(func.coalesce(func.sum(BudgetHold.amount), 0)).where(BudgetHold.expires_at > now)
    if uid is not None:
        spent = spent.where(UsageLog.user_id == uid)
        held = held.where(BudgetHold.user_id == uid)
        return int(db.scalar(spent)), int(db.scalar(held))
    guest_spent = select(func.coalesce(func.sum(GuestUsageLog.cost_micro_cny), 0)).where(GuestUsageLog.created_at >= start)
    return int(db.scalar(spent)) + int(db.scalar(guest_spent)), int(db.scalar(held))


def _request_cap_cny(model_name: str, mode: str, *, is_guest: bool = False) -> float:
    """按模型与模式设定单次请求后台安全成本熔断线，防止极长上下文/多轮循环打穿单次成本。"""
    base_cap = float(settings.ai_request_cny)
    m = (mode or "single").strip().lower()
    if (model_name or "").strip().lower() == ASTRA_MODEL:
        astra_caps = {
            "craft_ocr": 0.12,
            "workshop_diagnose": 0.30,
            "craft_blueprint": 0.30,
            "craft_advisor": 0.35,
            "single": 0.50,
            "auto": 1.20,
            "multi": 1.20,
        }
        cap = min(base_cap, astra_caps.get(m, 0.45))
        return min(cap, 0.35) if is_guest else cap
    return min(base_cap, 1.5) if is_guest else base_cap


def get_user_daily_quota(db, user_id: int) -> dict:
    """查询登录用户今日 AI 使用次数、剩余免费次数与永不过期加油包余额（失败不扣次）。"""
    now = utcnow()
    policy = get_quota_policy(db)
    start = day_start(now)
    used_today = int(
        db.scalar(
            select(_weighted_calls_expr(UsageLog.mode)).where(
                UsageLog.user_id == user_id,
                UsageLog.status == "ok",
                UsageLog.created_at >= start,
            )
        )
        or 0
    )
    bonus_remaining = max(
        0,
        int(db.scalar(select(User.bonus_text_quota).where(User.id == user_id)) or 0),
    )
    limit = int(policy["daily_free_ai_calls"])
    remaining_today = max(0, limit - used_today)
    return {
        "mode": "free_beta" if policy["free_beta_mode"] else "balance",
        "free_beta_mode": bool(policy["free_beta_mode"]),
        "is_guest": False,
        "daily_limit": limit,
        "used_today": used_today,
        "remaining_today": remaining_today,
        "bonus_remaining": bonus_remaining,
        "total_available": remaining_today + bonus_remaining,
        "resets_at": next_day_start_cst(now).isoformat(),
    }


def get_guest_daily_quota(db, guest_ip: str) -> dict:
    """查询免登录游客今日试问次数与剩余次数（仅 status='ok' 按权重计次，OCR 免扣次，失败不扣次）。"""
    now = utcnow()
    policy = get_quota_policy(db)
    start = day_start(now)
    key = (guest_ip or "unknown")[:64]
    used_today = int(
        db.scalar(
            select(_weighted_calls_expr(GuestUsageLog.mode)).where(
                GuestUsageLog.guest_key == key,
                GuestUsageLog.status == "ok",
                GuestUsageLog.created_at >= start,
            )
        )
        or 0
    )
    limit = int(policy["guest_daily_free_ai_calls"]) if policy["free_beta_mode"] else 0
    remaining_today = max(0, limit - used_today)
    return {
        "mode": "free_beta" if policy["free_beta_mode"] else "balance",
        "free_beta_mode": bool(policy["free_beta_mode"]),
        "is_guest": True,
        "daily_limit": limit,
        "used_today": used_today,
        "remaining_today": remaining_today,
        "bonus_remaining": 0,
        "total_available": remaining_today,
        "member_daily_limit": int(policy["daily_free_ai_calls"]),
        "resets_at": next_day_start_cst(now).isoformat(),
    }


def overview(db):
    now = utcnow()
    start = day_start(now)
    spent, held = totals(db, now)
    by_mode = db.execute(
        select(UsageLog.mode, func.sum(UsageLog.cost_micro_cny))
        .where(UsageLog.created_at >= start)
        .group_by(UsageLog.mode)
    )
    mode_map = {mode: micro_to_cny(cost) for mode, cost in by_mode}
    guest_cost = int(
        db.scalar(select(func.coalesce(func.sum(GuestUsageLog.cost_micro_cny), 0)).where(GuestUsageLog.created_at >= start))
        or 0
    )
    if guest_cost > 0:
        mode_map["guest_trial"] = micro_to_cny(guest_cost)
    today_user_calls = int(
        db.scalar(select(func.count(UsageLog.id)).where(UsageLog.status == "ok", UsageLog.created_at >= start)) or 0
    )
    today_guest_calls = int(
        db.scalar(select(func.count(GuestUsageLog.id)).where(GuestUsageLog.status == "ok", GuestUsageLog.created_at >= start)) or 0
    )
    return dict(
        request=settings.ai_request_cny,
        daily=settings.ai_user_daily_cny,
        site=settings.ai_site_daily_cny,
        spent=micro_to_cny(spent),
        held=micro_to_cny(held),
        warning=(spent + held) * 5 >= cny_to_micro(settings.ai_site_daily_cny) * 4,
        by_mode=mode_map,
        today_user_calls=today_user_calls,
        today_guest_calls=today_guest_calls,
        quota_policy=get_quota_policy(db),
    )


def reserve(db, user_id, model, mode: str = "single"):
    # 仅在短事务内串行入场，绝不持有写锁等待 AI。调用方和提问一起提交。
    lock_budget(db)
    now = utcnow()
    policy = get_quota_policy(db)
    db.execute(delete(BudgetHold).where(BudgetHold.expires_at <= now).execution_options(synchronize_session=False))
    spent, held = totals(db, now)
    own, pending = totals(db, now, user_id)
    req_cap_cny = _request_cap_cny(getattr(model, "model_name", ""), mode, is_guest=False)
    needed_calls = mode_call_weight(mode)

    if policy["free_beta_mode"]:
        start = day_start(now)
        used_today = int(
            db.scalar(
                select(_weighted_calls_expr(UsageLog.mode)).where(
                    UsageLog.user_id == user_id,
                    UsageLog.status == "ok",
                    UsageLog.created_at >= start,
                )
            )
            or 0
        )
        active_holds = int(
            db.scalar(
                select(func.count(BudgetHold.id)).where(
                    BudgetHold.user_id == user_id,
                    BudgetHold.expires_at > now,
                )
            )
            or 0
        )
        limit = int(policy["daily_free_ai_calls"])
        bonus_text = max(
            0,
            int(db.scalar(select(User.bonus_text_quota).where(User.id == user_id)) or 0),
        )
        total_avail = max(0, limit - used_today) + bonus_text - active_holds
        if needed_calls > 0 and needed_calls > total_avail:
            db.rollback()
            if needed_calls > 1 and total_avail >= 1:
                raise HTTPException(
                    429,
                    f"多专家深度模式需消耗 {needed_calls} 次额度，您当前仅剩 {total_avail} 次（北京时间明日 00:00 自动刷新）— 可切换「经典单智能体（计1次）」继续提问，或在「功能许愿池」提交建议被采纳赢取永不过期 AI 加油包！",
                )
            raise HTTPException(
                429,
                f"今日 {limit} 次免费 AI 额度及加油包已用完（北京时间明日 00:00 自动刷新）— 欢迎前往「功能许愿池」提建议，采纳上线可赢永不过期 AI 加油包！本地过滤/汉化/正则/PoB2 算分仍可无限次免费使用！",
            )
        amount = min(
            cny_to_micro(req_cap_cny),
            cny_to_micro(settings.ai_site_daily_cny) - spent - held,
            cny_to_micro(settings.ai_user_daily_cny) - own - pending,
        )
        if amount < max(1, cny_to_micro(settings.min_balance_to_chat_cny)):
            db.rollback()
            raise HTTPException(429, "站点今日公测 AI 安全总配额已达上限，将于北京时间明日 00:00 自动恢复，本地工具仍可正常免费使用")
    else:
        user_row = db.execute(
            select(User.balance_micro_cny, User.bonus_text_quota).where(User.id == user_id, User.is_active.is_(True))
        ).first()
        balance = int(user_row[0] or 0) if user_row else 0
        bonus_text = max(0, int(user_row[1] or 0)) if user_row else 0
        has_bonus_cover = needed_calls > 0 and bonus_text >= needed_calls
        caps = [
            cny_to_micro(req_cap_cny),
            cny_to_micro(settings.ai_site_daily_cny) - spent - held,
            cny_to_micro(settings.ai_user_daily_cny) - own - pending,
        ]
        if not has_bonus_cover:
            caps.append(balance - pending)
        amount = min(caps)
        if amount < max(1, cny_to_micro(settings.min_balance_to_chat_cny)):
            db.rollback()
            raise HTTPException(429, "当前可用 AI 预算不足，请等待进行中的任务结束或北京时间零点重置")

    hold = BudgetHold(user_id=user_id, amount=amount, expires_at=now + timedelta(hours=2))
    db.add(hold)
    db.flush()
    return RequestBudget(hold, model)


def reserve_guest(db, guest_ip: str, model, mode: str = "single") -> "GuestRequestBudget":
    """为公测免登录游客预占单次轻量化试问配额（默认每日 3 次，OCR 免扣次，失败不扣次）。"""
    policy = get_quota_policy(db)
    if not policy["free_beta_mode"] or int(policy["guest_daily_free_ai_calls"]) <= 0:
        raise HTTPException(401, "请先登录账号后再使用 AI 功能")
    now = utcnow()
    key = (guest_ip or "unknown")[:64]
    start = day_start(now)
    needed_calls = mode_call_weight(mode)
    used_today = int(
        db.scalar(
            select(_weighted_calls_expr(GuestUsageLog.mode)).where(
                GuestUsageLog.guest_key == key,
                GuestUsageLog.status == "ok",
                GuestUsageLog.created_at >= start,
            )
        )
        or 0
    )
    limit = int(policy["guest_daily_free_ai_calls"])
    member_limit = int(policy["daily_free_ai_calls"])
    if needed_calls > 0 and used_today + needed_calls > limit:
        raise HTTPException(
            429,
            f"今日 {limit} 次游客免登录体验已用完 🎉 免费注册账号即可解锁每日 {member_limit} 次免费 AI 额度！",
        )
    spent, held = totals(db, now)
    req_cap_cny = _request_cap_cny(getattr(model, "model_name", ""), mode, is_guest=True)
    guest_cap = min(
        cny_to_micro(req_cap_cny),
        cny_to_micro(settings.ai_site_daily_cny) - spent - held,
    )
    if guest_cap < max(1, cny_to_micro(settings.min_balance_to_chat_cny)):
        raise HTTPException(429, "站点今日公测 AI 安全总配额已达上限，将于北京时间明日 00:00 自动恢复")
    return GuestRequestBudget(guest_key=key, amount=guest_cap, model=model, expires_at=now + timedelta(hours=1))


class RequestBudget(UsageCollector):
    def __init__(self, hold, model):
        super().__init__()
        self.amount = hold.amount
        self.hold_id = hold.id
        self.user_id = hold.user_id
        self.model = SimpleNamespace(slug=model.slug, display_name=model.display_name, model_name=model.model_name)
        self.expires = hold.expires_at
        self.pending = {}
        self._lock = threading.RLock()
        self.price = dict(
            input_price_cny_per_1m=model.input_price_cny_per_1m,
            cached_input_price_cny_per_1m=model.cached_input_price_cny_per_1m,
            output_price_cny_per_1m=model.output_price_cny_per_1m,
        )

    def limit_output(self, prompt, requested):
        # 同线程从流式回退到同步时替换原预估；并发专家不能复用彼此的额度。
        tid = threading.get_ident()
        with self._lock:
            self.pending.pop(tid, None)
            usage = self.summary()
            spent = usage_cost(usage, self.model.model_name, self.price)
            available = self.amount - spent - sum(self.pending.values())
            input_cost = calculate_cost_micro_cny(prompt, 0, 0, **self.price)
            output_price = Decimal(str(self.price["output_price_cny_per_1m"]))
            m_low = (self.model.model_name or "").strip().lower()
            if m_low == SOL_MODEL:
                # 请求使用默认 30m 策略，预留可能的写入费，结算仅认实际报告的写入量。
                input_cost = sol_micro(prompt, 0, 0, write_30m=prompt)
                output_price = Decimal(15 if prompt > 272_000 else 10)
            elif m_low == ASTRA_MODEL:
                input_cost = astra_micro(prompt, 0, 0, write_30m=prompt, price=self.price)
                output_price = Decimal(str(self.price["output_price_cny_per_1m"] or 3.40))
            cap = min(requested or 16384, 16384)
            if output_price > 0:
                cap = min(cap, int(Decimal(available - input_cost) / output_price))
            if available < input_cost or cap < 1 or utcnow() >= self.expires:
                raise HTTPException(429, "本次 AI 预算不足，请缩短上下文或改用单专家模式")
            self.pending[tid] = input_cost + int((cap * output_price).__ceil__())
            return cap

    def add(self, **record):
        with self._lock:
            super().add(**record)
            self.pending.pop(threading.get_ident(), None)

    def abort(self, mode, ref, error_msg: str = ""):
        """仅当预占仍存在才写失败用量，避免报错或断流后重复结算，同时落库脱敏报错原因与服务端日志。"""
        clean_err = default_status_note("error", error_msg)
        if clean_err:
            logging.getLogger("poe2lab.ai").warning(
                "[AI_ERROR] user_id=%s mode=%s model=%s calls=%s err=%s",
                self.user_id, mode, self.model.model_name, len(self.records), clean_err,
            )
        try:
            with database.SessionLocal() as db:
                if db.get(BudgetHold, self.hold_id) is not None:
                    settle_chat_usage(
                        db,
                        user_id=self.user_id,
                        model_cfg=self.model,
                        conversation_id=ref,
                        mode=mode,
                        status="error",
                        error_msg=clean_err,
                        usage_summary=self.summary(),
                        budget=self,
                    )
        except Exception:
            logging.getLogger(__name__).exception("AI 预算清理失败，等待过期回收")


class GuestRequestBudget(UsageCollector):
    """公测免登录游客的单次预算追踪器（结算写入 GuestUsageLog，失败不扣每日次数）。"""

    def __init__(self, *, guest_key: str, amount: int, model, expires_at: datetime):
        super().__init__()
        self.guest_key = guest_key
        self.amount = amount
        self.model = SimpleNamespace(slug=model.slug, display_name=model.display_name, model_name=model.model_name)
        self.expires = expires_at
        self.pending = {}
        self._lock = threading.RLock()
        self._settled = False
        self.price = dict(
            input_price_cny_per_1m=model.input_price_cny_per_1m,
            cached_input_price_cny_per_1m=model.cached_input_price_cny_per_1m,
            output_price_cny_per_1m=model.output_price_cny_per_1m,
        )

    def limit_output(self, prompt, requested):
        tid = threading.get_ident()
        with self._lock:
            self.pending.pop(tid, None)
            usage = self.summary()
            spent = usage_cost(usage, self.model.model_name, self.price)
            available = self.amount - spent - sum(self.pending.values())
            input_cost = calculate_cost_micro_cny(prompt, 0, 0, **self.price)
            output_price = Decimal(str(self.price["output_price_cny_per_1m"]))
            m_low = (self.model.model_name or "").strip().lower()
            if m_low == SOL_MODEL:
                input_cost = sol_micro(prompt, 0, 0, write_30m=prompt)
                output_price = Decimal(15 if prompt > 272_000 else 10)
            elif m_low == ASTRA_MODEL:
                input_cost = astra_micro(prompt, 0, 0, write_30m=prompt, price=self.price)
                output_price = Decimal(str(self.price["output_price_cny_per_1m"] or 3.40))
            cap = min(requested or 8192, 8192)
            if output_price > 0:
                cap = min(cap, int(Decimal(available - input_cost) / output_price))
            if available < input_cost or cap < 1 or utcnow() >= self.expires:
                raise HTTPException(429, "本次游客试问上下文过长，请精简问题或免费注册后继续")
            self.pending[tid] = input_cost + int((cap * output_price).__ceil__())
            return cap

    def add(self, **record):
        with self._lock:
            super().add(**record)
            self.pending.pop(threading.get_ident(), None)

    def settle(self, db, *, mode: str, usage_summary: dict | None = None, status: str = "ok", error_msg: str = "") -> tuple[int, dict]:
        with self._lock:
            if self._settled:
                return 0, get_guest_daily_quota(db, self.guest_key)
            self._settled = True
        summary = usage_summary or self.summary()
        p_tok = int(summary.get("prompt_tokens") or 0)
        c_tok = int(summary.get("cached_tokens") or 0)
        o_tok = int(summary.get("completion_tokens") or 0)
        calls = int(summary.get("calls_count") or 0)
        cost = usage_cost(summary, self.model.model_name, self.price)
        db.add(
            GuestUsageLog(
                guest_key=self.guest_key,
                model_slug=self.model.slug,
                mode=mode,
                calls_count=calls,
                prompt_tokens=p_tok,
                cached_tokens=c_tok,
                completion_tokens=o_tok,
                cost_micro_cny=cost,
                status=status,
                error_msg=default_status_note(status, error_msg),
            )
        )
        db.commit()
        return cost, get_guest_daily_quota(db, self.guest_key)

    def abort(self, mode: str, _ref: str = "", error_msg: str = ""):
        clean_err = default_status_note("error", error_msg)
        if clean_err:
            logging.getLogger("poe2lab.ai").warning(
                "[AI_ERROR] guest=%s mode=%s model=%s calls=%s err=%s",
                self.guest_key, mode, self.model.model_name, len(self.records), clean_err,
            )
        try:
            with database.SessionLocal() as db:
                self.settle(db, mode=mode, usage_summary=self.summary(), status="error", error_msg=clean_err)
        except Exception:
            logging.getLogger(__name__).exception("游客试问用量清理失败")
