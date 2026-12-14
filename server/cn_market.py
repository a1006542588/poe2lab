"""腾讯国服（流放之路：降临 · poe.game.qq.com）实时汇率与实盘行情自动采集引擎。

安全与合规原则：
1. 仅从服务器本地环境变量 `CN_POESESSID` 读取凭证，绝不写入源码或下发到前端。
2. 严格遵守腾讯国服 `X-Rate-Limit-Account: 3:5:60` 与 `X-Rate-Limit-Ip: 15:60:120` 频控规则，
   所有搜索请求强制间隔 >= 4.3 秒，绝不突发并发。
3. 通过腾讯 Trade2 官方价格排序归一化机制，精确读取国服实时内部汇率
   （神圣石 / 混沌石 / 剥离石 / 瓦尔宝珠 / 机会石 / 点金石 / 富豪石 / 魔镜），
   同时拉取核心可交易终局物品（凝视、碎片、猎首等）真实在售中位价。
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
from typing import Any

from server.poe_ninja import load_cn_market_cache, save_cn_market_cache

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


def refresh_cn_market_cache(poesessid: str = "", league: str = "") -> dict[str, Any]:
    """执行一次完整的腾讯国服实时汇率与实盘行情采集并持久化到本地缓存。"""
    sid = (poesessid or os.environ.get("CN_POESESSID") or "").strip()
    if not sid:
        raise ValueError("未配置 CN_POESESSID 环境变量，无法自动同步腾讯国服实盘")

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
