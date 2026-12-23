"""流放实验室桌面悬浮助手 · PoE2 Lab Overlay 主入口（国际服 + 腾讯国服二合一）。

架构：
- PyWebView (原生 Edge WebView2) 无边框置顶高质感暗黑圣殿 HUD
- 纯 Win32 ctypes 全局热键与原生剪贴板捕获（零内存读取，100% 合规）
- 后台自动每 30 分钟同步国际服市价 + 本地 Client.txt 实时刷图监听
- pystray 系统托盘常驻（按 Esc 隐藏并将焦点交还给 PoE2）
"""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import inspect
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

# 关键修复（v1.5.2）：缓存当前冻结资源根目录后，立即从 Win32 PEB 与 os.environ 剥离 PyInstaller 6.x 的 _PYI_* 变量，
# 彻底杜绝管理员重启或拉起子进程时误继承旧 _MEI 临时目录导致「Failed to remove temporary directory」与「404 index.html」！
_BUNDLED_BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if getattr(sys, "frozen", False):
    for _pyi_k in list(os.environ.keys()):
        if _pyi_k.upper().startswith("_PYI_") or _pyi_k.upper() in ("TCL_LIBRARY", "TK_LIBRARY"):
            os.environ.pop(_pyi_k, None)
            try:
                ctypes.windll.kernel32.SetEnvironmentVariableW(_pyi_k, None)
            except Exception:
                pass

from config_store import APP_VERSION, DEFAULT_CONFIG, HOTFIX_VERSION, ConfigStore, get_data_dir
from updater import DesktopUpdater, bootstrap_hotfix

# 在导入可热更新的业务模块前优先挂载已校验的 ~60KB 增量热更新层
HOTFIX_INFO = bootstrap_hotfix()

from auth_client import AuthClient
from cloud_sync import CloudSyncClient
from filter_engine import (
    OfflineFilterEngine,
    delete_uploaded_sound as fe_delete_uploaded_sound,
    list_uploaded_sounds as fe_list_uploaded_sounds,
    preview_voice_wav as fe_preview_voice_wav,
    save_uploaded_sound as fe_save_uploaded_sound,
)
from hollow_grid import HollowGridOverlay
from log_watcher import ClientLogWatcher, classify_client_txt_realm, detect_client_txt_paths, is_likely_poe1_path
from market_search import MarketSearchEngine
from patch_custom_catalog import get_custom_catalog_payload, sanitize_custom_rules
from patch_manager import (
    PatchManager,
    _merge_ini_text,
    classify_poe2_install_realm,
    detect_game_dir_for_realm,
    is_poe2_running,
)
from price_patch_engine import PATCH_PRESETS, PricePatchEngine
from stash_ledger import FarmingLedger, StashValuationEngine
from tablet_engine import BagValuationManager, appraise_bag_or_stash_item, appraise_tablet_or_waystone, get_tablet_crafting_guide
from trade_client import SAMPLE_ITEMS, TradeClient
from waystone_grid import CN_UNSUPPORTED_MSG, WaystoneGridManager
from vision_ocr import (
    analyze_item_screenshot,
    capture_screen_region_png,
    grab_clipboard_image_data_url,
    scan_ground_drops,
    scan_stash_screenshot,
)
from win_bridge import (
    DEFAULT_HOTKEY_MAP,
    HK_BAG_LIST_NEXT,
    HK_BAG_OVERLAY,
    HK_CAMPAIGN,
    HK_COMPARE_GEAR,
    HK_GROUND_SCAN,
    HK_HIDEOUT,
    HK_HUD_LOCK,
    HK_MAP_HUD,
    HK_MARKET_SEARCH,
    HK_PRICE_CHECK,
    HK_RELOAD_FILTER,
    HK_SNIP_APPRAISE,
    HK_STASH_SCAN,
    HK_TOGGLE_SHOW,
    HotkeyManager,
    capture_hovered_item_text,
    check_uipi_status,
    find_poe2_window,
    focus_window,
    force_bring_overlay_front,
    get_clipboard_text,
    get_cursor_pos,
    get_foreground_window_info,
    get_monitor_full_rect,
    get_monitor_work_area,
    get_window_monitor_rect,
    get_window_rect,
    is_current_process_admin,
    is_poe2_foreground,
    is_poe2_window,
    looks_like_poe2_item,
    position_floating_window,
    relaunch_as_admin,
    send_single_chat_command,
    set_clipboard_image_data_url,
    set_clipboard_text,
    set_window_clickthrough,
    set_window_opacity,
    show_popup_near_cursor,
    strip_pyinstaller_env,
    user32,
    wait_for_pid_exit,
)

OVERLAY_WINDOW_TITLE = "流放实验室 · 桌面悬浮助手"
POPUP_WINDOW_TITLE = "流放实验室 · 悬浮查价"
HUD_WINDOW_TITLE = "流放实验室 · 刷图收益 HUD"
SNIP_WINDOW_TITLE = "流放实验室 · 框选截图识装查价"
DROP_WINDOW_TITLE = "流放实验室 · 地面掉落实时估价"
BAG_WINDOW_TITLE = "流放实验室 · 12×5 背包碑牌估价"
MARKET_WINDOW_TITLE = "流放实验室 · 游戏内中文市集"

DEFAULT_WIN_W = 1480
DEFAULT_WIN_H = 920
MIN_WIN_W = 460
MIN_WIN_H = 580
COMPACT_WIN_W = 480
COMPACT_WIN_H = 700
SPI_GETWORKAREA = 0x0030
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

