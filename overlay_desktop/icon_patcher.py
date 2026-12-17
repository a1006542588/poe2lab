"""流放实验室 PoE2 1.0 游戏内 DDS + .dds.header 高辨识度图标重绘引擎（v2.5.0 — 纯净 Pillow 预乘 RGBA8 实现）。

经实机 PoE2 1.0.0.4.3 客户端逐字节核验：
1. 全部 16 阶引路石 (`art/2ditems/maps/endgamemaps/endgamemap1..16.dds`)、
   全部 8 大先驱碑牌 (`art/2ditems/currency/precursortablets/precursortablet*.dds`) 与
   全部 3 类未切割宝石 (`art/2ditems/gems/uncutskillgem.dds` / `uncutsupportgem.dds` / `uncutskillgembuff.dds`)
   均为原生未压缩 `DXGI_FORMAT_R8G8B8A8_UNORM (28)`（`108×108`，7 级 Mipmap，精确 62,244 字节）！
2. 每个 `.dds` 在 `Tiny.V*` 包中均有伴生流式缩略图 `<path>.dds.header`（精确 3,932 字节，内含 mip 2..6 `27×27 -> 1×1`）。
   同步重写 `.dds` 与 `.dds.header` 可保证普通背包、四倍大仓与刚加载瞬间 100% 统一显示新图标，零闪烁、零残影！
3. v2.5.0 实机防遮挡排版升级：
   - PoE2 游戏引擎会在格子【右下角】绘制碑牌剩余次数（如 `13`/`17`）、引路石罗马阶位（`I`~`XVI`）及未切割宝石等级（`1`~`20`）。
   - 所有中文名称徽章与实时底价标签统一移至【顶部横幅】，彻底避开右下角原生数字，实现 100% 零遮挡、一眼读价与一键区分 3 类未切割宝石！
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 1) 全部 16 阶引路石精确虚拟路径
WAYSTONE_DDS_PATHS: dict[int, str] = {
    t: f"art/2ditems/maps/endgamemaps/endgamemap{t}.dds"
    for t in range(1, 17)
}
WAYSTONE_TIER_BY_DDS: dict[str, int] = {v: k for k, v in WAYSTONE_DDS_PATHS.items()}

# 2) 全部 8 大先驱碑牌精确虚拟路径（关联 Metadata ID 以读取当日实时底价）
TABLET_DDS_SPECS: dict[str, dict[str, Any]] = {
    "art/2ditems/currency/precursortablets/precursortabletbreach.dds": {
        "asset": "tablet_breach.png",
        "meta_id": "Metadata/Items/TowerAugment/BreachAugment",
        "label": "裂隙",
        "accent": (196, 108, 255),
        "bg": (38, 12, 58),
    },
    "art/2ditems/currency/precursortablets/precursortabletritual.dds": {
        "asset": "tablet_ritual.png",
        "meta_id": "Metadata/Items/TowerAugment/RitualAugment",
        "label": "仪式",
        "accent": (255, 86, 86),
        "bg": (62, 14, 18),
    },
    "art/2ditems/currency/precursortablets/precursortabletdelirium.dds": {
        "asset": "tablet_delirium.png",
        "meta_id": "Metadata/Items/TowerAugment/DeliriumAugment",
        "label": "迷雾",
        "accent": (164, 228, 255),
        "bg": (18, 34, 48),
    },
    "art/2ditems/currency/precursortablets/precursortabletexpedition.dds": {
        "asset": "tablet_expedition.png",
        "meta_id": "Metadata/Items/TowerAugment/ExpeditionAugment",
        "label": "先祖",
        "accent": (255, 204, 78),
        "bg": (56, 36, 10),
    },
    "art/2ditems/currency/precursortablets/precursortabletgeneric.dds": {
        "asset": "tablet_irradiated.png",
        "meta_id": "Metadata/Items/TowerAugment/GenericAugment",
        "label": "辐照",
        "accent": (64, 232, 240),
        "bg": (10, 42, 50),
    },
    "art/2ditems/currency/precursortablets/precursortabletboss.dds": {
        "asset": "tablet_overseer.png",
        "meta_id": "Metadata/Items/TowerAugment/MapBossAugment",
        "label": "霸主",
        "accent": (255, 162, 54),
        "bg": (58, 26, 10),
    },
    "art/2ditems/currency/precursortablets/precursortabletabyss.dds": {
        "asset": "tablet_abyss.png",
        "meta_id": "Metadata/Items/TowerAugment/AbyssAugment",
        "label": "深渊",
        "accent": (88, 246, 132),
        "bg": (12, 48, 22),
    },
    "art/2ditems/currency/precursortablets/precursortabletincursion.dds": {
        "asset": "tablet_temple.png",
        "meta_id": "Metadata/Items/TowerAugment/IncursionAugment",
        "label": "神庙",
        "accent": (255, 114, 186),
        "bg": (56, 14, 40),
    },
}

# 3) 全部 3 类未切割宝石精确虚拟路径（经 1.0.0.4.3 ItemVisualIdentity 核验）
UNCUT_GEM_DDS_SPECS: dict[str, dict[str, Any]] = {
    "art/2ditems/gems/uncutskillgem.dds": {
        "asset": "uncut_skill_gem.png",
        "label": "技能",
        "accent": (255, 82, 98),
        "bg": (64, 12, 20),
        "text_col": (255, 226, 228),
    },
    "art/2ditems/gems/uncutsupportgem.dds": {
        "asset": "uncut_support_gem.png",
        "label": "辅助",
        "accent": (46, 208, 255),
        "bg": (10, 38, 58),
        "text_col": (222, 248, 255),
    },
    "art/2ditems/gems/uncutskillgembuff.dds": {
        "asset": "uncut_spirit_gem.png",
        "label": "精魂",
        "accent": (255, 212, 64),
        "bg": (58, 40, 8),
        "text_col": (255, 246, 204),
    },
}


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


def _place_art_below_banner(src_im: Image.Image, size: tuple[int, int], top_y: int) -> Image.Image:
    """将主体图案完整缩放并放置于顶部横幅下方区域，避免图案头部被横幅裁切。"""
    w, h = size
    avail_h = max(16, h - top_y - 2)
    avail_w = max(16, w - 6)
    s = min(avail_w, avail_h)
    art = src_im.convert("RGBA").resize((s, s), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ox = (w - s) // 2
    oy = top_y + (avail_h - s) // 2
    canvas.alpha_composite(art, (ox, oy))
    return canvas


def _price_text_color(price_label: str) -> tuple[int, int, int]:
    s = (price_label or "").upper()
    if "D" in s:
        return (255, 134, 248)  # 耀粉紫（神圣级高价）
    if "C" in s:
        return (110, 236, 255)  # 亮青（混沌级中高价）
    if "<" in s:
        return (176, 198, 214)  # 柔和银蓝（低阶 <1E）
    return (255, 224, 92)       # 耀金（崇高底价）


def _compose_tablet_image(
    spec: dict[str, Any],
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
    price_label: str = "",
    show_price: bool = True,
) -> Image.Image:
    """重绘先驱碑牌：顶部横幅显示「机制简称 + 实时底价」，右下角 100% 留空防遮挡游戏次数数字！"""
    w, h = size
    sx = w / 108.0
    sy = h / 108.0
    asset_p = _icons_dir() / spec["asset"]
    if icon_style == "banana_art" and asset_p.is_file():
        raw_art = Image.open(asset_p).convert("RGBA")
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
    else:
        raw_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    accent = spec["accent"]
    bg_rgb = spec["bg"]
    label = spec["label"]
    p_txt = (price_label or "").strip()[:5] if show_price else ""

    # 将石板图案置于顶部横幅下方，中心徽记完整展示，右下角留给游戏白字使用次数
    im = _place_art_below_banner(raw_art, (w, h), top_y=int(25 * sy))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if icon_style != "banana_art":
        d.rounded_rectangle(
            (int(3 * sx), int(3 * sy), w - int(4 * sx), h - int(4 * sy)),
            radius=int(9 * sx),
            outline=(*accent, 220),
            width=max(2, int(2.5 * sx)),
        )

    # 顶部高对比胶囊横幅（y=2..30，100% 远离右下角 `13`/`17` 剩余次数！）
    x0, y0, x1, y1 = int(3 * sx), int(2 * sy), int(105 * sx), int(30 * sy)
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=max(4, int(7 * sx)),
        fill=(*bg_rgb, 242),
        outline=(*accent, 255),
        width=max(1, int(2 * sx)),
    )

    if p_txt:
        # 左半：中文机制名（白字），右半：实时底价（耀金/青/粉）
        f_zh = _load_font(max(11, int(18 * sy)), cjk=True)
        f_pr = _load_font(max(11, int((18 if len(p_txt) <= 3 else 15) * sy)), cjk=False)
        bb_zh = d.textbbox((0, 0), label, font=f_zh)
        w_zh, h_zh = bb_zh[2] - bb_zh[0], bb_zh[3] - bb_zh[1]
        bb_pr = d.textbbox((0, 0), p_txt, font=f_pr)
        w_pr, h_pr = bb_pr[2] - bb_pr[0], bb_pr[3] - bb_pr[1]

        gap = max(4, int(6 * sx))
        total_w = w_zh + gap + w_pr
        start_x = x0 + ((x1 - x0) - total_w) // 2

        tx_zh = start_x - bb_zh[0]
        ty_zh = y0 + ((y1 - y0) - h_zh) // 2 - bb_zh[1] - 1
        d.text((tx_zh + 1, ty_zh + 1), label, font=f_zh, fill=(0, 0, 0, 235))
        d.text((tx_zh, ty_zh), label, font=f_zh, fill=(255, 252, 242, 255))

        # 细竖分割线
        div_x = start_x + w_zh + gap // 2
        d.line((div_x, y0 + int(6 * sy), div_x, y1 - int(6 * sy)), fill=(*accent, 150), width=1)

        tx_pr = start_x + w_zh + gap - bb_pr[0]
        ty_pr = y0 + ((y1 - y0) - h_pr) // 2 - bb_pr[1] - 1
        p_col = _price_text_color(p_txt)
        d.text((tx_pr + 1, ty_pr + 1), p_txt, font=f_pr, fill=(0, 0, 0, 235))
        d.text((tx_pr, ty_pr), p_txt, font=f_pr, fill=(*p_col, 255))
    else:
        f_zh = _load_font(max(12, int(20 * sy)), cjk=True)
        bb = d.textbbox((0, 0), label, font=f_zh)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (w - tw) // 2 - bb[0]
        ty = y0 + ((y1 - y0) - th) // 2 - bb[1] - 1
        d.text((tx + 1, ty + 1), label, font=f_zh, fill=(0, 0, 0, 230))
        d.text((tx, ty), label, font=f_zh, fill=(255, 252, 242, 255))

    return Image.alpha_composite(im, ov)


def _compose_waystone_image(
    tier: int,
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
    price_label: str = "",
    show_price: bool = True,
) -> Image.Image:
    """重绘 16 阶引路石：顶部可选标实时底价，中央大号发光阶位，右下角 100% 避开罗马数字！"""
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

    p_txt = (price_label or "").strip()[:5] if show_price else ""
    asset_p = _icons_dir() / base_asset
    use_banana = icon_style == "banana_art" and asset_p.is_file()
    if use_banana:
        raw_art = Image.open(asset_p).convert("RGBA")
        im = _place_art_below_banner(raw_art, (w, h), top_y=int(20 * sy)) if p_txt else raw_art.resize((w, h), Image.Resampling.LANCZOS)
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
        im = _place_art_below_banner(raw_art, (w, h), top_y=int(20 * sy)) if p_txt else raw_art.resize((w, h), Image.Resampling.LANCZOS)
        dim_disc = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dim_disc)
        dy = int(8 * sy) if p_txt else 0
        dd.ellipse(
            (int(22 * sx), int(22 * sy) + dy, int(86 * sx), min(h - 2, int(86 * sy) + dy)),
            fill=(12, 10, 14, 195),
            outline=(*glow_col, 235),
            width=max(2, int(2 * sx)),
        )
        im = Image.alpha_composite(im, dim_disc)
    else:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 中央发光阶位大数字（开启顶部标价时微调下移，视觉完美居中于圆盘内）
    txt = str(tier)
    font_sz = (40 if tier < 10 else 34) if p_txt else (44 if tier < 10 else 38)
    f = _load_font(max(15, int(font_sz * sy)), cjk=False)
    bbox = d.textbbox((0, 0), txt, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w - tw) // 2 - bbox[0]
    ty = (h - th) // 2 - bbox[1] + (int(8 * sy) if p_txt else -int(2 * sy))

    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    for dx in (-2, 0, 2):
        for dy in (-2, 0, 2):
            gd.text((tx + dx, ty + dy), txt, font=f, fill=(*glow_col, 165))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(1.0, 2.6 * sx)))
    im = Image.alpha_composite(im, glow_layer)

    d.text((tx, ty), txt, font=f, fill=(*num_col, 255), stroke_width=max(2, int(3 * sx)), stroke_fill=(10, 6, 8, 255))

    if p_txt:
        # 顶部居中实时底价胶囊（高阶 T14~T16 耀金/耀粉高亮，低阶柔和银蓝）
        p_col = _price_text_color(p_txt)
        border_col = (255, 96, 240) if tier >= 16 else ((255, 212, 72) if tier >= 14 else (130, 165, 192))
        fill_col = (34, 10, 32, 244) if tier >= 16 else ((36, 18, 10, 242) if tier >= 14 else (16, 22, 30, 232))
        bx0, by0, bx1, by1 = int(14 * sx), int(2 * sy), int(94 * sx), int(26 * sy)
        d.rounded_rectangle(
            (bx0, by0, bx1, by1),
            radius=max(4, int(7 * sx)),
            fill=fill_col,
            outline=(*border_col, 255),
            width=max(1, int(2 * sx)),
        )
        pf = _load_font(max(11, int((18 if len(p_txt) <= 3 else 15) * sy)), cjk=False)
        bb = d.textbbox((0, 0), p_txt, font=pf)
        ptx = bx0 + ((bx1 - bx0) - (bb[2] - bb[0])) // 2 - bb[0]
        pty = by0 + ((by1 - by0) - (bb[3] - bb[1])) // 2 - bb[1] - 1
        d.text((ptx + 1, pty + 1), p_txt, font=pf, fill=(0, 0, 0, 235))
        d.text((ptx, pty), p_txt, font=pf, fill=(*p_col, 255))
    elif tier >= 15:
        # 未开启标价时保留经典右上角 T15/T16 尊享角标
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


def _compose_uncut_gem_image(
    spec: dict[str, Any],
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
) -> Image.Image:
    """重绘 3 类未切割宝石（技能红菱晶 / 辅助蓝圆环 / 精魂金羽晶）+ 顶部中文大徽章，彻底解决傻傻分不清！"""
    w, h = size
    sx = w / 108.0
    sy = h / 108.0
    asset_p = _icons_dir() / spec["asset"]
    if icon_style == "banana_art" and asset_p.is_file():
        raw_art = Image.open(asset_p).convert("RGBA")
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
    else:
        raw_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    accent = spec["accent"]
    bg_rgb = spec["bg"]
    text_col = spec.get("text_col") or (255, 252, 242)
    label = spec["label"]

    im = _place_art_below_banner(raw_art, (w, h), top_y=int(24 * sy))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if icon_style != "banana_art":
        d.rounded_rectangle(
            (int(3 * sx), int(3 * sy), w - int(4 * sx), h - int(4 * sy)),
            radius=int(10 * sx),
            outline=(*accent, 235),
            width=max(2, int(3 * sx)),
        )

    # 顶部高辨识度中文分类胶囊（远离右下角游戏原生宝石等级 `19`/`20`！）
    x0, y0, x1, y1 = int(16 * sx), int(2 * sy), int(92 * sx), int(29 * sy)
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=max(4, int(8 * sx)),
        fill=(*bg_rgb, 242),
        outline=(*accent, 255),
        width=max(1, int(2 * sx)),
    )
    f = _load_font(max(12, int(20 * sy)), cjk=True)
    bb = d.textbbox((0, 0), label, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (w - tw) // 2 - bb[0]
    ty = y0 + ((y1 - y0) - th) // 2 - bb[1] - 1
    d.text((tx + 1, ty + 1), label, font=f, fill=(0, 0, 0, 235))
    d.text((tx, ty), label, font=f, fill=(*text_col, 255))
    return Image.alpha_composite(im, ov)


def patch_icon_dds_and_header(
    vpath_dds: str,
    orig_dds: bytes,
    orig_hdr: bytes | None = None,
    *,
    icon_style: str = "banana_art",
    price_label: str = "",
    show_price: bool = True,
) -> tuple[bytes, bytes | None, bool]:
    """重绘单个引路石 / 碑牌 / 未切割宝石的 `.dds` 及伴生 `.dds.header`，保持精确字节长度与预乘 RGBA8 格式。"""
    low = vpath_dds.lower()
    info = _parse_poe2_rgba8_dds(orig_dds)
    if info is None:
        return orig_dds, orig_hdr, False
    w, h, mip_count = info

    orig_im = _unpremultiply_rgba_bytes(orig_dds[148 : 148 + w * h * 4], w, h)
    if low in WAYSTONE_TIER_BY_DDS:
        tier = WAYSTONE_TIER_BY_DDS[low]
        new_im = _compose_waystone_image(
            tier, orig_im, (w, h), icon_style=icon_style, price_label=price_label, show_price=show_price
        )
    elif low in TABLET_DDS_SPECS:
        new_im = _compose_tablet_image(
            TABLET_DDS_SPECS[low], orig_im, (w, h), icon_style=icon_style, price_label=price_label, show_price=show_price
        )
    elif low in UNCUT_GEM_DDS_SPECS:
        new_im = _compose_uncut_gem_image(
            UNCUT_GEM_DDS_SPECS[low], orig_im, (w, h), icon_style=icon_style
        )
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


def all_icon_target_paths(*, include_maps_tablets: bool = True, include_uncut_gems: bool = True) -> list[str]:
    """返回选中的图标 `.dds` 与伴生 `.dds.header` 路径清单（最多 16 引路石 + 8 碑牌 + 3 未切割宝石 = 54 文件）。"""
    base_list: list[str] = []
    if include_maps_tablets:
        base_list.extend(WAYSTONE_DDS_PATHS.values())
        base_list.extend(TABLET_DDS_SPECS.keys())
    if include_uncut_gems:
        base_list.extend(UNCUT_GEM_DDS_SPECS.keys())
    out: list[str] = []
    for p in base_list:
        out.append(p)
        out.append(p + ".header")
    return out
