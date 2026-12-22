"""腾讯国服（流放之路：降临）实时汇率与实盘行情自动采集引擎。

支持双数据源（按优先级）：
1. 主力源：服务端托管的国服实盘行情接口（覆盖 21 类 577 项真实国服每小时校验实盘）：
   - 接口地址与 Token 仅从服务端数据库 `site_settings`（`cn_market_api_base` / `cn_market_api_token`）
     或环境变量 `CN_MARKET_API_BASE` / `CN_MARKET_API_TOKEN` 读取，
     绝不写入源码、Git 仓库或下发至任何前端/桌面端！
2. 备用源：`poe.game.qq.com` Trade2 官盘采样（需 `CN_POESESSID` 环境变量）。
"""
from __future__ import annotations

import json
import os
import ssl
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from server.poe_ninja import load_cn_market_cache, save_cn_market_cache

CN_MARKET_BASE_SETTING_KEY = "cn_market_api_base"
CN_MARKET_TOKEN_SETTING_KEY = "cn_market_api_token"
_CN_LIVE_API_UA = "PoE2Lab/2.10 (+https://poe2lab.cc)"

_CN_LIVE_CAT_MAP: dict[str, str] = {
    "通货仓库": "通货",
    "征服者通货": "熔炉/血契印记",
    "深渊通货": "亵渎骨头",
    "神庙通货": "通货",
    "合金通货": "维金/符文合金",
    "星辉矿石": "维金/符文合金",
    "渡鸦之触": "熔炉/血契印记",
    "预兆": "预兆/仪式",
    "精华": "精华",
    "符文": "符文",
    "灵核": "灵魂核心",
    "液化情感": "液化情感",
    "催化剂": "裂隙催化剂",
    "地图碎片": "门票/碎片",
    "先驱徽记": "门票/碎片",
    "圣典": "先祖探险",
    "溶剂": "先祖探险",
    "秘术溶剂": "先祖探险",
    "凝视": "亵渎骨头",
    "血脉辅助宝石": "血脉辅助",
    "雕像": "雕像",
}

_TOKEN_CHECK_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

CN_HOST = "https://poe.game.qq.com"
CN_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 通过国服 Trade2 官方相对价值排序二分测量的核心硬通货（(trade_id, name_cn, name_en, lo_ex, hi_ex)）
CN_RATE_PROBES: list[tuple[str, str, str, int, int]] = [
    ("divine", "神圣石", "Divine Orb", 40, 420),
    ("chaos", "混沌石", "Chaos Orb", 1, 35),
    ("annul", "剥离石", "Orb of Annulment", 1, 100),
    ("vaal", "瓦尔宝珠", "Vaal Orb", 1, 20),
    ("chance", "机会石", "Orb of Chance", 1, 20),
    ("alch", "点金石", "Orb of Alchemy", 1, 12),
    ("regal", "富豪石", "Regal Orb", 1, 12),
]

# 直接从国服 Trade2 拉取真实在售中位价的终局高需求物品（(name_cn, name_en, category, query_patch)）
CN_DIRECT_ITEMS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("阿曼娜姆的凝视", "Amanamu's Gaze", "亵渎骨头", {"type": "埃曼纳姆的凝视"}),
    ("泰克罗德的凝视", "Tecrod's Gaze", "亵渎骨头", {"type": "特克罗的凝视"}),
    ("古加尔的凝视", "Kurgal's Gaze", "亵渎骨头", {"type": "古加尔的凝视"}),
    ("请愿碎片", "Petition Splinter", "预兆/仪式", {"type": "请愿碎片"}),
    ("符文碎片", "Runic Splinter", "门票/碎片", {"type": "符文碎片"}),
    ("猎首", "Headhunter", "核心暗金", {"name": "猎首", "type": "重革腰带"}),
]


class CNAuthExpiredError(RuntimeError):
    """POESESSID 失效或未登录。"""


