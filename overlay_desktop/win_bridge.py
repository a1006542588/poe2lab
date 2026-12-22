"""纯 Win32 ctypes 系统桥接模块（100% 合规：零内存读取、零客户端注入）— v1.3.1 全面加固版.

核心能力与修复：
1. 完整 64 位 Win32 ctypes 函数签名声明（杜绝 HWND 截断与 GetMessageW 异常死循环）。
2. 全局快捷键支持自定义按键组合、即时热重绑、精确占用诊断（识别 Win32 错误 1409 冲突）与日志追踪。
3. SendInput 全面补齐硬件扫描码（MapVirtualKeyW wScan）+ 游戏帧级按键时序（等待触发键松开后再发 Ctrl+C / Enter+Ctrl+V+Enter），
   彻底解决 DirectX12 / Vulkan / 腾讯国服客户端忽略 0ms 合成按键的问题。
4. 进程名 + 窗口标题双维度识别《流放之路 2》（绝不误认 1 代，也绝不因国服标题变体漏判）。
5. 自动检测管理员权限 / UIPI 权限隔离（当 WeGame/加速器以管理员启动 PoE2 而本工具为普通权限时，支持一键提权重启）。
6. Win32 AttachThreadInput + HWND_TOPMOST 强制置顶拉起窗口，修复 F9 / Ctrl+D 被无边框游戏盖住的问题。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Any, Callable

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

# Win32 constants
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5

VK_C = 0x43
VK_D = 0x44
VK_E = 0x45
VK_M = 0x4D
VK_V = 0x56
VK_F1 = 0x70
VK_F2 = 0x71
VK_F3 = 0x72
VK_F4 = 0x73
VK_F5 = 0x74
VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79
VK_F11 = 0x7A
VK_F12 = 0x7B

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

# 标记本助手自身发出的 SendInput / keybd_event，供 WH_KEYBOARD_LL 钩子零延迟直通防自触发
POE2LAB_EXTRA_INFO = 0x504F4532  # "POE2"

# 前台焦点三态上下文（与 poe2lab_hotkey.dll 严格一致）
CTX_NONE = 0x00
CTX_GAME = 0x01
CTX_FLOATING_TOOL = 0x02
CTX_OVERLAY_UI = 0x04
FLAG_ALLOW_EXTRA_ALT = 0x01

GA_ROOT = 2

MAPVK_VK_TO_VSC = 0
SW_RESTORE = 9
SW_SHOW = 5
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002
MONITOR_DEFAULTTONEAREST = 2

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TokenElevation = 20

# Hotkey IDs
HK_PRICE_CHECK = 1001
HK_COMPARE_GEAR = 1002
HK_MAP_HUD = 1003
HK_CAMPAIGN = 1004
HK_HIDEOUT = 1005
HK_RELOAD_FILTER = 1006
HK_TOGGLE_SHOW = 1007
HK_SNIP_APPRAISE = 1008
HK_GROUND_SCAN = 1009
HK_STASH_SCAN = 1010
HK_HUD_LOCK = 1011
HK_BAG_OVERLAY = 1012
HK_BAG_LIST_NEXT = 1013
HK_MARKET_SEARCH = 1014

HOTKEY_META: list[dict[str, Any]] = [
    {"id": HK_PRICE_CHECK, "key": "price_check", "label": "悬停装备查价", "default": "Ctrl+D", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": FLAG_ALLOW_EXTRA_ALT},
    {"id": HK_MARKET_SEARCH, "key": "market_search", "label": "游戏内中文市集搜索浮窗", "default": "Alt+S", "scope": CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, "flags": 0},
    {"id": HK_COMPARE_GEAR, "key": "compare_gear", "label": "悬停换装对比", "default": "Alt+E", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_SNIP_APPRAISE, "key": "snip_appraise", "label": "截图框选识装查价", "default": "Alt+X", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_BAG_OVERLAY, "key": "bag_overlay", "label": "12×5 背包碑牌估价浮层", "default": "Alt+B", "scope": CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, "flags": 0},
    {"id": HK_BAG_LIST_NEXT, "key": "bag_list_next", "label": "到商人按 F2 逐件上架", "default": "F2", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_GROUND_SCAN, "key": "ground_scan", "label": "地面掉落 OCR 估价", "default": "Alt+G", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_STASH_SCAN, "key": "stash_scan", "label": "仓库页快照估值", "default": "Alt+V", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_HUD_LOCK, "key": "hud_lock", "label": "刷图 HUD 穿透锁/解锁", "default": "Alt+L", "scope": CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, "flags": 0},
    {"id": HK_MAP_HUD, "key": "map_hud", "label": "呼出/隐藏刷图 HUD", "default": "Alt+M", "scope": CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, "flags": 0},
    {"id": HK_CAMPAIGN, "key": "campaign", "label": "1.0 开荒清单", "default": "Alt+C", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_HIDEOUT, "key": "hideout", "label": "一键回藏身处", "default": "F5", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_RELOAD_FILTER, "key": "reload_filter", "label": "重载掉落过滤", "default": "F6", "scope": CTX_GAME | CTX_FLOATING_TOOL, "flags": 0},
    {"id": HK_TOGGLE_SHOW, "key": "toggle_show", "label": "显隐主控台", "default": "F9", "scope": CTX_GAME | CTX_FLOATING_TOOL | CTX_OVERLAY_UI, "flags": 0},
]

DEFAULT_HOTKEY_MAP: dict[str, str] = {m["key"]: m["default"] for m in HOTKEY_META}
HK_ID_TO_KEY: dict[int, str] = {m["id"]: m["key"] for m in HOTKEY_META}

POE2_WINDOW_HINTS = (
    "path of exile 2",
    "流放之路：降临",
    "流放之路:降临",
    "流放之路降临",
    "流放之路2",
    "流放之路 2",
)

# 虚拟键名映射（供自定义快捷键解析）
_KEY_NAME_TO_VK: dict[str, int] = {
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(n): ord(str(n)) for n in range(0, 10)},
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    "SPACE": VK_SPACE,
    "TAB": VK_TAB,
    "ENTER": VK_RETURN,
    "RETURN": VK_RETURN,
    "ESC": VK_ESCAPE,
    "BACKSPACE": VK_BACK,
    "`": 0xC0,
    "~": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


# 完整声明 64 位 Windows API 签名，避免 64 位句柄截断为 32 位有符号整数
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.SetEnvironmentVariableW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
kernel32.SetEnvironmentVariableW.restype = wintypes.BOOL

advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
advapi32.OpenProcessToken.restype = wintypes.BOOL
advapi32.GetTokenInformation.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
]
advapi32.GetTokenInformation.restype = wintypes.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
shell32.IsUserAnAdmin.argtypes = []
shell32.IsUserAnAdmin.restype = wintypes.BOOL
shell32.ShellExecuteW.argtypes = [
    wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int
]
shell32.ShellExecuteW.restype = wintypes.HINSTANCE

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None

# 内部剪贴板写入抑制与原生 Ctrl+C 极速通道状态（避免腾讯 ACE/TP 拦截模拟按键！）
_CLIP_LOCK = threading.Lock()
_SUPPRESS_CLIP_UNTIL: float = 0.0
_LAST_INTERNAL_CLIP: str = ""
_PRECAPTURED_ITEM_TEXT: str = ""


def parse_hotkey_combo(combo: str) -> tuple[int, int, str] | None:
    """将 'Ctrl+D' / 'Alt+E' / 'F9' / 'Ctrl+Shift+D' 解析为 (mods, vk, 规范展示名)。"""
    raw = (combo or "").strip()
    if not raw or raw.lower() in ("none", "off", "disabled", "禁用"):
        return None
    parts = [p.strip() for p in raw.replace(" ", "").split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    norm_mods: list[str] = []
    vk = 0
    key_label = ""
    for p in parts:
        up = p.upper()
        if up in ("CTRL", "CONTROL"):
            if not (mods & MOD_CONTROL):
                mods |= MOD_CONTROL
                norm_mods.append("Ctrl")
        elif up in ("ALT", "MENU"):
            if not (mods & MOD_ALT):
                mods |= MOD_ALT
                norm_mods.append("Alt")
        elif up == "SHIFT":
            if not (mods & MOD_SHIFT):
                mods |= MOD_SHIFT
                norm_mods.append("Shift")
        elif up in _KEY_NAME_TO_VK:
            vk = _KEY_NAME_TO_VK[up]
            key_label = up
        else:
            return None
    if not vk:
        return None
    canonical = "+".join(norm_mods + [key_label])
    return (mods | MOD_NOREPEAT, vk, canonical)


def is_current_process_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def strip_pyinstaller_env() -> int:
    """从当前进程 Win32 PEB 与 os.environ 中彻底清除 PyInstaller 6.x 注入的 _PYI_* 变量。

    关键防坑：若不清除，以管理员权限重启 (ShellExecuteW 'runas') 启动的新进程会继承旧进程的
    _PYI_APPLICATION_HOME_DIR (_MEIxxxx)，导致旧进程退出清理 _MEI 时把新进程的 ui/index.html 删光，
    同时触发「Failed to remove temporary directory」警告与「404 Not Found: index.html」！
    """
    removed = 0
    for k in list(os.environ.keys()):
        ku = k.upper()
        if ku.startswith("_PYI_") or ku in ("TCL_LIBRARY", "TK_LIBRARY"):
            os.environ.pop(k, None)
            try:
                kernel32.SetEnvironmentVariableW(k, None)
            except Exception:
                pass
            removed += 1
    return removed


def wait_for_pid_exit(pid: int, timeout_sec: float = 4.5) -> None:
    """等待旧进程（非提权实例）完全退出并释放全局热键/托盘/文件锁后再启动新实例。"""
    if not pid or pid <= 0 or pid == os.getpid():
        return
    try:
        SYNCHRONIZE = 0x00100000
        hproc = kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if not hproc:
            return
        try:
            kernel32.WaitForSingleObject(hproc, int(max(500, timeout_sec * 1000)))
        finally:
            kernel32.CloseHandle(hproc)
    except Exception:
        time.sleep(0.6)


def relaunch_as_admin(parent_hwnd: int = 0, extra_args: str = "") -> tuple[bool, str]:
    """通过 Windows UAC 一键以管理员权限重启桌面助手（解决 WeGame/加速器提权游戏导致的 UIPI 热键拦截）。"""
    try:
        if is_current_process_admin():
            return False, "当前已经是管理员权限运行，无需重复重启！"

        # 必须在 ShellExecuteW 之前彻底剥离 _PYI_* 环境变量，避免继承旧进程环境
        strip_pyinstaller_env()
        cur_pid = os.getpid()
        tail = f" {extra_args.strip()}" if (extra_args or "").strip() else ""
        if getattr(sys, "frozen", False):
            exe = os.path.abspath(sys.executable)
            params = f"--wait-pid {cur_pid}{tail}"
        else:
            exe = os.path.abspath(sys.executable)
            script = os.path.abspath(sys.argv[0])
            params = f'"{script}" --wait-pid {cur_pid}{tail}'
        if not os.path.isfile(exe):
            return False, f"找不到主程序路径：{exe}"

        # 临时取消父窗置顶，防止 Windows UAC 弹窗被置顶悬浮窗遮挡导致超时或误取消
        if parent_hwnd:
            try:
                user32.SetWindowPos(parent_hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            except Exception:
                pass

        workdir = os.path.dirname(exe) or None
        ctypes.set_last_error(0)
        rc = int(shell32.ShellExecuteW(parent_hwnd or None, "runas", exe, params, workdir, SW_SHOW) or 0)
        if rc > 32:
            return True, "已请求管理员权限重启，旧窗口将自动退出并切换至提权模式…"
        err_map = {
            5: "管理员权限请求被拒绝或在 UAC 弹窗中点击了取消",
            2: "找不到可执行文件（请确认未删除安装目录）",
            3: "安装目录路径无效",
            1223: "您取消了系统管理员权限弹窗",
        }
        last_err = int(ctypes.get_last_error() or 0)
        reason = err_map.get(rc) or err_map.get(last_err) or f"系统未允许提权启动 (code={rc}/{last_err})，也可右键桌面快捷方式选择「以管理员身份运行」"
        # 若取消 UAC，恢复父窗置顶
        if parent_hwnd:
            try:
                user32.SetWindowPos(parent_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            except Exception:
                pass
        return False, reason
    except Exception as exc:
        return False, f"提权重启失败：{str(exc)[:100]}"


def _get_hwnd_process_info(hwnd: int) -> tuple[int, str]:
    """获取指定窗口的 (pid, 进程完整路径小写)。"""
    if not hwnd:
        return 0, ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return 0, ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return int(pid.value), ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        sz = wintypes.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
            return int(pid.value), buf.value.lower()
    finally:
        kernel32.CloseHandle(hproc)
    return int(pid.value), ""


def _is_pid_elevated(pid: int) -> bool | None:
    """检测目标 PID 是否以管理员权限运行；若因权限不足打不开进程，返回 True（大概率是高权限进程）。"""
    if not pid:
        return None
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hproc:
        err = ctypes.get_last_error()
        return True if err == 5 else None
    try:
        htok = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(hproc, TOKEN_QUERY, ctypes.byref(htok)):
            err = ctypes.get_last_error()
            return True if err == 5 else None
        try:
            elev = wintypes.DWORD(0)
            ret_len = wintypes.DWORD(0)
            if advapi32.GetTokenInformation(
                htok, TokenElevation, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(ret_len)
            ):
                return bool(elev.value)
        finally:
            kernel32.CloseHandle(htok)
    finally:
        kernel32.CloseHandle(hproc)
    return None


def get_window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_window_class(hwnd: int) -> str:
    """读取 Win32 窗口类名（内核只读元数据，100% 免疫腾讯 ACE 屏蔽 OpenProcess 与 UIPI）。"""
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(128)
    n = user32.GetClassNameW(hwnd, buf, 128)
    return buf.value if n > 0 else ""


def get_foreground_window_info() -> tuple[int, str]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    return int(hwnd), get_window_title(int(hwnd))


_NON_GAME_CLASSES = frozenset({
    "CabinetWClass",
    "ExploreWClass",
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Chrome_WidgetWin_1",
    "Chrome_WidgetWin_0",
    "Chrome_WidgetWin_2",
    "MozillaWindowClass",
    "360se6_Frame",
    "SeChrome_WidgetWin_1",
    "QQBrowser_WidgetWin_1",
    "SE_SogouExplorerFrame",
    "IEFrame",
    "OperaWindowClass",
    "TXGuiFoundation",
    "WeChatMainWndForPC",
    "ChatWnd",
    "Notepad",
    "ApplicationFrameWindow",
    "Windows.UI.Core.CoreWindow",
    "TaskManagerWindow",
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
})

_NON_GAME_EXES = frozenset({
    "explorer.exe",
    "chrome.exe",
    "msedge.exe",
    "msedgewebview2.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "vivaldi.exe",
    "qqbrowser.exe",
    "360se.exe",
    "360chrome.exe",
    "360chromex.exe",
    "quark.exe",
    "sogouexplorer.exe",
    "2345explorer.exe",
    "ucbrowser.exe",
    "liebao.exe",
    "centbrowser.exe",
    "arc.exe",
    "waterfox.exe",
    "qq.exe",
    "wechat.exe",
    "weixin.exe",
    "code.exe",
    "notepad.exe",
})

_NON_GAME_TITLE_KEYWORDS = (
    "poe2 lab",
    "poe2lab",
    "流放实验室",
    "市集",
    "交易",
    "trade",
    "pathofexile.com",
    "poe.game.qq.com",
    "edge",
    "chrome",
    "firefox",
    "浏览器",
    "browser",
    "brave",
    "opera",
    "vivaldi",
    "quark",
    "夸克",
    "sogou",
    "搜狗",
    "waterfox",
    "visual studio",
    "bilibili",
)


def is_poe2_window(hwnd: int, *, allow_open_process: bool = True) -> bool:
    """窗口类名(POEWindowClass) + 进程路径 + 标题三维度判定《流放之路 2》窗口。

    关键加固：
    1. 优先识别官方 `POEWindowClass`（国际服与腾讯国服 WeGame 实测共用），100% 免疫腾讯 ACE 拦截 OpenProcess！
    2. 严格排除 PoE1（标题精确为 Path of Exile / 流放之路，或路径含 (511) / \\流放之路\\）。
    3. 严格排除资源管理器文件夹、各类主流与国产浏览器（Chrome/Edge/Firefox/Brave/Quark/360/QQBrowser 等）、
       网页市集/交易页面（标题含 市集/交易/trade/pathofexile.com/poe.game.qq.com 等）、QQ/微信、WeGame 启动器。
    """
    if not hwnd:
        return False
    root = int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
    cls = get_window_class(root)
    title = get_window_title(root)
    low = (title or "").strip().lower()

    if "poe2 lab" in low or "流放实验室" in low or "poe2lab" in low:
        return False

    # 第一通道：官方 PoE2 Win32 类名（国际服 PathOfExile.exe & 腾讯国服 PathOfExile_x64.exe 均使用 POEWindowClass）
    if cls == "POEWindowClass":
        if low in ("path of exile", "流放之路"):
            return False
        if allow_open_process:
            _, proc_path = _get_hwnd_process_info(root)
            if proc_path and ("(511)" in proc_path or "\\流放之路\\" in proc_path):
                return False
        return True

    # 快速排除系统外壳/浏览器/网页市集/聊天软件（非 POEWindowClass 绝不允许网页市集与浏览器误判为游戏！）
    if cls in _NON_GAME_CLASSES:
        return False
    if any(b in low for b in _NON_GAME_TITLE_KEYWORDS):
        return False

    if allow_open_process:
        _, proc_path = _get_hwnd_process_info(root)
        exe_name = os.path.basename(proc_path) if proc_path else ""
        if exe_name:
            if (
                exe_name in _NON_GAME_EXES
                or "poe2lab" in exe_name
                or "patcher" in exe_name
                or "launcher" in exe_name
                or "wegame" in exe_name
                or "browser" in exe_name
                or "cefclient" in exe_name
                or "webview" in exe_name
            ):
                return False
            if "pathofexile" in exe_name or exe_name.startswith("poe2"):
                if "(511)" in proc_path or "\\流放之路\\" in proc_path:
                    return False
                return True
            return False

    # 仅在内核反作弊拒绝 OpenProcess（exe_name 为空）且类名与标题均非系统外壳/浏览器/网页市集时按标题兜底
    return low == "poe2" or any(h in low for h in POE2_WINDOW_HINTS)


def is_poe2_foreground() -> bool:
    hwnd, _ = get_foreground_window_info()
    return is_poe2_window(hwnd)


def find_poe2_window() -> int:
    """在所有可见顶层窗口中定位当前正在运行的《流放之路 2》窗口句柄。"""
    found_hwnd = 0

    def _cb(hwnd, _lp):
        nonlocal found_hwnd
        if user32.IsWindowVisible(hwnd) and is_poe2_window(int(hwnd)):
            found_hwnd = int(hwnd)
            return False
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return found_hwnd


def check_uipi_status() -> dict[str, Any]:
    """检测本助手与正在运行的 PoE2 进程之间是否存在 Windows UIPI 权限隔离。"""
    is_admin = is_current_process_admin()
    poe_hwnd = find_poe2_window()
    poe_pid = 0
    poe_elevated: bool | None = None
    poe_title = ""
    if poe_hwnd:
        poe_title = get_window_title(poe_hwnd)
        poe_pid, _ = _get_hwnd_process_info(poe_hwnd)
        poe_elevated = _is_pid_elevated(poe_pid)
    else:
        # 即使窗口最小化也扫描进程列表检查是否运行着提权 PoE2
        try:
            proc = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, encoding="gbk", errors="ignore",
                creationflags=0x08000000, timeout=4,
            )
            for ln in (proc.stdout or "").splitlines():
                cols = [c.strip('"') for c in ln.split(",")]
                if len(cols) >= 2:
                    nm = cols[0].lower()
                    if "poe2lab" not in nm and "patcher" not in nm and ("pathofexile" in nm or "poe2" in nm):
                        try:
                            poe_pid = int(cols[1])
                            poe_elevated = _is_pid_elevated(poe_pid)
                            break
                        except Exception:
                            pass
        except Exception:
            pass
    uipi_blocked = bool(poe_elevated is True and not is_admin)
    return {
        "is_admin": is_admin,
        "poe2_found": bool(poe_hwnd or poe_pid),
        "poe2_hwnd": poe_hwnd,
        "poe2_title": poe_title,
        "poe2_elevated": poe_elevated,
        "uipi_blocked": uipi_blocked,
    }


def focus_window(hwnd: int) -> bool:
    """使用 AttachThreadInput 安全切回目标窗口焦点（突破 Windows 前台焦点锁）。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        fg = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        attached_fg = False
        attached_tgt = False
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid and tgt_tid != fg_tid:
            attached_tgt = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
        try:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached_tgt:
                user32.AttachThreadInput(cur_tid, tgt_tid, False)
            if attached_fg:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
        return True
    except Exception:
        return False


