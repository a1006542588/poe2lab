"""流放实验室 PoE2 1.0 游戏内 DDS + .dds.header 高辨识度图标重绘引擎（100% 原创纯净 Pillow 实现，零外部压缩库）。

经实机 PoE2 1.0.0.4.3 客户端逐字节核验：
1. 全部 16 阶引路石 (`art/2ditems/maps/endgamemaps/endgamemap1..16.dds`) 与
   全部 8 大先驱碑牌 (`art/2ditems/currency/precursortablets/precursortablet*.dds`)
   均为原生未压缩 `DXGI_FORMAT_R8G8B8A8_UNORM (28)`（`108×108`，7 级 Mipmap，精确 62,244 字节）！
2. 每个 `.dds` 在 `Tiny.V*` 包中都有伴生流式缩略图 `<path>.dds.header`（精确 3,932 字节，内含 mip 2..6 `27×27 -> 1×1`）。
   同步重写 `.dds` 与 `.dds.header` 可保证普通背包、四倍大仓与刚加载瞬间 100% 统一显示新图标，零闪烁、零错位！
3. PoE2 1.0 UI 贴图采用 sRGB 预乘 Alpha（Premultiplied RGBA8），写入每一级 Mip 前严格执行预乘，彻底杜绝黑边或白光晕！
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 全部 16 阶引路石与 8 大先驱碑牌精确虚拟路径（小写，与 _.index.bin 一致）
WAYSTONE_DDS_PATHS: dict[int, str] = {
    t: f"art/2ditems/maps/endgamemaps/endgamemap{t}.dds"
    for t in range(1, 17)
}

TABLET_DDS_SPECS: dict[str, dict[str, Any]] = {
    "art/2ditems/currency/precursortablets/precursortabletbreach.dds": {
        "asset": "tablet_breach.png",
        "label": "裂隙",
        "accent": (196, 108, 255),
        "bg": (42, 14, 62),
    },
    "art/2ditems/currency/precursortablets/precursortabletritual.dds": {
        "asset": "tablet_ritual.png",
        "label": "仪式",
        "accent": (255, 86, 86),
        "bg": (64, 14, 18),
    },
    "art/2ditems/currency/precursortablets/precursortabletdelirium.dds": {
        "asset": "tablet_delirium.png",
        "label": "迷雾",
        "accent": (188, 236, 255),
        "bg": (20, 36, 48),
    },
    "art/2ditems/currency/precursortablets/precursortabletexpedition.dds": {
        "asset": "tablet_expedition.png",
        "label": "先祖",
        "accent": (255, 204, 78),
        "bg": (58, 38, 12),
    },
    "art/2ditems/currency/precursortablets/precursortabletgeneric.dds": {
        "asset": "tablet_irradiated.png",
        "label": "辐照",
        "accent": (64, 232, 240),
        "bg": (12, 44, 52),
    },
    "art/2ditems/currency/precursortablets/precursortabletboss.dds": {
        "asset": "tablet_overseer.png",
        "label": "霸主",
        "accent": (255, 162, 54),
        "bg": (60, 28, 10),
    },
    "art/2ditems/currency/precursortablets/precursortabletabyss.dds": {
        "asset": "tablet_abyss.png",
        "label": "深渊",
        "accent": (88, 246, 132),
        "bg": (12, 50, 24),
    },
    "art/2ditems/currency/precursortablets/precursortabletincursion.dds": {
        "asset": "tablet_temple.png",
        "label": "神庙",
        "accent": (255, 114, 186),
        "bg": (58, 14, 42),
    },
}

WAYSTONE_TIER_BY_DDS: dict[str, int] = {v: k for k, v in WAYSTONE_DDS_PATHS.items()}


def _icons_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    cand = base / "assets" / "icons"
    if cand.is_dir():
        return cand
    return Path(__file__).resolve().parent / "assets" / "icons"


def _load_font(size: int, cjk: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = (
        [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyh.ttc"]
        if cjk else
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\msyhbd.ttc"]
    )
    for fp in cands:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _unpremultiply_rgba_bytes(raw: bytes, w: int, h: int) -> Image.Image:
    """将 PoE2 预乘 Alpha 的 RGBA8 字节无损还原为直通 RGBA Pillow 图像。"""
    src = memoryview(raw)
    out = bytearray(w * h * 4)
    for i in range(0, w * h * 4, 4):
        a = src[i + 3]
        if a == 0:
            continue
        if a == 255:
            out[i] = src[i]
            out[i + 1] = src[i + 1]
            out[i + 2] = src[i + 2]
            out[i + 3] = 255
        else:
            out[i] = min(255, (src[i] * 255 + a // 2) // a)
            out[i + 1] = min(255, (src[i + 1] * 255 + a // 2) // a)
            out[i + 2] = min(255, (src[i + 2] * 255 + a // 2) // a)
            out[i + 3] = a
    return Image.frombytes("RGBA", (w, h), bytes(out))


def _premultiply_rgba_bytes(im: Image.Image) -> bytes:
    """将直通 RGBA Pillow 图像转换为 PoE2 原生预乘 Alpha 的 RGBA8 字节。"""
    rgba = im.convert("RGBA").tobytes("raw", "RGBA")
    src = memoryview(rgba)
    out = bytearray(len(rgba))
    for i in range(0, len(rgba), 4):
        a = src[i + 3]
        if a == 0:
            continue
        if a == 255:
            out[i] = src[i]
            out[i + 1] = src[i + 1]
            out[i + 2] = src[i + 2]
            out[i + 3] = 255
        else:
            out[i] = (src[i] * a + 127) // 255
            out[i + 1] = (src[i + 1] * a + 127) // 255
            out[i + 2] = (src[i + 2] * a + 127) // 255
            out[i + 3] = a
    return bytes(out)


def _parse_poe2_rgba8_dds(raw_dds: bytes) -> tuple[int, int, int] | None:
    """校验 PoE2 原生 DX10 R8G8B8A8_UNORM (28) DDS 头并返回 (width, height, mip_count)。"""
    if len(raw_dds) < 148 or raw_dds[:4] != b"DDS ":
        return None
    height, width = struct.unpack_from("<II", raw_dds, 12)
    mip_count = max(1, struct.unpack_from("<I", raw_dds, 28)[0])
    fourcc = raw_dds[84:88]
    if fourcc != b"DX10":
        return None
    dxgi_fmt = struct.unpack_from("<I", raw_dds, 128)[0]
    if dxgi_fmt != 28:  # DXGI_FORMAT_R8G8B8A8_UNORM
        return None
    # 验证总字节数与 mip 链一致
    expected = 148
    mw, mh = width, height
    for _ in range(mip_count):
        expected += mw * mh * 4
        mw = max(1, mw // 2)
        mh = max(1, mh // 2)
    if len(raw_dds) != expected:
        return None
    return width, height, mip_count


def _build_mip_chain_bytes(im: Image.Image, width: int, height: int, mip_count: int) -> list[bytes]:
    """生成完整预乘 RGBA8 Mipmap 链（mip 0 .. mip_count-1）。"""
    base = im.convert("RGBA")
    if base.size != (width, height):
        base = base.resize((width, height), Image.Resampling.LANCZOS)
    mips: list[bytes] = []
    mw, mh = width, height
    for lv in range(mip_count):
        cur = base if lv == 0 else base.resize((mw, mh), Image.Resampling.LANCZOS)
        mips.append(_premultiply_rgba_bytes(cur))
        mw = max(1, mw // 2)
        mh = max(1, mh // 2)
    return mips


def _compose_tablet_image(
    spec: dict[str, Any],
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
) -> Image.Image:
    w, h = size
    sx = w / 108.0
    sy = h / 108.0
    asset_p = _icons_dir() / spec["asset"]
    if icon_style == "banana_art" and asset_p.is_file():
        im = Image.open(asset_p).convert("RGBA")
        if im.size != (w, h):
            im = im.resize((w, h), Image.Resampling.LANCZOS)
    elif orig_im is not None:
        im = orig_im.convert("RGBA")
        if im.size != (w, h):
            im = im.resize((w, h), Image.Resampling.LANCZOS)
    else:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    accent = spec["accent"]
    bg_rgb = spec["bg"]
    label = spec["label"]

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 若保留原图模式，额外绘制一圈主题色发光外框提升四倍仓辨识度
    if icon_style != "banana_art":
        d.rounded_rectangle(
            (int(4 * sx), int(4 * sy), w - int(5 * sx), h - int(5 * sy)),
            radius=int(10 * sx),
            outline=(*accent, 235),
            width=max(2, int(3 * sx)),
        )

    # 底部高对比双字中文胶囊徽章（绝不遮挡左上角堆叠数字与中间主徽记）
    x0, y0, x1, y1 = int(15 * sx), int(74 * sy), int(93 * sx), int(104 * sy)
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=max(4, int(8 * sx)),
        fill=(*bg_rgb, 236),
        outline=(*accent, 255),
        width=max(1, int(2 * sx)),
    )
    f = _load_font(max(12, int(20 * sy)), cjk=True)
    bbox = d.textbbox((0, 0), label, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w - tw) // 2 - bbox[0]
    ty = y0 + ((y1 - y0) - th) // 2 - bbox[1] - 1
    d.text((tx + 1, ty + 1), label, font=f, fill=(0, 0, 0, 225))
    d.text((tx, ty), label, font=f, fill=(255, 252, 240, 255))
    return Image.alpha_composite(im, ov)


def _compose_waystone_image(
    tier: int,
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
) -> Image.Image:
    w, h = size
    sx = w / 108.0
    sy = h / 108.0

    if tier <= 5:
        base_asset, num_col, glow_col = "waystone_white.png", (245, 248, 255), (160, 185, 210)
    elif tier <= 10:
        base_asset, num_col, glow_col = "waystone_yellow.png", (255, 232, 128), (245, 178, 42)
    elif tier <= 14:
        base_asset, num_col, glow_col = "waystone_red.png", (255, 172, 118), (235, 76, 48)
    elif tier == 15:
        base_asset, num_col, glow_col = "waystone_red.png", (255, 238, 128), (255, 62, 62)
    else:
        base_asset, num_col, glow_col = "waystone_t16.png", (255, 130, 245), (255, 42, 148)

    asset_p = _icons_dir() / base_asset
    use_banana = icon_style == "banana_art" and asset_p.is_file()
    if use_banana:
        im = Image.open(asset_p).convert("RGBA")
        if im.size != (w, h):
            im = im.resize((w, h), Image.Resampling.LANCZOS)
    elif orig_im is not None:
        im = orig_im.convert("RGBA")
        if im.size != (w, h):
            im = im.resize((w, h), Image.Resampling.LANCZOS)
        # 在原版引路石中心叠加一层微透暗色圆底让清晰数字浮出来
        dim_disc = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dim_disc)
        dd.ellipse(
            (int(22 * sx), int(22 * sy), int(86 * sx), int(86 * sy)),
            fill=(12, 10, 14, 195),
            outline=(*glow_col, 235),
            width=max(2, int(2 * sx)),
        )
        im = Image.alpha_composite(im, dim_disc)
    else:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    txt = str(tier)
    f = _load_font(max(16, int((44 if tier < 10 else 38) * sy)), cjk=False)
    bbox = d.textbbox((0, 0), txt, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w - tw) // 2 - bbox[0]
    ty = (h - th) // 2 - bbox[1] - int(2 * sy)

    # 柔光底晕
    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    for dx in (-2, 0, 2):
        for dy in (-2, 0, 2):
            gd.text((tx + dx, ty + dy), txt, font=f, fill=(*glow_col, 165))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(1.0, 2.8 * sx)))
    im = Image.alpha_composite(im, glow_layer)

    # 高对比粗描边大数字
    d.text((tx, ty), txt, font=f, fill=(*num_col, 255), stroke_width=max(2, int(3 * sx)), stroke_fill=(10, 6, 8, 255))

    # T15 / T16 右上角尊享角标（在四倍大仓中也能 0.1 秒锁死 T15/T16！）
    if tier >= 15:
        badge_col = (255, 215, 64) if tier == 15 else (240, 88, 255)
        bx0, by0, bx1, by1 = int(66 * sx), int(6 * sy), int(102 * sx), int(26 * sy)
        d.rounded_rectangle(
            (bx0, by0, bx1, by1),
            radius=max(3, int(5 * sx)),
            fill=(22, 8, 14, 240),
            outline=(*badge_col, 255),
            width=max(1, int(2 * sx)),
        )
        bf = _load_font(max(10, int(13 * sy)), cjk=False)
        bt = f"T{tier}"
        bb = d.textbbox((0, 0), bt, font=bf)
        d.text(
            (bx0 + ((bx1 - bx0) - (bb[2] - bb[0])) // 2 - bb[0], by0 + ((by1 - by0) - (bb[3] - bb[1])) // 2 - bb[1] - 1),
            bt,
            font=bf,
            fill=(*badge_col, 255),
        )

    return Image.alpha_composite(im, ov)


def patch_icon_dds_and_header(
    vpath_dds: str,
    orig_dds: bytes,
    orig_hdr: bytes | None = None,
    *,
    icon_style: str = "banana_art",
) -> tuple[bytes, bytes | None, bool]:
    """重绘单个引路石或碑牌的 `.dds` 及伴生 `.dds.header`，保持精确原生字节长度与预乘 RGBA8 格式。"""
    low = vpath_dds.lower()
    info = _parse_poe2_rgba8_dds(orig_dds)
    if info is None:
        return orig_dds, orig_hdr, False
    w, h, mip_count = info

    orig_im = _unpremultiply_rgba_bytes(orig_dds[148 : 148 + w * h * 4], w, h)
    if low in WAYSTONE_TIER_BY_DDS:
        tier = WAYSTONE_TIER_BY_DDS[low]
        new_im = _compose_waystone_image(tier, orig_im, (w, h), icon_style=icon_style)
    elif low in TABLET_DDS_SPECS:
        new_im = _compose_tablet_image(TABLET_DDS_SPECS[low], orig_im, (w, h), icon_style=icon_style)
    else:
        return orig_dds, orig_hdr, False

    mips = _build_mip_chain_bytes(new_im, w, h, mip_count)
    new_dds = orig_dds[:148] + b"".join(mips)
    if len(new_dds) != len(orig_dds):
        return orig_dds, orig_hdr, False

    new_hdr: bytes | None = None
    if orig_hdr and len(orig_hdr) > 156 and orig_hdr[28:32] == b"DDS ":
        hdr_mip_count = max(1, struct.unpack_from("<I", orig_hdr, 56)[0])
        if hdr_mip_count <= mip_count:
            tail_bytes = b"".join(mips[mip_count - hdr_mip_count :])
            if 156 + len(tail_bytes) == len(orig_hdr):
                new_hdr = orig_hdr[:156] + tail_bytes
    return new_dds, new_hdr, True


def all_icon_target_paths() -> list[str]:
    """返回全部 16 阶引路石 + 8 大碑牌的 `.dds` 与 `.dds.header` 路径清单（共 48 个文件）。"""
    out: list[str] = []
    for p in list(WAYSTONE_DDS_PATHS.values()) + list(TABLET_DDS_SPECS.keys()):
        out.append(p)
        out.append(p + ".header")
    return out
