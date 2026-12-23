"""流放实验室桌面悬浮助手 · 本机持久化配置存储 (v1.5.0)。

严格保护用户隐私：所有配置与可选 POESESSID 仅保存在本机
%APPDATA%\\PoE2LabOverlay\\config.json，绝不上传任何第三方服务器。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

APP_VERSION = "2.10.3"
HOTFIX_VERSION = "2.10.6.0"
PATCH_ENGINE_VERSION = "2.10.6.0"
PATCH_ENGINE_SUMMARY = (
    "① 底层补丁引擎全面进化：体检改用纯 64 位哈希直查（100% 免疫第三方魔改索引坏块崩溃）、新增目标目录精准防误判进程守卫、写入前索引防竞态锁与「逻辑卸载物价层（保留后装第三方补丁）」；"
    "② 动态 5 档真彩色物价（支持 5 档自定义 HEX 调色盘、顶价红金渐变、暗金紧凑 `[价|名]` 格式、隐藏混沌石 `=1C` 及不伤第三方 `[L1]`/`◆` 精准剥离）；"
    "③ 8 大先驱碑牌独立 `.it` 模板 + 私有 `.csd` 隔离：共享词缀按 8 种底材独立显实盘价且不改公共词缀表、不碰英文原名，叠加 20 岛航海 S/A/B/C 评级与自动简繁英识别！"
)
APP_NAME = "PoE2LabOverlay"


def get_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = get_data_dir() / "config.json"
MARKET_CACHE_PATH = get_data_dir() / "market_cache.json"

DEFAULT_HUD_FIELDS: dict[str, bool] = {
    "zone": True,
    "timer": True,
    "runs": True,
    "avg": True,
    "mph": True,
    "cost": True,
    "profit": True,
    "div_hr": True,
    "deaths": True,
    "whisper": True,
}

DEFAULT_CONFIG: dict[str, Any] = {
    "realm": "global",  # global | cn
    "server_url": "https://poe2lab.cc",
    "global_league": "Conquerors of Wraeclast",
    "cn_league": "瓦尔克拉斯征服者",
    "cn_poesessid": "",
    "global_poesessid": "",
    "account_name_global": "",
    "account_name_cn": "",
    "cn_de_rate": 0,  # 0 = 自动参考国际服实时 D:E 汇率（手动填写 >10 时覆盖）
    "cn_mult": 1.0,
    "trade_net_mode": "auto",        # auto | cloud | direct | proxy | bypass_proxy
    "trade_proxy_url": "",           # 手动 HTTP 代理地址，如 http://127.0.0.1:7890
    "trade_prefer_ipv4": True,       # IPv4 优先建连，防加速器只接管 IPv4 导致 IPv6 黑洞超时
    "trade_cloud_fallback": True,    # 国际服本机直连超时时自动切换 poe2lab.cc 云端应急中转
    "client_txt_path": "",
    "client_txt_path_global": "",
    "client_txt_path_cn": "",
    "poe2_game_dir": "",
    "poe2_game_dir_global": "",
    "poe2_game_dir_cn": "",
    "hotkeys_enabled": True,
    "hotkeys_game_only": True,
    "auto_elevate_admin": False,
    "hotkeys": {
        "price_check": "Ctrl+D",
        "market_search": "Alt+S",
        "compare_gear": "Alt+E",
        "map_hud": "Alt+M",
        "campaign": "Alt+C",
        "hideout": "F5",
        "reload_filter": "F6",
        "toggle_show": "F9",
        "snip_appraise": "Alt+X",
        "ground_scan": "Alt+G",
        "stash_scan": "Alt+V",
        "hud_lock": "Alt+L",
        "bag_overlay": "Alt+B",
        "bag_list_next": "F2",
    },
    "bag_grid_rect": [],
    "stash_grid_rect": [],
    "bag_grid_mode": "bag",  # bag (12x5) | stash12 (12x12) | stash24 (24x24)
    "bag_character_name": "",
    "bag_auto_hide_outside_game": True,
    "always_on_top": True,
    "opacity": 0.96,
    "popup_mode": True,
    "popup_opacity": 0.91,
    "popup_auto_hide": True,
    "compact_mode": False,
    "auto_multi_tier": True,
    "filter_price_voice": True,
    "auto_refresh_filter": False,
    "hud_visible": False,
    "hud_locked": False,
    "hud_opacity": 0.84,
    "hud_layout": "horizontal",  # horizontal | vertical
    "hud_pos": [24, 96],
    "hud_fields": dict(DEFAULT_HUD_FIELDS),
    "active_strategy_id": "breach_juiced",
    "pob_code": "",
    "pob_class": "锐眼",
    "pob_skill": "闪电箭",
    "pob_level": 90,
    "cn_sync_token": "",
    "auth_token": "",
    "auth_username": "",
    "auto_check_update": True,
    "campaign_active_char": "1.0 主号",
    "campaign_chars": {"1.0 主号": {}},
    "price_alerts": [
        {"id": "alert_div_buy", "query": "神圣石", "op": "lte", "target": 150, "unit": "E", "enabled": False},
        {"id": "alert_omen_sell", "query": "消减预兆", "op": "gte", "target": 2.5, "unit": "D", "enabled": False},
    ],
    "hotkeys_migrated_altx": True,
    "cloud_last_sync": "",
    "cloud_filter_preset": {},
    "price_patch_options": {
        "include_global_zh": False,
        "global_zh_mode": "zh_cn_full",      # "zh_cn_full" | "zh_tw_official"
        "global_zh_slot": "ja_jp",           # "ja_jp" (推荐·100%兼容英文过滤与全显价) | "native_zhtw" (原生繁中入口·内置市集英文)
        "global_zh_font": "cn_serif",        # "cn_serif" | "noto_sc" | "vanilla_tc"
        "global_zh_subtitles": True,         # Act 1-5 + intro cutscene SRT + enable_subtitles=true
        "preserve_base_names": False,        # True = 不改 BaseItemTypes 原名，100% 兼容第三方严格 == 过滤
        "include_icon_overhaul": True,
        "include_uncut_gems": True,
        "icon_show_price": True,
        "icon_style": "banana_art",
        "include_currency": True,
        "include_uniques": True,
        "include_waystones": True,
        "include_map_hazards": True,
        "include_tablets": True,
        "include_tablet_base_prices": True,
        "include_tablet_affix_prices": True,
        "tablet_isolated_mode": True,
        "colorize_price_names": True,
        "colorize_tablet_affixes": True,
        "price_palette": {
            "low": "auto",
            "chaos": "auto",
            "high_chaos": "auto",
            "divine": "auto",
            "top_divine": "auto",
        },
        "unique_label_mode": "follow_style",
        "hide_chaos_self": False,
        "include_affix_tiers": True,
        "include_expedition_trials": True,
        "include_ocean_rumours": True,
        "include_expedition_runes": True,
        "expedition_rune_style": "banana_art",
        "feature_modules": {
            "mod_affix_valuation": True,
            "mod_ritual_expedition_scan": True,
            "mod_well_of_souls": True,
            "mod_campaign_hud": True,
            "mod_trade_companion": True,
        },
        "include_minimap_boost": True,
        "include_item_purposes": True,
        "include_craft_bases": True,
        "include_arabic_numerals": True,
        "auto_sync_enabled": True,
        "auto_sync_interval_hours": 6,
        "csd_mode": "color_and_tag",
        "min_exalted": 1.0,
        "style": "prefix",                   # "prefix" | "equals_suffix" | "suffix"
        "target_lang": "auto",
        "price_currency_cfg": {
            "preset": "dce",
            "enable_d": True,
            "enable_c": True,
            "enable_e": True,
            "d_min_d": 1.0,
            "c_min_c": 3.0,
            "label_style": "en",
            "label_d": "D",
            "label_c": "C",
            "label_e": "E",
            "divine_show_in": "auto",
        },
        "custom_prices": {
            "cn": {
                "enabled": True,
                "de_rate": 0,
                "dc_rate": 0,
                "global_mult": 1.0,
                "category_mults": {},
                "items": {},
                "updated_at": 0,
            },
            "global": {
                "enabled": False,
                "de_rate": 0,
                "dc_rate": 0,
                "global_mult": 1.0,
                "category_mults": {},
                "items": {},
                "updated_at": 0,
            },
        },
        "custom_rules": {
            "enabled": True,
            "build_preset": "default",
            "map_overrides": {},
            "gear_highlights": [],
            "expedition_overrides": {},
            "custom_keywords": [],
        },
    },
    "price_patch_last_meta": {},
    "price_patch_options_updated_at": 0.0,
    "price_patch_applied_options": {},
    "window_width": 0,
    "window_height": 0,
    "market_bookmarks": [],
    "market_history": [],
    "market_blacklist": [],
    "market_bilingual": False,
    "market_opacity": 0.96,
    "market_width": 1160,
    "market_height": 760,
    "filter_studio_state": {},
}


class ConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._data: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged = dict(DEFAULT_CONFIG)
                    merged.update(raw)
                    # 合并新增热键与 HUD 字段默认值，老配置无损升级
                    hk = dict(DEFAULT_CONFIG["hotkeys"])
                    if isinstance(raw.get("hotkeys"), dict):
                        hk.update(raw["hotkeys"])
                    # 一次性迁移旧默认 cn_de_rate=180 -> 0（自动跟随国际服实时汇率）
                    if not raw.get("cn_de_rate_migrated_auto") and float(merged.get("cn_de_rate") or 0) == 180.0:
                        merged["cn_de_rate"] = 0
                    merged["cn_de_rate_migrated_auto"] = True
                    # 一次性迁移旧默认 Alt+A（易与微信截图冲突）-> Alt+X
                    if not raw.get("hotkeys_migrated_altx") and str(hk.get("snip_appraise") or "").upper() == "ALT+A":
                        hk["snip_appraise"] = "Alt+X"
                    merged["hotkeys_migrated_altx"] = True
                    merged["hotkeys"] = hk
                    hf = dict(DEFAULT_HUD_FIELDS)
                    if isinstance(raw.get("hud_fields"), dict):
                        hf.update(raw["hud_fields"])
                    merged["hud_fields"] = hf
                    ppo = dict(DEFAULT_CONFIG["price_patch_options"])
                    if isinstance(raw.get("price_patch_options"), dict):
                        ppo.update(raw["price_patch_options"])
                    cr = dict(DEFAULT_CONFIG["price_patch_options"]["custom_rules"])
                    if isinstance(ppo.get("custom_rules"), dict):
                        cr.update(ppo["custom_rules"])
                    ppo["custom_rules"] = cr
                    pcc = dict(DEFAULT_CONFIG["price_patch_options"]["price_currency_cfg"])
                    if isinstance(ppo.get("price_currency_cfg"), dict):
                        pcc.update(ppo["price_currency_cfg"])
                    ppo["price_currency_cfg"] = pcc
                    ppal = dict(DEFAULT_CONFIG["price_patch_options"]["price_palette"])
                    if isinstance(ppo.get("price_palette"), dict):
                        ppal.update(ppo["price_palette"])
                    ppo["price_palette"] = ppal
                    merged["price_patch_options"] = ppo
                    if not isinstance(merged.get("campaign_chars"), dict) or not merged["campaign_chars"]:
                        merged["campaign_chars"] = {"1.0 主号": {}}
                    self._data = merged
            except Exception:
                pass
        return self._data

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self._data, ensure_ascii=False, indent=2)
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

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if not isinstance(patch, dict):
                return dict(self._data)
            for k, v in patch.items():
                if k in DEFAULT_CONFIG:
                    if k == "hud_fields" and isinstance(v, dict):
                        hf = dict(DEFAULT_HUD_FIELDS)
                        hf.update(self._data.get("hud_fields") or {})
                        hf.update({fk: bool(fv) for fk, fv in v.items() if fk in DEFAULT_HUD_FIELDS})
                        self._data[k] = hf
                    else:
                        self._data[k] = v
            if self._data.get("realm") not in ("global", "cn"):
                self._data["realm"] = "global"
            self.save()
            return dict(self._data)
