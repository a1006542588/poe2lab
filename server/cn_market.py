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
import math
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

_TOKEN_CHECK_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_CN_TZ = timezone(timedelta(hours=8))
_PUBLIC_SOURCE = "poecurrency.top"


def cn_public_summary_enabled() -> bool:
    """An explicit server opt-in. No implicit requests after an admin clears a key."""
    return (os.environ.get("CN_MARKET_ALLOW_PUBLIC") or "").strip().lower() in {"1", "true", "yes"}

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


def _cn_source_host(base_url: str) -> str:
    """Only publish a known provider label, never a configured URL or private host."""
    try:
        parsed = urllib.parse.urlsplit(base_url)
        host = (parsed.hostname or "").lower().rstrip(".")
        valid = (
            bool(host) and not parsed.username and not parsed.password
            and not parsed.query and not parsed.fragment
            and (parsed.port is None or parsed.port > 0)
            and (parsed.scheme == "https" or (
                parsed.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}
            ))
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("请配置有效的国服实盘 HTTPS 接口地址，不要在地址中包含凭证或查询参数。")
    return _PUBLIC_SOURCE if host == _PUBLIC_SOURCE or host.endswith("." + _PUBLIC_SOURCE) else ""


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
    _cn_source_host(host)
    hdrs = {
        "User-Agent": _CN_LIVE_API_UA,
        "Accept": "application/json, text/plain, */*",
    }
    try:
        req = urllib.request.Request(f"{host}{path_and_query}", headers=hdrs, method="GET")
        if token:
            req.add_unredirected_header("X-API-Token", token.strip())
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
            if resp.geturl() != req.full_url:
                raise RuntimeError("国服实盘接口发生重定向，请直接配置最终接口地址。")
            raw = resp.read().decode("utf-8-sig")
            return json.loads(raw)
    except urllib.error.HTTPError as he:
        # The service may echo a token or private endpoint in the response body.
        # These errors reach both the public auto-refresh status and server logs.
        if he.code in (401, 403):
            raise CNAuthExpiredError(f"国服实盘 API Token 无效或已过期 (HTTP {he.code})") from None
        raise RuntimeError(f"国服实盘接口异常 HTTP {he.code}") from None
    except (OSError, ValueError):
        raise RuntimeError("国服实盘请求失败或响应不是有效的 JSON，已保留旧缓存。") from None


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
    host = (base_url or "").strip().rstrip("/") or get_cn_market_api_base(db)
    cache_key = (host, tok)
    cached = _TOKEN_CHECK_CACHE.get(cache_key)
    if (not force) and cached and (now - cached[0]) < 600:
        return dict(cached[1])

    try:
        data = _cn_live_api_get_json("/api/check-token", token=tok, base_url=host, db=db, timeout=timeout)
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
        _TOKEN_CHECK_CACHE[cache_key] = (now, res)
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

    data = data if isinstance(data, dict) else {}
    valid = str(data.get("valid")).strip().lower() in {"true", "1"}
    username = str(data.get("username") or "").strip()
    expires_at = str(data.get("expires_at") or "").strip()
    days_left: float | None = None
    expiring_soon = False
    dt = _parse_cn_datetime(expires_at)
    if dt:
        delta_days = (dt.timestamp() - now) / 86400.0
        days_left = round(delta_days, 1)
        expiring_soon = delta_days <= 7.0
    err_msg = "" if valid else "Token 无效或已过期"
    res = {
        "configured": True,
        "valid": valid,
        "username": username,
        "expires_at": expires_at,
        "days_left": days_left,
        "expiring_soon": expiring_soon,
        "error": err_msg,
    }
    _TOKEN_CHECK_CACHE[cache_key] = (now, res)
    return dict(res)


# PoE2 1.0.0.137 国服征服者通货重命名规范表（上游新旧名共存或仍报旧名时自动归一并保留双向别名）
CN_CURRENCY_RENAMES: tuple[dict[str, Any], ...] = (
    {
        "new_cn": "血兽树脂",
        "new_en": "Sanguar Resin",
        "old_cn": "赤红之铜",
        "old_en": "Crimson Copper",
        "aliases": ("赤红之铜", "Crimson Copper"),
    },
    {
        "new_cn": "血兽丝线",
        "new_en": "Sanguar Thread",
        "old_cn": "赤红之革",
        "old_en": "Crimson Leather",
        "aliases": ("赤红之革", "Crimson Leather"),
    },
    {
        "new_cn": "血兽油脂",
        "new_en": "Sanguar Oil",
        "old_cn": "赤红之银",
        "old_en": "Crimson Silver",
        "aliases": ("赤红之银", "Crimson Silver"),
    },
)