def force_bring_overlay_front(hwnd: int, always_on_top: bool = True) -> bool:
    """将悬浮窗可靠拉到无边框全屏游戏最前方并获取焦点。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        user32.ShowWindow(hwnd, SW_RESTORE if user32.IsIconic(hwnd) else SW_SHOW)
        z_flag = HWND_TOPMOST if always_on_top else HWND_NOTOPMOST
        user32.SetWindowPos(hwnd, z_flag, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        return focus_window(hwnd)
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int]:
    """获取当前鼠标指针全局屏幕物理像素坐标 (x, y)。"""
    pt = wintypes.POINT(0, 0)
    if user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    return 400, 300


def get_monitor_work_area(x: int, y: int) -> tuple[int, int, int, int]:
    """获取指定坐标所在显示器的可用工作区 (left, top, right, bottom)，完整支持多屏与高 DPI。"""
    try:
        pt = wintypes.POINT(int(x), int(y))
        hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcWork
                return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        pass
    w = int(user32.GetSystemMetrics(0) or 1920)
    h = int(user32.GetSystemMetrics(1) or 1080)
    return 0, 0, w, h


def get_window_size(hwnd: int, default_w: int = 440, default_h: int = 560) -> tuple[int, int]:
    """读取窗口当前真实像素宽高（自动适配高 DPI 缩放后的实际窗口尺寸）。"""
    if hwnd and user32.IsWindow(hwnd):
        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            w = int(rect.right - rect.left)
            h = int(rect.bottom - rect.top)
            if w > 120 and h > 120:
                return w, h
    return default_w, default_h


def set_window_opacity(hwnd: int, opacity: float = 0.90, tool_window: bool = False) -> bool:
    """使用 Win32 WS_EX_LAYERED + SetLayeredWindowAttributes 为悬浮窗设置硬件加速半透明。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        clamped = max(0.30, min(1.0, float(opacity)))
        alpha = int(round(clamped * 255))
        ex = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
        new_ex = ex | WS_EX_LAYERED
        if tool_window:
            new_ex |= WS_EX_TOOLWINDOW
        if new_ex != ex:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)
        return bool(user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA))
    except Exception:
        return False


