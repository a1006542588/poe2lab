"""流放实验室桌面悬浮助手 · 本机持久化配置存储。

严格保护用户隐私：所有配置与可选 POESESSID 仅保存在本机
%APPDATA%\\PoE2LabOverlay\\config.json，绝不上传任何第三方服务器。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_VERSION = "1.4.0"
HOTFIX_VERSION = "1.4.0.2"
APP_NAME = "PoE2LabOverlay"


def get_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = get_data_dir() / "config.json"
MARKET_CACHE_PATH = get_data_dir() / "market_cache.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "realm": "global",  # global | cn
    "server_url": "https://poe2lab.cc",
    "global_league": "Conquerors of Wraeclast",
    "cn_league": "瓦尔克拉斯征服者",
    "cn_poesessid": "",
    "global_poesessid": "",
    "cn_de_rate": 180,
    "cn_mult": 1.0,
    "client_txt_path": "",
    "poe2_game_dir": "",
    "hotkeys_enabled": True,
    "hotkeys": {
        "price_check": "Ctrl+D",
        "compare_gear": "Alt+E",
        "map_hud": "Alt+M",
        "campaign": "Alt+C",
        "hideout": "F5",
        "reload_filter": "F6",
        "toggle_show": "F9",
    },
    "always_on_top": True,
    "opacity": 0.96,
    "popup_mode": True,
    "popup_opacity": 0.91,
    "popup_auto_hide": True,
    "compact_mode": False,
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
}


class ConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self._data: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged = dict(DEFAULT_CONFIG)
                    merged.update(raw)
                    if not isinstance(merged.get("campaign_chars"), dict) or not merged["campaign_chars"]:
                        merged["campaign_chars"] = {"1.0 主号": {}}
                    self._data = merged
            except Exception:
                pass
        return self._data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_all(self) -> dict[str, Any]:
        return dict(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            return self.get_all()
        for k, v in patch.items():
            if k in DEFAULT_CONFIG:
                self._data[k] = v
        if self._data.get("realm") not in ("global", "cn"):
            self._data["realm"] = "global"
        self.save()
        return self.get_all()
