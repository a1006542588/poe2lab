"""纯 Win32 ctypes 系统桥接模块（100% 合规：零内存读取、零客户端注入）。

职责：
1. 注册/监听全局快捷键（Ctrl+D 查价、Alt+E 换装对比、Alt+M 刷图、Alt+C 开荒、F5/F6 单动作指令、F9 显隐）
2. 安全读写 Windows Unicode 剪贴板并触发原生 Ctrl+C 捕获鼠标悬停装备文本
3. 检测 PoE2 游戏窗口（国际服/Steam/WeGame 国服）并在 Esc 隐藏时把焦点还给游戏
4. 发送严格单键单动作官方聊天指令（/hideout、/reloaditemfilter、/remaining 等）
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import time
from typing import Callable

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Win32 constants
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

VK_CONTROL = 0x11
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_MENU = 0x12
VK_SHIFT = 0x10
VK_RETURN = 0x0D
VK_C = 0x43
VK_D = 0x44
VK_E = 0x45
VK_M = 0x4D
VK_V = 0x56
VK_F5 = 0x74
VK_F6 = 0x75
VK_F9 = 0x78

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

# Hotkey IDs
HK_PRICE_CHECK = 1001
HK_COMPARE_GEAR = 1002
HK_MAP_HUD = 1003
HK_CAMPAIGN = 1004
HK_HIDEOUT = 1005
HK_RELOAD_FILTER = 1006
HK_TOGGLE_SHOW = 1007

POE2_WINDOW_HINTS = (
    "path of exile 2",
    "流放之路：降临",
    "流放之路:降临",
    "流放之路降临",
    "流放之路2",
    "流放之路 2",
    "poe2",
)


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


# Configure kernel32 / user32 signatures for 64-bit Windows safety
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT


def get_foreground_window_info() -> tuple[int, str]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return int(hwnd), ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return int(hwnd), buf.value


def is_poe2_foreground() -> bool:
    _, title = get_foreground_window_info()
    low = (title or "").strip().lower()
    if not low:
        return False
    if "poe2 lab" in low or "流放实验室" in low:
        return False
    return any(h in low for h in POE2_WINDOW_HINTS)


def focus_window(hwnd: int) -> bool:
    if not hwnd:
        return False
    try:
        if user32.IsWindow(hwnd):
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception:
        pass
    return False


def get_clipboard_text() -> str:
    for _ in range(5):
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


def set_clipboard_text(text: str) -> bool:
    data = (text or "").encode("utf-16-le") + b"\x00\x00"
    for _ in range(5):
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
        time.sleep(0.025)
    return False


def _send_key_events(events: list[tuple[int, bool]]) -> None:
    arr = (INPUT * len(events))()
    for i, (vk, is_up) in enumerate(events):
        arr[i].type = INPUT_KEYBOARD
        arr[i].union.ki.wVk = vk
        arr[i].union.ki.dwFlags = KEYEVENTF_KEYUP if is_up else 0
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def _release_modifiers() -> None:
    _send_key_events([
        (VK_MENU, True),
        (VK_SHIFT, True),
        (VK_CONTROL, True),
        (VK_LCONTROL, True),
        (VK_RCONTROL, True),
    ])


def capture_hovered_item_text() -> str:
    """触发原生 Ctrl+C 捕获鼠标悬停的 PoE2 装备文本（零内存读取）。"""
    marker = "__POE2LAB_CAPTURE_SENTINEL__"
    prev_clip = get_clipboard_text()
    set_clipboard_text(marker)
    time.sleep(0.03)
    # 释放触发热键时的修饰键，避免残留 Alt 影响游戏复制
    _release_modifiers()
    time.sleep(0.025)
    _send_key_events([
        (VK_CONTROL, False),
        (VK_C, False),
        (VK_C, True),
        (VK_CONTROL, True),
    ])
    captured = ""
    for _ in range(12):
        time.sleep(0.035)
        cur = get_clipboard_text()
        if cur and cur != marker:
            captured = cur
            break
    if not captured and prev_clip and prev_clip != marker:
        # 若用户刚刚手动按过 Ctrl+C（或在非游戏窗口测试），回退使用原剪贴板内容
        set_clipboard_text(prev_clip)
        if looks_like_poe2_item(prev_clip):
            return prev_clip
        return ""
    return captured


def looks_like_poe2_item(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 12:
        return False
    signals = (
        "Item Class:",
        "Rarity:",
        "--------",
        "物品类别:",
        "物品类别：",
        "稀 有 度:",
        "稀有度:",
        "稀有度：",
    )
    return any(s in t for s in signals)


def send_single_chat_command(command: str, target_hwnd: int = 0) -> tuple[bool, str]:
    """向 PoE2 聊天框发送严格单键单动作官方指令（如 /hideout、/reloaditemfilter、/invite、/tradewith、/kick、单条感谢密语）。"""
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
    # 合规单条交易礼貌密语（@买家 短回复）
    is_safe_whisper = cmd.startswith("@") and " " in cmd and len(cmd.split(" ", 1)[0]) >= 2
    if not (is_safe_slash or is_safe_whisper):
        return False, f"指令 {cmd[:32]} 不在官方安全白名单内"

    if target_hwnd and not is_poe2_foreground():
        focus_window(target_hwnd)
        time.sleep(0.08)

    if not is_poe2_foreground():
        return False, "当前未处于《流放之路 2》游戏窗口，已跳过发送"

    prev_clip = get_clipboard_text()
    set_clipboard_text(cmd)
    _release_modifiers()
    time.sleep(0.03)
    _send_key_events([(VK_RETURN, False), (VK_RETURN, True)])
    time.sleep(0.05)
    _send_key_events([(VK_CONTROL, False), (VK_V, False), (VK_V, True), (VK_CONTROL, True)])
    time.sleep(0.04)
    _send_key_events([(VK_RETURN, False), (VK_RETURN, True)])
    time.sleep(0.06)
    if prev_clip:
        set_clipboard_text(prev_clip)
    return True, f"已发送官方指令：{cmd}"


class HotkeyManager:
    """后台 Win32 全局快捷键消息循环。"""

    def __init__(self, on_hotkey: Callable[[int, int], None]):
        self.on_hotkey = on_hotkey
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._running = False
        self._enabled = True
        self.registered: dict[int, bool] = {}

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="PoE2LabHotkeys", daemon=True)
        self._thread.start()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def stop(self) -> None:
        self._running = False
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass

    def _loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        bindings = [
            (HK_PRICE_CHECK, MOD_CONTROL | MOD_NOREPEAT, VK_D),
            (HK_COMPARE_GEAR, MOD_ALT | MOD_NOREPEAT, VK_E),
            (HK_MAP_HUD, MOD_ALT | MOD_NOREPEAT, VK_M),
            (HK_CAMPAIGN, MOD_ALT | MOD_NOREPEAT, VK_C),
            (HK_HIDEOUT, MOD_NOREPEAT, VK_F5),
            (HK_RELOAD_FILTER, MOD_NOREPEAT, VK_F6),
            (HK_TOGGLE_SHOW, MOD_NOREPEAT, VK_F9),
        ]
        for hk_id, mods, vk in bindings:
            ok = bool(user32.RegisterHotKey(None, hk_id, mods, vk))
            self.registered[hk_id] = ok

        msg = wintypes.MSG()
        try:
            while self._running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY and self._enabled:
                    hk_id = int(msg.wParam)
                    fg_hwnd, _ = get_foreground_window_info()
                    threading.Thread(
                        target=self._dispatch_safe,
                        args=(hk_id, fg_hwnd),
                        daemon=True,
                    ).start()
        finally:
            for hk_id, _, _ in bindings:
                try:
                    user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass

    def _dispatch_safe(self, hk_id: int, fg_hwnd: int) -> None:
        try:
            self.on_hotkey(hk_id, fg_hwnd)
        except Exception:
            pass
