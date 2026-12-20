"""PoE2 游戏内真镂空透明 + 硬件点击穿透网格浮层引擎（12×5 背包 & 12×12 / 24×24 仓库页）。

技术实现（100% 合规：零内存读取、零客户端注入）：
- 纯 Win32 `WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`
- 使用 Pillow 生成 32 位预乘 Alpha (RGBa -> BGRa) 图像，通过 `UpdateLayeredWindow(ULW_ALPHA)` 零闪烁绘制：
  * 格子内部完全镂空（Alpha=0），100% 透出游戏里真实的引路石/碑牌/通货图标；
  * 鼠标悬停与点击 100% 硬件穿透直达 PoE2 游戏格子，不抢焦点、不误触；
  * 仅在已定价格子绘制左上微标（卖/爆/留/洗）、底部半透价签条（1D / 25C / 5E）、出货流光金框与 F2 绿色待上架高亮框。
- 支持一键切换「校准框位模式」：临时解除 `WS_EX_TRANSPARENT`，原生 Win32 `WM_NCHITTEST` 支持丝滑拖拽移动 + 四边/右下角实时缩放，双击或点完成即刻持久化坐标并恢复点击穿透！
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import threading
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFont

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Win32 Styles & Messages
WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
GWL_EXSTYLE = -20

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040

WM_DESTROY = 0x0002
WM_SIZE = 0x0005
WM_NCHITTEST = 0x0084
WM_LBUTTONDBLCLK = 0x0203
WM_NCLBUTTONDBLCLK = 0x00A3
WM_EXITSIZEMOVE = 0x0232
WM_SIZING = 0x0214
WM_MOVING = 0x0216
WM_APP_SYNC = 0x8001
WM_APP_CLOSE = 0x8002

HTCLIENT = 1
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
ULW_ALPHA = 0x00000002
DIB_RGB_COLORS = 0
CS_DBLCLKS = 0x0008


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


# Declare 64-bit Win32 signatures
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_WIN_FONTS_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sz = max(8, int(size))
    key = (kind, sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if kind == "num":
        cands = ("arialbd.ttf", "seguisb.ttf", "bahnschrift.ttf", "consolab.ttf", "msyhbd.ttc")
    elif kind == "mono":
        cands = ("consolab.ttf", "seguisb.ttf", "msyhbd.ttc", "msyh.ttc")
    else:
        cands = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "seguisb.ttf")
    for fn in cands:
        p = os.path.join(_WIN_FONTS_DIR, fn)
        if os.path.isfile(p):
            try:
                f = ImageFont.truetype(p, sz)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _text_center(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, font: Any, fill: tuple[int, int, int, int]) -> None:
    if not text:
        return
    x1, y1, x2, y2 = box
    try:
        bb = draw.textbbox((0, 0), text, font=font)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        tx = x1 + max(0, (x2 - x1 - tw) // 2) - bb[0]
        ty = y1 + max(0, (y2 - y1 - th) // 2) - bb[1]
        draw.text((tx, ty), text, font=font, fill=fill)
    except Exception:
        draw.text((x1 + 2, y1 + 1), text, font=font, fill=fill)


def _text_center_outlined(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    font: Any,
    fill: tuple[int, int, int, int],
    stroke_fill: tuple[int, int, int, int] = (8, 8, 12, 255),
    stroke_width: int = 2,
) -> None:
    if not text:
        return
    x1, y1, x2, y2 = box
    sw = max(0, int(stroke_width))
    try:
        bb = draw.textbbox((0, 0), text, font=font, stroke_width=sw)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        tx = x1 + (x2 - x1 - tw) // 2 - bb[0]
        ty = y1 + (y2 - y1 - th) // 2 - bb[1]
        draw.text((tx, ty), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke_fill)
    except Exception:
        _text_center(draw, box, text, font, fill)


def _render_waystone_mods_cells(
    draw: ImageDraw.ImageDraw,
    *,
    c_cnt: int,
    r_cnt: int,
    cw: float,
    ch: float,
    data: dict[str, dict[str, Any]],
    is_demo: bool,
    ws_filter_active: bool,
) -> None:
    """引路石词缀数直显渲染器：9词紫金 / 8词鎏金 / 6-7词青绿 / 低词灰蓝，支持高危红标与非命中压暗。"""
    cell_min = min(cw, ch)
    show_tier_badge = cell_min >= 28.0
    show_corr_dot = cell_min >= 34.0
    compact_quad = cell_min < 28.0

    # 超大居中粗体数字（占格高约 55%）
    num_sz = max(12, min(36, int(round(cell_min * 0.56))))
    num_2digit_sz = max(10, min(28, int(round(cell_min * 0.44))))
    f_num = _load_font("num", num_sz)
    f_num_2d = _load_font("num", num_2digit_sz)
    f_tier = _load_font("mono", max(8, min(11, int(round(cell_min * 0.19)))))
    f_bang = _load_font("num", max(9, min(13, int(round(cell_min * 0.24)))))
    f_dim = _load_font("num", max(10, min(16, int(round(cell_min * 0.34)))))

    inferred_filter = ws_filter_active or any(
        (it.get("matched") is False) or bool(it.get("dimmed"))
        for it in data.values()
        if isinstance(it, dict)
    )

    for _key, it in data.items():
        if not isinstance(it, dict):
            continue
        try:
            c = int(it.get("col", 0))
            r = int(it.get("row", 0))
        except Exception:
            continue
        if not (0 <= c < c_cnt and 0 <= r < r_cnt):
            continue

        pad = 1 if not compact_quad else 0
        x1 = int(round(c * cw)) + pad
        y1 = int(round(r * ch)) + pad
        x2 = int(round((c + 1) * cw)) - pad - 1
        y2 = int(round((r + 1) * ch)) - pad - 1
        bw = x2 - x1
        bh = y2 - y1
        if bw < 10 or bh < 10:
            continue

        mod_count = max(0, int(it.get("mod_count") or 0))
        tier = int(it.get("tier") or 0)
        is_dangerous = bool(it.get("is_dangerous"))
        corrupted = bool(it.get("corrupted"))
        matched = bool(it.get("matched", True))
        dimmed = bool(it.get("dimmed", False)) or (inferred_filter and not matched)

        # 演示预览背景：模拟游戏暗色格底 + 隐约引路石菱形轮廓（真实游戏下为全透明镂空）
        if is_demo:
            draw.rounded_rectangle([x1, y1, x2, y2], radius=3, fill=(18, 16, 26, 210), outline=(54, 48, 66, 160), width=1)
            if not dimmed and bw >= 26:
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                rx = max(5, int(bw * 0.28))
                ry = max(6, int(bh * 0.34))
                stone_col = (56, 36, 62, 130) if corrupted else (42, 48, 60, 120)
                draw.polygon([(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)], fill=stone_col)

        # ==================== 1) 筛选未命中：暗色压暗遮罩（只让目标 8/9 词发亮） ====================
        if dimmed:
            draw.rounded_rectangle(
                [x1, y1, x2, y2],
                radius=3,
                fill=(8, 10, 14, 155),
                outline=(42, 46, 56, 105),
                width=1,
            )
            if show_tier_badge:
                _text_center(draw, (x1, y1, x2, y2), str(mod_count), f_dim, (130, 138, 154, 88))
            continue

        # ==================== 2) 命中引路石：按词缀数分级高亮灯塔 ====================
        if mod_count >= 9:
            outer_col = (255, 84, 214, 255)      # #FF54D6 霓虹品红
            inner_col = (255, 216, 107, 235)     # #FFD86B 鎏金内框
            pill_bg = (30, 8, 36, 206)
            pill_rim = (255, 84, 214, 155)
            num_col = (255, 134, 238, 255)       # 明亮品红霓虹数字（与 8 词金一眼区分）
            stroke_col = (18, 4, 24, 255)
            border_w = 3 if not compact_quad else 2
        elif mod_count == 8:
            outer_col = (245, 196, 81, 255)      # #F5C451 暖鎏金
            inner_col = (255, 234, 160, 160)
            pill_bg = (28, 20, 6, 202)
            pill_rim = (245, 196, 81, 145)
            num_col = (255, 226, 126, 255)       # 璀璨金数字
            stroke_col = (18, 12, 4, 255)
            border_w = 2
        elif mod_count >= 6:
            outer_col = (79, 209, 197, 245)      # #4FD1C5 奥术青绿
            inner_col = None
            pill_bg = (8, 24, 26, 186)
            pill_rim = (79, 209, 197, 115)
            num_col = (128, 244, 232, 255)       # 亮青数字
            stroke_col = (6, 16, 18, 255)
            border_w = 2 if not compact_quad else 1
        else:
            outer_col = (124, 134, 152, 120)     # 柔和石板灰蓝（低视觉干扰）
            inner_col = None
            pill_bg = (12, 14, 20, 142)
            pill_rim = (110, 120, 138, 70)
            num_col = (176, 186, 204, 215)
            stroke_col = (8, 10, 14, 225)
            border_w = 1

        # 居中半透圆角胶囊/圆形衬底（占中心 ~64%，边缘仍透出游戏真实引路石图标！）
        ny_shift = 2 if show_tier_badge else 0
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0 + ny_shift
        pr_x = max(7, int(round(bw * (0.33 if mod_count >= 8 else 0.29))))
        pr_y = max(7, int(round(bh * (0.31 if mod_count >= 8 else 0.28))))
        px1 = int(round(cx - pr_x))
        py1 = int(round(cy - pr_y))
        px2 = int(round(cx + pr_x))
        py2 = int(round(cy + pr_y))
        pill_rad = max(4, min(pr_x, pr_y))
        draw.rounded_rectangle([px1, py1, px2, py2], radius=pill_rad, fill=pill_bg, outline=pill_rim, width=1)

        # 超大加粗居中词缀数
        num_txt = str(mod_count)
        use_font = f_num_2d if len(num_txt) >= 2 else f_num
        sw = 2 if not compact_quad else 1
        _text_center_outlined(
            draw,
            (x1 + 1, y1 + ny_shift * 2, x2 - 1, y2),
            num_txt,
            use_font,
            num_col,
            stroke_fill=stroke_col,
            stroke_width=sw,
        )

        # 外框描边（9词双层霓虹紫+金内框 / 8词鎏金框 / 6-7词青框 / 低词淡灰框）
        rad = 4 if not compact_quad else 2
        draw.rounded_rectangle([x1, y1, x2, y2], radius=rad, outline=outer_col, width=border_w)
        if inner_col and not compact_quad and mod_count >= 9 and bw >= 26:
            draw.rounded_rectangle([x1 + 2, y1 + 2, x2 - 2, y2 - 2], radius=max(2, rad - 1), outline=inner_col, width=1)

        # 左上角阶位微标（T15 / T16，仅格宽 ≥ 28px 时绘制，保证 24×24 大仓极净不糊）
        if show_tier_badge and tier > 0:
            t_txt = f"T{tier}"
            tw_b = 21 if tier >= 10 else 16
            th_b = 12
            t_col = (255, 224, 148, 255) if tier >= 16 else ((218, 232, 245, 245) if tier >= 15 else (164, 174, 190, 225))
            draw.rounded_rectangle([x1 + 2, y1 + 2, x1 + 2 + tw_b, y1 + 2 + th_b], radius=3, fill=(10, 9, 16, 222))
            _text_center(draw, (x1 + 2, y1 + 2, x1 + 2 + tw_b, y1 + 2 + th_b), t_txt, f_tier, t_col)

        # 左下角极简腐化小红点（仅大格显示，零遮挡）
        if show_corr_dot and corrupted:
            draw.ellipse([x1 + 3, y2 - 8, x1 + 8, y2 - 3], fill=(224, 62, 82, 235), outline=(255, 210, 215, 200), width=1)

        # 右上角致命高危警示（猩红「!」徽章 + 顶部红斜角线，确保绝不误入废图）
        if is_dangerous:
            if not compact_quad:
                slash_len = min(14, bw // 3)
                draw.polygon(
                    [(x2 - slash_len, y1 + 1), (x2 - 1, y1 + 1), (x2 - 1, y1 + slash_len)],
                    fill=(220, 32, 52, 205),
                )
                bx1, by1, bx2, by2 = x2 - 15, y1 + 2, x2 - 2, y1 + 15
                draw.rounded_rectangle([bx1, by1, bx2, by2], radius=3, fill=(214, 30, 48, 248), outline=(255, 224, 228, 245), width=1)
                _text_center(draw, (bx1, by1, bx2, by2), "!", f_bang, (255, 250, 250, 255))
            else:
                # 24×24 超密格：紧凑右上猩红「!」点标
                bx1, by1, bx2, by2 = x2 - 9, y1 + 1, x2 - 1, y1 + 9
                draw.rounded_rectangle([bx1, by1, bx2, by2], radius=2, fill=(222, 32, 52, 248))
                _text_center(draw, (bx1, by1, bx2, by2), "!", _load_font("num", 8), (255, 252, 252, 255))


def render_grid_image(
    width: int,
    height: int,
    *,
    cols: int = 12,
    rows: int = 5,
    cells: dict[str, dict[str, Any]] | None = None,
    active_key: str = "",
    scan_mode_active: bool = False,
    calibrating: bool = False,
    is_demo: bool = False,
    mode_label: str = "背包 12×5",
    display_mode: str = "valuation",
    ws_filter_active: bool = False,
) -> Image.Image:
    """渲染 32 位 RGBA 真镂空透明网格图像（空白格中心完全透明 Alpha=0，直接透出游戏图标）。"""
    w = max(200, int(width))
    h = max(100, int(height))
    c_cnt = max(1, int(cols or 12))
    r_cnt = max(1, int(rows or 5))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cw = w / float(c_cnt)
    ch = h / float(r_cnt)
    dense = (c_cnt >= 20 or cw < 32)

    # ==================== 校准模式：半透琥珀对齐蓝图 + 四角缩放抓手 ====================
    if calibrating:
        draw.rectangle([0, 0, w - 1, h - 1], fill=(14, 11, 20, 138), outline=(245, 204, 118, 255), width=2)
        for ci in range(1, c_cnt):
            gx = int(round(ci * cw))
            draw.line([(gx, 2), (gx, h - 3)], fill=(216, 168, 90, 155), width=1)
        for ri in range(1, r_cnt):
            gy = int(round(ri * ch))
            draw.line([(2, gy), (w - 3, gy)], fill=(216, 168, 90, 155), width=1)

        # 居中对齐提示胶囊
        banner_w = min(w - 28, 460)
        banner_h = 54
        bx1 = (w - banner_w) // 2
        by1 = (h - banner_h) // 2
        bx2 = bx1 + banner_w
        by2 = by1 + banner_h
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=(14, 11, 20, 232), outline=(255, 224, 148, 240), width=2)
        f_title = _load_font("zh", 14)
        f_sub = _load_font("zh", 11)
        _text_center(draw, (bx1 + 8, by1 + 4, bx2 - 8, by1 + 27), f"校准 {mode_label} 框位 · 拖动边框贴合游戏格子", f_title, (255, 228, 158, 255))
        _text_center(draw, (bx1 + 8, by1 + 28, bx2 - 8, by2 - 4), f"拖右下角金色三角缩放 ({w}×{h}) · 双击框内或点上方「完成校准」锁定穿透", f_sub, (190, 236, 230, 245))

        # 右下角显眼金色缩放三角手柄
        grip = 26
        draw.polygon([(w - grip, h - 2), (w - 2, h - grip), (w - 2, h - 2)], fill=(245, 204, 118, 245))
        draw.line([(w - 17, h - 4), (w - 4, h - 17)], fill=(18, 14, 24, 230), width=2)
        draw.line([(w - 11, h - 4), (w - 4, h - 11)], fill=(18, 14, 24, 230), width=2)
        # 其余三角校准角标
        for (px, py, dx, dy) in ((2, 2, 14, 14), (w - 3, 2, -14, 14), (2, h - 3, 14, -14)):
            draw.line([(px, py), (px + dx, py)], fill=(255, 224, 148, 255), width=3)
            draw.line([(px, py), (px, py + dy)], fill=(255, 224, 148, 255), width=3)
        return img

    # ==================== 正常真镂空穿透模式 ====================
    # 扫包开启时，在整框最外圈画 1px 极细淡金对齐框（中心 100% 镂空，方便确认是否对齐背包）
    if scan_mode_active:
        draw.rectangle([0, 0, w - 1, h - 1], outline=(92, 199, 191, 145), width=1)
        # 四角 L 型微型青色瞄准角标
        arm = 10
        for (px, py, dx, dy) in ((0, 0, arm, arm), (w - 1, 0, -arm, arm), (0, h - 1, arm, -arm), (w - 1, h - 1, -arm, -arm)):
            draw.line([(px, py), (px + dx, py)], fill=(92, 215, 206, 220), width=2)
            draw.line([(px, py), (px, py + dy)], fill=(92, 215, 206, 220), width=2)

    data = cells or {}
    if not data:
        return img

    if str(display_mode or "valuation") == "waystone_mods":
        _render_waystone_mods_cells(
            draw,
            c_cnt=c_cnt,
            r_cnt=r_cnt,
            cw=cw,
            ch=ch,
            data=data,
            is_demo=is_demo,
            ws_filter_active=ws_filter_active,
        )
        return img

    price_font_sz = 10 if dense else max(11, min(14, int(ch * 0.25)))
    tag_font_sz = 9 if dense else max(10, min(12, int(ch * 0.20)))
    mid_font_sz = 9 if dense else max(11, min(13, int(ch * 0.22)))
    f_price = _load_font("mono", price_font_sz)
    f_tag = _load_font("zh", tag_font_sz)
    f_mid = _load_font("zh", mid_font_sz)

    for key, it in data.items():
        try:
            c = int(it.get("col", 0))
            r = int(it.get("row", 0))
        except Exception:
            continue
        if not (0 <= c < c_cnt and 0 <= r < r_cnt):
            continue

        x1 = int(round(c * cw)) + 1
        y1 = int(round(r * ch)) + 1
        x2 = int(round((c + 1) * cw)) - 2
        y2 = int(round((r + 1) * ch)) - 2
        if x2 - x1 < 12 or y2 - y1 < 12:
            continue

        is_jp = bool(it.get("is_jackpot"))
        is_active = bool(active_key and key == active_key)
        tag = str(it.get("action_tag") or "卖")
        price_lbl = str(it.get("price_label") or "—")

        # 底部价签条高度（占底部 ~30%，上方 70% 中心完全透明 Alpha=0 露真图标！）
        strip_h = max(12, min(20, int((y2 - y1) * 0.32))) if not dense else max(10, min(14, int((y2 - y1) * 0.42)))
        sy1 = y2 - strip_h

        # 演示模式下在无底层游戏图标时，轻绘半透明背景与微弱阶位水印方便直观预览；真实游戏内保持 100% 镂空！
        if is_demo:
            draw.rounded_rectangle([x1, y1, x2, y2], radius=4, fill=(14, 12, 20, 118))
            badge = str(it.get("short_badge") or "")
            if badge and not dense:
                _text_center(draw, (x1 + 2, y1 + 6, x2 - 2, sy1), badge, f_mid, (232, 224, 210, 185))

        # 1) 底部价签条（高对比暗底 + 金/绿顶细线）
        if is_active:
            strip_bg = (16, 56, 34, 240)
            strip_line = (110, 232, 152, 255)
            price_col = (232, 255, 238, 255)
        elif is_jp:
            strip_bg = (72, 48, 12, 238)
            strip_line = (255, 226, 148, 255)
            price_col = (255, 244, 194, 255)
        else:
            strip_bg = (9, 8, 14, 228)
            strip_line = (216, 168, 90, 130)
            price_col = (244, 188, 122, 255) if price_lbl != "—" else (150, 140, 132, 210)

        draw.rectangle([x1 + 1, sy1, x2 - 1, y2 - 1], fill=strip_bg)
        draw.line([(x1 + 1, sy1), (x2 - 1, sy1)], fill=strip_line, width=1)
        _text_center(draw, (x1 + 1, sy1, x2 - 1, y2 - 1), price_lbl, f_price, price_col)

        # 2) 左上角微标（卖/爆/留/洗），小胶囊暗底确保在任意高亮图标上都清晰可读
        if not dense or is_jp or is_active:
            tag_colors = {
                "爆": (255, 232, 152, 255),
                "卖": (244, 204, 126, 255),
                "留": (124, 230, 223, 255),
                "洗": (196, 188, 178, 240),
            }
            tc = tag_colors.get(tag, (244, 204, 126, 255))
            tw_box = 15 if not dense else 12
            th_box = 14 if not dense else 11
            draw.rounded_rectangle([x1 + 1, y1 + 1, x1 + tw_box, y1 + th_box], radius=3, fill=(10, 8, 15, 215))
            _text_center(draw, (x1 + 1, y1 + 1, x1 + tw_box, y1 + th_box), tag, f_tag, tc)

        # 3) 外框描边（普通淡框 / 出货流光双金框 / F2 翠绿强脉冲框）
        if is_active:
            draw.rounded_rectangle([x1, y1, x2, y2], radius=4, outline=(101, 230, 146, 255), width=3)
            if not dense:
                # 右上角 F2 小绿标
                draw.rounded_rectangle([x2 - 22, y1 + 1, x2 - 1, y1 + 14], radius=3, fill=(24, 124, 66, 245))
                _text_center(draw, (x2 - 22, y1 + 1, x2 - 1, y1 + 14), "F2", _load_font("mono", 9), (235, 255, 240, 255))
        elif is_jp:
            draw.rounded_rectangle([x1, y1, x2, y2], radius=4, outline=(255, 224, 148, 255), width=2)
        else:
            draw.rounded_rectangle([x1, y1, x2, y2], radius=4, outline=(216, 168, 90, 120), width=1)

    return img


class HollowGridOverlay:
    """线程安全的 Win32 真镂空透明网格覆盖层（独立轻量消息循环线程，支持动态校准与实时重绘）。"""

    CLASS_NAME = "PoE2LabHollowGridOverlayV2"
    WINDOW_TITLE = "流放实验室 · 游戏内镂空透明网格"

    def __init__(
        self,
        on_rect_changed: Callable[[list[int]], None] | None = None,
        on_calibration_done: Callable[[], None] | None = None,
    ):
        self.on_rect_changed = on_rect_changed
        self.on_calibration_done = on_calibration_done
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd: int = 0
        self._wndproc_ref = None  # keep ctypes callback alive

        self._visible: bool = False
        self._calibrating: bool = False
        self._rect: list[int] = [1272, 588, 632, 264]
        self._cols: int = 12
        self._rows: int = 5
        self._cells: dict[str, dict[str, Any]] = {}
        self._active_key: str = ""
        self._scan_mode_active: bool = False
        self._is_demo: bool = False
        self._mode_label: str = "背包 12×5"
        self._display_mode: str = "valuation"
        self._ws_filter_active: bool = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._thread_main, name="PoE2LabHollowGrid", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def stop(self) -> None:
        hwnd = self._hwnd
        if hwnd and user32.IsWindow(hwnd):
            try:
                user32.PostMessageW(hwnd, WM_APP_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._hwnd = 0

    @property
    def hwnd(self) -> int:
        return self._hwnd

    @property
    def is_calibrating(self) -> bool:
        with self._lock:
            return self._calibrating

    def update_state(
        self,
        *,
        visible: bool | None = None,
        calibrating: bool | None = None,
        rect: list[int] | None = None,
        cols: int | None = None,
        rows: int | None = None,
        cells: dict[str, dict[str, Any]] | None = None,
        active_key: str | None = None,
        scan_mode_active: bool | None = None,
        is_demo: bool | None = None,
        mode_label: str | None = None,
        display_mode: str | None = None,
        ws_filter_active: bool | None = None,
    ) -> None:
        with self._lock:
            if visible is not None:
                self._visible = bool(visible)
            if calibrating is not None:
                self._calibrating = bool(calibrating)
            if rect is not None and len(rect) == 4:
                self._rect = [int(rect[0]), int(rect[1]), max(200, int(rect[2])), max(100, int(rect[3]))]
            if cols is not None:
                self._cols = max(1, int(cols))
            if rows is not None:
                self._rows = max(1, int(rows))
            if cells is not None:
                self._cells = dict(cells)
            if active_key is not None:
                self._active_key = str(active_key)
            if scan_mode_active is not None:
                self._scan_mode_active = bool(scan_mode_active)
            if is_demo is not None:
                self._is_demo = bool(is_demo)
            if mode_label is not None:
                self._mode_label = str(mode_label)
            if display_mode is not None:
                self._display_mode = str(display_mode or "valuation")
            if ws_filter_active is not None:
                self._ws_filter_active = bool(ws_filter_active)
        self._post_sync()

    def _post_sync(self) -> None:
        hwnd = self._hwnd
        if hwnd and user32.IsWindow(hwnd):
            try:
                user32.PostMessageW(hwnd, WM_APP_SYNC, 0, 0)
            except Exception:
                pass

    def _thread_main(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)

        @WNDPROC
        def _wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_APP_SYNC:
                self._apply_sync_on_ui_thread(int(hwnd))
                return 0
            if msg == WM_APP_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            if msg == WM_NCHITTEST:
                with self._lock:
                    cal = self._calibrating
                if not cal:
                    return HTCLIENT
                # 解析屏幕鼠标坐标 (signed 16-bit low/high word)
                sx = ctypes.c_short(lparam & 0xFFFF).value
                sy = ctypes.c_short((lparam >> 16) & 0xFFFF).value
                rc = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                    lx = sx - rc.left
                    ly = sy - rc.top
                    ww = rc.right - rc.left
                    hh = rc.bottom - rc.top
                    # 右下角 28x28 缩放抓手
                    if lx >= ww - 28 and ly >= hh - 28:
                        return HTBOTTOMRIGHT
                    edge = 8
                    on_l = lx <= edge
                    on_r = lx >= ww - edge
                    on_t = ly <= edge
                    on_b = ly >= hh - edge
                    if on_t and on_l:
                        return HTTOPLEFT
                    if on_t and on_r:
                        return HTTOPRIGHT
                    if on_b and on_l:
                        return HTBOTTOMLEFT
                    if on_b and on_r:
                        return HTBOTTOMRIGHT
                    if on_l:
                        return HTLEFT
                    if on_r:
                        return HTRIGHT
                    if on_t:
                        return HTTOP
                    if on_b:
                        return HTBOTTOM
                return HTCAPTION
            if msg in (WM_LBUTTONDBLCLK, WM_NCLBUTTONDBLCLK):
                with self._lock:
                    was_cal = self._calibrating
                    if was_cal:
                        self._calibrating = False
                if was_cal:
                    self._apply_sync_on_ui_thread(int(hwnd))
                    if self.on_calibration_done:
                        threading.Thread(target=self.on_calibration_done, daemon=True).start()
                return 0
            if msg == WM_SIZE:
                with self._lock:
                    cal = self._calibrating
                if cal:
                    rc = wintypes.RECT()
                    if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                        nw = max(200, int(rc.right - rc.left))
                        nh = max(100, int(rc.bottom - rc.top))
                        with self._lock:
                            self._rect = [int(rc.left), int(rc.top), nw, nh]
                        self._paint_layered(int(hwnd))
                return 0
            if msg == WM_EXITSIZEMOVE:
                rc = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                    new_rect = [
                        int(rc.left),
                        int(rc.top),
                        max(200, int(rc.right - rc.left)),
                        max(100, int(rc.bottom - rc.top)),
                    ]
                    with self._lock:
                        self._rect = new_rect
                    self._paint_layered(int(hwnd))
                    if self.on_rect_changed:
                        threading.Thread(target=self.on_rect_changed, args=(list(new_rect),), daemon=True).start()
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = _wndproc
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_DBLCLKS
        wc.lpfnWndProc = _wndproc
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))  # IDC_ARROW
        wc.lpszClassName = self.CLASS_NAME
        user32.RegisterClassExW(ctypes.byref(wc))

        ex_style = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        hwnd = int(
            user32.CreateWindowExW(
                ex_style,
                self.CLASS_NAME,
                self.WINDOW_TITLE,
                WS_POPUP,
                self._rect[0],
                self._rect[1],
                self._rect[2],
                self._rect[3],
                None,
                None,
                hinst,
                None,
            )
            or 0
        )
        self._hwnd = hwnd
        self._ready.set()
        if not hwnd:
            return

        msg = wintypes.MSG()
        while True:
            ret = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
            if ret <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _apply_sync_on_ui_thread(self, hwnd: int) -> None:
        with self._lock:
            visible = self._visible
            calibrating = self._calibrating
            x, y, w, h = self._rect

        if not visible:
            user32.ShowWindow(hwnd, SW_HIDE)
            return

        # 切换点击穿透 vs 交互校准样式
        cur_ex = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
        base_ex = (cur_ex | WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
        if calibrating:
            new_ex = base_ex & ~WS_EX_TRANSPARENT & ~WS_EX_NOACTIVATE
        else:
            new_ex = base_ex | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
        if new_ex != cur_ex:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)

        self._paint_layered(hwnd)
        swp_flags = SWP_SHOWWINDOW | (0 if calibrating else SWP_NOACTIVATE) | SWP_FRAMECHANGED
        user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, w, h, swp_flags)
        user32.ShowWindow(hwnd, SW_SHOW if calibrating else SW_SHOWNOACTIVATE)

    def _paint_layered(self, hwnd: int) -> bool:
        with self._lock:
            x, y, w, h = self._rect
            cols = self._cols
            rows = self._rows
            cells = dict(self._cells)
            active_key = self._active_key
            scan_on = self._scan_mode_active
            cal = self._calibrating
            is_demo = self._is_demo
            mode_label = self._mode_label
            display_mode = self._display_mode
            ws_filter_active = self._ws_filter_active

        img = render_grid_image(
            w,
            h,
            cols=cols,
            rows=rows,
            cells=cells,
            active_key=active_key,
            scan_mode_active=scan_on,
            calibrating=cal,
            is_demo=is_demo,
            mode_label=mode_label,
            display_mode=display_mode,
            ws_filter_active=ws_filter_active,
        )
        # C 级零循环预乘 Alpha（PIL RGBa -> BGRa，重绘耗时 < 1ms！）
        premul = img.convert("RGBa")
        bgra_bytes = premul.tobytes("raw", "BGRa")

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0

        sdc = user32.GetDC(None)
        if not sdc:
            return False
        mdc = gdi32.CreateCompatibleDC(sdc)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(mdc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        if not hbmp or not bits.value:
            if hbmp:
                gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mdc)
            user32.ReleaseDC(None, sdc)
            return False
        try:
            ctypes.memmove(bits.value, bgra_bytes, len(bgra_bytes))
            old_bmp = gdi32.SelectObject(mdc, hbmp)
            pt_dst = wintypes.POINT(x, y)
            sz = wintypes.SIZE(w, h)
            pt_src = wintypes.POINT(0, 0)
            bf = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            ok = bool(
                user32.UpdateLayeredWindow(
                    hwnd, sdc, ctypes.byref(pt_dst), ctypes.byref(sz),
                    mdc, ctypes.byref(pt_src), 0, ctypes.byref(bf), ULW_ALPHA,
                )
            )
            gdi32.SelectObject(mdc, old_bmp)
            return ok
        finally:
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mdc)
            user32.ReleaseDC(None, sdc)
