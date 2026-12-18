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
    {"id": HK_PRICE_CHECK, "key": "price_check", "label": "悬停装备查价", "default": "Ctrl+D"},
    {"id": HK_MARKET_SEARCH, "key": "market_search", "label": "游戏内中文市集搜索浮窗", "default": "Alt+S"},
    {"id": HK_COMPARE_GEAR, "key": "compare_gear", "label": "悬停换装对比", "default": "Alt+E"},
    {"id": HK_SNIP_APPRAISE, "key": "snip_appraise", "label": "截图框选识装查价", "default": "Alt+X"},
    {"id": HK_BAG_OVERLAY, "key": "bag_overlay", "label": "12×5 背包碑牌估价浮层", "default": "Alt+B"},
    {"id": HK_BAG_LIST_NEXT, "key": "bag_list_next", "label": "到商人按 F2 逐件上架", "default": "F2"},
    {"id": HK_GROUND_SCAN, "key": "ground_scan", "label": "地面掉落 OCR 估价", "default": "Alt+G"},
    {"id": HK_STASH_SCAN, "key": "stash_scan", "label": "仓库页快照估值", "default": "Alt+V"},
    {"id": HK_HUD_LOCK, "key": "hud_lock", "label": "刷图 HUD 穿透锁/解锁", "default": "Alt+L"},
    {"id": HK_MAP_HUD, "key": "map_hud", "label": "呼出/隐藏刷图 HUD", "default": "Alt+M"},
    {"id": HK_CAMPAIGN, "key": "campaign", "label": "1.0 开荒清单", "default": "Alt+C"},
    {"id": HK_HIDEOUT, "key": "hideout", "label": "一键回藏身处", "default": "F5"},
    {"id": HK_RELOAD_FILTER, "key": "reload_filter", "label": "重载掉落过滤", "default": "F6"},
    {"id": HK_TOGGLE_SHOW, "key": "toggle_show", "label": "显隐主控台", "default": "F9"},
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
    "poe2",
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


def relaunch_as_admin(parent_hwnd: int = 0) -> tuple[bool, str]:
    """通过 Windows UAC 一键以管理员权限重启桌面助手（解决 WeGame/加速器提权游戏导致的 UIPI 热键拦截）。"""
    try:
        if is_current_process_admin():
            return False, "当前已经是管理员权限运行，无需重复重启！"

        # 必须在 ShellExecuteW 之前彻底剥离 _PYI_* 环境变量，避免继承旧进程环境
        strip_pyinstaller_env()
        cur_pid = os.getpid()
        if getattr(sys, "frozen", False):
            exe = os.path.abspath(sys.executable)
            params = f"--wait-pid {cur_pid}"
        else:
            exe = os.path.abspath(sys.executable)
            script = os.path.abspath(sys.argv[0])
            params = f'"{script}" --wait-pid {cur_pid}'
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


def get_foreground_window_info() -> tuple[int, str]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    return int(hwnd), get_window_title(int(hwnd))


def is_poe2_window(hwnd: int) -> bool:
    """进程路径 + 窗口标题双维度判定是否为《流放之路 2》游戏窗口（绝不误认 PoE1 或浏览器）。"""
    if not hwnd:
        return False
    title = get_window_title(hwnd)
    low = (title or "").strip().lower()
    if "poe2 lab" in low or "流放实验室" in low:
        return False
    # 排除常见浏览器/编辑器标签页标题里恰好含 PoE2 的窗口
    if any(b in low for b in ("chrome", "edge", "firefox", "visual studio", "bilibili", "poe2lab")):
        return False

    _, proc_path = _get_hwnd_process_info(hwnd)
    exe_name = os.path.basename(proc_path) if proc_path else ""
    if exe_name:
        if "poe2lab" in exe_name or "patcher" in exe_name:
            return False
        if "pathofexile" in exe_name or exe_name.startswith("poe2"):
            # 确认不是 WeGame 1 代 (511)
            if "(511)" in proc_path or "\\流放之路\\" in proc_path:
                return False
            return True

    # 兼容腾讯 WeGame 等非标准可执行文件名（如 client_x64.exe）但标题明确为《流放之路：降临》的窗口
    return any(h in low for h in POE2_WINDOW_HINTS)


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