def set_window_clickthrough(
    hwnd: int,
    enabled: bool = True,
    opacity: float | None = None,
    tool_window: bool = True,
) -> bool:
    """开启/关闭 Win32 硬件鼠标穿透（WS_EX_TRANSPARENT | WS_EX_LAYERED），刷图时点击直穿游戏不误触。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        ex = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
        new_ex = ex | WS_EX_LAYERED
        if tool_window:
            new_ex |= WS_EX_TOOLWINDOW
        if enabled:
            new_ex |= WS_EX_TRANSPARENT
        else:
            new_ex &= ~WS_EX_TRANSPARENT
        if new_ex != ex:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)
        if opacity is not None:
            clamped = max(0.25, min(1.0, float(opacity)))
            user32.SetLayeredWindowAttributes(hwnd, 0, int(round(clamped * 255)), LWA_ALPHA)
        return True
    except Exception:
        return False


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """读取窗口当前屏幕物理像素矩形 (left, top, width, height)。"""
    if hwnd and user32.IsWindow(hwnd):
        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top)
    return None


def get_window_monitor_rect(hwnd: int = 0) -> tuple[int, int, int, int]:
    """获取指定窗口所在显示器的完整屏幕矩形 (left, top, width, height)。"""
    try:
        if hwnd and user32.IsWindow(hwnd):
            rect = get_window_rect(hwnd)
            if rect and rect[2] > 0 and rect[3] > 0:
                cx = rect[0] + rect[2] // 2
                cy = rect[1] + rect[3] // 2
                return get_monitor_full_rect(cx, cy)
    except Exception:
        pass
    mx, my = get_cursor_pos()
    return get_monitor_full_rect(mx, my)


def get_monitor_full_rect(x: int = 0, y: int = 0) -> tuple[int, int, int, int]:
    """获取所在显示器的完整屏幕区域 (left, top, width, height)，供全屏框选截图与地面掉落浮层使用。"""
    try:
        pt = wintypes.POINT(int(x), int(y))
        hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcMonitor
                return int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top)
    except Exception:
        pass
    w = int(user32.GetSystemMetrics(0) or 1920)
    h = int(user32.GetSystemMetrics(1) or 1080)
    return 0, 0, w, h


def position_floating_window(
    hwnd: int,
    x: int,
    y: int,
    width: int | None = None,
    height: int | None = None,
    *,
    opacity: float = 0.85,
    clickthrough: bool = False,
    activate: bool = False,
) -> bool:
    """将透明悬浮 HUD / 浮层置顶并定位到任意屏幕坐标（支持鼠标穿透与不抢焦点）。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        set_window_clickthrough(hwnd, enabled=clickthrough, opacity=opacity, tool_window=True)
        flags = SWP_SHOWWINDOW | (0 if activate else SWP_NOACTIVATE)
        if width is None or height is None:
            flags |= SWP_NOSIZE
            w, h = 0, 0
        else:
            w, h = max(120, int(width)), max(48, int(height))
        user32.SetWindowPos(hwnd, HWND_TOPMOST, int(x), int(y), w, h, flags)
        if activate:
            focus_window(hwnd)
        return True
    except Exception:
        return False


def _get_window_dpi_scale(hwnd: int) -> float:
    """获取窗口所在显示器的 DPI 缩放倍率（1.0 / 1.25 / 1.5 / 1.75 / 2.0），用于防止高 DPI 下查价窗超屏裁底。"""
    try:
        fn = getattr(user32, "GetDpiForWindow", None)
        if fn and hwnd and user32.IsWindow(hwnd):
            dpi = int(fn(hwnd) or 96)
            if 72 <= dpi <= 384:
                return max(1.0, min(2.0, dpi / 96.0))
    except Exception:
        pass
    return 1.0


def compute_cursor_popup_pos(mx: int, my: int, width: int, height: int) -> tuple[int, int]:
    """根据鼠标位置与当前屏幕工作区智能计算悬浮查价窗左上角坐标：
    水平方向贴物品旁（防遮挡背包/装备提示），垂直方向稳定锚定在屏幕上中偏上黄金视线带，
    绝不随底部背包/仓库物品沉到屏幕最下方导致价格区不可见或被裁切。
    """
    left, top, right, bottom = get_monitor_work_area(mx, my)
    work_h = max(300, bottom - top)
    margin = 12
    top_pad = 16
    bottom_pad = max(28, int(work_h * 0.05))

    # 水平方向优先贴鼠标右侧弹出，若右侧空间不足（如右侧背包区）则自动翻到鼠标左侧
    if mx + 24 + width <= right - margin:
        px = mx + 24
    elif mx - 24 - width >= left + margin:
        px = mx - 24 - width
    else:
        px = max(left + margin, right - width - margin)

    # 垂直方向稳定停靠在黄金视线带（顶边最多位于工作区顶部 ~18% 或垂直略偏上居中处），不随底部物品下坠
    comfort_y = top + max(top_pad, min(int((work_h - height) * 0.28), int(work_h * 0.18)))
    py = min(max(top + top_pad, my - 120), comfort_y)
    max_py = bottom - height - bottom_pad
    if max_py < top + top_pad:
        py = top + top_pad
    else:
        py = max(top + top_pad, min(py, max_py))
    return int(px), int(py)


