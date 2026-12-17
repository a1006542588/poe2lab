"""流放实验室桌面悬浮助手 v1.5.1 · 云端同步、浮窗 AI 问做装、全服搬砖时薪榜、盯盘提醒与在线战报短链客户端。

严格保护用户隐私：
- 所有云端同步仅上传开荒进度、仓库历史净值曲线、刷图账本、价格提醒、PoB2 配置与过滤预设；
- 绝不上传任何本机 POESESSID 或敏感 Cookie！
"""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from config_store import APP_VERSION, DEFAULT_CONFIG, ConfigStore
from patch_custom_catalog import sanitize_custom_rules


class CloudSyncClient:
    def __init__(self, cfg: ConfigStore, auth: Any, stash: Any, farming: Any):
        self.cfg = cfg
        self.auth = auth
        self.stash = stash
        self.farming = farming
        self._alert_cooldowns: dict[str, float] = {}
        self._vision_quota: dict[str, Any] = {}

    def _base_url(self) -> str:
        return (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")

    def _request(
        self,
        path: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        timeout: float = 18.0,
    ) -> tuple[int, dict[str, Any], str]:
        url = f"{self._base_url()}{path}"
        headers = {
            "User-Agent": f"PoE2LabOverlay/{APP_VERSION}",
            "Accept": "application/json",
        }
        tok = str(self.cfg.get("auth_token") or "").strip()
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, json.loads(raw) if raw.strip() else {}, ""
        except urllib.error.HTTPError as he:
            raw = ""
            try:
                raw = he.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
            except Exception:
                parsed = {}
            detail = str(parsed.get("detail") or parsed.get("error") or f"HTTP {he.code}")
            return he.code, parsed, detail
        except Exception as exc:
            return 0, {}, f"网络连接失败：{str(exc)[:140]}"

    def get_vision_quota(self) -> dict[str, Any]:
        code, data, _ = self._request("/api/desktop/vision_quota", method="GET", timeout=8.0)
        if code == 200 and isinstance(data.get("vision_quota"), dict):
            self._vision_quota = data["vision_quota"]
        return dict(self._vision_quota)

    def pull_vault(self, force_patch_override: bool = False) -> dict[str, Any]:
        """从流放实验室云端拉取并智能合并开荒进度、仓库净值曲线、盯盘规则、PoB2、过滤预设与完整补丁配置。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录流放实验室账号后即可一键跨设备同步云端资产与配置！"}
        code, data, err = self._request("/api/desktop/vault", method="GET", timeout=15.0)
        if code == 401:
            return {"ok": False, "needs_login": True, "error": "登录已过期，请重新登录账号后再同步。"}
        if code != 200 or not data.get("ok"):
            return {"ok": False, "error": err or "拉取云端数据失败"}

        vault = data.get("vault") or {}
        cfg_patch: dict[str, Any] = {"cloud_last_sync": time.strftime("%m-%d %H:%M")}

        # 1) 合并 1.0 开荒多角色进度（按角色并集，绝不覆盖丢失本地新勾项）
        camp = vault.get("campaign") or {}
        if isinstance(camp, dict) and isinstance(camp.get("chars"), dict) and camp["chars"]:
            local_chars = dict(self.cfg.get("campaign_chars") or {})
            for cname, cmap in camp["chars"].items():
                if not isinstance(cmap, dict):
                    continue
                merged_c = dict(local_chars.get(cname) or {})
                for k, v in cmap.items():
                    if v:
                        merged_c[k] = True
                local_chars[cname] = merged_c
            cfg_patch["campaign_chars"] = local_chars
            if camp.get("active") and camp["active"] in local_chars:
                cfg_patch["campaign_active_char"] = camp["active"]

        # 2) 合并价格盯盘提醒规则
        alerts = vault.get("price_alerts")
        if isinstance(alerts, list) and alerts:
            cfg_patch["price_alerts"] = alerts[:15]

        # 3) 同步云端 PoB2 角色信息（若本地为空或云端非空则覆盖）
        pob = vault.get("pob_profile") or {}
        if isinstance(pob, dict):
            if pob.get("pob_code") and not self.cfg.get("pob_code"):
                cfg_patch["pob_code"] = str(pob["pob_code"])
            for k in ("pob_class", "pob_skill", "pob_level"):
                if pob.get(k):
                    cfg_patch[k] = pob[k]

        # 4) 同步网页端保存的掉落过滤预设
        fp = vault.get("filter_preset") or {}
        if isinstance(fp, dict) and fp:
            cfg_patch["cloud_filter_preset"] = fp

        # 5) 合并 HUD 显示偏好与完整客户端补丁配置（含全部模块开关 + 图标/数字/自动刷价 + BD 高危与词缀定制）
        prefs = vault.get("overlay_prefs") or {}
        patch_options_restored = False
        if isinstance(prefs, dict):
            for k in ("hud_opacity", "hud_layout", "hud_fields", "active_strategy_id"):
                if k in prefs and prefs[k] is not None:
                    cfg_patch[k] = prefs[k]
            cloud_ppo = prefs.get("price_patch_options")
            cloud_custom = prefs.get("price_patch_custom")
            try:
                cloud_ts = float(prefs.get("price_patch_options_updated_at") or 0.0)
            except Exception:
                cloud_ts = 0.0
            try:
                local_ts = float(self.cfg.get("price_patch_options_updated_at") or 0.0)
            except Exception:
                local_ts = 0.0
            should_apply_cloud_patch = bool(
                force_patch_override or local_ts <= 0.0 or (cloud_ts > 0.0 and cloud_ts > local_ts)
            )
            if should_apply_cloud_patch and isinstance(cloud_ppo, dict) and cloud_ppo:
                merged_ppo = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
                merged_ppo.update(self.cfg.get("price_patch_options") or {})
                merged_ppo.update(cloud_ppo)
                merged_ppo["custom_rules"] = sanitize_custom_rules(
                    cloud_ppo.get("custom_rules") if isinstance(cloud_ppo.get("custom_rules"), dict) else cloud_custom
                )
                cfg_patch["price_patch_options"] = merged_ppo
                cfg_patch["price_patch_options_updated_at"] = max(local_ts, cloud_ts, time.time() if force_patch_override else 0.0)
                patch_options_restored = True
            elif should_apply_cloud_patch and isinstance(cloud_custom, dict) and cloud_custom:
                merged_ppo = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
                merged_ppo.update(self.cfg.get("price_patch_options") or {})
                merged_ppo["custom_rules"] = sanitize_custom_rules(cloud_custom)
                cfg_patch["price_patch_options"] = merged_ppo
                cfg_patch["price_patch_options_updated_at"] = max(local_ts, cloud_ts)
                patch_options_restored = True

        self.cfg.update(cfg_patch)

        # 6) 合并仓库历史净资产曲线（按时间戳去重）
        sh = vault.get("stash_history") or {}
        if isinstance(sh, dict) and isinstance(sh.get("history"), list):
            local_hist = list(self.stash.data.get("history") or [])
            by_at = {str(h.get("at") or ""): h for h in local_hist if isinstance(h, dict)}
            for h in sh["history"]:
                if isinstance(h, dict) and h.get("at"):
                    by_at.setdefault(str(h["at"]), h)
            merged_hist = sorted(by_at.values(), key=lambda x: str(x.get("at") or ""))[-30:]
            self.stash.data["history"] = merged_hist
            self.stash._save()

        # 7) 合并自定义刷图策略
        fl = vault.get("farming_ledger") or {}
        if isinstance(fl, dict) and isinstance(fl.get("custom_strategies"), list):
            local_cs = {s.get("id"): s for s in (self.farming.data.get("custom_strategies") or []) if isinstance(s, dict)}
            for s in fl["custom_strategies"]:
                if isinstance(s, dict) and s.get("id"):
                    local_cs.setdefault(s["id"], s)
            self.farming.data["custom_strategies"] = list(local_cs.values())
            self.farming._save()

        return {
            "ok": True,
            "vault": vault,
            "has_cloud_filter": bool(fp),
            "patch_options_restored": patch_options_restored,
            "synced_at": cfg_patch["cloud_last_sync"],
            "message": f"云端漫游同步完成（{cfg_patch['cloud_last_sync']}）！",
        }

    def push_vault(self) -> dict[str, Any]:
        """将当前本机开荒进度、仓库净值曲线、价格盯盘、PoB2 角色与 HUD 偏好安全备份至云端（严禁传 POESESSID）。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录流放实验室账号后即可云端备份不丢档！"}
        payload = {
            "campaign": {
                "active": self.cfg.get("campaign_active_char") or "1.0 主号",
                "chars": self.cfg.get("campaign_chars") or {},
            },
            "stash_history": {
                "history": (self.stash.data.get("history") or [])[-30:],
                "tab_count": len(self.stash.data.get("tabs") or {}),
                "last_sync": time.strftime("%Y-%m-%d %H:%M"),
            },
            "farming_ledger": {
                "active_strategy_id": self.cfg.get("active_strategy_id") or "breach_juiced",
                "custom_strategies": (self.farming.data.get("custom_strategies") or [])[:20],
            },
            "price_alerts": (self.cfg.get("price_alerts") or [])[:15],
            "pob_profile": {
                "pob_code": str(self.cfg.get("pob_code") or "")[:16000],
                "pob_class": self.cfg.get("pob_class") or "",
                "pob_skill": self.cfg.get("pob_skill") or "",
                "pob_level": int(self.cfg.get("pob_level") or 90),
            },
            "overlay_prefs": {
                "hud_opacity": float(self.cfg.get("hud_opacity") or 0.84),
                "hud_layout": self.cfg.get("hud_layout") or "horizontal",
                "hud_fields": self.cfg.get("hud_fields") or {},
                "active_strategy_id": self.cfg.get("active_strategy_id") or "breach_juiced",
                "price_patch_options": {
                    **(DEFAULT_CONFIG.get("price_patch_options") or {}),
                    **(self.cfg.get("price_patch_options") or {}),
                    "custom_rules": sanitize_custom_rules((self.cfg.get("price_patch_options") or {}).get("custom_rules")),
                },
                "price_patch_options_updated_at": float(self.cfg.get("price_patch_options_updated_at") or time.time()),
                "price_patch_custom": sanitize_custom_rules((self.cfg.get("price_patch_options") or {}).get("custom_rules")),
            },
        }
        code, data, err = self._request("/api/desktop/vault", method="PUT", body=payload, timeout=15.0)
        if code == 401:
            return {"ok": False, "needs_login": True, "error": "登录状态已失效，请重新登录。"}
        if code != 200 or not data.get("ok"):
            return {"ok": False, "error": err or "云端同步保存失败"}
        ts = time.strftime("%m-%d %H:%M")
        self.cfg.update({"cloud_last_sync": ts})
        return {"ok": True, "synced_at": ts, "message": f"已将补丁方案与 BD 定制 / 开荒进度 / 仓库曲线 / 盯盘规则备份到云端（{ts}）！"}

    def sync_cloud_filter_to_game(self, patch_manager: Any) -> dict[str, Any]:
        """从云端保险库读取你在网页「掉落过滤工坊」保存的过滤预设，一键直装进游戏并提示热重载！"""
        pulled = self.pull_vault()
        if not pulled.get("ok"):
            return pulled
        fp = (pulled.get("vault") or {}).get("filter_preset") or self.cfg.get("cloud_filter_preset") or {}
        if not isinstance(fp, dict) or not fp:
            return {
                "ok": False,
                "error": "你的云端还没有保存过网页版过滤预设！请先打开 poe2lab.cc → 实用工坊 → 掉落过滤工坊，点击「☁️ 保存到云端」后再回来一键同步。",
            }
        opts = {
            "strictness": int(fp.get("strictness", 2)),
            "server_lang": str(fp.get("server_lang") or ("cn_zh" if self.cfg.get("realm") == "cn" else "global_en")),
            "theme": str(fp.get("theme") or "sanctum_gold"),
            "build_archetype": str(fp.get("build_archetype") or "ranger_bow"),
            "enable_price_voice": bool(fp.get("enable_price_voice", True)),
            "filter_name": str(fp.get("filter_name") or "PoE2Lab_Cloud_Sync"),
        }
        res = patch_manager.install_loot_filter(opts)
        if res.get("ok"):
            res["message"] = f"☁️ 已从网页云端同步并安装「{opts['filter_name']}.filter」，游戏内按 F6 即可热重载生效！"
        return res

    def ask_quick_craft(
        self,
        raw_item_text: str,
        market_summary: str = "",
        goal_hint: str = "",
    ) -> dict[str, Any]:
        """悬浮窗内 5 秒极速 AI 做装诊断（不用切浏览器，登录享 20 次/天并自动同步网页历史对话）。"""
        txt = (raw_item_text or "").strip()
        if len(txt) < 6:
            return {"ok": False, "error": "请先查价一件装备再点击「AI 问做装」。"}
        payload = {
            "raw_item_text": txt[:11000],
            "market_summary": (market_summary or "")[:1000],
            "goal_hint": (goal_hint or "")[:360],
            "pob_class": str(self.cfg.get("pob_class") or ""),
            "pob_skill": str(self.cfg.get("pob_skill") or ""),
            "realm": self.cfg.get("realm") or "global",
        }
        code, data, err = self._request("/api/desktop/quick_craft", method="POST", body=payload, timeout=52.0)
        if code == 200 and data.get("ok"):
            return data
        if code in (401, 402, 429):
            return {
                "ok": False,
                "needs_login": code == 401 or not bool(self.cfg.get("auth_token")),
                "error": err or "今日免费试问次数已用完，免费登录流放实验室账号即享 20 次/天！",
            }
        return {"ok": False, "error": err or "浮窗 AI 做装诊断暂不可用，请稍后重试。"}

    def fetch_strategy_board(self, realm: str = "") -> dict[str, Any]:
        r = realm if realm in ("global", "cn") else (self.cfg.get("realm") or "global")
        code, data, err = self._request(f"/api/desktop/strategy_board?realm={urllib.parse.quote(r)}", method="GET", timeout=12.0)
        if code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": err or "拉取全服搬砖时薪榜失败", "strategies": []}

    def submit_strategy_report(self, maps_snap: dict[str, Any], ledger_summary: dict[str, Any]) -> dict[str, Any]:
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录后即可贡献匿名实测并解锁完整全服时薪榜！"}
        runs = int(ledger_summary.get("session_runs") or 0)
        if runs < 3:
            return {"ok": False, "error": f"为保证榜单真实准确，本轮至少完成 3 张图后再上报（当前 {runs} 张）。"}
        strat = ledger_summary.get("active_strategy") or {}
        payload = {
            "realm": self.cfg.get("realm") or "global",
            "strategy_id": str(strat.get("id") or "custom"),
            "strategy_name": str(strat.get("name") or "自定义策略"),
            "maps_run": runs,
            "avg_map_sec": max(25.0, float((maps_snap or {}).get("avg_sec") or 180.0)),
            "cost_per_map_ex": float(strat.get("cost_ex") or 0.0),
            "div_per_hour": float(ledger_summary.get("div_per_hour") or 0.0),
            "net_divine": float(ledger_summary.get("net_div") or 0.0),
        }
        code, data, err = self._request("/api/desktop/strategy_report", method="POST", body=payload, timeout=12.0)
        if code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": err or "上报实测失败"}

    def create_share_card(self, title: str, kind: str, summary_md: str, tags: list[str] | None = None) -> dict[str, Any]:
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录账号即可一键生成可点击的 poe2lab.cc/s/xxx 在线鉴宝与刷图战报短链！"}
        payload = {
            "title": (title or "流放实验室分享")[:140],
            "kind": kind if kind in ("item", "farming", "stash") else "item",
            "summary_md": (summary_md or "")[:15000],
            "tags": list(tags or ["桌面悬浮助手", "1.0"])[:8],
        }
        code, data, err = self._request("/api/desktop/share_card", method="POST", body=payload, timeout=12.0)
        if code == 200 and data.get("ok"):
            return data
        return {"ok": False, "needs_login": code == 401, "error": err or "生成在线短链失败"}

    def evaluate_price_alerts(self, market_snap: dict[str, Any] | None) -> list[dict[str, Any]]:
        """根据最新实时市价检查用户设置的通货/暗金盯盘价格提醒（带 30 分钟冷却防刷屏）。"""
        rules = self.cfg.get("price_alerts") or []
        items = (market_snap or {}).get("items") or []
        if not rules or not items:
            return []
        rates = (market_snap or {}).get("rates") or {}
        d2e = float(rates.get("divine_to_exalted") or 180.0)
        now = time.time()
        triggered: list[dict[str, Any]] = []

        for rule in rules:
            if not isinstance(rule, dict) or not rule.get("enabled", True):
                continue
            rid = str(rule.get("id") or rule.get("query") or "")
            q = str(rule.get("query") or "").strip().lower()
            op = str(rule.get("op") or "lte")  # lte (跌破/买入) | gte (涨破/出货)
            unit = str(rule.get("unit") or "D").upper()  # D | E
            target = float(rule.get("target") or 0)
            if not q or target <= 0:
                continue
            if now - self._alert_cooldowns.get(rid, 0) < 1800:
                continue

            hit = None
            for it in items:
                cn = str(it.get("name_cn") or "").lower()
                en = str(it.get("name_en") or "").lower()
                if q == cn or q == en or (len(q) >= 2 and (q in cn or q in en)):
                    hit = it
                    break
            if not hit:
                continue

            cur_d = float(hit.get("divine") or 0.0)
            cur_e = float(hit.get("exalted") or cur_d * d2e)
            cur_val = cur_d if unit == "D" else cur_e
            if cur_val <= 0:
                continue
            matched = (cur_val <= target) if op == "lte" else (cur_val >= target)
            if matched:
                self._alert_cooldowns[rid] = now
                act = "已跌破目标抄底价" if op == "lte" else "已涨破目标出货价"
                triggered.append({
                    "id": rid,
                    "name_cn": hit.get("name_cn") or hit.get("name_en") or rule.get("query"),
                    "current_val": round(cur_val, 2),
                    "target": target,
                    "unit": unit,
                    "op": op,
                    "message": f"🔔 盯盘触发：「{hit.get('name_cn') or rule.get('query')}」现价 {cur_val:.2f}{unit}，{act} ({target}{unit})！",
                })
        return triggered