class CNTradeSession:
    def __init__(self, poesessid: str, min_search_gap: float = 4.35):
        self.sid = (poesessid or "").strip()
        self.min_search_gap = max(2.0, float(min_search_gap))
        self._last_search_ts = 0.0
        self._ssl_ctx = ssl.create_default_context()

    def _headers(self, league: str = "") -> dict[str, str]:
        ref = f"{CN_HOST}/trade2/search/poe2/{urllib.parse.quote(league)}" if league else f"{CN_HOST}/trade2"
        return {
            "User-Agent": CN_UA,
            "Accept": "application/json, text/plain, */*",
            "Cookie": f"POESESSID={self.sid}",
            "Origin": CN_HOST,
            "Referer": ref,
            "X-Requested-With": "XMLHttpRequest",
        }

    def request_json(
        self,
        path: str,
        *,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        league: str = "",
        is_search: bool = False,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        if is_search:
            wait = self.min_search_gap - (time.time() - self._last_search_ts)
            if wait > 0:
                time.sleep(wait)
            self._last_search_ts = time.time()

        hdrs = self._headers(league)
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs["Content-Type"] = "application/json"

        req = urllib.request.Request(f"{CN_HOST}{path}", data=data, headers=hdrs, method=method)
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=self._ssl_ctx) as resp:
                    raw = resp.read().decode("utf-8", errors="ignore")
                    return json.loads(raw)
            except urllib.error.HTTPError as he:
                if he.code in (401, 403):
                    raise CNAuthExpiredError(f"腾讯国服 POESESSID 无效或已过期 (HTTP {he.code})") from he
                if he.code == 429 and attempt == 0:
                    retry_after = int(he.headers.get("Retry-After") or 12)
                    time.sleep(min(65, max(5, retry_after + 1)))
                    self._last_search_ts = time.time()
                    continue
                raise
        raise RuntimeError(f"请求国服接口失败: {path}")

    def pick_active_league(self) -> str:
        data = self.request_json("/api/trade2/data/leagues")
        leagues = data.get("result") or []
        for lg in leagues:
            lid = str(lg.get("id") or "").strip()
            if not lid:
                continue
            if "专家" in lid or "永久" in lid or "hardcore" in lid.lower() or "standard" in lid.lower():
                continue
            return lid
        if leagues and leagues[0].get("id"):
            return str(leagues[0]["id"])
        return "瓦尔克拉斯征服者"

    def probe_currency_exalted_rate(self, league: str, cur_id: str, lo: int, hi: int) -> float | None:
        """利用国服 Trade2 官方相对价格排序，精确测出 1 cur_id = ? 崇高石。"""
        q_path = f"/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        s = self.request_json(
            q_path,
            method="POST",
            league=league,
            is_search=True,
            body={
                "query": {
                    "status": {"option": "available"},
                    "filters": {
                        "trade_filters": {
                            "filters": {"price": {"min": 1, "max": 1, "option": cur_id}}
                        }
                    },
                },
                "sort": {"price": "asc"},
            },
        )
        ids = s.get("result") or []
        if not ids:
            return None
        time.sleep(1.0)
        f = self.request_json(
            f"/api/trade2/fetch/{ids[0]}?query={urllib.parse.quote(s['id'])}&realm=poe2",
            league=league,
        )
        results = f.get("result") or []
        if not results:
            return None
        ent = results[0]
        item_id = ent.get("id")
        acct = (ent.get("listing") or {}).get("account", {}).get("name") or ""
        base_type = (ent.get("item") or {}).get("baseType") or ""
        if not (item_id and acct and base_type):
            return None

        # 快速检查上界是否够大（防止赛季后期物价膨胀）
        low, high = int(lo), int(hi)
        while high - low > 1:
            mid = (low + high) // 2
            res = self.request_json(
                q_path,
                method="POST",
                league=league,
                is_search=True,
                body={
                    "query": {
                        "status": {"option": "available"},
                        "type": base_type,
                        "filters": {
                            "trade_filters": {
                                "filters": {
                                    "account": {"input": acct},
                                    "price": {"min": mid},
                                }
                            }
                        },
                    },
                    "sort": {"price": "asc"},
                },
            )
            if item_id in (res.get("result") or []):
                low = mid
            else:
                high = mid
        return float(low)

    def fetch_direct_item_median(
        self,
        league: str,
        query_patch: dict[str, Any],
        d2e: float,
        c2e: float,
    ) -> tuple[float, int] | None:
        """查询某件国服在售物品前 10 条最低挂单的中位价（返回 (divine_val, total_listings)）。"""
        q_path = f"/api/trade2/search/poe2/{urllib.parse.quote(league)}"
        q_obj: dict[str, Any] = {"status": {"option": "available"}}
        q_obj.update(query_patch)
        s = self.request_json(
            q_path,
            method="POST",
            league=league,
            is_search=True,
            body={"query": q_obj, "sort": {"price": "asc"}},
        )
        ids = (s.get("result") or [])[:10]
        total = int(s.get("total") or 0)
        if not ids:
            return None
        time.sleep(1.0)
        f = self.request_json(
            f"/api/trade2/fetch/{','.join(ids)}?query={urllib.parse.quote(s['id'])}&realm=poe2",
            league=league,
        )
        div_vals: list[float] = []
        for ent in (f.get("result") or []):
            pr = (ent.get("listing") or {}).get("price") or {}
            amt = float(pr.get("amount") or 0)
            cur = str(pr.get("currency") or "").lower()
            if amt <= 0:
                continue
            if "divine" in cur:
                div_vals.append(amt)
            elif "exalted" in cur and d2e > 0:
                div_vals.append(amt / d2e)
            elif "chaos" in cur and d2e > 0:
                div_vals.append((amt * c2e) / d2e)
        if not div_vals:
            return None
        return round(statistics.median(div_vals), 4), total


