"""流放实验室 v1.5 · 刷图成本/收益/时薪账本 & 双轨仓库净资产统计引擎。

核心能力：
1. FarmingLedger：管理刷图策略成本预设（如 T15 裂隙满油 25E/图）、自动随 Client.txt 进图记账、
   记录每张图的投入消耗/大货掉落/地面 OCR 收益/倾倒页差值收益，实时算出净利与 D/小时时薪。
2. StashValuationEngine：持久化管理每页仓库（轨道 A：Trade2 公开页/商人页 100% 精确拉取 +
   轨道 B：私人通货/预兆/倾倒页 Alt+V 视觉快照扫描），输出分页价值、单品排行、预警提示与净资产历史曲线。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from config_store import ConfigStore, MARKET_CACHE_PATH, get_data_dir
try:
    from custom_price_engine import (
        find_custom_item_override,
        get_realm_custom_prices,
        normalize_price_item_key,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )
except ImportError:
    from overlay_desktop.custom_price_engine import (
        find_custom_item_override,
        get_realm_custom_prices,
        normalize_price_item_key,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )

FARMING_LEDGER_PATH = get_data_dir() / "farming_ledger.json"
FARMING_LEDGER_CN_PATH = get_data_dir() / "farming_ledger_cn.json"
STASH_LEDGER_PATH = get_data_dir() / "stash_ledger.json"
STASH_LEDGER_CN_PATH = get_data_dir() / "stash_ledger_cn.json"


def _normalize_realm(realm: str | None) -> str:
    return "cn" if str(realm or "").strip().lower() == "cn" else "global"


def _resolve_realm_ledger_path(base_path: Path, default_stem: str, realm: str) -> Path:
    r = _normalize_realm(realm)
    parent = base_path.parent
    stem = base_path.stem
    if stem.endswith("_cn"):
        stem = stem[:-3]
    if not stem:
        stem = default_stem
    suffix = base_path.suffix or ".json"
    fname = f"{stem}_cn{suffix}" if r == "cn" else f"{stem}{suffix}"
    return parent / fname

DEFAULT_STRATEGIES: list[dict[str, Any]] = [
    {"id": "zero_cost", "name": "零成本开荒 / 白图", "cost_ex": 0.0, "desc": "只记产出，不扣门票成本"},
    {"id": "t15_alch_go", "name": "T15 常规速刷", "cost_ex": 5.0, "desc": "引路石均摊约 5E/图"},
    {"id": "breach_juiced", "name": "T15 裂隙满油", "cost_ex": 25.0, "desc": "引路石 5E + 裂隙石板折摊 12E + 涂油 8E"},
    {"id": "ritual_delirium", "name": "T15 仪式 + 惊悸", "cost_ex": 35.0, "desc": "高油涂油 + 仪式/惊悸石板成本"},
    {"id": "pinnacle_boss", "name": "T16 巅峰 Boss 局", "cost_ex": 120.0, "desc": "巅峰门票单次成本参考"},
]


class FarmingLedger:
    """刷图每张图消耗、大货收益与实时 D/小时时薪账本（纯本机按服区分库持久化）。"""

    def __init__(self, cfg: ConfigStore, path: Path | None = None, realm: str | None = None):
        self.cfg = cfg
        self._base_path = Path(path) if path is not None else FARMING_LEDGER_PATH
        self.realm = _normalize_realm(realm if realm is not None else (cfg.get("realm") or "global"))
        self.path = _resolve_realm_ledger_path(self._base_path, "farming_ledger", self.realm)
        self.data: dict[str, Any] = self._default_data()
        self._load()

    def _default_data(self) -> dict[str, Any]:
        return {
            "realm": self.realm,
            "strategies": [dict(s) for s in DEFAULT_STRATEGIES],
            "active_strategy_id": self.cfg.get("active_strategy_id") or "breach_juiced",
            "session_started_at": time.time(),
            "session_started_str": time.strftime("%H:%M:%S"),
            "baseline_run_count": 0,
            "extra_cost_ex": 0.0,
            "loot_events": [],  # [{"ts", "time", "label", "exalted", "divine", "source"}]
            "dump_baseline": None,  # {"tab_name", "total_divine", "total_exalted", "at"}
        }

    def set_realm(
        self,
        realm: str,
        map_snap: dict[str, Any] | None = None,
        d2e: float = 180.0,
    ) -> dict[str, Any]:
        """切换刷图账本服区：若服区变更，先保存当前服数据，再切换文件路径并重置/加载目标服数据。"""
        new_realm = _normalize_realm(realm)
        if new_realm != self.realm:
            self._save()
            self.realm = new_realm
            self.path = _resolve_realm_ledger_path(self._base_path, "farming_ledger", self.realm)
            self.data = self._default_data()
            self._load()
            self.data["realm"] = self.realm
        return self.build_hud_summary(map_snap or {}, d2e=d2e)

    def _load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.data.update(raw)
                    self.data["realm"] = self.realm
                    if not isinstance(self.data.get("strategies"), list) or not self.data["strategies"]:
                        self.data["strategies"] = [dict(s) for s in DEFAULT_STRATEGIES]
                    if not isinstance(self.data.get("loot_events"), list):
                        self.data["loot_events"] = []
            except Exception:
                pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
            tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
            try:
                tmp.write_text(payload, encoding="utf-8")
                tmp.replace(self.path)
            except Exception:
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass
                self.path.write_text(payload, encoding="utf-8")
        except Exception:
            pass

    def get_active_strategy(self) -> dict[str, Any]:
        sid = str(self.data.get("active_strategy_id") or self.cfg.get("active_strategy_id") or "breach_juiced")
        for s in self.data.get("strategies") or DEFAULT_STRATEGIES:
            if s.get("id") == sid:
                return s
        return (self.data.get("strategies") or DEFAULT_STRATEGIES)[0]

    def set_strategy(self, strategy_id: str, custom_cost_ex: float | None = None, custom_name: str = "") -> dict[str, Any]:
        if custom_cost_ex is not None and custom_name.strip():
            sid = strategy_id or f"custom_{int(time.time())}"
            found = False
            for s in self.data["strategies"]:
                if s["id"] == sid:
                    s["name"] = custom_name.strip()[:36]
                    s["cost_ex"] = max(0.0, round(float(custom_cost_ex), 1))
                    found = True
                    break
            if not found:
                self.data["strategies"].append({
                    "id": sid,
                    "name": custom_name.strip()[:36],
                    "cost_ex": max(0.0, round(float(custom_cost_ex), 1)),
                    "desc": "自定义策略成本",
                })
            self.data["active_strategy_id"] = sid
        else:
            self.data["active_strategy_id"] = strategy_id
        self.cfg.update({"active_strategy_id": self.data["active_strategy_id"]})
        self._save()
        return self.get_active_strategy()

    def _effective_d2e(self, d2e: float = 180.0) -> float:
        base_de = max(1.0, float(d2e or 180.0))
        if self.cfg is None:
            return base_de
        realm_cp = get_realm_custom_prices(self.cfg, self.realm)
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if self.realm == "cn" else 0.0
        eff_de, _, _ = resolve_effective_custom_rates(base_de, 60.0, realm_cp, legacy_cn_de=legacy_cn_de)
        return max(1.0, float(eff_de))

    def add_loot(
        self,
        label: str,
        exalted: float = 0.0,
        divine: float = 0.0,
        d2e: float = 180.0,
        source: str = "manual",
        *,
        player: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        rate = self._effective_d2e(d2e)
        src = str(source or "manual").strip() or "manual"
        ex_val = abs(float(exalted or 0.0))
        div_val = abs(float(divine or 0.0))
        if div_val > 0 and ex_val <= 0:
            ex_val = div_val * rate
        elif ex_val > 0 and div_val <= 0:
            div_val = ex_val / rate
        default_lbl = "交易卖出" if src == "trade_sell" else ("交易买入" if src == "trade_buy" else "掉落收益")
        evt: dict[str, Any] = {
            "ts": time.time(),
            "time": time.strftime("%H:%M:%S"),
            "label": (label or default_lbl).strip()[:64],
            "exalted": round(ex_val, 1),
            "divine": round(div_val, 3),
            "source": src,
        }
        if player:
            evt["player"] = str(player).strip()[:48]
        if note:
            evt["note"] = str(note).strip()[:96]
        self.data["loot_events"].append(evt)
        self.data["loot_events"] = self.data["loot_events"][-150:]
        self._save()
        return evt

    def record_trade(
        self,
        direction: str,
        item: str,
        amount_ex: float = 0.0,
        amount_div: float = 0.0,
        player: str = "",
        note: str = "",
        d2e: float = 180.0,
    ) -> dict[str, Any]:
        """记录单笔合规交易收支（卖单 trade_sell / 买单 trade_buy），自动持久化到 farming_ledger.json。"""
        d = "buy" if str(direction or "").strip().lower() in ("buy", "trade_buy", "expense") else "sell"
        src = "trade_buy" if d == "buy" else "trade_sell"
        prefix = "[买] " if d == "buy" else "[卖] "
        clean_item = (item or ("买入装备" if d == "buy" else "卖出物品")).strip()
        lbl = clean_item if clean_item.startswith(("[买]", "[卖]")) else f"{prefix}{clean_item}"
        return self.add_loot(
            lbl,
            exalted=amount_ex,
            divine=amount_div,
            d2e=d2e,
            source=src,
            player=player,
            note=note,
        )

    def add_extra_cost(self, exalted: float) -> float:
        self.data["extra_cost_ex"] = round(max(0.0, float(self.data.get("extra_cost_ex") or 0.0) + float(exalted or 0.0)), 1)
        self._save()
        return self.data["extra_cost_ex"]

    def set_dump_baseline(self, tab_name: str, total_divine: float, total_exalted: float) -> dict[str, Any]:
        self.data["dump_baseline"] = {
            "tab_name": tab_name,
            "total_divine": round(float(total_divine), 3),
            "total_exalted": round(float(total_exalted), 1),
            "at": time.strftime("%H:%M:%S"),
        }
        self._save()
        return self.data["dump_baseline"]

    def settle_dump_delta(self, tab_name: str, current_divine: float, current_exalted: float, d2e: float = 180.0) -> dict[str, Any]:
        base = self.data.get("dump_baseline")
        if not isinstance(base, dict):
            return {"ok": False, "error": "请先点击「设为开刷基准」记录倾倒页初始价值！"}
        delta_d = round(float(current_divine) - float(base.get("total_divine") or 0), 3)
        delta_e = round(float(current_exalted) - float(base.get("total_exalted") or 0), 1)
        if delta_e <= 0 and delta_d <= 0:
            return {"ok": False, "error": f"当前倾倒页价值 ({current_divine:.2f} D) 未高于基准 ({base.get('total_divine', 0):.2f} D)，无需结算。"}
        evt = self.add_loot(
            f"倾倒页差值结算 ({tab_name})",
            exalted=max(0.0, delta_e),
            divine=max(0.0, delta_d),
            d2e=d2e,
            source="stash_delta",
        )
        # 同步推进新基准避免重复计入
        self.set_dump_baseline(tab_name, current_divine, current_exalted)
        return {"ok": True, "event": evt, "delta_divine": delta_d, "delta_exalted": delta_e}

    def reset_session(self, current_run_count: int = 0) -> None:
        self.data["session_started_at"] = time.time()
        self.data["session_started_str"] = time.strftime("%H:%M:%S")
        self.data["baseline_run_count"] = max(0, int(current_run_count))
        self.data["extra_cost_ex"] = 0.0
        self.data["loot_events"] = []
        self._save()

    def _read_hud_config_meta(self) -> tuple[dict[str, bool], dict[str, Any]]:
        cfg_dict: dict[str, Any] = {}
        if self.cfg is not None:
            try:
                cfg_dict = self.cfg.get_all() if hasattr(self.cfg, "get_all") else {}
            except Exception:
                cfg_dict = {}
        fm_raw = (
            cfg_dict.get("feature_modules")
            or (cfg_dict.get("price_patch_options") or {}).get("feature_modules")
            or {}
        )
        if not isinstance(fm_raw, dict):
            fm_raw = {}
        feature_modules = {
            "mod_campaign_hud": fm_raw.get("mod_campaign_hud", True) is not False,
            "mod_trade_companion": fm_raw.get("mod_trade_companion", True) is not False,
        }
        camp_chars = cfg_dict.get("campaign_chars")
        if not isinstance(camp_chars, dict) or not camp_chars:
            camp_chars = {"1.0 主号": {}}
        camp_active = str(cfg_dict.get("campaign_active_char") or "")
        if camp_active not in camp_chars:
            camp_active = next(iter(camp_chars.keys()), "1.0 主号")
        campaign_state = {
            "active_char": camp_active,
            "chars": camp_chars,
        }
        return feature_modules, campaign_state

    def get_summary(self, map_snap: dict[str, Any] | None = None, d2e: float = 180.0) -> dict[str, Any]:
        """返回完整刷图 + 交易联合收益汇总（包含 trade_summary）。"""
        return self.build_hud_summary(map_snap or {}, d2e=d2e)

    def build_hud_summary(self, map_snap: dict[str, Any], d2e: float = 180.0) -> dict[str, Any]:
        """融合 Client.txt 刷图快照与本轮策略成本/产出/交易账本，返回透明 HUD 与主控台共用的实时收益统计。"""
        rate = self._effective_d2e(d2e)
        strat = self.get_active_strategy()
        raw_runs = int((map_snap or {}).get("run_count") or 0)
        base_runs = int(self.data.get("baseline_run_count") or 0)
        if raw_runs < base_runs:
            base_runs = 0
        session_runs = max(0, raw_runs - base_runs)
        in_map = bool((map_snap or {}).get("in_map"))
        cost_runs = session_runs + (1 if in_map else 0)

        cost_per_map = float(strat.get("cost_ex") or 0.0)
        total_cost_ex = round(cost_runs * cost_per_map + float(self.data.get("extra_cost_ex") or 0.0), 1)
        total_cost_div = round(total_cost_ex / rate, 2)

        loot_events = list(self.data.get("loot_events") or [])
        farm_gross_ex = 0.0
        sell_ex = 0.0
        buy_ex = 0.0
        sell_count = 0
        buy_count = 0
        trade_events: list[dict[str, Any]] = []

        for x in loot_events:
            src = str(x.get("source") or "manual")
            ex_v = abs(float(x.get("exalted") or 0.0))
            if src == "trade_sell":
                sell_count += 1
                sell_ex += ex_v
                trade_events.append({
                    "ts": x.get("ts") or 0.0,
                    "time": x.get("time") or "",
                    "direction": "sell",
                    "label": x.get("label") or "",
                    "exalted": round(ex_v, 1),
                    "divine": round(float(x.get("divine") or (ex_v / rate)), 3),
                    "player": x.get("player") or "",
                    "note": x.get("note") or "",
                    "source": src,
                })
            elif src == "trade_buy":
                buy_count += 1
                buy_ex += ex_v
                trade_events.append({
                    "ts": x.get("ts") or 0.0,
                    "time": x.get("time") or "",
                    "direction": "buy",
                    "label": x.get("label") or "",
                    "exalted": round(ex_v, 1),
                    "divine": round(float(x.get("divine") or (ex_v / rate)), 3),
                    "player": x.get("player") or "",
                    "note": x.get("note") or "",
                    "source": src,
                })
            else:
                farm_gross_ex += float(x.get("exalted") or 0.0)

        # 总产出包含刷图掉落与卖单收入；净收益扣除刷图成本与买单支出
        gross_ex = round(farm_gross_ex + sell_ex, 1)
        gross_div = round(gross_ex / rate, 2)

        sell_div = round(sell_ex / rate, 2)
        buy_div = round(buy_ex / rate, 2)
        net_trade_ex = round(sell_ex - buy_ex, 1)
        net_trade_div = round(net_trade_ex / rate, 2)
        farm_net_ex = round(farm_gross_ex - total_cost_ex, 1)
        farm_net_div = round(farm_net_ex / rate, 2)

        net_ex = round(farm_net_ex + net_trade_ex, 1)
        net_div = round(net_ex / rate, 2)

        trade_summary = {
            "sell_count": sell_count,
            "buy_count": buy_count,
            "sell_ex": round(sell_ex, 1),
            "buy_ex": round(buy_ex, 1),
            "sell_div": sell_div,
            "buy_div": buy_div,
            "trade_income_div": sell_div,
            "trade_spend_div": buy_div,
            "net_trade_ex": net_trade_ex,
            "net_trade_div": net_trade_div,
            "farm_net_div": farm_net_div,
            "combined_net_div": net_div,
            "recent_trades": list(reversed(trade_events[-12:])),
        }

        # 用本轮有效刷图时长计算真实 D/小时时薪
        active_sec = 0
        for r in (map_snap or {}).get("recent_runs") or []:
            active_sec += int(r.get("duration_sec") or 0)
        if (map_snap or {}).get("active_run"):
            active_sec += int((map_snap["active_run"] or {}).get("elapsed_sec") or 0)
        session_wall_sec = max(60, int(time.time() - float(self.data.get("session_started_at") or time.time())))
        eff_sec = max(60, active_sec if active_sec >= 60 else min(session_wall_sec, max(60, cost_runs * 180)))
        div_per_hour = round(net_div / (eff_sec / 3600.0), 2) if (cost_runs > 0 or loot_events) else 0.0
        profit_per_map_ex = round(net_ex / max(1, cost_runs), 1) if cost_runs > 0 else 0.0
        feature_modules, campaign_state = self._read_hud_config_meta()

        return {
            "realm": self.realm,
            "active_strategy": strat,
            "strategies": self.data.get("strategies") or DEFAULT_STRATEGIES,
            "session_started": self.data.get("session_started_str") or "",
            "session_runs": session_runs,
            "cost_per_map_ex": cost_per_map,
            "total_cost_ex": total_cost_ex,
            "total_cost_div": total_cost_div,
            "gross_ex": gross_ex,
            "gross_div": gross_div,
            "net_ex": net_ex,
            "net_div": net_div,
            "profit_per_map_ex": profit_per_map_ex,
            "div_per_hour": div_per_hour,
            "d2e": rate,
            "recent_loot": list(reversed(loot_events[-12:])),
            "dump_baseline": self.data.get("dump_baseline"),
            "trade_summary": trade_summary,
            "feature_modules": feature_modules,
            "campaign_state": campaign_state,
        }


class StashValuationEngine:
    """双轨仓库净资产统计中心：聚合公开页直拉（轨道 A）与私人视觉快照扫描（轨道 B）并按服区分库持久化。"""

    def __init__(
        self,
        path: Path | ConfigStore | None = None,
        *,
        cfg: ConfigStore | None = None,
        realm: str | None = None,
    ):
        if path is not None and not isinstance(path, (Path, str)) and hasattr(path, "get"):
            cfg = path  # type: ignore[assignment]
            path = None
        self.cfg = cfg
        self._base_path = Path(path) if path is not None else STASH_LEDGER_PATH
        init_realm = realm if realm is not None else (cfg.get("realm") if cfg is not None else "global")
        self.realm = _normalize_realm(init_realm)
        self.path = _resolve_realm_ledger_path(self._base_path, "stash_ledger", self.realm)
        self.data: dict[str, Any] = self._default_data()
        self._mkt_cache_mtime: float = -1.0
        self._mkt_cache_snap: dict[str, Any] = {}
        self._mkt_idx_key: tuple[int, int] = (0, 0)
        self._mkt_by_norm: dict[str, dict[str, Any]] = {}
        self._load()

    def _get_cached_market_snap(self, market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(market_snap, dict) and (market_snap.get("items") or market_snap.get("rates")):
            return market_snap
        try:
            if MARKET_CACHE_PATH.is_file():
                mt = MARKET_CACHE_PATH.stat().st_mtime
                if mt != self._mkt_cache_mtime:
                    loaded = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        self._mkt_cache_snap = loaded
                    self._mkt_cache_mtime = mt
                return self._mkt_cache_snap
        except Exception:
            pass
        return {}

    def _lookup_market_meta(self, item: dict[str, Any], snap: dict[str, Any]) -> dict[str, Any] | None:
        items = snap.get("items") or []
        if not items:
            return None
        key = (id(items), len(items))
        if self._mkt_idx_key != key:
            by_norm: dict[str, dict[str, Any]] = {}
            for mi in items:
                if not isinstance(mi, dict):
                    continue
                for cand in (mi.get("name_en"), mi.get("name_cn"), mi.get("name")):
                    nk = normalize_price_item_key(str(cand or ""))
                    if nk:
                        by_norm.setdefault(nk, mi)
            self._mkt_idx_key = key
            self._mkt_by_norm = by_norm
        for cand in (item.get("name_en"), item.get("name_cn"), item.get("name")):
            nk = normalize_price_item_key(str(cand or ""))
            if nk and nk in self._mkt_by_norm:
                return self._mkt_by_norm[nk]
        return None

    def valuate_item(
        self,
        item: dict[str, Any],
        *,
        market_snap: dict[str, Any] | None = None,
        d2e: float | None = None,
        d2c: float | None = None,
    ) -> dict[str, Any]:
        """将单件仓库/背包物品按当前服区自定义物价（单品 > 品类倍率 > 汇率/全局倍率 > 国际服参考）重新估值，绝不重复叠乘倍率。"""
        out = dict(item)
        snap = self._get_cached_market_snap(market_snap)
        snap_rates = (snap.get("rates") or {}) if isinstance(snap, dict) else {}
        intl_de = max(1.0, float(snap_rates.get("divine_to_exalted") or d2e or 180.0))
        intl_dc = max(1.0, float(snap_rates.get("divine_to_chaos") or d2c or 60.0))

        is_cn = self.realm == "cn"
        realm_cp = get_realm_custom_prices(self.cfg, self.realm) if self.cfg is not None else None
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if (self.cfg is not None and is_cn) else 0.0
        legacy_cn_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0)) if (self.cfg is not None and is_cn) else 1.0

        stack = max(1, int(out.get("stack") or out.get("quantity") or out.get("count") or 1))
        meta = self._lookup_market_meta(out, snap)

        item_en = str(out.get("name_en") or (meta.get("name_en") if meta else "") or "").strip()
        item_cn = str(out.get("name_cn") or out.get("name") or (meta.get("name_cn") if meta else "") or "").strip()
        category = str(out.get("category") or (meta.get("category") if meta else "") or "").strip()
        if item_en and not out.get("name_en"):
            out["name_en"] = item_en
        if category and not out.get("category"):
            out["category"] = category

        # 保留原始基准单价与来源，避免多次估值重复叠乘倍率
        base_source = str(out.get("_base_source") or out.get("source") or "")
        out["_base_source"] = base_source

        if "_base_unit_divine" in out and "_base_unit_exalted" in out:
            base_u_div = float(out.get("_base_unit_divine") or 0.0)
            base_u_ex = float(out.get("_base_unit_exalted") or 0.0)
        else:
            if meta is not None and base_source != "我的标价":
                base_u_div = float(meta.get("divine") or 0.0)
                base_u_ex = float(meta.get("exalted") or 0.0)
            else:
                cur_u_div = float(out.get("unit_divine") or 0.0)
                if cur_u_div <= 0.0 and float(out.get("total_divine") or 0.0) > 0.0:
                    cur_u_div = float(out["total_divine"]) / stack
                cur_u_ex = float(out.get("unit_exalted") or 0.0)
                if cur_u_ex <= 0.0 and float(out.get("total_exalted") or 0.0) > 0.0:
                    cur_u_ex = float(out["total_exalted"]) / stack
                base_u_div = cur_u_div
                base_u_ex = cur_u_ex
            out["_base_unit_divine"] = round(base_u_div, 4)
            out["_base_unit_exalted"] = round(base_u_ex, 2)

        # 玩家自标价稀有装备：仅当命中显式单品覆盖时覆写，否则保持标价原值
        if base_source in ("我的标价", "未定价"):
            cp_hit = (
                find_custom_item_override(realm_cp, item_en, item_cn, str(out.get("name") or ""))
                if realm_cp is not None
                else None
            )
            if cp_hit is None:
                return out

        # 国服实盘优先：当 snap['cn_live'] 包含 >=50 项完整实盘时，作为自定义覆写之下的国服实盘基价
        eff_base_de, eff_base_dc = intl_de, intl_dc
        eff_base_div, eff_base_ex = base_u_div, base_u_ex
        used_cn_live = False
        if is_cn and isinstance(snap, dict):
            raw_cn_live = snap.get("cn_live")
            if isinstance(raw_cn_live, dict) and int(raw_cn_live.get("item_count") or len(raw_cn_live.get("items") or [])) >= 50:
                cn_rates = raw_cn_live.get("rates") if isinstance(raw_cn_live.get("rates"), dict) else {}
                c_de = float(cn_rates.get("divine_to_exalted") or 0.0)
                c_dc = float(cn_rates.get("divine_to_chaos") or 0.0)
                if c_de > 10.0:
                    eff_base_de = c_de
                    if c_dc > 0.5:
                        eff_base_dc = c_dc
                cn_pmap = raw_cn_live.get("prices_map") if isinstance(raw_cn_live.get("prices_map"), dict) else {}
                cn_hit = (
                    cn_pmap.get(item_cn)
                    or cn_pmap.get(item_en.lower())
                    or cn_pmap.get(item_en)
                )
                if isinstance(cn_hit, dict) and base_source != "我的标价":
                    eff_base_div = float(cn_hit.get("divine") or 0.0)
                    eff_base_ex = float(cn_hit.get("exalted") or 0.0)
                    used_cn_live = True
                elif base_source != "我的标价" and eff_base_de != intl_de:
                    if eff_base_div <= 0 and eff_base_ex > 0 and intl_de > 10:
                        eff_base_div = eff_base_ex / intl_de
                    if eff_base_div > 0:
                        eff_base_ex = eff_base_div * eff_base_de

        res = resolve_item_price_with_custom(
            item_en,
            item_cn,
            category,
            eff_base_div,
            eff_base_ex,
            intl_de=eff_base_de,
            intl_dc=eff_base_dc,
            realm_cp=realm_cp,
            legacy_cn_de=legacy_cn_de,
            legacy_cn_mult=legacy_cn_mult,
        )
        u_div = float(res["divine"])
        u_ex = float(res["exalted"])
        out["unit_divine"] = round(u_div, 4)
        out["unit_exalted"] = round(u_ex, 2)
        out["total_divine"] = round(u_div * stack, 3)
        out["total_exalted"] = round(u_ex * stack, 1)
        out["is_custom"] = bool(res["is_custom"])
        out["custom_source"] = str(res["source"])
        out["suppressed"] = bool(res["suppressed"])
        if res["is_custom"]:
            out["source"] = "自定义物价 (0)" if res["suppressed"] else "自定义物价"
        elif used_cn_live:
            out["source"] = "国服实盘"
        elif base_source:
            out["source"] = base_source
        return out

    def revalue_tab_dict(
        self,
        tab: dict[str, Any],
        *,
        market_snap: dict[str, Any] | None = None,
        d2e: float | None = None,
        d2c: float | None = None,
    ) -> dict[str, Any]:
        """按当前自定义物价重算单个仓库页的物品明细与页汇总净值。"""
        tb = dict(tab)
        raw_items = list(tb.get("items") or [])
        if not raw_items:
            return tb
        new_items = [
            self.valuate_item(it, market_snap=market_snap, d2e=d2e, d2c=d2c)
            for it in raw_items
            if isinstance(it, dict)
        ]
        new_items.sort(key=lambda x: float(x.get("total_divine") or 0.0), reverse=True)
        tb["items"] = new_items
        tb["item_count"] = len(new_items)
        tb["total_divine"] = round(sum(float(x.get("total_divine") or 0.0) for x in new_items), 2)
        tb["total_exalted"] = round(sum(float(x.get("total_exalted") or 0.0) for x in new_items), 1)
        return tb

    def _default_data(self) -> dict[str, Any]:
        return {
            "realm": self.realm,
            "tabs": {},  # tab_key -> tab_obj
            "alerts": [],
            "history": [],  # [{"at", "total_divine", "total_exalted", "tab_count"}]
            "last_public_sync": "",
            "last_visual_scan": "",
        }

    def set_realm(self, realm: str) -> dict[str, Any]:
        """切换仓库估值账本服区：若服区变更，先保存当前服数据，再切换文件路径并重置/加载目标服数据。"""
        new_realm = _normalize_realm(realm)
        if new_realm != self.realm:
            self._save()
            self.realm = new_realm
            self.path = _resolve_realm_ledger_path(self._base_path, "stash_ledger", self.realm)
            self.data = self._default_data()
            self._load()
            self.data["realm"] = self.realm
        return self.get_overview()

    def _load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.data.update(raw)
                    self.data["realm"] = self.realm
                    if not isinstance(self.data.get("tabs"), dict):
                        self.data["tabs"] = {}
                    if not isinstance(self.data.get("history"), list):
                        self.data["history"] = []
            except Exception:
                pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
            tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
            try:
                tmp.write_text(payload, encoding="utf-8")
                tmp.replace(self.path)
            except Exception:
                try:
                    tmp.unlink(missing_ok=True)
                except Exception:
                    pass
                self.path.write_text(payload, encoding="utf-8")
        except Exception:
            pass

    def _record_history_point(self, d2e: float = 180.0) -> None:
        tot_d = round(sum(float(t.get("total_divine") or 0) for t in self.data["tabs"].values()), 2)
        tot_e = round(sum(float(t.get("total_exalted") or 0) for t in self.data["tabs"].values()), 1)
        if tot_e <= 0 and tot_d > 0:
            tot_e = round(tot_d * max(1.0, d2e), 1)
        pt = {
            "at": time.strftime("%m-%d %H:%M"),
            "total_divine": tot_d,
            "total_exalted": tot_e,
            "tab_count": len(self.data["tabs"]),
        }
        hist = self.data["history"]
        if hist and hist[-1].get("at") == pt["at"]:
            hist[-1] = pt
        else:
            hist.append(pt)
        self.data["history"] = hist[-30:]

    def ingest_public_stash(self, res: dict[str, Any], market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
        """替换所有旧的 public_trade2 仓库页，保留用户视觉扫描的私人仓库页。"""
        keep = {k: v for k, v in self.data["tabs"].items() if v.get("source") != "public_trade2"}
        d2e_in = float(res.get("d2e") or 180.0)
        for tb in res.get("tabs") or []:
            key = f"pub::{tb['tab_name']}"
            revalued = self.revalue_tab_dict(
                {**tb, "tab_key": key, "synced_at": res.get("synced_at") or time.strftime("%Y-%m-%d %H:%M")},
                market_snap=market_snap,
                d2e=d2e_in,
            )
            keep[key] = revalued
        self.data["tabs"] = keep
        self.data["alerts"] = list(res.get("alerts") or [])[:30]
        self.data["last_public_sync"] = res.get("synced_at") or time.strftime("%Y-%m-%d %H:%M")
        self._record_history_point(d2e_in)
        self._save()
        return self.get_overview(market_snap=market_snap)

    def ingest_visual_tab(
        self,
        tab_res: dict[str, Any],
        d2e: float = 180.0,
        market_snap: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tname = str(tab_res.get("tab_name") or "AI 视觉扫描仓库页").strip()
        key = f"vis::{tname}"
        tab_obj = {
            "tab_key": key,
            "tab_name": tname,
            "source": str(tab_res.get("source") or "ai_vision_db"),
            "source_label": str(tab_res.get("source_label") or "AI 视觉识图 + 1.0 市价库核验"),
            "item_count": int(tab_res.get("item_count") or len(tab_res.get("items") or [])),
            "total_divine": round(float(tab_res.get("total_divine") or 0), 2),
            "total_exalted": round(float(tab_res.get("total_exalted") or 0), 1),
            "items": list(tab_res.get("items") or []),
            "synced_at": tab_res.get("scanned_at") or time.strftime("%Y-%m-%d %H:%M"),
        }
        revalued = self.revalue_tab_dict(tab_obj, market_snap=market_snap, d2e=d2e)
        self.data["tabs"][key] = revalued
        # 同步回写至调用方的扫描结果对象，确保背包镂空网格与提示文案立即反映自定义物价
        if isinstance(tab_res, dict) and revalued.get("items"):
            tab_res["items"] = list(revalued["items"])
            tab_res["total_divine"] = revalued["total_divine"]
            tab_res["total_exalted"] = revalued["total_exalted"]
        self.data["last_visual_scan"] = tab_res.get("scanned_at") or time.strftime("%Y-%m-%d %H:%M")
        self._record_history_point(d2e)
        self._save()
        return self.get_overview(market_snap=market_snap)

    def delete_tab(self, tab_key: str) -> dict[str, Any]:
        if tab_key in self.data["tabs"]:
            del self.data["tabs"][tab_key]
            self._record_history_point()
            self._save()
        return self.get_overview()

    def get_overview(self, market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
        tabs = [
            self.revalue_tab_dict(tb, market_snap=market_snap)
            for tb in self.data["tabs"].values()
        ]
        tabs.sort(
            key=lambda x: float(x.get("total_divine") or 0),
            reverse=True,
        )
        tot_d = round(sum(float(t.get("total_divine") or 0) for t in tabs), 2)
        tot_e = round(sum(float(t.get("total_exalted") or 0) for t in tabs), 1)
        tot_items = sum(int(t.get("item_count") or 0) for t in tabs)

        # 全仓 Top 20 最值钱单品汇总
        all_items: list[dict[str, Any]] = []
        for tb in tabs:
            for it in tb.get("items") or []:
                all_items.append({**it, "tab_name": tb.get("tab_name") or ""})
        all_items.sort(key=lambda x: float(x.get("total_divine") or 0), reverse=True)

        return {
            "ok": True,
            "realm": self.realm,
            "tab_count": len(tabs),
            "total_items": tot_items,
            "total_divine": tot_d,
            "total_exalted": tot_e,
            "tabs": tabs,
            "top_items": all_items[:20],
            "alerts": list(self.data.get("alerts") or []),
            "history": list(self.data.get("history") or []),
            "last_public_sync": self.data.get("last_public_sync") or "",
            "last_visual_scan": self.data.get("last_visual_scan") or "",
        }
