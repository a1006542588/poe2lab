"""流放实验室 PoE2 1.0 游戏内 DDS + .dds.header 高辨识度图标与书签重绘引擎（v2.6.0 — 零遮挡像素级校准版）。

经实机 PoE2 1.0.0.4.3 客户端与 44×44 实机仓库截图逐像素反演核验：
1. 全部 16 阶引路石 (`art/2ditems/maps/endgamemaps/endgamemap1..16.dds`)、
   全部 8 大先驱碑牌 (`art/2ditems/currency/precursortablets/precursortablet*.dds`) 与
   全部 3 类未切割宝石 (`art/2ditems/gems/uncutskillgem.dds` / `uncutsupportgem.dds` / `uncutskillgembuff.dds`)
   均为原生未压缩 `DXGI_FORMAT_R8G8B8A8_UNORM (28)`（`108×108`，7 级 Mipmap，精确 62,244 字节）！
2. 每个 `.dds` 在 `Tiny.V*` 包中均有伴生流式缩略图 `<path>.dds.header`（精确 3,932 字节，内含 mip 2..6 `27×27 -> 1×1`）。
   同步重写 `.dds` 与 `.dds.header` 可保证普通背包、四倍大仓与刚加载瞬间 100% 统一显示新图标，零闪烁、零残影！
3. v2.6.0 实机防遮挡双区排版升级：
   - 8 大先驱碑牌：顶部独立类型大字横幅（微软雅黑粗体 25px，较 v2.5.0 放大 +39%）+ 中央 78×78 徽记 +
     左下角独立实时底价胶囊（Bahnschrift Bold 可变字宽 27px，严格 `x1 <= 56`），彻底避让右下角 `13`/`17`/`20` 剩余次数！
   - 16 阶引路石：中上 90×90 发光阶位圆盘（`1`–`16`）+ 左下角实时底价胶囊，按罗马数字实际宽度分档限宽
     （`WAYSTONE_SAFE_MAX_X1`：`T14/T16 <= 41`, `T8/T13 <= 43`, `T15 <= 50`, `T7/T12 <= 53`, 其余 `<= 62`），
     即使 `T16 22E | XVI` / `T16 1.2D | XVI` 亦 100% 零重叠！
   - 3 类未切割宝石：顶部中文分类胶囊升级至 25px 粗体（`技能` / `辅助` / `精魂`）+ 76×76 精绘原图，避让右下角等级。
   - 宝石雕刻罗马书签原生替换（NEW）：提供 `GEM_BOOKMARK_DDS_PATHS`、`all_gem_bookmark_paths()` 与
     `render_gem_bookmark_rgba()`，无缝抹除原羊皮纸书签中央罗马数字并印制高辨识度阿拉伯数字 `1`–`20`。
"""
from __future__ import annotations

import struct
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 1) 全部 16 阶引路石精确虚拟路径
WAYSTONE_DDS_PATHS: dict[int, str] = {
    t: f"art/2ditems/maps/endgamemaps/endgamemap{t}.dds"
    for t in range(1, 17)
}
WAYSTONE_TIER_BY_DDS: dict[str, int] = {v: k for k, v in WAYSTONE_DDS_PATHS.items()}

# 按 Fontin 罗马数字宽度实测校准的 108×108 左下底价胶囊右边界上限（确保与右下角罗马阶位及其 2px 阴影零重叠）
WAYSTONE_SAFE_MAX_X1: dict[int, int] = {
    1: 62,   # I    x0~90
    2: 62,   # II   x0~81
    3: 62,   # III  x0~71
    4: 62,   # IV   x0~66
    5: 62,   # V    x0~76
    6: 62,   # VI   x0~66
    7: 53,   # VII  x0~56 (shadow 54)
    8: 43,   # VIII x0~46 (shadow 44)
    9: 62,   # IX   x0~66
    10: 62,  # X    x0~76
    11: 62,  # XI   x0~66
    12: 53,  # XII  x0~56 (shadow 54)
    13: 43,  # XIII x0~46 (shadow 44)
    14: 41,  # XIV  x0~44 (shadow 42)
    15: 50,  # XV   x0~53 (shadow 51)
    16: 41,  # XVI  x0~44 (shadow 42)
}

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

# 4) 全部 20 级宝石雕刻罗马书签精确虚拟路径（1080p/2K 标准 + 4K 共 40 个 .dds）
GEM_BOOKMARK_DDS_PATHS: dict[str, int] = {
    **{
        f"art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/bookmarktier{t}.dds": t
        for t in range(1, 21)
    },
    **{
        f"art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/4k/bookmarktier{t}.dds": t
        for t in range(1, 21)
    },
}

# 5) PoE2 1.0 航海炸坟（先祖秘藏符文石碑 & 符文配方书）全 33 枚符文精确规格（10 稀有大符文 + 23 普通符文）
# 逐条核验自 Content.ggpk `expedition2runes.datc64` + `keywordpopups.datc64` (rows 1032–1064)
EXPEDITION_RUNE_LIST: tuple[dict[str, Any], ...] = (
    # --- 10 枚稀有大符文 (Rare Runes) ---
    {"key": "death",         "is_rare": True,  "zh": "合怪", "tw": "合怪", "en": "Mrg", "color": (255, 86, 102),  "desc": "击杀怪物汇聚成更强怪物"},
    {"key": "power",         "is_rare": True,  "zh": "强化", "tw": "強化", "en": "Pwr", "color": (255, 110, 74),  "desc": "强化遗物上所有其他符文"},
    {"key": "bond",          "is_rare": True,  "zh": "词缀", "tw": "詞綴", "en": "Bnd", "color": (248, 124, 212), "desc": "稀有怪群+多词缀+转移词缀"},
    {"key": "time",          "is_rare": True,  "zh": "升稀", "tw": "升稀", "en": "Tim", "color": (253, 224, 71),  "desc": "怪物以更高稀有度重生"},
    {"key": "soul",          "is_rare": True,  "zh": "聚魂", "tw": "聚魂", "en": "Sol", "color": (255, 102, 138), "desc": "聚魂（吞噬灵魂强化）"},
    {"key": "life",          "is_rare": True,  "zh": "共血", "tw": "共血", "en": "Lif", "color": (216, 140, 255), "desc": "怪物共享生命"},
    {"key": "oath",          "is_rare": True,  "zh": "召友", "tw": "召友", "en": "Oth", "color": (252, 200, 76),  "desc": "怪物召唤友方增援"},
    {"key": "ward",          "is_rare": True,  "zh": "结界", "tw": "結界", "en": "Wrd", "color": (110, 186, 255), "desc": "怪物拥有符文保护结界"},
    {"key": "sky",           "is_rare": True,  "zh": "风柱", "tw": "風柱", "en": "Sky", "color": (252, 184, 62),  "desc": "遗物引导元素龙卷风"},
    {"key": "earth",         "is_rare": True,  "zh": "尖塔", "tw": "尖塔", "en": "Eth", "color": (250, 178, 66),  "desc": "遗物引导大地尖塔"},
    # --- 23 枚普通符文 (Normal Runes) ---
    {"key": "opulent",       "is_rare": False, "zh": "掉宝", "tw": "掉寶", "en": "Opl", "color": (255, 226, 72),  "desc": "增加怪物稀有度（核心掉宝）"},
    {"key": "wisdom",        "is_rare": False, "zh": "经验", "tw": "經驗", "en": "Exp", "color": (94, 240, 152),  "desc": "增加经验值"},
    {"key": "rebirth",       "is_rare": False, "zh": "重生", "tw": "重生", "en": "Rbt", "color": (94, 240, 152),  "desc": "死亡几率重生（双倍怪）"},
    {"key": "protective",    "is_rare": False, "zh": "护盾", "tw": "護盾", "en": "Shd", "color": (116, 194, 255), "desc": "间歇获得维里西姆防护罩"},
    {"key": "stone",         "is_rare": False, "zh": "护甲", "tw": "護甲", "en": "Arm", "color": (152, 206, 255), "desc": "护甲+晕眩门槛+大地牢狱"},
    {"key": "arcane",        "is_rare": False, "zh": "能盾", "tw": "能盾", "en": "ES",  "color": (114, 240, 252), "desc": "额外能盾+破盾晕眩新星"},
    {"key": "adaptive",      "is_rare": False, "zh": "适应", "tw": "適應", "en": "Adp", "color": (158, 214, 255), "desc": "获得伤害适应减伤"},
    {"key": "bloodletting",  "is_rare": False, "zh": "腐血", "tw": "腐血", "en": "Bld", "color": (255, 96, 106),  "desc": "吸血+禁偷取+腐化之血"},
    {"key": "cyclonic",      "is_rare": False, "zh": "破防", "tw": "破防", "en": "Cyc", "color": (254, 204, 72),  "desc": "击中曝晒+破甲+凋零"},
    {"key": "toxic",         "is_rare": False, "zh": "剧毒", "tw": "劇毒", "en": "Tox", "color": (128, 248, 156), "desc": "全伤中毒+死亡毒爆"},
    {"key": "enrage",        "is_rare": False, "zh": "激怒", "tw": "激怒", "en": "Rag", "color": (255, 136, 72),  "desc": "周期性激怒"},
    {"key": "fire",          "is_rare": False, "zh": "火伤", "tw": "火傷", "en": "Fir", "color": (255, 148, 76),  "desc": "额外火焰伤害"},
    {"key": "cold",          "is_rare": False, "zh": "冰伤", "tw": "冰傷", "en": "Cld", "color": (102, 208, 255), "desc": "额外冰霜伤害"},
    {"key": "lightning",     "is_rare": False, "zh": "电伤", "tw": "電傷", "en": "Ltg", "color": (255, 232, 86),  "desc": "额外闪电伤害"},
    {"key": "tempest",       "is_rare": False, "zh": "风暴", "tw": "風暴", "en": "Tmp", "color": (104, 216, 255), "desc": "免感电冰缓+全伤感电冰缓"},
    {"key": "electrocuting", "is_rare": False, "zh": "触电", "tw": "觸電", "en": "Elc", "color": (255, 218, 76),  "desc": "闪电触电+感电地面"},
    {"key": "gasp",          "is_rare": False, "zh": "燃地", "tw": "燃地", "en": "Vol", "color": (255, 134, 72),  "desc": "额外火伤+点燃+燃烧地面"},
    {"key": "prismatic",     "is_rare": False, "zh": "三相", "tw": "三相", "en": "Prs", "color": (222, 166, 255), "desc": "全伤三异常+全元素抗性"},
    {"key": "celestial",     "is_rare": False, "zh": "死爆", "tw": "死爆", "en": "Nov", "color": (255, 92, 104),  "desc": "死亡几率火/冰/电爆炸"},
    {"key": "momentum",      "is_rare": False, "zh": "加速", "tw": "加速", "en": "Hst", "color": (254, 206, 82),  "desc": "加速+无法减速至基础以下"},
    {"key": "vision",        "is_rare": False, "zh": "反诅", "tw": "反詛", "en": "Ref", "color": (255, 122, 160), "desc": "反射诅咒+反射感电冰缓"},
    {"key": "tidal",         "is_rare": False, "zh": "浪潮", "tw": "浪潮", "en": "Tid", "color": (98, 206, 255),  "desc": "遗物引导浪潮"},
    {"key": "moon",          "is_rare": False, "zh": "月光", "tw": "月光", "en": "Mon", "color": (188, 230, 255), "desc": "遗物引导映月光束"},
)