def mask_cn_market_token(token: str) -> str:
    t = (token or "").strip()
    if not t:
        return ""
    if len(t) <= 10:
        return "*" * len(t)
    return f"{t[:6]}****{t[-4:]}"


def _read_site_setting(key: str, db: Any = None) -> str:
    try:
        from server.models import SiteSetting

        if db is not None:
            row = db.get(SiteSetting, key)
            if row and (row.value or "").strip():
                return str(row.value).strip()
        else:
            from server.database import SessionLocal

            sess = SessionLocal()
            try:
                row = sess.get(SiteSetting, key)
                if row and (row.value or "").strip():
                    return str(row.value).strip()
            finally:
                sess.close()
    except Exception:
        pass
    return ""


def _write_site_setting(db: Any, key: str, value: str) -> str:
    from server.models import SiteSetting, utcnow

    clean = (value or "").strip()
    row = db.get(SiteSetting, key)
    if row is None:
        db.add(SiteSetting(key=key, value=clean))
    else:
        row.value = clean
        row.updated_at = utcnow()
    db.commit()
    return clean


def get_cn_market_api_base(db: Any = None) -> str:
    """读取服务端托管的国服实盘接口基地址（仅存数据库 SiteSetting 或环境变量）。"""
    val = _read_site_setting(CN_MARKET_BASE_SETTING_KEY, db)
    if val:
        return val.rstrip("/")
    return (os.environ.get("CN_MARKET_API_BASE") or "").strip().rstrip("/")


def save_cn_market_api_base(db: Any, base_url: str) -> str:
    clean = (base_url or "").strip().rstrip("/")
    _write_site_setting(db, CN_MARKET_BASE_SETTING_KEY, clean)
    _TOKEN_CHECK_CACHE.clear()
    return clean


def get_cn_market_api_token(db: Any = None) -> str:
    """从数据库 SiteSetting 读取国服实盘 API Token，兜底读取环境变量 CN_MARKET_API_TOKEN。"""
    tok = _read_site_setting(CN_MARKET_TOKEN_SETTING_KEY, db)
    if tok:
        return tok
    return (os.environ.get("CN_MARKET_API_TOKEN") or "").strip()


def save_cn_market_api_token(db: Any, token: str) -> str:
    """将国服实盘 API Token 持久化至数据库 SiteSetting（绝不落盘到源码或前端）。"""
    clean = _write_site_setting(db, CN_MARKET_TOKEN_SETTING_KEY, token)
    _TOKEN_CHECK_CACHE.clear()
    return clean


def _cn_live_api_get_json(
    path_and_query: str,
    *,
    token: str = "",
    base_url: str = "",
    db: Any = None,
    timeout: float = 18.0,
) -> Any:
    host = (base_url or "").strip().rstrip("/") or get_cn_market_api_base(db)
    if not host:
        raise ValueError("未配置国服实盘行情接口地址（CN_MARKET_API_BASE）")
    hdrs = {
        "User-Agent": _CN_LIVE_API_UA,
        "Accept": "application/json, text/plain, */*",
    }
    if token:
        hdrs["X-API-Token"] = token.strip()
    req = urllib.request.Request(f"{host}{path_and_query}", headers=hdrs, method="GET")
    ssl_ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as he:
        body_snippet = ""
        try:
            body_snippet = he.read().decode("utf-8", errors="ignore")[:180]
        except Exception:
            pass
        if he.code in (401, 403):
            raise CNAuthExpiredError(
                f"国服实盘 API Token 无效或已过期 (HTTP {he.code})"
                + (f": {body_snippet}" if body_snippet else "")
            ) from he
        raise RuntimeError(f"国服实盘接口异常 HTTP {he.code}: {body_snippet}") from he