_CN_RENAME_LOOKUP: dict[str, dict[str, Any]] = {}
for _r_spec in CN_CURRENCY_RENAMES:
    for _r_key in (
        _r_spec["new_cn"],
        _r_spec["old_cn"],
        _r_spec["new_en"].lower(),
        _r_spec["old_en"].lower(),
    ):
        _CN_RENAME_LOOKUP[_r_key] = _r_spec


def _resolve_cn_currency_rename(raw_cn: str, raw_en: str) -> tuple[str, str, list[str], int]:
    """归一 PoE2 1.0.0.137 征服者通货重命名，返回 (canon_cn, canon_en, aliases, name_freshness)。"""
    cn_s = (raw_cn or "").strip()
    en_s = (raw_en or "").strip()
    spec = _CN_RENAME_LOOKUP.get(cn_s) or _CN_RENAME_LOOKUP.get(en_s.lower())
    if not spec:
        return cn_s, en_s, [], 0
    freshness = (2 if cn_s == spec["new_cn"] else 0) + (2 if en_s.lower() == spec["new_en"].lower() else 0)
    return spec["new_cn"], spec["new_en"], list(spec["aliases"]), freshness


def _safe_pos_float(val: Any) -> float:
    if isinstance(val, bool):
        return 0.0
    try:
        f = float(val)
        return f if math.isfinite(f) and f > 0 else 0.0
    except Exception:
        return 0.0


def _price_ratio(a: float, b: float) -> float:
    if a <= 0 or b <= 0:
        return float("inf")
    return max(a, b) / min(a, b)


def _parse_cn_datetime(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, (int, float)) or (isinstance(val, str) and val.strip().isdigit()):
        stamp = _safe_pos_float(val)
        if stamp >= 1_000_000_000_000:
            stamp /= 1000
        if stamp < 1_000_000_000:
            return None
        try:
            return datetime.fromtimestamp(stamp, tz=timezone.utc)
        except Exception:
            return None
    s = str(val).strip()
    if not s:
        return None
    iso = s[:-1] + "+00:00" if s.endswith("Z") else s
    for candidate in (iso, iso.replace("/", "-")):
        try:
            dt = datetime.fromisoformat(candidate)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_CN_TZ)
            return dt
        except Exception:
            pass
    return None


def _cn_price_unit(value: Any) -> str:
    unit = str(value or "e").strip().lower()
    if unit in ("e", "ex", "exalted", "exalted orb", "崇高石"):
        return "e"
    if unit in ("d", "div", "divine", "divine orb", "神圣石"):
        return "d"
    if unit in ("c", "chaos", "chaos orb", "混沌石"):
        return "c"
    return ""


def _consistent_history_cluster(values: list[float], max_ratio: float = 2.5) -> list[float]:
    """从去重后的历史窗口值中提取最大互相一致簇（簇内 max/min <= max_ratio）。"""
    clean = [v for v in values if v > 0]
    if len(clean) <= 1:
        return clean
    if _price_ratio(max(clean), min(clean)) <= max_ratio:
        return clean
    best_pair: list[float] = []
    best_ratio = float("inf")
    for i in range(len(clean)):
        for j in range(i + 1, len(clean)):
            r = _price_ratio(clean[i], clean[j])
            if r <= max_ratio and r < best_ratio:
                best_ratio = r
                best_pair = [clean[i], clean[j]]
    return best_pair


def _try_repair_divine_ocr_decimal(
    val: float,
    opp_val: float,
    hist_refs: list[float],
) -> tuple[float, int] | None:
    """检测并修复神圣计价条目的 10x / 100x 缺小数点 OCR 错印（如 193 vs 1.93）。"""
    if val < 5.0 or opp_val <= 0 or not hist_refs:
        return None
    aligned_hist = [h for h in hist_refs if h > 0 and _price_ratio(h, opp_val) <= 2.5]
    if not aligned_hist:
        cluster = _consistent_history_cluster(hist_refs, max_ratio=2.5)
        if len(cluster) >= 2:
            aligned_hist = cluster
        else:
            return None
    hist_anchor = float(statistics.median(aligned_hist))
    for factor in (100, 10):
        cand = val / float(factor)
        if cand <= 0:
            continue
        if (
            _price_ratio(val, opp_val) >= factor * 0.65
            and _price_ratio(cand, opp_val) <= 1.35
            and _price_ratio(cand, hist_anchor) <= 1.5
        ):
            return round(cand, 4), factor
    return None


def _try_repair_sell_ocr_decimal(
    sell_val: float,
    buy_ref: float,
    reference: float = 0.0,
) -> tuple[float, int] | None:
    """修复神圣计价条目的卖价 10x / 100x 缺小数点 OCR 错印（例如 褪色危机碎片 2.20D 被识别为 220D，而买价仅 2.5D）。

    真实通货交易所中「卖均价」不可能高出「买均价」5~100 倍；当 sell/100 或 sell/10 落回买价合理区间时精准还原。
    """
    if sell_val < 5.0 or buy_ref <= 0 or sell_val < buy_ref * 5.0:
        return None
    for factor in (100, 10):
        cand = sell_val / float(factor)
        if cand <= 0:
            continue
        if 0.25 * buy_ref <= cand <= 1.35 * buy_ref:
            if reference > 0 and _price_ratio(cand, reference) >= _price_ratio(sell_val, reference):
                continue
            return round(cand, 4), factor
    return None


