"""微元精确计费、并发防刷锁、账本原子扣减与卡密/邀请码核销。"""
from __future__ import annotations

import re
import secrets
import string
import sys
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING

from sqlalchemy import case, func, select, text, update
from sqlalchemy.orm import Session

from server.config import settings
from server.model_display import mask_public_model_label
from server.models import BudgetHold, LLMModel, RedeemClaim, RedeemCode, SiteSetting, UsageLog, User, WalletLedger

_QUOTA_KEY_FREE_BETA = "free_beta_mode"
_QUOTA_KEY_USER_DAILY = "daily_free_ai_calls"
_QUOTA_KEY_GUEST_DAILY = "guest_daily_free_ai_calls"

CST = timezone(timedelta(hours=8))
GUEST_DAILY_VISION_LIMIT = 5
MEMBER_DAILY_VISION_LIMIT = 30


def day_start(now: datetime) -> datetime:
    return now.astimezone(CST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def mode_call_weight(mode: str) -> int:
    """不同 AI 功能的每日计次权重：装备截图 OCR 免费（0 次），多专家深度联审计 2 次，其余统一计 1 次。"""
    m = (mode or "single").strip().lower()
    if m == "craft_ocr":
        return 0
    if m in ("auto", "multi"):
        return 2
    return 1


def weighted_calls_expr(mode_col):
    return func.coalesce(
        func.sum(
            case(
                (mode_col == "craft_ocr", 0),
                (mode_col.in_(("auto", "multi")), 2),
                else_=1,
            )
        ),
        0,
    )


def get_quota_policy(db: Session | None) -> dict:
    """读取当前站点公测免费按次策略（数据库 SiteSetting 优先，兜底 config/.env）。"""
    rows: dict[str, str] = {}
    if db is not None:
        try:
            found = db.execute(
                select(SiteSetting).where(
                    SiteSetting.key.in_([_QUOTA_KEY_FREE_BETA, _QUOTA_KEY_USER_DAILY, _QUOTA_KEY_GUEST_DAILY])
                )
            ).scalars().all()
            rows = {r.key: (r.value or "").strip() for r in found}
        except Exception:
            rows = {}

    def _b(key: str, default: bool) -> bool:
        raw = rows.get(key)
        if not raw:
            return default
        return raw.lower() in ("1", "true", "yes", "on")

    def _i(key: str, default: int, lo: int, hi: int) -> int:
        raw = rows.get(key)
        if not raw:
            return max(lo, min(hi, int(default)))
        try:
            return max(lo, min(hi, int(raw)))
        except ValueError:
            return max(lo, min(hi, int(default)))

    return {
        "free_beta_mode": _b(_QUOTA_KEY_FREE_BETA, settings.free_beta_mode),
        "daily_free_ai_calls": _i(_QUOTA_KEY_USER_DAILY, settings.daily_free_ai_calls, 1, 500),
        "guest_daily_free_ai_calls": _i(_QUOTA_KEY_GUEST_DAILY, settings.guest_daily_free_ai_calls, 0, 50),
    }


def save_quota_policy(db: Session, *, free_beta_mode: bool, daily_free_ai_calls: int, guest_daily_free_ai_calls: int) -> dict:
    """管理员在线更新公测免费次数策略（立即生效，无需重启）。"""
    pairs = {
        _QUOTA_KEY_FREE_BETA: "true" if free_beta_mode else "false",
        _QUOTA_KEY_USER_DAILY: str(max(1, min(500, int(daily_free_ai_calls)))),
        _QUOTA_KEY_GUEST_DAILY: str(max(0, min(50, int(guest_daily_free_ai_calls)))),
    }
    for k, v in pairs.items():
        obj = db.get(SiteSetting, k)
        if obj is None:
            db.add(SiteSetting(key=k, value=v))
        else:
            obj.value = v
    db.commit()
    return get_quota_policy(db)

MICRO_PER_CNY = 1_000_000

# 官方/中转站标准目录单价（元 / 1M Token）
SOL_MODEL = 'gpt-6.2-sol'
ASTRA_MODEL = 'gpt-6.3-astra'
ASTRA_DEFAULT_PRICES = (0.68, 0.034, 3.40)  # 普通输入 / 缓存读取(5%) / 输出；缓存写入按 1.25x = ¥0.85


def apply_catalog(model):
    name = (getattr(model, "model_name", "") or "").strip().lower()
    if name == SOL_MODEL:
        model.input_price_cny_per_1m = 2.0
        model.cached_input_price_cny_per_1m = 0.1
        model.output_price_cny_per_1m = 10.0
    elif name == ASTRA_MODEL:
        cur = (
            round(float(getattr(model, "input_price_cny_per_1m", 0) or 0), 4),
            round(float(getattr(model, "cached_input_price_cny_per_1m", 0) or 0), 4),
            round(float(getattr(model, "output_price_cny_per_1m", 0) or 0), 4),
        )
        # 仅在新建空白价或从 6.2-sol 默认目录价切过来时自动套用 6.3-astra 精准目录价；尊重站长自定义加价
        if cur in {(0.0, 0.0, 0.0), (2.0, 0.1, 10.0)}:
            model.input_price_cny_per_1m, model.cached_input_price_cny_per_1m, model.output_price_cny_per_1m = ASTRA_DEFAULT_PRICES


def sol_micro(prompt, cached, output, write_30m=0, write_12h=0):
    # 分别计算每一次上游调用，不能把多轮对话相加后套长上下文倍率。
    prompt = max(0, prompt)
    hit = min(prompt, max(0, cached))
    long = min(prompt - hit, max(0, write_12h))
    short = min(prompt - hit - long, max(0, write_30m))
    ordinary = prompt - hit - short - long
    tenths = ordinary * 20 + hit + short * 25 + long * 50
    if prompt > 272_000:
        tenths = tenths * 2 + max(0, output) * 150
    else:
        tenths += max(0, output) * 100
    return (tenths + 9) // 10


def astra_micro(prompt, cached, output, write_30m=0, write_12h=0, price=None):
    """gpt-6.3-astra 精确微元计费：支持缓存写入 1.25x（默认 ¥0.68 输入 / ¥0.85 缓写 / ¥0.034 缓读 / ¥3.40 输出）。"""
    prompt = max(0, int(prompt or 0))
    out = max(0, int(output or 0))
    if prompt == 0 and out == 0:
        return 0
    hit = min(prompt, max(0, int(cached or 0)))
    writes = min(prompt - hit, max(0, int(write_30m or 0)) + max(0, int(write_12h or 0)))
    ordinary = prompt - hit - writes
    p = price or {}
    in_rate = Decimal(str(max(0.0, float(p.get("input_price_cny_per_1m") or ASTRA_DEFAULT_PRICES[0]))))
    hit_rate = Decimal(str(max(0.0, float(p.get("cached_input_price_cny_per_1m") or ASTRA_DEFAULT_PRICES[1]))))
    out_rate = Decimal(str(max(0.0, float(p.get("output_price_cny_per_1m") or ASTRA_DEFAULT_PRICES[2]))))
    write_rate = in_rate * Decimal("1.25")
    total = (
        Decimal(ordinary) * in_rate
        + Decimal(hit) * hit_rate
        + Decimal(writes) * write_rate
        + Decimal(out) * out_rate
    )
    return int(total.to_integral_value(rounding=ROUND_CEILING))


def usage_cost(summary, model_name, price):
    name = (model_name or "").strip().lower()
    if name == SOL_MODEL:
        if summary.get('records'):
            return sum(sol_micro(r.prompt_tokens, r.cached_tokens, r.completion_tokens, r.write_30m, r.write_12h)
                       for r in summary['records'])
        return sol_micro(int(summary.get('prompt_tokens') or 0), int(summary.get('cached_tokens') or 0),
                         int(summary.get('completion_tokens') or 0))
    if name == ASTRA_MODEL:
        if summary.get('records'):
            return sum(astra_micro(r.prompt_tokens, r.cached_tokens, r.completion_tokens, r.write_30m, r.write_12h, price=price)
                       for r in summary['records'])
        return astra_micro(int(summary.get('prompt_tokens') or 0), int(summary.get('cached_tokens') or 0),
                           int(summary.get('completion_tokens') or 0), price=price)
    return calculate_cost_micro_cny(summary.get('prompt_tokens') or 0, summary.get('cached_tokens') or 0,
                                    summary.get('completion_tokens') or 0, **price)


def cny_to_micro(cny: float | Decimal) -> int:
    d = Decimal(str(cny))
    return int((d * Decimal(MICRO_PER_CNY)).to_integral_value(rounding=ROUND_CEILING))


def micro_to_cny(micro: int) -> float:
    return round(micro / MICRO_PER_CNY, 6)


def format_cny(micro: int, decimals: int = 4) -> str:
    val = micro / MICRO_PER_CNY
    return f"{val:.{decimals}f}"


def calculate_cost_micro_cny(
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
    *,
    input_price_cny_per_1m: float,
    cached_input_price_cny_per_1m: float,
    output_price_cny_per_1m: float,
) -> int:
    """精确计算消耗微元：1 元 = 1,000,000 微元，所以 1 token 的微元价 = 每百万 token 元价。"""
    p = max(0, int(prompt_tokens))
    c = max(0, min(p, int(cached_tokens)))
    uncached = p - c
    o = max(0, int(completion_tokens))
    if p == 0 and o == 0:
        return 0
    total = (
        Decimal(uncached) * Decimal(str(max(0.0, input_price_cny_per_1m)))
        + Decimal(c) * Decimal(str(max(0.0, cached_input_price_cny_per_1m)))
        + Decimal(o) * Decimal(str(max(0.0, output_price_cny_per_1m)))
    )
    # 向上取整到 1 微元，避免极小请求免费白嫖
    return int(total.to_integral_value(rounding=ROUND_CEILING))


class UserConcurrencyGuard:
    """限制同一用户/游客同时进行的 AI 对话数，防止并发多开绕过限额。"""

    def __init__(self, max_per_user: int = 1):
        self._lock = threading.Lock()
        self._active: dict[int | str, int] = {}
        self.max_per_user = max(1, max_per_user)

    def acquire(self, user_id: int | str) -> bool:
        with self._lock:
            cur = self._active.get(user_id, 0)
            if cur >= self.max_per_user:
                return False
            self._active[user_id] = cur + 1
            return True

    def release(self, user_id: int | str) -> None:
        with self._lock:
            cur = self._active.get(user_id, 0)
            if cur <= 1:
                self._active.pop(user_id, None)
            else:
                self._active[user_id] = cur - 1


concurrency_guard = UserConcurrencyGuard(settings.max_concurrent_chats_per_user)
guest_concurrency_guard = UserConcurrencyGuard(1)


def _lock_wallet(db: Session, user_id: int) -> User:
    """先取得写锁，再刷新可能在鉴权或上游调用前就已加载的余额。锁随账本事务释放。"""
    if db.get_bind().dialect.name == "sqlite":
        # SQLite 忽略 FOR UPDATE；空更新在当前事务中取得写锁，不另开事务。
        db.execute(
            update(User).where(User.id == user_id)
            .values(balance_micro_cny=User.balance_micro_cny)
            .execution_options(synchronize_session=False)
        )
    return db.execute(
        select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()


def precheck_user_balance(db: Session, user_id: int) -> tuple[bool, int]:
    """检查用户是否满足发起对话资格（公测免费按次模式或持有永不过期加油包时不拦截余额）。"""
    user = db.get(User, user_id)
    if not user or not user.is_active:
        return False, 0
    if get_quota_policy(db)["free_beta_mode"]:
        return True, user.balance_micro_cny
    if int(user.bonus_text_quota or 0) > 0 or int(user.bonus_vision_quota or 0) > 0:
        return True, user.balance_micro_cny
    min_micro = cny_to_micro(settings.min_balance_to_chat_cny)
    return user.balance_micro_cny >= min_micro, user.balance_micro_cny


def lock_budget(db: Session):
    # SQLite 通过预占清理和钱包更新取得写锁。Postgres 还要防止预占/账单跨查询切换。
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(802524)'))


_SECRET_PAT = re.compile(r"(Bearer\s+[A-Za-z0-9._\-]{8,}|sk-[A-Za-z0-9_\-]{12,}|[0-9a-f]{32,64})", re.I)


def sanitize_error_msg(raw: str, limit: int = 480) -> str:
    """脱敏后保留完整上游状态码、异常类型与失败原因，供管理后台与日志排查，绝不泄漏密钥。"""
    s = str(raw or "").strip()
    if not s:
        return ""
    s = _SECRET_PAT.sub("[REDACTED]", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def default_status_note(status: str, raw_error: str = "") -> str:
    """确保任何 error / cancelled 记录都不留空，便于后台直接定位问题。"""
    clean = sanitize_error_msg(raw_error)
    if clean:
        return clean
    if status == "cancelled":
        return "用户主动点击停止中止了本次生成"
    if status == "error":
        exc_type, exc_val, _ = sys.exc_info()
        if exc_type is not None:
            return sanitize_error_msg(f"{exc_type.__name__}: {exc_val}")
        return "请求异常中止（未捕获异常文本，请核查服务端日志）"
    return ""


def settle_chat_usage(
    db: Session,
    *,
    user_id: int,
    conversation_id: str,
    model_cfg: LLMModel,
    mode: str,
    usage_summary: dict,
    status: str = "ok",
    error_msg: str = "",
    commit: bool = True,
    budget=None,
) -> tuple[int, int]:
    """
    事务内原子扣费并写账单与用量日志。
    返回 (实扣微元, 扣费后剩余 balance_micro_cny)。
    commit=False 时由调用方将账本与回复一并提交。
    """
    p_tok = int(usage_summary.get("prompt_tokens") or 0)
    c_tok = int(usage_summary.get("cached_tokens") or 0)
    o_tok = int(usage_summary.get("completion_tokens") or 0)
    calls = int(usage_summary.get("calls_count") or 0)

    if budget is not None:
        lock_budget(db)
        model_cfg = budget.model
    price = budget.price if budget is not None else dict(
        input_price_cny_per_1m=model_cfg.input_price_cny_per_1m,
        cached_input_price_cny_per_1m=model_cfg.cached_input_price_cny_per_1m,
        output_price_cny_per_1m=model_cfg.output_price_cny_per_1m,
    )
    cost = usage_cost(usage_summary, model_cfg.model_name, price)

    user = _lock_wallet(db, user_id)
    policy = get_quota_policy(db)
    free_beta = bool(policy["free_beta_mode"])
    daily_limit = int(policy["daily_free_ai_calls"])
    m_low = (mode or "single").strip().lower()
    w = mode_call_weight(m_low)
    used_bonus_quota = False

    # 仅在本次调用成功（status == "ok"）且今日免费配额已耗尽时，无缝溢出扣减永不过期加油包（须在插入本次 UsageLog 前统计今日已用）
    if status == "ok":
        start = day_start(datetime.now(timezone.utc))
        if m_low == "craft_ocr":
            v_used = int(
                db.scalar(
                    select(func.count(UsageLog.id)).where(
                        UsageLog.user_id == user_id,
                        UsageLog.mode == "craft_ocr",
                        UsageLog.status == "ok",
                        UsageLog.created_at >= start,
                    )
                )
                or 0
            )
            if v_used >= MEMBER_DAILY_VISION_LIMIT and int(user.bonus_vision_quota or 0) > 0:
                user.bonus_vision_quota = max(0, int(user.bonus_vision_quota or 0) - 1)
                used_bonus_quota = True
        elif free_beta and w > 0:
            t_used = int(
                db.scalar(
                    select(weighted_calls_expr(UsageLog.mode)).where(
                        UsageLog.user_id == user_id,
                        UsageLog.status == "ok",
                        UsageLog.created_at >= start,
                    )
                )
                or 0
            )
            daily_left = max(0, daily_limit - t_used)
            overflow = max(0, w - daily_left)
            if overflow > 0 and int(user.bonus_text_quota or 0) > 0:
                user.bonus_text_quota = max(0, int(user.bonus_text_quota or 0) - overflow)
                used_bonus_quota = True
        elif (not free_beta) and w > 0 and int(user.bonus_text_quota or 0) >= w:
            user.bonus_text_quota = max(0, int(user.bonus_text_quota or 0) - w)
            used_bonus_quota = True

    charge = 0 if (free_beta or used_bonus_quota) else min(cost, user.balance_micro_cny)
    if budget is not None:
        hold = db.get(BudgetHold, budget.hold_id, with_for_update=True)
        if not hold or hold.user_id != user_id:
            raise RuntimeError("请求预算已失效，请重试")
        # 公测免费模式、加油包抵扣或失败请求均不从玩家钱包扣款，仅记录上游成本用于站长风控统计。
        charge = 0 if (free_beta or used_bonus_quota or status == "error") else min(cost, hold.amount, user.balance_micro_cny)
        db.delete(hold)

    # 记录完整用量日志
    usage_log = UsageLog(
        user_id=user_id,
        conversation_id='',
        model_slug=model_cfg.slug,
        mode=mode,
        calls_count=calls,
        prompt_tokens=p_tok,
        cached_tokens=c_tok,
        completion_tokens=o_tok,
        cost_micro_cny=cost,
        status=status,
        error_msg=default_status_note(status, error_msg),
    )
    db.add(usage_log)

    if charge > 0:
        # 余额最低扣到 0，同时统计真实消费额
        new_balance = max(0, user.balance_micro_cny - charge)
        actual_deducted = user.balance_micro_cny - new_balance
        user.balance_micro_cny = new_balance
        user.total_spent_micro_cny += actual_deducted
        user.total_requests += 1
        db.flush()
        db.add(
            WalletLedger(
                user_id=user_id,
                delta_micro_cny=-actual_deducted,
                balance_after_micro_cny=new_balance,
                entry_type="chat_cost",
                ref_id=str(usage_log.id),
                note=f"{mask_public_model_label(model_cfg.display_name)} ({mode}) · {p_tok}+{o_tok} 令牌",
            )
        )
    else:
        if status == "ok":
            user.total_requests += 1
        new_balance = user.balance_micro_cny

    if commit:
        db.commit()
    return charge, new_balance


def admin_adjust_balance(
    db: Session,
    *,
    user: User,
    delta_cny: float,
    note: str = "管理员调额",
    operator_id: int | None = None,
) -> int:
    delta_micro = int(round(Decimal(str(delta_cny)) * Decimal(MICRO_PER_CNY)))
    user = _lock_wallet(db, user.id)
    new_balance = max(0, user.balance_micro_cny + delta_micro)
    actual_delta = new_balance - user.balance_micro_cny
    user.balance_micro_cny = new_balance
    db.add(
        WalletLedger(
            user_id=user.id,
            delta_micro_cny=actual_delta,
            balance_after_micro_cny=new_balance,
            entry_type="admin_adjust",
            ref_id=str(operator_id or ""),
            note=(note or "管理员调额")[:256],
        )
    )
    db.commit()
    return new_balance


def generate_code_string(prefix: str = "P2L") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    parts = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3)]
    clean_prefix = "".join(ch for ch in (prefix or "P2L").upper() if ch in string.ascii_uppercase + string.digits)[:6]
    return f"{clean_prefix or 'P2L'}-" + "-".join(parts)


def redeem_code_for_user(db: Session, user: User, raw_code: str) -> tuple[int, int]:
    """核销充值卡密，返回 (增加微元, 核销后余额微元)。"""
    code_str = (raw_code or "").strip().upper()
    if not code_str:
        raise ValueError("请输入兑换码")
    rc = db.execute(select(RedeemCode).where(RedeemCode.code == code_str)).scalar_one_or_none()
    if not rc or not rc.is_active:
        raise ValueError("兑换码无效或已停用")
    if rc.code_type not in ("credit", "both"):
        raise ValueError("该码为注册邀请码，不可用于额度充值")
    if rc.expires_at:
        exp = rc.expires_at if rc.expires_at.tzinfo else rc.expires_at.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            raise ValueError("该兑换码已过期")
    if rc.used_count >= rc.max_uses:
        raise ValueError("该兑换码已被领完")
    user = _lock_wallet(db, user.id)
    exists = db.execute(
        select(RedeemClaim).where(RedeemClaim.code_id == rc.id, RedeemClaim.user_id == user.id)
    ).scalar_one_or_none()
    if exists:
        db.rollback()
        raise ValueError("你已经使用过该兑换码")

    # 原子条件更新防并发超领
    res = db.execute(
        update(RedeemCode)
        .where(RedeemCode.id == rc.id, RedeemCode.used_count < RedeemCode.max_uses, RedeemCode.is_active.is_(True))
        .values(used_count=RedeemCode.used_count + 1)
    )
    if res.rowcount != 1:
        db.rollback()
        raise ValueError("兑换码已被抢光，请重试")

    amount = max(0, rc.amount_micro_cny)
    user.balance_micro_cny += amount
    db.add(RedeemClaim(code_id=rc.id, user_id=user.id, amount_micro_cny=amount))
    db.add(
        WalletLedger(
            user_id=user.id,
            delta_micro_cny=amount,
            balance_after_micro_cny=user.balance_micro_cny,
            entry_type="redeem_code",
            ref_id=rc.code,
            note=f"兑换卡密 {rc.code}" + (f" ({rc.note})" if rc.note else ""),
        )
    )
    db.commit()
    return amount, user.balance_micro_cny