EXPEDITION_RUNE_SPECS: dict[str, dict[str, Any]] = {
    item["key"]: {**item, "atlas_idx": idx}
    for idx, item in enumerate(EXPEDITION_RUNE_LIST)
}


def _build_expedition_rune_dds_paths() -> dict[str, str]:
    out: dict[str, str] = {}
    for item in EXPEDITION_RUNE_LIST:
        rk = item["key"]
        mid = "rarerune" if item["is_rare"] else "rune"
        for base_dir, pref in (
            ("art/textures/interface/2d/2dart/uiimages/ingame/expedition/remnant", "remnant"),
            ("art/textures/interface/2d/2dart/uiimages/ingame/expedition/remnant/4k", "remnant"),
            ("art/textures/interface/2d/2dart/uiimages/ingame/expedition/tome", "tome"),
            ("art/textures/interface/2d/2dart/uiimages/ingame/expedition/tome/4k", "tome"),
        ):
            out[f"{base_dir}/{pref}{mid}{rk}.dds"] = rk
    return out


EXPEDITION_RUNE_DDS_PATHS: dict[str, str] = _build_expedition_rune_dds_paths()


def all_expedition_rune_paths(include_tome: bool = True) -> list[str]:
    """返回全部 33 枚航海符文 .dds 及其伴生 .dds.header 路径（含标清 + 4K，共 132+ 项）。"""
    out: list[str] = []
    for vp in EXPEDITION_RUNE_DDS_PATHS:
        if (not include_tome) and "/tome/" in vp:
            continue
        out.append(vp)
        out.append(vp + ".header")
    return out

_BAHNSCHRIFT_PATH = r"C:\Windows\Fonts\bahnschrift.ttf"
_ROMAN_NUMERALS: dict[int, str] = {
    1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII",
    9: "IX", 10: "X", 11: "XI", 12: "XII", 13: "XIII", 14: "XIV", 15: "XV", 16: "XVI",
}
_FONTIN_NORM_W: dict[str, float] = {
    "I": 7.0, "II": 16.5, "III": 26.0, "IV": 31.0, "V": 21.5, "VI": 31.0,
    "VII": 41.0, "VIII": 51.0, "IX": 31.0, "X": 21.5, "XI": 31.0, "XII": 41.0,
    "XIII": 51.0, "XIV": 53.0, "XV": 44.0, "XVI": 53.0, "XX": 44.0,
    "13": 36.8, "17": 39.2, "10": 36.8, "12": 36.8, "14": 36.8, "15": 36.8,
    "18": 38.0, "20": 41.5, "5": 19.0,
}


def _icon_asset_dirs() -> list[Path]:
    """返回图标资产候选目录列表（按热更新优先、源码次之、冻结底座 _MEIPASS 兜底去重排列）。"""
    here = Path(__file__).resolve().parent
    meipass = Path(getattr(sys, "_MEIPASS", here))
    exe_internal = Path(sys.executable).resolve().parent / "_internal" / "assets" / "icons"
    raw = (
        here.parent / "assets" / "icons",
        here / "assets" / "icons",
        meipass / "assets" / "icons",
        exe_internal,
    )
    out: list[Path] = []
    seen: set[str] = set()
    for d in raw:
        k = str(d).lower()
        if k not in seen and d.is_dir():
            seen.add(k)
            out.append(d)
    return out


def _locate_icon_asset(filename: str) -> Path | None:
    """按文件逐层定位图标 PNG（彻底解决热更新目录仅含新增合图时屏蔽底座 15 张 Banana 图标的 Bug）。"""
    fn = str(filename or "").strip()
    if not fn:
        return None
    for d in _icon_asset_dirs():
        p = d / fn
        if p.is_file():
            return p
    return None


def _icons_dir() -> Path:
    dirs = _icon_asset_dirs()
    for d in dirs:
        if (d / "waystone_red.png").is_file() or (d / "tablet_breach.png").is_file():
            return d
    if dirs:
        return dirs[0]
    return Path(__file__).resolve().parent / "assets" / "icons"


@lru_cache(maxsize=2)
def _load_expedition_banana_atlas() -> Image.Image | None:
    """加载 Nano Banana 33 航海符文透明精绘合图（9x4 网格，每格 96x96 或 128x128）。"""
    cand = _locate_icon_asset("expedition_runes_banana.png")
    if cand and cand.is_file():
        try:
            return Image.open(cand).convert("RGBA")
        except Exception:
            return None
    return None


@lru_cache(maxsize=64)
def _get_expedition_banana_tile(rkey: str) -> Image.Image | None:
    spec = EXPEDITION_RUNE_SPECS.get(rkey)
    atlas = _load_expedition_banana_atlas()
    if not spec or atlas is None:
        return None
    idx = int(spec["atlas_idx"])
    cols = 9
    tile = atlas.width // cols
    if tile < 32:
        return None
    c = idx % cols
    r = idx // cols
    return atlas.crop((c * tile, r * tile, (c + 1) * tile, (r + 1) * tile))