def show_popup_near_cursor(
    hwnd: int,
    mx: int,
    my: int,
    *,
    opacity: float = 0.90,
    width: int = 0,
    height: int = 0,
) -> tuple[int, int]:
    """将悬浮查价窗自适应 DPI 缩放至安全工作区尺寸、锚定在视线舒适高度并强制置顶于无边框游戏之上。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return 0, 0
    try:
        wl, wt, wr, wb = get_monitor_work_area(mx, my)
        work_w = max(640, wr - wl)
        work_h = max(480, wb - wt)
        dpi_scale = _get_window_dpi_scale(hwnd)
        # 无论 100%/125%/150%/175% DPI，窗口高度硬上限不超过可用工作区的 84%，根治底部价格不可见
        max_w = max(420, min(int(work_w * 0.48), work_w - 32))
        max_h = max(460, min(int(work_h * 0.84), work_h - 44))
        ideal_w = min(max_w, max(460, int(round(540 * dpi_scale))))
        ideal_h = min(max_h, max(520, int(round(680 * dpi_scale))))
        cur_w, cur_h = get_window_size(hwnd, width or ideal_w, height or ideal_h)

        if width > 120 and height > 120:
            use_w = min(max_w, max(420, int(width)))
            use_h = min(max_h, max(440, int(height)))
        else:
            use_w = max(cur_w, ideal_w) if cur_w < ideal_w - 10 else cur_w
            use_h = max(cur_h, ideal_h) if cur_h < ideal_h - 10 else cur_h
            use_w = min(use_w, max_w)
            use_h = min(use_h, max_h)

        need_resize = (abs(use_w - cur_w) > 4) or (abs(use_h - cur_h) > 4) or (width > 120 and height > 120)
        px, py = compute_cursor_popup_pos(mx, my, use_w, use_h)
        set_window_opacity(hwnd, opacity=opacity, tool_window=True)
        flags = SWP_SHOWWINDOW | (0 if need_resize else SWP_NOSIZE)
        user32.ShowWindow(hwnd, SW_SHOW)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, px, py, use_w, use_h, flags)
        focus_window(hwnd)
        return px, py
    except Exception:
        return 0, 0


def get_clipboard_text() -> str:
    # 兼容多浮窗并发（如同时开启腾讯官方 AI 助手短暂锁剪贴板）：最长优雅重试 ~400ms
    for _ in range(16):
        if user32.OpenClipboard(0):
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        time.sleep(0.025)
    return ""


def _is_own_overlay_title(title: str) -> bool:
    low = (title or "").lower()
    return "流放实验室" in low or "poe2 lab" in low or "poe2lab" in low


def suppress_clipboard_watcher(seconds: float = 1.2) -> None:
    global _SUPPRESS_CLIP_UNTIL
    with _CLIP_LOCK:
        _SUPPRESS_CLIP_UNTIL = max(_SUPPRESS_CLIP_UNTIL, time.monotonic() + max(0.2, seconds))


def set_clipboard_text(text: str) -> bool:
    global _LAST_INTERNAL_CLIP
    val = text or ""
    with _CLIP_LOCK:
        _LAST_INTERNAL_CLIP = val
    suppress_clipboard_watcher(1.1)
    data = val.encode("utf-16-le") + b"\x00\x00"
    for _ in range(12):
        if user32.OpenClipboard(0):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                if not hmem:
                    return False
                ptr = kernel32.GlobalLock(hmem)
                if not ptr:
                    return False
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    kernel32.GlobalUnlock(hmem)
                user32.SetClipboardData(CF_UNICODETEXT, hmem)
                return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.02)
    return False


def set_clipboard_image_data_url(data_url: str) -> bool:
    """将 Canvas 生成的 PNG Data URL 直接写入 Windows 剪贴板（CF_DIB），玩家去 QQ 群/微信按 Ctrl+V 即可直接发图！"""
    import base64
    import io
    from PIL import Image

    raw = (data_url or "").strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    if not raw:
        return False
    try:
        img = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="BMP")
        dib = buf.getvalue()[14:]  # 剥离 14 字节 BITMAPFILEHEADER 得到标准 CF_DIB
    except Exception:
        return False

    CF_DIB = 8
    suppress_clipboard_watcher(1.2)
    for _ in range(12):
        if user32.OpenClipboard(0):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib))
                if not hmem:
                    return False
                ptr = kernel32.GlobalLock(hmem)
                if not ptr:
                    return False
                try:
                    ctypes.memmove(ptr, dib, len(dib))
                finally:
                    kernel32.GlobalUnlock(hmem)
                user32.SetClipboardData(CF_DIB, hmem)
                return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.02)
    return False


def _send_single_key(vk: int, is_up: bool) -> int:
    """发送带真实硬件扫描码 (wScan) + POE2LAB_EXTRA_INFO 标记的单次键盘事件，兼容 PoE2 DX12/Vulkan/国服客户端。"""
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.wScan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFFFF
    flags = KEYEVENTF_KEYUP if is_up else 0
    if vk in (VK_RCONTROL, VK_RMENU):
        flags |= KEYEVENTF_EXTENDEDKEY
    inp.union.ki.dwFlags = flags
    inp.union.ki.dwExtraInfo = POE2LAB_EXTRA_INFO
    return int(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)))


def _send_single_scancode(vk: int, is_up: bool) -> int:
    """纯硬件扫描码模式（KEYEVENTF_SCANCODE, wVk=0），供部分 DirectInput / 国服 ACE 通道兜底。"""
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFFFF
    if not scan:
        return _send_single_key(vk, is_up)
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = 0
    inp.union.ki.wScan = scan
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if is_up else 0)
    if vk in (VK_RCONTROL, VK_RMENU):
        flags |= KEYEVENTF_EXTENDEDKEY
    inp.union.ki.dwFlags = flags
    inp.union.ki.dwExtraInfo = POE2LAB_EXTRA_INFO
    return int(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)))


def _is_vk_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _is_alt_held() -> bool:
    return _is_vk_down(VK_LMENU) or _is_vk_down(VK_RMENU) or _is_vk_down(VK_MENU)


def _wait_trigger_keys_released(vks: list[int], max_wait: float = 0.24) -> None:
    """短暂等待玩家松开触发热键的字母/功能键（避免玩家手指未抬起时发送 Ctrl+C 被吞）。"""
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        if not any(_is_vk_down(v) for v in vks):
            break
        time.sleep(0.015)


def _release_modifiers() -> None:
    for vk in (VK_LMENU, VK_RMENU, VK_MENU, VK_LSHIFT, VK_RSHIFT, VK_SHIFT, VK_LCONTROL, VK_RCONTROL, VK_CONTROL):
        if _is_vk_down(vk):
            _send_single_key(vk, True)
    time.sleep(0.022)


def _send_chord(mod_vk: int, key_vk: int) -> None:
    """按游戏帧级安全时序发送组合键（如 Ctrl+C / Ctrl+V），每步间隔 25–35ms 确保游戏引擎必采样。"""
    _send_single_key(mod_vk, False)
    time.sleep(0.028)
    _send_single_key(key_vk, False)
    time.sleep(0.036)
    _send_single_key(key_vk, True)
    time.sleep(0.022)
    _send_single_key(mod_vk, True)


def _send_chord_scancode(mod_vk: int, key_vk: int) -> None:
    """纯硬件扫描码组合键通道（KEYEVENTF_SCANCODE），适配国服客户端与 DirectInput。"""
    _send_single_scancode(mod_vk, False)
    time.sleep(0.028)
    _send_single_scancode(key_vk, False)
    time.sleep(0.038)
    _send_single_scancode(key_vk, True)
    time.sleep(0.022)
    _send_single_scancode(mod_vk, True)


def _tap_key(vk: int) -> None:
    _send_single_key(vk, False)
    time.sleep(0.032)
    _send_single_key(vk, True)


def _send_chord_keybd_event(mod_vk: int, key_vk: int) -> None:
    """Win32 传统 keybd_event 兜底通道（带 POE2LAB_EXTRA_INFO 防自触发）。"""
    mod_scan = user32.MapVirtualKeyW(mod_vk, MAPVK_VK_TO_VSC) & 0xFF
    key_scan = user32.MapVirtualKeyW(key_vk, MAPVK_VK_TO_VSC) & 0xFF
    user32.keybd_event(mod_vk, mod_scan, 0, POE2LAB_EXTRA_INFO)
    time.sleep(0.03)
    user32.keybd_event(key_vk, key_scan, 0, POE2LAB_EXTRA_INFO)
    time.sleep(0.038)
    user32.keybd_event(key_vk, key_scan, KEYEVENTF_KEYUP, POE2LAB_EXTRA_INFO)
    time.sleep(0.025)
    user32.keybd_event(mod_vk, mod_scan, KEYEVENTF_KEYUP, POE2LAB_EXTRA_INFO)


def _send_triple_chord(mod1_vk: int, mod2_vk: int, key_vk: int) -> None:
    """发送三键组合（例如 PoE2 原生高级复制 Ctrl+Alt+C，一次连同 T 阶一起捕获）。"""
    _send_single_key(mod1_vk, False)
    time.sleep(0.025)
    _send_single_key(mod2_vk, False)
    time.sleep(0.025)
    _send_single_key(key_vk, False)
    time.sleep(0.038)
    _send_single_key(key_vk, True)
    time.sleep(0.022)
    _send_single_key(mod2_vk, True)
    time.sleep(0.022)
    _send_single_key(mod1_vk, True)


def _poll_clipboard_change(marker: str, tries: int = 8, interval: float = 0.035, seq_before: int = 0) -> str:
    for _ in range(tries):
        time.sleep(interval)
        if seq_before:
            cur_seq = int(user32.GetClipboardSequenceNumber() or 0)
            if cur_seq == seq_before:
                continue
        cur = get_clipboard_text()
        if cur and cur != marker:
            return cur
    return ""


def capture_hovered_item_text(trigger_vk: int = 0) -> tuple[str, dict[str, Any]]:
    """捕获鼠标悬停的 PoE2 装备文本（零内存读取）。

    - trigger_vk == -1：来自原生 Ctrl+C / Ctrl+Alt+C 剪贴板极速监听（0 模拟按键，100% 免疫腾讯 ACE 反作弊拦截！）
    - trigger_vk >= 0：来自 Ctrl+D / Alt+E 热键，依次尝试：
        1) 保留物理 Ctrl 按住状态直接轻点 C（不破坏玩家手按的 Ctrl 状态）
        2) 发送完整硬件扫描码 Ctrl+Alt+C（连带 PoE2 T 阶）
        3) 传统 keybd_event(Ctrl+C) 兜底
    """
    global _PRECAPTURED_ITEM_TEXT
    diag: dict[str, Any] = {"uipi_blocked": False, "source": ""}

    # 极速通道：玩家在游戏内直接按原生 Ctrl+C / Ctrl+Alt+C 触发，不碰剪贴板、不发模拟按键！
    if trigger_vk == -1:
        with _CLIP_LOCK:
            txt = _PRECAPTURED_ITEM_TEXT
            _PRECAPTURED_ITEM_TEXT = ""
        if not txt:
            txt = get_clipboard_text()
        if txt and looks_like_poe2_item(txt):
            diag["source"] = "native_ctrl_c"
            return txt, diag
        return "", diag

    # 若当前焦点不在《流放之路 2》（例如被本悬浮窗、或腾讯官方 AI 助手/WeGame 浮窗抢走了焦点），先切回游戏窗口再发复制！
    fg_hwnd, fg_title = get_foreground_window_info()
    if _is_own_overlay_title(fg_title) or (fg_hwnd and not is_poe2_window(fg_hwnd)):
        poe_hwnd = find_poe2_window()
        if poe_hwnd and poe_hwnd != fg_hwnd:
            focus_window(poe_hwnd)
            time.sleep(0.085)

    suppress_clipboard_watcher(2.0)
    marker = "__POE2LAB_CAPTURE_SENTINEL__"
    prev_clip = get_clipboard_text()
    set_clipboard_text(marker)
    seq_after_marker = int(user32.GetClipboardSequenceNumber() or 0)
    suppress_clipboard_watcher(2.0)

    # 等待触发字母键（如 D/E）松开（不强等 Alt 过久，避免按住 Alt 看词缀阶位按 Ctrl+D 卡顿）
    wait_list = []
    if trigger_vk and trigger_vk > 0:
        wait_list.append(trigger_vk)
    if wait_list:
        _wait_trigger_keys_released(wait_list, max_wait=0.16)

    # 若物理 Alt/Shift 被按住，仅在非 Ctrl+Alt 场景先松开 Shift 避免干扰复制
    for vk in (VK_LSHIFT, VK_RSHIFT, VK_SHIFT):
        if _is_vk_down(vk):
            _send_single_key(vk, True)
    time.sleep(0.018)

    captured = ""
    # 第 1 轮：显式补按 Ctrl 再点 C（彻底消除玩家手指中途抬起 Ctrl 导致单发 C 误开角色面板的竞态！）
    phys_ctrl = _is_vk_down(VK_LCONTROL) or _is_vk_down(VK_RCONTROL) or _is_vk_down(VK_CONTROL)
    if phys_ctrl:
        # 显式补发 LCONTROL DOWN 保证 C 期间 Ctrl 必为按下态，再点 C，若玩家没松开不发多余 Ctrl UP
        _send_single_key(VK_LCONTROL, False)
        time.sleep(0.015)
        _tap_key(VK_C)
        if not (_is_vk_down(VK_LCONTROL) or _is_vk_down(VK_RCONTROL)):
            _send_single_key(VK_LCONTROL, True)
    else:
        _send_chord(VK_LCONTROL, VK_C)
    captured = _poll_clipboard_change(marker, tries=6, interval=0.032, seq_before=seq_after_marker)
    if captured:
        diag["source"] = "captured_stage1_ctrl_c"

    # 第 2 轮：释放所有修饰键，发送完整标准 Ctrl+C（带硬件扫描码）
    if not captured:
        _release_modifiers()
        time.sleep(0.028)
        _send_chord(VK_LCONTROL, VK_C)
        captured = _poll_clipboard_change(marker, tries=7, interval=0.032, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage2_full_ctrl_c"

    # 第 3 轮：发 PoE2 原生高级复制 Ctrl+Alt+C（连带 T 阶）
    if not captured:
        _release_modifiers()
        time.sleep(0.028)
        _send_triple_chord(VK_LCONTROL, VK_LMENU, VK_C)
        captured = _poll_clipboard_change(marker, tries=7, interval=0.032, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage3_ctrl_alt_c"

    # 第 4 轮：纯硬件扫描码 KEYEVENTF_SCANCODE Ctrl+C（适配 DirectInput / 国服客户端）
    if not captured:
        _release_modifiers()
        time.sleep(0.028)
        _send_chord_scancode(VK_LCONTROL, VK_C)
        captured = _poll_clipboard_change(marker, tries=6, interval=0.032, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage4_scancode"

    # 第 5 轮：Win32 传统 keybd_event 兜底通道
    if not captured:
        _release_modifiers()
        time.sleep(0.028)
        _send_chord_keybd_event(VK_CONTROL, VK_C)
        captured = _poll_clipboard_change(marker, tries=6, interval=0.032, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage5_keybd_event"

    if not captured:
        uipi = check_uipi_status()
        diag["uipi_blocked"] = bool(uipi.get("uipi_blocked"))
        # 恢复用户原剪贴板内容（不残留 sentinel），但严禁静默拿旧剪贴板物品伪装成当前悬停装备！
        if prev_clip and prev_clip != marker:
            set_clipboard_text(prev_clip)
        diag["source"] = "capture_failed"
        diag["error"] = (
            "检测到《流放之路 2》以管理员权限运行或被权限隔离，请点击「以管理员重启」后再按查价热键！"
            if diag["uipi_blocked"]
            else "未检测到鼠标悬停物品（国服若遇 ACE 拦截模拟按键，可直接悬停装备按原生 Ctrl+C 自动查价）"
        )
        return "", diag
    return captured, diag


def looks_like_poe2_item(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 16 or len(t) > 12000:
        return False
    strong_headers = (
        "Item Class:",
        "Rarity:",
        "物品类别:",
        "物品类别：",
        "物品分类:",
        "物品分类：",
        "物品種類:",
        "物品種類：",
        "物品种类:",
        "物品种类：",
        "稀 有 度:",
        "稀 有 度：",
        "稀有度:",
        "稀有度：",
    )
    if any(s in t for s in strong_headers):
        return True
    # 兜底：若缺失首行（极少数截断复制），仅当同时具备分割线和官方核心字段时才放行，绝不误认聊天/Markdown 文本
    if "--------" in t:
        field_signals = (
            "Item Level:",
            "物品等级:",
            "物品等级：",
            "Waystone Tier:",
            "引路石阶数",
            "Stack Size:",
            "堆叠数量",
            "Uses Remaining:",
            "剩余次数",
        )
        return any(f in t for f in field_signals)
    return False


def send_single_chat_command(command: str, target_hwnd: int = 0, trigger_vk: int = 0) -> tuple[bool, str]:
    """向 PoE2 聊天框发送严格单键单动作官方指令（带硬件扫描码 + 帧级时序）。"""
    cmd = (command or "").replace("\r", " ").replace("\n", " ").strip()
    if not cmd or len(cmd) > 140:
        return False, "指令为空或长度超限"

    allowed_prefixes = (
        "/hideout",
        "/reloaditemfilter",
        "/remaining",
        "/deaths",
        "/passives",
        "/played",
        "/oos",
        "/exit",
        "/clear",
        "/invite ",
        "/tradewith ",
        "/kick ",
    )
    is_safe_slash = cmd.startswith("/") and any(cmd.lower().startswith(p) for p in allowed_prefixes)
    is_safe_whisper = cmd.startswith("@") and " " in cmd and len(cmd.split(" ", 1)[0]) >= 2
    if not (is_safe_slash or is_safe_whisper):
        return False, f"指令 {cmd[:32]} 不在官方安全白名单内"

    game_hwnd = target_hwnd if (target_hwnd and is_poe2_window(target_hwnd)) else 0
    if not is_poe2_foreground():
        if not game_hwnd:
            game_hwnd = find_poe2_window()
        if game_hwnd:
            focus_window(game_hwnd)
            time.sleep(0.10)

    if not is_poe2_foreground():
        return False, "当前未检测到《流放之路 2》游戏前台窗口，已跳过发送"

    uipi = check_uipi_status()
    if uipi.get("uipi_blocked"):
        return False, "游戏正以管理员权限运行，请点击顶部「以管理员权限重启」后再使用游戏内快捷键！"

    prev_clip = get_clipboard_text()
    set_clipboard_text(cmd)
    wait_vks = [VK_F5, VK_F6, VK_LMENU, VK_RMENU, VK_LCONTROL, VK_RCONTROL, VK_LSHIFT, VK_RSHIFT]
    if trigger_vk and trigger_vk > 0 and trigger_vk not in wait_vks:
        wait_vks.append(trigger_vk)
    _wait_trigger_keys_released(wait_vks, max_wait=0.22)
    _release_modifiers()
    _tap_key(VK_RETURN)
    time.sleep(0.08)
    _send_chord(VK_LCONTROL, VK_V)
    time.sleep(0.06)
    _tap_key(VK_RETURN)
    time.sleep(0.08)
    if prev_clip:
        set_clipboard_text(prev_clip)
    return True, f"已发送官方指令：{cmd}"


WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_TIMER = 0x0113
LLKHF_LOWER_IL_INJECTED = 0x02
LLKHF_INJECTED = 0x10
LLKHF_ALTDOWN = 0x20

_LRESULT = ctypes.c_ssize_t
_LL_HOOKPROC = ctypes.WINFUNCTYPE(_LRESULT, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _LL_HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
user32.CallNextHookEx.restype = _LRESULT
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.KillTimer.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE


class _NativeHotkeyEntry(ctypes.Structure):
    _fields_ = [
        ("hk_id", ctypes.c_uint32),
        ("mods", ctypes.c_uint32),
        ("vk", ctypes.c_uint32),
        ("scope_mask", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
    ]


class _NativeHotkeyEvent(ctypes.Structure):
    _fields_ = [
        ("hk_id", ctypes.c_uint32),
        ("vk", ctypes.c_uint32),
        ("mods", ctypes.c_uint32),
        ("ctx", ctypes.c_uint32),
        ("fg_hwnd", ctypes.c_size_t),
        ("ts_ms", ctypes.c_uint64),
    ]


class _NativeHookStats(ctypes.Structure):
    _fields_ = [
        ("hook_alive", ctypes.c_uint32),
        ("enabled", ctypes.c_uint32),
        ("game_only", ctypes.c_uint32),
        ("current_ctx", ctypes.c_uint32),
        ("current_fg_hwnd", ctypes.c_size_t),
        ("last_game_hwnd", ctypes.c_size_t),
        ("reanchor_count", ctypes.c_uint32),
        ("last_error", ctypes.c_uint32),
        ("events_seen", ctypes.c_uint64),
        ("game_events_seen", ctypes.c_uint64),
        ("intercepted_count", ctypes.c_uint64),
    ]


_CTX_LABELS = {
    CTX_NONE: "游戏外（热键已自动穿透放行）",
    CTX_GAME: "《流放之路 2》游戏中（热键最高优先级激活）",
    CTX_FLOATING_TOOL: "悬浮工具窗（支持连续查价与热键控制）",
    CTX_OVERLAY_UI: "助手交互窗（仅窗口开关热键生效）",
}

_MOD_VKS = frozenset({
    VK_SHIFT, VK_CONTROL, VK_MENU,
    VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU,
    0x5B, 0x5C,  # VK_LWIN, VK_RWIN
})


def _find_hotkey_dll_path() -> Path | None:
    """定位零 GIL 原生 Rust 热键引擎 poe2lab_hotkey.dll（优先热更新目录，其次内嵌 assets）。"""
    candidates: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        hf = Path(appdata) / "PoE2LabOverlay" / "hotfix"
        candidates.append(hf / "assets" / "poe2lab_hotkey.dll")
        candidates.append(hf / "py" / "poe2lab_hotkey.dll")
    here = Path(__file__).resolve().parent
    candidates.append(here / "assets" / "poe2lab_hotkey.dll")
    candidates.append(here.parent / "assets" / "poe2lab_hotkey.dll")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "poe2lab_hotkey.dll")
    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "_internal" / "assets" / "poe2lab_hotkey.dll")
    candidates.append(exe_dir / "assets" / "poe2lab_hotkey.dll")
    for p in candidates:
        try:
            if p.is_file() and p.stat().st_size > 16384:
                return p
        except Exception:
            pass
    return None


def _load_native_hotkey_dll() -> tuple[Any | None, str]:
    dll_path = _find_hotkey_dll_path()
    if not dll_path:
        return None, "poe2lab_hotkey.dll not found"
    try:
        dll = ctypes.WinDLL(str(dll_path))
        dll.poe2hk_start.argtypes = []
        dll.poe2hk_start.restype = ctypes.c_int32
        dll.poe2hk_stop.argtypes = []
        dll.poe2hk_stop.restype = ctypes.c_int32
        dll.poe2hk_set_enabled.argtypes = [ctypes.c_int32]
        dll.poe2hk_set_enabled.restype = None
        dll.poe2hk_set_game_only.argtypes = [ctypes.c_int32]
        dll.poe2hk_set_game_only.restype = None
        dll.poe2hk_set_hotkeys.argtypes = [ctypes.POINTER(_NativeHotkeyEntry), ctypes.c_uint32]
        dll.poe2hk_set_hotkeys.restype = ctypes.c_int32
        dll.poe2hk_set_own_windows.argtypes = [
            ctypes.POINTER(ctypes.c_size_t), ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_size_t), ctypes.c_uint32,
        ]
        dll.poe2hk_set_own_windows.restype = None
        dll.poe2hk_reanchor.argtypes = []
        dll.poe2hk_reanchor.restype = ctypes.c_int32
        dll.poe2hk_poll_event.argtypes = [ctypes.POINTER(_NativeHotkeyEvent), ctypes.c_uint32]
        dll.poe2hk_poll_event.restype = ctypes.c_int32
        dll.poe2hk_get_stats.argtypes = [ctypes.POINTER(_NativeHookStats)]
        dll.poe2hk_get_stats.restype = None
        dll.poe2hk_debug_classify_hwnd.argtypes = [ctypes.c_size_t]
        dll.poe2hk_debug_classify_hwnd.restype = ctypes.c_uint32
        dll.poe2hk_debug_simulate_match.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
        dll.poe2hk_debug_simulate_match.restype = ctypes.c_int32
        return dll, str(dll_path)
    except Exception as exc:
        return None, f"load failed: {exc}"


class HotkeyManager:
    """三层自愈热键引擎（v2.10.2）：
    1. 主引擎：零 GIL 原生 Rust WH_KEYBOARD_LL 钩子（poe2lab_hotkey.dll）
       - 单次按键耗时 <3µs，永不触发 Windows LowLevelHooksTimeout 静默踢钩
       - 优先级高于所有 RegisterHotKey 与游戏窗口；切入游戏及空闲定时自动重锚至钩子链首位（稳压 WeGame / 腾讯 AI 助手）
       - 默认仅在游戏内（及悬浮窗必要开关）生效，游戏外 100% 穿透放行不抢浏览器/QQ/微信按键
    2. 降级引擎：纯 Python WH_KEYBOARD_LL 钩子（若 DLL 缺失时无缝接管）
    3. 应急引擎：Win32 RegisterHotKey（仅当系统策略禁止底层钩子时启用）
    """

    def __init__(
        self,
        on_hotkey: Callable[[int, int, int], None],
        hotkey_map: dict[str, str] | None = None,
        *,
        game_only: bool = True,
    ):
        self.on_hotkey = on_hotkey
        self._hotkey_map: dict[str, str] = dict(DEFAULT_HOTKEY_MAP)
        if isinstance(hotkey_map, dict):
            self._hotkey_map.update(hotkey_map)
        self._lifecycle_lock = threading.RLock()
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._clip_thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._running = False
        self._enabled = True
        self._game_only = bool(game_only)
        self._ready_evt = threading.Event()
        self._id_to_vk: dict[int, int] = {}
        self._id_to_scope: dict[int, int] = {int(m["id"]): int(m.get("scope", CTX_GAME)) for m in HOTKEY_META}
        self._own_floating_hwnds: set[int] = set()
        self._own_ui_hwnds: set[int] = set()
        self._last_campaign_ts: float = 0.0

        self._native_dll: Any | None = None
        self._native_dll_path: str = ""
        self._engine: str = "uninitialized"
        self._engine_note: str = ""
        # Python LL 钩子回退态
        self._py_entries: list[tuple[int, int, int, int, int]] = []
        self._py_swallowed: set[int] = set()
        self._py_ctx: int = CTX_NONE
        self._py_fg_hwnd: int = 0
        self._py_reanchor_count: int = 0
        self._py_hook_alive: bool = False
        self._py_events_seen: int = 0
        self._py_game_events_seen: int = 0
        self._py_intercepted: int = 0

        self.registered: dict[str, dict[str, Any]] = {}
        self.last_event: dict[str, Any] = {}

    def _compile_hotkey_table(self) -> tuple[list[_NativeHotkeyEntry], list[tuple[int, int, int, int, int]], dict[str, dict[str, Any]], dict[int, int]]:
        native_entries: list[_NativeHotkeyEntry] = []
        py_entries: list[tuple[int, int, int, int, int]] = []
        reg_status: dict[str, dict[str, Any]] = {}
        id_to_vk: dict[int, int] = {}
        seen_combos: dict[tuple[int, int], str] = {}

        for meta in HOTKEY_META:
            hk_id = int(meta["id"])
            key = str(meta["key"])
            scope = int(meta.get("scope", CTX_GAME))
            flags = int(meta.get("flags", 0))
            combo_raw = str(self._hotkey_map.get(key, meta["default"]) or "").strip()
            parsed = parse_hotkey_combo(combo_raw)
            if parsed is None:
                reg_status[key] = {
                    "id": hk_id,
                    "key": key,
                    "label": meta["label"],
                    "combo": "已禁用",
                    "ok": False,
                    "disabled": True,
                    "error_code": 0,
                    "error": "",
                    "scope": scope,
                }
                continue
            mods_raw, vk, canonical = parsed
            mods = mods_raw & (MOD_ALT | MOD_CONTROL | MOD_SHIFT | MOD_WIN)
            combo_sig = (mods, vk)
            if combo_sig in seen_combos:
                dup_label = seen_combos[combo_sig]
                reg_status[key] = {
                    "id": hk_id,
                    "key": key,
                    "label": meta["label"],
                    "combo": canonical,
                    "ok": False,
                    "disabled": False,
                    "error_code": 1409,
                    "error": f"与「{dup_label}」键位重复，请更换按键",
                    "scope": scope,
                }
                continue
            seen_combos[combo_sig] = str(meta["label"])
            native_entries.append(_NativeHotkeyEntry(hk_id=hk_id, mods=mods, vk=vk, scope_mask=scope, flags=flags))
            py_entries.append((hk_id, mods, vk, scope, flags))
            id_to_vk[hk_id] = vk
            reg_status[key] = {
                "id": hk_id,
                "key": key,
                "label": meta["label"],
                "combo": canonical,
                "ok": True,
                "disabled": False,
                "error_code": 0,
                "error": "",
                "scope": scope,
            }
        return native_entries, py_entries, reg_status, id_to_vk

    def _push_table_to_native(self) -> None:
        native_entries, py_entries, reg_status, id_to_vk = self._compile_hotkey_table()
        self._py_entries = py_entries
        self._id_to_vk = id_to_vk
        self.registered = reg_status
        if self._native_dll is not None:
            n = len(native_entries)
            if n > 0:
                arr = (_NativeHotkeyEntry * n)(*native_entries)
                self._native_dll.poe2hk_set_hotkeys(arr, n)
            else:
                self._native_dll.poe2hk_set_hotkeys(None, 0)

    def _push_own_windows_to_native(self) -> None:
        if self._native_dll is None:
            return
        fl = [h for h in self._own_floating_hwnds if h]
        ui = [h for h in self._own_ui_hwnds if h]
        fl_arr = (ctypes.c_size_t * len(fl))(*fl) if fl else None
        ui_arr = (ctypes.c_size_t * len(ui))(*ui) if ui else None
        self._native_dll.poe2hk_set_own_windows(fl_arr, len(fl), ui_arr, len(ui))

    def set_own_windows(self, floating_hwnds: list[int] | set[int], ui_hwnds: list[int] | set[int]) -> None:
        """同步本助手悬浮工具窗（查价迷你窗/HUD/背包）与交互窗（主控台/中文市集）的 HWND，用于精准三态焦点隔离。"""
        with self._lifecycle_lock:
            self._own_floating_hwnds = {int(h) for h in (floating_hwnds or []) if h}
            self._own_ui_hwnds = {int(h) for h in (ui_hwnds or []) if h}
            self._push_own_windows_to_native()

    def set_game_only(self, game_only: bool) -> None:
        """开启/关闭「仅游戏内生效（游戏外完全穿透放行）」模式。"""
        with self._lifecycle_lock:
            self._game_only = bool(game_only)
            if self._native_dll is not None:
                self._native_dll.poe2hk_set_game_only(1 if self._game_only else 0)

    def set_enabled(self, enabled: bool) -> None:
        with self._lifecycle_lock:
            self._enabled = bool(enabled)
            if self._native_dll is not None:
                self._native_dll.poe2hk_set_enabled(1 if self._enabled else 0)

    def reanchor_now(self) -> dict[str, Any]:
        """立即将底层键盘钩子重新置顶到 Windows 钩子链首位（压制后启动的 WeGame / 官方 AI 助手）。"""
        with self._lifecycle_lock:
            if self._native_dll is not None and self._engine == "native_ll_hook":
                try:
                    self._native_dll.poe2hk_reanchor()
                    time.sleep(0.04)
                except Exception:
                    pass
            elif self._engine == "python_ll_hook" and self._thread_id:
                try:
                    user32.PostThreadMessageW(self._thread_id, 0x8001, 0, 0)
                    time.sleep(0.04)
                except Exception:
                    pass
        return self.get_status()

    def start(self) -> None:
        with self._lifecycle_lock:
            if self._running:
                return
            self._running = True
            self._stop_evt.clear()
            self._ready_evt.clear()

            # 1) 优先启动零 GIL 原生 Rust WH_KEYBOARD_LL 引擎
            dll, note = _load_native_hotkey_dll()
            if dll is not None:
                self._native_dll = dll
                self._native_dll_path = note
                self._push_table_to_native()
                self._push_own_windows_to_native()
                dll.poe2hk_set_enabled(1 if self._enabled else 0)
                dll.poe2hk_set_game_only(1 if self._game_only else 0)
                started_ok = int(dll.poe2hk_start())
                if started_ok == 1:
                    self._engine = "native_ll_hook"
                    self._engine_note = "零 GIL 原生底层钩子（最高优先级 · 自动置顶 · 永不超时）"
                    self._thread = threading.Thread(
                        target=self._native_consumer_loop,
                        name="PoE2LabHotkeysNative",
                        daemon=True,
                    )
                    self._thread.start()
                    self._ready_evt.set()
                else:
                    try:
                        dll.poe2hk_stop()
                    except Exception:
                        pass
                    self._native_dll = None
                    note = "native poe2hk_start returned 0"

            # 2) 若原生 DLL 缺失或启动失败，自动降级至纯 Python WH_KEYBOARD_LL（仍保持最高优先级与仅游戏内生效）
            if not self._ready_evt.is_set():
                self._engine = "python_ll_hook"
                self._engine_note = f"底层键盘钩子兼容模式 ({note})"
                self._thread = threading.Thread(
                    target=self._py_ll_hook_loop,
                    name="PoE2LabHotkeysPyLL",
                    daemon=True,
                )
                self._thread.start()
                self._ready_evt.wait(timeout=2.5)

            # 3) 若底层钩子完全被系统策略禁止，应急降级到传统 RegisterHotKey
            if self._engine == "python_ll_hook" and not self._py_hook_alive:
                self._stop_hotkey_thread_only()
                self._ready_evt.clear()
                self._engine = "register_hotkey"
                self._engine_note = "传统 RegisterHotKey 应急模式"
                self._thread = threading.Thread(
                    target=self._legacy_register_hotkey_loop,
                    name="PoE2LabHotkeysLegacy",
                    daemon=True,
                )
                self._thread.start()
                self._ready_evt.wait(timeout=2.5)

            # 启动原生 Ctrl+C 剪贴板零拦截通道（严格受 self._stop_evt 控制，绝不泄露重复线程！）
            self._clip_thread = threading.Thread(
                target=self._clip_watch_loop,
                name="PoE2LabClipWatch",
                daemon=True,
            )
            self._clip_thread.start()

    def _stop_hotkey_thread_only(self) -> None:
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = 0

    def stop(self) -> None:
        with self._lifecycle_lock:
            self._running = False
            self._stop_evt.set()
            if self._native_dll is not None:
                try:
                    self._native_dll.poe2hk_stop()
                except Exception:
                    pass
            self._stop_hotkey_thread_only()
            if self._clip_thread and self._clip_thread.is_alive():
                self._clip_thread.join(timeout=1.0)
            self._clip_thread = None

    def rebind(self, hotkey_map: dict[str, str]) -> dict[str, Any]:
        """热重绑自定义快捷键（原生/底层钩子模式下 <1ms 原子生效，不重启线程、不丢挂钩）。"""
        with self._lifecycle_lock:
            merged = dict(DEFAULT_HOTKEY_MAP)
            if isinstance(hotkey_map, dict):
                merged.update(hotkey_map)
            self._hotkey_map = merged

            if self._running and self._engine in ("native_ll_hook", "python_ll_hook"):
                self._push_table_to_native()
                if self._engine == "native_ll_hook" and self._native_dll is not None:
                    self._native_dll.poe2hk_reanchor()
                return self.get_status()

            self.stop()
            self.start()
            return self.get_status()

    def get_status(self) -> dict[str, Any]:
        ok_cnt = sum(1 for v in self.registered.values() if v.get("ok"))
        fail_cnt = sum(1 for v in self.registered.values() if not v.get("disabled") and not v.get("ok"))
        hook_alive = False
        current_ctx = CTX_NONE
        reanchor_count = 0
        events_seen = 0
        game_events_seen = 0
        intercepted_count = 0
        last_error = 0

        if self._engine == "native_ll_hook" and self._native_dll is not None:
            st = _NativeHookStats()
            try:
                self._native_dll.poe2hk_get_stats(ctypes.byref(st))
                hook_alive = bool(st.hook_alive)
                current_ctx = int(st.current_ctx)
                reanchor_count = int(st.reanchor_count)
                events_seen = int(st.events_seen)
                game_events_seen = int(st.game_events_seen)
                intercepted_count = int(st.intercepted_count)
                last_error = int(st.last_error)
            except Exception:
                pass
        elif self._engine == "python_ll_hook":
            hook_alive = bool(self._py_hook_alive)
            current_ctx = int(self._py_ctx)
            reanchor_count = int(self._py_reanchor_count)
            events_seen = int(self._py_events_seen)
            game_events_seen = int(self._py_game_events_seen)
            intercepted_count = int(self._py_intercepted)
        elif self._engine == "register_hotkey":
            hook_alive = ok_cnt > 0

        return {
            "enabled": self._enabled,
            "game_only": self._game_only,
            "engine": self._engine,
            "engine_note": self._engine_note,
            "hook_alive": hook_alive,
            "current_ctx": current_ctx,
            "current_ctx_label": _CTX_LABELS.get(current_ctx, "游戏外"),
            "reanchor_count": reanchor_count,
            "events_seen": events_seen,
            "game_events_seen": game_events_seen,
            "intercepted_count": intercepted_count,
            "last_error": last_error,
            "ok_count": ok_cnt,
            "fail_count": fail_cnt,
            "items": [
                dict(self.registered.get(m["key"], {"key": m["key"], "label": m["label"], "combo": m["default"], "ok": False}))
                for m in HOTKEY_META
            ],
            "last_event": dict(self.last_event),
        }

    def _native_consumer_loop(self) -> None:
        evt = _NativeHotkeyEvent()
        while self._running and not self._stop_evt.is_set() and self._native_dll is not None:
            try:
                rc = int(self._native_dll.poe2hk_poll_event(ctypes.byref(evt), 250))
            except Exception:
                break
            if rc < 0:
                break
            if rc == 0:
                continue
            hk_id = int(evt.hk_id)
            fg_hwnd = int(evt.fg_hwnd)
            vk = int(evt.vk)
            ctx = int(evt.ctx)
            fg_title = get_window_title(fg_hwnd) if fg_hwnd else ""
            self.last_event = {
                "hk_id": hk_id,
                "key": HK_ID_TO_KEY.get(hk_id, str(hk_id)),
                "fg_title": fg_title[:60],
                "is_poe2_fg": ctx == CTX_GAME,
                "ctx": ctx,
                "engine": "native_ll_hook",
                "at": time.strftime("%H:%M:%S"),
            }
            self._record_hotkey_fired(hk_id)
            threading.Thread(
                target=self._dispatch_safe,
                args=(hk_id, fg_hwnd, vk),
                daemon=True,
            ).start()

    def _record_hotkey_fired(self, hk_id: int) -> None:
        if hk_id == HK_CAMPAIGN:
            self._last_campaign_ts = time.monotonic()
            suppress_clipboard_watcher(1.6)

    def _is_bag_overlay_visible(self) -> bool:
        """仅当本助手的「12×5 背包碑牌估价」浮层处于可见状态时，才允许剪贴板监听辅助扫包。"""
        for h in tuple(self._own_floating_hwnds):
            if not h:
                continue
            try:
                if user32.IsWindow(h) and user32.IsWindowVisible(h):
                    title = get_window_title(h)
                    if "背包碑牌" in title or "扫包" in title:
                        return True
            except Exception:
                pass
        return False

    def _is_market_overlay_visible(self) -> bool:
        """检测本助手的「中文市集」浮窗 (Alt+S) 是否正在显示。"""
        for h in tuple(self._own_ui_hwnds):
            if not h:
                continue
            try:
                if user32.IsWindow(h) and user32.IsWindowVisible(h):
                    title = get_window_title(h)
                    if "中文市集" in title or "市集" in title:
                        return True
            except Exception:
                pass
        return False

    def _should_allow_clip_price_check(self, fg_hwnd: int, fg_title: str, now: float | None = None) -> bool:
        """剪贴板自动查价/扫包安全门禁：严禁在正常游玩、游戏内网页市集或按 Alt+C 时被动弹出 Ctrl+D！

        说明：`overlay_app.py` 的 12×5 背包碑牌扫包模式依赖 `_clip_watch_loop` 下发 `(HK_PRICE_CHECK, fg_hwnd, -1)`
        静默贴价签（见 `overlay_app.py` `_on_hotkey`）；在未打开背包碑牌浮层时绝不能被动触发 `HK_PRICE_CHECK`。
        """
        if not self._enabled:
            return False
        cur_ts = time.monotonic() if now is None else float(now)
        with _CLIP_LOCK:
            if cur_ts < _SUPPRESS_CLIP_UNTIL:
                return False
        if self._last_campaign_ts > 0.0 and (cur_ts - self._last_campaign_ts) < 1.5:
            return False
        if _is_alt_held():
            return False
        if _is_own_overlay_title(fg_title):
            return False
        if self._is_market_overlay_visible():
            return False
        if not is_poe2_window(fg_hwnd):
            return False
        if not self._is_bag_overlay_visible():
            return False
        return True

    def _classify_hwnd_py(self, hwnd: int, *, allow_open_process: bool = True) -> int:
        if not hwnd:
            return CTX_NONE
        root = int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
        if hwnd in self._own_floating_hwnds or root in self._own_floating_hwnds:
            return CTX_FLOATING_TOOL
        if hwnd in self._own_ui_hwnds or root in self._own_ui_hwnds:
            return CTX_OVERLAY_UI
        if is_poe2_window(root, allow_open_process=allow_open_process):
            return CTX_GAME
        return CTX_NONE

    def _py_ll_hook_loop(self) -> None:
        """纯 Python 底层钩子回退通道：仅读缓存上下文、零慢调用，支持自动重锚与仅游戏内生效。"""
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._push_table_to_native()
        self._py_swallowed.clear()
        self._py_ctx = self._classify_hwnd_py(int(user32.GetForegroundWindow() or 0))
        self._py_fg_hwnd = int(user32.GetForegroundWindow() or 0)
        hhk_box: list[Any] = [None]
        last_reanchor = time.monotonic()

        def _read_mods(ll_flags: int) -> int:
            m = 0
            if _is_vk_down(VK_LCONTROL) or _is_vk_down(VK_RCONTROL):
                m |= MOD_CONTROL
            if (ll_flags & LLKHF_ALTDOWN) or _is_vk_down(VK_LMENU) or _is_vk_down(VK_RMENU):
                m |= MOD_ALT
            if _is_vk_down(VK_LSHIFT) or _is_vk_down(VK_RSHIFT):
                m |= MOD_SHIFT
            if _is_vk_down(0x5B) or _is_vk_down(0x5C):
                m |= MOD_WIN
            return m

        def _proc(code: int, wparam: int, lparam: int) -> int:
            if code >= 0 and lparam:
                kbd = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                if (kbd.flags & (LLKHF_INJECTED | LLKHF_LOWER_IL_INJECTED)) or kbd.dwExtraInfo == POE2LAB_EXTRA_INFO:
                    return user32.CallNextHookEx(None, code, wparam, lparam)
                vk = int(kbd.vkCode)
                if 0 < vk < 256:
                    self._py_events_seen += 1
                    if wparam in (WM_KEYUP, WM_SYSKEYUP):
                        self._py_swallowed.discard(vk)
                        return user32.CallNextHookEx(None, code, wparam, lparam)
                    if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN) and vk not in _MOD_VKS:
                        if vk in self._py_swallowed:
                            return 1
                        if self._enabled:
                            fg_now = int(user32.GetForegroundWindow() or 0)
                            if fg_now != self._py_fg_hwnd:
                                self._py_fg_hwnd = fg_now
                                self._py_ctx = self._classify_hwnd_py(fg_now, allow_open_process=False)
                                if self._py_ctx == CTX_NONE:
                                    self._py_swallowed.clear()
                            ctx = self._py_ctx
                            if ctx == CTX_GAME:
                                self._py_game_events_seen += 1
                            if not (self._game_only and ctx == CTX_NONE):
                                mods = _read_mods(int(kbd.flags))
                                if not (mods & MOD_WIN):
                                    eff_ctx = ctx if self._game_only else CTX_GAME
                                    matched_id = 0
                                    for hk_id, smods, svk, scope, _fl in self._py_entries:
                                        if svk == vk and smods == mods and (scope & eff_ctx):
                                            matched_id = hk_id
                                            break
                                    if not matched_id and (mods & MOD_ALT):
                                        no_alt = mods & ~MOD_ALT
                                        for hk_id, smods, svk, scope, fl in self._py_entries:
                                            if (
                                                (fl & FLAG_ALLOW_EXTRA_ALT)
                                                and (smods & MOD_CONTROL)
                                                and svk == vk
                                                and smods == no_alt
                                                and (scope & eff_ctx)
                                            ):
                                                matched_id = hk_id
                                                break
                                    if matched_id:
                                        self._py_swallowed.add(vk)
                                        self._py_intercepted += 1
                                        self._record_hotkey_fired(matched_id)
                                        fg = self._py_fg_hwnd
                                        self.last_event = {
                                            "hk_id": matched_id,
                                            "key": HK_ID_TO_KEY.get(matched_id, str(matched_id)),
                                            "fg_title": get_window_title(fg)[:60] if fg else "",
                                            "is_poe2_fg": ctx == CTX_GAME,
                                            "ctx": ctx,
                                            "engine": "python_ll_hook",
                                            "at": time.strftime("%H:%M:%S"),
                                        }
                                        threading.Thread(
                                            target=self._dispatch_safe,
                                            args=(matched_id, fg, vk),
                                            daemon=True,
                                        ).start()
                                        return 1
            return user32.CallNextHookEx(None, code, wparam, lparam)

        cb_ref = _LL_HOOKPROC(_proc)

        def _install(is_reanchor: bool) -> bool:
            nonlocal last_reanchor
            if hhk_box[0]:
                try:
                    user32.UnhookWindowsHookEx(hhk_box[0])
                except Exception:
                    pass
                hhk_box[0] = None
            hmod = kernel32.GetModuleHandleW(None)
            h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, cb_ref, hmod, 0)
            if not h:
                h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, cb_ref, None, 0)
            hhk_box[0] = h
            self._py_hook_alive = bool(h)
            if h:
                last_reanchor = time.monotonic()
                if is_reanchor:
                    self._py_reanchor_count += 1
            return bool(h)

        _install(False)
        timer_id = user32.SetTimer(None, 0, 300, None)
        self._ready_evt.set()

        msg = wintypes.MSG()
        try:
            while self._running and not self._stop_evt.is_set() and self._py_hook_alive:
                ret = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
                if ret <= 0:
                    break
                if msg.message == WM_TIMER:
                    fg = int(user32.GetForegroundWindow() or 0)
                    prev = self._py_ctx
                    new_ctx = self._classify_hwnd_py(fg)
                    self._py_fg_hwnd = fg
                    self._py_ctx = new_ctx
                    if new_ctx == CTX_NONE and prev != CTX_NONE:
                        self._py_swallowed.clear()
                    if new_ctx == CTX_GAME and (prev != CTX_GAME or (time.monotonic() - last_reanchor) >= 30.0):
                        if not self._py_swallowed and not (_is_vk_down(VK_CONTROL) or _is_vk_down(VK_MENU) or _is_vk_down(VK_SHIFT)):
                            _install(True)
                elif msg.message == 0x8001:
                    self._py_swallowed.clear()
                    _install(True)
        finally:
            if timer_id:
                try:
                    user32.KillTimer(None, timer_id)
                except Exception:
                    pass
            if hhk_box[0]:
                try:
                    user32.UnhookWindowsHookEx(hhk_box[0])
                except Exception:
                    pass
            self._py_hook_alive = False

    def _clip_watch_loop(self) -> None:
        """12×5 背包碑牌扫包专用原生 Ctrl+C 剪贴板监听（严格隔离：正常游玩 / 网页市集 / Alt+C 期间绝不被动弹 Ctrl+D！）。

        背景：
        - `overlay_app.py` 的 12×5 背包碑牌扫包模式没有独立剪贴板线程，依靠本循环下发 `(HK_PRICE_CHECK, fg_hwnd, -1)`
          在鼠标格子静默贴价签（`overlay_app.py` 检测到 `bag.scan_mode_active and bag_visible` 后早退不弹查价窗）。
        - 严禁在未开启背包碑牌浮层时被动触发 `HK_PRICE_CHECK`：否则在 PoE2 内置 `/` 网页市集点击复制物品或按 `Alt+C`
          时会导致剪贴板变化并意外弹出 `Ctrl+D` 查价窗！

        严格四重门禁（见 `_should_allow_clip_price_check`）：
        1. 本助手「12×5 背包碑牌估价」浮层必须实际可见；
        2. 物理 `Alt` 键未按下，且距离上次触发 `Alt+C` (`HK_CAMPAIGN`) 已超过 1.5s；
        3. 本助手「中文市集」(`Alt+S`) 浮窗未显示且未处于前台；
        4. 前台窗口必须是真正的《流放之路 2》游戏窗口（排除所有浏览器与网页市集标题），且同文本 3.0s 去重。
        """
        global _PRECAPTURED_ITEM_TEXT
        last_seq = int(user32.GetClipboardSequenceNumber() or 0)
        last_trig_txt = ""
        last_trig_ts = 0.0
        while self._running and not self._stop_evt.wait(0.08):
            try:
                seq = int(user32.GetClipboardSequenceNumber() or 0)
                if seq == last_seq:
                    continue
                last_seq = seq
                if not self._enabled:
                    continue
                with _CLIP_LOCK:
                    internal_clip = _LAST_INTERNAL_CLIP
                fg_hwnd, fg_title = get_foreground_window_info()
                if not self._should_allow_clip_price_check(fg_hwnd, fg_title):
                    continue
                txt = ""
                for wait_s in (0.04, 0.045, 0.065):
                    if self._stop_evt.wait(wait_s):
                        return
                    cand = get_clipboard_text()
                    if cand and cand != "__POE2LAB_CAPTURE_SENTINEL__" and cand != internal_clip and looks_like_poe2_item(cand):
                        txt = cand
                        break
                if not txt:
                    continue
                # 二次复核门禁，消除剪贴板读取等待期间按下 Alt+C 或打开市集/关闭背包浮层的竞态窗口
                fg_hwnd2, fg_title2 = get_foreground_window_info()
                if not self._should_allow_clip_price_check(fg_hwnd2, fg_title2):
                    continue
                last_seq = int(user32.GetClipboardSequenceNumber() or last_seq)
                now = time.monotonic()
                if txt == last_trig_txt and (now - last_trig_ts) < 3.0:
                    continue
                last_trig_txt = txt
                last_trig_ts = now
                with _CLIP_LOCK:
                    _PRECAPTURED_ITEM_TEXT = txt
                self.last_event = {
                    "hk_id": HK_PRICE_CHECK,
                    "key": "native_ctrl_c",
                    "fg_title": fg_title2[:60],
                    "is_poe2_fg": True,
                    "ctx": CTX_GAME,
                    "engine": "native_clipboard",
                    "at": time.strftime("%H:%M:%S"),
                }
                threading.Thread(
                    target=self._dispatch_safe,
                    args=(HK_PRICE_CHECK, fg_hwnd2, -1),
                    daemon=True,
                ).start()
            except Exception:
                pass

    def _legacy_register_hotkey_loop(self) -> None:
        """应急兜底通道：仅当系统组策略禁止 WH_KEYBOARD_LL 时使用传统 RegisterHotKey。"""
        self._thread_id = int(kernel32.GetCurrentThreadId())
        active_ids: list[int] = []
        reg_status: dict[str, dict[str, Any]] = {}
        id_to_vk: dict[int, int] = {}

        for meta in HOTKEY_META:
            hk_id = meta["id"]
            key = meta["key"]
            combo_raw = str(self._hotkey_map.get(key, meta["default"]) or "").strip()
            parsed = parse_hotkey_combo(combo_raw)
            if parsed is None:
                reg_status[key] = {
                    "id": hk_id,
                    "key": key,
                    "label": meta["label"],
                    "combo": "已禁用",
                    "ok": False,
                    "disabled": True,
                    "error": "",
                }
                continue
            mods, vk, canonical = parsed
            ctypes.set_last_error(0)
            ok = bool(user32.RegisterHotKey(None, hk_id, mods, vk))
            err_code = int(ctypes.get_last_error()) if not ok else 0
            err_msg = ""
            if not ok and err_code == 1409:
                err_msg = "已被其他软件占用（请在下方更换按键）"
            elif not ok:
                err_msg = f"注册失败 (Win32 错误 {err_code})"
            else:
                active_ids.append(hk_id)
                id_to_vk[hk_id] = vk
            reg_status[key] = {
                "id": hk_id,
                "key": key,
                "label": meta["label"],
                "combo": canonical,
                "ok": ok,
                "disabled": False,
                "error_code": err_code,
                "error": err_msg,
            }

        self.registered = reg_status
        self._id_to_vk = id_to_vk
        self._ready_evt.set()

        msg = wintypes.MSG()
        try:
            while self._running and not self._stop_evt.is_set():
                ret = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and self._enabled:
                    hk_id = int(msg.wParam)
                    fg_hwnd, fg_title = get_foreground_window_info()
                    ctx = self._classify_hwnd_py(fg_hwnd)
                    if self._game_only and ctx == CTX_NONE:
                        continue
                    eff_ctx = ctx if self._game_only else CTX_GAME
                    scope = self._id_to_scope.get(hk_id, CTX_GAME)
                    if not (scope & eff_ctx):
                        continue
                    self._record_hotkey_fired(hk_id)
                    vk = self._id_to_vk.get(hk_id, 0)
                    self.last_event = {
                        "hk_id": hk_id,
                        "key": HK_ID_TO_KEY.get(hk_id, str(hk_id)),
                        "fg_title": fg_title[:60],
                        "is_poe2_fg": ctx == CTX_GAME,
                        "ctx": ctx,
                        "engine": "register_hotkey",
                        "at": time.strftime("%H:%M:%S"),
                    }
                    threading.Thread(
                        target=self._dispatch_safe,
                        args=(hk_id, fg_hwnd, vk),
                        daemon=True,
                    ).start()
        finally:
            for hk_id in active_ids:
                try:
                    user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass

    def _dispatch_safe(self, hk_id: int, fg_hwnd: int, vk: int) -> None:
        self._record_hotkey_fired(hk_id)
        try:
            self.on_hotkey(hk_id, fg_hwnd, vk)
        except Exception as exc:
            self.last_event["error"] = str(exc)[:160]
