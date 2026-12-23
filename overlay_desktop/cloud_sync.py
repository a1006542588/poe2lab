"""流放实验室桌面悬浮助手 v1.5.1 · 云端同步、浮窗 AI 问做装、全服搬砖时薪榜、盯盘提醒与在线战报短链客户端。

严格保护用户隐私：
- 所有云端同步仅上传开荒进度、仓库历史净值曲线、刷图账本、价格提醒、PoB2 配置与过滤预设；
- 绝不上传任何本机 POESESSID 或敏感 Cookie！
"""
from __future__ import annotations

import base64
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

from config_store import APP_VERSION, DEFAULT_CONFIG, HOTFIX_VERSION, ConfigStore
try:
    from ssl_helper import create_ssl_context, format_ssl_network_error
except Exception:
    def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
        return ssl.create_default_context()

    def format_ssl_network_error(exc: Any, prefix: str = "网络连接失败") -> str:  # type: ignore[misc]
        return f"{prefix}：{str(exc)[:140]}"
from patch_custom_catalog import sanitize_custom_rules
try:
    from custom_price_engine import (
        find_custom_item_override,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
        sanitize_custom_prices_cfg,
    )
except ImportError:
    from overlay_desktop.custom_price_engine import (
        find_custom_item_override,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
        sanitize_custom_prices_cfg,
    )

_MAX_WISH_IMAGE_BYTES = 2 * 1024 * 1024
_SAFE_WISH_META_KEYS = frozenset({
    "app_version",
    "hotfix_version",
    "realm",
    "client_kind",
    "active_tab",
    "os",
})
_WISH_DATA_URL_RE = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", re.DOTALL)


