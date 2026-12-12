"""按北京时间计费。先在数据库中占用预算，再在同一请求的专家线程间分配。"""
from __future__ import annotations

import logging
import threading
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from server import database
from server.billing import SOL_MODEL, calculate_cost_micro_cny, cny_to_micro, lock_budget, micro_to_cny, settle_chat_usage, sol_micro, usage_cost
from server.config import settings
from server.models import BudgetHold, UsageLog, User, utcnow
from server.request_context import UsageCollector

CST = timezone(timedelta(hours=8))


def day_start(now: datetime) -> datetime:
    return now.astimezone(CST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def totals(db, now, uid=None):
    spent = select(func.coalesce(func.sum(UsageLog.cost_micro_cny), 0)).where(UsageLog.created_at >= day_start(now))
    held = select(func.coalesce(func.sum(BudgetHold.amount), 0)).where(BudgetHold.expires_at > now)
    if uid is not None:
        spent = spent.where(UsageLog.user_id == uid)
        held = held.where(BudgetHold.user_id == uid)
    return int(db.scalar(spent)), int(db.scalar(held))


def overview(db):
    now = utcnow()
    spent, held = totals(db, now)
    by_mode = db.execute(select(UsageLog.mode, func.sum(UsageLog.cost_micro_cny))
                         .where(UsageLog.created_at >= day_start(now)).group_by(UsageLog.mode))
    return dict(request=settings.ai_request_cny, daily=settings.ai_user_daily_cny, site=settings.ai_site_daily_cny,
                spent=micro_to_cny(spent), held=micro_to_cny(held),
                warning=(spent + held) * 5 >= cny_to_micro(settings.ai_site_daily_cny) * 4,
                by_mode={mode: micro_to_cny(cost) for mode, cost in by_mode})


def reserve(db, user_id, model):
    # 仅在短事务内串行入场，绝不持有写锁等待 AI。调用方和提问一起提交。
    lock_budget(db)
    now = utcnow()
    db.execute(delete(BudgetHold).where(BudgetHold.expires_at <= now).execution_options(synchronize_session=False))
    spent, held = totals(db, now)
    own, pending = totals(db, now, user_id)
    balance = db.scalar(select(User.balance_micro_cny).where(User.id == user_id, User.is_active.is_(True))) or 0
    amount = min(cny_to_micro(settings.ai_request_cny), cny_to_micro(settings.ai_site_daily_cny) - spent - held,
                 cny_to_micro(settings.ai_user_daily_cny) - own - pending, balance - pending)
    if amount < max(1, cny_to_micro(settings.min_balance_to_chat_cny)):
        db.rollback()
        raise HTTPException(429, '当前可用 AI 预算不足，请等待进行中的任务结束或北京时间零点重置')
    hold = BudgetHold(user_id=user_id, amount=amount, expires_at=now + timedelta(hours=2))
    db.add(hold)
    db.flush()
    return RequestBudget(hold, model)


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
        self.price = dict(input_price_cny_per_1m=model.input_price_cny_per_1m,
                          cached_input_price_cny_per_1m=model.cached_input_price_cny_per_1m,
                          output_price_cny_per_1m=model.output_price_cny_per_1m)

    def limit_output(self, prompt, requested):
        # 同线程从流式回退到同步时替换原预估；并发专家不能复用彼此的额度。
        tid = threading.get_ident()
        with self._lock:
            self.pending.pop(tid, None)
            usage = self.summary()
            spent = usage_cost(usage, self.model.model_name, self.price)
            available = self.amount - spent - sum(self.pending.values())
            input_cost = calculate_cost_micro_cny(prompt, 0, 0, **self.price)
            output_price = Decimal(str(self.price['output_price_cny_per_1m']))
            if self.model.model_name == SOL_MODEL:
                # 请求使用默认 30m 策略，预留可能的写入费，结算仅认实际报告的写入量。
                input_cost = sol_micro(prompt, 0, 0, write_30m=prompt)
                output_price = Decimal(15 if prompt > 272_000 else 10)
            cap = min(requested or 16384, 16384)
            if output_price > 0:
                cap = min(cap, int(Decimal(available - input_cost) / output_price))
            if available < input_cost or cap < 1 or utcnow() >= self.expires:
                raise HTTPException(429, '本次 AI 预算不足，请缩短上下文或改用单专家模式')
            self.pending[tid] = input_cost + int((cap * output_price).__ceil__())
            return cap

    def add(self, **record):
        with self._lock:
            super().add(**record)
            self.pending.pop(threading.get_ident(), None)

    def abort(self, mode, ref):
        """仅当预占仍存在才写失败用量，避免报错或断流后重复结算。"""
        try:
            with database.SessionLocal() as db:
                if db.get(BudgetHold, self.hold_id) is not None:
                    settle_chat_usage(db, user_id=self.user_id, model_cfg=self.model, conversation_id=ref,
                                      mode=mode, status='error', usage_summary=self.summary(), budget=self)
        except Exception:
            logging.getLogger(__name__).exception('AI 预算清理失败，等待过期回收')