def render_expedition_rune_rgba(
    rkey: str,
    width: int,
    height: int,
    *,
    orig_rgba: bytes | None = None,
    style: str = "banana_art",
    lang: str = "zh_cn",
) -> bytes:
    """渲染单枚航海炸坟符文图标（支持 Banana 精致重绘或原版卢恩叠加 + 底部高对比 2 字分色中文直显）。"""
    w = max(32, int(width))
    h = max(32, int(height))
    spec = EXPEDITION_RUNE_SPECS.get(rkey)
    if not spec:
        return orig_rgba if (orig_rgba and len(orig_rgba) == w * h * 4) else bytes(w * h * 4)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    use_banana = (str(style or "banana_art").strip().lower() != "classic_overlay")
    tile = _get_expedition_banana_tile(rkey) if use_banana else None

    if tile is not None:
        # Banana 精绘徽记稍向上微移，为底部 2 字大标签留出清晰呼吸空间
        art_w = max(24, int(round(w * 0.84)))
        art_h = max(24, int(round(h * 0.84)))
        art = tile.resize((art_w, art_h), Image.Resampling.LANCZOS)
        ax = (w - art_w) // 2
        ay = max(0, int(round(h * 0.01)))
        out.alpha_composite(art, (ax, ay))
    elif orig_rgba and len(orig_rgba) == w * h * 4:
        orig_im = Image.frombytes("RGBA", (w, h), orig_rgba)
        # 原版卢恩保留发光主体并略微上移，避免与底字黏连
        art_w = max(24, int(round(w * 0.88)))
        art_h = max(24, int(round(h * 0.88)))
        art = orig_im.resize((art_w, art_h), Image.Resampling.LANCZOS)
        out.alpha_composite(art, ((w - art_w) // 2, 0))

    # 底部柔和圆形/胶囊托底（严格约束在圆框与文字区域内，绝不溢出四角方边！）
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    scrim_h = max(16, int(round(h * 0.38)))
    y_start = h - scrim_h
    sd.rounded_rectangle(
        [2, y_start + 2, w - 3, h - 2],
        radius=max(6, int(round(min(w, h) * 0.14))),
        fill=(6, 5, 10, 178),
    )
    scrim = scrim.filter(ImageFilter.GaussianBlur(radius=max(1.2, min(w, h) * 0.025)))
    out.alpha_composite(scrim)

    # 2 字分色粗体中文直显标签
    lg = str(lang or "zh_cn").lower()
    label = spec["tw"] if lg == "zh_tw" else (spec["en"] if lg == "en" else spec["zh"])
    col_rgb = spec["color"]

    font_sz = max(16, int(round(min(w, h) * 0.39)))
    stroke_w = max(2, int(round(min(w, h) * 0.036)))
    draw = ImageDraw.Draw(out)
    font = _get_cached_font("cjk", font_sz, None)
    while font_sz > 12:
        bb = draw.textbbox((0, 0), label, font=font, stroke_width=stroke_w)
        if (bb[2] - bb[0]) <= w - 2:
            break
        font_sz -= 1
        font = _get_cached_font("cjk", font_sz, None)
    bb = draw.textbbox((0, 0), label, font=font, stroke_width=stroke_w)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (w - tw) // 2 - bb[0]
    ty = h - th - max(1, int(round(h * 0.025))) - bb[1]

    draw.text(
        (tx, ty + 1),
        label,
        font=font,
        fill=(0, 0, 0, 232),
        stroke_width=stroke_w + 1,
        stroke_fill=(0, 0, 0, 238),
    )
    draw.text(
        (tx, ty),
        label,
        font=font,
        fill=(*col_rgb, 255),
        stroke_width=stroke_w,
        stroke_fill=(8, 6, 12, 255),
    )
    return out.tobytes("raw", "RGBA")


@lru_cache(maxsize=1)
def _bahnschrift_variation_supported() -> bool:
    if not Path(_BAHNSCHRIFT_PATH).is_file():
        return False
    try:
        f = ImageFont.truetype(_BAHNSCHRIFT_PATH, 24)
        f.set_variation_by_axes([700, 95])
        return True
    except Exception:
        return False


@lru_cache(maxsize=256)
def _get_cached_font(
    font_key: str,
    size: int,
    width_axis: int | None = None,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """带缓存的字体加载器：为每个 `(font_key, size, width_axis)` 独立缓存实例，避免可变字体轴互相覆盖。"""
    sz = max(8, int(size))
    if font_key == "bahn_bold":
        if _bahnschrift_variation_supported():
            try:
                f = ImageFont.truetype(_BAHNSCHRIFT_PATH, sz)
                f.set_variation_by_axes([700, int(width_axis if width_axis is not None else 95)])
                return f
            except Exception:
                pass
        font_key = "latin_bold"

    if font_key == "cjk":
        cands = (
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\msyh.ttc",
        )
    elif font_key == "bookmark":
        if _bahnschrift_variation_supported():
            try:
                f = ImageFont.truetype(_BAHNSCHRIFT_PATH, sz)
                f.set_variation_by_axes([700, int(width_axis if width_axis is not None else 92)])
                return f
            except Exception:
                pass
        cands = (
            r"C:\Windows\Fonts\cambriab.ttf",
            r"C:\Windows\Fonts\palab.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\georgiab.ttf",
        )
    elif font_key == "poe_sim":
        cands = (
            r"C:\Windows\Fonts\corbel.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
        )
    else:  # latin_bold
        cands = (
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\msyhbd.ttc",
        )

    for fp in cands:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def _load_font(size: int, cjk: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return _get_cached_font("cjk" if cjk else "latin_bold", max(8, int(size)), None)


def fit_price_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    base_size: int = 27,
    min_size: int = 18,
    *,
    max_h: int | None = None,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """在 `max_w`（及可选 `max_h`）内挑选字高最大、最清晰的价格字体。

    优先使用 Windows 自带 Bahnschrift Bold 可变字体（`Weight=700`, `Width=95 -> 88 -> 82 -> 75`），
    在不牺牲字高的前提下优雅收窄 `22E` / `1.2D` / `<1E`；异常或缺失时无缝回退至 Arial/Segoe UI/雅黑粗体。
    """
    hi = max(8, int(base_size))
    lo = max(8, min(hi, int(min_size)))
    w_lim = max(8, int(max_w))
    h_lim = int(max_h) if max_h is not None else None
    has_non_ascii = any(ord(ch) > 127 for ch in (text or ""))

    if has_non_ascii:
        for sz in range(hi, lo - 1, -1):
            f = _get_cached_font("cjk", sz, None)
            bb = draw.textbbox((0, 0), text, font=f)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            if tw <= w_lim and (h_lim is None or th <= h_lim):
                return f
        return _get_cached_font("cjk", lo, None)

    if _bahnschrift_variation_supported():
        for sz in range(hi, lo - 1, -1):
            for w_axis in (95, 88, 82, 75):
                f = _get_cached_font("bahn_bold", sz, w_axis)
                bb = draw.textbbox((0, 0), text, font=f)
                tw, th = bb[2] - bb[0], bb[3] - bb[1]
                if tw <= w_lim and (h_lim is None or th <= h_lim):
                    return f

    for sz in range(hi, lo - 1, -1):
        f = _get_cached_font("latin_bold", sz, None)
        bb = draw.textbbox((0, 0), text, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        if tw <= w_lim and (h_lim is None or th <= h_lim):
            return f

    if _bahnschrift_variation_supported():
        return _get_cached_font("bahn_bold", lo, 75)
    return _get_cached_font("latin_bold", lo, None)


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


def _price_text_color(price_label: str) -> tuple[int, int, int]:
    raw = price_label or ""
    s = raw.upper()
    if "D" in s or "神" in raw:
        return (255, 134, 252)  # 耀粉紫（神圣级高价）
    if "C" in s or "混" in raw:
        return (102, 240, 255)  # 亮青（混沌级中高价）
    if "<" in s:
        return (202, 224, 242)  # 柔和银蓝（低阶 <1E）
    return (255, 228, 86)       # 耀金（崇高底价）


def _price_pill_colors(
    price_label: str,
    *,
    tier: int = 0,
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    raw = price_label or ""
    s = raw.upper()
    if "D" in s or "神" in raw or tier >= 16:
        return (36, 8, 34, 248), (255, 108, 244, 255)
    if "C" in s or "混" in raw:
        return (8, 30, 42, 248), (92, 228, 255, 255)
    if "<" in s:
        return (14, 20, 30, 244), (144, 180, 214, 255)
    if tier >= 14:
        return (32, 18, 6, 248), (255, 208, 68, 255)
    return (16, 14, 22, 248), (255, 208, 68, 255)


def _compose_tablet_image(
    spec: dict[str, Any],
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
    price_label: str = "",
    show_price: bool = True,
) -> Image.Image:
    """v2.6.0 重绘先驱碑牌：顶部 25px 独立机制横幅 + 中央 78×78 徽记 + 左下角独立实时底价（x1<=56），100% 避让右下角次数。"""
    w, h = size
    sx = w / 108.0
    sy = h / 108.0

    def rx(v: float) -> int:
        return int(round(v * sx))

    def ry(v: float) -> int:
        return int(round(v * sy))

    asset_p = _locate_icon_asset(spec["asset"])
    use_banana = icon_style == "banana_art" and asset_p is not None and asset_p.is_file()
    if use_banana:
        raw_art = Image.open(asset_p).convert("RGBA")
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
    else:
        raw_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    accent = spec["accent"]
    bg_rgb = spec["bg"]
    label = spec["label"]
    p_txt = (price_label or "").strip()[:6] if show_price else ""

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if use_banana:
        art_w = max(16, rx(78))
        art_h = max(16, ry(78))
        art = raw_art.resize((art_w, art_h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(art, ((w - art_w) // 2, ry(21)))
    else:
        art_w = max(16, rx(82))
        art_h = max(16, ry(82))
        art = raw_art.resize((art_w, art_h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(art, ((w - art_w) // 2, ry(19)))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if not use_banana:
        d.rounded_rectangle(
            (rx(3), ry(3), w - rx(4), h - ry(4)),
            radius=max(4, rx(9)),
            outline=(*accent, 215),
            width=max(2, int(round(2.2 * sx))),
        )

    # 1) 顶部类型大字横幅 (x=4..104, y=1..31, 100×30, 雅黑粗体 25px)
    tx0, ty0, tx1, ty1 = rx(4), ry(1), rx(104), ry(31)
    d.rounded_rectangle(
        (tx0, ty0, tx1, ty1),
        radius=max(4, rx(7)),
        fill=(*bg_rgb, 246),
        outline=(*accent, 255),
        width=max(1, rx(2)),
    )
    f_zh = _get_cached_font("cjk", max(12, ry(25)), None)
    bb_zh = d.textbbox((0, 0), label, font=f_zh)
    w_zh, h_zh = bb_zh[2] - bb_zh[0], bb_zh[3] - bb_zh[1]
    zx = tx0 + ((tx1 - tx0) - w_zh) // 2 - bb_zh[0]
    zy = ty0 + ((ty1 - ty0) - h_zh) // 2 - bb_zh[1] - max(1, ry(1))
    sh = max(1, rx(1))
    d.text((zx + sh, zy + sh), label, font=f_zh, fill=(0, 0, 0, 245))
    d.text((zx, zy), label, font=f_zh, fill=(255, 252, 244, 255))

    # 2) 左下角独立实时底价胶囊 (x0=2, y0=74, y1=106, 严格 x1 <= 56 避让右下角 13/17/20)
    if p_txt:
        px0, py0, py1 = rx(2), ry(74), ry(106)
        max_px1 = rx(56)
        max_pill_w = max(16, max_px1 - px0)
        pad_x = max(2, rx(5))
        max_tw = max(12, max_pill_w - pad_x * 2)
        max_th = max(10, (py1 - py0) - max(4, ry(8)))
        f_pr = fit_price_font(
            d,
            p_txt,
            max_tw,
            base_size=max(12, ry(27)),
            min_size=max(10, ry(18)),
            max_h=max_th,
        )
        bb_pr = d.textbbox((0, 0), p_txt, font=f_pr)
        ptw, pth = bb_pr[2] - bb_pr[0], bb_pr[3] - bb_pr[1]
        pill_w = min(max_pill_w, max(rx(40), ptw + pad_x * 2))
        px1 = px0 + pill_w
        fill_c, border_c = _price_pill_colors(p_txt)
        d.rounded_rectangle(
            (px0, py0, px1, py1),
            radius=max(4, rx(7)),
            fill=fill_c,
            outline=border_c,
            width=max(1, rx(2)),
        )
        ptx = px0 + ((px1 - px0) - ptw) // 2 - bb_pr[0]
        pty = py0 + ((py1 - py0) - pth) // 2 - bb_pr[1] - max(1, ry(1))
        p_col = _price_text_color(p_txt)
        d.text((ptx + sh, pty + sh), p_txt, font=f_pr, fill=(0, 0, 0, 245))
        d.text((ptx, pty), p_txt, font=f_pr, fill=(*p_col, 255))

    return Image.alpha_composite(canvas, ov)


def _compose_waystone_image(
    tier: int,
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
    price_label: str = "",
    show_price: bool = True,
) -> Image.Image:
    """v2.6.0 重绘 16 阶引路石：中上大号发光阶位圆盘 + 左下角按罗马宽度分档限宽底价胶囊，100% 避开 I~XVI。"""
    w, h = size
    sx = w / 108.0
    sy = h / 108.0

    def rx(v: float) -> int:
        return int(round(v * sx))

    def ry(v: float) -> int:
        return int(round(v * sy))

    if tier <= 5:
        base_asset, num_col, glow_col = "waystone_white.png", (246, 250, 255), (160, 188, 215)
    elif tier <= 10:
        base_asset, num_col, glow_col = "waystone_yellow.png", (255, 234, 128), (245, 178, 42)
    elif tier <= 14:
        base_asset, num_col, glow_col = "waystone_red.png", (255, 178, 122), (235, 76, 48)
    elif tier == 15:
        base_asset, num_col, glow_col = "waystone_red.png", (255, 240, 128), (255, 62, 62)
    else:
        base_asset, num_col, glow_col = "waystone_t16.png", (255, 138, 248), (255, 42, 148)

    p_txt = (price_label or "").strip()[:6] if show_price else ""
    asset_p = _locate_icon_asset(base_asset)
    use_banana = icon_style == "banana_art" and asset_p is not None and asset_p.is_file()
    if use_banana:
        raw_art = Image.open(asset_p).convert("RGBA")
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
    else:
        raw_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if p_txt:
        disc_w, disc_h = max(16, rx(90)), max(16, ry(90))
        disc_ox, disc_oy = (w - disc_w) // 2, ry(1)
        disc = raw_art.resize((disc_w, disc_h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(disc, (disc_ox, disc_oy))
        num_cy = ry(44)
        font_sz = ry(42 if tier < 10 else 36)
    else:
        disc_w, disc_h = max(16, rx(100)), max(16, ry(100))
        disc_ox, disc_oy = (w - disc_w) // 2, ry(4)
        disc = raw_art.resize((disc_w, disc_h), Image.Resampling.LANCZOS)
        canvas.alpha_composite(disc, (disc_ox, disc_oy))
        num_cy = ry(50)
        font_sz = ry(44 if tier < 10 else 38)

    if not use_banana and orig_im is not None:
        dim_disc = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dim_disc)
        rad_x = rx(27 if p_txt else 30)
        rad_y = ry(27 if p_txt else 30)
        cx = w // 2
        dd.ellipse(
            (cx - rad_x, num_cy - rad_y, cx + rad_x, num_cy + rad_y),
            fill=(12, 10, 14, 198),
            outline=(*glow_col, 235),
            width=max(2, rx(2)),
        )
        canvas = Image.alpha_composite(canvas, dim_disc)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    txt = str(tier)
    f_num = _get_cached_font("latin_bold", max(14, font_sz), None)
    bb = d.textbbox((0, 0), txt, font=f_num)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (w - tw) // 2 - bb[0]
    ty = num_cy - th // 2 - bb[1]

    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    g_step = max(1, rx(2))
    for dx in (-g_step, 0, g_step):
        for dy in (-g_step, 0, g_step):
            gd.text((tx + dx, ty + dy), txt, font=f_num, fill=(*glow_col, 170))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(1.0, 2.6 * sx)))
    canvas = Image.alpha_composite(canvas, glow_layer)

    d.text(
        (tx, ty),
        txt,
        font=f_num,
        fill=(*num_col, 255),
        stroke_width=max(2, rx(3)),
        stroke_fill=(10, 6, 8, 255),
    )

    if p_txt:
        max_x1_108 = WAYSTONE_SAFE_MAX_X1.get(tier, 41)
        tight = max_x1_108 <= 44
        px0, py0, py1 = rx(1), ry(75), ry(106)
        max_px1 = rx(max_x1_108)
        max_pill_w = max(16, max_px1 - px0)
        pad_x = max(2, rx(4 if tight else 5))
        max_tw = max(10, max_pill_w - pad_x * 2)
        max_th = max(10, (py1 - py0) - max(4, ry(8)))
        f_pr = fit_price_font(
            d,
            p_txt,
            max_tw,
            base_size=max(12, ry(27)),
            min_size=max(10, ry(18)),
            max_h=max_th,
        )
        bb_pr = d.textbbox((0, 0), p_txt, font=f_pr)
        ptw, pth = bb_pr[2] - bb_pr[0], bb_pr[3] - bb_pr[1]
        min_w = rx(34 if tight else 40)
        pill_w = min(max_pill_w, max(min_w, ptw + pad_x * 2))
        px1 = px0 + pill_w
        fill_c, border_c = _price_pill_colors(p_txt, tier=tier)
        d.rounded_rectangle(
            (px0, py0, px1, py1),
            radius=max(3, rx(6 if tight else 7)),
            fill=fill_c,
            outline=border_c,
            width=max(1, rx(2)),
        )
        ptx = px0 + ((px1 - px0) - ptw) // 2 - bb_pr[0]
        pty = py0 + ((py1 - py0) - pth) // 2 - bb_pr[1] - max(1, ry(1))
        sh = max(1, rx(1))
        p_col = _price_text_color(p_txt)
        d.text((ptx + sh, pty + sh), p_txt, font=f_pr, fill=(0, 0, 0, 245))
        d.text((ptx, pty), p_txt, font=f_pr, fill=(*p_col, 255))

    return Image.alpha_composite(canvas, ov)


def _compose_uncut_gem_image(
    spec: dict[str, Any],
    orig_im: Image.Image | None,
    size: tuple[int, int],
    *,
    icon_style: str = "banana_art",
) -> Image.Image:
    """v2.6.0 重绘 3 类未切割宝石：顶部 25px 粗体中文徽章（技能/辅助/精魂）+ 76×76 精绘原图，避让右下角等级。"""
    w, h = size
    sx = w / 108.0
    sy = h / 108.0

    def rx(v: float) -> int:
        return int(round(v * sx))

    def ry(v: float) -> int:
        return int(round(v * sy))

    asset_p = _locate_icon_asset(spec["asset"])
    use_banana = icon_style == "banana_art" and asset_p is not None and asset_p.is_file()
    if use_banana:
        raw_art = Image.open(asset_p).convert("RGBA")
    elif orig_im is not None:
        raw_art = orig_im.convert("RGBA")
    else:
        raw_art = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    accent = spec["accent"]
    bg_rgb = spec["bg"]
    text_col = spec.get("text_col") or (255, 252, 244)
    label = spec["label"]

    art_w, art_h = max(16, rx(76)), max(16, ry(76))
    art = raw_art.resize((art_w, art_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((w - art_w) // 2, ry(29)))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if not use_banana:
        d.rounded_rectangle(
            (rx(3), ry(3), w - rx(4), h - ry(4)),
            radius=max(4, rx(10)),
            outline=(*accent, 235),
            width=max(2, rx(3)),
        )

    # 顶部高辨识度中文分类胶囊 (x=10..98, y=1..31, 88×30, 雅黑粗体 25px)
    tx0, ty0, tx1, ty1 = rx(10), ry(1), rx(98), ry(31)
    d.rounded_rectangle(
        (tx0, ty0, tx1, ty1),
        radius=max(4, rx(8)),
        fill=(*bg_rgb, 246),
        outline=(*accent, 255),
        width=max(1, rx(2)),
    )
    f_zh = _get_cached_font("cjk", max(12, ry(25)), None)
    bb = d.textbbox((0, 0), label, font=f_zh)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    zx = (w - tw) // 2 - bb[0]
    zy = ty0 + ((ty1 - ty0) - th) // 2 - bb[1] - max(1, ry(1))
    sh = max(1, rx(1))
    d.text((zx + sh, zy + sh), label, font=f_zh, fill=(0, 0, 0, 245))
    d.text((zx, zy), label, font=f_zh, fill=(*text_col, 255))
    return Image.alpha_composite(canvas, ov)


def _render_procedural_parchment_ribbon(width: int, height: int, tier: int) -> Image.Image:
    """生成高还原度暗黑羊皮纸书签底图（用于 UI 预览与无原图时的兜底渲染）。"""
    w, h = max(16, int(width)), max(16, int(height))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    mx = max(2, int(round(w * 0.05)))
    my = max(3, int(round(h * 0.08)))
    notch_depth = max(4, int(round(w * 0.10)))
    x0, y0 = mx, my
    x1, y1 = w - mx - 1, h - my - 1
    cy = (y0 + y1) / 2.0

    # 1) 经典左装订圆角 + 右燕尾微缺口书签轮廓
    poly = [
        (x0 + 3, y0),
        (x1, y0),
        (x1 - notch_depth, int(round(cy))),
        (x1, y1),
        (x0 + 3, y1),
        (x0, y1 - 3),
        (x0, y0 + 3),
    ]

    # 柔和底部阴影
    sh_im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh_d = ImageDraw.Draw(sh_im)
    sh_poly = [(px + 1, py + 2) for (px, py) in poly]
    sh_d.polygon(sh_poly, fill=(0, 0, 0, 145))
    sh_im = sh_im.filter(ImageFilter.GaussianBlur(radius=max(1.2, h * 0.04)))
    im.alpha_composite(sh_im)

    # 书签剪裁蒙版（4x 超采样抗锯齿）
    ss = 4
    mask_hi = Image.new("L", (w * ss, h * ss), 0)
    md = ImageDraw.Draw(mask_hi)
    md.polygon([(px * ss, py * ss) for (px, py) in poly], fill=255)
    ribbon_mask = mask_hi.resize((w, h), Image.Resampling.LANCZOS)

    # 2) 做旧暖羊皮纸渐变 + 装订侧微暗折痕 + 细腻纸纹
    tex = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px_out = bytearray(w * h * 4)
    mask_bytes = ribbon_mask.tobytes()
    rw = max(1.0, float(x1 - x0))
    rh = max(1.0, float(y1 - y0))
    for y in range(h):
        ny = (y - y0) / rh
        v_shade = 1.0 - 0.16 * ((2.0 * ny - 1.0) ** 2)
        row_off = y * w
        for x in range(w):
            a = mask_bytes[row_off + x]
            if a == 0:
                continue
            nx = max(0.0, min(1.0, (x - x0) / rw))
            # 左侧装订折痕微暗 + 中央暖亮羊皮 + 右侧边缘微焦做旧
            fold = 0.80 + 0.20 * min(1.0, nx / 0.18)
            right_age = 1.0 - 0.14 * max(0.0, (nx - 0.72) / 0.28)
            shade = v_shade * fold * right_age
            # 确定性细纸纹
            h_hash = ((x * 73 + y * 151 + tier * 29) ^ (x * 19 + y * 43)) & 15
            grain = (h_hash - 7.5) * 0.75
            r = max(0, min(255, int(round(220 * shade + grain))))
            g = max(0, min(255, int(round(192 * shade + grain * 0.9))))
            b = max(0, min(255, int(round(142 * shade + grain * 0.75))))
            idx = (row_off + x) * 4
            px_out[idx] = r
            px_out[idx + 1] = g
            px_out[idx + 2] = b
            px_out[idx + 3] = a
    tex = Image.frombytes("RGBA", (w, h), bytes(px_out))
    im.alpha_composite(tex)

    # 3) 古典金棕外框与细内描边
    bd = ImageDraw.Draw(im)
    bd.polygon(poly, outline=(94, 66, 36, 235))
    inner_poly = [
        (x0 + 4, y0 + 2),
        (x1 - 3, y0 + 2),
        (x1 - notch_depth - 2, int(round(cy))),
        (x1 - 3, y1 - 2),
        (x0 + 4, y1 - 2),
        (x0 + 2, y1 - 4),
        (x0 + 2, y0 + 4),
    ]
    bd.polygon(inner_poly, outline=(154, 118, 72, 130))
    return im


def _erase_roman_numeral_on_parchment(im: Image.Image, tier: int) -> tuple[Image.Image, tuple[int, int, int, int], tuple[int, int, int]]:
    """无痕抹除原 PoE2 羊皮纸书签中央黑色罗马数字，返回 (洁净羊皮纸图像, 实体包围盒, 羊皮纸中位 RGB)。"""
    w, h = im.size
    rgba = im.convert("RGBA").tobytes("raw", "RGBA")
    src = memoryview(rgba)

    # 1) 计算书签实体不透明包围盒（严格忽略外围半透明阴影）
    bx0, by0, bx1, by1 = w, h, -1, -1
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            if src[row + x * 4 + 3] >= 180:
                if x < bx0:
                    bx0 = x
                if x > bx1:
                    bx1 = x
                if y < by0:
                    by0 = y
                if y > by1:
                    by1 = y

    if bx1 <= bx0 + 6 or by1 <= by0 + 6:
        return im.convert("RGBA"), (0, 0, w - 1, h - 1), (206, 178, 134)

    rw = bx1 - bx0 + 1
    rh = by1 - by0 + 1

    # 2) 中央安全文字搜索区（避开四边折痕与外框，与 16%..82% × 16%..84% 校准一致）
    ix0 = max(int(round(w * 0.15)), bx0 + max(3, int(round(rw * 0.12))))
    ix1 = min(int(round(w * 0.84)), bx1 - max(3, int(round(rw * 0.12))))
    iy0 = max(int(round(h * 0.15)), by0 + max(3, int(round(rh * 0.14))))
    iy1 = min(int(round(h * 0.85)), by1 - max(3, int(round(rh * 0.14))))
    if ix1 <= ix0 + 4 or iy1 <= iy0 + 4:
        return im.convert("RGBA"), (bx0, by0, bx1, by1), (206, 178, 134)

    # 3) 按列估算洁净羊皮纸局部基准亮度（75% 上分位 + 横向平滑），兼顾强明暗渐变与宽罗马数字 XVIII
    col_luma: dict[int, float] = {}
    samples: list[tuple[float, int, int, int]] = []
    for x in range(ix0, ix1 + 1):
        col_vals: list[float] = []
        for y in range(iy0, iy1 + 1):
            off = (y * w + x) * 4
            if src[off + 3] > 160:
                r, g, b = src[off], src[off + 1], src[off + 2]
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                col_vals.append(luma)
                samples.append((luma, r, g, b))
        if col_vals:
            col_vals.sort()
            col_luma[x] = col_vals[min(len(col_vals) - 1, int(len(col_vals) * 0.75))]

    if len(samples) < 16:
        return im.convert("RGBA"), (bx0, by0, bx1, by1), (206, 178, 134)

    samples.sort(key=lambda t: t[0])
    p65_idx = min(len(samples) - 1, int(len(samples) * 0.65))
    parchment_luma = samples[p65_idx][0]

    clean_samples = [t for t in samples if t[0] >= parchment_luma - 18.0]
    if not clean_samples:
        clean_samples = samples[len(samples) // 2 :]
    med_s = clean_samples[len(clean_samples) // 2]
    med_rgb = (med_s[1], med_s[2], med_s[3])

    # 5 列窗口平滑各列羊皮纸基准亮度，消除单列偶发粗竖笔影响，同时紧贴原图真实光影渐变
    smooth_col_ref: dict[int, float] = {}
    for x in range(ix0, ix1 + 1):
        nbrs = [col_luma[nx] for nx in range(max(ix0, x - 2), min(ix1, x + 2) + 1) if nx in col_luma]
        smooth_col_ref[x] = (sum(nbrs) / len(nbrs)) if nbrs else parchment_luma

    # 4) 标记核心墨迹像素（luma < 局部羊皮纸基准 - 22）及 1px 抗锯齿暗晕边缘
    core_ink = bytearray(w * h)
    luma_grid = [0.0] * (w * h)
    ink_count = 0
    for y in range(iy0, iy1 + 1):
        row = y * w * 4
        r_idx = y * w
        for x in range(ix0, ix1 + 1):
            off = row + x * 4
            a = src[off + 3]
            if a > 160:
                luma = 0.299 * src[off] + 0.587 * src[off + 1] + 0.114 * src[off + 2]
                luma_grid[r_idx + x] = luma
                local_ref = smooth_col_ref.get(x, parchment_luma)
                if luma < local_ref - 22.0:
                    core_ink[r_idx + x] = 1
                    ink_count += 1

    if ink_count == 0:
        return im.convert("RGBA"), (bx0, by0, bx1, by1), med_rgb

    # 1px 形态学膨胀 + 抗锯齿灰边吸收，彻底消灭 XV / XX 残影
    erase_mask = bytearray(core_ink)
    for y in range(iy0, iy1 + 1):
        r_idx = y * w
        for x in range(ix0, ix1 + 1):
            if core_ink[r_idx + x]:
                continue
            off = (r_idx + x) * 4
            if src[off + 3] <= 160:
                continue
            near_core = False
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < iy0 or ny > iy1:
                    continue
                nr = ny * w
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if nx < ix0 or nx > ix1:
                        continue
                    if core_ink[nr + nx]:
                        near_core = True
                        break
                if near_core:
                    break
            if near_core and luma_grid[r_idx + x] < smooth_col_ref.get(x, parchment_luma) - 8.0:
                erase_mask[r_idx + x] = 1

    # 5) 归一化高斯卷积局部修复（完美保留原羊皮纸明暗渐变，无生硬纯色补丁块！）
    clean_rgb_buf = bytearray(w * h * 3)
    clean_wt_buf = bytearray(w * h)
    for y in range(h):
        r_idx = y * w
        for x in range(w):
            p_i = r_idx + x
            off = p_i * 4
            if src[off + 3] > 160 and not erase_mask[p_i]:
                o3 = p_i * 3
                clean_rgb_buf[o3] = src[off]
                clean_rgb_buf[o3 + 1] = src[off + 1]
                clean_rgb_buf[o3 + 2] = src[off + 2]
                clean_wt_buf[p_i] = 255

    clean_rgb_im = Image.frombytes("RGB", (w, h), bytes(clean_rgb_buf))
    clean_wt_im = Image.frombytes("L", (w, h), bytes(clean_wt_buf))

    rad_s = max(2.4, w * 0.045)
    rad_l = max(6.0, w * 0.11)
    blur_rgb_s = clean_rgb_im.filter(ImageFilter.GaussianBlur(radius=rad_s)).tobytes()
    blur_wt_s = clean_wt_im.filter(ImageFilter.GaussianBlur(radius=rad_s)).tobytes()
    blur_rgb_l = clean_rgb_im.filter(ImageFilter.GaussianBlur(radius=rad_l)).tobytes()
    blur_wt_l = clean_wt_im.filter(ImageFilter.GaussianBlur(radius=rad_l)).tobytes()

    # 边缘 0.8px 柔和羽化蒙版
    feather_im = Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in erase_mask)).filter(
        ImageFilter.GaussianBlur(radius=0.8)
    )
    feather_b = feather_im.tobytes()

    out = bytearray(rgba)
    for y in range(iy0, iy1 + 1):
        r_idx = y * w
        for x in range(ix0, ix1 + 1):
            p_i = r_idx + x
            blend = 255 if erase_mask[p_i] else feather_b[p_i]
            if blend < 10:
                continue
            off = p_i * 4
            if src[off + 3] <= 160:
                continue
            ws = blur_wt_s[p_i]
            wl = blur_wt_l[p_i]
            o3 = p_i * 3
            if ws >= 24:
                fr = min(255, (blur_rgb_s[o3] * 255 + ws // 2) // ws)
                fg = min(255, (blur_rgb_s[o3 + 1] * 255 + ws // 2) // ws)
                fb = min(255, (blur_rgb_s[o3 + 2] * 255 + ws // 2) // ws)
            elif wl >= 12:
                fr = min(255, (blur_rgb_l[o3] * 255 + wl // 2) // wl)
                fg = min(255, (blur_rgb_l[o3 + 1] * 255 + wl // 2) // wl)
                fb = min(255, (blur_rgb_l[o3 + 2] * 255 + wl // 2) // wl)
            else:
                fr, fg, fb = med_rgb

            # 注入极细微纸纹肌理，杜绝平滑塑料感
            grain = (((x * 37 + y * 17 + tier * 13) ^ (x * 11 + y * 29)) & 7) - 3
            fr = max(0, min(255, fr + grain))
            fg = max(0, min(255, fg + grain))
            fb = max(0, min(255, fb + grain))

            if blend >= 250:
                out[off] = fr
                out[off + 1] = fg
                out[off + 2] = fb
            else:
                inv = 255 - blend
                out[off] = (src[off] * inv + fr * blend + 127) // 255
                out[off + 1] = (src[off + 1] * inv + fg * blend + 127) // 255
                out[off + 2] = (src[off + 2] * inv + fb * blend + 127) // 255

    return Image.frombytes("RGBA", (w, h), bytes(out)), (bx0, by0, bx1, by1), med_rgb


def render_gem_bookmark_rgba(
    tier: int,
    width: int,
    height: int,
    orig_rgba: bytes | None = None,
) -> bytes:
    """将宝石雕刻界面的羊皮纸罗马书签渲染为高辨识度阿拉伯数字 `1`–`20`（返回直通 RGBA8 字节）。

    - 传入真实 `orig_rgba`（如 76×52 或 100×68 解码后的 Mip 0）时：
      100% 保留原版羊皮纸轮廓、折痕、投影与 Alpha 通道，无痕修复抹除原罗马数字并压印深棕黑墨阿拉伯数字；
    - `orig_rgba is None` 时：
      程序化生成古旧羊皮纸金棕描边书签底图并印制同等风格的阿拉伯数字（用于 UI 预览或兜底）。
    """
    w, h = max(16, int(width)), max(16, int(height))
    tier_int = max(1, min(99, int(tier)))
    expected_len = w * h * 4

    if orig_rgba is not None and len(orig_rgba) == expected_len:
        base_in = Image.frombytes("RGBA", (w, h), orig_rgba)
        orig_alpha = base_in.getchannel("A")
        parchment, (bx0, by0, bx1, by1), med_rgb = _erase_roman_numeral_on_parchment(base_in, tier_int)
        rw = max(12, bx1 - bx0 + 1)
        rh = max(12, by1 - by0 + 1)
        # 用不透明质心与包围盒中心加权，自动避让单侧燕尾缺口并保证 1~20 纵向队列齐整
        a_bytes = orig_alpha.tobytes()
        sx_acc = 0
        sy_acc = 0
        cnt = 0
        for yy in range(by0, by1 + 1):
            r_off = yy * w
            for xx in range(bx0, bx1 + 1):
                if a_bytes[r_off + xx] >= 180:
                    sx_acc += xx
                    sy_acc += yy
                    cnt += 1
        if cnt > 0:
            cx = (sx_acc / cnt) * 0.55 + ((bx0 + bx1) / 2.0) * 0.45
            cy = (sy_acc / cnt) * 0.55 + ((by0 + by1) / 2.0) * 0.45
        else:
            cx = (bx0 + bx1) / 2.0
            cy = (by0 + by1) / 2.0
        keep_alpha = orig_alpha
    else:
        parchment = _render_procedural_parchment_ribbon(w, h, tier_int)
        keep_alpha = parchment.getchannel("A")
        mx = max(2, int(round(w * 0.05)))
        my = max(3, int(round(h * 0.08)))
        notch_depth = max(4, int(round(w * 0.10)))
        rw = max(12, w - mx * 2 - notch_depth // 2)
        rh = max(12, h - my * 2)
        cx = (mx + (w - mx - notch_depth * 0.45)) / 2.0
        cy = h / 2.0
        med_rgb = (206, 178, 134)

    txt = str(tier_int)
    target_h = max(10, int(round(rh * 0.55)))
    max_tw = max(10, int(round(rw * 0.58)))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 选择与目标字高（52%~58% 书签高度）最贴合且不超宽的 Bahnschrift Bold 字体
    best_font = _get_cached_font("bookmark", max(12, int(round(target_h * 1.35))), 92)
    best_bb = d.textbbox((0, 0), txt, font=best_font)
    hi_sz = max(14, int(round(rh * 0.92)))
    lo_sz = max(10, int(round(rh * 0.36)))
    found = False
    for sz in range(hi_sz, lo_sz - 1, -1):
        for w_axis in (94, 88, 82):
            f = _get_cached_font("bookmark", sz, w_axis)
            bb = d.textbbox((0, 0), txt, font=f)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            if th <= max(10, int(round(rh * 0.58))) and tw <= max_tw:
                best_font = f
                best_bb = bb
                found = True
                break
        if found:
            break

    tw = best_bb[2] - best_bb[0]
    th = best_bb[3] - best_bb[1]
    tx = int(round(cx - tw / 2.0 - best_bb[0]))
    ty = int(round(cy - th / 2.0 - best_bb[1]))

    # 暖羊皮纸浮雕压痕高光 (+1, +1) + 深炭褐原生墨色 (28, 22, 16, 255)
    emboss_r = min(255, med_rgb[0] + 42)
    emboss_g = min(255, med_rgb[1] + 40)
    emboss_b = min(255, med_rgb[2] + 34)
    d.text((tx + 1, ty + 1), txt, font=best_font, fill=(emboss_r, emboss_g, emboss_b, 165))
    d.text((tx, ty), txt, font=best_font, fill=(28, 22, 16, 255))

    composed = Image.alpha_composite(parchment, ov)
    composed.putalpha(keep_alpha)
    return composed.tobytes("raw", "RGBA")


def all_gem_bookmark_paths() -> list[str]:
    """返回全部 40 个宝石雕刻书签 `.dds` 及伴生 `.dds.header` 路径（共 80 个文件）。"""
    out: list[str] = []
    for p in GEM_BOOKMARK_DDS_PATHS:
        out.append(p)
        out.append(p + ".header")
    return out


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


def all_icon_target_paths(
    *,
    include_maps_tablets: bool = True,
    include_uncut_gems: bool = True,
    include_map_icons: bool | None = None,
    include_tablet_icons: bool | None = None,
) -> list[str]:
    """返回选中的图标 `.dds` 与伴生 `.dds.header` 路径清单（最多 16 引路石 + 8 碑牌 + 3 未切割宝石 = 54 文件）。"""
    want_maps = include_maps_tablets if include_map_icons is None else bool(include_map_icons)
    want_tabs = include_maps_tablets if include_tablet_icons is None else bool(include_tablet_icons)
    base_list: list[str] = []
    if want_maps:
        base_list.extend(WAYSTONE_DDS_PATHS.values())
    if want_tabs:
        base_list.extend(TABLET_DDS_SPECS.keys())
    if include_uncut_gems:
        base_list.extend(UNCUT_GEM_DDS_SPECS.keys())
    out: list[str] = []
    for p in base_list:
        out.append(p)
        out.append(p + ".header")
    return out


def _draw_simulated_poe2_br(
    slot_img: Image.Image,
    br_text: str,
    *,
    kind: str = "tablet",
) -> tuple[int, int, int, int]:
    """按 PoE2 实机 Fontin 字宽与锚点模拟右下角白字（次数/罗马阶位/宝石级数），返回归一化 [0..108] 包围盒。"""
    sz = slot_img.width
    f = _get_cached_font("poe_sim", 38, None)
    for test_sz in range(30, 50):
        tf = _get_cached_font("poe_sim", test_sz, None)
        tbb = tf.getbbox("I")
        if tbb[3] - tbb[1] >= 27:
            f = tf
            break

    tmp = Image.new("RGBA", (150, 64), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    bb = td.textbbox((10, 10), br_text, font=f)
    raw_w = max(1, bb[2] - bb[0])
    raw_h = max(1, bb[3] - bb[1])
    td.text((10, 10), br_text, font=f, fill=(246, 246, 252, 248), stroke_width=2, stroke_fill=(0, 0, 0, 236))

    pad = 2
    cropped = tmp.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(150, bb[2] + pad), min(64, bb[3] + pad)))
    target_norm_w = _FONTIN_NORM_W.get(br_text, float(raw_w))
    out_w = max(2, int(round((target_norm_w + 2 * pad) * sz / 108.0)))
    out_h = max(4, int(round((raw_h + 2 * pad) * sz / 108.0)))
    glyph_im = cropped.resize((out_w, out_h), Image.Resampling.LANCZOS)

    if kind == "waystone":
        right_norm, bot_norm = 97.5, 94.5
    else:
        right_norm, bot_norm = 100.0, 100.0

    gx = int(round((right_norm - target_norm_w - pad) * sz / 108.0))
    gy = int(round((bot_norm - raw_h - pad) * sz / 108.0))
    slot_img.alpha_composite(glyph_im, (gx, gy))
    return (
        int(round(right_norm - target_norm_w)),
        int(round(bot_norm - raw_h)),
        int(round(right_norm)),
        int(round(bot_norm)),
    )


def generate_ui_preview_sheet(out_path: Path) -> Path:
    """生成嵌入桌面端暗黑玄曜 `#0D0B12` 界面的 v2.6.0 实机效果预览图 `icon_preview_sheet.png`。"""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    W = 860
    PAD = 20
    TILE = 92
    GAP = 12  # 8 * 92 + 7 * 12 = 820 = W - 2 * PAD
    H = 564

    bg_col = (13, 11, 18, 255)  # #0D0B12 匹配桌面端 .card 暗黑底色
    sheet = Image.new("RGBA", (W, H), bg_col)
    d = ImageDraw.Draw(sheet)

    f_hdr = _get_cached_font("cjk", 16, None)
    f_sub = _get_cached_font("cjk", 12, None)
    f_pill = _get_cached_font("cjk", 13, None)
    f_badge = _get_cached_font("latin_bold", 11, None)

    def draw_slot(x: int, y: int, icon_108: Image.Image, br_text: str = "", *, kind: str = "tablet") -> None:
        # 暗曜石格子底框
        d.rounded_rectangle(
            (x, y, x + TILE, y + TILE),
            radius=7,
            fill=(8, 7, 16, 255),
            outline=(56, 50, 72, 255),
            width=1,
        )
        inner_sz = TILE - 4
        slot = Image.new("RGBA", (inner_sz, inner_sz), (6, 5, 18, 255))
        slot.alpha_composite(icon_108.resize((inner_sz, inner_sz), Image.Resampling.LANCZOS), (0, 0))
        if br_text:
            _draw_simulated_poe2_br(slot, br_text, kind=kind)
        sheet.alpha_composite(slot, (x + 2, y + 2))

    y = 18

    # === ROW 1: 8 Precursor Tablets ===
    d.text(
        (PAD, y),
        "一、8 大先驱碑牌 · 顶类型 25px + 左下底价 27px · 避让右下角次数",
        font=f_hdr,
        fill=(248, 214, 124, 255),
    )
    y += 28
    tab_prices = ["8E", "10E", "6E", "6E", "6E", "10E", "8E", "1.2D"]
    tab_uses = ["13", "17", "17", "12", "15", "20", "14", "20"]
    for idx, (_vp, spec) in enumerate(TABLET_DDS_SPECS.items()):
        im = _compose_tablet_image(
            spec, None, (108, 108), icon_style="banana_art", price_label=tab_prices[idx], show_price=True
        )
        draw_slot(PAD + idx * (TILE + GAP), y, im, tab_uses[idx], kind="tablet")
    y += TILE + 20

    # === ROW 2: 16 Waystones (2 clean rows of 8) ===
    d.text(
        (PAD, y),
        "二、16 阶引路石 · 中上发光大字 + 左下底价 · 避让右下角罗马阶位",
        font=f_hdr,
        fill=(132, 228, 255, 255),
    )
    y += 28
    for t in range(1, 17):
        pr = "22E" if t == 16 else ("4E" if t == 15 else ("2E" if t == 14 else ("1E" if t >= 11 else "<1E")))
        im = _compose_waystone_image(
            t, None, (108, 108), icon_style="banana_art", price_label=pr, show_price=True
        )
        r = (t - 1) // 8
        c = (t - 1) % 8
        draw_slot(PAD + c * (TILE + GAP), y + r * (TILE + GAP), im, _ROMAN_NUMERALS[t], kind="waystone")
    y += TILE * 2 + GAP + 22

    # === ROW 3: Side-by-side (Left: 3 Uncut Gems | Right: Native Arabic Replacement) ===
    left_w = 3 * TILE + 2 * GAP  # 300px
    right_x = PAD + left_w + 22  # 342px
    right_w = (W - PAD) - right_x  # 498px

    d.text((PAD, y), "三、3 类未切割宝石", font=f_hdr, fill=(255, 168, 184, 255))
    r_title = "四、阿拉伯数字原生替换"
    d.text((right_x, y), r_title, font=f_hdr, fill=(255, 214, 118, 255))
    rt_bb = d.textbbox((right_x, y), r_title, font=f_hdr)
    bx0, by0, bx1, by1 = rt_bb[2] + 8, y + 2, rt_bb[2] + 46, y + 20
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=5, fill=(22, 58, 36, 255), outline=(92, 238, 146, 255), width=1)
    n_bb = d.textbbox((0, 0), "NEW", font=f_badge)
    d.text(
        (bx0 + ((bx1 - bx0) - (n_bb[2] - n_bb[0])) // 2 - n_bb[0], by0 + ((by1 - by0) - (n_bb[3] - n_bb[1])) // 2 - n_bb[1]),
        "NEW",
        font=f_badge,
        fill=(146, 255, 182, 255),
    )

    y += 28
    gem_lvls = ["20", "5", "20"]
    gem_subs = ["技能 · Lv.20", "辅助 · Lv.5", "精魂 · Lv.20"]
    for idx, (_vp, spec) in enumerate(UNCUT_GEM_DDS_SPECS.items()):
        im = _compose_uncut_gem_image(spec, None, (108, 108), icon_style="banana_art")
        sx = PAD + idx * (TILE + GAP)
        draw_slot(sx, y, im, gem_lvls[idx], kind="gem")
        s_bb = d.textbbox((0, 0), gem_subs[idx], font=f_sub)
        sw = s_bb[2] - s_bb[0]
        d.text((sx + (TILE - sw) // 2 - s_bb[0], y + TILE + 6), gem_subs[idx], font=f_sub, fill=(186, 182, 206, 255))

    # Right showcase panel: 5 Gem Cutting Bookmarks (14, 15, 18, 19, 20) + Waystone stash Arabic pill
    panel_h = TILE + 22  # 114px, bottom-aligned with gem captions!
    d.rounded_rectangle(
        (right_x, y, right_x + right_w, y + panel_h),
        radius=10,
        fill=(20, 17, 30, 255),
        outline=(68, 58, 92, 255),
        width=1,
    )

    bm_tiers = [14, 15, 18, 19, 20]
    bm_w, bm_h = 80, 54
    bm_gap = 14
    bm_total_w = len(bm_tiers) * bm_w + (len(bm_tiers) - 1) * bm_gap
    bm_start_x = right_x + (right_w - bm_total_w) // 2
    bm_y = y + 12
    for idx, bt in enumerate(bm_tiers):
        raw_bm = render_gem_bookmark_rgba(bt, 100, 68, orig_rgba=None)
        bm_im = Image.frombytes("RGBA", (100, 68), raw_bm).resize((bm_w, bm_h), Image.Resampling.LANCZOS)
        sheet.alpha_composite(bm_im, (bm_start_x + idx * (bm_w + bm_gap), bm_y))

    # Bottom clean dual-pill legend inside the right panel
    pill_y0 = bm_y + bm_h + 11
    pill_y1 = pill_y0 + 26
    pills = [
        ("宝石雕刻书签  I–XX → 1–20", (42, 30, 16, 255), (218, 172, 86, 240), (255, 228, 156, 255)),
        ("引路石仓页  I–XVI → 1–16", (16, 36, 48, 255), (86, 212, 248, 240), (168, 240, 255, 255)),
    ]
    pill_gap = 12
    pill_widths: list[int] = []
    pill_bbs: list[tuple[int, int, int, int]] = []
    for p_label, _, _, _ in pills:
        pbb = d.textbbox((0, 0), p_label, font=f_pill)
        pill_bbs.append(pbb)
        pill_widths.append((pbb[2] - pbb[0]) + 24)
    total_pw = sum(pill_widths) + pill_gap
    cur_px = right_x + (right_w - total_pw) // 2
    for (p_label, p_fill, p_out, p_txt_c), pw, pbb in zip(pills, pill_widths, pill_bbs):
        d.rounded_rectangle((cur_px, pill_y0, cur_px + pw, pill_y1), radius=7, fill=p_fill, outline=p_out, width=1)
        tw, th = pbb[2] - pbb[0], pbb[3] - pbb[1]
        d.text(
            (cur_px + (pw - tw) // 2 - pbb[0], pill_y0 + ((pill_y1 - pill_y0) - th) // 2 - pbb[1] - 1),
            p_label,
            font=f_pill,
            fill=p_txt_c,
        )
        cur_px += pw + pill_gap

    sheet.save(out_path, optimize=True)
    return out_path