# 确保 ConfigStore.update() 原生支持持久化窗口尺寸与 v2.6/v2.7 补丁选项
DEFAULT_CONFIG.setdefault("window_width", DEFAULT_WIN_W)
DEFAULT_CONFIG.setdefault("window_height", DEFAULT_WIN_H)
DEFAULT_CONFIG.setdefault("ws_last_tab_index", -1)
DEFAULT_CONFIG.setdefault("ws_min_mods", 0)
DEFAULT_CONFIG.setdefault("ws_safe_only", False)
DEFAULT_CONFIG.setdefault("ws_corrupted_only", False)
if isinstance(DEFAULT_CONFIG.get("price_patch_options"), dict):
    DEFAULT_CONFIG["price_patch_options"].setdefault("include_arabic_numerals", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("auto_sync_enabled", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("auto_sync_interval_hours", 6)
    DEFAULT_CONFIG["price_patch_options"].setdefault("include_global_zh", False)
    DEFAULT_CONFIG["price_patch_options"].setdefault("global_zh_mode", "zh_cn_full")
    DEFAULT_CONFIG["price_patch_options"].setdefault("global_zh_slot", "ja_jp")
    DEFAULT_CONFIG["price_patch_options"].setdefault("global_zh_font", "cn_serif")
    DEFAULT_CONFIG["price_patch_options"].setdefault("global_zh_subtitles", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("preserve_base_names", False)
    DEFAULT_CONFIG["price_patch_options"].setdefault("include_ocean_rumours", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("include_tablet_base_prices", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("include_tablet_affix_prices", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("tablet_isolated_mode", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("colorize_price_names", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("colorize_tablet_affixes", True)
    DEFAULT_CONFIG["price_patch_options"].setdefault("price_palette", {
        "low": "auto",
        "chaos": "auto",
        "high_chaos": "auto",
        "divine": "auto",
        "top_divine": "auto",
    })
    DEFAULT_CONFIG["price_patch_options"].setdefault("unique_label_mode", "follow_style")
    DEFAULT_CONFIG["price_patch_options"].setdefault("hide_chaos_self", False)
    DEFAULT_CONFIG["price_patch_options"].setdefault("price_currency_cfg", {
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
    })


def _apply_price_patch_option_defaults(opts: dict[str, Any]) -> dict[str, Any]:
    """确保 v2.6~v2.10 全部补丁开关与国际服汉化选项具有安全合法的默认值。"""
    opts.setdefault("include_arabic_numerals", True)
    opts.setdefault("include_ocean_rumours", True)
    opts.setdefault("auto_sync_enabled", True)
    opts.setdefault("auto_sync_interval_hours", 6)
    opts.setdefault("include_global_zh", False)
    opts.setdefault("global_zh_mode", "zh_cn_full")
    opts.setdefault("global_zh_slot", "ja_jp")
    opts.setdefault("global_zh_font", "cn_serif")
    opts.setdefault("global_zh_subtitles", True)
    opts.setdefault("preserve_base_names", False)
    opts.setdefault("include_tablet_base_prices", bool(opts.get("include_tablets", True)))
    opts.setdefault("include_tablet_affix_prices", bool(opts.get("include_tablets", True)))
    opts.setdefault("tablet_isolated_mode", True)
    opts.setdefault("colorize_price_names", True)
    opts.setdefault("colorize_tablet_affixes", True)
    opts.setdefault("unique_label_mode", "follow_style")
    opts.setdefault("hide_chaos_self", False)
    opts["include_ocean_rumours"] = bool(opts.get("include_ocean_rumours", True))
    opts["include_global_zh"] = bool(opts.get("include_global_zh", False))
    opts["preserve_base_names"] = bool(opts.get("preserve_base_names", False))
    opts["include_tablet_base_prices"] = bool(opts.get("include_tablet_base_prices", True))
    opts["include_tablet_affix_prices"] = bool(opts.get("include_tablet_affix_prices", True))
    opts["tablet_isolated_mode"] = bool(opts.get("tablet_isolated_mode", True))
    opts["colorize_price_names"] = bool(opts.get("colorize_price_names", True))
    opts["colorize_tablet_affixes"] = bool(opts.get("colorize_tablet_affixes", True))
    opts["hide_chaos_self"] = bool(opts.get("hide_chaos_self", False))
    if opts.get("unique_label_mode") not in ("follow_style", "markup"):
        opts["unique_label_mode"] = "follow_style"
    try:
        from tablet_patch_builder import sanitize_price_palette
        opts["price_palette"] = sanitize_price_palette(opts.get("price_palette"))
    except Exception:
        pass
    if opts.get("global_zh_mode") not in ("zh_cn_full", "zh_tw_official"):
        opts["global_zh_mode"] = "zh_cn_full"
    if opts.get("global_zh_slot") not in ("native_zhtw", "ja_jp"):
        opts["global_zh_slot"] = "ja_jp"
    if opts.get("global_zh_font") not in ("cn_serif", "noto_sc", "vanilla_tc"):
        opts["global_zh_font"] = "cn_serif"
    opts["global_zh_subtitles"] = bool(opts.get("global_zh_subtitles", True))
    opts["custom_rules"] = sanitize_custom_rules(opts.get("custom_rules"))
    try:
        from price_patch_engine import sanitize_price_currency_cfg
        opts["price_currency_cfg"] = sanitize_price_currency_cfg(opts.get("price_currency_cfg"))
    except Exception:
        pass
    return opts

try:
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
    user32.MoveWindow.restype = wintypes.BOOL
except Exception:
    pass


def _get_primary_work_area(hwnd: int = 0) -> tuple[int, int, int, int]:
    """返回主屏或指定窗口所在显示器的可用工作区 (left, top, width, height)，自动避开 Windows 任务栏。"""
    if hwnd and user32.IsWindow(hwnd):
        try:
            wrect = get_window_rect(hwnd)
            if wrect:
                cx = wrect[0] + wrect[2] // 2
                cy = wrect[1] + wrect[3] // 2
                wl, wt, wr, wb = get_monitor_work_area(cx, cy)
                if wr > wl and wb > wt:
                    return int(wl), int(wt), int(wr - wl), int(wb - wt)
        except Exception:
            pass
    try:
        rect = wintypes.RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            w = int(rect.right - rect.left)
            h = int(rect.bottom - rect.top)
            if w >= 640 and h >= 480:
                return int(rect.left), int(rect.top), w, h
    except Exception:
        pass
    return 0, 0, 1920, 1040

_STAGED_UI_DIR: Path | None = None


def _get_ui_version_tag() -> str:
    return re.sub(
        r"[^0-9A-Za-z._-]+",
        "_",
        f"v{APP_VERSION}_{HOTFIX_INFO.get('hotfix_version') or HOTFIX_VERSION}",
    )


def _purge_stale_webview_http_cache(wv_cache: Path, ver_tag: str) -> None:
    """版本或热更新变动时，在 WebView2 启动前清理旧 HTTP 磁盘缓存与 V8 Code Cache（完整保留 Local Storage）。"""
    try:
        marker = wv_cache / ".ui_cache_ver"
        prev = marker.read_text(encoding="utf-8", errors="ignore").strip() if marker.is_file() else ""
        if prev == ver_tag:
            return
        prof = wv_cache / "EBWebView" / "Default"
        for sub in ("Cache", "Code Cache"):
            p = prof / sub
            if p.exists():
                shutil.rmtree(p, ignore_errors=True)
        marker.write_text(ver_tag, encoding="utf-8")
    except Exception:
        pass


def _make_nocache_bottle_server(ver_tag: str):
    """修复 pywebview 上游 BottleServer 磁盘缓存 Bug（v2.7.6）：
    1. 上游 bottle.static_file() 会返回新 HTTPResponse 导致预设 Cache-Control 被丢弃，引发 WebView2 跨版本永久缓存旧 index.html/app.js/app.css（老弹窗卡死、新按钮不显示）；
    2. 为每个版本/热更新挂载独立路径前缀 `/{ver_tag}/`，即使旧缓存被占用也 100% 免疫跨版本串版，同时保留同源 Local Storage；
    3. 默认端口 42001 被占用时自动回退随机空闲端口，避免端口冲突。
    """
    import socket
    import bottle
    from webview.http import BottleServer, ThreadedAdapter, _get_random_port
    from webview.util import abspath, is_local_url

    prefix = re.sub(r"[^0-9A-Za-z._-]+", "_", ver_tag or "cur").strip("/") or "cur"

    def _is_port_free(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return True
            except OSError:
                return False

    class PoE2NoCacheBottleServer(BottleServer):
        @classmethod
        def start_server(
            cls, urls: list[str], http_port: int | None, keyfile=None, certfile=None
        ):
            from webview import _state

            server = cls()
            local_urls = [u.split("#")[0] for u in urls if is_local_url(u)]
            common_path = os.path.commonpath(local_urls) if local_urls else None
            if common_path is not None and not os.path.isdir(abspath(common_path)):
                common_path = os.path.dirname(common_path)
            server.root_path = abspath(common_path) if common_path is not None else None
            app = bottle.Bottle()

            @app.post(f"/js_api/{server.uid}")
            def js_api():
                bottle.response.headers["Access-Control-Allow-Origin"] = "*"
                bottle.response.headers["Access-Control-Allow-Methods"] = "PUT, GET, POST, DELETE, OPTIONS"
                bottle.response.headers["Access-Control-Allow-Headers"] = (
                    "Origin, Accept, Content-Type, X-Requested-With, X-CSRF-Token"
                )
                body = json.loads(bottle.request.body.read().decode("utf-8"))
                if body["uid"] in server.js_callback:
                    return json.dumps(server.js_callback[body["uid"]](body))
                return ""

            def _serve_nocache(file_rel: str):
                if not server.root_path:
                    return ""
                resp = bottle.static_file(file_rel, root=server.root_path)
                resp.set_header("Cache-Control", "no-cache, no-store, must-revalidate, max-age=0")
                resp.set_header("Pragma", "no-cache")
                resp.set_header("Expires", "0")
                for hdr in ("ETag", "Last-Modified"):
                    try:
                        del resp.headers[hdr]
                    except Exception:
                        pass
                return resp

            @app.route(f"/{prefix}/<file:path>")
            def asset_prefixed(file):
                return _serve_nocache(file)

            @app.route("/<file:path>")
            def asset_root(file):
                return _serve_nocache(file)

            if http_port and _is_port_free(http_port):
                server.port = http_port
            else:
                server.port = _get_random_port()

            server.thread = threading.Thread(
                target=lambda: bottle.run(
                    app=app,
                    server=ThreadedAdapter,
                    host="127.0.0.1",
                    port=server.port,
                    quiet=not _state["debug"],
                ),
                daemon=True,
            )
            server.thread.start()
            server.running = True
            base_origin = f"http://127.0.0.1:{server.port}"
            server.address = f"{base_origin}/{prefix}/"
            cls.common_path = common_path
            server.js_api_endpoint = f"{base_origin}/js_api/{server.uid}"
            return server.address, common_path, server

    return PoE2NoCacheBottleServer


def prepare_ui_root() -> Path:
    """将全套前端界面文件稳定同步到 %APPDATA%\\PoE2LabOverlay\\runtime_ui\\（先落底座，再覆热更新）。

    彻底根治两大顽疾：
    1. 绝不直接从 Temp\\_MEI* 向 PyWebView BottleServer 提供静态文件，即使 Temp 清理或旧进程退出也永不 404！
    2. 所有 5 个窗口 HTML 强制位于同一父目录，杜绝部分热更新导致 os.path.commonpath() 错位引发 404！
    """
    global _STAGED_UI_DIR
    if _STAGED_UI_DIR is not None and (_STAGED_UI_DIR / "index.html").is_file():
        return _STAGED_UI_DIR

    ver_tag = _get_ui_version_tag()
    dst_dir = get_data_dir() / "runtime_ui" / ver_tag
    dst_dir.mkdir(parents=True, exist_ok=True)

    def _copy_atomic(src_f: Path, dst_f: Path) -> None:
        try:
            if dst_f.is_file() and dst_f.stat().st_size == src_f.stat().st_size and abs(dst_f.stat().st_mtime - src_f.stat().st_mtime) < 1.0:
                return
            tmp_f = dst_f.with_suffix(dst_f.suffix + f".{os.getpid()}.tmp")
            shutil.copy2(src_f, tmp_f)
            os.replace(tmp_f, dst_f)
        except Exception:
            try:
                dst_f.write_bytes(src_f.read_bytes())
            except Exception:
                pass

    # 1) 同步底座内嵌 ui/*
    base_ui = _BUNDLED_BASE / "ui"
    if base_ui.is_dir():
        for src in base_ui.iterdir():
            if src.is_file():
                _copy_atomic(src, dst_dir / src.name)

    # 2) 若启用了经 SHA-256 校验的热更新 ui/*，覆写到同一目录
    ui_override = HOTFIX_INFO.get("ui_dir")
    if ui_override and Path(ui_override).is_dir():
        for src in Path(ui_override).iterdir():
            if src.is_file():
                _copy_atomic(src, dst_dir / src.name)

    if (dst_dir / "index.html").is_file():
        _STAGED_UI_DIR = dst_dir
        # 顺手清理过老版本的 runtime_ui 目录（保留最近 2 个）
        try:
            parent_rt = dst_dir.parent
            old_dirs = sorted(
                [d for d in parent_rt.iterdir() if d.is_dir() and d != dst_dir],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for od in old_dirs[1:]:
                shutil.rmtree(od, ignore_errors=True)
        except Exception:
            pass
        return dst_dir

    # 极端只读兜底：回退原始目录
    return Path(ui_override) if (ui_override and (Path(ui_override) / "index.html").is_file()) else base_ui


def resource_path(rel: str) -> Path:
    norm = rel.replace("\\", "/")
    if norm.startswith("ui/"):
        staged = prepare_ui_root() / norm[3:]
        if staged.is_file():
            return staged
        ui_override = HOTFIX_INFO.get("ui_dir")
        if ui_override:
            cand = Path(ui_override) / norm[3:]
            if cand.is_file():
                return cand
    return _BUNDLED_BASE / rel


class OverlayBridgeAPI:
    """暴露给 WebView2 前端 JS (`window.pywebview.api.*`) 的桥接对象。

    注意：所有内部引用必须以下划线 `_` 开头，避免 PyWebView 递归反射 WinForms/COM 对象导致主线程卡死。
    """

    def __init__(self, app: "PoE2LabOverlayApp"):
        self._app = app

    def get_boot_state(self) -> dict[str, Any]:
        cfg_all = self._app.cfg.get_all()
        ppo = dict(cfg_all.get("price_patch_options") or {})
        cfg_all["price_patch_options"] = _apply_price_patch_option_defaults(ppo)
        return {
            "version": APP_VERSION,
            "hotfix_version": str(HOTFIX_INFO.get("hotfix_version") or HOTFIX_VERSION),
            "hotfix_active": bool(HOTFIX_INFO.get("active")),
            "config": cfg_all,
            "market": self._app.trade.get_market_summary(),
            "maps": self._app.watcher.get_snapshot(),
            "farming": self._app.get_farming_summary(),
            "stash": self._app.stash.get_overview(),
            "patches": self._app.patches.get_overview(),
            "account": self._app.auth.get_cached_state(),
            "vision_quota": self._app.cloud._vision_quota,
            "update": self._app.updater.get_status(),
            "hotkeys": self._app.get_hotkey_diagnostics(),
            "price_patch_catalog": get_custom_catalog_payload(),
            "price_patch_auto_sync": self._app.get_auto_sync_state(),
            "window_state": {"maximized": bool(self._app._is_maximized)},
            "samples": list(SAMPLE_ITEMS.keys()),
        }

    def get_hotkey_diagnostics(self) -> dict[str, Any]:
        return self._app.get_hotkey_diagnostics()

    def reanchor_hotkeys(self) -> dict[str, Any]:
        return {"ok": True, "hotkeys": self._app.reanchor_hotkeys()}

    def update_hotkeys(self, hotkey_map: dict[str, str]) -> dict[str, Any]:
        merged = dict(DEFAULT_HOTKEY_MAP)
        if isinstance(hotkey_map, dict):
            for k, v in hotkey_map.items():
                if k in DEFAULT_HOTKEY_MAP:
                    merged[k] = str(v or "").strip()
        self._app.cfg.update({"hotkeys": merged})
        if self._app.hotkeys:
            self._app.hotkeys.rebind(merged)
        return {"ok": True, "hotkeys": self._app.get_hotkey_diagnostics()}

    def reset_hotkeys(self) -> dict[str, Any]:
        return self.update_hotkeys(dict(DEFAULT_HOTKEY_MAP))

    def relaunch_as_admin(self) -> dict[str, Any]:
        hwnd = self._app._get_overlay_hwnd()
        ok, msg = relaunch_as_admin(parent_hwnd=hwnd)
        if ok:
            # 立即释放全局热键、日志监听与托盘，避免新提权进程启动时触发 Win32 1409 冲突；
            # 绝不在后台线程直接调用 WinForms destroy()（防跨线程崩溃），短暂返回 JS 响应后平滑退出！
            try:
                if self._app.hotkeys:
                    self._app.hotkeys.stop()
                self._app.watcher.stop()
                if self._app.tray:
                    self._app.tray.stop()
            except Exception:
                pass
            def _clean_exit() -> None:
                os._exit(0)
            threading.Timer(0.28, _clean_exit).start()
        return {"ok": ok, "message": msg}

    # ---------- v1.3.0 流放实验室网页账号登录 & 低流量双层自动更新 ----------
    def get_account_state(self) -> dict[str, Any]:
        return self._app.auth.get_cached_state()

    def account_login(self, username: str, password: str) -> dict[str, Any]:
        res = self._app.auth.login(username, password)
        if res.get("ok"):
            def _post_login_sync():
                try:
                    pulled = self._app.cloud.pull_vault(force_patch_override=False)
                    vq = self._app.cloud.get_vision_quota()
                    if pulled.get("ok"):
                        # 若云端尚无补丁配置但本机已有用户改动，登录瞬间自动把本机方案上传备份
                        if not pulled.get("patch_options_restored") and float(self._app.cfg.get("price_patch_options_updated_at") or 0.0) > 0:
                            self._app.schedule_cloud_vault_auto_push("post_login_seed", delay=0.5)
                        self._app._push_js("onCloudVaultSynced", {
                            "config": self._app.cfg.get_all(),
                            "stash": self._app.stash.get_overview(),
                            "farming": self._app.get_farming_summary(),
                            "auto_sync": self._app.get_auto_sync_state(),
                            "vision_quota": vq,
                            "synced_at": pulled.get("synced_at") or "",
                            "message": pulled.get("message") or "云端数据已同步！",
                        })
                except Exception:
                    pass
            threading.Thread(target=_post_login_sync, daemon=True).start()
        return res

    def account_logout(self) -> dict[str, Any]:
        return self._app.auth.logout()

    def account_refresh(self) -> dict[str, Any]:
        me = self._app.auth.refresh_me()
        try:
            me["vision_quota"] = self._app.cloud.get_vision_quota()
        except Exception:
            pass
        return me

    # ---------- v1.5.1 云端同步 / 浮窗 AI 问做装 / 全服搬砖榜 / 盯盘提醒 / 在线战报短链 ----------
    def cloud_sync_pull(self) -> dict[str, Any]:
        res = self._app.cloud.pull_vault(force_patch_override=True)
        if res.get("ok"):
            res["config"] = self._app.cfg.get_all()
            res["stash"] = self._app.stash.get_overview()
            res["farming"] = self._app.get_farming_summary()
            res["auto_sync"] = self._app.get_auto_sync_state()
            self._app._push_js("onCloudVaultSynced", res)
        return res

    def cloud_sync_push(self) -> dict[str, Any]:
        return self._app.cloud.push_vault()

    def cloud_sync_filter(self) -> dict[str, Any]:
        res = self._app.cloud.sync_cloud_filter_to_game(self._app.patches)
        if res.get("ok"):
            res["patches"] = self._app.patches.get_overview()
        return res

    def get_vision_quota(self) -> dict[str, Any]:
        return {"ok": True, "vision_quota": self._app.cloud.get_vision_quota()}

    def ask_quick_craft(self, raw_item_text: str, market_summary: str = "", goal_hint: str = "") -> dict[str, Any]:
        res = self._app.cloud.ask_quick_craft(raw_item_text, market_summary=market_summary, goal_hint=goal_hint)
        if res.get("ok") and isinstance(res.get("billing"), dict) and res["billing"].get("quota"):
            acc = self._app.auth.get_cached_state()
            acc["quota"] = res["billing"]["quota"]
            self._app._push_js("onAccountUpdated", acc)
        return res

    def get_strategy_board(self, realm: str = "") -> dict[str, Any]:
        return self._app.cloud.fetch_strategy_board(realm=realm)

    def submit_strategy_report(self) -> dict[str, Any]:
        return self._app.cloud.submit_strategy_report(
            self._app.watcher.get_snapshot(),
            self._app.get_farming_summary(),
        )

    def create_share_card(self, title: str, kind: str, summary_md: str, tags: list[str] | None = None) -> dict[str, Any]:
        res = self._app.cloud.create_share_card(title, kind, summary_md, tags=tags)
        if res.get("ok") and res.get("url"):
            set_clipboard_text(str(res["url"]))
        return res

    def copy_image_to_clipboard(self, data_url: str) -> dict[str, Any]:
        ok = set_clipboard_image_data_url(data_url)
        return {
            "ok": ok,
            "message": "高清战报图已复制到剪贴板！切到 QQ 群/微信按 Ctrl+V 即可直接发送！" if ok else "复制图片到剪贴板失败",
        }

    def save_price_alerts(self, alerts: list[dict[str, Any]]) -> dict[str, Any]:
        clean = [a for a in (alerts or []) if isinstance(a, dict) and str(a.get("query") or "").strip()][:15]
        self._app.cfg.update({"price_alerts": clean})
        cur_realm = self._app.cfg.get("realm") or "global"
        triggered = self._app.cloud.evaluate_price_alerts(self._app.trade.market_snap, realm=cur_realm)
        if self._app.cfg.get("auth_token"):
            threading.Thread(target=self._app.cloud.push_vault, daemon=True).start()
        return {"ok": True, "price_alerts": clean, "triggered": triggered}

    def open_account_register(self) -> dict[str, Any]:
        base = (self._app.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        webbrowser.open(f"{base}/?register=1")
        return {"ok": True}

    # ---------- v2.7.x 许愿池快捷反馈、相似检索、截图上传与上线庆贺通知 ----------
    def get_wish_env_context(self, active_tab: str = "") -> dict[str, Any]:
        """返回脱敏的运行环境摘要（仅含版本号、区服与客户端封装类型，绝不暴露本机路径或 POESESSID）。"""
        realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        client_kind = "unknown"
        gdir = str(self._app.cfg.get("poe2_game_dir") or "").strip()
        if gdir:
            try:
                gp = Path(gdir)
                if (gp / "Bundles2" / "_.index.bin").is_file() or (gp / "Bundles2").is_dir():
                    client_kind = "bundles2"
                elif (gp / "Content.ggpk").is_file():
                    client_kind = "ggpk"
            except Exception:
                client_kind = "unknown"

        tab = str(active_tab or "").strip().lower()
        if tab == "patches":
            default_category = "client_patch"
        elif tab == "manual":
            default_category = "bug_compat"
        else:
            default_category = "desktop_overlay"

        return {
            "app_version": str(APP_VERSION),
            "hotfix_version": str(HOTFIX_INFO.get("hotfix_version") or HOTFIX_VERSION),
            "realm": realm,
            "client_kind": client_kind,
            "default_category": default_category,
        }

    def find_similar_wishes(self, q: str, category: str = "") -> dict[str, Any]:
        return self._app.cloud.find_similar_wishes(q, category=category)

    def upload_wish_image(self, data_url: str, filename: str = "clip.png") -> dict[str, Any]:
        return self._app.cloud.upload_wish_image_base64(data_url, filename=filename)

    def submit_wish(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._app.cloud.submit_wish(payload)

    def vote_wish(self, wish_id: int) -> dict[str, Any]:
        return self._app.cloud.vote_wish(wish_id)

    def get_notifications(self, only_unread: bool = False, limit: int = 15) -> dict[str, Any]:
        res = self._app.cloud.get_notifications(only_unread=bool(only_unread), limit=int(limit or 15))
        if res.get("ok"):
            self._app.auth.update_cached_notifications(unread_count=res.get("unread_count"))
        return res

    def mark_notifications_read(self, ids: list[int] | None = None, mark_all: bool = False) -> dict[str, Any]:
        res = self._app.cloud.mark_notifications_read(ids=ids, mark_all=bool(mark_all))
        if res.get("ok"):
            acc = self._app.auth.update_cached_notifications(unread_count=res.get("unread_count", 0))
            self._app._push_js("onAccountUpdated", acc)
        return res

    def ack_notification_popup(self, notif_id: int) -> dict[str, Any]:
        res = self._app.cloud.ack_notification_popup(notif_id)
        if res.get("ok"):
            acc = self._app.auth.update_cached_notifications(clear_celebration_id=int(notif_id))
            self._app._push_js("onAccountUpdated", acc)
        return res

    def check_update(self, force: bool = True) -> dict[str, Any]:
        res = self._app.updater.check_update(force=bool(force))
        self._app._push_js("onUpdateStatus", res)
        return res

    def apply_update(self) -> dict[str, Any]:
        def _progress(pct: int, msg: str) -> None:
            self._app._push_js("onUpdateProgress", {"pct": pct, "text": msg})

        return self._app.updater.apply_update(
            on_progress=_progress,
            on_schedule_quit=self._app.shutdown_non_ui_for_update,
        )

    def update_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        raw_patch = dict(patch or {})
        old_realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        target_realm = old_realm
        realm_changed = False
        if "realm" in raw_patch:
            target_realm = "cn" if str(raw_patch.get("realm") or "").strip().lower() == "cn" else "global"
            if target_realm != old_realm:
                realm_changed = True
                raw_patch.pop("realm", None)

        explicit_gdir_on_switch = raw_patch.pop("poe2_game_dir", None) if (realm_changed and "poe2_game_dir" in raw_patch) else None
        explicit_log_on_switch = raw_patch.pop("client_txt_path", None) if (realm_changed and "client_txt_path" in raw_patch) else None

        if not realm_changed:
            if "poe2_game_dir" in raw_patch:
                raw_patch.setdefault(f"poe2_game_dir_{old_realm}", str(raw_patch.get("poe2_game_dir") or "").strip())
            if "client_txt_path" in raw_patch:
                raw_patch.setdefault(f"client_txt_path_{old_realm}", str(raw_patch.get("client_txt_path") or "").strip())

        updated = self._app.cfg.update(raw_patch) if raw_patch else self._app.cfg.get_all()
        if any(k in raw_patch for k in ("trade_net_mode", "trade_proxy_url", "trade_prefer_ipv4", "trade_cloud_fallback", "server_url")):
            try:
                from trade_client import sync_trade_net_config_from_store
                sync_trade_net_config_from_store(self._app.cfg)
            except Exception:
                pass
        if "hotkeys_enabled" in raw_patch and self._app.hotkeys:
            self._app.hotkeys.set_enabled(bool(updated.get("hotkeys_enabled", True)))
        if "hotkeys_game_only" in raw_patch and self._app.hotkeys:
            self._app.hotkeys.set_game_only(bool(updated.get("hotkeys_game_only", True)))
        if any(k in raw_patch for k in ("hotkeys_enabled", "hotkeys_game_only", "auto_elevate_admin")):
            self._app._push_js("onHotkeyDiagnostics", self._app.get_hotkey_diagnostics())
        if "always_on_top" in raw_patch and self._app.window:
            try:
                self._app.window.on_top = bool(updated.get("always_on_top", True))
            except Exception:
                pass
        if "popup_opacity" in raw_patch:
            phwnd = self._app._get_popup_hwnd()
            if phwnd:
                set_window_opacity(phwnd, float(updated.get("popup_opacity") or 0.91), tool_window=True)
        if any(k in raw_patch for k in ("hud_opacity", "hud_layout", "hud_fields", "hud_locked")):
            self._app.apply_hud_appearance()
            self._app.push_hud_update()

        if realm_changed:
            switch_res = self._app.switch_realm(target_realm)
            post_patch: dict[str, Any] = {}
            if explicit_gdir_on_switch is not None:
                eg = str(explicit_gdir_on_switch or "").strip()
                post_patch["poe2_game_dir"] = eg
                post_patch[f"poe2_game_dir_{target_realm}"] = eg
            if explicit_log_on_switch is not None:
                el = str(explicit_log_on_switch or "").strip()
                post_patch["client_txt_path"] = el
                post_patch[f"client_txt_path_{target_realm}"] = el
            if post_patch:
                switch_res["config"] = self._app.cfg.update(post_patch)
                if "client_txt_path" in post_patch:
                    switch_res["maps"] = self._app.watcher.set_path(post_patch["client_txt_path"], prefer_realm=target_realm)
                    self._app._push_js("onMapSnapshot", switch_res["maps"])
                if "poe2_game_dir" in post_patch:
                    switch_res["patches"] = self._app.patches.get_overview()
                    self._app._push_js("onPatchesUpdated", switch_res["patches"])
            return switch_res

        if "client_txt_path" in raw_patch:
            self._app.watcher.set_path(str(updated.get("client_txt_path") or ""), prefer_realm=old_realm)
        if "poe2_game_dir" in raw_patch:
            self._app._push_js("onPatchesUpdated", self._app.patches.get_overview())
        return {"ok": True, "config": updated}

    def sync_market(self, force: bool = True) -> dict[str, Any]:
        return self._app.trade.sync_market(force=bool(force))

    def diagnose_trade_network(self) -> dict[str, Any]:
        return self._app.trade.diagnose_trade_network()

    def price_check_text(self, raw_text: str, fetch_live: bool = True) -> dict[str, Any]:
        return self._app.trade.price_check_item(raw_text, fetch_live_trade=bool(fetch_live))

    def price_check_clipboard(self) -> dict[str, Any]:
        txt = get_clipboard_text()
        if not txt.strip():
            return {"ok": False, "error": "剪贴板当前为空，请先在游戏内对装备按 Ctrl+C，或直接点下方演示样本。"}
        return self._app.trade.price_check_item(txt, fetch_live_trade=True)

    def price_check_sample(self, key: str) -> dict[str, Any]:
        raw = SAMPLE_ITEMS.get(key) or SAMPLE_ITEMS["en_bow"]
        return self._app.trade.price_check_item(raw, fetch_live_trade=False)

    def price_check_filtered_mods(
        self,
        parsed: dict[str, Any],
        selected_filters: list[dict[str, Any]],
        dps_min: Any = None,
    ) -> dict[str, Any]:
        d_val = float(dps_min) if dps_min not in (None, "") else None
        return self._app.trade.price_check_filtered_mods(parsed, selected_filters, dps_min=d_val)

    # ---------- v1.4.0 鼠标旁半透明悬浮查价迷你窗控制 ----------
    def get_popup_state(self) -> dict[str, Any]:
        st = dict(self._app._popup_state or {})
        st["auto_hide"] = bool(self._app.cfg.get("popup_auto_hide", True))
        return st

    def hide_popup(self, refocus_game: bool = True) -> dict[str, Any]:
        self._app.hide_popup(refocus_game=bool(refocus_game))
        return {"ok": True}

    def expand_popup_to_main(self, tab: str = "price") -> dict[str, Any]:
        self._app.hide_popup(refocus_game=False)
        self._app.show_window(tab or "price")
        return {"ok": True}

    def popup_query_mods(
        self,
        parsed: dict[str, Any],
        selected_filters: list[dict[str, Any]],
        dps_min: Any = None,
    ) -> dict[str, Any]:
        d_val = float(dps_min) if dps_min not in (None, "") else None
        res = self._app.trade.price_check_filtered_mods(parsed, selected_filters, dps_min=d_val)
        if isinstance(self._app._popup_state.get("result"), dict) and res.get("trade"):
            self._app._popup_state["result"]["trade"] = res["trade"]
            self._app._push_js("onPriceResult", self._app._popup_state["result"])
        return res

    def preview_cursor_popup(self, sample_key: str = "en_bow") -> dict[str, Any]:
        mx, my = get_cursor_pos()
        raw = SAMPLE_ITEMS.get(sample_key) or SAMPLE_ITEMS["en_bow"]
        threading.Thread(
            target=self._app._run_popup_price_flow,
            args=(raw, "price", mx, my, True),
            daemon=True,
        ).start()
        return {"ok": True}

    def send_trade_action(self, action: str, sender: str, realm: str = "global") -> dict[str, Any]:
        """交易密语单动作合规快捷条：仅发送单条官方斜杠命令或单条感谢密语。"""
        who = re.sub(r"[\r\n\t]+", "", str(sender or "")).strip()[:48]
        if not who:
            return {"ok": False, "message": "未识别到买家角色名"}
        act = str(action or "").strip().lower()
        if act == "invite":
            cmd = f"/invite {who}"
        elif act == "trade":
            cmd = f"/tradewith {who}"
        elif act == "kick":
            cmd = f"/kick {who}"
        elif act == "thanks":
            msg = "谢谢老板，祝出魔镜！" if realm == "cn" else "ty, gl!"
            cmd = f"@{who} {msg}"
        elif act == "wait":
            msg = "稍等一会，打完这张图马上回藏身处~" if realm == "cn" else "1 min, in map"
            cmd = f"@{who} {msg}"
        else:
            return {"ok": False, "message": f"未知交易快捷动作：{act}"}
        ok, res_msg = send_single_chat_command(cmd, target_hwnd=self._app.last_game_hwnd)
        if not ok:
            # 若游戏未在前台，兜底复制到剪贴板让玩家切回游戏直接 Ctrl+V
            set_clipboard_text(cmd)
            return {"ok": False, "copied": True, "message": f"游戏未在前台，已将「{cmd}」复制到剪贴板，切回游戏回车粘贴即可"}
        return {"ok": True, "message": res_msg}

    def save_poster_png(self, data_url: str, filename_hint: str = "item") -> dict[str, Any]:
        """保存桌面端 Canvas 生成的高清鉴宝海报 PNG 到用户桌面 PoE2Lab_Posters 目录。"""
        raw = str(data_url or "")
        if "," not in raw:
            return {"ok": False, "error": "无效的海报图片数据"}
        try:
            b64 = raw.split(",", 1)[1]
            png_bytes = base64.b64decode(b64)
            desk = Path.home() / "Desktop"
            out_dir = (desk if desk.exists() else Path.home()) / "PoE2Lab_Posters"
            out_dir.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r"[^\w\u4e00-\u9fa5-]+", "_", str(filename_hint or "item"))[:28] or "item"
            ts = time.strftime("%Y%m%d_%H%M%S")
            out_file = out_dir / f"poe2lab_{safe}_{ts}.png"
            out_file.write_bytes(png_bytes)
            return {"ok": True, "path": str(out_file), "dir": str(out_dir)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:140]}

    def get_map_snapshot(self) -> dict[str, Any]:
        return self._app.watcher.get_snapshot()

    def load_demo_map_log(self) -> dict[str, Any]:
        return self._app.watcher.load_demo()

    def auto_detect_client_txt(self) -> dict[str, Any]:
        cur_realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        extra = [str(self._app.cfg.get("poe2_game_dir") or "").strip()]
        found = detect_client_txt_paths(extra_dirs=extra, prefer_realm=cur_realm)
        if found:
            self._app.cfg.update({
                "client_txt_path": found[0],
                f"client_txt_path_{cur_realm}": found[0],
            })
            snap = self._app.watcher.set_path(found[0], prefer_realm=cur_realm)
            return {"ok": True, "found": found, "snapshot": snap}
        return {"ok": False, "found": [], "error": "未自动检测到 PoE2 logs\\Client.txt（建议先启动游戏再点「自动探测」，或直接点击「手动选择文件」指定游戏目录下的 logs\\Client.txt）。"}

    def browse_client_txt(self) -> dict[str, Any]:
        if not self._app.window:
            return {"ok": False, "error": "窗口未就绪"}
        try:
            import webview
            dlg_type = getattr(getattr(webview, "FileDialog", None), "OPEN", getattr(webview, "OPEN_DIALOG", 10))
            res = self._app.window.create_file_dialog(
                dlg_type,
                allow_multiple=False,
                file_types=("PoE2 Client 日志 (*.txt)", "所有文件 (*.*)"),
            )
            if res and len(res) > 0:
                picked = str(res[0])
                cur_realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
                self._app.cfg.update({
                    "client_txt_path": picked,
                    f"client_txt_path_{cur_realm}": picked,
                })
                snap = self._app.watcher.set_path(picked, prefer_realm=cur_realm)
                return {"ok": True, "path": picked, "snapshot": snap}
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def copy_text(self, text: str) -> dict[str, Any]:
        ok = set_clipboard_text(text or "")
        return {"ok": ok}

    def send_chat_command(self, cmd: str) -> dict[str, Any]:
        ok, msg = send_single_chat_command(cmd, target_hwnd=self._app.last_game_hwnd)
        return {"ok": ok, "message": msg}

    def open_url(self, url: str) -> dict[str, Any]:
        u = (url or "").strip()
        if u.startswith(("http://", "https://")):
            webbrowser.open(u)
            return {"ok": True}
        return {"ok": False, "error": "无效链接"}

    def open_external_url(self, url: str) -> dict[str, Any]:
        return self.open_url(url)

    def set_realm(self, realm: str) -> dict[str, Any]:
        return self._app.switch_realm(realm)

    # ---------- v2.8.0 游戏内中文市集搜索浮窗 (Alt+S · 零注入零封号风险) ----------
    def market_open(self, prefill_params: dict[str, Any] | None = None, auto_search: bool = False) -> dict[str, Any]:
        self._app.show_market_overlay(
            prefill_params=prefill_params if isinstance(prefill_params, dict) else None,
            auto_search=bool(auto_search),
        )
        return {"ok": True}

    def market_close(self, refocus_game: bool = True) -> dict[str, Any]:
        self._app.hide_market_overlay(refocus_game=bool(refocus_game))
        return {"ok": True}

    def market_expand_to_main(self) -> dict[str, Any]:
        self._app.hide_market_overlay(refocus_game=False)
        self._app.show_window("price")
        return {"ok": True}

    def market_get_meta(self) -> dict[str, Any]:
        return self._app.market_search.get_bootstrap_meta()

    def market_suggest_items(self, q: str = "", limit: int = 18, category_group: str = "") -> list[dict[str, Any]]:
        return self._app.market_search.suggest_items(
            str(q or ""),
            limit=int(limit or 18),
            category_group=str(category_group or ""),
        )

    def market_suggest_stats(self, q: str = "", limit: int = 24, stat_type: str = "") -> list[dict[str, Any]]:
        return self._app.market_search.suggest_stats(
            str(q or ""),
            limit=int(limit or 24),
            stat_type=str(stat_type or ""),
        )

    def market_execute_search(self, params: dict[str, Any] | None = None, realm: str = "") -> dict[str, Any]:
        return self._app.market_search.execute_search(params or {}, realm=str(realm or ""))

    def market_fetch_more(self, query_id: str = "", offset: int = 0, limit: int = 10) -> dict[str, Any]:
        return self._app.market_search.fetch_more(str(query_id or ""), offset=int(offset or 0), count=int(limit or 10))

    def market_import_clipboard(self) -> dict[str, Any]:
        return self._app.market_search.params_from_clipboard(get_clipboard_text())

    def market_poll_live(
        self,
        params: dict[str, Any] | None = None,
        seen_ids: list[str] | None = None,
        realm: str = "",
    ) -> dict[str, Any]:
        return self._app.market_search.poll_live_diff(
            params or {},
            seen_ids=seen_ids if isinstance(seen_ids, list) else [],
            realm=str(realm or ""),
        )

    def market_blacklist_add(self, account: str = "") -> dict[str, Any]:
        return self._app.market_search.add_blacklist(str(account or ""))

    def market_blacklist_remove(self, account: str = "") -> dict[str, Any]:
        return self._app.market_search.remove_blacklist(str(account or ""))

    # ---------- v2.9.0 桌面端 100% 纯中文离线 Pro 掉落过滤工坊 ----------
    def filter_get_catalog(self, realm: str = "") -> dict[str, Any]:
        r = "cn" if str(realm or self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        fn = self._app.filter_engine.get_catalog
        try:
            sig = inspect.signature(fn)
            if "realm" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                return fn(realm=r)
        except Exception:
            pass
        try:
            return fn(realm=r)
        except TypeError:
            return fn()

    def filter_preview(self, filter_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._app.filter_engine.compile_filter(filter_cfg or {})

    def filter_simulate(
        self,
        filter_text: str = "",
        drops: list[dict[str, Any]] | None = None,
        area_level: int = 79,
        server_lang: str = "global_en",
    ) -> dict[str, Any]:
        return self._app.filter_engine.simulate_drops(
            str(filter_text or ""),
            drops=drops if isinstance(drops, list) else None,
            area_level=int(area_level or 79),
            server_lang=str(server_lang or "global_en"),
        )

    def filter_lint(self, raw_text: str = "", server_lang: str = "global_en") -> dict[str, Any]:
        return self._app.filter_engine.lint_filter_text(
            str(raw_text or ""),
            server_lang=str(server_lang or "global_en"),
        )

    def filter_parse(self, raw_text: str = "") -> dict[str, Any]:
        return self._app.filter_engine.parse_filter_to_rules(str(raw_text or ""))

    def filter_parse_drop(self, raw_text: str = "", server_lang: str = "global_en") -> dict[str, Any]:
        return self._app.filter_engine.parse_pasted_item_to_drop(
            str(raw_text or ""),
            server_lang=str(server_lang or "global_en"),
        )

    def filter_detect_env(self) -> dict[str, Any]:
        return self._app.filter_engine.detect_client_filter_env()

    def filter_install_and_reload(
        self,
        filter_cfg: dict[str, Any] | None = None,
        auto_reload: bool = True,
    ) -> dict[str, Any]:
        res = self._app.filter_engine.install_and_reload(
            filter_cfg or {},
            auto_reload=bool(auto_reload),
            target_hwnd=self._app.last_game_hwnd,
        )
        if res.get("ok"):
            self._app._push_js("onPatchesUpdated", self._app.patches.get_overview())
        return res

    def filter_list_installed(self) -> dict[str, Any]:
        return self._app.filter_engine.list_installed_filters()

    def filter_read_installed(self, filename: str = "") -> dict[str, Any]:
        return self._app.filter_engine.read_installed_filter(str(filename or ""))

    def filter_convert_installed(self, filename: str = "") -> dict[str, Any]:
        res = self._app.filter_engine.convert_installed_filter(str(filename or ""))
        if res.get("ok"):
            self._app._push_js("onPatchesUpdated", self._app.patches.get_overview())
        return res

    def filter_delete_installed(self, filename: str = "") -> dict[str, Any]:
        res = self._app.filter_engine.delete_installed_filter(str(filename or ""))
        if res.get("ok"):
            self._app._push_js("onPatchesUpdated", self._app.patches.get_overview())
        return res

    def filter_open_folder(self) -> dict[str, Any]:
        return self._app.patches.open_folder("documents")

    def filter_load_cloud(self) -> dict[str, Any]:
        return self._app.cloud.load_cloud_filter_presets()

    def filter_save_cloud(self, vault_payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._app.cloud.save_cloud_filter_preset(vault_payload or {})

    def filter_share(self, title: str = "", desc: str = "", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
        res = self._app.cloud.share_filter_preset(str(title or ""), str(desc or ""), cfg or {})
        if res.get("ok") and res.get("url"):
            set_clipboard_text(str(res["url"]))
        return res

    def filter_ai_rule(self, instruction: str = "", server_lang: str = "global_en") -> dict[str, Any]:
        return self._app.cloud.ai_generate_filter_rule(str(instruction or ""), str(server_lang or "global_en"))

    def filter_get_clipboard(self) -> dict[str, Any]:
        return {"ok": True, "text": get_clipboard_text()}

    def filter_preview_voice(self, text: str = "") -> dict[str, Any]:
        return fe_preview_voice_wav(str(text or ""))

    def filter_save_uploaded_sound(self, item: dict[str, Any] | None = None) -> dict[str, Any]:
        return fe_save_uploaded_sound(item if isinstance(item, dict) else {})

    def filter_list_uploaded_sounds(self) -> dict[str, Any]:
        items = fe_list_uploaded_sounds()
        return {"ok": True, "items": items}

    def filter_delete_uploaded_sound(self, filename: str = "") -> dict[str, Any]:
        return fe_delete_uploaded_sound(str(filename or ""))

    def market_save_bookmark(self, title: str = "", params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._app.market_search.save_bookmark(str(title or ""), params or {})

    def market_delete_bookmark(self, bid: str = "") -> dict[str, Any]:
        return self._app.market_search.delete_bookmark(str(bid or ""))

    def market_set_prefs(self, prefs: dict[str, Any] | None = None) -> dict[str, Any]:
        p = prefs if isinstance(prefs, dict) else {}
        patch: dict[str, Any] = {}
        if "bilingual" in p:
            patch["market_bilingual"] = bool(p["bilingual"])
        if "opacity" in p:
            try:
                op = max(0.55, min(1.0, float(p["opacity"])))
                patch["market_opacity"] = op
                mhwnd = self._app._get_market_hwnd()
                if mhwnd:
                    set_window_opacity(mhwnd, op, tool_window=False)
            except Exception:
                pass
        if patch:
            self._app.cfg.update(patch)
        return {"ok": True, "prefs": patch}

    def market_resize_drag(self, direction: str = "se", dx: int = 0, dy: int = 0) -> dict[str, Any]:
        return self._app.resize_market_drag(str(direction or "se"), int(dx or 0), int(dy or 0))

    def open_in_poe2lab_ai(self, item_text: str) -> dict[str, Any]:
        set_clipboard_text(item_text or "")
        base = (self._app.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        webbrowser.open(f"{base}/")
        return {"ok": True, "message": "装备文本已复制到剪贴板，已为你打开流放实验室网页版！"}

    def sync_cn_prices_to_server(self) -> dict[str, Any]:
        return self._app.trade.sync_cn_prices_to_server()

    # ---------- v1.2.0 一站式客户端汉化 / 过滤器 / 稳帧 INI / 油猴脚本 ----------
    def get_patch_overview(self) -> dict[str, Any]:
        return self._app.patches.get_overview()

    def set_game_dir(self, path_str: str) -> dict[str, Any]:
        res = self._app.patches.set_game_dir(path_str)
        if res.get("ok") and isinstance(res.get("overview"), dict):
            self._app._push_js("onPatchesUpdated", res["overview"])
        return res

    def browse_game_dir(self) -> dict[str, Any]:
        if not self._app.window:
            return {"ok": False, "error": "窗口未就绪"}
        try:
            import webview
            dlg_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", getattr(webview, "FOLDER_DIALOG", 20))
            res = self._app.window.create_file_dialog(dlg_type)
            if res and len(res) > 0:
                picked = str(res[0])
                return self.set_game_dir(picked)
            return {"ok": False, "cancelled": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:140]}

    def run_client_zh_patch(self, action: str = "status", game_dir: str = "", conflict_mode: str = "") -> dict[str, Any]:
        act = str(action or "status").strip().lower()
        if act == "apply_pure_zh":
            base_opts = _apply_price_patch_option_defaults(dict(self._app.cfg.get("price_patch_options") or {}))
            pure_opts = dict(base_opts)
            pure_opts.update({
                "include_global_zh": True,
                "include_icon_overhaul": False,
                "include_map_icons": False,
                "include_tablet_icons": False,
                "include_uncut_gems": False,
                "include_arabic_numerals": False,
                "icon_show_price": False,
                "include_currency": False,
                "include_uniques": False,
                "include_waystones": False,
                "include_gems": False,
                "include_map_hazards": False,
                "include_tablets": False,
                "include_affix_tiers": False,
                "include_expedition_trials": False,
                "include_ocean_rumours": False,
                "include_expedition_runes": False,
                "include_minimap_boost": False,
                "include_item_purposes": False,
                "include_craft_bases": False,
                "custom_rules": {"enabled": False},
            })
            return self.apply_price_patch(opts=pure_opts, game_dir=game_dir, persist_options=False, conflict_mode=conflict_mode)
        return self._app.patches.run_client_zh_patch(action=act, game_dir=game_dir)

    # ---------- v2.2.0~v2.7.0 游戏内客户端全功能补丁与国际服完整汉化融合套件 ----------
    def get_price_patch_status(self, game_dir: str = "") -> dict[str, Any]:
        eff_dir_pre = str(game_dir or self._app.cfg.get("poe2_game_dir") or "").strip()
        running, procs = is_poe2_running(target_game_dir=eff_dir_pre)
        res = self._app.price_patch.get_status(game_dir=game_dir, poe2_running=running)
        res["poe2_procs"] = procs
        res["patched"] = bool(
            res.get("patched")
            or res.get("is_patched")
            or res.get("is_price_patched")
            or res.get("is_zh_patched")
            or res.get("state") == "patched"
        )
        opts = _apply_price_patch_option_defaults(dict(self._app.cfg.get("price_patch_options") or {}))
        res["options"] = opts
        res["presets"] = PATCH_PRESETS
        res["custom_catalog"] = get_custom_catalog_payload()
        res["auto_sync"] = self._app.get_auto_sync_state()
        res["applied_options"] = dict(self._app.cfg.get("price_patch_applied_options") or {})
        res["cloud_last_sync"] = str(self._app.cfg.get("cloud_last_sync") or "")
        res["logged_in"] = bool(str(self._app.cfg.get("auth_token") or "").strip())
        cur_realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        eff_dir = str(game_dir or res.get("game_dir") or self._app.cfg.get("poe2_game_dir") or "").strip()
        dir_realm = classify_poe2_install_realm(eff_dir) if eff_dir else "unknown"
        mismatch = bool(eff_dir and dir_realm in ("cn", "global") and dir_realm != cur_realm)
        res["realm"] = cur_realm
        res["game_dir_realm"] = dir_realm
        res["realm_dir_mismatch"] = mismatch
        res["realm_matching_dir"] = detect_game_dir_for_realm(cur_realm) if mismatch else ""
        return res

    def get_price_patch_custom_catalog(self) -> dict[str, Any]:
        opts = dict(self._app.cfg.get("price_patch_options") or {})
        return {
            "ok": True,
            "catalog": get_custom_catalog_payload(),
            "custom_rules": sanitize_custom_rules(opts.get("custom_rules")),
        }

    def save_price_patch_options(self, opts: dict[str, Any] | None = None) -> dict[str, Any]:
        """实时持久化全部补丁开关、图标/数字风格、阈值与自定义规则到本机，并防抖静默备份至云端。"""
        merged = dict(DEFAULT_CONFIG.get("price_patch_options") or {})
        merged.update(self._app.cfg.get("price_patch_options") or {})
        if isinstance(opts, dict):
            merged.update(opts)
        _apply_price_patch_option_defaults(merged)
        now_ts = time.time()
        self._app.cfg.update({
            "price_patch_options": merged,
            "price_patch_options_updated_at": now_ts,
        })
        self._app.schedule_cloud_vault_auto_push("patch_options")
        logged_in = bool(str(self._app.cfg.get("auth_token") or "").strip())
        return {
            "ok": True,
            "options": merged,
            "updated_at": now_ts,
            "logged_in": logged_in,
            "cloud_last_sync": str(self._app.cfg.get("cloud_last_sync") or ""),
        }

    def save_price_patch_custom_rules(self, custom_rules: dict[str, Any] | None = None) -> dict[str, Any]:
        clean = sanitize_custom_rules(custom_rules)
        opts = dict(self._app.cfg.get("price_patch_options") or {})
        opts["custom_rules"] = clean
        now_ts = time.time()
        self._app.cfg.update({
            "price_patch_options": opts,
            "price_patch_options_updated_at": now_ts,
        })
        self._app.schedule_cloud_vault_auto_push("custom_rules")
        return {
            "ok": True,
            "custom_rules": clean,
            "updated_at": now_ts,
            "logged_in": bool(str(self._app.cfg.get("auth_token") or "").strip()),
        }

    def set_price_patch_auto_sync(self, enabled: bool, interval_hours: int = 6) -> dict[str, Any]:
        try:
            iv = int(interval_hours)
        except Exception:
            iv = 6
        if iv < -1:
            iv = -1
        elif iv > 168:
            iv = 168
        if bool(enabled) and iv < 0:
            iv = 6
        en = bool(enabled) and iv >= 0
        opts = dict(self._app.cfg.get("price_patch_options") or {})
        opts["auto_sync_enabled"] = en
        opts["auto_sync_interval_hours"] = iv if en else -1
        self._app.cfg.update({
            "price_patch_options": opts,
            "price_patch_options_updated_at": time.time(),
        })
        self._app.schedule_cloud_vault_auto_push("auto_sync")
        if not en:
            self._app._auto_sync_pending_after_exit = False
        st = self._app.get_auto_sync_state()
        self._app._push_js("onPricePatchAutoSyncState", st)
        return {"ok": True, "auto_sync": st}

    def refresh_price_patch_prices_only(self, game_dir: str = "") -> dict[str, Any]:
        """2 秒极速仅刷新物品名称与图标底价（保留全部 BD 词缀定制与重绘配置）。"""
        def _push_progress(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            self._app._push_js("onPricePatchProgress", {
                "action": "price_sync",
                "percent": int(pct),
                "stage": stage,
                "detail": detail,
                "status": status,
            })

        if not self._app._patch_op_lock.acquire(blocking=False):
            return {
                "ok": False,
                "error": "当前有另一个补丁同步任务正在运行，请等待完成后再试。",
                "auto_sync": self._app.get_auto_sync_state(),
            }
        try:
            realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
            eff_dir = str(game_dir or self._app.cfg.get("poe2_game_dir") or "").strip()
            dir_realm = classify_poe2_install_realm(eff_dir) if eff_dir else "unknown"
            if eff_dir and dir_realm in ("cn", "global") and dir_realm != realm:
                match_dir = detect_game_dir_for_realm(realm)
                realm_lbl = "腾讯国服" if realm == "cn" else "国际服"
                dir_lbl = "腾讯国服 (WeGame)" if dir_realm == "cn" else "国际服 (Steam/Epic/独立端)"
                hint = (
                    f"已检测到本机{realm_lbl}目录：{match_dir}，请先一键切换目录后再刷价！"
                    if match_dir
                    else f"请先将游戏目录切换为{realm_lbl}客户端，或切换顶栏服区至{dir_lbl}！"
                )
                return {
                    "ok": False,
                    "code": "realm_dir_mismatch",
                    "state": "realm_dir_mismatch",
                    "realm": realm,
                    "game_dir": eff_dir,
                    "game_dir_realm": dir_realm,
                    "realm_dir_mismatch": True,
                    "realm_matching_dir": match_dir,
                    "error": f"防错服保护已拦截：当前顶栏为【{realm_lbl}】，但绑定目录属于【{dir_lbl}】！{hint}",
                    "auto_sync": self._app.get_auto_sync_state(),
                }
            running, procs = is_poe2_running(target_game_dir=eff_dir)
            _push_progress(8, "步骤 1/3 · 拉取最新 1.0 实时市价", "正在刷新通货、暗金、碑牌与宝石实时行情…")
            summary = self._app.trade.sync_market(force=True)
            if summary and summary.get("item_count"):
                self._app._push_js("onMarketUpdated", summary)
            # 优先使用已写入生效的 applied_options，防止用户仅勾选草稿开关尚未点「写入补丁」导致刷价错位！
            applied_raw = self._app.cfg.get("price_patch_applied_options")
            base_sync_opts = dict(applied_raw) if isinstance(applied_raw, dict) and applied_raw else dict(self._app.cfg.get("price_patch_options") or {})
            merged = _apply_price_patch_option_defaults(base_sync_opts)
            res = self._app._call_apply_patch_compat(
                game_dir=game_dir,
                market_snap=self._app.trade.market_snap,
                realm=realm,
                d2e=self._app._get_current_d2e(),
                d2c=self._app._get_current_d2c(),
                options=merged,
                poe2_running=running,
                running_procs=procs,
                on_progress=_push_progress,
                price_only=True,
                sync_trigger="manual_fast",
            )
            if res.get("code") == "third_party_conflict":
                self._app._push_js("onPatchConflictDetected", {
                    "kind": "full",
                    "conflict_info": res.get("conflict_info") or {},
                })
            if res.get("ok"):
                self._app._auto_sync_pending_after_exit = False
                self._app._last_auto_sync_at = time.strftime("%H:%M")
                self._app._last_auto_sync_msg = f"已于 {self._app._last_auto_sync_at} 极速刷新市价（1D={self._app._get_current_d2e():.0f}E）"
                self._app._stamp_last_price_sync_ts()
            res["options"] = _apply_price_patch_option_defaults(dict(self._app.cfg.get("price_patch_options") or {}))
            res["auto_sync"] = self._app.get_auto_sync_state()
            self._app._push_js("onPricePatchAutoSyncState", res["auto_sync"])
            return res
        finally:
            self._app._patch_op_lock.release()

    def apply_price_patch(
        self,
        opts: dict[str, Any] | None = None,
        game_dir: str = "",
        persist_options: bool = True,
        conflict_mode: str = "",
    ) -> dict[str, Any]:
        def _push_progress(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            self._app._push_js("onPricePatchProgress", {
                "action": "apply",
                "percent": int(pct),
                "stage": stage,
                "detail": detail,
                "status": status,
            })

        if not self._app._patch_op_lock.acquire(blocking=False):
            return {
                "ok": False,
                "error": "后台自动刷价正在写入客户端，请 2 秒后重试。",
                "auto_sync": self._app.get_auto_sync_state(),
            }
        try:
            eff_dir_chk = str(game_dir or self._app.cfg.get("poe2_game_dir") or "").strip()
            running, procs = is_poe2_running(target_game_dir=eff_dir_chk)
            saved_opts = _apply_price_patch_option_defaults(dict(self._app.cfg.get("price_patch_options") or {}))
            if isinstance(opts, dict):
                merged = dict(saved_opts)
                merged.update(opts)
                _apply_price_patch_option_defaults(merged)
                if persist_options:
                    self._app.cfg.update({"price_patch_options": merged})
                    saved_opts = dict(merged)
            else:
                merged = dict(saved_opts)
            realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
            eff_dir = str(game_dir or self._app.cfg.get("poe2_game_dir") or "").strip()
            dir_realm = classify_poe2_install_realm(eff_dir) if eff_dir else "unknown"
            if (
                eff_dir
                and dir_realm in ("cn", "global")
                and dir_realm != realm
                and str(conflict_mode or "").strip().lower() != "force_realm"
            ):
                match_dir = detect_game_dir_for_realm(realm)
                realm_lbl = "腾讯国服" if realm == "cn" else "国际服"
                dir_lbl = "腾讯国服 (WeGame)" if dir_realm == "cn" else "国际服 (Steam/Epic/独立端)"
                hint = (
                    f"已检测到本机{realm_lbl}目录：{match_dir}，请先一键切换目录后再写入补丁！"
                    if match_dir
                    else f"请先将游戏目录切换为{realm_lbl}客户端，或切换顶栏服区至{dir_lbl}！"
                )
                return {
                    "ok": False,
                    "code": "realm_dir_mismatch",
                    "state": "realm_dir_mismatch",
                    "realm": realm,
                    "game_dir": eff_dir,
                    "game_dir_realm": dir_realm,
                    "realm_dir_mismatch": True,
                    "realm_matching_dir": match_dir,
                    "error": f"防错服保护已拦截：当前顶栏为【{realm_lbl}】，但绑定目录属于【{dir_lbl}】，继续写入会导致物价/汉化串服！{hint}",
                    "options": saved_opts if not persist_options else merged,
                    "applied_options": dict(self._app.cfg.get("price_patch_applied_options") or {}),
                    "auto_sync": self._app.get_auto_sync_state(),
                }
            # 确保有最新行情再写入
            if not (self._app.trade.market_snap or {}).get("items"):
                _push_progress(3, "步骤 0/6 · 同步最新 1.0 实时行情", "正在拉取最新通货/暗金/碑牌实时市价…")
                self._app.trade.sync_market(force=True)
            res = self._app._call_apply_patch_compat(
                game_dir=game_dir,
                market_snap=self._app.trade.market_snap,
                realm=realm,
                d2e=self._app._get_current_d2e(),
                d2c=self._app._get_current_d2c(),
                options=merged,
                poe2_running=running,
                running_procs=procs,
                on_progress=_push_progress,
                conflict_mode=str(conflict_mode or ""),
            )
            if res.get("code") == "third_party_conflict":
                res["options"] = saved_opts if not persist_options else merged
                res["applied_options"] = dict(self._app.cfg.get("price_patch_applied_options") or {})
                res["auto_sync"] = self._app.get_auto_sync_state()
                self._app._push_js("onPatchConflictDetected", {
                    "kind": "full" if persist_options else "pure_zh",
                    "conflict_info": res.get("conflict_info") or {},
                })
                return res
            if res.get("ok"):
                self._app._push_js("onPatchAlertStatus", {
                    "state": "patched",
                    "game_updated_since_patch": False,
                    "patch_update_available": False,
                    "third_party_detected": False,
                })
                self._app._auto_sync_pending_after_exit = False
                self._app._last_auto_sync_at = time.strftime("%H:%M")
                self._app._last_auto_sync_msg = f"已于 {self._app._last_auto_sync_at} 完整写入补丁"
                self._app._stamp_last_price_sync_ts()
                if persist_options:
                    self._app.cfg.update({
                        "price_patch_applied_options": dict(merged),
                        "price_patch_options_updated_at": time.time(),
                    })
                    self._app.schedule_cloud_vault_auto_push("apply_patch", delay=0.6)
                else:
                    # 纯净汉化不覆盖用户保存的 13 项功能开关，仅记录当前已应用状态并保留 include_global_zh=True
                    saved_opts["include_global_zh"] = True
                    self._app.cfg.update({
                        "price_patch_options": saved_opts,
                        "price_patch_applied_options": dict(merged),
                    })
                if "is_zh_patched" not in res or "is_price_patched" not in res:
                    try:
                        st = self._app.price_patch.get_status(game_dir=game_dir, poe2_running=running)
                        for sk in (
                            "is_patched", "is_price_patched", "is_zh_patched",
                            "zh_mode", "zh_font", "zh_patched_count",
                            "has_legacy_zhtw_backup", "is_cn_native_client",
                            "client_kind", "file_count", "languages_found",
                            "has_backup", "index_sha256",
                        ):
                            if sk in st and sk not in res:
                                res[sk] = st[sk]
                    except Exception:
                        pass
            res["options"] = saved_opts if not persist_options else merged
            res["applied_options"] = dict(self._app.cfg.get("price_patch_applied_options") or {})
            res["auto_sync"] = self._app.get_auto_sync_state()
            self._app._push_js("onPricePatchAutoSyncState", res["auto_sync"])
            return res
        except Exception as exc:
            err_msg = f"写入补丁时发生意外异常：{str(exc)[:180]}"
            _push_progress(100, "写入异常", err_msg, "error")
            return {
                "ok": False,
                "error": err_msg,
                "auto_sync": self._app.get_auto_sync_state(),
            }
        finally:
            self._app._patch_op_lock.release()

    def restore_price_patch(self, game_dir: str = "", mode: str = "auto") -> dict[str, Any]:
        def _push_progress(pct: int, stage: str, detail: str = "", status: str = "running") -> None:
            self._app._push_js("onPricePatchProgress", {
                "action": "restore",
                "percent": int(pct),
                "stage": stage,
                "detail": detail,
                "status": status,
            })

        if not self._app._patch_op_lock.acquire(blocking=False):
            return {
                "ok": False,
                "error": "当前有补丁任务正在执行中，请稍候再点还原。",
                "auto_sync": self._app.get_auto_sync_state(),
            }
        try:
            eff_dir_chk = str(game_dir or self._app.cfg.get("poe2_game_dir") or "").strip()
            running, procs = is_poe2_running(target_game_dir=eff_dir_chk)
            res = self._app.price_patch.restore_patch(
                game_dir=game_dir,
                poe2_running=running,
                running_procs=procs,
                on_progress=_push_progress,
                mode=str(mode or "auto"),
            )
            if res.get("ok"):
                self._app._auto_sync_pending_after_exit = False
                res.setdefault("state", "original")
                res.setdefault("patched", False)
                res.setdefault("is_patched", False)
                res.setdefault("is_price_patched", False)
                res.setdefault("is_zh_patched", False)
                res.setdefault("zh_mode", "")
                res.setdefault("zh_font", "")
                res.setdefault("zh_patched_count", 0)
            res["auto_sync"] = self._app.get_auto_sync_state()
            self._app._push_js("onPricePatchAutoSyncState", res["auto_sync"])
            return res
        finally:
            self._app._patch_op_lock.release()

    def install_loot_filter(self, opts: dict[str, Any]) -> dict[str, Any]:
        mkt_items = (self._app.trade.market_snap or {}).get("items") or []
        return self._app.patches.install_loot_filter(opts or {}, market_items=mkt_items)

    # ---------- v1.5.0 一键传送卖家藏身处、截图识装查价、地面 OCR、透明刷图 HUD、仓库估值 ----------
    def travel_to_hideout(
        self,
        realm: str = "global",
        hideout_token: str = "",
        whisper_token: str = "",
        whisper_text: str = "",
        portal_url: str = "",
    ) -> dict[str, Any]:
        res = self._app.trade.travel_to_seller_hideout(
            realm=realm,
            hideout_token=hideout_token,
            whisper_token=whisper_token,
            whisper_text=whisper_text,
            portal_url=portal_url,
        )
        if res.get("ok") and res.get("mode") == "copy_whisper" and res.get("whisper_text"):
            set_clipboard_text(res["whisper_text"])
            res["message"] = "已复制传统交易密语到剪贴板，切回游戏回车 Ctrl+V 即可密语卖家！"
        elif res.get("ok") and res.get("mode") == "hideout_travel":
            # 传送触发后自动关闭悬浮窗并交还游戏焦点，丝滑切回读条进卖家藏身处
            self._app.hide_popup(refocus_game=False)
            self._app.hide_market_overlay(refocus_game=True)
        return res

    def appraise_screenshot_data(self, image_data_url: str, prefer_ai: bool = True) -> dict[str, Any]:
        res = analyze_item_screenshot(
            image_data_url,
            self._app.cfg,
            self._app.trade,
            prefer_ai=bool(prefer_ai),
            fetch_live_trade=True,
        )
        if res.get("ok"):
            self._app._push_js("onPriceResult", res)
        return res

    def appraise_clipboard_image(self, prefer_ai: bool = True) -> dict[str, Any]:
        data_url = grab_clipboard_image_data_url()
        if not data_url:
            return {"ok": False, "error": "剪贴板中未检测到图片！请先用系统截图 / QQ / 微信复制一张装备截图，或按 Alt+X 框选屏幕。"}
        return self.appraise_screenshot_data(data_url, prefer_ai=bool(prefer_ai))

    def start_snip_capture(self) -> dict[str, Any]:
        threading.Thread(target=self._app.start_snip_flow, daemon=True).start()
        return {"ok": True}

    def finish_snip_region(self, x: int, y: int, w: int, h: int) -> dict[str, Any]:
        threading.Thread(target=self._app.finish_snip_flow, args=(int(x), int(y), int(w), int(h)), daemon=True).start()
        return {"ok": True}

    def cancel_snip(self) -> dict[str, Any]:
        self._app.hide_snip(refocus_game=True)
        return {"ok": True}

    def trigger_ground_scan(self) -> dict[str, Any]:
        threading.Thread(target=self._app.run_ground_scan_flow, daemon=True).start()
        return {"ok": True}

    def hide_drop_overlay(self) -> dict[str, Any]:
        self._app.hide_drop_overlay(refocus_game=True)
        return {"ok": True}

    def get_hud_state(self) -> dict[str, Any]:
        return self._app.build_hud_payload()

    def set_hud_visible(self, visible: bool) -> dict[str, Any]:
        self._app.set_hud_visible(bool(visible))
        return {"ok": True, "visible": bool(visible)}

    def set_hud_locked(self, locked: bool) -> dict[str, Any]:
        self._app.cfg.update({"hud_locked": bool(locked)})
        self._app.apply_hud_appearance()
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onHudStateSync", payload)
        return payload

    def update_hud_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = {"hud_opacity", "hud_layout", "hud_fields", "hud_locked", "hud_pos"}
        clean = {k: v for k, v in (patch or {}).items() if k in allowed}
        if clean:
            self._app.cfg.update(clean)
        self._app.apply_hud_appearance()
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onHudStateSync", payload)
        return payload

    def hud_save_current_pos(self) -> dict[str, Any]:
        hhwnd = self._app._get_hud_hwnd()
        if hhwnd:
            rect = get_window_rect(hhwnd)
            if rect:
                self._app.cfg.update({"hud_pos": [rect[0], rect[1]]})
        return {"ok": True}

    def open_main_tab(self, tab: str = "maps") -> dict[str, Any]:
        self._app.show_window(tab or "maps")
        return {"ok": True}

    def farming_set_strategy(self, strategy_id: str, custom_cost_ex: Any = None, custom_name: str = "") -> dict[str, Any]:
        cost_v = float(custom_cost_ex) if custom_cost_ex not in (None, "") else None
        self._app.farming.set_strategy(strategy_id, custom_cost_ex=cost_v, custom_name=custom_name)
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onFarmingUpdated", payload["ledger"])
        return payload

    def farming_add_loot(self, label: str, ex_val: float = 0.0, div_val: float = 0.0, source: str = "manual") -> dict[str, Any]:
        d2e = self._app._get_current_d2e()
        self._app.farming.add_loot(label, exalted=float(ex_val or 0), divine=float(div_val or 0), d2e=d2e, source=source)
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onFarmingUpdated", payload["ledger"])
        return payload

    def farming_add_cost(self, ex_val: float = 0.0) -> dict[str, Any]:
        self._app.farming.add_extra_cost(float(ex_val or 0))
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onFarmingUpdated", payload["ledger"])
        return payload

    def farming_reset_session(self) -> dict[str, Any]:
        cur_runs = int((self._app.watcher.get_snapshot() or {}).get("run_count") or 0)
        self._app.farming.reset_session(cur_runs)
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onFarmingUpdated", payload["ledger"])
        return payload

    def get_stash_overview(self) -> dict[str, Any]:
        return self._app.stash.get_overview()

    def sync_public_stash(self, account_name: str = "", realm: str = "") -> dict[str, Any]:
        r = realm if realm in ("global", "cn") else (self._app.cfg.get("realm") or "global")
        key_cfg = "account_name_cn" if r == "cn" else "account_name_global"
        acct = (account_name or self._app.cfg.get(key_cfg) or "").strip()
        if acct:
            self._app.cfg.update({key_cfg: acct})
        res = self._app.trade.fetch_account_public_stash(acct, realm=r)
        if not res.get("ok"):
            return res
        if self._app.stash.realm != r:
            self._app.stash.set_realm(r)
        ov = self._app.stash.ingest_public_stash(res)
        self._app._push_js("onStashUpdated", ov)
        return {"ok": True, "overview": ov, "fetched_count": res.get("fetched_count", 0), "message": f"已同步 {len(res.get('tabs') or [])} 个公开仓库页，估值 {res.get('total_divine', 0):.2f} D！"}

    def scan_private_stash_visual(self, tab_name: str = "通货/倾倒页 (AI 视觉)") -> dict[str, Any]:
        d2e = self._app._get_current_d2e()
        # 若主控台遮挡在前方，短暂隐藏再截屏，避免把主控台自身截进仓库里
        was_vis = self._app.is_visible
        if was_vis and self._app.window:
            try:
                self._app.window.hide()
                time.sleep(0.22)
            except Exception:
                pass
        res = scan_stash_screenshot(self._app.trade, tab_name=tab_name, prefer_ai=True)
        if was_vis:
            self._app.show_window("stash")
        if not res.get("ok"):
            return res
        ov = self._app.stash.ingest_visual_tab(res, d2e=d2e)
        self._app._push_js("onStashUpdated", ov)
        src_hint = "AI 图标识图+1.0库核验" if res.get("source") == "ai_vision_db" else "离线 OCR"
        return {"ok": True, "overview": ov, "tab": res, "message": f"[{src_hint}] 已盘点「{res['tab_name']}」识别 {res['item_count']} 类物品，约 {res['total_divine']:.2f} D！"}

    def delete_stash_tab(self, tab_key: str) -> dict[str, Any]:
        ov = self._app.stash.delete_tab(tab_key)
        self._app._push_js("onStashUpdated", ov)
        return {"ok": True, "overview": ov}

    def farming_set_dump_baseline(self, tab_key: str) -> dict[str, Any]:
        ov = self._app.stash.get_overview()
        tb = next((t for t in ov.get("tabs") or [] if t.get("tab_key") == tab_key), None)
        if not tb:
            return {"ok": False, "error": "未找到对应仓库页，请先扫描或同步仓库。"}
        base = self._app.farming.set_dump_baseline(tb["tab_name"], tb["total_divine"], tb["total_exalted"])
        payload = self._app.build_hud_payload()
        self._app.push_hud_update()
        self._app._push_js("onFarmingUpdated", payload["ledger"])
        return {"ok": True, "baseline": base, "message": f"已记录「{tb['tab_name']}」开刷基准：{tb['total_divine']:.2f} D"}

    def farming_settle_dump_delta(self, tab_key: str) -> dict[str, Any]:
        ov = self._app.stash.get_overview()
        tb = next((t for t in ov.get("tabs") or [] if t.get("tab_key") == tab_key), None)
        if not tb:
            return {"ok": False, "error": "未找到对应仓库页，请先重新扫描倾倒页。"}
        res = self._app.farming.settle_dump_delta(tb["tab_name"], tb["total_divine"], tb["total_exalted"], d2e=self._app._get_current_d2e())
        if res.get("ok"):
            payload = self._app.build_hud_payload()
            self._app.push_hud_update()
            self._app._push_js("onFarmingUpdated", payload["ledger"])
        return res

    def delete_installed_filter(self, filename: str) -> dict[str, Any]:
        return self._app.patches.delete_installed_filter(filename)

    def apply_ini_patch(self, opts: dict[str, Any]) -> dict[str, Any]:
        return self._app.patches.apply_ini_patch(opts or {})

    def restore_ini_backup(self) -> dict[str, Any]:
        return self._app.patches.restore_ini_backup()

    def export_trade_userscript(self, mode: str = "bilingual") -> dict[str, Any]:
        return self._app.patches.export_trade_userscript(mode)

    def open_patch_folder(self, kind: str = "documents") -> dict[str, Any]:
        return self._app.patches.open_folder(kind)

    # ---------- v2.0.2 游戏内真镂空透明点击穿透 12×5 背包 & 12×12 / 24×24 仓库浮层 & F2 上架 ----------
    def bag_get_snapshot(self) -> dict[str, Any]:
        snap = self._app.bag.get_snapshot(d2e=self._app._get_current_d2e(), d2c=self._app._get_current_d2c())
        snap["calibrating"] = self._app.hollow_grid.is_calibrating
        snap["panel_mode"] = self._app.bag_overlay_panel
        snap["realm"] = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        return snap

    def bag_set_panel_mode(self, panel_mode: str = "valuation") -> dict[str, Any]:
        pm = "waystone_mods" if str(panel_mode or "").strip().lower() == "waystone_mods" else "valuation"
        self._app.bag_overlay_panel = pm
        if pm == "waystone_mods" and self._app.bag.scan_mode_active:
            self._app.bag.scan_mode_active = False
        if self._app.bag_visible:
            self._app._sync_bag_positions_and_grid()
        bag_snap = self.bag_get_snapshot()
        ws_snap = self.ws_get_snapshot()
        self._app._push_bag_js("onPanelModeChanged", {"panel_mode": pm, "bag": bag_snap, "waystone": ws_snap})
        return {"ok": True, "panel_mode": pm, "bag_snapshot": bag_snap, "ws_snapshot": ws_snap}

    # ---------- v2.10.2.7 国际服官方接口 · 引路石图标直显词缀数量（一眼挑 8词 / 9词图） ----------
    def ws_get_snapshot(self) -> dict[str, Any]:
        snap = self._app.waystone_grid.get_snapshot()
        snap["calibrating"] = self._app.hollow_grid.is_calibrating
        snap["auto_hide_outside_game"] = bool(self._app.cfg.get("bag_auto_hide_outside_game", True))
        snap["panel_mode"] = self._app.bag_overlay_panel
        snap["has_poesessid"] = bool(str(self._app.cfg.get("global_poesessid") or "").strip())
        return snap

    def ws_list_tabs(self) -> dict[str, Any]:
        realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        if realm == "cn":
            snap = self.ws_get_snapshot()
            self._app.push_waystone_update(snap)
            return {"ok": False, "cn_unsupported": True, "error": CN_UNSUPPORTED_MSG, "tabs": [], "snapshot": snap}
        ck = str(self._app.cfg.get("global_poesessid") or "").strip()
        league = str(self._app.cfg.get("global_league") or "Conquerors of Wraeclast").strip()
        acct = str(self._app.cfg.get("account_name_global") or "").strip()
        res = self._app.waystone_grid.list_stash_tabs(ck, league, account_name=acct, realm=realm)
        if res.get("ok") and res.get("account") and not acct:
            self._app.cfg.update({"account_name_global": str(res["account"])})
        snap = self.ws_get_snapshot()
        res["snapshot"] = snap
        self._app.push_waystone_update(snap)
        return res

    def ws_sync_tab(
        self,
        tab_index: int = -1,
        min_mods: Any = None,
        safe_only: Any = None,
        corrupted_only: Any = None,
    ) -> dict[str, Any]:
        realm = "cn" if str(self._app.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        if realm == "cn":
            snap = self.ws_get_snapshot()
            self._app.push_waystone_update(snap)
            return {"ok": False, "cn_unsupported": True, "error": CN_UNSUPPORTED_MSG, "snapshot": snap}
        self._app.bag_overlay_panel = "waystone_mods"
        if self._app.bag.scan_mode_active:
            self._app.bag.scan_mode_active = False
        if min_mods is not None or safe_only is not None or corrupted_only is not None:
            self._app.waystone_grid.set_filter(
                min_mods=int(min_mods) if min_mods is not None else None,
                safe_only=bool(safe_only) if safe_only is not None else None,
                corrupted_only=bool(corrupted_only) if corrupted_only is not None else None,
            )
        ck = str(self._app.cfg.get("global_poesessid") or "").strip()
        league = str(self._app.cfg.get("global_league") or "Conquerors of Wraeclast").strip()
        acct = str(self._app.cfg.get("account_name_global") or "").strip()
        char = str(self._app.cfg.get("bag_character_name") or "").strip()
        det = str((self._app.watcher.get_snapshot() or {}).get("detected_character") or "")
        t_idx = int(tab_index if tab_index is not None else -1)
        res = self._app.waystone_grid.sync_waystone_tab(
            ck,
            league,
            tab_index=t_idx,
            mode="auto",
            account_name=acct,
            char_name=char,
            detected_char=det,
            realm=realm,
        )
        if res.get("ok"):
            self._app.cfg.update({"ws_last_tab_index": t_idx})
            if res.get("account") and not acct:
                self._app.cfg.update({"account_name_global": str(res["account"])})
        snap = self.ws_get_snapshot()
        res["snapshot"] = snap
        self._app.push_waystone_update(snap)
        return res

    def ws_set_filter(self, min_mods: int = 0, safe_only: bool = False, corrupted_only: bool = False) -> dict[str, Any]:
        self._app.waystone_grid.set_filter(
            min_mods=int(min_mods or 0),
            safe_only=bool(safe_only),
            corrupted_only=bool(corrupted_only),
        )
        snap = self.ws_get_snapshot()
        self._app.push_waystone_update(snap)
        return {"ok": True, "snapshot": snap}

    def ws_load_demo(self, grid_mode: str = "stash12") -> dict[str, Any]:
        self._app.bag_overlay_panel = "waystone_mods"
        if self._app.bag.scan_mode_active:
            self._app.bag.scan_mode_active = False
        self._app.waystone_grid.load_demo_waystones(mode=str(grid_mode or "stash12"))
        snap = self.ws_get_snapshot()
        if not self._app.bag_visible:
            self._app.set_bag_visible(True)
        else:
            self._app.push_waystone_update(snap)
        return {"ok": True, "snapshot": snap}

    def ws_clear(self) -> dict[str, Any]:
        self._app.waystone_grid.clear()
        snap = self.ws_get_snapshot()
        self._app.push_waystone_update(snap)
        return {"ok": True, "snapshot": snap}

    def ws_show_overlay(self, auto_demo: bool = False) -> dict[str, Any]:
        self._app.bag_overlay_panel = "waystone_mods"
        if self._app.bag.scan_mode_active:
            self._app.bag.scan_mode_active = False
        if auto_demo and not self._app.waystone_grid.all_cells:
            self._app.waystone_grid.load_demo_waystones(mode="stash12")
        self._app.set_bag_visible(True)
        snap = self.ws_get_snapshot()
        self._app._push_bag_js("onPanelModeChanged", {"panel_mode": "waystone_mods", "bag": self.bag_get_snapshot(), "waystone": snap})
        return {"ok": True, "visible": True, "snapshot": snap}

    def ws_hide_overlay(self) -> dict[str, Any]:
        self._app.set_bag_visible(False)
        return {"ok": True, "visible": False}

    def ws_toggle_calibrate(self) -> dict[str, Any]:
        next_cal = not self._app.hollow_grid.is_calibrating
        self._app.set_bag_calibrating(next_cal)
        snap = self.ws_get_snapshot()
        self._app.push_waystone_update(snap)
        return {"ok": True, "calibrating": self._app.hollow_grid.is_calibrating, "snapshot": snap}

    def ws_reset_rect(self) -> dict[str, Any]:
        _, _, mw, mh = get_window_monitor_rect(self._app.last_game_hwnd)
        cur_mode = self._app.waystone_grid.grid_mode if self._app.bag_overlay_panel == "waystone_mods" else self._app.bag.mode
        cfg_key = "bag_grid_rect" if cur_mode == "bag" else "stash_grid_rect"
        self._app.cfg.update({cfg_key: []})
        self._app.bag.get_rect(mw, mh, mode=cur_mode)
        if self._app.bag_visible:
            self._app._sync_bag_positions_and_grid()
        snap = self.ws_get_snapshot()
        self._app.push_waystone_update(snap)
        return {"ok": True, "snapshot": snap}

    def ws_open_settings(self) -> dict[str, Any]:
        self._app.show_window("settings")
        return {"ok": True}

    def bag_set_visible(self, visible: bool) -> dict[str, Any]:
        self._app.set_bag_visible(bool(visible))
        return {"ok": True, "visible": bool(visible), "snapshot": self.bag_get_snapshot()}

    def bag_toggle_scan_mode(self) -> dict[str, Any]:
        self._app.bag.scan_mode_active = not self._app.bag.scan_mode_active
        if self._app.bag.scan_mode_active:
            self._app.bag.status_hint = "扫包监听已开启（仅 PoE2 前台生效）：悬停下方框内物品按 Ctrl+C 秒贴价，不抢焦点！"
            if self._app.hollow_grid.is_calibrating:
                self._app.set_bag_calibrating(False)
        else:
            self._app.bag.status_hint = "扫包已暂停。"
        snap = self.bag_get_snapshot()
        self._app.push_bag_update(snap)
        return {"ok": True, "scan_mode_active": self._app.bag.scan_mode_active, "snapshot": snap}

    def bag_set_mode(self, mode: str) -> dict[str, Any]:
        prev_panel = self._app.bag_overlay_panel
        self._app.bag_overlay_panel = "valuation"
        self._app.bag.set_mode(str(mode or "bag"))
        if self._app.bag_visible:
            self._app._sync_bag_positions_and_grid()
        snap = self.bag_get_snapshot()
        self._app.push_bag_update(snap)
        if prev_panel != "valuation":
            self._app._push_bag_js("onPanelModeChanged", {"panel_mode": "valuation", "bag": snap, "waystone": self.ws_get_snapshot()})
        return {"ok": True, "mode": self._app.bag.mode, "snapshot": snap}

    def bag_set_calibrating(self, enabled: bool) -> dict[str, Any]:
        self._app.set_bag_calibrating(bool(enabled))
        return {"ok": True, "calibrating": self._app.hollow_grid.is_calibrating, "snapshot": self.bag_get_snapshot()}

    def bag_reset_rect(self) -> dict[str, Any]:
        _, _, mw, mh = get_window_monitor_rect(self._app.last_game_hwnd)
        cfg_key = "bag_grid_rect" if self._app.bag.mode == "bag" else "stash_grid_rect"
        self._app.cfg.update({cfg_key: []})
        self._app.bag.get_rect(mw, mh)
        if self._app.bag_visible:
            self._app._sync_bag_positions_and_grid()
        snap = self.bag_get_snapshot()
        self._app.push_bag_update(snap)
        return {"ok": True, "snapshot": snap}

    def bag_set_auto_hide(self, enabled: bool) -> dict[str, Any]:
        self._app.cfg.update({"bag_auto_hide_outside_game": bool(enabled)})
        hint = "已开启切出游戏自动隐藏浮层（切回 PoE2 秒显）。" if enabled else "已关闭切屏自动隐藏（浮层常驻屏幕最前）。"
        self._app.bag.status_hint = hint
        self._app.waystone_grid.status_hint = hint
        snap = self.bag_get_snapshot()
        self._app.push_bag_update(snap)
        self._app.push_waystone_update()
        return {"ok": True, "snapshot": snap}

    def bag_list_characters(self) -> dict[str, Any]:
        realm = self._app.cfg.get("realm") or "global"
        ck = (self._app.cfg.get("cn_poesessid") if realm == "cn" else self._app.cfg.get("global_poesessid")) or ""
        acct = (self._app.cfg.get("account_name_cn") if realm == "cn" else self._app.cfg.get("account_name_global")) or ""
        det = str((self._app.watcher.get_snapshot() or {}).get("detected_character") or "")
        return self._app.bag.list_poe2_characters(realm=realm, cookie=ck, account_name=acct, detected_char=det)

    def bag_select_character(self, char_name: str) -> dict[str, Any]:
        self._app.cfg.update({"bag_character_name": str(char_name or "").strip()})
        return self.bag_sync_official()

    def bag_sync_official(self) -> dict[str, Any]:
        realm = self._app.cfg.get("realm") or "global"
        ck = (self._app.cfg.get("cn_poesessid") if realm == "cn" else self._app.cfg.get("global_poesessid")) or ""
        acct = (self._app.cfg.get("account_name_cn") if realm == "cn" else self._app.cfg.get("account_name_global")) or ""
        char = str(self._app.cfg.get("bag_character_name") or "").strip()
        det = str((self._app.watcher.get_snapshot() or {}).get("detected_character") or "")
        res = self._app.bag.fetch_official_inventory(
            realm=realm,
            cookie=ck,
            account_name=acct,
            character_name=char,
            detected_char=det,
            market_snap=self._app.trade.market_snap,
            d2e=self._app._get_current_d2e(),
            d2c=self._app._get_current_d2c(),
        )
        if res.get("snapshot"):
            res["snapshot"]["calibrating"] = self._app.hollow_grid.is_calibrating
            self._app.push_bag_update(res["snapshot"])
        return res

    def bag_ai_scan_region(self) -> dict[str, Any]:
        """直接截取校准框内的游戏背包/仓库图像，调用 AI 识图 + 1.0 市价库并实时贴上镂空价签（零 API 依赖）。"""
        d2e = self._app._get_current_d2e()
        d2c = self._app._get_current_d2c()
        ml, mt, mw, mh = get_window_monitor_rect(self._app.last_game_hwnd)
        rx, ry, rw, rh = self._app.bag.get_rect(mw, mh)
        was_vis = self._app.bag_visible
        # 短暂隐藏镂空网格避免自拍
        self._app.hollow_grid.update_state(visible=False)
        time.sleep(0.08)
        try:
            raw_png, _, _ = capture_screen_region_png((ml + rx, mt + ry, ml + rx + rw, mt + ry + rh))
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(raw_png)).convert("RGB")
        except Exception as exc:
            if was_vis:
                self._app._sync_bag_positions_and_grid()
            return {"ok": False, "error": f"截取校准框画面失败：{str(exc)[:100]}"}
        if was_vis:
            self._app._sync_bag_positions_and_grid()

        res = scan_stash_screenshot(
            self._app.trade,
            image_pil=im,
            tab_name=f"AI 截框 · {self._app.bag.mode_label}",
            prefer_ai=True,
        )
        if not res.get("ok"):
            self._app.bag.status_hint = str(res.get("error") or "AI 截框估价失败")
            snap = self.bag_get_snapshot()
            self._app.push_bag_update(snap)
            return {**res, "snapshot": snap}

        # 同步入仓库估值台账 + 顺次贴入镂空网格方便总览
        ov = self._app.stash.ingest_visual_tab(res, d2e=d2e)
        self._app._push_js("onStashUpdated", ov)
        self._app.bag.cells.clear()
        self._app.bag.is_demo = False
        idx = 0
        for it in (res.get("items") or []):
            if idx >= self._app.bag.total_slots:
                break
            c = idx % self._app.bag.cols
            r = idx // self._app.bag.cols
            ex_v = float(it.get("total_exalted") or it.get("exalted") or 0.0)
            div_v = round(ex_v / max(20.0, d2e), 3)
            qty = int(it.get("quantity") or it.get("count") or 1)
            nm = str(it.get("name_cn") or it.get("name") or "物品")
            if div_v >= 0.95:
                plbl = f"{div_v:.1f}D" if abs(div_v - round(div_v)) >= 0.08 else f"{int(round(div_v))}D"
            elif ex_v >= 1.0:
                plbl = f"{int(round(ex_v))}E"
            else:
                plbl = "—"
            self._app.bag.put_cell(c, r, {
                "ok": True,
                "kind": "currency",
                "title_cn": f"{nm} ×{qty}" if qty > 1 else nm,
                "base_cn": nm,
                "short_badge": f"×{qty}" if qty > 1 else nm[:2],
                "price_ex": round(ex_v, 1),
                "price_div": div_v,
                "price_label": plbl,
                "buyout_num": re.sub(r"[^0-9.]", "", plbl) or "1",
                "action_tag": "爆" if div_v >= 0.45 else ("卖" if ex_v >= 2.0 else "留"),
                "is_jackpot": div_v >= 0.45,
                "highlight_tags": [f"AI 识图 ×{qty}", f"约 {plbl}"],
                "craft_advice": "来自 AI 截框估价（若需精确单格坐标与碑牌词缀评分，建议开启「扫包：开」悬停按 Ctrl+C）。",
            })
            idx += 1
        self._app.bag.last_source = f"AI 截框 ({self._app.bag.mode_label})"
        self._app.bag.status_hint = f"AI 截框识别 {len(res.get('items') or [])} 类物品，合计约 {res.get('total_divine', 0):.2f} D！"
        snap = self.bag_get_snapshot()
        self._app.push_bag_update(snap)
        return {"ok": True, "message": self._app.bag.status_hint, "snapshot": snap}

    def bag_load_demo(self) -> dict[str, Any]:
        snap = self._app.bag.load_demo_bag(d2e=self._app._get_current_d2e(), d2c=self._app._get_current_d2c())
        snap["calibrating"] = self._app.hollow_grid.is_calibrating
        self._app.push_bag_update(snap)
        return {"ok": True, "snapshot": snap}

    def bag_clear(self) -> dict[str, Any]:
        snap = self._app.bag.clear()
        snap["calibrating"] = self._app.hollow_grid.is_calibrating
        self._app.push_bag_update(snap)
        return {"ok": True, "snapshot": snap}

    def bag_step_f2(self) -> dict[str, Any]:
        res = self._app.bag.step_list_next()
        snap = self.bag_get_snapshot()
        res["snapshot"] = snap
        if res.get("ok") and res.get("clipboard_text"):
            set_clipboard_text(str(res["clipboard_text"]))
        self._app.push_bag_update(snap)
        if self._app.bag_window and self._app._bag_ready.is_set():
            try:
                data = json.dumps(res, ensure_ascii=False)
                self._app.bag_window.evaluate_js(f"window.PoE2BagOverlay && window.PoE2BagOverlay.onF2Step({data});")
            except Exception:
                pass
        return res

    def bag_open_guide(self) -> dict[str, Any]:
        self._app.show_window("stash")
        self._app._push_js("onOpenTabletGuide", {"guide": get_tablet_crafting_guide()})
        return {"ok": True}

    def get_tablet_guide(self) -> dict[str, Any]:
        return get_tablet_crafting_guide()

    def appraise_tablet_clipboard(self, raw_text: str = "") -> dict[str, Any]:
        txt = (raw_text or "").strip() or get_clipboard_text()
        if not txt:
            return {"ok": False, "error": "剪贴板为空，请先在游戏内对准碑牌或引路石按 Ctrl+C！"}
        res = appraise_tablet_or_waystone(txt, d2e=self._app._get_current_d2e(), d2c=self._app._get_current_d2c())
        if res.get("ok"):
            self._app.watcher.attach_map_context(res)
            self._app._on_map_log_update(self._app.watcher.get_snapshot())
        return res

    def set_window_mode(self, compact: bool) -> dict[str, Any]:
        self._app.set_compact_mode(bool(compact))
        return {"ok": True, "compact": bool(compact)}

    def toggle_maximize(self) -> dict[str, Any]:
        return self._app.toggle_maximize()

    def get_window_rect(self) -> dict[str, Any]:
        return self._app.get_window_rect_info()

    def set_window_rect(self, x: int, y: int, w: int, h: int) -> dict[str, Any]:
        return self._app.set_window_rect(int(round(x)), int(round(y)), int(round(w)), int(round(h)))

    def start_interactive_resize(self, edge: str) -> dict[str, Any]:
        return self._app.start_interactive_resize(str(edge or ""))

    def step_interactive_resize(self) -> dict[str, Any]:
        return self._app.step_interactive_resize()

    def end_interactive_resize(self) -> dict[str, Any]:
        return self._app.end_interactive_resize()

    def hide_overlay(self) -> dict[str, Any]:
        self._app.hide_to_game()
        return {"ok": True}

    def minimize_overlay(self) -> dict[str, Any]:
        if self._app.window:
            try:
                self._app.window.minimize()
            except Exception:
                pass
        return {"ok": True}

    def quit_app(self) -> dict[str, Any]:
        threading.Thread(target=self._app.shutdown, daemon=True).start()
        return {"ok": True}


class PoE2LabOverlayApp:
    def __init__(self):
        self.cfg = ConfigStore()
        self._migrate_dual_realm_paths()
        self.trade = TradeClient(self.cfg)
        self.market_search = MarketSearchEngine(self.cfg, self.trade)
        self.patches = PatchManager(self.cfg)
        self.filter_engine = OfflineFilterEngine(cfg=self.cfg, trade_client=self.trade, patch_manager=self.patches)
        self.price_patch = PricePatchEngine(self.cfg)
        self.farming = FarmingLedger(self.cfg)
        self.stash = StashValuationEngine(cfg=self.cfg)
        self.bag = BagValuationManager(self.cfg)
        self.waystone_grid = WaystoneGridManager(self.cfg)
        self.bag_overlay_panel: str = "valuation"  # "valuation" | "waystone_mods"
        self.hollow_grid = HollowGridOverlay(
            on_rect_changed=self._on_hollow_rect_changed,
            on_calibration_done=self._on_hollow_calibration_done,
        )
        self._bag_auto_hidden = False
        self._bag_seen_poe2_fg = False
        self.auth = AuthClient(self.cfg)
        self.cloud = CloudSyncClient(self.cfg, self.auth, self.stash, self.farming)
        self.cloud.active_hotfix_version = str(HOTFIX_INFO.get("hotfix_version") or HOTFIX_VERSION)
        self.updater = DesktopUpdater(
            self.cfg,
            active_hotfix_version=str(HOTFIX_INFO.get("hotfix_version") or HOTFIX_VERSION),
        )
        self.watcher = ClientLogWatcher(
            on_update=self._on_map_log_update,
            on_trade_whisper=self._on_new_trade_whisper,
        )
        self.hotkeys: HotkeyManager | None = None
        self.window = None
        self.popup_window = None
        self.hud_window = None
        self.snip_window = None
        self.drop_window = None
        self.bag_window = None
        self.market_window = None
        self.tray = None
        self.is_visible = True
        self.hud_visible = False
        self.bag_visible = False
        self.market_visible = False
        self.last_game_hwnd = 0
        self._overlay_hwnd = 0
        self._popup_hwnd = 0
        self._hud_hwnd = 0
        self._snip_hwnd = 0
        self._drop_hwnd = 0
        self._bag_hwnd = 0
        self._market_hwnd = 0
        self._popup_state: dict[str, Any] = {}
        self._pending_market_show: dict[str, Any] | None = None
        self._snip_raw_png: bytes = b""
        self._snip_rect: tuple[int, int, int, int] = (0, 0, 1920, 1080)
        self._stop_evt = threading.Event()
        self._ui_ready = threading.Event()
        self._popup_ready = threading.Event()
        self._hud_ready = threading.Event()
        self._snip_ready = threading.Event()
        self._drop_ready = threading.Event()
        self._bag_ready = threading.Event()
        self._market_ready = threading.Event()
        # v2.6.0 可缩放主窗口状态 + 后台自动刷价守护线程状态
        self._is_maximized: bool = False
        self._pre_max_rect: tuple[int, int, int, int] | None = None
        self._resize_ctx: dict[str, Any] | None = None
        self._resize_save_timer: threading.Timer | None = None
        self._patch_op_lock = threading.Lock()
        self._auto_sync_pending_after_exit: bool = False
        self._last_auto_sync_msg: str = ""
        self._last_auto_sync_at: str = ""
        self._auto_sync_running: bool = False
        self._was_poe2_running: bool = False
        self._cloud_push_timer: threading.Timer | None = None
        self._cloud_push_lock = threading.Lock()
        self._price_req_seq: int = 0
        self._price_req_lock = threading.Lock()

    def _migrate_dual_realm_paths(self) -> None:
        """启动一次性兼容迁移：将旧版单一 poe2_game_dir / client_txt_path 按服区特征自动归档到对应服槽位。"""
        active_realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        cur_gdir = str(self.cfg.get("poe2_game_dir") or "").strip()
        cur_log = str(self.cfg.get("client_txt_path") or "").strip()
        patch: dict[str, Any] = {}

        if cur_gdir and not is_likely_poe1_path(cur_gdir):
            det_g = classify_poe2_install_realm(cur_gdir)
            slot_r = det_g if det_g in ("cn", "global") else active_realm
            slot_k = f"poe2_game_dir_{slot_r}"
            if not str(self.cfg.get(slot_k) or "").strip():
                patch[slot_k] = cur_gdir

        if cur_log and not is_likely_poe1_path(cur_log):
            det_l = classify_client_txt_realm(cur_log)
            slot_r = det_l if det_l in ("cn", "global") else active_realm
            slot_k = f"client_txt_path_{slot_r}"
            if not str(self.cfg.get(slot_k) or "").strip():
                patch[slot_k] = cur_log

        if patch:
            self.cfg.update(patch)

    def _push_market_js(self, fn_name: str, payload: Any) -> None:
        """向已打开的 Alt+S 游戏内中文市集浮窗推送事件（同时兼容 window.PoE2MarketUI.* 与 window.*）。"""
        if not self.market_window or not self._market_ready.is_set():
            return
        try:
            data = json.dumps(payload, ensure_ascii=False)
            self.market_window.evaluate_js(
                f"(window.PoE2MarketUI && window.PoE2MarketUI.{fn_name}) "
                f"? window.PoE2MarketUI.{fn_name}({data}) "
                f": (window.{fn_name} && window.{fn_name}({data}));"
            )
        except Exception:
            pass

    def switch_realm(self, realm: str) -> dict[str, Any]:
        """原子化切换国际服 / 腾讯国服：
        1. 归档当前活跃游戏目录与日志到旧服槽位（目录归属不冲突时）；
        2. 读取或自动探测目标服游戏目录与 Client.txt（严禁错绑另一服客户端）；
        3. 原子更新 cfg 并同步切换 watcher / farming / stash 分服实例；
        4. 向主控台、透明刷图 HUD、背包浮层及 Alt+S 中文市集浮窗实时推送全量切服事件。
        """
        target_r = "cn" if str(realm or "").strip().lower() == "cn" else "global"
        old_r = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        cfg_patch: dict[str, Any] = {"realm": target_r}

        cur_gdir = str(self.cfg.get("poe2_game_dir") or "").strip()
        cur_log = str(self.cfg.get("client_txt_path") or "").strip()

        if old_r != target_r:
            if cur_gdir and not is_likely_poe1_path(cur_gdir):
                g_owner = classify_poe2_install_realm(cur_gdir)
                if g_owner in (old_r, "unknown"):
                    cfg_patch[f"poe2_game_dir_{old_r}"] = cur_gdir
                elif g_owner == target_r and not str(self.cfg.get(f"poe2_game_dir_{target_r}") or "").strip():
                    cfg_patch[f"poe2_game_dir_{target_r}"] = cur_gdir
            if cur_log and not is_likely_poe1_path(cur_log):
                l_owner = classify_client_txt_realm(cur_log)
                if l_owner in (old_r, "unknown"):
                    cfg_patch[f"client_txt_path_{old_r}"] = cur_log
                elif l_owner == target_r and not str(self.cfg.get(f"client_txt_path_{target_r}") or "").strip():
                    cfg_patch[f"client_txt_path_{target_r}"] = cur_log
        else:
            if cur_gdir and not str(self.cfg.get(f"poe2_game_dir_{target_r}") or "").strip():
                cfg_patch[f"poe2_game_dir_{target_r}"] = cur_gdir
            if cur_log and not str(self.cfg.get(f"client_txt_path_{target_r}") or "").strip():
                cfg_patch[f"client_txt_path_{target_r}"] = cur_log

        # 解析目标服游戏目录：槽位优先 -> 本机同服自动探测
        new_gdir = str(cfg_patch.get(f"poe2_game_dir_{target_r}") or self.cfg.get(f"poe2_game_dir_{target_r}") or "").strip()
        if new_gdir and (not Path(new_gdir).is_dir() or is_likely_poe1_path(new_gdir)):
            new_gdir = ""
        if not new_gdir:
            det_dir = detect_game_dir_for_realm(target_r)
            if det_dir:
                new_gdir = det_dir

        # 解析目标服 Client.txt：槽位优先 -> 结合目标 game_dir 自动探测（严禁错绑另一服日志）
        new_log = str(cfg_patch.get(f"client_txt_path_{target_r}") or self.cfg.get(f"client_txt_path_{target_r}") or "").strip()
        if new_log and (not Path(new_log).is_file() or is_likely_poe1_path(new_log)):
            new_log = ""
        if not new_log:
            extra_dirs = [new_gdir] if new_gdir else []
            cands = detect_client_txt_paths(extra_dirs=extra_dirs, prefer_realm=target_r)
            norm_gdir = new_gdir.replace("/", "\\").rstrip("\\").lower() if new_gdir else ""
            for cand in cands:
                c_owner = classify_client_txt_realm(cand)
                cand_norm = cand.replace("/", "\\").lower()
                if c_owner == target_r or (c_owner == "unknown" and norm_gdir and cand_norm.startswith(norm_gdir + "\\")):
                    new_log = cand
                    break

        cfg_patch["poe2_game_dir"] = new_gdir
        cfg_patch[f"poe2_game_dir_{target_r}"] = new_gdir
        cfg_patch["client_txt_path"] = new_log
        cfg_patch[f"client_txt_path_{target_r}"] = new_log
        updated = self.cfg.update(cfg_patch)

        # 原子切换本地日志监听、刷图账本与仓库估值账本
        maps_snap = self.watcher.set_path(new_log, prefer_realm=target_r)
        self.farming.set_realm(target_r, map_snap=maps_snap, d2e=self._get_current_d2e())
        farming_summary = self.get_farming_summary()
        stash_ov = self.stash.set_realm(target_r)
        patches_ov = self.patches.get_overview()

        # 实时推送全量切服通知（主控台 + HUD + 背包浮层 + Alt+S 市集浮窗）
        realm_payload = {
            "realm": target_r,
            "league": (updated.get("cn_league") if target_r == "cn" else updated.get("global_league")) or "",
            "config": updated,
            "patches": patches_ov,
            "stash": stash_ov,
            "farming": farming_summary,
            "maps": maps_snap,
        }
        self._push_js("onRealmChanged", realm_payload)
        self._push_js("onPatchesUpdated", patches_ov)
        self._push_js("onStashUpdated", stash_ov)
        self._push_js("onFarmingUpdated", farming_summary)
        self._push_js("onMapSnapshot", maps_snap)
        self.push_hud_update()
        if self.bag_visible:
            self.push_bag_update()
            self.push_waystone_update()
        elif self.bag_window and self._bag_ready.is_set():
            self._push_bag_js("onWaystoneUpdate", self._build_ws_snapshot_for_ui())
        self._push_market_js("onRealmChanged", {
            "realm": target_r,
            "league": realm_payload["league"],
            "config": updated,
        })

        return {
            "ok": True,
            "realm": target_r,
            "config": updated,
            "patches": patches_ov,
            "stash": stash_ov,
            "farming": farming_summary,
            "maps": maps_snap,
        }

    def schedule_cloud_vault_auto_push(self, reason: str = "patch_options", delay: float = 2.2) -> None:
        """修改补丁开关/BD 定制后，本地已即时落盘；若用户已登录账号，则防抖静默备份至云端保险库。"""
        logged_in = bool(str(self.cfg.get("auth_token") or "").strip())
        if not logged_in:
            self._push_js("onPatchSyncMeta", {
                "local_saved": True,
                "cloud_synced": False,
                "cloud_syncing": False,
                "logged_in": False,
                "cloud_last_sync": "",
                "reason": reason,
            })
            return

        self._push_js("onPatchSyncMeta", {
            "local_saved": True,
            "cloud_synced": False,
            "cloud_syncing": True,
            "logged_in": True,
            "cloud_last_sync": str(self.cfg.get("cloud_last_sync") or ""),
            "reason": reason,
        })

        def _do_push() -> None:
            try:
                if not str(self.cfg.get("auth_token") or "").strip():
                    return
                res = self.cloud.push_vault()
                self._push_js("onPatchSyncMeta", {
                    "local_saved": True,
                    "cloud_synced": bool(res.get("ok")),
                    "cloud_syncing": False,
                    "logged_in": not bool(res.get("needs_login")),
                    "cloud_last_sync": str(res.get("synced_at") or self.cfg.get("cloud_last_sync") or ""),
                    "error": "" if res.get("ok") else str(res.get("error") or ""),
                    "reason": reason,
                })
            except Exception:
                pass

        with self._cloud_push_lock:
            if self._cloud_push_timer is not None:
                try:
                    self._cloud_push_timer.cancel()
                except Exception:
                    pass
            t = threading.Timer(max(0.2, float(delay)), _do_push)
            t.daemon = True
            self._cloud_push_timer = t
            t.start()

    def _get_current_d2e(self) -> float:
        d2e, _ = self.trade.get_effective_rates(is_cn=(self.cfg.get("realm") == "cn"))
        return float(d2e)

    def _get_current_d2c(self) -> float:
        _, d2c = self.trade.get_effective_rates(is_cn=(self.cfg.get("realm") == "cn"))
        return float(d2c)

    def get_farming_summary(self) -> dict[str, Any]:
        return self.farming.build_hud_summary(self.watcher.get_snapshot(), d2e=self._get_current_d2e())

    def build_hud_payload(self) -> dict[str, Any]:
        return {
            "maps": self.watcher.get_snapshot(),
            "ledger": self.get_farming_summary(),
            "fields": self.cfg.get("hud_fields") or {},
            "layout": self.cfg.get("hud_layout") or "horizontal",
            "locked": bool(self.cfg.get("hud_locked", False)),
            "opacity": float(self.cfg.get("hud_opacity") or 0.84),
            "visible": bool(self.hud_visible),
        }

    def _get_named_hwnd(self, cached_attr: str, title: str) -> int:
        cur = getattr(self, cached_attr, 0)
        if cur and user32.IsWindow(cur):
            return cur
        hwnd = int(user32.FindWindowW(None, title) or 0)
        if hwnd:
            setattr(self, cached_attr, hwnd)
        return hwnd

    def _get_hud_hwnd(self) -> int:
        return self._get_named_hwnd("_hud_hwnd", HUD_WINDOW_TITLE)

    def _get_snip_hwnd(self) -> int:
        return self._get_named_hwnd("_snip_hwnd", SNIP_WINDOW_TITLE)

    def _get_drop_hwnd(self) -> int:
        return self._get_named_hwnd("_drop_hwnd", DROP_WINDOW_TITLE)

    def _get_bag_hwnd(self) -> int:
        return self._get_named_hwnd("_bag_hwnd", BAG_WINDOW_TITLE)

    def _get_market_hwnd(self) -> int:
        return self._get_named_hwnd("_market_hwnd", MARKET_WINDOW_TITLE)

    def show_market_overlay(self, prefill_params: dict[str, Any] | None = None, auto_search: bool = False) -> None:
        """呼出游戏内中文市集搜索浮窗（Alt+S / 按钮 / Ctrl+D 浮窗联动），居中于当前活动显示器并置顶。"""
        if not self.market_window:
            return
        try:
            self.market_window.show()
            self.market_visible = True
            mhwnd = self._get_market_hwnd()
            if not mhwnd:
                for _ in range(8):
                    time.sleep(0.04)
                    mhwnd = self._get_market_hwnd()
                    if mhwnd:
                        break
            if mhwnd:
                # 在当前游戏或鼠标所在的显示器可用区安全居中
                target_hwnd = self.last_game_hwnd if (self.last_game_hwnd and user32.IsWindow(self.last_game_hwnd)) else 0
                wl, wt, ww, wh = _get_primary_work_area(target_hwnd)
                want_w = max(840, min(int(self.cfg.get("market_width") or 1160), max(840, ww - 36)))
                want_h = max(520, min(int(self.cfg.get("market_height") or 760), max(520, wh - 36)))
                mx = wl + max(0, (ww - want_w) // 2)
                my = wt + max(0, (wh - want_h) // 2)
                op = max(0.55, min(1.0, float(self.cfg.get("market_opacity") or 0.96)))
                user32.MoveWindow(mhwnd, int(mx), int(my), int(want_w), int(want_h), True)
                set_window_opacity(mhwnd, op, tool_window=False)
                force_bring_overlay_front(mhwnd, always_on_top=True)
            hk_lbl = str((self.cfg.get("hotkeys") or {}).get("market_search") or "Alt+S")
            payload = {
                "hotkey": hk_lbl,
                "prefill_params": prefill_params if isinstance(prefill_params, dict) else None,
                "auto_search": bool(auto_search),
            }
            if self._market_ready.is_set():
                data = json.dumps(payload, ensure_ascii=False)
                self.market_window.evaluate_js(f"window.onMarketOverlayShown && window.onMarketOverlayShown({data});")
            else:
                self._pending_market_show = payload
        except Exception:
            pass

    def hide_market_overlay(self, refocus_game: bool = True) -> None:
        if self.market_window:
            try:
                self.market_window.hide()
            except Exception:
                pass
        self.market_visible = False
        if refocus_game:
            target = self.last_game_hwnd if (self.last_game_hwnd and is_poe2_window(self.last_game_hwnd)) else find_poe2_window()
            if target:
                self.last_game_hwnd = target
                time.sleep(0.03)
                focus_window(target)

    def toggle_market_overlay(self) -> None:
        mhwnd = self._get_market_hwnd()
        vis = bool(mhwnd and user32.IsWindowVisible(mhwnd)) if mhwnd else self.market_visible
        fg_hwnd, _ = get_foreground_window_info()
        if vis and mhwnd and fg_hwnd == mhwnd:
            self.hide_market_overlay(refocus_game=True)
        else:
            self.show_market_overlay()

    def resize_market_drag(self, direction: str, dx: int, dy: int) -> dict[str, Any]:
        mhwnd = self._get_market_hwnd()
        if not mhwnd or not user32.IsWindow(mhwnd):
            return {"ok": False}
        rect = get_window_rect(mhwnd)
        if not rect:
            return {"ok": False}
        sx, sy, sw, sh = rect
        nx, ny, nw, nh = sx, sy, sw, sh
        d = str(direction or "").lower()
        if "e" in d:
            nw = max(840, sw + dx)
        if "s" in d:
            nh = max(520, sh + dy)
        if "w" in d:
            nw = max(840, sw - dx)
            nx = sx + (sw - nw)
        if "n" in d:
            nh = max(520, sh - dy)
            ny = sy + (sh - nh)
        user32.SetWindowPos(mhwnd, 0, int(nx), int(ny), int(nw), int(nh), SWP_NOZORDER | SWP_NOACTIVATE)
        self.cfg.update({"market_width": int(nw), "market_height": int(nh)})
        return {"ok": True, "w": int(nw), "h": int(nh)}

    def _push_bag_js(self, fn_name: str, payload: Any) -> None:
        if not self.bag_window or not self._bag_ready.is_set():
            return
        try:
            data = json.dumps(payload, ensure_ascii=False)
            self.bag_window.evaluate_js(f"window.PoE2BagOverlay && window.PoE2BagOverlay.{fn_name}({data});")
        except Exception:
            pass

    def _build_ws_snapshot_for_ui(self) -> dict[str, Any]:
        snap = self.waystone_grid.get_snapshot()
        snap["calibrating"] = self.hollow_grid.is_calibrating
        snap["auto_hide_outside_game"] = bool(self.cfg.get("bag_auto_hide_outside_game", True))
        snap["panel_mode"] = self.bag_overlay_panel
        snap["has_poesessid"] = bool(str(self.cfg.get("global_poesessid") or "").strip())
        return snap

    def _on_hollow_rect_changed(self, new_rect: list[int]) -> None:
        ml, mt, _, _ = get_window_monitor_rect(self.last_game_hwnd)
        rel = [new_rect[0] - ml, new_rect[1] - mt, new_rect[2], new_rect[3]]
        active_grid_mode = self.waystone_grid.grid_mode if self.bag_overlay_panel == "waystone_mods" else self.bag.mode
        self.bag.set_rect(rel, mode=active_grid_mode)
        self._position_bag_bar_above_grid(new_rect)
        if self.bag_overlay_panel == "waystone_mods":
            self.push_waystone_update()
        else:
            self.push_bag_update()

    def _on_hollow_calibration_done(self) -> None:
        if self.bag_overlay_panel == "waystone_mods":
            self.waystone_grid.status_hint = "框位校准已保存并恢复硬件点击穿透！"
            self.push_waystone_update()
        else:
            self.bag.status_hint = "框位校准已保存并恢复硬件点击穿透！"
            self.push_bag_update()

    def _position_bag_bar_above_grid(self, abs_grid_rect: list[int]) -> None:
        bhwnd = self._get_bag_hwnd()
        if not bhwnd:
            return
        ml, mt, mw, mh = get_monitor_full_rect(abs_grid_rect[0] + abs_grid_rect[2] // 2, abs_grid_rect[1] + abs_grid_rect[3] // 2)
        bar_w = max(696, min(mw - 16, abs_grid_rect[2] + 8))
        bar_h = 156
        bx = max(ml + 8, min(ml + mw - bar_w - 8, abs_grid_rect[0] + (abs_grid_rect[2] - bar_w) // 2))
        by = abs_grid_rect[1] - bar_h - 6
        if by < mt + 6:
            by = min(mt + mh - bar_h - 6, abs_grid_rect[1] + abs_grid_rect[3] + 6)
        position_floating_window(bhwnd, bx, by, bar_w, bar_h, opacity=0.95, clickthrough=False, activate=False)

    def _sync_bag_positions_and_grid(self, snap: dict[str, Any] | None = None) -> None:
        ml, mt, mw, mh = get_window_monitor_rect(self.last_game_hwnd)
        show_now = bool(self.bag_visible and not self._bag_auto_hidden)

        if self.bag_overlay_panel == "waystone_mods":
            ws = snap if (isinstance(snap, dict) and snap.get("panel_mode") == "waystone_mods") else self.waystone_grid.get_snapshot()
            ws_mode = str(ws.get("grid_mode") or "stash12")
            rx, ry, rw, rh = self.bag.get_rect(mw, mh, mode=ws_mode)
            abs_rect = [ml + rx, mt + ry, rw, rh]
            self.hollow_grid.update_state(
                visible=show_now,
                rect=abs_rect,
                cols=int(ws.get("cols") or 12),
                rows=int(ws.get("rows") or 12),
                cells=ws.get("cells") or {},
                active_key="",
                scan_mode_active=False,
                is_demo=bool(ws.get("is_demo")),
                mode_label=str(ws.get("mode_label") or "引路石仓库 12×12"),
                display_mode="waystone_mods",
                ws_filter_active=bool(ws.get("filter_active")),
            )
            if show_now:
                self._position_bag_bar_above_grid(abs_rect)
            return

        s = snap if (isinstance(snap, dict) and snap.get("panel_mode") != "waystone_mods") else self.bag.get_snapshot(d2e=self._get_current_d2e(), d2c=self._get_current_d2c())
        rx, ry, rw, rh = self.bag.get_rect(mw, mh)
        abs_rect = [ml + rx, mt + ry, rw, rh]
        self.hollow_grid.update_state(
            visible=show_now,
            rect=abs_rect,
            cols=int(s.get("cols") or 12),
            rows=int(s.get("rows") or 5),
            cells=s.get("cells") or {},
            active_key=str(s.get("active_list_key") or ""),
            scan_mode_active=bool(s.get("scan_mode_active")),
            is_demo=bool(s.get("is_demo")),
            mode_label=str(s.get("mode_label") or "背包 12×5"),
            display_mode="valuation",
            ws_filter_active=False,
        )
        if show_now:
            self._position_bag_bar_above_grid(abs_rect)

    def set_bag_calibrating(self, enabled: bool) -> None:
        if enabled and not self.bag_visible:
            self.set_bag_visible(True)
        self._bag_auto_hidden = False
        self.hollow_grid.update_state(calibrating=bool(enabled))
        if self.bag_overlay_panel == "waystone_mods":
            self.push_waystone_update()
        else:
            self.push_bag_update()

    def push_waystone_update(self, ws_snap: dict[str, Any] | None = None) -> None:
        ws = ws_snap or self._build_ws_snapshot_for_ui()
        ws["calibrating"] = self.hollow_grid.is_calibrating
        ws["panel_mode"] = self.bag_overlay_panel
        if self.bag_overlay_panel == "waystone_mods":
            self._sync_bag_positions_and_grid(ws)
        self._push_bag_js("onWaystoneUpdate", ws)

    def push_bag_update(self, snap: dict[str, Any] | None = None) -> None:
        s = snap or self.bag.get_snapshot(d2e=self._get_current_d2e(), d2c=self._get_current_d2c())
        s["calibrating"] = self.hollow_grid.is_calibrating
        s["panel_mode"] = self.bag_overlay_panel
        s["realm"] = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        self._push_js("onBagUpdated", s)
        if self.bag_overlay_panel == "valuation":
            self._sync_bag_positions_and_grid(s)
        self._push_bag_js("onBagUpdate", s)

    def set_bag_visible(self, visible: bool) -> None:
        self.bag_visible = bool(visible)
        self._bag_auto_hidden = False
        if not self.bag_visible:
            # 关闭浮层时自动停止扫包与校准，彻底杜绝后台悄悄一直扫包！
            self.bag.scan_mode_active = False
            self.hollow_grid.update_state(visible=False, calibrating=False, scan_mode_active=False)
            if self.bag_window:
                try:
                    self.bag_window.hide()
                except Exception:
                    pass
            return
        if is_poe2_foreground():
            self._bag_seen_poe2_fg = True
        if not self.bag_window:
            self._sync_bag_positions_and_grid()
            return
        try:
            self.bag_window.show()
            for _ in range(6):
                if self._get_bag_hwnd():
                    break
                time.sleep(0.04)
            if self.bag_overlay_panel == "waystone_mods":
                self.push_waystone_update()
                self._push_bag_js("onPanelModeChanged", {"panel_mode": "waystone_mods", "waystone": self._build_ws_snapshot_for_ui()})
            else:
                self.push_bag_update()
                self._push_bag_js("onWaystoneUpdate", self._build_ws_snapshot_for_ui())
        except Exception:
            pass

    def _foreground_bag_watcher_loop(self) -> None:
        """监听游戏前后台切换：开启「切屏自动隐藏」时，切去浏览器/微信自动藏起镂空浮层，切回 PoE2 秒显。"""
        while not self._stop_evt.is_set():
            time.sleep(0.35)
            try:
                if not self.bag_visible:
                    continue
                if not bool(self.cfg.get("bag_auto_hide_outside_game", True)):
                    if self._bag_auto_hidden:
                        self._bag_auto_hidden = False
                        if self.bag_window:
                            self.bag_window.show()
                        self._sync_bag_positions_and_grid()
                    continue
                # 校准模式或演示预览时不自动隐藏，方便在桌面调校
                in_demo_now = self.waystone_grid.is_demo if self.bag_overlay_panel == "waystone_mods" else self.bag.is_demo
                if self.hollow_grid.is_calibrating or in_demo_now:
                    continue
                fg_hwnd, fg_title = get_foreground_window_info()
                in_poe2 = is_poe2_window(fg_hwnd)
                in_own = bool(fg_title and ("流放实验室" in fg_title or "poe2 lab" in fg_title.lower()))
                if in_poe2:
                    self.last_game_hwnd = fg_hwnd
                    self._bag_seen_poe2_fg = True
                    if self._bag_auto_hidden:
                        self._bag_auto_hidden = False
                        if self.bag_window:
                            self.bag_window.show()
                        self._sync_bag_positions_and_grid()
                elif not in_own and self._bag_seen_poe2_fg and not self._bag_auto_hidden:
                    self._bag_auto_hidden = True
                    self.hollow_grid.update_state(visible=False)
                    if self.bag_window:
                        try:
                            self.bag_window.hide()
                        except Exception:
                            pass
            except Exception:
                pass

    def _on_map_log_update(self, snap: dict[str, Any]) -> None:
        self._push_js("onMapSnapshot", snap)
        self._push_js("onFarmingUpdated", self.farming.build_hud_summary(snap, d2e=self._get_current_d2e()))
        self.push_hud_update()

    def push_hud_update(self) -> None:
        if not self.hud_window or not self._hud_ready.is_set():
            return
        try:
            data = json.dumps(self.build_hud_payload(), ensure_ascii=False)
            self.hud_window.evaluate_js(f"window.PoE2MapHUD && window.PoE2MapHUD.onHudUpdate({data});")
        except Exception:
            pass

    def apply_hud_appearance(self) -> None:
        if not self.hud_window:
            return
        hhwnd = self._get_hud_hwnd()
        layout = self.cfg.get("hud_layout") or "horizontal"
        w, h = (248, 360) if layout == "vertical" else (590, 114)
        pos = self.cfg.get("hud_pos") or [24, 96]
        px = int(pos[0]) if isinstance(pos, list) and len(pos) >= 2 else 24
        py = int(pos[1]) if isinstance(pos, list) and len(pos) >= 2 else 96
        if hhwnd and self.hud_visible:
            position_floating_window(
                hhwnd,
                px,
                py,
                w,
                h,
                opacity=float(self.cfg.get("hud_opacity") or 0.84),
                clickthrough=bool(self.cfg.get("hud_locked", False)),
                activate=False,
            )

    def set_hud_visible(self, visible: bool) -> None:
        self.hud_visible = bool(visible)
        self.cfg.update({"hud_visible": self.hud_visible})
        if not self.hud_window:
            return
        try:
            if self.hud_visible:
                self.hud_window.show()
                for _ in range(6):
                    if self._get_hud_hwnd():
                        break
                    time.sleep(0.04)
                self.apply_hud_appearance()
                self.push_hud_update()
            else:
                self.hud_window.hide()
        except Exception:
            pass

    def start_snip_flow(self) -> None:
        """Alt+X 触发全屏冻屏暗金框选截图识装流程。"""
        if not self.snip_window:
            return
        try:
            mx, my = get_cursor_pos()
            left, top, sw, sh = get_monitor_full_rect(mx, my)
            self._snip_rect = (left, top, sw, sh)
            png_bytes, iw, ih = capture_screen_region_png((left, top, left + sw, top + sh))
            self._snip_raw_png = png_bytes
            data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
            self.snip_window.show()
            shwnd = self._get_snip_hwnd()
            if not shwnd:
                for _ in range(8):
                    time.sleep(0.04)
                    shwnd = self._get_snip_hwnd()
                    if shwnd:
                        break
            if shwnd:
                position_floating_window(shwnd, left, top, sw, sh, opacity=1.0, clickthrough=False, activate=True)
            payload = json.dumps({"data_url": data_url, "width": iw, "height": ih}, ensure_ascii=False)
            self.snip_window.evaluate_js(f"window.PoE2SnipUI && window.PoE2SnipUI.loadCapture({payload});")
        except Exception as exc:
            self._push_js("onHotkeyNotice", {"ok": False, "message": f"启动框选截图失败：{str(exc)[:100]}"})

    def hide_snip(self, refocus_game: bool = False) -> None:
        if self.snip_window:
            try:
                self.snip_window.hide()
            except Exception:
                pass
        if refocus_game:
            target = self.last_game_hwnd if (self.last_game_hwnd and is_poe2_window(self.last_game_hwnd)) else find_poe2_window()
            if target:
                focus_window(target)

    def finish_snip_flow(self, x: int, y: int, w: int, h: int) -> None:
        """裁切用户框选区域 → 识图查价 → 在框选旁边弹出透明查价窗（支持一键传送藏身处）。"""
        self.hide_snip(refocus_game=False)
        if not self._snip_raw_png:
            return
        try:
            import io
            from PIL import Image

            im = Image.open(io.BytesIO(self._snip_raw_png)).convert("RGB")
            x1 = max(0, min(im.width - 10, x))
            y1 = max(0, min(im.height - 10, y))
            x2 = max(x1 + 10, min(im.width, x1 + w))
            y2 = max(y1 + 10, min(im.height, y1 + h))
            crop = im.crop((x1, y1, x2, y2))
            buf = io.BytesIO()
            crop.save(buf, format="PNG")
            crop_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

            left, top, _, _ = self._snip_rect
            pop_x, pop_y = left + x2, top + y1
            auto_hide = bool(self.cfg.get("popup_auto_hide", True))
            loading_payload = {"mode": "snip", "auto_hide": auto_hide}
            self._popup_state = {"loading": loading_payload, "result": None}
            if self.popup_window:
                self.show_popup_at(pop_x, pop_y)
                self._push_popup_js("onPopupLoading", loading_payload)
            self._push_js("onPriceLoading", {"mode": "snip"})

            res = analyze_item_screenshot(crop_url, self.cfg, self.trade, prefer_ai=True, fetch_live_trade=True)
            res["trigger_mode"] = "snip"
            res["_auto_hide"] = auto_hide
            self._popup_state = {"loading": None, "result": res}
            if self.popup_window:
                self._push_popup_js("onPopupResult", res)
            self._push_js("onPriceResult", res)
        except Exception as exc:
            err_p = {"ok": False, "error": f"截图查价异常：{str(exc)[:140]}"}
            if self.popup_window:
                self._push_popup_js("onPopupResult", err_p)
            self._push_js("onPriceResult", err_p)

    def run_ground_scan_flow(self) -> None:
        """Alt+G 触发地面掉落全屏 OCR 估价浮窗。"""
        if not self.drop_window:
            return
        try:
            mx, my = get_cursor_pos()
            left, top, sw, sh = get_monitor_full_rect(mx, my)
            # 截屏前若掉落窗本身显示则先隐藏，防自拍
            try:
                self.drop_window.hide()
                time.sleep(0.08)
            except Exception:
                pass
            raw_png, _, _ = capture_screen_region_png((left, top, left + sw, top + sh))
            self.drop_window.show()
            dhwnd = self._get_drop_hwnd()
            if not dhwnd:
                for _ in range(6):
                    time.sleep(0.04)
                    dhwnd = self._get_drop_hwnd()
                    if dhwnd:
                        break
            if dhwnd:
                position_floating_window(dhwnd, left + sw - 436, top + 64, 412, 460, opacity=0.92, clickthrough=False, activate=False)
            if self._drop_ready.is_set():
                self.drop_window.evaluate_js("window.PoE2DropUI && window.PoE2DropUI.onLoading();")

            import io
            from PIL import Image
            pil_img = Image.open(io.BytesIO(raw_png)).convert("RGB")
            res = scan_ground_drops(self.trade, image_pil=pil_img)
            if self._drop_ready.is_set():
                payload = json.dumps(res, ensure_ascii=False)
                self.drop_window.evaluate_js(f"window.PoE2DropUI && window.PoE2DropUI.onResult({payload});")
        except Exception as exc:
            if self._drop_ready.is_set():
                payload = json.dumps({"ok": False, "error": str(exc)[:140]}, ensure_ascii=False)
                self.drop_window.evaluate_js(f"window.PoE2DropUI && window.PoE2DropUI.onResult({payload});")

    def hide_drop_overlay(self, refocus_game: bool = True) -> None:
        if self.drop_window:
            try:
                self.drop_window.hide()
            except Exception:
                pass
        if refocus_game:
            target = self.last_game_hwnd if (self.last_game_hwnd and is_poe2_window(self.last_game_hwnd)) else find_poe2_window()
            if target:
                focus_window(target)

    def _get_overlay_hwnd(self) -> int:
        if self._overlay_hwnd and user32.IsWindow(self._overlay_hwnd):
            return self._overlay_hwnd
        hwnd = int(user32.FindWindowW(None, OVERLAY_WINDOW_TITLE) or 0)
        if hwnd:
            self._overlay_hwnd = hwnd
        return hwnd

    def _get_popup_hwnd(self) -> int:
        if self._popup_hwnd and user32.IsWindow(self._popup_hwnd):
            return self._popup_hwnd
        hwnd = int(user32.FindWindowW(None, POPUP_WINDOW_TITLE) or 0)
        if hwnd:
            self._popup_hwnd = hwnd
        return hwnd

    def _push_popup_js(self, fn_name: str, payload: Any) -> None:
        if not self.popup_window or not self._popup_ready.is_set():
            return
        try:
            data = json.dumps(payload, ensure_ascii=False)
            self.popup_window.evaluate_js(f"window.PoE2PopupHUD && window.PoE2PopupHUD.{fn_name}({data});")
        except Exception:
            pass

    def show_popup_at(self, mx: int, my: int) -> None:
        if not self.popup_window:
            return
        try:
            self.popup_window.show()
            phwnd = self._get_popup_hwnd()
            if not phwnd:
                for _ in range(8):
                    time.sleep(0.04)
                    phwnd = self._get_popup_hwnd()
                    if phwnd:
                        break
            if phwnd:
                opacity = float(self.cfg.get("popup_opacity") or 0.91)
                show_popup_near_cursor(phwnd, mx, my, opacity=opacity)
        except Exception:
            pass

    def hide_popup(self, refocus_game: bool = True) -> None:
        if self.popup_window:
            try:
                self.popup_window.hide()
            except Exception:
                pass
        if refocus_game:
            target = self.last_game_hwnd if (self.last_game_hwnd and is_poe2_window(self.last_game_hwnd)) else find_poe2_window()
            if target:
                self.last_game_hwnd = target
                time.sleep(0.03)
                focus_window(target)

    def _next_price_req_seq(self) -> int:
        with self._price_req_lock:
            self._price_req_seq += 1
            return self._price_req_seq

    def _run_popup_price_flow(self, raw_text: str, mode: str, mx: int, my: int, fetch_live: bool = True) -> None:
        seq = self._next_price_req_seq()
        auto_hide = bool(self.cfg.get("popup_auto_hide", True))
        # <10ms 秒开：先立即本地解析装备、伪词缀与快捷芯片，让浮窗瞬间出现词缀列表，仅在挂单区展示骨架加载！
        preview = None
        if hasattr(self.trade, "quick_parse_preview"):
            try:
                pv = self.trade.quick_parse_preview(raw_text)
                if isinstance(pv, dict) and pv.get("ok"):
                    pv["trigger_mode"] = mode
                    pv["_auto_hide"] = auto_hide
                    pv["_req_seq"] = seq
                    preview = pv
            except Exception:
                preview = None
        loading_payload = {"mode": mode, "auto_hide": auto_hide, "_req_seq": seq}
        self._popup_state = {"loading": None if preview else loading_payload, "result": preview}
        self.show_popup_at(mx, my)
        if preview is not None:
            self._push_popup_js("onPopupResult", preview)
        else:
            self._push_popup_js("onPopupLoading", loading_payload)
        self._push_js("onPriceLoading", {"mode": mode, "_req_seq": seq})

        res = self.trade.price_check_item(raw_text, fetch_live_trade=fetch_live)
        with self._price_req_lock:
            if seq != self._price_req_seq:
                return
        res["trigger_mode"] = mode
        res["_auto_hide"] = auto_hide
        res["_req_seq"] = seq
        self._popup_state = {"loading": None, "result": res}
        self._push_popup_js("onPopupResult", res)
        self._push_js("onPriceResult", res)

    def _sync_hotkey_own_windows(self) -> None:
        """同步本助手所有悬浮工具窗与交互窗 HWND 给底层热键引擎，确保游戏外 100% 放行且浮窗内连续查价/开关丝滑。"""
        if not self.hotkeys:
            return
        try:
            floating = [
                h for h in (
                    self._get_popup_hwnd(),
                    self._get_hud_hwnd(),
                    self._get_bag_hwnd(),
                    self._get_drop_hwnd(),
                    self._get_snip_hwnd(),
                )
                if h
            ]
            ui = [
                h for h in (
                    self._get_overlay_hwnd(),
                    self._get_market_hwnd(),
                )
                if h
            ]
            self.hotkeys.set_own_windows(floating, ui)
        except Exception:
            pass

    def reanchor_hotkeys(self) -> dict[str, Any]:
        self._sync_hotkey_own_windows()
        if self.hotkeys:
            self.hotkeys.reanchor_now()
        diag = self.get_hotkey_diagnostics()
        self._push_js("onHotkeyDiagnostics", diag)
        return diag

    def get_hotkey_diagnostics(self) -> dict[str, Any]:
        self._sync_hotkey_own_windows()
        hk = self.hotkeys.get_status() if self.hotkeys else {"enabled": bool(self.cfg.get("hotkeys_enabled", True)), "ok_count": 0, "fail_count": 0, "items": [], "last_event": {}}
        hk["uipi"] = check_uipi_status()
        hk["auto_elevate_admin"] = bool(self.cfg.get("auto_elevate_admin", False))
        return hk

    def _on_new_trade_whisper(self, whisper: dict[str, Any]) -> None:
        """当 Client.txt 收到新交易密语时，实时推送给桌面端顶部交易快捷条。"""
        self._push_js("onTradeWhisper", whisper)

    def _push_js(self, fn_name: str, payload: Any) -> None:
        if not self.window or not self._ui_ready.is_set():
            return
        try:
            data = json.dumps(payload, ensure_ascii=False)
            self.window.evaluate_js(f"window.PoE2OverlayUI && window.PoE2OverlayUI.{fn_name}({data});")
        except Exception:
            pass

    def show_window(self, tab: str = "") -> None:
        if not self.window:
            return
        try:
            self.window.show()
            self.window.restore()
            self.is_visible = True
            ov_hwnd = self._get_overlay_hwnd()
            if ov_hwnd:
                force_bring_overlay_front(ov_hwnd, always_on_top=bool(self.cfg.get("always_on_top", True)))
            if tab:
                self._push_js("switchTab", tab)
        except Exception:
            pass

    def hide_to_game(self) -> None:
        if self.window:
            try:
                self.window.hide()
                self.is_visible = False
            except Exception:
                pass
        target = self.last_game_hwnd if (self.last_game_hwnd and is_poe2_window(self.last_game_hwnd)) else find_poe2_window()
        if target:
            self.last_game_hwnd = target
            time.sleep(0.04)
            focus_window(target)

    def _compute_full_window_size(self) -> tuple[int, int]:
        """计算完整工作台默认或持久化窗口尺寸，自动按当前屏幕可用工作区安全限幅。"""
        _, _, work_w, work_h = _get_primary_work_area(self._get_overlay_hwnd())
        max_w = max(680, work_w - 32)
        max_h = max(MIN_WIN_H, work_h - 32)
        raw_w = self.cfg.get("window_width")
        raw_h = self.cfg.get("window_height")
        try:
            sw = int(raw_w) if raw_w is not None else 0
            sh = int(raw_h) if raw_h is not None else 0
        except Exception:
            sw, sh = 0, 0
        if sw >= 680 and sh >= MIN_WIN_H:
            return max(680, min(sw, max_w)), max(MIN_WIN_H, min(sh, max_h))
        return min(DEFAULT_WIN_W, max(680, work_w - 40)), min(DEFAULT_WIN_H, max(MIN_WIN_H, work_h - 40))

    def _schedule_save_window_size(self, w: int, h: int) -> None:
        if bool(self.cfg.get("compact_mode", False)) or self._is_maximized:
            return
        if w < MIN_WIN_W or h < MIN_WIN_H:
            return
        if self._resize_save_timer is not None:
            try:
                self._resize_save_timer.cancel()
            except Exception:
                pass
        def _commit() -> None:
            try:
                if not bool(self.cfg.get("compact_mode", False)) and not self._is_maximized:
                    self.cfg.update({"window_width": int(w), "window_height": int(h)})
            except Exception:
                pass
        self._resize_save_timer = threading.Timer(0.45, _commit)
        self._resize_save_timer.daemon = True
        self._resize_save_timer.start()

    def _on_window_resized(self, width: int, height: int) -> None:
        try:
            self._schedule_save_window_size(int(width), int(height))
        except Exception:
            pass

    def get_window_rect_info(self) -> dict[str, Any]:
        hwnd = self._get_overlay_hwnd()
        rect = get_window_rect(hwnd) if hwnd else None
        if rect:
            return {"ok": True, "x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3], "maximized": bool(self._is_maximized)}
        w, h = self._compute_full_window_size()
        return {"ok": False, "x": 80, "y": 40, "w": w, "h": h, "maximized": bool(self._is_maximized)}

    def set_window_rect(self, x: int, y: int, w: int, h: int) -> dict[str, Any]:
        hwnd = self._get_overlay_hwnd()
        if not hwnd or not user32.IsWindow(hwnd):
            return {"ok": False}
        nw = max(MIN_WIN_W, int(w))
        nh = max(MIN_WIN_H, int(h))
        if self._is_maximized:
            self._is_maximized = False
            self._push_js("onWindowState", {"maximized": False})
        user32.SetWindowPos(hwnd, 0, int(x), int(y), nw, nh, SWP_NOZORDER | SWP_NOACTIVATE)
        self._schedule_save_window_size(nw, nh)
        return {"ok": True, "x": int(x), "y": int(y), "w": nw, "h": nh, "maximized": False}

    def toggle_maximize(self) -> dict[str, Any]:
        hwnd = self._get_overlay_hwnd()
        if not hwnd or not user32.IsWindow(hwnd):
            return {"ok": False, "maximized": bool(self._is_maximized)}
        if not self._is_maximized:
            cur = get_window_rect(hwnd)
            if cur and cur[2] >= MIN_WIN_W and cur[3] >= MIN_WIN_H:
                self._pre_max_rect = cur
            wl, wt, ww, wh = _get_primary_work_area(hwnd)
            user32.MoveWindow(hwnd, wl, wt, ww, wh, True)
            self._is_maximized = True
        else:
            if self._pre_max_rect:
                rx, ry, rw, rh = self._pre_max_rect
            else:
                wl, wt, ww, wh = _get_primary_work_area(hwnd)
                rw, rh = self._compute_full_window_size()
                rx = wl + max(0, (ww - rw) // 2)
                ry = wt + max(0, (wh - rh) // 2)
            user32.MoveWindow(hwnd, int(rx), int(ry), max(MIN_WIN_W, int(rw)), max(MIN_WIN_H, int(rh)), True)
            self._is_maximized = False
        self._push_js("onWindowState", {"maximized": bool(self._is_maximized)})
        return {"ok": True, "maximized": bool(self._is_maximized)}

    def start_interactive_resize(self, edge: str) -> dict[str, Any]:
        e = str(edge or "").strip().lower()
        if e not in ("n", "s", "e", "w", "nw", "ne", "sw", "se"):
            return {"ok": False}
        hwnd = self._get_overlay_hwnd()
        rect = get_window_rect(hwnd) if hwnd else None
        if not rect:
            return {"ok": False}
        cx, cy = get_cursor_pos()
        if self._is_maximized:
            self._is_maximized = False
            self._push_js("onWindowState", {"maximized": False})
        self._resize_ctx = {
            "edge": e,
            "start_cx": cx,
            "start_cy": cy,
            "x": rect[0],
            "y": rect[1],
            "w": rect[2],
            "h": rect[3],
        }
        return {"ok": True, "x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3]}

    def step_interactive_resize(self) -> dict[str, Any]:
        ctx = self._resize_ctx
        if not ctx:
            return {"ok": False}
        hwnd = self._get_overlay_hwnd()
        if not hwnd or not user32.IsWindow(hwnd):
            return {"ok": False}
        cx, cy = get_cursor_pos()
        dx = cx - ctx["start_cx"]
        dy = cy - ctx["start_cy"]
        edge = ctx["edge"]
        sx, sy, sw, sh = ctx["x"], ctx["y"], ctx["w"], ctx["h"]
        nx, ny, nw, nh = sx, sy, sw, sh
        if "e" in edge:
            nw = max(MIN_WIN_W, sw + dx)
        if "s" in edge:
            nh = max(MIN_WIN_H, sh + dy)
        if "w" in edge:
            nw = max(MIN_WIN_W, sw - dx)
            nx = sx + (sw - nw)
        if "n" in edge:
            nh = max(MIN_WIN_H, sh - dy)
            ny = sy + (sh - nh)
        user32.SetWindowPos(hwnd, 0, int(nx), int(ny), int(nw), int(nh), SWP_NOZORDER | SWP_NOACTIVATE)
        return {"ok": True, "x": int(nx), "y": int(ny), "w": int(nw), "h": int(nh)}

    def end_interactive_resize(self) -> dict[str, Any]:
        self._resize_ctx = None
        hwnd = self._get_overlay_hwnd()
        rect = get_window_rect(hwnd) if hwnd else None
        if rect:
            self._schedule_save_window_size(rect[2], rect[3])
            return {"ok": True, "x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3]}
        return {"ok": True}

    def set_compact_mode(self, compact: bool) -> None:
        self.cfg.update({"compact_mode": compact})
        if self._is_maximized:
            self._is_maximized = False
            self._push_js("onWindowState", {"maximized": False})
        if self.window:
            try:
                if compact:
                    self.window.resize(COMPACT_WIN_W, COMPACT_WIN_H)
                else:
                    fw, fh = self._compute_full_window_size()
                    hwnd = self._get_overlay_hwnd()
                    if hwnd and user32.IsWindow(hwnd):
                        wl, wt, ww, wh = _get_primary_work_area(hwnd)
                        cur = get_window_rect(hwnd)
                        rx = cur[0] if cur else wl + max(0, (ww - fw) // 2)
                        ry = cur[1] if cur else wt + max(0, (wh - fh) // 2)
                        rx = max(wl, min(rx, wl + max(0, ww - fw)))
                        ry = max(wt, min(ry, wt + max(0, wh - fh)))
                        user32.MoveWindow(hwnd, int(rx), int(ry), int(fw), int(fh), True)
                    else:
                        self.window.resize(fw, fh)
            except Exception:
                pass

    def get_auto_sync_state(self) -> dict[str, Any]:
        opts = dict(self.cfg.get("price_patch_options") or {})
        last_meta = self.cfg.get("price_patch_last_meta") or {}
        iv = int(opts.get("auto_sync_interval_hours", 6))
        en = bool(opts.get("auto_sync_enabled", True)) and iv >= 0
        return {
            "enabled": en,
            "interval_hours": iv,
            "pending_after_exit": bool(self._auto_sync_pending_after_exit),
            "running": bool(self._auto_sync_running),
            "last_auto_sync_at": self._last_auto_sync_at or str(last_meta.get("updated_at") or ""),
            "last_auto_sync_msg": self._last_auto_sync_msg,
        }

    def _stamp_last_price_sync_ts(self) -> None:
        try:
            meta = dict(self.cfg.get("price_patch_last_meta") or {})
            if not meta.get("last_price_sync_ts"):
                meta["last_price_sync_ts"] = time.time()
                self.cfg.update({"price_patch_last_meta": meta})
        except Exception:
            pass

    def _call_apply_patch_compat(self, **kwargs: Any) -> dict[str, Any]:
        """兼容调用 PricePatchEngine.apply_patch：自动适配 price_only / sync_trigger 扩展参数。"""
        try:
            sig_params = inspect.signature(self.price_patch.apply_patch).parameters
            if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values()):
                filtered = kwargs
            else:
                filtered = {k: v for k, v in kwargs.items() if k in sig_params}
        except Exception:
            filtered = kwargs
        return self.price_patch.apply_patch(**filtered)

    def _maybe_trigger_auto_price_sync(self, reason: str = "market_refresh") -> None:
        """后台按间隔或游戏退出后静默同步客户端底价（严守游戏未运行红线与并发互斥锁，先判断间隔再 inspect 避免游戏时占内存）。"""
        try:
            opts_cfg = dict(self.cfg.get("price_patch_options") or {})
            interval_h = int(opts_cfg.get("auto_sync_interval_hours", 6))
            if not bool(opts_cfg.get("auto_sync_enabled", True)) or interval_h < 0:
                return
            game_dir = str(self.cfg.get("poe2_game_dir") or "").strip()
            if not game_dir:
                return
            realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
            dir_realm = classify_poe2_install_realm(game_dir)
            if dir_realm in ("cn", "global") and dir_realm != realm:
                return

            # 1) 先用内存/磁盘元数据快速判断时间间隔（0 内存开销，杜绝游戏过程中每 30 分钟空跑 308MB inspect！）
            last_meta = self.cfg.get("price_patch_last_meta") or {}
            # 若上次明确为纯净汉化（无物价模块），直接跳过防止无限报错循环
            if last_meta.get("zh_only") is True:
                return
            last_ts = float(last_meta.get("last_price_sync_ts") or last_meta.get("applied_ts") or 0)
            if last_ts <= 0 and last_meta.get("updated_at"):
                try:
                    last_ts = time.mktime(time.strptime(str(last_meta["updated_at"])[:16], "%Y-%m-%d %H:%M"))
                except Exception:
                    last_ts = 0.0
            elapsed_h = (time.time() - last_ts) / 3600.0 if last_ts > 0 else 999.0

            should_sync = (
                (interval_h == 0 and reason == "game_exit")
                or (interval_h > 0 and elapsed_h >= interval_h)
                or (self._auto_sync_pending_after_exit and reason == "game_exit")
            )
            if not should_sync:
                return

            running, _ = is_poe2_running()
            if running:
                self._auto_sync_pending_after_exit = True
                self._last_auto_sync_msg = "新行情待同步（关闭游戏后自动刷新）"
                self._push_js("onPricePatchAutoSyncState", self.get_auto_sync_state())
                return

            if not self._patch_op_lock.acquire(blocking=False):
                return
            try:
                st = self.price_patch.get_status(game_dir=game_dir, poe2_running=False)
                # 若检测到游戏刚更新冲掉了旧补丁或补丁引擎有新版，主动推送提醒横幅而不是默默跳过！
                if st.get("game_updated_since_patch") or st.get("patch_update_available"):
                    self._push_js("onPatchAlertStatus", {
                        "state": st.get("state") or "original",
                        "game_updated_since_patch": bool(st.get("game_updated_since_patch")),
                        "patch_update_available": bool(st.get("patch_update_available")),
                        "installed_patch_version": str(st.get("installed_patch_version") or ""),
                        "latest_patch_version": str(st.get("latest_patch_version") or ""),
                        "patch_update_reason": str(st.get("patch_update_reason") or ""),
                        "third_party_detected": bool(st.get("third_party_detected")),
                    })
                # 严格要求已安装功能物价补丁（is_price_patched），彻底杜绝纯净汉化模式无限循环报错！
                if not st.get("is_price_patched") or st.get("game_updated_since_patch"):
                    return

                self._auto_sync_running = True
                self._last_auto_sync_msg = "正在后台静默刷新最新市价…"
                self._push_js("onPricePatchAutoSyncState", self.get_auto_sync_state())
                if not (self.trade.market_snap or {}).get("items"):
                    self.trade.sync_market(force=True)
                applied_raw = self.cfg.get("price_patch_applied_options")
                run_opts = dict(applied_raw) if isinstance(applied_raw, dict) and applied_raw else dict(opts_cfg)
                _apply_price_patch_option_defaults(run_opts)
                realm = self.cfg.get("realm") or "global"
                res = self._call_apply_patch_compat(
                    game_dir=game_dir,
                    market_snap=self.trade.market_snap,
                    realm=realm,
                    d2e=self._get_current_d2e(),
                    d2c=self._get_current_d2c(),
                    options=run_opts,
                    poe2_running=False,
                    running_procs=[],
                    price_only=True,
                    sync_trigger="auto_sync",
                )
                if res.get("ok"):
                    self._auto_sync_pending_after_exit = False
                    self._last_auto_sync_at = time.strftime("%H:%M")
                    self._last_auto_sync_msg = f"已于 {self._last_auto_sync_at} 静默同步最新市价（1D={self._get_current_d2e():.0f}E）"
                    self._stamp_last_price_sync_ts()
                    self._push_js("onHotkeyNotice", {
                        "ok": True,
                        "message": "已后台自动同步最新市价到客户端，下次进游戏直接生效",
                    })
                else:
                    self._last_auto_sync_msg = f"自动刷价未完成：{str(res.get('error') or '')[:64]}"
            finally:
                self._auto_sync_running = False
                self._patch_op_lock.release()
                self._push_js("onPricePatchAutoSyncState", self.get_auto_sync_state())
        except Exception:
            pass

    def _poe2_exit_sync_watcher_loop(self) -> None:
        """每 5 秒检测 PoE2 进程启停，退出后等待 4 秒句柄释放并触发自动刷价。"""
        try:
            running_init, _ = is_poe2_running()
            self._was_poe2_running = bool(running_init)
        except Exception:
            self._was_poe2_running = False
        while not self._stop_evt.is_set():
            if self._stop_evt.wait(5.0):
                break
            try:
                running, procs = is_poe2_running()
                if running != self._was_poe2_running:
                    self._push_js("onPoe2ProcessState", {"running": bool(running), "procs": procs})
                    if running:
                        # 游戏刚启动（含 WeGame/官方 AI 助手后拉起场景）：立即置顶重锚热键钩子并刷新 UIPI 权限诊断！
                        try:
                            self._sync_hotkey_own_windows()
                            if self.hotkeys:
                                self.hotkeys.reanchor_now()
                            self._push_js("onHotkeyDiagnostics", self.get_hotkey_diagnostics())
                        except Exception:
                            pass
                        def _delayed_reanchor() -> None:
                            if not self._stop_evt.is_set() and self.hotkeys:
                                self._sync_hotkey_own_windows()
                                self.hotkeys.reanchor_now()
                                self._push_js("onHotkeyDiagnostics", self.get_hotkey_diagnostics())
                        threading.Timer(6.0, _delayed_reanchor).start()
                if self._was_poe2_running and not running:
                    self._was_poe2_running = False
                    if self._stop_evt.wait(4.0):
                        break
                    still_running, _ = is_poe2_running()
                    if not still_running:
                        self._maybe_trigger_auto_price_sync(reason="game_exit")
                else:
                    self._was_poe2_running = bool(running)
            except Exception:
                pass

    def _on_hotkey(self, hk_id: int, fg_hwnd: int, trigger_vk: int = 0) -> None:
        if is_poe2_window(fg_hwnd) and fg_hwnd:
            self.last_game_hwnd = fg_hwnd

        if hk_id == HK_TOGGLE_SHOW:
            ov_hwnd = self._get_overlay_hwnd()
            ov_visible = bool(ov_hwnd and user32.IsWindowVisible(ov_hwnd)) if ov_hwnd else self.is_visible
            # 只有当前悬浮窗确实显示在最前台时才隐藏；若隐藏了或被游戏窗口挡住，一键直接拉到最前！
            if ov_visible and ov_hwnd and fg_hwnd == ov_hwnd:
                self.hide_to_game()
            else:
                self.show_window()
            return

        if hk_id == HK_HIDEOUT:
            ok, msg = send_single_chat_command("/hideout", target_hwnd=self.last_game_hwnd, trigger_vk=trigger_vk)
            if not ok:
                self._push_js("onHotkeyNotice", {"ok": False, "message": msg})
            return

        if hk_id == HK_RELOAD_FILTER:
            ok, msg = send_single_chat_command("/reloaditemfilter", target_hwnd=self.last_game_hwnd, trigger_vk=trigger_vk)
            if not ok:
                self._push_js("onHotkeyNotice", {"ok": False, "message": msg})
            return

        if hk_id == HK_MAP_HUD:
            # Alt+M 优先呼出/隐藏透明刷图收益 HUD（支持游戏内随处拖动与鼠标穿透）
            if self.hud_window is not None:
                self.set_hud_visible(not self.hud_visible)
            else:
                self.show_window("maps")
                self._push_js("onMapSnapshot", self.watcher.get_snapshot())
            return

        if hk_id == HK_HUD_LOCK:
            nxt_lock = not bool(self.cfg.get("hud_locked", False))
            self.cfg.update({"hud_locked": nxt_lock})
            if not self.hud_visible and self.hud_window is not None:
                self.set_hud_visible(True)
            else:
                self.apply_hud_appearance()
                self.push_hud_update()
            self._push_js("onHudStateSync", self.build_hud_payload())
            return

        if hk_id == HK_SNIP_APPRAISE:
            self.start_snip_flow()
            return

        if hk_id == HK_BAG_OVERLAY:
            self.set_bag_visible(not self.bag_visible)
            return

        if hk_id == HK_BAG_LIST_NEXT:
            if not self.bag_visible:
                self.set_bag_visible(True)
            res = self.bag.step_list_next()
            snap = self.bag.get_snapshot(d2e=self._get_current_d2e(), d2c=self._get_current_d2c())
            res["snapshot"] = snap
            if res.get("ok") and res.get("clipboard_text"):
                set_clipboard_text(str(res["clipboard_text"]))
            self.push_bag_update(snap)
            if self.bag_window and self._bag_ready.is_set():
                try:
                    data = json.dumps(res, ensure_ascii=False)
                    self.bag_window.evaluate_js(f"window.PoE2BagOverlay && window.PoE2BagOverlay.onF2Step({data});")
                except Exception:
                    pass
            self._push_js("onHotkeyNotice", {"ok": bool(res.get("ok")), "message": res.get("message") or res.get("error") or ""})
            return

        if hk_id == HK_GROUND_SCAN:
            self.run_ground_scan_flow()
            return

        if hk_id == HK_STASH_SCAN:
            d2e = self._get_current_d2e()
            self._push_js("onHotkeyNotice", {"ok": True, "message": "🤖 正在调用视觉 AI 辨认仓库图标与堆叠数并核对 1.0 市价库…"})
            res = scan_stash_screenshot(self.trade, tab_name=f"AI 视觉扫描 {time.strftime('%H:%M')}", prefer_ai=True)
            if res.get("ok"):
                ov = self.stash.ingest_visual_tab(res, d2e=d2e)
                self._push_js("onStashUpdated", ov)
                self.show_window("stash")
                self._push_js("onHotkeyNotice", {"ok": True, "message": f"🤖 仓库 AI 估值完成：{res['item_count']} 类物品，约 {res['total_divine']:.2f} D！"})
            else:
                self._push_js("onHotkeyNotice", {"ok": False, "message": res.get("error") or "仓库 AI 视觉扫描失败"})
            return

        if hk_id == HK_CAMPAIGN:
            self.show_window("campaign")
            return

        if hk_id == HK_MARKET_SEARCH:
            self.toggle_market_overlay()
            return

        if hk_id in (HK_PRICE_CHECK, HK_COMPARE_GEAR):
            mode = "compare" if hk_id == HK_COMPARE_GEAR else "price"
            mx, my = get_cursor_pos()
            use_popup = bool(self.cfg.get("popup_mode", True)) and self.popup_window is not None
            captured, diag = capture_hovered_item_text(trigger_vk=trigger_vk)

            if not captured or not looks_like_poe2_item(captured):
                if diag.get("uipi_blocked"):
                    err_msg = "检测到《流放之路 2》以管理员权限运行，Windows 拦截了普通权限的快捷键复制！请点击「一键以管理员重启」立即修复。"
                elif diag.get("source") == "capture_failed" and diag.get("reason"):
                    err_msg = str(diag["reason"])
                else:
                    err_msg = "未捕获到 PoE2 装备文本。请确认：① 鼠标正悬停在装备上；② 游戏为「无边框窗口化」；③ 若游戏以管理员运行，请点「管理员重启」；也可先按 Ctrl+C 再点「读取剪贴板查价」。"
                err_payload = {
                    "ok": False,
                    "error": err_msg,
                    "uipi_blocked": bool(diag.get("uipi_blocked")),
                    "_auto_hide": bool(self.cfg.get("popup_auto_hide", True)),
                }
                if use_popup:
                    self._popup_state = {"loading": None, "result": err_payload}
                    self.show_popup_at(mx, my)
                    self._push_popup_js("onPopupResult", err_payload)
                else:
                    self.show_window("price")
                    self._push_js("onPriceResult", err_payload)
                return

            # 自动无感捕获：若是引路石或先驱碑牌，自动挂钩「刷图词缀/单图成本」上下文；
            # 若开启镂空扫包模式且浮层正在显示，则静默在当前鼠标格子贴价签，绝不弹大查价窗打断扫包或抢焦点！
            try:
                tw = appraise_tablet_or_waystone(captured, d2e=self._get_current_d2e(), d2c=self._get_current_d2c())
                if tw.get("ok"):
                    self.watcher.attach_map_context(tw)
                    self._on_map_log_update(self.watcher.get_snapshot())
            except Exception:
                pass

            if self.bag.scan_mode_active and self.bag_visible:
                try:
                    ml, mt, mw, mh = get_window_monitor_rect(self.last_game_hwnd)
                    ing = self.bag.ingest_clipboard_at_cursor(
                        captured,
                        mx - ml,
                        my - mt,
                        market_snap=self.trade.market_snap,
                        d2e=self._get_current_d2e(),
                        d2c=self._get_current_d2c(),
                        screen_w=mw,
                        screen_h=mh,
                        realm=self.cfg.get("realm") or "global",
                    )
                    if ing.get("snapshot"):
                        self.push_bag_update(ing["snapshot"])
                    elif ing.get("error") and self.bag_window and self._bag_ready.is_set():
                        msg_json = json.dumps({"message": str(ing["error"]), "tone": "warn"}, ensure_ascii=False)
                        self.bag_window.evaluate_js(f"window.PoE2BagOverlay && window.PoE2BagOverlay.onNotice({msg_json});")
                except Exception:
                    pass
                # 扫包模式下仅静默贴镂空价签，不弹大窗抢游戏焦点（若要单件深查价，关闭扫包或按 Ctrl+D）
                if trigger_vk == -1:
                    return

            if use_popup:
                self._run_popup_price_flow(captured, mode, mx, my, fetch_live=True)
            else:
                seq = self._next_price_req_seq()
                self.show_window("price")
                self._push_js("onPriceLoading", {"mode": mode, "_req_seq": seq})
                res = self.trade.price_check_item(captured, fetch_live_trade=True)
                with self._price_req_lock:
                    if seq != self._price_req_seq:
                        return
                res["trigger_mode"] = mode
                self._push_js("onPriceResult", res)

    def _background_market_loop(self) -> None:
        # 启动后立即异步同步国际服最新行情，随后每 30 分钟自动刷新行情/盯盘提醒，并每 4 小时静默复检客户端更新
        loop_ticks = 0
        while not self._stop_evt.is_set():
            summary = self.trade.sync_market(force=True)
            self._push_js("onMarketUpdated", summary)
            try:
                cur_realm = self.cfg.get("realm") or "global"
                hits = self.cloud.evaluate_price_alerts(self.trade.market_snap, realm=cur_realm)
                for h in hits[:3]:
                    self._push_js("onHotkeyNotice", {"ok": True, "message": h["message"]})
            except Exception:
                pass
            try:
                self._maybe_trigger_auto_price_sync(reason="market_refresh")
            except Exception:
                pass
            if loop_ticks > 0 and (loop_ticks % 8 == 0) and bool(self.cfg.get("auto_check_update", True)):
                try:
                    upd = self.updater.check_update(force=False)
                    self._push_js("onUpdateStatus", upd)
                except Exception:
                    pass
            loop_ticks += 1
            self._stop_evt.wait(30 * 60)

    def _start_tray(self) -> None:
        try:
            import pystray
            from PIL import Image

            logo_p = resource_path("assets/logo.png")
            if logo_p.exists():
                img = Image.open(logo_p).convert("RGBA").resize((64, 64))
            else:
                img = Image.new("RGBA", (64, 64), (216, 168, 90, 255))

            menu = pystray.Menu(
                pystray.MenuItem("显示 / 隐藏悬浮窗 (F9)", lambda _i, _m: self.show_window() if not self.is_visible else self.hide_to_game(), default=True),
                pystray.MenuItem("游戏内中文市集搜索浮窗 (Alt+S)", lambda _i, _m: self.toggle_market_overlay()),
                pystray.MenuItem("紧凑悬浮模式 (480px)", lambda _i, _m: (self.show_window(), self.set_compact_mode(True))),
                pystray.MenuItem("完整工作台模式 (1480px)", lambda _i, _m: (self.show_window(), self.set_compact_mode(False))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("打开流放实验室网页版", lambda _i, _m: webbrowser.open(self.cfg.get("server_url") or "https://poe2lab.cc")),
                pystray.MenuItem("退出流放实验室桌面助手", lambda _i, _m: self.shutdown()),
            )
            self.tray = pystray.Icon("PoE2LabOverlay", img, "流放实验室 · 桌面悬浮助手 (F9)", menu)
            threading.Thread(target=self.tray.run, name="PoE2LabTray", daemon=True).start()
        except Exception:
            pass

    def shutdown_non_ui_for_update(self) -> None:
        """更新重启专用安全清理：仅停托盘/热键/监视线程，绝不在后台线程调用 WinForms window.destroy() 防死锁！"""
        self._stop_evt.set()
        if self.hotkeys:
            try:
                self.hotkeys.stop()
            except Exception:
                pass
        try:
            self.watcher.stop()
        except Exception:
            pass
        try:
            self.hollow_grid.stop()
        except Exception:
            pass
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass

    def shutdown(self) -> None:
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        self._stop_evt.set()
        if self.hotkeys:
            self.hotkeys.stop()
        self.watcher.stop()
        try:
            self.hollow_grid.stop()
        except Exception:
            pass
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        for win_attr in ("popup_window", "hud_window", "snip_window", "drop_window", "bag_window", "market_window", "window"):
            w_obj = getattr(self, win_attr, None)
            if w_obj:
                try:
                    w_obj.destroy()
                except Exception:
                    pass
                setattr(self, win_attr, None)

    def _on_ui_loaded(self) -> None:
        self._ui_ready.set()
        self._sync_hotkey_own_windows()

    def _on_popup_loaded(self) -> None:
        self._popup_ready.set()
        self._sync_hotkey_own_windows()
        if self._popup_state.get("result"):
            self._push_popup_js("onPopupResult", self._popup_state["result"])
        elif self._popup_state.get("loading"):
            self._push_popup_js("onPopupLoading", self._popup_state["loading"])

    def _on_hud_loaded(self) -> None:
        self._hud_ready.set()
        self._sync_hotkey_own_windows()
        if bool(self.cfg.get("hud_visible", False)):
            self.set_hud_visible(True)

    def _on_snip_loaded(self) -> None:
        self._snip_ready.set()
        self._sync_hotkey_own_windows()

    def _on_drop_loaded(self) -> None:
        self._drop_ready.set()
        self._sync_hotkey_own_windows()

    def _on_bag_loaded(self) -> None:
        self._bag_ready.set()
        self._sync_hotkey_own_windows()

    def _on_market_loaded(self) -> None:
        self._market_ready.set()
        self._sync_hotkey_own_windows()
        if self._pending_market_show and self.market_window:
            try:
                data = json.dumps(self._pending_market_show, ensure_ascii=False)
                self._pending_market_show = None
                self.market_window.evaluate_js(f"window.onMarketOverlayShown && window.onMarketOverlayShown({data});")
            except Exception:
                pass

    def _background_boot_sync(self) -> None:
        # 1) 静默校验已登录的网页账号与今日 AI 剩余次数，并按时间戳智能拉取云端补丁配置/开荒/仓库曲线
        if str(self.cfg.get("auth_token") or "").strip():
            acc = self.auth.refresh_me()
            self._push_js("onAccountUpdated", acc)
            if acc.get("authenticated") or acc.get("logged_in"):
                try:
                    pulled = self.cloud.pull_vault(force_patch_override=False)
                    if pulled.get("ok"):
                        self._push_js("onCloudVaultSynced", {
                            "config": self.cfg.get_all(),
                            "stash": self.stash.get_overview(),
                            "farming": self.get_farming_summary(),
                            "auto_sync": self.get_auto_sync_state(),
                            "patch_options_restored": bool(pulled.get("patch_options_restored")),
                            "synced_at": pulled.get("synced_at") or "",
                        })
                except Exception:
                    pass
        # 2) 零流量 ETag 静默检查是否有新热更新或新底座（仅 ~600 字节）
        if bool(self.cfg.get("auto_check_update", True)):
            upd = self.updater.check_update(force=False)
            self._push_js("onUpdateStatus", upd)
        # 2b) 若上一次自动静默安装发生 UAC 拒绝/异常，弹窗提醒用户手动重装
        try:
            err_marker = get_data_dir() / "updates" / "last_install_error.txt"
            if err_marker.is_file():
                err_txt = err_marker.read_text(encoding="utf-8", errors="ignore").strip()[:120]
                err_marker.unlink(missing_ok=True)
                if err_txt:
                    self._push_js("onHotkeyNotice", {
                        "ok": False,
                        "message": f"上次自动升级安装包未能完成覆盖（{err_txt}），请右键以管理员身份运行或在官网下载最新安装包。",
                    })
        except Exception:
            pass
        # 3) 启动轻量体检：若已配置 PoE2 目录且游戏未运行，自动检测「游戏官方已更新冲掉补丁」或「补丁引擎/词库已升级」并主动推送顶部横幅提醒！
        try:
            game_dir = str(self.cfg.get("poe2_game_dir") or "").strip()
            if game_dir and self._patch_op_lock.acquire(blocking=False):
                try:
                    running, _ = is_poe2_running()
                    st = self.price_patch.get_status(game_dir=game_dir, poe2_running=running)
                    if st.get("ok") and (
                        st.get("game_updated_since_patch")
                        or st.get("patch_update_available")
                        or st.get("third_party_detected")
                    ):
                        self._push_js("onPatchAlertStatus", {
                            "state": st.get("state") or "original",
                            "is_patched": bool(st.get("is_patched")),
                            "game_updated_since_patch": bool(st.get("game_updated_since_patch")),
                            "patch_update_available": bool(st.get("patch_update_available")),
                            "installed_patch_version": str(st.get("installed_patch_version") or ""),
                            "latest_patch_version": str(st.get("latest_patch_version") or ""),
                            "patch_update_reason": str(st.get("patch_update_reason") or ""),
                            "third_party_detected": bool(st.get("third_party_detected")),
                            "third_party_bundles": list(st.get("third_party_bundles") or []),
                            "third_party_backups": list(st.get("third_party_backups") or []),
                        })
                finally:
                    self._patch_op_lock.release()
        except Exception:
            pass

    def _on_webview_started(self) -> None:
        """在 WebView2 与 WinForms 主循环完全初始化之后再拉起后台服务，彻底杜绝启动线程竞争。"""
        cur_realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        saved_log = str(self.cfg.get("client_txt_path") or self.cfg.get(f"client_txt_path_{cur_realm}") or "").strip()
        # 自动修复旧版本误缓存的《流放之路 1》(例如 流放之路(511)) 日志路径
        if saved_log and is_likely_poe1_path(saved_log):
            saved_log = ""
            found = detect_client_txt_paths(
                extra_dirs=[str(self.cfg.get("poe2_game_dir") or "").strip()],
                prefer_realm=cur_realm,
            )
            if found:
                saved_log = found[0]
            self.cfg.update({"client_txt_path": saved_log, f"client_txt_path_{cur_realm}": saved_log})
        self.watcher.start(saved_log, prefer_realm=cur_realm)
        self._get_overlay_hwnd()
        saved_hk = self.cfg.get("hotkeys")
        self.hotkeys = HotkeyManager(
            self._on_hotkey,
            hotkey_map=saved_hk if isinstance(saved_hk, dict) else DEFAULT_HOTKEY_MAP,
            game_only=bool(self.cfg.get("hotkeys_game_only", True)),
        )
        self.hotkeys.set_enabled(bool(self.cfg.get("hotkeys_enabled", True)))
        self.hotkeys.start()
        self._sync_hotkey_own_windows()
        self.hollow_grid.start()
        threading.Thread(target=self._foreground_bag_watcher_loop, name="PoE2BagFgWatch", daemon=True).start()
        self._start_tray()
        # 等待前端 DOM 就绪后再推送实时热键注册状态、UIPI 权限状态、行情同步、账号与更新检查
        self._ui_ready.wait(timeout=8.0)
        self._push_js("onHotkeyDiagnostics", self.get_hotkey_diagnostics())
        threading.Thread(target=self._background_market_loop, daemon=True).start()
        threading.Thread(target=self._background_boot_sync, daemon=True).start()
        threading.Thread(target=self._poe2_exit_sync_watcher_loop, name="PoE2ExitPriceSync", daemon=True).start()

    def run(self) -> None:
        import webview

        compact = bool(self.cfg.get("compact_mode", False))
        # 先把全部 UI 静态文件稳定同步到持久化目录 %APPDATA%\PoE2LabOverlay\runtime_ui\，彻底杜绝 _MEI 清理引发 404！
        ui_root = prepare_ui_root()
        ui_index = ui_root / "index.html"
        ui_popup = ui_root / "popup.html"
        api = OverlayBridgeAPI(self)

        init_w, init_h = (COMPACT_WIN_W, COMPACT_WIN_H) if compact else self._compute_full_window_size()
        self.window = webview.create_window(
            title=OVERLAY_WINDOW_TITLE,
            url=str(ui_index),
            js_api=api,
            width=init_w,
            height=init_h,
            min_size=(MIN_WIN_W, MIN_WIN_H),
            frameless=True,
            easy_drag=False,
            on_top=bool(self.cfg.get("always_on_top", True)),
            background_color="#100D14",
        )
        self.window.events.loaded += self._on_ui_loaded
        try:
            self.window.events.resized += self._on_window_resized
        except Exception:
            pass

        # 预热隐藏的鼠标旁半透明悬浮查价迷你窗（Ctrl+D / Alt+E 时 <30ms 秒弹鼠标旁，无需切回大窗口！）
        if ui_popup.is_file():
            self.popup_window = webview.create_window(
                title=POPUP_WINDOW_TITLE,
                url=str(ui_popup),
                js_api=api,
                width=540,
                height=710,
                min_size=(460, 420),
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#0D0C12",
            )
            self.popup_window.events.loaded += self._on_popup_loaded

        # 预热透明可拖拽 + 鼠标穿透「刷图收益 & 耗时 HUD」(Alt+M / Alt+L)
        ui_hud = ui_root / "hud_maps.html"
        if ui_hud.is_file():
            self.hud_window = webview.create_window(
                title=HUD_WINDOW_TITLE,
                url=str(ui_hud),
                js_api=api,
                width=590,
                height=114,
                min_size=(220, 96),
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#0A090F",
            )
            self.hud_window.events.loaded += self._on_hud_loaded

        # 预热全屏暗金框选截图识装窗 (Alt+X)
        ui_snip = ui_root / "snip.html"
        if ui_snip.is_file():
            self.snip_window = webview.create_window(
                title=SNIP_WINDOW_TITLE,
                url=str(ui_snip),
                js_api=api,
                width=1280,
                height=720,
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#08070B",
            )
            self.snip_window.events.loaded += self._on_snip_loaded

        # 预热地面掉落 OCR 估价悬浮卡片 (Alt+G)
        ui_drop = ui_root / "drop_overlay.html"
        if ui_drop.is_file():
            self.drop_window = webview.create_window(
                title=DROP_WINDOW_TITLE,
                url=str(ui_drop),
                js_api=api,
                width=412,
                height=460,
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#0B0910",
            )
            self.drop_window.events.loaded += self._on_drop_loaded

        # 预热游戏内镂空网格的紧凑交互控制顶条 (Alt+B / F2 上架引导 / 国际服引路石词缀数直显)
        ui_bag = ui_root / "bag_overlay.html"
        if ui_bag.is_file():
            self.bag_window = webview.create_window(
                title=BAG_WINDOW_TITLE,
                url=str(ui_bag),
                js_api=api,
                width=696,
                height=156,
                min_size=(620, 148),
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#0B0910",
            )
            self.bag_window.events.loaded += self._on_bag_loaded

        # 预热「游戏内中文市集搜索浮窗」(Alt+S · 100% 零注入合规 · 99%+ 1.0 简体译文 + 全筛选 + 秒传藏身处)
        ui_market = ui_root / "market_overlay.html"
        if ui_market.is_file():
            self.market_window = webview.create_window(
                title=MARKET_WINDOW_TITLE,
                url=str(ui_market),
                js_api=api,
                width=max(840, int(self.cfg.get("market_width") or 1160)),
                height=max(520, int(self.cfg.get("market_height") or 760)),
                min_size=(840, 520),
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                background_color="#0B0910",
            )
            self.market_window.events.loaded += self._on_market_loaded

        # 管理员权限与普通权限隔离 WebView2 用户数据目录，彻底杜绝权限冲突与进程文件锁！
        wv_dir_name = "webview2_data_admin" if is_current_process_admin() else "webview2_data"
        wv_cache = get_data_dir() / wv_dir_name
        wv_cache.mkdir(parents=True, exist_ok=True)
        ver_tag = _get_ui_version_tag()
        _purge_stale_webview_http_cache(wv_cache, ver_tag)
        webview.start(
            func=self._on_webview_started,
            http_server=True,
            server=_make_nocache_bottle_server(ver_tag),
            private_mode=False,
            storage_path=str(wv_cache),
            debug=False,
        )
        self.shutdown()
        # 短暂等待 WebView2 释放文件句柄后再返回给 PyInstaller 引导器，避免清理 _MEI 临时目录弹警告
        time.sleep(0.35)


def run_self_test() -> int:
    """编译后无头自检：验证配置、EN/CN 剪贴板解析、词缀映射官盘 Stat ID、poe2lab.cc 行情拉取与 Client.txt 解析。"""
    print(f"[SELF-TEST] PoE2 Lab Overlay v{APP_VERSION}")
    ui_files = [
        "ui/index.html",
        "ui/app.css",
        "ui/app.js",
        "ui/popup.html",
        "ui/popup.css",
        "ui/popup.js",
        "ui/hud_maps.html",
        "ui/snip.html",
        "ui/drop_overlay.html",
        "ui/bag_overlay.html",
        "ui/market_overlay.html",
        "ui/market_overlay.css",
        "ui/market_overlay.js",
        "ui/filter_pro.js",
        "ui/filter_pro.css",
        "assets/logo.png",
        "assets/trade2_stats_map.json",
        "assets/trade2_items_map.json",
        "assets/filter_catalog.json",
        "assets/poe2_zh_patcher.exe",
        "assets/poe2lab_hotkey.dll",
        "assets/poe2_t2s_glossary.json",
        "assets/poe2_cutscene_srts.json",
    ]
    for rf in ui_files:
        p = resource_path(rf)
        assert p.exists(), f"Missing resource: {p}"
    print(f"[PASS] All {len(ui_files)} bundled UI/asset resources present")

    # Verify v2.7.0 Global Chinese localization JSON assets parse cleanly
    glossary_data = json.loads(resource_path("assets/poe2_t2s_glossary.json").read_text(encoding="utf-8"))
    assert isinstance(glossary_data, dict) and len(glossary_data.get("char_map") or {}) > 100, "Invalid poe2_t2s_glossary.json"
    srts_data = json.loads(resource_path("assets/poe2_cutscene_srts.json").read_text(encoding="utf-8"))
    assert isinstance(srts_data, dict) and len(srts_data.get("sc") or {}) >= 5 and len(srts_data.get("tc") or {}) >= 5, "Invalid poe2_cutscene_srts.json"
    print(
        f"[PASS] Global ZH assets parsed: char_map={len(glossary_data.get('char_map') or {})} "
        f"sc_srts={len(srts_data.get('sc') or {})} tc_srts={len(srts_data.get('tc') or {})}"
    )

    # Verify non-destructive INI merge + PatchManager overview
    merged = _merge_ini_text("[DISPLAY]\nvsync=on\ncustom_keep=1\n", {"DISPLAY": {"vsync": "off", "renderer_type": "DirectX12"}, "GENERAL": {"enable_subtitles": "true"}})
    assert "custom_keep=1" in merged and "vsync=off" in merged and "renderer_type=DirectX12" in merged and "enable_subtitles=true" in merged
    pm = PatchManager(ConfigStore())
    ov = pm.get_overview()
    assert ov["ok"] and ov["patcher_bundled"]
    print(f"[PASS] PatchManager ready: installs={len(ov['installations'])} filters={len(ov['filters'])} docs={ov['documents_dir']}")

    cfg = ConfigStore()
    tc = TradeClient(cfg)
    mkt = tc.sync_market(force=True)
    print(f"[PASS] Market sync ok={mkt.get('ok')} items={mkt.get('item_count')} league={mkt.get('league')}")

    # Test EN omen + CN divine + EN rare bow + CN rare amulet stat matching
    r1 = tc.price_check_item(SAMPLE_ITEMS["en_omen"], fetch_live_trade=False)
    assert r1["ok"] and r1["parsed"]["stack_size"] == 3 and r1["market_quote"] is not None
    print(f"[PASS] EN Omen price check: {r1['market_quote']['name_cn']} x3 = {r1['market_quote']['total_divine']}D")

    r2 = tc.price_check_item(SAMPLE_ITEMS["cn_divine"], fetch_live_trade=False)
    assert r2["ok"] and r2["parsed"]["stack_size"] == 5 and r2["market_quote"] is not None
    print(f"[PASS] CN Divine price check: {r2['market_quote']['name_cn']} x5 = {r2['market_quote']['total_divine']}D")

    r3 = tc.price_check_item(SAMPLE_ITEMS["en_bow"], fetch_live_trade=False)
    assert r3["ok"] and len(r3["parsed"]["explicits"]) >= 5
    matched_en = sum(1 for m in r3["parsed"]["explicits"] if m.get("stat_id"))
    assert matched_en >= 4, f"Expected >=4 EN mods matched to Trade2 stat IDs, got {matched_en}"
    print(f"[PASS] EN Rare Bow parsed {len(r3['parsed']['explicits'])} mods ({matched_en} mapped to Trade2 Stat IDs)")

    r4 = tc.price_check_item(SAMPLE_ITEMS["cn_amulet"], fetch_live_trade=False)
    matched_cn = sum(1 for m in r4["parsed"]["explicits"] if m.get("stat_id"))
    assert matched_cn >= 4, f"Expected >=4 CN mods matched to Trade2 stat IDs, got {matched_cn}"
    print(f"[PASS] CN Rare Amulet parsed {len(r4['parsed']['explicits'])} mods ({matched_cn} mapped to Trade2 Stat IDs)")

    cw = ClientLogWatcher()
    demo = cw.load_demo()
    assert demo["run_count"] == 4 and demo["trade_whisper_count"] == 2
    print(f"[PASS] Client.txt parser: runs={demo['run_count']} whispers={demo['trade_whisper_count']} avg={demo['avg_sec']}s")

    # Verify persistent UI root staging & _PYI_* environment scrubbing (v1.5.2 admin-relaunch fix)
    ui_root = prepare_ui_root()
    assert (ui_root / "index.html").is_file() and "_MEI" not in str(ui_root), f"UI root must not live in _MEI: {ui_root}"
    leaked_pyi = [k for k in os.environ if k.upper().startswith("_PYI_")]
    assert not leaked_pyi, f"_PYI_* env leaked: {leaked_pyi}"
    print(f"[PASS] Persistent UI root ready ({ui_root}) & 0 leaked _PYI_* env vars")

    # Verify v2.8.0 In-Game Chinese Market Search Engine (offline catalog + payload + rich mod translation)
    ms = MarketSearchEngine(cfg, tc)
    item_hits = ms.suggest_items("猎首", limit=5)
    assert item_hits and item_hits[0].get("name") == "Headhunter", f"Expected Headhunter for 猎首, got {item_hits[:2]}"
    stat_hits = ms.suggest_stats("移速", limit=5)
    assert stat_hits and any(k in stat_hits[0].get("id", "") for k in ("pseudo_increased_movement_speed", "stat_2250533757")), f"Expected movement speed stat, got {stat_hits[:2]}"
    built_p, _ = ms.build_trade2_payload({"term": "猎首", "rarity": "unique", "status": "available"}, "global")
    assert built_p["query"].get("name") == "Headhunter"
    parsed_card = ms._parse_fetched_entry({
        "id": "self_test_1",
        "listing": {"price": {"amount": 25, "currency": "chaos"}, "fee": 12000, "account": {"name": "tester", "lastCharacterName": "TestChar"}},
        "item": {
            "name": "Rapture Volley",
            "typeLine": "Obliterator Bow",
            "baseType": "Obliterator Bow",
            "rarity": "Rare",
            "ilvl": 83,
            "explicitMods": [{
                "description": "+136 to maximum Life",
                "hash": "stat.explicit.stat_3299347043",
                "mods": [{"name": "Virile", "tier": "P2", "magnitudes": [{"min": "120", "max": "139"}]}],
            }],
        },
    }, d2e=250.0, d2c=22.0)
    rich_mod = parsed_card["mods"][0]
    assert "生命" in rich_mod["cn"] and rich_mod["tier"] == "前T2" and rich_mod["range"] == "120-139", f"Unexpected rich_mod: {rich_mod}"
    w2_p, _ = ms.build_trade2_payload({
        "category": "accessory.ring",
        "sort": "statgroup_0_desc",
        "stat_groups": [{"type": "weight2", "min": "60", "filters": [{"id": "explicit.stat_3299347043", "weight": "1.5", "min": "50"}]}],
    }, "global")
    assert w2_p["query"]["stats"][0]["type"] == "weight2" and w2_p["sort"] == {"statgroup.0": "desc"}, f"Bad weight2 payload: {w2_p}"
    clip_p = ms.params_from_clipboard(SAMPLE_ITEMS["en_bow"])
    assert clip_p.get("ok") and clip_p.get("params", {}).get("stat_groups"), f"Bad clipboard import: {clip_p}"
    print(f"[PASS] MarketSearchEngine ready: items={len(ms._items)} stats={len(ms._stats)} weight2+clipboard OK")

    # Verify v2.9.0 Offline Desktop Pro Filter Studio Engine (compile + lint + simulate + compat_price_patch)
    fe = OfflineFilterEngine(cfg=cfg, trade_client=tc, patch_manager=pm)
    fcat = fe.get_catalog()
    assert fcat.get("ok") and len(fcat.get("valid_classes") or []) == 48 and len(fcat.get("bases") or []) >= 1500
    fcomp = fe.compile_filter({"strictness": 2, "server_lang": "cn_zh", "compat_price_patch": True})
    assert fcomp.get("ok") and "BaseType ==" not in fcomp.get("filter_text", "")
    flint = fe.lint_filter_text(fcomp["filter_text"], server_lang="cn_zh")
    assert flint.get("ok") and len(flint.get("errors") or []) == 0, f"Offline filter lint errors: {flint.get('errors')}"
    fsim = fe.simulate_drops(fcomp["filter_text"], server_lang="cn_zh")
    assert fsim.get("ok") and len(fsim.get("drops") or fsim.get("results") or []) >= 10
    print(f"[PASS] OfflineFilterEngine ready: classes=48 bases={len(fcat['bases'])} compat_lint=0_errors sim={len(fsim.get('drops') or fsim.get('results') or [])}")

    # Verify AuthClient, CloudSyncClient & DesktopUpdater initialization cleanly
    ac = AuthClient(cfg)
    assert isinstance(ac.get_cached_state(), dict)
    cs = CloudSyncClient(cfg, ac, StashValuationEngine(cfg=cfg), FarmingLedger(cfg))
    assert isinstance(cs.evaluate_price_alerts({"items": [], "rates": {}}), list)
    upd = DesktopUpdater(cfg)
    assert upd.current_core == APP_VERSION
    print(f"[PASS] AuthClient, CloudSyncClient & DesktopUpdater initialized (core={upd.current_core}, hotfix={upd.current_hotfix})")

    # Verify v2.10.2 Native Zero-GIL WH_KEYBOARD_LL Hotkey Engine (highest priority in-game, 100% passthrough outside)
    hk_mgr = HotkeyManager(lambda *_: None, hotkey_map=dict(DEFAULT_HOTKEY_MAP), game_only=True)
    hk_mgr.start()
    try:
        st_hk = hk_mgr.get_status()
        assert st_hk["engine"] == "native_ll_hook" and st_hk["hook_alive"], f"Native hotkey engine failed: {st_hk}"
        dll = hk_mgr._native_dll
        assert dll is not None
        # Outside game (CTX_NONE=0): ALL hotkeys MUST pass through (return 0)
        assert dll.poe2hk_debug_simulate_match(0, 0x0002, 0x44) == 0, "Ctrl+D must pass through outside game"
        assert dll.poe2hk_debug_simulate_match(0, 0x0001, 0x53) == 0, "Alt+S must pass through outside game"
        assert dll.poe2hk_debug_simulate_match(0, 0x0000, 0x74) == 0, "F5 must pass through outside game"
        # Inside PoE2 (CTX_GAME=1): ALL hotkeys intercept at highest priority
        assert dll.poe2hk_debug_simulate_match(1, 0x0002, 0x44) == HK_PRICE_CHECK, "Ctrl+D must match in game"
        assert dll.poe2hk_debug_simulate_match(1, 0x0002 | 0x0001, 0x44) == HK_PRICE_CHECK, "Ctrl+Alt+D (holding Alt for tiers) must match price_check in game"
        assert dll.poe2hk_debug_simulate_match(1, 0x0001, 0x53) == HK_MARKET_SEARCH, "Alt+S must match in game"
        assert dll.poe2hk_debug_simulate_match(1, 0x0000, 0x74) == HK_HIDEOUT, "F5 must match in game"
        # In Overlay UI (CTX_OVERLAY_UI=4): Alt+S / F9 toggle works, Ctrl+D / F5 pass through
        assert dll.poe2hk_debug_simulate_match(4, 0x0001, 0x53) == HK_MARKET_SEARCH, "Alt+S must toggle close on market overlay"
        assert dll.poe2hk_debug_simulate_match(4, 0x0000, 0x78) == HK_TOGGLE_SHOW, "F9 must toggle hide on main overlay"
        assert dll.poe2hk_debug_simulate_match(4, 0x0000, 0x74) == 0, "F5 must pass through on overlay UI"
        assert dll.poe2hk_debug_simulate_match(1, 0x0008 | 0x0002, 0x44) == 0, "Win+Ctrl+D must never be intercepted"
        re_st = hk_mgr.reanchor_now()
        assert re_st["reanchor_count"] >= 1, f"Expected reanchor_count>=1, got {re_st}"
        print(f"[PASS] Native Zero-GIL Hotkey Engine ready: engine={st_hk['engine']} ok={st_hk['ok_count']} reanchors={re_st['reanchor_count']} game_only=True")
    finally:
        hk_mgr.stop()
    print("[SELF-TEST OK]")
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(run_self_test())
    # 若通过「以管理员重启」拉起，先等待旧进程完全退出释放热键与托盘（最多 4.5s）
    if "--wait-pid" in sys.argv:
        try:
            idx = sys.argv.index("--wait-pid")
            if idx + 1 < len(sys.argv):
                wait_for_pid_exit(int(sys.argv[idx + 1]), timeout_sec=4.5)
        except Exception:
            pass
    # 若用户勾选了「启动时自动以管理员身份运行（国服 WeGame 推荐）」且当前非管理员，自动提权一次（带防循环标记）
    if "--no-auto-elevate" not in sys.argv and not is_current_process_admin():
        try:
            boot_cfg = ConfigStore()
            if bool(boot_cfg.get("auto_elevate_admin", False)):
                ok_elev, _ = relaunch_as_admin(extra_args="--no-auto-elevate")
                if ok_elev:
                    sys.exit(0)
        except Exception:
            pass
    PoE2LabOverlayApp().run()