def _analyze_cn_live_price(
    item: dict[str, Any],
    *,
    is_divine: bool = False,
    reference_in_unit: float = 0.0,
) -> tuple[float, float, float, dict[str, Any]]:
    """国服实盘稳健定价引擎（以「近12小时卖均价 sell_avg_12h」为核心基准 + 多窗口 OCR 异常修复与兜底）。

    优先级：
    1. 近12小时卖均价 (`sell_avg_12h` / `sell_avg`)：最贴近国服通货交易所真实可变现物价，天然免疫买盘天价虚挂（如 390D/309E 垃圾问价）；
       自动修复神圣计价卖侧 10x/100x 缺小数点 OCR 错印（如 220 → 2.20D），并拦截不可信的 `sell >> buy` 异常与神圣汇率冲突；
    2. 当近12小时卖均价为 0 时：依次平滑回落至干净的 `latest_sell1`（覆盖 <1E 低价活跃通货）→ `sell_avg_24h`（近24小时卖均价）；
    3. 当 24 小时均无卖盘成交记录时（低流动性稀有印记/雕像等）：回落至经多窗口异常过滤的 `buy_avg_12h` → `latest_buy1` → `buy_avg_24h`。
    """
    en = str(item.get("engname") or "").strip().lower()
    cn = str(item.get("item_name") or "").strip()
    unit = _cn_price_unit(item.get("currency_unit"))
    eff_is_divine = bool(is_divine or en == "divine orb" or cn == "神圣石")
    is_div_unit = unit in ("d", "div", "divine")
    reference = _safe_pos_float(reference_in_unit)

    if (en == "exalted orb" or cn == "崇高石") and unit in ("e", "exalted", ""):
        return 1.0, 1.0, 1.0, {
            "quarantined": False,
            "repaired": False,
            "reason": "exalted_identity",
            "price_basis": "exalted_identity",
        }

    b1_raw = _safe_pos_float(item.get("latest_buy1"))
    s1_raw = _safe_pos_float(item.get("latest_sell1"))

    # 去重别名历史窗口（sell_avg_12h/sell_avg、sell_avg_24h/sell_avg_yesterday 等）
    s12_raw = _safe_pos_float(item.get("sell_avg_12h")) or _safe_pos_float(item.get("sell_avg"))
    s24_raw = _safe_pos_float(item.get("sell_avg_24h")) or _safe_pos_float(item.get("sell_avg_yesterday"))
    b12_raw = _safe_pos_float(item.get("buy_avg_12h")) or _safe_pos_float(item.get("buy_avg"))
    b24_raw = _safe_pos_float(item.get("buy_avg_24h")) or _safe_pos_float(item.get("buy_avg_yesterday"))

    prev_b1 = _safe_pos_float(item.get("prev_buy1"))
    prev_s1 = _safe_pos_float(item.get("prev_sell1"))
    latest_dt = _parse_cn_datetime(item.get("latest_datetime"))
    prev_b1_dt = _parse_cn_datetime(item.get("prev_buy1_datetime"))
    prev_s1_dt = _parse_cn_datetime(item.get("prev_sell1_datetime"))

    prev_b1_within_24h = False
    prev_b1_within_2h = False
    if prev_b1 > 0 and latest_dt is not None and prev_b1_dt is not None:
        age_sec = (latest_dt - prev_b1_dt).total_seconds()
        if -300.0 <= age_sec <= 86400.0:
            prev_b1_within_24h = True
        if -300.0 <= age_sec <= 7200.0:
            prev_b1_within_2h = True

    prev_s1_within_24h = False
    prev_s1_within_2h = False
    if prev_s1 > 0 and latest_dt is not None and prev_s1_dt is not None:
        age_sec = (latest_dt - prev_s1_dt).total_seconds()
        if -300.0 <= age_sec <= 86400.0:
            prev_s1_within_24h = True
        if -300.0 <= age_sec <= 7200.0:
            prev_s1_within_2h = True

    outlier_thresh = 2.0 if eff_is_divine else 3.0
    cluster_ratio = 2.0 if eff_is_divine else 2.5
    quarantined = False
    repaired = False
    reason = "sell_avg_12h"

    buy_ref = b12_raw or b24_raw or b1_raw
    buy_ref_corroborated = bool(
        (b12_raw > 0 and b24_raw > 0 and _price_ratio(b12_raw, b24_raw) <= 2.5)
        or (buy_ref > 0 and prev_b1 > 0 and _price_ratio(buy_ref, prev_b1) <= 2.5)
        or (buy_ref > 0 and reference > 0 and _price_ratio(buy_ref, reference) <= 3.5)
    )

    def _clean_sell_candidate(
        val: float,
        basis_name: str,
        *,
        check_echo: bool = False,
        check_hist_cluster: list[float] | None = None,
    ) -> tuple[float, bool, bool, str]:
        """校验并按需修复单个卖侧候选值，返回 (clean_val, did_repair, did_quarantine, why)。"""
        if val <= 0:
            return 0.0, False, False, ""
        eff = val
        did_rep = False
        why = basis_name

        # 1) 神圣计价卖侧 10x / 100x OCR 缺小数点修复（如 褪色危机碎片 220D -> 2.20D）
        if is_div_unit and buy_ref > 0:
            rep = _try_repair_sell_ocr_decimal(eff, buy_ref, reference=reference)
            if rep is not None:
                eff, fac = rep
                did_rep = True
                why = f"ocr_decimal_repair_{fac}x_{basis_name}"
            else:
                all_hist = [v for v in (b12_raw, b24_raw, s24_raw, prev_b1, prev_s1) if v > 0]
                rep2 = _try_repair_divine_ocr_decimal(eff, buy_ref, all_hist)
                if rep2 is not None:
                    eff, fac = rep2
                    did_rep = True
                    why = f"ocr_decimal_repair_{fac}x_{basis_name}"

        # 2) 神圣石双边盘口冲突超过 2.0x 时拒收，严防汇率污染
        if eff_is_divine and buy_ref > 0 and _price_ratio(eff, buy_ref) > 2.0:
            return 0.0, did_rep, True, "divine_rate_conflict"

        # 3) 卖价仍远高于可信买价 (>5x)：真实交易所不可能卖价比买价高 5 倍以上，隔离！
        if buy_ref > 0 and eff > buy_ref * 5.0 and (buy_ref_corroborated or eff > buy_ref * 10.0):
            return 0.0, did_rep, True, f"{basis_name}_exceeds_buy_5x"

        # 4) 回声 12h/24h 卖侧跳价隔离（仅在存在真实 prev_sell1 时校验，绝不用 prev_buy1 反压卖均价！）
        if check_echo and prev_s1_within_2h and s12_raw > 0 and s24_raw > 0 and _price_ratio(s12_raw, s24_raw) <= 1.05:
            ref_prev = prev_s1
            same_dir = (eff > ref_prev and s12_raw > ref_prev) or (eff < ref_prev and s12_raw < ref_prev)
            opp_agrees = buy_ref > 0 and _price_ratio(eff, buy_ref) <= 2.0
            if (not opp_agrees) and same_dir and _price_ratio(eff, ref_prev) > outlier_thresh:
                confirmed_opp = buy_ref > 0 and _price_ratio(buy_ref, ref_prev) <= 2.5 and _price_ratio(eff, buy_ref) > outlier_thresh
                confirmed_prior = reference > 0 and _price_ratio(reference, ref_prev) <= 3.0 and _price_ratio(eff, reference) > outlier_thresh
                if confirmed_opp or confirmed_prior:
                    return 0.0, did_rep, True, "echoed_12h_24h_sell_spike"

        # 5) 实时单点卖一对比历史一致簇离群隔离
        if check_hist_cluster and len(check_hist_cluster) >= 2:
            anchor = float(statistics.median(check_hist_cluster))
            if _price_ratio(eff, anchor) > outlier_thresh:
                if buy_ref <= 0 or _price_ratio(eff, buy_ref) > (1.8 if eff_is_divine else 2.5):
                    return 0.0, did_rep, True, f"{basis_name}_outlier_vs_history_cluster"

        return round(eff, 4), did_rep, False, why

    # =========================================================================
    # 第一优先：近 12 小时卖均价 (`sell_avg_12h` / `sell_avg`) —— 国服真实可变现物价！
    # =========================================================================
    if s12_raw > 0:
        v_s12, rep_s12, q_s12, why_s12 = _clean_sell_candidate(s12_raw, "sell_avg_12h", check_echo=True)
        if rep_s12:
            repaired = True
        if q_s12:
            quarantined = True
            reason = why_s12
            if why_s12 == "divine_rate_conflict":
                return 0.0, 0.0, 0.0, {
                    "quarantined": True,
                    "repaired": repaired,
                    "reason": "divine_rate_conflict",
                    "price_basis": "quarantined",
                }
        elif v_s12 > 0:
            return v_s12, b1_raw, v_s12, {
                "quarantined": quarantined,
                "repaired": repaired,
                "reason": why_s12,
                "price_basis": "sell_avg_12h",
            }

    # =========================================================================
    # 第二优先（当近 12h 卖均价为 0 或被隔离）：最新卖一 `latest_sell1` → 近 24h 卖均价 `sell_avg_24h`
    # =========================================================================
    # 若 12h 与 24h 均无任何卖均价，且最新卖一显著低于一致的 2 窗口买侧历史簇（>5x），
    # 属于极稀缺物品（如魔镜）的无人成交压价单，隔离并交由买侧历史均价兜底。
    uncorroborated_lowball_s1 = False
    if s1_raw > 0 and s12_raw <= 0 and s24_raw <= 0:
        prev_s1_supports = prev_s1_within_24h and _price_ratio(s1_raw, prev_s1) <= 2.5
        if not prev_s1_supports:
            b_hist_check = [v for v in (b12_raw, b24_raw, prev_b1 if prev_b1_within_24h else 0.0) if v > 0]
            b_cluster_check = _consistent_history_cluster(b_hist_check, max_ratio=cluster_ratio)
            if len(b_cluster_check) >= 2:
                b_anchor = float(statistics.median(b_cluster_check))
                if b_anchor > s1_raw * 5.0 and (b1_raw <= 0 or _price_ratio(b1_raw, b_anchor) <= 2.5):
                    uncorroborated_lowball_s1 = True
                    quarantined = True
                    reason = "lowball_sell1_vs_buy_history"

    skip_echoed_s1 = (
        reason == "echoed_12h_24h_sell_spike"
        and s1_raw > 0
        and s12_raw > 0
        and _price_ratio(s1_raw, s12_raw) <= 1.25
    )

    sell_hist_for_s1 = _consistent_history_cluster(
        [v for v in (s24_raw, prev_s1 if prev_s1_within_24h else 0.0) if v > 0],
        max_ratio=cluster_ratio,
    )
    if s1_raw > 0 and (not uncorroborated_lowball_s1) and (not skip_echoed_s1):
        v_s1, rep_s1, q_s1, why_s1 = _clean_sell_candidate(
            s1_raw,
            "latest_sell1",
            check_hist_cluster=sell_hist_for_s1,
        )
        if rep_s1:
            repaired = True
        if q_s1:
            quarantined = True
            reason = why_s1
            if why_s1 == "divine_rate_conflict":
                return 0.0, 0.0, 0.0, {
                    "quarantined": True,
                    "repaired": repaired,
                    "reason": "divine_rate_conflict",
                    "price_basis": "quarantined",
                }
        elif v_s1 > 0:
            return v_s1, b1_raw, v_s1, {
                "quarantined": quarantined,
                "repaired": repaired,
                "reason": why_s1,
                "price_basis": "latest_sell1",
            }

    if s24_raw > 0 and reason != "echoed_12h_24h_sell_spike":
        v_s24, rep_s24, q_s24, why_s24 = _clean_sell_candidate(s24_raw, "sell_avg_24h")
        if rep_s24:
            repaired = True
        if q_s24:
            quarantined = True
            reason = why_s24
            if why_s24 == "divine_rate_conflict":
                return 0.0, 0.0, 0.0, {
                    "quarantined": True,
                    "repaired": repaired,
                    "reason": "divine_rate_conflict",
                    "price_basis": "quarantined",
                }
        elif v_s24 > 0:
            return v_s24, b1_raw, v_s24, {
                "quarantined": quarantined,
                "repaired": repaired,
                "reason": why_s24,
                "price_basis": "sell_avg_24h",
            }

    if reason == "echoed_12h_24h_sell_spike" and prev_s1_within_2h and buy_ref <= 0:
        return round(prev_s1, 4), 0.0, round(prev_s1, 4), {
            "quarantined": True,
            "repaired": repaired,
            "reason": "echoed_12h_24h_sell_spike",
            "price_basis": "prev_sell1_fallback",
        }

    # =========================================================================
    # 第三优先（24h 均无卖盘记录的稀缺条目，如部分征服者印记/雕像）：经异常过滤的买侧均价兜底
    # =========================================================================
    buy_avgs_echoed = False
    b_live = b12_raw or b1_raw
    if b_live > 0 and b12_raw > 0 and b24_raw > 0 and _price_ratio(b12_raw, b24_raw) <= 1.05 and prev_b1_within_2h:
        same_dir_b = (b_live > prev_b1 and b12_raw > prev_b1) or (b_live < prev_b1 and b12_raw < prev_b1)
        if same_dir_b and _price_ratio(b_live, prev_b1) > outlier_thresh and _price_ratio(b12_raw, prev_b1) > 1.8:
            confirmed_by_intl = bool(
                reference > 0
                and _price_ratio(reference, prev_b1) <= 3.0
                and _price_ratio(b_live, reference) > outlier_thresh
            )
            if confirmed_by_intl:
                buy_avgs_echoed = True
                quarantined = True
                reason = "echoed_12h_24h_buy_spike"

    buy_hist = [
        v for v in (
            0.0 if buy_avgs_echoed else b12_raw,
            0.0 if buy_avgs_echoed else b24_raw,
            prev_b1 if prev_b1_within_24h else 0.0,
        )
        if v > 0
    ]
    buy_cluster = _consistent_history_cluster(buy_hist, max_ratio=cluster_ratio)
    anom = _safe_pos_float(item.get("anomaly_count"))

    # 先检查近12小时买均价（未触发回声跳价时），再检查 latest_buy1，最后回退干净历史簇
    if (not buy_avgs_echoed) and b12_raw > 0:
        b12_eff = b12_raw
        if is_div_unit and reference > 0 and b12_eff >= reference * 8.0:
            rep_b = _try_repair_divine_ocr_decimal(b12_eff, reference, [v for v in (b24_raw, prev_b1, reference) if v > 0])
            if rep_b is not None:
                b12_eff, fac = rep_b
                repaired = True
                reason = f"ocr_decimal_repair_{fac}x_buy_avg_12h"
        if anom > 0 and b24_raw > 0 and _price_ratio(b12_eff, b24_raw) > 2.5:
            return round(math.sqrt(b12_eff * b24_raw), 4), b12_eff, 0.0, {
                "quarantined": True,
                "repaired": repaired,
                "reason": "buy_avg_12h_anomaly_damped",
                "price_basis": "buy_avg_12h_fallback",
            }
        return round(b12_eff, 4), b12_eff, 0.0, {
            "quarantined": quarantined,
            "repaired": repaired,
            "reason": reason if (quarantined or repaired) else "buy_avg_12h_fallback",
            "price_basis": "buy_avg_12h_fallback",
        }

    if (not buy_avgs_echoed) and b1_raw > 0:
        b1_eff = b1_raw
        if len(buy_cluster) >= 2:
            anchor = float(statistics.median(buy_cluster))
            if _price_ratio(b1_eff, anchor) > outlier_thresh:
                b1_eff = 0.0
                quarantined = True
                reason = "buy_outlier_vs_history_cluster"
        if b1_eff > 0:
            if anom > 0 and buy_hist and _price_ratio(b1_eff, buy_hist[0]) > 2.5:
                return round(math.sqrt(b1_eff * buy_hist[0]), 4), b1_eff, 0.0, {
                    "quarantined": True,
                    "repaired": repaired,
                    "reason": "single_buy_anomaly_damped",
                    "price_basis": "latest_buy1_fallback",
                }
            return round(b1_eff, 4), b1_eff, 0.0, {
                "quarantined": quarantined,
                "repaired": repaired,
                "reason": reason if quarantined else "latest_buy1_fallback",
                "price_basis": "latest_buy1_fallback",
            }

    if len(buy_cluster) >= 2:
        return round(float(statistics.median(buy_cluster)), 4), 0.0, 0.0, {
            "quarantined": quarantined,
            "repaired": repaired,
            "reason": reason if quarantined else "buy_cluster_fallback",
            "price_basis": "buy_history_fallback",
        }
    for clean_v in buy_hist:
        if clean_v > 0:
            return round(clean_v, 4), 0.0, 0.0, {
                "quarantined": quarantined,
                "repaired": repaired,
                "reason": reason if quarantined else "clean_history_fallback",
                "price_basis": "buy_history_fallback",
            }
    return 0.0, 0.0, 0.0, {
        "quarantined": quarantined,
        "repaired": repaired,
        "reason": reason,
        "price_basis": "none",
    }