def check_cn_market_api_token(
    token: str,
    *,
    base_url: str = "",
    db: Any = None,
    force: bool = False,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """校验国服实盘 API Token 有效性并计算到期剩余天数（带 10 分钟内存缓存）。"""
    tok = (token or "").strip()
    if not tok:
        return {
            "configured": False,
            "valid": False,
            "username": "",
            "expires_at": "",
            "days_left": None,
            "expiring_soon": False,
            "error": "未配置 API Token",
        }
    now = time.time()
    cached = _TOKEN_CHECK_CACHE.get(tok)
    if (not force) and cached and (now - cached[0]) < 600:
        return dict(cached[1])

    q = urllib.parse.urlencode({"token": tok})
    try:
        data = _cn_live_api_get_json(f"/api/check-token?{q}", base_url=base_url, db=db, timeout=timeout)
    except CNAuthExpiredError as ae:
        res = {
            "configured": True,
            "valid": False,
            "username": "",
            "expires_at": "",
            "days_left": 0,
            "expiring_soon": True,
            "error": str(ae),
        }
        _TOKEN_CHECK_CACHE[tok] = (now, res)
        return dict(res)
    except Exception as exc:
        return {
            "configured": True,
            "valid": False,
            "username": "",
            "expires_at": "",
            "days_left": None,
            "expiring_soon": False,
            "error": f"校验失败：{str(exc)[:160]}",
        }

    valid = bool(isinstance(data, dict) and data.get("valid"))
    username = str((data or {}).get("username") or "").strip() if isinstance(data, dict) else ""
    expires_at = str((data or {}).get("expires_at") or "").strip() if isinstance(data, dict) else ""
    days_left: float | None = None
    expiring_soon = False
    if expires_at:
        try:
            cst = timezone(timedelta(hours=8))
            dt = datetime.strptime(expires_at[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=cst)
            delta_days = (dt - datetime.now(cst)).total_seconds() / 86400.0
            days_left = round(delta_days, 1)
            expiring_soon = delta_days <= 7.0
        except Exception:
            pass
    err_msg = ""
    if not valid:
        err_msg = str((data or {}).get("message") or (data or {}).get("error") or "Token 无效或已过期")
    res = {
        "configured": True,
        "valid": valid,
        "username": username,
        "expires_at": expires_at,
        "days_left": days_left,
        "expiring_soon": expiring_soon,
        "error": err_msg,
    }
    _TOKEN_CHECK_CACHE[tok] = (now, res)
    return dict(res)


def _safe_pos_float(val: Any) -> float:
    try:
        f = float(val)
        return f if f > 0 else 0.0
    except Exception:
        return 0.0


def _pick_cn_live_price(item: dict[str, Any]) -> tuple[float, float, float]:
    """从单条国服实盘校验行情提取稳健价格 (price_in_unit, buy1, sell1)。

    处理规则：
    - 崇高石 (Exalted Orb) 在以 E 计价的体系下 buy1=sell1=0，固定返回 1.0 E；
    - 买卖一同时有效且点差 <= 1.5x 时取 (buy1+sell1)/2 真实中位价；
    - 买卖一点差异常拉大（如魔镜低价挂单扰动）时取 [buy1, sell1, buy_avg, sell_avg] 稳健中位数；
    - 单边挂单（如不朽之皮 buy1=823, sell1=0）优先取有效侧，避免除以 2 腰斩；
    - 若最新双边均 0，依次回退 buy_avg / sell_avg / buy_avg_12h / sell_avg_12h / prev_buy1。
    """
    en = str(item.get("engname") or "").strip().lower()
    cn = str(item.get("item_name") or "").strip()
    unit = str(item.get("currency_unit") or "e").strip().lower()
    b1 = _safe_pos_float(item.get("latest_buy1"))
    s1 = _safe_pos_float(item.get("latest_sell1"))
    ba = _safe_pos_float(item.get("buy_avg"))
    sa = _safe_pos_float(item.get("sell_avg"))

    if (en == "exalted orb" or cn == "崇高石") and unit in ("e", "exalted", ""):
        return 1.0, 1.0, 1.0

    if b1 > 0 and s1 > 0:
        ratio = max(b1, s1) / min(b1, s1)
        if ratio <= 1.5:
            return (b1 + s1) / 2.0, b1, s1
        cands = [x for x in (b1, s1, ba, sa) if x > 0]
        return float(statistics.median(cands)), b1, s1

    if b1 > 0:
        anom = int(item.get("anomaly_count") or 0)
        if anom > 0 and ba > 0 and (b1 / ba > 2.5 or ba / b1 > 2.5):
            return (b1 + ba) / 2.0, b1, s1
        return b1, b1, s1

    if s1 > 0:
        anom = int(item.get("anomaly_count") or 0)
        if anom > 0 and sa > 0 and (s1 / sa > 2.5 or sa / s1 > 2.5):
            return (s1 + sa) / 2.0, b1, s1
        return s1, b1, s1

    for fb_key in ("buy_avg", "sell_avg", "buy_avg_12h", "sell_avg_12h", "prev_buy1", "buy_avg_24h", "sell_avg_24h"):
        fb = _safe_pos_float(item.get(fb_key))
        if fb > 0:
            return fb, b1, s1
    return 0.0, 0.0, 0.0


def _normalize_cn_live_to_dce(
    val_unit: float,
    unit: str,
    d2e: float,
    c2e: float,
    *,
    is_divine: bool = False,
    is_exalted: bool = False,
    is_chaos: bool = False,
) -> tuple[float, float, float]:
    """将国服实盘原始单价 (e / d / c) 精确换算为 (divine, chaos, exalted)。"""
    d2e_safe = max(10.0, float(d2e))
    c2e_safe = max(0.5, float(c2e))
    d2c_safe = d2e_safe / c2e_safe

    if is_divine:
        return 1.0, round(d2c_safe, 2), round(d2e_safe, 2)
    if is_exalted:
        return round(1.0 / d2e_safe, 4), round(1.0 / c2e_safe, 2), 1.0
    if is_chaos:
        return round(c2e_safe / d2e_safe, 4), 1.0, round(c2e_safe, 2)

    u = (unit or "e").strip().lower()
    if u in ("d", "div", "divine"):
        ex_v = val_unit * d2e_safe
        div_v = val_unit
        ch_v = val_unit * d2c_safe
    elif u in ("c", "chaos"):
        ex_v = val_unit * c2e_safe
        div_v = ex_v / d2e_safe
        ch_v = val_unit
    else:
        ex_v = val_unit
        div_v = ex_v / d2e_safe
        ch_v = ex_v / c2e_safe
    return round(div_v, 4), round(ch_v, 2), round(ex_v, 2)


def refresh_cn_market_from_live_api(
    token: str = "",
    league: str = "",
    base_url: str = "",
    db: Any = None,
) -> dict[str, Any]:
    """从服务端托管国服实盘接口拉取 PoE2 腾讯国服全量校验实盘（21 类 ~577 项）并落盘缓存。"""
    tok = (token or "").strip() or get_cn_market_api_token(db)
    if not tok:
        raise ValueError("未配置国服实盘 API Token，无法同步国服实盘")

    raw_data = _cn_live_api_get_json(
        "/api/summary_validate?version=2",
        token=tok,
        base_url=base_url,
        db=db,
        timeout=22.0,
    )
    groups = raw_data if isinstance(raw_data, list) else (
        raw_data.get("categories") or raw_data.get("data") or []
        if isinstance(raw_data, dict)
        else []
    )
    if not isinstance(groups, list) or not groups:
        raise RuntimeError("国服实盘接口返回空分组数据，已保留旧缓存")

    # 第一遍：精确提取神圣石 (Divine Orb) 与混沌石 (Chaos Orb) 对崇高石的真实国服汇率
    measured_d2e = 0.0
    measured_c2e = 0.0
    for grp in groups:
        for it in (grp.get("items") or []):
            if not isinstance(it, dict):
                continue
            en = str(it.get("engname") or "").strip().lower()
            cn = str(it.get("item_name") or "").strip()
            unit = str(it.get("currency_unit") or "e").strip().lower()
            if en == "divine orb" or cn == "神圣石":
                val, _, _ = _pick_cn_live_price(it)
                if val > 10 and unit in ("e", "exalted", ""):
                    measured_d2e = val
            elif en == "chaos orb" or cn == "混沌石":
                val, _, _ = _pick_cn_live_price(it)
                if val > 0.2 and unit in ("e", "exalted", ""):
                    measured_c2e = val

    if measured_d2e <= 10:
        prev = load_cn_market_cache()
        prev_de = float((prev.get("rates") or {}).get("divine_to_exalted") or 0)
        if prev_de > 10:
            measured_d2e = prev_de
        else:
            raise RuntimeError("未能从国服实盘接口识别出有效的神圣石汇率")
    if measured_c2e <= 0.2:
        measured_c2e = max(1.0, round(measured_d2e / 20.0, 2))
    d2c = round(measured_d2e / max(0.5, measured_c2e), 2)

    # 第二遍：全量清洗 21 分类 ~577 项实盘条目
    items: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for grp in groups:
        raw_cat = str(grp.get("category_label") or "").strip()
        cat_zh = _CN_LIVE_CAT_MAP.get(raw_cat, raw_cat or "通货")
        for it in (grp.get("items") or []):
            if not isinstance(it, dict):
                continue
            name_cn = str(it.get("item_name") or "").strip()
            name_en = str(it.get("engname") or "").strip()
            if not (name_cn or name_en):
                continue
            dedup_key = (name_en.lower() or name_cn)
            if dedup_key in seen_keys:
                continue

            en_low = name_en.lower()
            is_div = (en_low == "divine orb" or name_cn == "神圣石")
            is_ex = (en_low == "exalted orb" or name_cn == "崇高石")
            is_ch = (en_low == "chaos orb" or name_cn == "混沌石")

            unit = str(it.get("currency_unit") or "e").strip().lower()
            val_unit, b1, s1 = _pick_cn_live_price(it)
            if val_unit <= 0 and not (is_div or is_ex or is_ch):
                continue

            div_v, ch_v, ex_v = _normalize_cn_live_to_dce(
                val_unit,
                unit,
                measured_d2e,
                measured_c2e,
                is_divine=is_div,
                is_exalted=is_ex,
                is_chaos=is_ch,
            )
            if div_v <= 0 and ex_v <= 0:
                continue

            seen_keys.add(dedup_key)
            change_pct = it.get("buy_avg_ratio")
            if change_pct is None:
                change_pct = it.get("sell_avg_ratio")
            rec: dict[str, Any] = {
                "name_cn": name_cn or name_en,
                "name_en": name_en,
                "category": cat_zh,
                "divine": div_v,
                "chaos": ch_v,
                "exalted": ex_v,
                "listings": 9999 if (b1 > 0 and s1 > 0) else 100,
                "buy1": b1,
                "sell1": s1,
                "currency_unit": unit,
                "latest_datetime": str(it.get("latest_datetime") or "").strip(),
            }
            if change_pct is not None:
                try:
                    rec["change_pct"] = round(float(change_pct), 2)
                except Exception:
                    pass
            items.append(rec)

    if len(items) < 20:
        raise RuntimeError(f"国服实盘有效条目过少（仅 {len(items)} 项），已保留旧缓存")

    target_league = (league or "").strip() or "瓦尔克拉斯征服者"
    return save_cn_market_cache({
        "provider": "cn_live_api",
        "source": f"国服实盘行情 ({len(items)} 项 · 自动同步)",
        "league": target_league,
        "rates": {
            "divine_to_exalted": round(measured_d2e, 2),
            "divine_to_chaos": round(d2c, 2),
            "chaos_to_exalted": round(measured_c2e, 2),
        },
        "items": items,
    })


def refresh_cn_market_cache(
    poesessid: str = "",
    league: str = "",
    cn_api_token: str = "",
    db: Any = None,
) -> dict[str, Any]:
    """执行一次完整的腾讯国服实时汇率与实盘行情采集并持久化到本地缓存。

    优先使用已配置的国服实盘托管接口（21 类 ~577 项真实每小时实盘），
    未配置时回退至 `CN_POESESSID` 腾讯官盘探测。
    """
    api_tok = (cn_api_token or "").strip() or get_cn_market_api_token(db)
    if api_tok and get_cn_market_api_base(db):
        return refresh_cn_market_from_live_api(token=api_tok, league=league, db=db)

    sid = (poesessid or os.environ.get("CN_POESESSID") or "").strip()
    if not sid:
        raise ValueError("未配置国服实盘 API 或 CN_POESESSID，无法自动同步腾讯国服实盘")

    sess = CNTradeSession(sid, min_search_gap=4.35)
    target_league = (league or "").strip() or sess.pick_active_league()

    # 1) 精确探测核心硬通货对崇高石的官盘实时汇率
    measured_ex: dict[str, float] = {"exalted": 1.0}
    for idx, (cur_id, _cn, _en, lo, hi) in enumerate(CN_RATE_PROBES):
        try:
            val = sess.probe_currency_exalted_rate(target_league, cur_id, lo, hi)
            if val is not None and val > 0:
                measured_ex[cur_id] = val
        except CNAuthExpiredError:
            raise
        except Exception:
            continue
        # 测完神圣石 + 混沌石后先落盘一份初版实盘汇率，前端 1 分钟内即可看到官盘数据
        if idx == 1 and float(measured_ex.get("divine") or 0) > 5:
            _d2e = float(measured_ex["divine"])
            _c2e = float(measured_ex.get("chaos") or max(1.0, round(_d2e / 40.0, 2)))
            _d2c = round(_d2e / max(0.5, _c2e), 2)
            try:
                save_cn_market_cache({
                    "source": "poe.game.qq.com (腾讯国服官盘自动同步)",
                    "league": target_league,
                    "rates": {
                        "divine_to_exalted": round(_d2e, 2),
                        "divine_to_chaos": round(_d2c, 2),
                        "chaos_to_exalted": round(_c2e, 2),
                    },
                    "items": [
                        {"name_cn": "神圣石", "name_en": "Divine Orb", "category": "通货", "divine": 1.0, "chaos": _d2c, "exalted": round(_d2e, 2), "listings": 9999},
                        {"name_cn": "崇高石", "name_en": "Exalted Orb", "category": "通货", "divine": round(1.0 / _d2e, 4), "chaos": round(1.0 / max(0.5, _c2e), 2), "exalted": 1.0, "listings": 9999},
                        {"name_cn": "混沌石", "name_en": "Chaos Orb", "category": "通货", "divine": round(_c2e / _d2e, 4), "chaos": 1.0, "exalted": round(_c2e, 2), "listings": 9999},
                    ],
                })
            except Exception:
                pass

    d2e = float(measured_ex.get("divine") or 0)
    if d2e <= 5:
        # 兜底读取旧缓存汇率，不覆盖有效数据
        prev = load_cn_market_cache()
        if prev.get("available") and (prev.get("rates") or {}).get("divine_to_exalted"):
            return prev
        raise RuntimeError("未能测出有效的国服神圣石汇率")

    c2e = float(measured_ex.get("chaos") or max(1.0, round(d2e / 40.0, 2)))
    d2c = round(d2e / max(0.5, c2e), 2)

    items: list[dict[str, Any]] = [
        {
            "name_cn": "崇高石",
            "name_en": "Exalted Orb",
            "category": "通货",
            "divine": round(1.0 / d2e, 4),
            "chaos": round(1.0 / max(0.5, c2e), 2),
            "exalted": 1.0,
            "listings": 9999,
        }
    ]
    for cur_id, name_cn, name_en, _lo, _hi in CN_RATE_PROBES:
        ex_v = measured_ex.get(cur_id)
        if not ex_v:
            continue
        div_v = 1.0 if cur_id == "divine" else round(ex_v / d2e, 4)
        ch_v = round(ex_v / max(0.5, c2e), 2)
        items.append({
            "name_cn": name_cn,
            "name_en": name_en,
            "category": "通货",
            "divine": div_v,
            "chaos": ch_v,
            "exalted": round(ex_v, 2),
            "listings": 9999,
        })

    # 2) 拉取核心可交易终局物品的国服真实挂单中位价
    for name_cn, name_en, cat_zh, q_patch in CN_DIRECT_ITEMS:
        try:
            got = sess.fetch_direct_item_median(target_league, q_patch, d2e, c2e)
            if got:
                div_v, total_cnt = got
                items.append({
                    "name_cn": name_cn,
                    "name_en": name_en,
                    "category": cat_zh,
                    "divine": round(div_v, 4),
                    "chaos": round(div_v * d2c, 2),
                    "exalted": round(div_v * d2e, 2),
                    "listings": total_cnt,
                })
        except CNAuthExpiredError:
            raise
        except Exception:
            continue

    return save_cn_market_cache({
        "source": "poe.game.qq.com (腾讯国服官盘自动同步)",
        "league": target_league,
        "rates": {
            "divine_to_exalted": round(d2e, 2),
            "divine_to_chaos": round(d2c, 2),
            "chaos_to_exalted": round(c2e, 2),
        },
        "items": items,
    })