def compute_cursor_popup_pos(mx: int, my: int, width: int, height: int) -> tuple[int, int]:
    """根据鼠标位置与当前屏幕工作区智能计算悬浮查价窗左上角坐标（右偏防遮挡，触边自动翻转左/上）。"""
    left, top, right, bottom = get_monitor_work_area(mx, my)
    margin = 10
    # 优先贴鼠标右侧弹出（不挡住鼠标正下方装备说明），若右侧空间不足则自动翻到鼠标左侧
    if mx + 24 + width <= right - margin:
        px = mx + 24
    elif mx - 20 - width >= left + margin:
        px = mx - 20 - width
    else:
        px = max(left + margin, right - width - margin)

    # 垂直方向优先略高于鼠标 48px，若超底边则向上收紧
    py = my - 48
    if py + height > bottom - margin:
        py = bottom - height - margin
    if py < top + margin:
        py = top + margin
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
    """将悬浮查价窗移动到鼠标旁边、套用半透明并强制置顶于无边框游戏之上。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return 0, 0
    try:
        cur_w, cur_h = get_window_size(hwnd, width or 440, height or 560)
        use_w = width if width > 120 else cur_w
        use_h = height if height > 120 else cur_h
        px, py = compute_cursor_popup_pos(mx, my, use_w, use_h)
        set_window_opacity(hwnd, opacity=opacity, tool_window=True)
        flags = SWP_SHOWWINDOW | (0 if (width > 120 and height > 120) else SWP_NOSIZE)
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
    """发送带真实硬件扫描码 (wScan) 的单次键盘事件，兼容 PoE2 DX12/Vulkan/国服客户端。"""
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.wScan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFFFF
    flags = KEYEVENTF_KEYUP if is_up else 0
    if vk in (VK_RCONTROL, VK_RMENU):
        flags |= KEYEVENTF_EXTENDEDKEY
    inp.union.ki.dwFlags = flags
    return int(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)))


def _is_vk_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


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
    time.sleep(0.02)


def _send_chord(mod_vk: int, key_vk: int) -> None:
    """按游戏帧级安全时序发送组合键（如 Ctrl+C / Ctrl+V），每步间隔 25–35ms 确保游戏引擎必采样。"""
    _send_single_key(mod_vk, False)
    time.sleep(0.028)
    _send_single_key(key_vk, False)
    time.sleep(0.036)
    _send_single_key(key_vk, True)
    time.sleep(0.022)
    _send_single_key(mod_vk, True)


def _tap_key(vk: int) -> None:
    _send_single_key(vk, False)
    time.sleep(0.032)
    _send_single_key(vk, True)


def _send_chord_keybd_event(mod_vk: int, key_vk: int) -> None:
    """Win32 传统 keybd_event 兜底通道（部分客户端钩子与 SendInput 行为不同）。"""
    mod_scan = user32.MapVirtualKeyW(mod_vk, MAPVK_VK_TO_VSC) & 0xFF
    key_scan = user32.MapVirtualKeyW(key_vk, MAPVK_VK_TO_VSC) & 0xFF
    user32.keybd_event(mod_vk, mod_scan, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(key_vk, key_scan, 0, 0)
    time.sleep(0.038)
    user32.keybd_event(key_vk, key_scan, KEYEVENTF_KEYUP, 0)
    time.sleep(0.025)
    user32.keybd_event(mod_vk, mod_scan, KEYEVENTF_KEYUP, 0)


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

    # 等待触发字母键（如 D/E）与 Alt 松开
    wait_list = [VK_LMENU, VK_RMENU, VK_MENU]
    if trigger_vk:
        wait_list.append(trigger_vk)
    _wait_trigger_keys_released(wait_list, max_wait=0.20)

    # 仅释放 Alt/Shift，如果玩家手指仍按着 Ctrl（Ctrl+D 场景），顺势直接发 C，避免发假 Ctrl UP 搞乱输入态！
    for vk in (VK_LMENU, VK_RMENU, VK_MENU, VK_LSHIFT, VK_RSHIFT, VK_SHIFT):
        if _is_vk_down(vk):
            _send_single_key(vk, True)
    time.sleep(0.025)

    captured = ""
    # 第 1 轮：若物理 Ctrl 已按下则直接点 C（否则发完整 Ctrl+C）
    if _is_vk_down(VK_LCONTROL) or _is_vk_down(VK_RCONTROL) or _is_vk_down(VK_CONTROL):
        _tap_key(VK_C)
    else:
        _send_chord(VK_LCONTROL, VK_C)
    captured = _poll_clipboard_change(marker, tries=8, interval=0.035, seq_before=seq_after_marker)
    if captured:
        diag["source"] = "captured_stage1_ctrl_c"

    # 第 2 轮：彻底释放所有修饰键，发 PoE2 原生高级复制 Ctrl+Alt+C
    if not captured:
        _release_modifiers()
        time.sleep(0.035)
        _send_triple_chord(VK_LCONTROL, VK_LMENU, VK_C)
        captured = _poll_clipboard_change(marker, tries=8, interval=0.035, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage2_ctrl_alt_c"

    # 第 3 轮：Win32 keybd_event 兜底通道
    if not captured:
        _release_modifiers()
        time.sleep(0.035)
        _send_chord_keybd_event(VK_CONTROL, VK_C)
        captured = _poll_clipboard_change(marker, tries=7, interval=0.035, seq_before=seq_after_marker)
        if captured:
            diag["source"] = "captured_stage3_keybd_event"

    if not captured:
        uipi = check_uipi_status()
        diag["uipi_blocked"] = bool(uipi.get("uipi_blocked"))
        # 恢复用户原剪贴板内容（不残留 sentinel），但严禁静默拿旧剪贴板物品伪装成当前悬停装备！
        if prev_clip and prev_clip != marker:
            set_clipboard_text(prev_clip)
        diag["source"] = "capture_failed"
        diag["error"] = (
            "检测到《流放之路 2》以管理员权限运行，请点击「管理员重启」后再按 Ctrl+D"
            if diag["uipi_blocked"]
            else "未检测到鼠标悬停物品，请把光标移到装备上再按 Ctrl+D"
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


def send_single_chat_command(command: str, target_hwnd: int = 0) -> tuple[bool, str]:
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
    _wait_trigger_keys_released([VK_F5, VK_F6, VK_LMENU, VK_RMENU], max_wait=0.18)
    _release_modifiers()
    _tap_key(VK_RETURN)
    time.sleep(0.075)
    _send_chord(VK_LCONTROL, VK_V)
    time.sleep(0.055)
    _tap_key(VK_RETURN)
    time.sleep(0.08)
    if prev_clip:
        set_clipboard_text(prev_clip)
    return True, f"已发送官方指令：{cmd}"


class HotkeyManager:
    """后台 Win32 全局快捷键消息循环（支持自定义按键、即时热重绑与冲突精确诊断）。"""

    def __init__(
        self,
        on_hotkey: Callable[[int, int, int], None],
        hotkey_map: dict[str, str] | None = None,
    ):
        self.on_hotkey = on_hotkey
        self._hotkey_map: dict[str, str] = dict(DEFAULT_HOTKEY_MAP)
        if isinstance(hotkey_map, dict):
            self._hotkey_map.update(hotkey_map)
        self._thread: threading.Thread | None = None
        self._clip_thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._running = False
        self._enabled = True
        self._ready_evt = threading.Event()
        self._id_to_vk: dict[int, int] = {}
        self.registered: dict[str, dict[str, Any]] = {}
        self.last_event: dict[str, Any] = {}

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._ready_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="PoE2LabHotkeys", daemon=True)
        self._thread.start()
        self._clip_thread = threading.Thread(target=self._clip_watch_loop, name="PoE2LabClipWatch", daemon=True)
        self._clip_thread.start()
        # 等待 Win32 线程完成首次 RegisterHotKey，确保前端首屏拿到的注册状态 100% 准确
        self._ready_evt.wait(timeout=2.5)

    def _clip_watch_loop(self) -> None:
        """零锁轻量化原生 Ctrl+C / Ctrl+Alt+C 剪贴板监听（100% 绕过腾讯 ACE/TP 反作弊对模拟按键的拦截）。

        严格防误触与防连扫：
        1. 仅当《流放之路 2》游戏窗口位于前台时响应原生 Ctrl+C，绝不在浏览器/微信/桌面复制文本时误扫！
        2. 同文本 3.0s 去重 + 忽略内部写入与 sentinel，杜绝剪贴板工具回写引发连扫循环！
        """
        global _PRECAPTURED_ITEM_TEXT
        last_seq = int(user32.GetClipboardSequenceNumber() or 0)
        last_trig_txt = ""
        last_trig_ts = 0.0
        while self._running:
            time.sleep(0.08)
            try:
                seq = int(user32.GetClipboardSequenceNumber() or 0)
                if seq == last_seq:
                    continue
                last_seq = seq
                if not self._enabled:
                    continue
                with _CLIP_LOCK:
                    if time.monotonic() < _SUPPRESS_CLIP_UNTIL:
                        continue
                    internal_clip = _LAST_INTERNAL_CLIP
                fg_hwnd, fg_title = get_foreground_window_info()
                if _is_own_overlay_title(fg_title):
                    continue
                # 严格限定：仅当 PoE2 游戏在前台时监听原生 Ctrl+C，彻底杜绝桌面/聊天软件误触发与连扫！
                if not is_poe2_window(fg_hwnd):
                    continue
                # 兼容官方 AI 助手等多插件短暂占用剪贴板：分 3 次退避读取（40ms / 85ms / 150ms）
                txt = ""
                for wait_s in (0.04, 0.045, 0.065):
                    time.sleep(wait_s)
                    cand = get_clipboard_text()
                    if cand and cand != "__POE2LAB_CAPTURE_SENTINEL__" and cand != internal_clip and looks_like_poe2_item(cand):
                        txt = cand
                        break
                if not txt:
                    continue
                # 再次同步最新序列号，防止读取期间的重复事件重入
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
                    "fg_title": fg_title[:60],
                    "is_poe2_fg": True,
                    "at": time.strftime("%H:%M:%S"),
                }
                threading.Thread(
                    target=self._dispatch_safe,
                    args=(HK_PRICE_CHECK, fg_hwnd, -1),
                    daemon=True,
                ).start()
            except Exception:
                pass

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def stop(self) -> None:
        self._running = False
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = 0

    def rebind(self, hotkey_map: dict[str, str]) -> dict[str, dict[str, Any]]:
        """热重绑自定义快捷键（无需重启软件）。"""
        self.stop()
        merged = dict(DEFAULT_HOTKEY_MAP)
        if isinstance(hotkey_map, dict):
            merged.update(hotkey_map)
        self._hotkey_map = merged
        self.start()
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        ok_cnt = sum(1 for v in self.registered.values() if v.get("ok"))
        fail_cnt = sum(1 for v in self.registered.values() if not v.get("disabled") and not v.get("ok"))
        return {
            "enabled": self._enabled,
            "ok_count": ok_cnt,
            "fail_count": fail_cnt,
            "items": [dict(self.registered.get(m["key"], {"key": m["key"], "label": m["label"], "combo": m["default"], "ok": False})) for m in HOTKEY_META],
            "last_event": dict(self.last_event),
        }

    def _loop(self) -> None:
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
            # 若旧配置中的 Alt+A 与微信/QQ等截图软件冲突（Win32 1409），自动回退到无冲突的 Alt+X / F8
            if not ok and err_code == 1409 and key == "snip_appraise":
                orig_combo = canonical
                for fb_combo in ("Alt+X", "Ctrl+Shift+X", "F8"):
                    if fb_combo.upper() == orig_combo.upper():
                        continue
                    fb_parsed = parse_hotkey_combo(fb_combo)
                    if not fb_parsed:
                        continue
                    fb_mods, fb_vk, fb_canon = fb_parsed
                    ctypes.set_last_error(0)
                    if user32.RegisterHotKey(None, hk_id, fb_mods, fb_vk):
                        ok = True
                        vk = fb_vk
                        canonical = fb_canon
                        err_code = 0
                        err_msg = f"原 {orig_combo} 与截图软件冲突，已自动切至 {fb_canon}"
                        break
            if not ok:
                if err_code == 1409:
                    if canonical.upper() in ("ALT+A", "CTRL+ALT+A"):
                        err_msg = "与微信/QQ截图键冲突（建议改为 Alt+X 或 F8）"
                    elif canonical.upper() == "CTRL+D":
                        err_msg = "已被官方 AI 助手或其他软件占用（可改用 Alt+D）"
                    else:
                        err_msg = "已被其他软件占用（请在下方更换按键）"
                else:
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
            while self._running:
                ret = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and self._enabled:
                    hk_id = int(msg.wParam)
                    fg_hwnd, fg_title = get_foreground_window_info()
                    vk = self._id_to_vk.get(hk_id, 0)
                    self.last_event = {
                        "hk_id": hk_id,
                        "key": HK_ID_TO_KEY.get(hk_id, str(hk_id)),
                        "fg_title": fg_title[:60],
                        "is_poe2_fg": is_poe2_window(fg_hwnd),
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
        try:
            self.on_hotkey(hk_id, fg_hwnd, vk)
        except Exception as exc:
            self.last_event["error"] = str(exc)[:160]
