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

from config_store import ConfigStore, get_data_dir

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

    def add_loot(self, label: str, exalted: float = 0.0, divine: float = 0.0, d2e: float = 180.0, source: str = "manual") -> dict[str, Any]:
        rate = max(1.0, float(d2e or 180.0))
        ex_val = float(exalted or 0.0)
        div_val = float(divine or 0.0)
        if div_val > 0 and ex_val <= 0:
            ex_val = div_val * rate
        elif ex_val > 0 and div_val <= 0:
            div_val = ex_val / rate
        evt = {
            "ts": time.time(),
            "time": time.strftime("%H:%M:%S"),
            "label": (label or "掉落收益").strip()[:48],
            "exalted": round(ex_val, 1),
            "divine": round(div_val, 3),
            "source": source,
        }
        self.data["loot_events"].append(evt)
        self.data["loot_events"] = self.data["loot_events"][-150:]
        self._save()
        return evt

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

    def build_hud_summary(self, map_snap: dict[str, Any], d2e: float = 180.0) -> dict[str, Any]:
        """融合 Client.txt 刷图快照与本轮策略成本/产出，返回透明 HUD 与主控台共用的实时收益统计。"""
        rate = max(1.0, float(d2e or 180.0))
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
        gross_ex = round(sum(float(x.get("exalted") or 0.0) for x in loot_events), 1)
        gross_div = round(gross_ex / rate, 2)

        net_ex = round(gross_ex - total_cost_ex, 1)
        net_div = round(net_ex / rate, 2)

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
        self._load()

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

    def ingest_public_stash(self, res: dict[str, Any]) -> dict[str, Any]:
        """替换所有旧的 public_trade2 仓库页，保留用户视觉扫描的私人仓库页。"""
        keep = {k: v for k, v in self.data["tabs"].items() if v.get("source") != "public_trade2"}
        for tb in res.get("tabs") or []:
            key = f"pub::{tb['tab_name']}"
            keep[key] = {**tb, "tab_key": key, "synced_at": res.get("synced_at") or time.strftime("%Y-%m-%d %H:%M")}
        self.data["tabs"] = keep
        self.data["alerts"] = list(res.get("alerts") or [])[:30]
        self.data["last_public_sync"] = res.get("synced_at") or time.strftime("%Y-%m-%d %H:%M")
        self._record_history_point(float(res.get("d2e") or 180.0))
        self._save()
        return self.get_overview()

    def ingest_visual_tab(self, tab_res: dict[str, Any], d2e: float = 180.0) -> dict[str, Any]:
        tname = str(tab_res.get("tab_name") or "AI 视觉扫描仓库页").strip()
        key = f"vis::{tname}"
        self.data["tabs"][key] = {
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
        self.data["last_visual_scan"] = tab_res.get("scanned_at") or time.strftime("%Y-%m-%d %H:%M")
        self._record_history_point(d2e)
        self._save()
        return self.get_overview()

    def delete_tab(self, tab_key: str) -> dict[str, Any]:
        if tab_key in self.data["tabs"]:
            del self.data["tabs"][tab_key]
            self._record_history_point()
            self._save()
        return self.get_overview()

    def get_overview(self) -> dict[str, Any]:
        tabs = sorted(
            self.data["tabs"].values(),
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