class CloudSyncClient:
    def __init__(self, cfg: ConfigStore, auth: Any, stash: Any, farming: Any):
        self.cfg = cfg
        self.auth = auth
        self.stash = stash
        self.farming = farming
        self._alert_cooldowns: dict[str, float] = {}
        self._vision_quota: dict[str, Any] = {}
        self.active_hotfix_version: str = str(HOTFIX_VERSION)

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
        ctx = create_ssl_context()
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
            return 0, {}, format_ssl_network_error(exc, "网络连接失败")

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
            local_ppo = self.cfg.get("price_patch_options") if isinstance(self.cfg.get("price_patch_options"), dict) else {}
            local_cp_raw = local_ppo.get("custom_prices") if isinstance(local_ppo, dict) else None
            cloud_cp_raw = (
                cloud_ppo.get("custom_prices")
                if isinstance(cloud_ppo, dict) and isinstance(cloud_ppo.get("custom_prices"), dict)
                else (prefs.get("price_patch_custom_prices") if isinstance(prefs.get("price_patch_custom_prices"), dict) else None)
            )
            if should_apply_cloud_patch and isinstance(cloud_ppo, dict) and cloud_ppo:
                merged_ppo = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
                merged_ppo.update(local_ppo)
                merged_ppo.update(cloud_ppo)
                merged_ppo["custom_rules"] = sanitize_custom_rules(
                    cloud_ppo.get("custom_rules") if isinstance(cloud_ppo.get("custom_rules"), dict) else cloud_custom
                )
                if isinstance(cloud_cp_raw, dict) and cloud_cp_raw:
                    clean_cp = sanitize_custom_prices_cfg(cloud_cp_raw)
                    if isinstance(local_cp_raw, dict) and local_cp_raw:
                        clean_local_cp = sanitize_custom_prices_cfg(local_cp_raw)
                        for r_slot in ("cn", "global"):
                            if r_slot not in cloud_cp_raw and r_slot in local_cp_raw:
                                clean_cp[r_slot] = clean_local_cp[r_slot]
                    merged_ppo["custom_prices"] = clean_cp
                elif isinstance(local_cp_raw, dict) and local_cp_raw:
                    merged_ppo["custom_prices"] = sanitize_custom_prices_cfg(local_cp_raw)
                else:
                    merged_ppo["custom_prices"] = sanitize_custom_prices_cfg(None)
                cfg_patch["price_patch_options"] = merged_ppo
                cfg_patch["price_patch_options_updated_at"] = max(local_ts, cloud_ts, time.time() if force_patch_override else 0.0)
                patch_options_restored = True
            elif should_apply_cloud_patch and isinstance(cloud_custom, dict) and cloud_custom:
                merged_ppo = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
                merged_ppo.update(local_ppo)
                merged_ppo["custom_rules"] = sanitize_custom_rules(cloud_custom)
                merged_ppo["custom_prices"] = sanitize_custom_prices_cfg(
                    cloud_cp_raw if isinstance(cloud_cp_raw, dict) and cloud_cp_raw else local_cp_raw
                )
                cfg_patch["price_patch_options"] = merged_ppo
                cfg_patch["price_patch_options_updated_at"] = max(local_ts, cloud_ts)
                patch_options_restored = True
            elif local_cp_raw is None and isinstance(cloud_cp_raw, dict) and cloud_cp_raw:
                merged_ppo = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
                merged_ppo.update(local_ppo)
                merged_ppo["custom_prices"] = sanitize_custom_prices_cfg(cloud_cp_raw)
                cfg_patch["price_patch_options"] = merged_ppo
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
                    "custom_prices": sanitize_custom_prices_cfg((self.cfg.get("price_patch_options") or {}).get("custom_prices")),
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

    def sync_cloud_filter_to_game(
        self,
        patch_manager: Any,
        market_items: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """从云端保险库读取你在网页「掉落过滤工坊」保存的完整专业过滤预设，保留全部规则/分档/语音与显价兼容配置一键直装进游戏！"""
        pulled = self.pull_vault()
        if not pulled.get("ok"):
            return pulled
        fp_root = (pulled.get("vault") or {}).get("filter_preset") or self.cfg.get("cloud_filter_preset") or {}
        if not isinstance(fp_root, dict) or not fp_root:
            return {
                "ok": False,
                "error": "你的云端还没有保存过网页版过滤预设！请先打开 poe2lab.cc → 实用工坊 → 掉落过滤工坊，点击「☁️ 存云端方案」后再回来一键同步。",
            }

        # 若云端存有多方案列表（presets + active_preset_id），优先提取当前激活方案的完整 config，并合并顶层字段兜底
        fp: dict[str, Any] = {k: v for k, v in fp_root.items() if k not in ("presets", "active_preset_id")}
        presets = fp_root.get("presets")
        active_pid = str(fp_root.get("active_preset_id") or "")
        if isinstance(presets, list) and presets:
            picked = next((p for p in presets if isinstance(p, dict) and str(p.get("id") or "") == active_pid), None)
            if picked is None:
                picked = presets[0] if isinstance(presets[0], dict) else None
            if isinstance(picked, dict) and isinstance(picked.get("config"), dict):
                fp.update(picked["config"])

        default_lang = "cn_zh" if self.cfg.get("realm") == "cn" else "global_en"
        server_lang = "cn_zh" if fp.get("server_lang") == "cn_zh" else (
            "global_en" if fp.get("server_lang") == "global_en" else default_lang
        )
        unid_rules = dict(fp.get("unid_tier_rules") or {})
        if "compat_price_patch" in fp and fp["compat_price_patch"] is not None:
            compat_pp = bool(fp["compat_price_patch"])
        elif "_compat_price_patch" in unid_rules:
            compat_pp = bool(unid_rules["_compat_price_patch"])
        else:
            compat_pp = (server_lang == "cn_zh")

        opts: dict[str, Any] = {
            "filter_name": str(fp.get("filter_name") or "PoE2Lab_Cloud_Sync"),
            "strictness": int(fp.get("strictness", 2)),
            "server_lang": server_lang,
            "theme": str(fp.get("theme") or "sanctum_gold"),
            "use_live_market": bool(fp.get("use_live_market", True)),
            "enable_price_voice": bool(fp.get("enable_price_voice", False)),
            "compat_price_patch": compat_pp,
            "min_waystone_tier": int(fp.get("min_waystone_tier", 5)),
            "min_skill_gem_level": int(fp.get("min_skill_gem_level", 14)),
            "min_base_ilvl": int(fp.get("min_base_ilvl", 78)),
            "min_gold": int(fp.get("min_gold", 250)),
            "show_salvage": bool(fp.get("show_salvage", True)),
            "show_scrolls": bool(fp.get("show_scrolls", False)),
            "show_rare_jewelry": bool(fp.get("show_rare_jewelry", True)),
            "build_archetype": str(fp.get("build_archetype") or ""),
            "workbench_class": str(fp.get("workbench_class") or ""),
            "highlight_bases": list(fp.get("highlight_bases") or []),
            "custom_sounds": dict(fp.get("custom_sounds") or {}),
            "voice_lines": dict(fp.get("voice_lines") or {}),
            "sound_volume": int(fp.get("sound_volume", 260)),
            "style_overrides": dict(fp.get("style_overrides") or {}),
            "item_tier_overrides": dict(fp.get("item_tier_overrides") or {}),
            "tier_thresholds": dict(fp.get("tier_thresholds") or {}),
            "unid_tier_rules": unid_rules,
            "sandbox_area_level": int(fp.get("sandbox_area_level", 79)),
            "custom_rules": list(fp.get("custom_rules") or []),
            "raw_override_text": str(fp.get("raw_override_text") or ""),
        }
        res = patch_manager.install_loot_filter(opts, market_items=market_items)
        if res.get("ok"):
            res["message"] = f"☁️ 已从云端同步并安装「{res.get('filename', opts['filter_name'] + '.filter')}」（完整保留全部专业规则与分档），游戏内按 F6 即可热重载生效！"
        return res

    def load_cloud_filter_presets(self) -> dict[str, Any]:
        """读取云端保险库中的多套过滤方案列表（供桌面端专业过滤工坊切换）。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": True, "logged_in": False, "presets": [], "active_preset_id": ""}
        code, data, err = self._request("/api/desktop/vault", method="GET", timeout=12.0)
        if code == 401:
            return {"ok": False, "needs_login": True, "presets": [], "error": "登录状态已失效，请重新登录。"}
        if code != 200 or not data.get("ok"):
            return {"ok": False, "presets": [], "error": err or "拉取云端过滤方案失败"}
        fp = (data.get("vault") or {}).get("filter_preset") or {}
        if isinstance(fp, dict):
            self.cfg.update({"cloud_filter_preset": fp})
            if isinstance(fp.get("presets"), list) and fp["presets"]:
                return {
                    "ok": True,
                    "logged_in": True,
                    "presets": fp["presets"][:6],
                    "active_preset_id": str(fp.get("active_preset_id") or fp["presets"][0].get("id") or ""),
                }
            if fp.get("filter_name") or fp.get("strictness") is not None:
                return {
                    "ok": True,
                    "logged_in": True,
                    "presets": [{
                        "id": "cloud_default",
                        "name": str(fp.get("filter_name") or "云端默认方案"),
                        "server_lang": str(fp.get("server_lang") or "global_en"),
                        "strictness": int(fp.get("strictness", 2)),
                        "config": fp,
                    }],
                    "active_preset_id": "cloud_default",
                }
        return {"ok": True, "logged_in": True, "presets": [], "active_preset_id": ""}

    def save_cloud_filter_preset(self, vault_payload: dict[str, Any]) -> dict[str, Any]:
        """将当前专业过滤方案（含全部自定义规则/分档/语音/显价兼容开关）保存到云端保险库。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录流放实验室账号后即可保存云端多方案并跨设备漫游！"}
        clean = dict(vault_payload or {})
        clean.pop("uploaded_sounds", None)
        code, data, err = self._request("/api/desktop/vault", method="PUT", body={"filter_preset": clean}, timeout=15.0)
        if code == 401:
            return {"ok": False, "needs_login": True, "error": "登录已过期，请重新登录。"}
        if code != 200 or not data.get("ok"):
            return {"ok": False, "error": err or "保存云端过滤方案失败"}
        self.cfg.update({"cloud_filter_preset": clean})
        return {"ok": True, "message": "云端过滤方案已保存！"}

    def share_filter_preset(self, title: str, description: str, filter_config: dict[str, Any]) -> dict[str, Any]:
        """调用站内分享短链接口生成可一键导入的专业过滤方案短链。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "免费登录账号后即可生成过滤方案分享短链发给好友！"}
        cfg_clean = dict(filter_config or {})
        cfg_clean.pop("uploaded_sounds", None)
        body = {
            "title": str(title or "我的流放之路 2 过滤方案")[:120],
            "description": str(description or "")[:400],
            "filter_config": cfg_clean,
        }
        code, data, err = self._request("/api/workshop/filter/share", method="POST", body=body, timeout=15.0)
        if code == 401:
            return {"ok": False, "needs_login": True, "error": "登录状态已失效，请重新登录。"}
        if code == 200 and data.get("ok"):
            return data
        return {"ok": False, "error": err or "生成分享短链失败"}

    def ai_generate_filter_rule(self, instruction: str, server_lang: str = "global_en") -> dict[str, Any]:
        """在桌面端专业过滤工坊中调用云端 AI 生成经官方白名单核验的过滤规则积木。"""
        body = {
            "instruction": str(instruction or "").strip()[:1000],
            "server_lang": "cn_zh" if server_lang == "cn_zh" else "global_en",
            "model_slug": "",
        }
        code, data, err = self._request("/api/workshop/filter/ai_rule", method="POST", body=body, timeout=50.0)
        if code == 200 and data.get("ok"):
            return data
        if code in (401, 402, 429):
            return {
                "ok": False,
                "needs_login": code == 401 or not bool(self.cfg.get("auth_token")),
                "error": err or "今日免费 AI 生成次数已用完，登录账号即可继续使用。",
            }
        return {"ok": False, "error": err or "云端智能规则生成暂不可用，请使用下方快捷规则模板或手动积木添加。"}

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

    def evaluate_price_alerts(
        self,
        market_snap: dict[str, Any] | None,
        realm: str = "",
    ) -> list[dict[str, Any]]:
        """根据最新实时市价检查用户设置的通货/暗金盯盘价格提醒（带 30 分钟按服冷却防刷屏）。

        - 支持单条提醒可选字段 `realm`（'all' / 'global' / 'cn'，空串或 'all' 在双服均生效）；
        - 当生效服区为 'cn' 时，优先查 `market_snap['cn_live']['prices_map']` 国服实盘价，
          未命中且条目有 `divine > 0` 时按国服 `d2e` 重算 `exalted`。
        """
        rules = self.cfg.get("price_alerts") or []
        snap = market_snap if isinstance(market_snap, dict) else {}
        items = snap.get("items") or []
        active_realm = "cn" if str(realm or self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"

        cn_live = snap.get("cn_live") if isinstance(snap.get("cn_live"), dict) else {}
        cn_prices_map = cn_live.get("prices_map") if isinstance(cn_live.get("prices_map"), dict) else {}
        cn_rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}
        rates = snap.get("rates") if isinstance(snap.get("rates"), dict) else {}

        realm_cp = get_realm_custom_prices(self.cfg, active_realm)
        has_custom_items = bool(realm_cp.get("enabled") and realm_cp.get("items"))
        if not rules or (not items and not (active_realm == "cn" and cn_prices_map) and not has_custom_items):
            return []

        intl_de = max(1.0, float(rates.get("divine_to_exalted") or (180.0 if active_realm == "cn" else 150.0)))
        intl_dc = max(1.0, float(rates.get("divine_to_chaos") or 60.0))
        legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0) if active_realm == "cn" else 0.0
        legacy_cn_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0)) if active_realm == "cn" else 1.0
        eff_de, eff_dc, is_custom_rate = resolve_effective_custom_rates(
            intl_de, intl_dc, realm_cp, legacy_cn_de=legacy_cn_de
        )

        if active_realm == "cn":
            if is_custom_rate:
                d2e, d2c = eff_de, eff_dc
            else:
                live_de = float(cn_rates.get("divine_to_exalted") or 0.0)
                d2e = live_de if live_de > 10 else eff_de
                live_dc = float(cn_rates.get("divine_to_chaos") or 0.0)
                d2c = live_dc if live_dc > 1 else eff_dc
        else:
            d2e, d2c = eff_de, eff_dc
        d2e = max(1.0, d2e)
        e_per_c = d2e / max(1.0, d2c)

        def _norm_k(s: str) -> str:
            return re.sub(r"[\s''`\-·•_]+", "", str(s or "").strip().lower())

        # 构建国服实盘索引（仅在 cn 服区下构建，零开销）
        cn_exact: dict[str, tuple[str, dict[str, Any]]] = {}
        cn_norm: dict[str, tuple[str, dict[str, Any]]] = {}
        cn_entries: list[tuple[str, dict[str, Any]]] = []
        if active_realm == "cn" and cn_prices_map:
            for k_raw, rec in cn_prices_map.items():
                if not isinstance(rec, dict):
                    continue
                k_str = str(k_raw or "").strip()
                cn_entries.append((k_str, rec))
                for cand in (k_str, str(rec.get("name_cn") or ""), str(rec.get("name_en") or ""), str(rec.get("name") or "")):
                    c_low = cand.strip().lower()
                    if c_low:
                        cn_exact.setdefault(c_low, (k_str, rec))
                    c_nk = _norm_k(cand)
                    if c_nk:
                        cn_norm.setdefault(c_nk, (k_str, rec))

        def _extract_cn_prices(rec: dict[str, Any]) -> tuple[float, float]:
            rd = float(rec.get("divine") or 0.0)
            re_v = float(rec.get("exalted") or 0.0)
            rc = float(rec.get("chaos") or 0.0)
            if re_v <= 0 and rd > 0:
                re_v = rd * d2e
            elif re_v <= 0 and rc > 0:
                re_v = rc * e_per_c
            if rd <= 0 and re_v > 0:
                rd = re_v / d2e
            return rd, re_v

        now = time.time()
        triggered: list[dict[str, Any]] = []

        for rule in rules:
            if not isinstance(rule, dict) or not rule.get("enabled", True):
                continue
            rule_realm = str(rule.get("realm") or "").strip().lower()
            if rule_realm in ("global", "cn") and rule_realm != active_realm:
                continue

            rid = str(rule.get("id") or rule.get("query") or "")
            q = str(rule.get("query") or "").strip().lower()
            q_nk = _norm_k(q)
            op = str(rule.get("op") or "lte")  # lte (跌破/买入) | gte (涨破/出货)
            unit = str(rule.get("unit") or "D").upper()  # D | E
            target = float(rule.get("target") or 0)
            if not q or target <= 0:
                continue
            cd_key = f"{active_realm}:{rid}"
            if now - self._alert_cooldowns.get(cd_key, 0) < 1800:
                continue

            # 在标准 items 表中查找匹配项（先精确，再子串）
            hit = None
            for it in items:
                if not isinstance(it, dict):
                    continue
                cn = str(it.get("name_cn") or "").strip().lower()
                en = str(it.get("name_en") or "").strip().lower()
                if q == cn or q == en or (q_nk and (q_nk == _norm_k(cn) or q_nk == _norm_k(en))):
                    hit = it
                    break
            if hit is None and len(q) >= 2:
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    cn = str(it.get("name_cn") or "").lower()
                    en = str(it.get("name_en") or "").lower()
                    if q in cn or q in en:
                        hit = it
                        break

            cur_d = 0.0
            cur_e = 0.0
            disp_name = str(rule.get("query") or "")
            price_source = "global_market"

            # 优先检查当前服区自定义单品/倍率/汇率
            cp_unlisted_hit = (
                find_custom_item_override(realm_cp, str(rule.get("query") or ""))
                if (hit is None and has_custom_items)
                else None
            )
            cp_res = None
            if hit is not None or cp_unlisted_hit is not None:
                c_en = (str(hit.get("name_en") or "") if isinstance(hit, dict) else "") or (
                    cp_unlisted_hit[1].get("name_en") or (cp_unlisted_hit[0] if cp_unlisted_hit[0].isascii() else "")
                    if cp_unlisted_hit
                    else ""
                )
                c_cn = (str(hit.get("name_cn") or "") if isinstance(hit, dict) else "") or (
                    cp_unlisted_hit[1].get("name_cn") or cp_unlisted_hit[0]
                    if cp_unlisted_hit
                    else str(rule.get("query") or "")
                )
                c_cat = str(hit.get("category") or "") if isinstance(hit, dict) else str((cp_unlisted_hit[1] if cp_unlisted_hit else {}).get("category") or "")
                cp_res = resolve_item_price_with_custom(
                    c_en,
                    c_cn,
                    c_cat,
                    float(hit.get("divine") or 0.0) if isinstance(hit, dict) else 0.0,
                    float(hit.get("exalted") or 0.0) if isinstance(hit, dict) else 0.0,
                    intl_de=intl_de,
                    intl_dc=intl_dc,
                    realm_cp=realm_cp,
                    legacy_cn_de=legacy_cn_de,
                    legacy_cn_mult=legacy_cn_mult,
                )

            if cp_res is not None and cp_res.get("is_custom"):
                if cp_res.get("suppressed"):
                    continue
                cur_d = float(cp_res["divine"])
                cur_e = float(cp_res["exalted"])
                disp_name = (
                    (str(hit.get("name_cn") or hit.get("name_en") or "") if isinstance(hit, dict) else "")
                    or (str(cp_unlisted_hit[1].get("name_cn") or cp_unlisted_hit[0]) if cp_unlisted_hit else "")
                    or str(rule.get("query") or "")
                )
                price_source = str(cp_res["source"])
            elif active_realm == "cn":
                cn_match: tuple[str, dict[str, Any]] | None = None
                if cn_exact or cn_norm:
                    cn_match = cn_exact.get(q) or (cn_norm.get(q_nk) if q_nk else None)
                    if cn_match is None and hit is not None:
                        for h_cand in (str(hit.get("name_cn") or ""), str(hit.get("name_en") or "")):
                            hl = h_cand.strip().lower()
                            hnk = _norm_k(h_cand)
                            cn_match = (cn_exact.get(hl) if hl else None) or (cn_norm.get(hnk) if hnk else None)
                            if cn_match is not None:
                                break
                    if cn_match is None and len(q) >= 2:
                        for k_str, rec in cn_entries:
                            k_l = k_str.lower()
                            r_cn = str(rec.get("name_cn") or "").lower()
                            r_en = str(rec.get("name_en") or "").lower()
                            if q in k_l or q in r_cn or q in r_en:
                                cn_match = (k_str, rec)
                                break

                if cn_match is not None:
                    cn_k, cn_rec = cn_match
                    cur_d, cur_e = _extract_cn_prices(cn_rec)
                    disp_name = str(
                        cn_rec.get("name_cn")
                        or (hit.get("name_cn") if isinstance(hit, dict) else "")
                        or cn_rec.get("name_en")
                        or cn_k
                        or rule.get("query")
                    )
                    price_source = "cn_live"
                elif hit is not None:
                    cur_d = float(hit.get("divine") or 0.0)
                    if cur_d > 0:
                        cur_e = cur_d * d2e
                    else:
                        cur_e = float(hit.get("exalted") or 0.0)
                        cur_d = (cur_e / d2e) if cur_e > 0 else 0.0
                    disp_name = str(hit.get("name_cn") or hit.get("name_en") or rule.get("query"))
                    price_source = "cn_rate_scaled"
                else:
                    continue
            else:
                if hit is None:
                    continue
                cur_d = float(hit.get("divine") or 0.0)
                cur_e = float(hit.get("exalted") or (cur_d * d2e))
                if cur_d <= 0 and cur_e > 0:
                    cur_d = cur_e / d2e
                disp_name = str(hit.get("name_cn") or hit.get("name_en") or rule.get("query"))
                price_source = "global_market"

            cur_val = cur_d if unit == "D" else cur_e
            if cur_val <= 0:
                continue
            matched = (cur_val <= target) if op == "lte" else (cur_val >= target)
            if matched:
                self._alert_cooldowns[cd_key] = now
                act = "已跌破目标抄底价" if op == "lte" else "已涨破目标出货价"
                realm_tag = "[国服]" if active_realm == "cn" else ""
                triggered.append({
                    "id": rid,
                    "realm": active_realm,
                    "price_source": price_source,
                    "name_cn": disp_name,
                    "current_val": round(cur_val, 2),
                    "target": target,
                    "unit": unit,
                    "op": op,
                    "message": f"🔔 盯盘触发{realm_tag}：「{disp_name}」现价 {cur_val:.2f}{unit}，{act} ({target}{unit})！",
                })
        return triggered

    # ---------- 许愿池快捷反馈、截图上传与站内通知同步 ----------
    def find_similar_wishes(self, q: str, category: str = "") -> dict[str, Any]:
        """根据标题关键字检索社区 Top 相似许愿，避免重复提单并支持直接 +1 助力。"""
        query = (q or "").strip()
        if len(query) < 2:
            return {"ok": True, "items": []}
        params: dict[str, str] = {"q": query[:120]}
        cat = (category or "").strip()[:32]
        if cat:
            params["category"] = cat
        qs = urllib.parse.urlencode(params)
        code, data, err = self._request(f"/api/wishes/similar?{qs}", method="GET", timeout=8.0)
        if code == 200 and isinstance(data, dict):
            items = data.get("items")
            return {
                "ok": bool(data.get("ok", True)),
                "items": list(items) if isinstance(items, list) else [],
            }
        return {"ok": False, "items": [], "error": err or "检索相似许愿失败"}

    def upload_wish_image_base64(self, data_url: str, filename: str = "clip.png") -> dict[str, Any]:
        """将剪贴板/本地图片的 Base64 Data URL 封装为 multipart/form-data 上传至许愿池图床（≤2MB）。"""
        tok = str(self.cfg.get("auth_token") or "").strip()
        if not tok:
            return {
                "ok": False,
                "needs_login": True,
                "error": "请先登录流放实验室账号后再上传截图附件。",
            }
        raw_input = str(data_url or "").strip()
        if not raw_input:
            return {"ok": False, "error": "图片数据为空"}

        declared_mime = ""
        b64_payload = raw_input
        m = _WISH_DATA_URL_RE.match(raw_input)
        if m:
            declared_mime = m.group(1).lower().strip()
            b64_payload = m.group(2).strip()
        elif "," in raw_input and raw_input.lower().startswith("data:"):
            b64_payload = raw_input.split(",", 1)[1].strip()

        try:
            img_bytes = base64.b64decode(b64_payload, validate=False)
        except Exception:
            return {"ok": False, "error": "图片编码解析失败，请重新粘贴或选择图片。"}

        if not img_bytes:
            return {"ok": False, "error": "图片内容为空"}
        if len(img_bytes) > _MAX_WISH_IMAGE_BYTES:
            return {"ok": False, "error": "单张截图不能超过 2 MB，请裁剪或压缩后重试。"}

        # 严格校验魔数，仅允许 PNG / JPEG / WEBP
        if img_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            mime, ext = "image/png", ".png"
        elif img_bytes.startswith(b"\xff\xd8\xff"):
            mime, ext = "image/jpeg", ".jpg"
        elif len(img_bytes) >= 12 and img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
            mime, ext = "image/webp", ".webp"
        elif declared_mime in ("image/png", "image/jpeg", "image/webp"):
            mime = declared_mime
            ext = ".png" if mime == "image/png" else (".jpg" if mime == "image/jpeg" else ".webp")
        else:
            return {"ok": False, "error": "仅支持 PNG、JPEG 或 WEBP 格式截图。"}

        base_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", (filename or "clip").replace("\\", "/").split("/")[-1]).strip("._")
        if not base_name:
            base_name = "clip"
        stem = re.sub(r"\.(png|jpe?g|webp)$", "", base_name, flags=re.IGNORECASE)[:40] or "clip"
        safe_filename = f"{stem}{ext}"

        boundary = f"----PoE2LabWish{uuid.uuid4().hex}"
        body = b"".join([
            f"--{boundary}\r\n".encode("ascii"),
            f'Content-Disposition: form-data; name="file"; filename="{safe_filename}"\r\n'.encode("utf-8"),
            f"Content-Type: {mime}\r\n\r\n".encode("ascii"),
            img_bytes,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ])

        url = f"{self._base_url()}/api/wishes/upload-image"
        headers = {
            "User-Agent": f"PoE2LabOverlay/{APP_VERSION}",
            "Accept": "application/json",
            "Authorization": f"Bearer {tok}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        }
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        ctx = create_ssl_context()
        try:
            with urllib.request.urlopen(req, timeout=22.0, context=ctx) as resp:
                raw_resp = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_resp) if raw_resp.strip() else {}
                if resp.status in (200, 201) and parsed.get("ok") and parsed.get("url"):
                    return {"ok": True, "url": str(parsed["url"])}
                return {"ok": False, "error": str(parsed.get("detail") or parsed.get("error") or "上传截图失败")}
        except urllib.error.HTTPError as he:
            try:
                raw_err = he.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_err) if raw_err.strip() else {}
            except Exception:
                parsed = {}
            detail = str(parsed.get("detail") or parsed.get("error") or f"HTTP {he.code}")
            if he.code == 401:
                return {"ok": False, "needs_login": True, "error": detail or "登录状态已失效，请重新登录后上传。"}
            if he.code == 413:
                return {"ok": False, "error": "图片体积超过服务器限制（2 MB），请裁剪后重试。"}
            return {"ok": False, "error": detail}
        except Exception as exc:
            return {"ok": False, "error": f"上传截图连接失败：{str(exc)[:120]}"}

    def submit_wish(self, payload: dict[str, Any]) -> dict[str, Any]:
        """从桌面端提交许愿或问题反馈（自动附带桌面版本号，严禁泄露本机路径与 POESESSID）。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {
                "ok": False,
                "needs_login": True,
                "error": "注册/登录 15 秒即可提交并接收上线通知与 AI 加油包！",
            }
        p = payload if isinstance(payload, dict) else {}
        title = str(p.get("title") or "").strip()[:120]
        if len(title) < 4:
            return {"ok": False, "error": "标题至少需要 4 个字，请简单概括你的建议或问题。"}

        content = str(p.get("content") or "").strip()[:4000]
        if len(content) < 8:
            return {"ok": False, "error": "补充说明至少需要 8 个字，方便开发组快速定位与排期。"}
        category = str(p.get("category") or "desktop_overlay").strip().lower()[:24] or "desktop_overlay"
        if category not in ("desktop_overlay", "client_patch", "filter_pro", "ai_craft_build", "web_workshop", "bug_compat"):
            category = "desktop_overlay"
        realm_scope = str(p.get("realm_scope") or "both").strip().lower()
        if realm_scope not in ("both", "global", "cn"):
            realm_scope = "both"

        hf_ver = str(self.active_hotfix_version or HOTFIX_VERSION)
        client_version = str(p.get("client_version") or f"{APP_VERSION} (hf {hf_ver})")[:40]

        raw_meta = p.get("client_meta")
        safe_meta: dict[str, str] = {}
        if isinstance(raw_meta, dict):
            for k, v in raw_meta.items():
                ks = str(k or "").strip()
                if ks in _SAFE_WISH_META_KEYS and v not in (None, ""):
                    safe_meta[ks] = str(v).strip()[:64]

        raw_atts = p.get("attachments")
        clean_atts: list[str] = []
        if isinstance(raw_atts, list):
            for u in raw_atts:
                us = str(u or "").strip()
                if us.startswith(("/", "http://", "https://")) and len(clean_atts) < 3:
                    clean_atts.append(us[:500])

        body = {
            "title": title,
            "content": content,
            "category": category,
            "realm_scope": realm_scope,
            "source_client": "desktop",
            "client_version": client_version,
            "client_meta": safe_meta,
            "attachments": clean_atts,
        }
        code, data, err = self._request("/api/wishes", method="POST", body=body, timeout=18.0)
        if code in (200, 201) and isinstance(data, dict) and data.get("ok"):
            return data
        if code == 401:
            return {
                "ok": False,
                "needs_login": True,
                "error": err or "登录已过期，请重新登录后再提交。",
            }
        return {"ok": False, "error": err or "提交许愿失败，请稍后重试。"}

    def vote_wish(self, wish_id: int) -> dict[str, Any]:
        """为社区已有相似许愿直接 +1 助力（再次点击取消）。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {
                "ok": False,
                "needs_login": True,
                "error": "免费登录后即可为心仪提案一键助力！",
            }
        try:
            wid = int(wish_id)
        except Exception:
            return {"ok": False, "error": "无效的许愿编号"}
        if wid <= 0:
            return {"ok": False, "error": "无效的许愿编号"}
        code, data, err = self._request(f"/api/wishes/{wid}/vote", method="POST", body={}, timeout=10.0)
        if code == 200 and isinstance(data, dict) and data.get("ok"):
            return data
        if code == 401:
            return {"ok": False, "needs_login": True, "error": err or "请先登录账号后再助力。"}
        return {"ok": False, "error": err or "助力操作失败，请稍后重试。"}

    def get_notifications(self, only_unread: bool = False, limit: int = 15) -> dict[str, Any]:
        """拉取账号站内许愿进度与答谢通知。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": True, "unread_count": 0, "items": []}
        try:
            lim = max(1, min(50, int(limit or 15)))
        except Exception:
            lim = 15
        qs = urllib.parse.urlencode({
            "only_unread": "true" if only_unread else "false",
            "limit": str(lim),
        })
        code, data, err = self._request(f"/api/notifications?{qs}", method="GET", timeout=10.0)
        if code == 200 and isinstance(data, dict):
            items = data.get("items")
            return {
                "ok": bool(data.get("ok", True)),
                "unread_count": max(0, int(data.get("unread_count") or 0)),
                "items": list(items) if isinstance(items, list) else [],
            }
        return {"ok": False, "unread_count": 0, "items": [], "error": err or "获取站内通知失败"}

    def mark_notifications_read(self, ids: list[int] | None = None, mark_all: bool = False) -> dict[str, Any]:
        """将指定通知或全部通知标记为已读。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "请先登录账号"}
        if mark_all:
            body: dict[str, Any] = {"all": True}
        else:
            clean_ids: list[int] = []
            for x in (ids or []):
                try:
                    n = int(x)
                    if n > 0:
                        clean_ids.append(n)
                except Exception:
                    continue
            if not clean_ids:
                return {"ok": True, "unread_count": 0}
            body = {"ids": clean_ids}
        code, data, err = self._request("/api/notifications/read", method="POST", body=body, timeout=10.0)
        if code == 200 and isinstance(data, dict):
            return {
                "ok": bool(data.get("ok", True)),
                "unread_count": max(0, int(data.get("unread_count") or 0)),
            }
        return {"ok": False, "error": err or "标记已读失败"}

    def ack_notification_popup(self, notif_id: int) -> dict[str, Any]:
        """确认并关闭已读的许愿采纳/上线庆贺横幅，避免重复弹出。"""
        if not str(self.cfg.get("auth_token") or "").strip():
            return {"ok": False, "needs_login": True, "error": "请先登录账号"}
        try:
            nid = int(notif_id)
        except Exception:
            return {"ok": False, "error": "无效的通知编号"}
        if nid <= 0:
            return {"ok": False, "error": "无效的通知编号"}
        code, data, err = self._request(f"/api/notifications/{nid}/ack-popup", method="POST", body={}, timeout=10.0)
        if code == 200:
            return data if isinstance(data, dict) and "ok" in data else {"ok": True}
        return {"ok": False, "error": err or "确认庆贺通知失败"}