def _pick_cn_live_price(
    item: dict[str, Any],
    *,
    is_divine: bool = False,
    reference_in_unit: float = 0.0,
) -> tuple[float, float, float]:
    """从单条国服实盘校验行情提取稳健价格 (price_in_unit, buy1, sell1)。

    支持多窗口历史去重、单边离群隔离、神圣计价 10x/100x OCR 小数点错印修复、
    宽点差 (>5x) 锚定保护、神圣石双边冲突 (>2x) 拒收及 12h/24h 回声跳价隔离。
    """
    val, b1, s1, _meta = _analyze_cn_live_price(
        item,
        is_divine=is_divine,
        reference_in_unit=reference_in_unit,
    )
    return val, b1, s1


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
    d2e_safe = _safe_pos_float(d2e)
    c2e_safe = _safe_pos_float(c2e)
    u = _cn_price_unit(unit)
    if not u or not d2e_safe or not c2e_safe:
        raise ValueError("国服价格单位或汇率无效")
    d2c_safe = d2e_safe / c2e_safe

    if is_divine:
        return 1.0, round(d2c_safe, 2), round(d2e_safe, 2)
    if is_exalted:
        return round(1.0 / d2e_safe, 4), round(1.0 / c2e_safe, 2), 1.0
    if is_chaos:
        return round(c2e_safe / d2e_safe, 4), 1.0, round(c2e_safe, 2)

    if u == "d":
        ex_v = val_unit * d2e_safe
        div_v = val_unit
        ch_v = val_unit * d2c_safe
    elif u == "c":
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
    """优先使用校验行情；仅无密钥且显式开启时使用站方公开的 PoE2 汇总。"""
    tok = (token or "").strip() or get_cn_market_api_token(db)
    public = not tok and cn_public_summary_enabled()
    if not tok and not public:
        raise ValueError("未配置国服实盘 API Token，无法同步国服实盘")

    host = (base_url or "").strip().rstrip("/") or get_cn_market_api_base(db)
    if public:
        if host and host.lower() != f"https://{_PUBLIC_SOURCE}":
            raise ValueError("公开汇总仅支持 poecurrency.top 的官方 HTTPS 地址。")
        host = f"https://{_PUBLIC_SOURCE}"
    source_host = _cn_source_host(host)
    mode = "public" if public else "validated"
    raw_data = _cn_live_api_get_json(
        "/api/summary?version=2" if public else "/api/summary_validate?version=2",
        token=tok,
        base_url=host,
        db=db,
        timeout=22.0,
    )
    groups = raw_data if isinstance(raw_data, list) else (
        raw_data.get("categories") or raw_data.get("data") or []
        if isinstance(raw_data, dict)
        else []
    )
    if isinstance(groups, dict):
        groups = groups.get("categories")
    if isinstance(groups, list):
        groups = [g for g in groups if isinstance(g, dict) and isinstance(g.get("items"), list)]
    if not isinstance(groups, list) or not groups:
        raise RuntimeError("国服实盘接口返回空分组数据，已保留旧缓存")

    if public:
        # This endpoint does not perform the provider's enhanced validation.
        # Exclude flagged and outdated rows *before* selecting exchange rates.
        now = time.time()

        def usable(row: Any) -> bool:
            if not isinstance(row, dict) or row.get("error") not in (False, 0, None):
                return False
            if row.get("engname") == "Exalted Orb" or row.get("item_name") == "崇高石":
                return True  # Identity; the provider leaves its timestamp blank.
            sample = _parse_cn_datetime(row.get("latest_datetime"))
            return sample is not None and -300 <= now - sample.timestamp() <= 86400

        groups = [{**g, "items": [it for it in g["items"] if usable(it)]} for g in groups]

    # OCR 异常对照只取同一已识别来源、同一国服赛季的近期样本。缺少对照时只做
    # 本次盘口的多窗口检查，不拿另一市场的价格去校正国服的高价物品。
    target_league = (league or "").strip() or "瓦尔克拉斯征服者"
    ref_by_en: dict[str, dict[str, Any]] = {}
    ref_by_cn: dict[str, dict[str, Any]] = {}
    ref_d2e = ref_c2e = 0.0
    previous = load_cn_market_cache() if source_host else {}
    if (previous.get("provider") == "cn_live_api" and previous.get("source_host") == source_host
            and previous.get("source_mode", "validated") == mode
            and previous.get("league") == target_league
            and 0 <= time.time() - _safe_pos_float(previous.get("updated_at")) <= 6 * 3600):
        ref_rates = previous.get("rates") or {}
        ref_d2e = _safe_pos_float(ref_rates.get("divine_to_exalted"))
        ref_c2e = _safe_pos_float(ref_rates.get("chaos_to_exalted"))
        for row in previous.get("items") or []:
            if not isinstance(row, dict):
                continue
            if row.get("name_en"):
                ref_by_en.setdefault(str(row["name_en"]).strip().lower(), row)
            if row.get("name_cn"):
                ref_by_cn.setdefault(str(row["name_cn"]).strip(), row)

    # 第一遍：精确提取神圣石 (Divine Orb) 与混沌石 (Chaos Orb) 对崇高石的真实国服汇率
    measured_d2e = 0.0
    measured_c2e = 0.0
    for grp in groups:
        for it in (grp.get("items") or []):
            if not isinstance(it, dict):
                continue
            en = str(it.get("engname") or "").strip().lower()
            cn = str(it.get("item_name") or "").strip()
            unit = _cn_price_unit(it.get("currency_unit"))
            if unit != "e":
                continue
            if en == "divine orb" or cn == "神圣石":
                val, _, _ = _pick_cn_live_price(it, is_divine=True, reference_in_unit=ref_d2e)
                if val > 10:
                    measured_d2e = val
            elif en == "chaos orb" or cn == "混沌石":
                val, _, _ = _pick_cn_live_price(it, reference_in_unit=ref_c2e)
                if val > 0.2:
                    measured_c2e = val

    if measured_d2e <= 10 or measured_c2e <= 0.2:
        raise RuntimeError("国服神圣石或混沌石汇率缺失，已保留旧缓存")
    d2c = round(measured_d2e / measured_c2e, 2)

    # 第二遍：全量清洗 21 分类 ~577 项实盘条目（支持 1.0.0.137 征服者通货重命名去重择优 + 多窗口异常隔离计数）
    items: list[dict[str, Any]] = []
    index_by_key: dict[str, tuple[int, int]] = {}  # dedup_key -> (list_idx, name_freshness)
    quarantined_count = 0
    repaired_count = 0
    for grp in groups:
        raw_cat = str(grp.get("category_label") or "").strip()
        cat_zh = _CN_LIVE_CAT_MAP.get(raw_cat, raw_cat or "通货")
        for it in (grp.get("items") or []):
            if not isinstance(it, dict):
                continue
            raw_cn = str(it.get("item_name") or "").strip()
            raw_en = str(it.get("engname") or "").strip()
            if not (raw_cn or raw_en):
                continue

            name_cn, name_en, aliases, name_freshness = _resolve_cn_currency_rename(raw_cn, raw_en)
            dedup_key = (name_en.lower() or name_cn)
            prev_slot = index_by_key.get(dedup_key)
            if prev_slot is not None and name_freshness <= prev_slot[1]:
                continue

            en_low = name_en.lower()
            is_div = (en_low == "divine orb" or name_cn == "神圣石")
            is_ex = (en_low == "exalted orb" or name_cn == "崇高石")
            is_ch = (en_low == "chaos orb" or name_cn == "混沌石")

            unit = _cn_price_unit(it.get("currency_unit"))
            if not unit:
                continue
            prior = (ref_by_en.get(en_low) or ref_by_en.get(raw_en.lower())
                     or ref_by_cn.get(name_cn) or ref_by_cn.get(raw_cn) or {})
            reference_in_unit = _safe_pos_float(prior.get({"d": "divine", "c": "chaos", "e": "exalted"}[unit]))
            val_unit, _, _, meta = _analyze_cn_live_price(
                it,
                is_divine=is_div,
                reference_in_unit=reference_in_unit,
            )
            if meta.get("quarantined"):
                quarantined_count += 1
            if meta.get("repaired"):
                repaired_count += 1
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
            if not all(map(math.isfinite, (div_v, ch_v, ex_v))) or (div_v <= 0 and ex_v <= 0):
                continue

            price_basis = str(meta.get("price_basis") or "sell_avg_12h")
            if price_basis.startswith(("sell", "latest_sell")):
                change_pct = it.get("sell_avg_ratio")
                if change_pct is None:
                    change_pct = it.get("buy_avg_ratio")
            else:
                change_pct = it.get("buy_avg_ratio")
                if change_pct is None:
                    change_pct = it.get("sell_avg_ratio")
            s12_val = _safe_pos_float(it.get("sell_avg_12h")) or _safe_pos_float(it.get("sell_avg"))
            b12_val = _safe_pos_float(it.get("buy_avg_12h")) or _safe_pos_float(it.get("buy_avg"))
            latest = _parse_cn_datetime(it.get("latest_datetime"))
            rec: dict[str, Any] = {
                "name_cn": name_cn or name_en,
                "name_en": name_en,
                "category": cat_zh,
                "divine": div_v,
                "chaos": ch_v,
                "exalted": ex_v,
                "listings": int(_safe_pos_float(it.get("listings"))),
                # 估值可以来自 12h/24h 均价，但买一、卖一必须是原始盘口。
                "buy1": _safe_pos_float(it.get("latest_buy1")),
                "sell1": _safe_pos_float(it.get("latest_sell1")),
                "sell_avg_12h": round(s12_val, 4) if s12_val > 0 else 0.0,
                "buy_avg_12h": round(b12_val, 4) if b12_val > 0 else 0.0,
                "price_basis": price_basis,
                "currency_unit": unit,
                "latest_datetime": latest.astimezone(_CN_TZ).strftime("%Y-%m-%d %H:%M:%S") if latest else "",
            }
            if aliases:
                rec["aliases"] = aliases
            if change_pct is not None:
                try:
                    change = float(change_pct)
                    if math.isfinite(change):
                        rec["change_pct"] = round(change, 2)
                except Exception:
                    pass

            if prev_slot is not None:
                items[prev_slot[0]] = rec
                index_by_key[dedup_key] = (prev_slot[0], name_freshness)
            else:
                index_by_key[dedup_key] = (len(items), name_freshness)
                items.append(rec)

    if len(items) < 20:
        raise RuntimeError(f"国服实盘有效条目过少（仅 {len(items)} 项），已保留旧缓存")

    return save_cn_market_cache({
        "provider": "cn_live_api",
        "source_host": source_host,
        "source_mode": mode,
        "source": f"国服{'公开汇总' if public else '校验行情'} (优先近12h卖均价 · {len(items)} 项)",
        "league": target_league,
        "quarantined_count": quarantined_count,
        "repaired_count": repaired_count,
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
    if api_tok or cn_public_summary_enabled():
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
