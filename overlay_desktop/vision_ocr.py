"""流放实验室 v1.5 · 多模态 AI 视觉识图 + 1.0 数据库核验引擎（截图识装查价 / 地面掉落估价 / 仓库图标扫描）。

架构亮点（AI 视觉 + 1.0 数据库交叉核验优先，零误字、直接看懂仓库图标）：
1. 默认主引擎：截图自动智能压缩为 JPEG（~90–160KB，秒传不占带宽），调用 poe2lab.cc
   `/api/workshop/vision/scan` 多模态视觉 AI 识别，并与服务端 1.0 AtlasDB（底材/暗金/官方 T 阶词缀库）
   及 592 项实时市价库逐条交叉核对，彻底告别传统 OCR 错字、漏词缀、看不懂私人仓库图标的问题。
2. 覆盖三大高频场景：
   - 装备截图识装查价（Alt+X 框选 / Ctrl+V 粘贴）：AI 读面板三维/武器 DPS + 词缀 → 核对 1.0 库 T 阶 → 多档组合报价 + 一键传送买货
   - 地面掉落全屏估价（Alt+G）：AI 过滤掉血球/技能栏/聊天框，仅提取地面掉落标签与堆叠数 → 核对实时市价算 D/E
   - 私人仓库页估值（Alt+V）：AI 直接辨认通货页/预兆页/碎片页/倾倒页图标与堆叠数字 → 核对实时市价算全页总价值
3. 优雅离线兜底：若用户当前断网或云端不可达，自动平滑回退到本机 Windows WinRT OCR 保证不中断使用。
"""
from __future__ import annotations

import base64
import inspect
import io
import json
import os
import re
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from config_store import APP_VERSION, ConfigStore, get_data_dir
except ImportError:
    from overlay_desktop.config_store import APP_VERSION, ConfigStore, get_data_dir

try:
    from ssl_helper import create_ssl_context
except Exception:
    try:
        from overlay_desktop.ssl_helper import create_ssl_context
    except Exception:
        def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
            return ssl.create_default_context()

try:
    from custom_price_engine import (
        build_effective_market_items as _cpe_build_effective_items,
        get_realm_custom_prices as _cpe_get_realm_cp,
        normalize_price_item_key as _cpe_norm_key,
        resolve_effective_custom_rates as _cpe_resolve_rates,
        resolve_item_price_with_custom as _cpe_resolve_item_price,
    )
except ImportError:
    try:
        from overlay_desktop.custom_price_engine import (
            build_effective_market_items as _cpe_build_effective_items,
            get_realm_custom_prices as _cpe_get_realm_cp,
            normalize_price_item_key as _cpe_norm_key,
            resolve_effective_custom_rates as _cpe_resolve_rates,
            resolve_item_price_with_custom as _cpe_resolve_item_price,
        )
    except ImportError:
        _cpe_build_effective_items = None
        _cpe_get_realm_cp = None
        _cpe_norm_key = None
        _cpe_resolve_rates = None
        _cpe_resolve_item_price = None

CREATE_NO_WINDOW = 0x08000000

VALID_SCAN_SCENE_MODES: tuple[str, ...] = (
    "auto_scene",
    "ground",
    "ritual",
    "expedition",
    "well_of_souls",
)
_ACTIVE_SCAN_SCENE_MODE: str | None = None

_OCR_TC_TO_SC = str.maketrans(
    "聖寶鏡階換獵師靈儀預鑄熔爐銘記鎖髮辮機會瓦爾剝離無破潰裂珠稜鐵黃永恆碑遺跡驚悸隙探險點幣藝匠飾鍊環鎧護靴頭盔雙單傳奇暗金褻瀆瀆靈傷害攻擊暴擊機率抗性護盾閃避護甲精魂遠征貢品延後",
    "圣宝镜阶换猎师灵仪预铸熔炉铭记锁发辫机会瓦尔剥离无破溃裂珠棱铁黄永恒碑遗迹惊悸隙探险点币艺匠饰链环铠护靴头盔双单传奇暗金亵渎渎灵伤害攻击暴击几率抗性护盾闪避护甲精魂远征贡品延后",
)

# 祭祀预兆 / 远征核心物中英文别名表（确保离线 WinRT OCR 繁简/中英无缝命中）
_RITUAL_EXPEDITION_BUILTIN_ALIASES: tuple[tuple[str, ...], ...] = (
    ("Divine Orb", "神圣石", "神聖石"),
    ("Chaos Orb", "混沌石"),
    ("Exalted Orb", "崇高石"),
    ("Mirror of Kalandra", "卡兰德的魔镜", "卡蘭德的魔鏡"),
    ("Hinekora's Lock", "辛格拉的发辫", "希涅科拉的发辫", "希内库拉的发丝"),
    ("Orb of Annulment", "剥离石", "无效石"),
    ("Fracturing Orb", "破溃宝珠", "破裂宝珠"),
    ("Perfect Jeweller's Orb", "完美工匠石", "完美工匠宝珠"),
    ("Greater Jeweller's Orb", "高等工匠石", "高阶工匠石"),
    ("Vaal Orb", "瓦尔宝珠", "瓦尔石"),
    ("Orb of Chance", "机会石"),
    ("Gemcutter's Prism", "宝石匠的棱镜"),
    ("Omen of Whittling", "消减预兆", "削减预兆", "削薄预兆"),
    ("Omen of Sinistral Erasure", "左侧抹除预兆", "左抹除预兆"),
    ("Omen of Dextral Erasure", "右侧抹除预兆", "右抹除预兆"),
    ("Omen of Light", "光明预兆", "光辉预兆"),
    ("Omen of Amelioration", "改善预兆", "改良预兆"),
    ("Omen of Sinistral Annulment", "左侧剥离预兆", "左侧无效预兆"),
    ("Omen of Dextral Annulment", "右侧剥离预兆", "右侧无效预兆"),
    ("Omen of Sinistral Exaltation", "左侧崇高预兆"),
    ("Omen of Dextral Exaltation", "右侧崇高预兆"),
    ("Omen of Greater Exaltation", "高阶崇高预兆", "强效崇高预兆"),
    ("Omen of Greater Annulment", "高阶剥离预兆", "强效剥离预兆"),
    ("Omen of Corruption", "腐化预兆"),
    ("Omen of Resurgence", "复苏预兆"),
    ("Omen of Refreshment", "刷新预兆"),
    ("Audience with the King", "觐见国王", "国王觐见", "觐见仪式"),
    ("Expedition Logbook", "远征日志", "探险日志", "先祖日志"),
    ("Exotic Coinage", "异域硬币", "奇异硬币"),
    ("Ritual Tablet", "仪式先驱碑牌", "祭祀先驱碑牌", "仪式碑牌", "祭祀碑牌", "仪式石板"),
    ("Expedition Tablet", "远征先驱碑牌", "探险先驱碑牌", "远征碑牌", "先祖秘藏碑牌"),
    ("Breach Tablet", "裂隙先驱碑牌", "裂隙碑牌", "裂隙石板"),
    ("Delirium Tablet", "惊悸先驱碑牌", "惊悸碑牌", "谵妄碑牌", "谵妄石板"),
)


def _scene_mode_file_path() -> Path:
    return get_data_dir() / "scan_scene_mode.json"


def set_scan_scene_mode(mode: str, cfg: Any = None) -> str:
    """设置并持久化当前 Alt+G 多场景扫描模式（auto_scene / ground / ritual / expedition / well_of_souls）。"""
    global _ACTIVE_SCAN_SCENE_MODE
    m = str(mode or "auto_scene").strip().lower()
    if m not in VALID_SCAN_SCENE_MODES:
        m = "auto_scene"
    _ACTIVE_SCAN_SCENE_MODE = m
    try:
        p = _scene_mode_file_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"mode": m, "updated_at": time.time()}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass
    if cfg is not None and hasattr(cfg, "get") and hasattr(cfg, "update"):
        try:
            ppo = dict(cfg.get("price_patch_options") or {})
            ppo["scan_scene_mode"] = m
            cfg.update({"price_patch_options": ppo})
        except Exception:
            pass
    return m


def _read_feature_modules_from_cfg(cfg: Any) -> dict[str, bool]:
    """读取功能开关（同时兼容顶层 cfg['feature_modules'] 与热更新安全通道 price_patch_options['feature_modules']）。"""
    out = {
        "mod_ritual_expedition_scan": True,
        "mod_well_of_souls": True,
    }
    if cfg is None:
        return out
    try:
        ppo = cfg.get("price_patch_options") if hasattr(cfg, "get") else None
    except Exception:
        ppo = None
    try:
        top_fm = cfg.get("feature_modules") if hasattr(cfg, "get") else None
    except Exception:
        top_fm = None

    for src in (ppo.get("feature_modules") if isinstance(ppo, dict) else None, top_fm):
        if isinstance(src, dict):
            if "mod_ritual_expedition_scan" in src:
                out["mod_ritual_expedition_scan"] = bool(src["mod_ritual_expedition_scan"])
            if "mod_well_of_souls" in src:
                out["mod_well_of_souls"] = bool(src["mod_well_of_souls"])
    return out


def get_scan_scene_mode(cfg: Any = None, *, explicit_mode: str | None = None) -> tuple[str, dict[str, bool]]:
    """解析生效的 Alt+G 扫描场景模式，并严格遵守 feature_modules 功能开关。"""
    flags = _read_feature_modules_from_cfg(cfg)
    raw_mode = ""

    if explicit_mode is not None and str(explicit_mode).strip().lower() in VALID_SCAN_SCENE_MODES:
        raw_mode = str(explicit_mode).strip().lower()
    if not raw_mode and cfg is not None and hasattr(cfg, "get"):
        try:
            ppo = cfg.get("price_patch_options")
            if isinstance(ppo, dict):
                cand = str(ppo.get("scan_scene_mode") or "").strip().lower()
                if cand in VALID_SCAN_SCENE_MODES:
                    raw_mode = cand
        except Exception:
            pass
        if not raw_mode:
            try:
                cand = str(cfg.get("scan_scene_mode") or "").strip().lower()
                if cand in VALID_SCAN_SCENE_MODES:
                    raw_mode = cand
            except Exception:
                pass
    if not raw_mode:
        try:
            p = _scene_mode_file_path()
            if p.is_file():
                obj = json.loads(p.read_text(encoding="utf-8"))
                cand = str((obj or {}).get("mode") or "").strip().lower()
                if cand in VALID_SCAN_SCENE_MODES:
                    raw_mode = cand
        except Exception:
            pass
    if not raw_mode and _ACTIVE_SCAN_SCENE_MODE in VALID_SCAN_SCENE_MODES:
        raw_mode = str(_ACTIVE_SCAN_SCENE_MODE)
    if not raw_mode:
        raw_mode = "auto_scene"

    # 若祭祀/探险扫价与灵魂之井模块均关闭，则严格退回纯地面掉落模式
    if not flags["mod_ritual_expedition_scan"] and not flags["mod_well_of_souls"]:
        return "ground", flags
    if raw_mode in ("ritual", "expedition") and not flags["mod_ritual_expedition_scan"]:
        return "ground", flags
    if raw_mode == "well_of_souls" and not flags["mod_well_of_souls"]:
        return "ground", flags
    return raw_mode, flags

_WINRT_OCR_PS1 = r"""
param([Parameter(Mandatory=$true)][string]$ImagePath)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime] | Out-Null

$file = Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImagePath)) ([Windows.Storage.StorageFile])
$stream = Await-WinRT ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

$engine = $null
$avail = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
foreach ($pref in @('zh-Hans-CN', 'zh-CN', 'zh-Hant-TW', 'en-US')) {
    $hit = $avail | Where-Object { $_.LanguageTag -ieq $pref } | Select-Object -First 1
    if ($hit) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($hit)
        if ($engine) { break }
    }
}
if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if (-not $engine) {
    Write-Output '{"ok":false,"error":"系统未安装 Windows OCR 语言包"}'
    exit 0
}

$ocr = Await-WinRT ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$linesOut = @()
foreach ($ln in $ocr.Lines) {
    $minX = 999999.0; $minY = 999999.0; $maxX = 0.0; $maxY = 0.0
    foreach ($w in $ln.Words) {
        $r = $w.BoundingRect
        if ($r.X -lt $minX) { $minX = $r.X }
        if ($r.Y -lt $minY) { $minY = $r.Y }
        if (($r.X + $r.Width) -gt $maxX) { $maxX = $r.X + $r.Width }
        if (($r.Y + $r.Height) -gt $maxY) { $maxY = $r.Y + $r.Height }
    }
    if ($minX -gt 900000) { $minX = 0; $minY = 0 }
    $linesOut += [PSCustomObject]@{
        text = $ln.Text
        x = [Math]::Round($minX, 1)
        y = [Math]::Round($minY, 1)
        w = [Math]::Round([Math]::Max(1, $maxX - $minX), 1)
        h = [Math]::Round([Math]::Max(1, $maxY - $minY), 1)
    }
}
$stream.Dispose()
$resultObj = [PSCustomObject]@{
    ok = $true
    lang = $engine.RecognizerLanguage.LanguageTag
    text = $ocr.Text
    lines = $linesOut
}
Write-Output ($resultObj | ConvertTo-Json -Depth 4 -Compress)
"""


def _ensure_ocr_script() -> Path:
    p = get_data_dir() / "winrt_ocr_v15.ps1"
    if not p.exists() or p.stat().st_size < 400:
        p.write_text(_WINRT_OCR_PS1.strip() + "\n", encoding="utf-8-sig")
    return p


def run_winrt_ocr(image_path: Path, scale_factor: float = 1.0, timeout: float = 12.0) -> dict[str, Any]:
    """调用 Windows 10/11 原生 WinRT OCR 引擎识别图片并返回带坐标的行列表。"""
    img_p = Path(image_path).resolve()
    if not img_p.is_file():
        return {"ok": False, "error": "待识别图片文件不存在", "lines": []}
    ps1 = _ensure_ocr_script()
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps1),
                "-ImagePath",
                str(img_p),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=timeout,
        )
        stdout = (proc.stdout or "").strip()
        # 从 stdout 最后一行 JSON 解析结果
        json_line = ""
        for ln in reversed(stdout.splitlines()):
            s = ln.strip()
            if s.startswith("{") and s.endswith("}"):
                json_line = s
                break
        if not json_line:
            err = (proc.stderr or stdout or "WinRT OCR 无输出")[:220]
            return {"ok": False, "error": f"本地 OCR 执行异常：{err}", "lines": []}
        data = json.loads(json_line)
        lines = data.get("lines") or []
        if isinstance(lines, dict):
            lines = [lines]
        inv = 1.0 / max(0.1, float(scale_factor))
        norm_lines = []
        for row in lines:
            txt = str(row.get("text") or "").strip()
            if not txt:
                continue
            norm_lines.append({
                "text": txt,
                "x": round(float(row.get("x") or 0) * inv, 1),
                "y": round(float(row.get("y") or 0) * inv, 1),
                "w": round(float(row.get("w") or 0) * inv, 1),
                "h": round(float(row.get("h") or 0) * inv, 1),
            })
        norm_lines.sort(key=lambda r: (round(r["y"] / 14.0), r["x"]))
        return {
            "ok": bool(data.get("ok", True)),
            "lang": data.get("lang") or "",
            "text": "\n".join(r["text"] for r in norm_lines),
            "lines": norm_lines,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "本地 OCR 识别超时", "lines": []}
    except Exception as exc:
        return {"ok": False, "error": f"本地 OCR 调用失败：{str(exc)[:160]}", "lines": []}


def capture_screen_region_png(bbox: tuple[int, int, int, int] | None = None) -> tuple[bytes, int, int]:
    """捕获全屏或指定 (left, top, right, bottom) 区域并输出 PNG 字节（纯 PIL，零内存读取）。"""
    from PIL import ImageGrab

    img = ImageGrab.grab(bbox=bbox, all_screens=True) if bbox else ImageGrab.grab(all_screens=False)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), img.width, img.height


def grab_clipboard_image_data_url() -> str | None:
    """从 Windows 剪贴板读取截图并转为 data:image/png;base64,...（支持 QQ/微信/系统截图直接粘贴）。"""
    try:
        from PIL import Image, ImageGrab

        obj = ImageGrab.grabclipboard()
        if isinstance(obj, Image.Image):
            buf = io.BytesIO()
            obj.convert("RGB").save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/png;base64,{b64}"
        if isinstance(obj, list) and obj:
            p = Path(obj[0])
            if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                with Image.open(p) as im:
                    buf = io.BytesIO()
                    im.convert("RGB").save(buf, format="PNG")
                    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                    return f"data:image/png;base64,{b64}"
    except Exception:
        pass
    return None


def _decode_data_url_to_pil(data_url: str):
    from PIL import Image

    s = (data_url or "").strip()
    if "," in s:
        s = s.split(",", 1)[1]
    raw = base64.b64decode(s)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def _pil_to_ocr(img, upscale_small: bool = True) -> dict[str, Any]:
    """保存临时 PNG 并执行 WinRT OCR；小截图自动放大 1.6x 提升汉字与数字识别率。"""
    from PIL import Image

    scale = 1.0
    work = img
    if upscale_small and (img.width < 900 or img.height < 700):
        scale = 1.6
        work = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
    fd, tmp_name = tempfile.mkstemp(prefix="poe2_ocr_", suffix=".png")
    os.close(fd)
    tmp_p = Path(tmp_name)
    try:
        work.save(tmp_p, format="PNG")
        return run_winrt_ocr(tmp_p, scale_factor=scale)
    finally:
        try:
            tmp_p.unlink(missing_ok=True)
        except Exception:
            pass


def _clean_ocr_cjk_spaces(s: str) -> str:
    """修复 Windows zh-Hans OCR 在中文字符之间插入多余空格的问题（如 '神 圣 石' -> '神圣石'）。"""
    t = str(s or "").strip()
    t = re.sub(r"([\u4e00-\u9fff])\s+([\u4e00-\u9fff])", r"\1\2", t)
    t = re.sub(r"([\u4e00-\u9fff])\s+([\u4e00-\u9fff])", r"\1\2", t)
    t = re.sub(r"([\u4e00-\u9fff])\s+([+%\-0-9])", r"\1 \2", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def reconstruct_poe2_item_text(lines: list[dict[str, Any]], trade_client: Any) -> tuple[str, float]:
    """将本地 OCR 提取的装备悬浮框文本行重排为标准 PoE2 装备剪贴板格式，返回 (item_text, confidence 0~1)。"""
    raw_lines = [_clean_ocr_cjk_spaces(r.get("text") or "") for r in (lines or [])]
    raw_lines = [ln for ln in raw_lines if ln and len(ln) >= 2]
    if not raw_lines:
        return "", 0.0

    # 尝试识别是否直接命中通货/预兆/暗金名
    title_lines = raw_lines[:3]
    joined_all = "\n".join(raw_lines)
    is_zh = bool(re.search(r"[\u4e00-\u9fff]", joined_all))

    # 检查头部是否命中已知底材或通货
    mkt_hit = None
    for tl in title_lines:
        hit = trade_client._find_market_item(tl, tl)
        if hit:
            mkt_hit = hit
            break

    # 判断是否通货/预兆堆叠
    stack_val = 1
    m_stack = re.search(r"(?:堆叠数量|Stack Size)\s*[:：]?\s*(\d+)", joined_all, re.IGNORECASE)
    if m_stack:
        stack_val = max(1, int(m_stack.group(1)))

    if mkt_hit and len(raw_lines) <= 8:
        nm = mkt_hit.get("name_cn") if is_zh else (mkt_hit.get("name_en") or mkt_hit.get("name_cn"))
        txt = (
            f"Item Class: Stackable Currency\n"
            f"Rarity: Currency\n"
            f"{nm}\n"
            f"--------\n"
            f"Stack Size: {stack_val}/20\n"
        )
        return txt, 0.92

    # 常规装备（稀有 / 传奇 / 魔法）重建
    ilvl = 0
    m_ilvl = re.search(r"(?:物品等级|物等|Item Level)\s*[:：]?\s*(\d+)", joined_all, re.IGNORECASE)
    if m_ilvl:
        ilvl = int(m_ilvl.group(1))

    meta_lines: list[str] = []
    mod_lines: list[str] = []
    header_cands: list[str] = []

    meta_kws = (
        "物理伤害", "元素伤害", "闪电伤害", "火焰伤害", "冰霜伤害", "攻击速度", "暴击几率",
        "每秒攻击", "护甲", "闪避值", "能量护盾", "品质", "需求", "物品等级", "物等", "插槽",
        "Physical Damage", "Elemental Damage", "Attacks per Second", "Critical Hit Chance",
        "Armour", "Evasion Rating", "Energy Shield", "Quality", "Requires", "Item Level",
    )
    skip_kws = ("按住", "Shift", "Alt", "Ctrl", "右键", "点击", "未鉴定", "Corrupted")

    for idx, ln in enumerate(raw_lines):
        if any(sk.lower() in ln.lower() for sk in skip_kws):
            continue
        if idx < 2 and not re.search(r"[+%\d].*[%]", ln) and not any(mk.lower() in ln.lower() for mk in meta_kws):
            header_cands.append(ln)
            continue
        if any(mk.lower() in ln.lower() for mk in meta_kws):
            meta_lines.append(ln)
        elif re.search(r"\d|提高|增加|附加|所有|技能|抗性|生命|护盾|精魂|速度|暴击|increased|adds |to maximum|level of|spirit|resistance|speed|critical", ln, re.IGNORECASE):
            mod_lines.append(ln)

    name = header_cands[0] if header_cands else raw_lines[0]
    base_type = header_cands[1] if len(header_cands) >= 2 else name

    # 依据标题行数与是否命中传奇库判断稀有度
    rarity = "Rare"
    if mkt_hit and str(mkt_hit.get("category") or "") not in ("通货", "预兆", "精华"):
        rarity = "Unique"

    out_blocks = [
        f"Rarity: {rarity}\n{name}" + (f"\n{base_type}" if base_type and base_type != name else ""),
    ]
    if meta_lines:
        out_blocks.append("\n".join(meta_lines))
    if ilvl > 0:
        out_blocks.append(f"Item Level: {ilvl}")
    if mod_lines:
        out_blocks.append("\n".join(mod_lines))

    reconstructed = "\n--------\n".join(out_blocks)
    # 评估本地 OCR 置信度
    conf = 0.25
    if header_cands:
        conf += 0.20
    if len(mod_lines) >= 2:
        conf += 0.30
    elif len(mod_lines) == 1:
        conf += 0.15
    if meta_lines or ilvl > 0:
        conf += 0.18
    return reconstructed, min(0.95, conf)


def json_item_to_poe2_text(item_obj: dict[str, Any]) -> str:
    """将 poe2lab.cc/api/craft_sim/import_image 返回的结构化装备 JSON 转为标准 PoE2 文本供查价与换装引擎复用。"""
    rarity_map = {"normal": "Normal", "magic": "Magic", "rare": "Rare", "unique": "Unique"}
    r_raw = str(item_obj.get("rarity") or "rare").lower()
    rarity = rarity_map.get(r_raw, "Rare")
    cat = str(item_obj.get("category") or "").strip()
    name = str(item_obj.get("item_name") or item_obj.get("name") or "").strip()
    base = str(item_obj.get("base_name") or item_obj.get("base_type") or name).strip()
    ilvl = int(item_obj.get("item_level") or item_obj.get("ilvl") or 80)

    head = []
    if cat:
        head.append(f"物品类别: {cat}")
    head.append(f"Rarity: {rarity}")
    if name and name != base:
        head.append(name)
    if base:
        head.append(base)

    blocks = ["\n".join(head), f"Item Level: {ilvl}"]
    imps = [str(x).strip() for x in (item_obj.get("implicits") or []) if str(x).strip()]
    if imps:
        blocks.append("\n".join(f"{x} (implicit)" for x in imps))

    exps: list[str] = []
    for sec_key in ("prefixes", "suffixes"):
        for m in (item_obj.get(sec_key) or []):
            if isinstance(m, dict):
                t = str(m.get("text") or m.get("mod_text") or "").strip()
                if not t:
                    continue
                if m.get("fractured"):
                    t += " (fractured)"
                elif m.get("desecrated"):
                    t += " (desecrated)"
                exps.append(t)
            elif isinstance(m, str) and m.strip():
                exps.append(m.strip())
    if exps:
        blocks.append("\n".join(exps))
    if item_obj.get("corrupted"):
        blocks.append("Corrupted")
    return "\n--------\n".join(blocks)


def _pil_to_compressed_jpeg_data_url(img, max_side: int = 1280, quality: int = 84) -> str:
    """将截图按最长边 <= max_side 等比缩放并编码为轻量 JPEG Data URL（~90-160KB，秒传且保留清晰文字与图标）。"""
    from PIL import Image

    work = img.convert("RGB")
    w, h = work.size
    longest = max(w, h)
    if longest > max_side > 0:
        ratio = float(max_side) / float(longest)
        work = work.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=int(quality), optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _compress_data_url(data_url: str, max_side: int = 1280, quality: int = 84) -> str:
    try:
        im = _decode_data_url_to_pil(data_url)
        return _pil_to_compressed_jpeg_data_url(im, max_side=max_side, quality=quality)
    except Exception:
        s = (data_url or "").strip()
        return s if s.startswith("data:image/") else f"data:image/png;base64,{s}"


def _call_server_vision_scan(
    mode: str,
    image_data_url: str,
    cfg: ConfigStore,
    *,
    realm: str = "",
    tab_name: str = "",
    timeout: float = 55.0,
    extra_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """调用 poe2lab.cc/api/workshop/vision/scan 统一视觉 AI + 1.0 数据库核验接口。"""
    base = (cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
    url = f"{base}/api/workshop/vision/scan"
    hdrs = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": f"PoE2LabOverlay/{APP_VERSION}",
    }
    tok = str(cfg.get("auth_token") or "").strip()
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    payload: dict[str, Any] = {
        "mode": mode,
        "image_data_url": image_data_url,
        "realm": realm or (cfg.get("realm") or "global"),
    }
    if tab_name:
        payload["tab_name"] = tab_name
    if isinstance(extra_payload, dict):
        for k, v in extra_payload.items():
            if v is not None and v != "":
                payload[k] = v
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    ctx = create_ssl_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as he:
        err_txt = ""
        try:
            err_raw = he.read().decode("utf-8", errors="replace")
            ej = json.loads(err_raw)
            err_txt = str(ej.get("detail") or ej.get("error") or err_raw[:160])
        except Exception:
            err_txt = f"HTTP {he.code}"
        return {"ok": False, "status_code": he.code, "needs_login": he.code == 401, "error": err_txt}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:180]}


def _call_cloud_vision_ocr(image_data_url: str, cfg: ConfigStore) -> dict[str, Any]:
    """兼容旧版 poe2lab.cc/api/craft_sim/import_image 多模态视觉识图接口（仅作为二级云端备份）。"""
    base = (cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
    url = f"{base}/api/craft_sim/import_image"
    hdrs = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": f"PoE2LabOverlay/{APP_VERSION}",
    }
    tok = str(cfg.get("auth_token") or "").strip()
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    body = json.dumps({"image_data_url": image_data_url}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    ctx = create_ssl_context()
    with urllib.request.urlopen(req, timeout=45.0, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def analyze_item_screenshot(
    image_data_url: str,
    cfg: ConfigStore,
    trade_client: Any,
    *,
    prefer_ai: bool = True,
    fetch_live_trade: bool = True,
) -> dict[str, Any]:
    """装备截图一键 AI 视觉识图 + 1.0 数据库核验 → 多档组合查价 + 换装评估 + 一键传送买货（断网自动回退本地 OCR）。"""
    img_str = (image_data_url or "").strip()
    if not img_str:
        return {"ok": False, "error": "未收到截图数据，请先框选或粘贴装备截图"}
    if not img_str.startswith("data:image/"):
        img_str = f"data:image/png;base64,{img_str}"

    ocr_source = "ai_vision_db"
    source_label = ""
    item_text = ""
    db_verified = False
    ai_err = ""
    local_err = ""
    local_conf = 0.0

    # 1) 默认主通道：多模态视觉 AI + 服务端 1.0 AtlasDB & 592 市价库交叉核验
    vision_quota: dict[str, Any] = {}
    needs_login = False
    login_prompt = ""
    if prefer_ai:
        compact_url = _compress_data_url(img_str, max_side=1280, quality=86)
        v_res = _call_server_vision_scan("item", compact_url, cfg)
        if isinstance(v_res, dict) and v_res.get("ok") and str(v_res.get("canonical_item_text") or "").strip():
            item_text = str(v_res["canonical_item_text"]).strip()
            db_verified = bool(v_res.get("db_verified"))
            vision_quota = v_res.get("vision_quota") or {}
            summary = str(v_res.get("verification_summary") or "1.0 数据库核验通过").strip()
            vq_txt = f" · 今日剩余 {vision_quota['remaining_today']}/{vision_quota['daily_limit']} 次" if "remaining_today" in vision_quota else ""
            source_label = f"🤖 AI 视觉识图 + 1.0 库核验 · {summary}{vq_txt}"
            ocr_source = "ai_vision_db"
        else:
            ai_err = str((v_res or {}).get("error") or "云端 AI 视觉识别暂不可用")
            if isinstance(v_res, dict) and v_res.get("needs_login"):
                needs_login = True
                login_prompt = ai_err
            else:
                # 二级兼容通道：旧版 /api/craft_sim/import_image（仅网络/路由异常时尝试）
                try:
                    cloud = _call_cloud_vision_ocr(compact_url, cfg)
                    if isinstance(cloud, dict) and cloud.get("ok") and isinstance(cloud.get("item"), dict):
                        item_text = json_item_to_poe2_text(cloud["item"])
                        ocr_source = "cloud_vision_ai"
                        source_label = "🤖 云端多模态视觉 AI 精准识图"
                except Exception as exc:
                    if not ai_err:
                        ai_err = str(exc)[:140]

    # 2) 离线兜底通道：仅当云端不可达或用户显式关闭 prefer_ai 时启用本机 WinRT OCR
    if not item_text.strip():
        try:
            pil_img = _decode_data_url_to_pil(img_str)
            ocr_res = _pil_to_ocr(pil_img, upscale_small=True)
            if ocr_res.get("ok") and ocr_res.get("lines"):
                item_text, local_conf = reconstruct_poe2_item_text(ocr_res["lines"], trade_client)
                ocr_source = "winrt_local_fallback" if prefer_ai else "winrt_local"
                source_label = (
                    f"离线本地 OCR 兜底 (置信度 {int(local_conf * 100)}% · 云端暂不可用)"
                    if prefer_ai
                    else f"本机 Windows OCR 识图 (置信度 {int(local_conf * 100)}%)"
                )
            else:
                local_err = ocr_res.get("error") or "本地 OCR 未检测到文字"
        except Exception as exc:
            local_err = str(exc)[:140]

    if not item_text.strip():
        return {
            "ok": False,
            "trigger_mode": "snip",
            "error": f"截图识图失败（AI 视觉: {ai_err or '未返回内容'}；离线兜底: {local_err or '未识别到有效词缀'}）。请确认网络正常且框选完整清晰的装备悬浮窗后重试。",
        }

    res = trade_client.price_check_item(item_text, fetch_live_trade=fetch_live_trade)
    if not res.get("ok"):
        res["trigger_mode"] = "snip"
        return res
    res["ocr_meta"] = {
        "source": ocr_source,
        "db_verified": db_verified,
        "source_label": (f"⚠️ 游客 AI 识图已达上限（免费登录解锁 30 次/天）· 临时降级本地 OCR" if needs_login else (source_label or "🤖 AI 视觉识图 + 1.0 库核验")),
        "needs_login": needs_login,
        "login_prompt": login_prompt,
        "vision_quota": vision_quota,
        "reconstructed_text": item_text,
    }
    return res


def _norm_ocr_key(s: str) -> str:
    t = str(s or "").strip().translate(_OCR_TC_TO_SC).lower()
    return re.sub(r"[\s''’`\-·•_()（）\[\]【】]+", "", t)


def _compute_priority_tag(total_divine: float, total_exalted: float, tier: str = "") -> str:
    if total_divine >= 1.0 or tier in ("t00", "t0"):
        return "必买/必延后"
    if total_exalted >= 20.0:
        return "高价值"
    return "普通"


def _get_effective_intl_rates(snap: dict[str, Any] | None) -> tuple[float, float]:
    rates = (snap or {}).get("rates") if isinstance((snap or {}).get("rates"), dict) else {}
    intl_de = float(rates.get("divine_to_exalted") or 0.0)
    intl_dc = float(rates.get("divine_to_chaos") or 0.0)
    return (intl_de if intl_de > 1.0 else 180.0), (intl_dc if intl_dc > 1.0 else 60.0)


def _resolve_custom_price_context(cfg: Any, snap: dict[str, Any] | None, realm: str) -> dict[str, Any]:
    """解析当前服区的自定义物价引擎上下文，供云端视觉与离线 OCR 共用。"""
    is_cn = str(realm or "global").strip().lower() in ("cn", "cn_zh")
    intl_de, intl_dc = _get_effective_intl_rates(snap)
    realm_cp = _cpe_get_realm_cp(cfg, "cn" if is_cn else "global") if (_cpe_get_realm_cp and cfg is not None) else None
    legacy_cn_de = float((cfg.get("cn_de_rate") if (cfg is not None and hasattr(cfg, "get")) else 0) or 0.0) if is_cn else 0.0
    legacy_cn_mult = max(0.05, float((cfg.get("cn_mult") if (cfg is not None and hasattr(cfg, "get")) else 1.0) or 1.0)) if is_cn else 1.0
    if _cpe_resolve_rates is not None:
        d2e, d2c, is_custom_rate = _cpe_resolve_rates(
            intl_de, intl_dc, realm_cp, legacy_cn_de=legacy_cn_de
        )
    else:
        d2e = legacy_cn_de if (is_cn and legacy_cn_de > 10.0) else intl_de
        d2c = intl_dc
        is_custom_rate = bool(is_cn and legacy_cn_de > 10.0)
    cp_enabled = bool(isinstance(realm_cp, dict) and realm_cp.get("enabled"))
    return {
        "is_cn": is_cn,
        "intl_de": intl_de,
        "intl_dc": intl_dc,
        "realm_cp": realm_cp,
        "cp_enabled": cp_enabled,
        "legacy_cn_de": legacy_cn_de,
        "legacy_cn_mult": legacy_cn_mult,
        "d2e": max(1.0, float(d2e)),
        "d2c": max(1.0, float(d2c)),
        "is_custom_rate": bool(is_custom_rate),
    }


def _apply_custom_prices_to_drops(
    drops: list[dict[str, Any]],
    trade_client: Any,
    *,
    realm: str = "global",
    scene: str = "ground",
    min_exalted: float = 0.5,
) -> tuple[list[dict[str, Any]], float, float, bool, float]:
    """统一将 custom_price_engine（国服自定义单品/品类/汇率）应用到扫价结果，并重算总价/档位/优先级标签。"""
    cfg = getattr(trade_client, "cfg", None)
    snap = getattr(trade_client, "market_snap", None) or {}
    ctx = _resolve_custom_price_context(cfg, snap, realm)
    eff_min_e = min(min_exalted, 0.2) if scene in ("ritual", "expedition") else min_exalted

    out: list[dict[str, Any]] = []
    tot_d = 0.0
    tot_e = 0.0
    custom_applied_any = False

    for raw in (drops or []):
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        stack = max(1, int(item.get("stack") or 1))
        name_en = str(item.get("name_en") or "").strip()
        name_cn = str(item.get("name_cn") or item.get("matched_text") or "").strip()
        category = str(item.get("category") or "").strip()
        unit_d = float(item.get("unit_divine") or 0.0)
        unit_e = float(item.get("unit_exalted") or 0.0)
        if unit_d <= 0.0 and float(item.get("total_divine") or 0.0) > 0.0:
            unit_d = float(item["total_divine"]) / stack
        if unit_e <= 0.0 and float(item.get("total_exalted") or 0.0) > 0.0:
            unit_e = float(item["total_exalted"]) / stack

        already_cpe = bool(item.pop("_cpe_applied", False))
        is_custom = bool(item.get("is_custom_price", False))
        p_source = str(item.get("price_source") or "")
        suppressed = False
        skip_mult_reapply = already_cpe or p_source.startswith("cn_custom_")

        if _cpe_resolve_item_price is not None and (ctx["is_cn"] or ctx["cp_enabled"]):
            cp_res = _cpe_resolve_item_price(
                name_en,
                name_cn,
                category,
                unit_d,
                unit_e,
                intl_de=ctx["intl_de"],
                intl_dc=ctx["intl_dc"],
                realm_cp=ctx["realm_cp"],
                legacy_cn_de=ctx["legacy_cn_de"],
                legacy_cn_mult=ctx["legacy_cn_mult"],
            )
            cp_src = str(cp_res.get("source") or "")
            if cp_res.get("is_custom") and (cp_src == "custom_item" or not skip_mult_reapply):
                suppressed = bool(cp_res.get("suppressed"))
                unit_d = float(cp_res.get("divine") or 0.0)
                unit_e = float(cp_res.get("exalted") or 0.0)
                is_custom = True
                p_source = cp_src or "custom_item"
                custom_applied_any = True

        if suppressed:
            continue

        if unit_e <= 0.0 and unit_d > 0.0:
            unit_e = unit_d * ctx["d2e"]
        elif unit_d <= 0.0 and unit_e > 0.0:
            unit_d = unit_e / ctx["d2e"]

        line_d = unit_d * stack
        line_e = unit_e * stack
        if line_e < eff_min_e and line_d < 0.01:
            continue

        tier = "t00" if line_d >= 5.0 else ("t0" if line_d >= 1.0 else ("t1" if line_d >= 0.2 else ("t2" if line_e >= 10 else "t3")))
        badge = f"{line_d:.2f} D" if line_d >= 0.2 else f"{line_e:.0f} E"
        priority_tag = _compute_priority_tag(line_d, line_e, tier)

        trib = item.get("tribute_cost")
        val_per_1k = None
        if isinstance(trib, (int, float)) and trib > 0:
            val_per_1k = round(line_d / (float(trib) / 1000.0), 3)

        item["name_cn"] = name_cn or name_en
        item["name_en"] = name_en
        item["stack"] = stack
        item["unit_divine"] = round(unit_d, 4)
        item["unit_exalted"] = round(unit_e, 2)
        item["total_divine"] = round(line_d, 3)
        item["total_exalted"] = round(line_e, 1)
        item["price_badge"] = badge
        item["tier"] = tier
        item["priority_tag"] = priority_tag
        item["is_custom_price"] = is_custom
        item["price_source"] = p_source or ("cn_custom" if is_custom else ("cn_scaled" if ctx["is_cn"] else "global"))
        if val_per_1k is not None:
            item["value_per_1k_tribute"] = val_per_1k
        if is_custom:
            custom_applied_any = True
        out.append(item)
        tot_d += line_d
        tot_e += line_e

    out.sort(key=lambda d: (float(d.get("total_divine") or 0.0), float(d.get("total_exalted") or 0.0)), reverse=True)
    return out, round(tot_d, 2), round(tot_e, 1), custom_applied_any, round(ctx["d2e"], 2)


def _build_price_index(
    market_snap: dict[str, Any] | None,
    realm: str = "global",
    d2e: float = 0.0,
    cfg: Any = None,
) -> list[tuple[str, str, str, dict[str, Any]]]:
    """构建按名称长度降序排列的实时市价检索表（含去符号归一化键、仪式/远征别名与自定义物价覆写）。

    - realm == 'cn'：优先应用 custom_price_engine 单品/品类/汇率覆写，其次命中 `cn_live`，再回落国际服按汇率换算。
    - realm == 'global'：使用国际服实时 `items` 与 `rates`（若开启国际服自定义物价同样叠加）。
    - 绝不原地修改传入的 `market_snap` 字典。
    """
    snap = market_snap if isinstance(market_snap, dict) else {}
    active_realm = "cn" if str(realm or "global").strip().lower() == "cn" else "global"
    items = snap.get("items") or []
    rates = snap.get("rates") if isinstance(snap.get("rates"), dict) else {}
    raw_cn_live = snap.get("cn_live") if isinstance(snap.get("cn_live"), dict) else {}
    cn_live_full = int(raw_cn_live.get("item_count") or len(raw_cn_live.get("items") or [])) >= 50
    cn_live = raw_cn_live if cn_live_full else {}
    cn_prices_map = cn_live.get("prices_map") if isinstance(cn_live.get("prices_map"), dict) else {}
    cn_rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}

    intl_de, intl_dc = _get_effective_intl_rates(snap)
    cp_ctx = _resolve_custom_price_context(cfg, snap, active_realm) if cfg is not None else None

    if float(d2e or 0.0) > 0:
        eff_d2e = float(d2e)
    elif cp_ctx is not None and cp_ctx.get("is_custom_rate"):
        eff_d2e = float(cp_ctx["d2e"])
    elif active_realm == "cn":
        live_de = float(cn_rates.get("divine_to_exalted") or 0.0)
        eff_d2e = live_de if live_de > 10 else float(rates.get("divine_to_exalted") or 180.0)
    else:
        eff_d2e = float(rates.get("divine_to_exalted") or 150.0)
    eff_d2e = max(1.0, eff_d2e)

    if cp_ctx is not None and cp_ctx.get("is_custom_rate"):
        eff_d2c = float(cp_ctx["d2c"])
    elif active_realm == "cn":
        live_dc = float(cn_rates.get("divine_to_chaos") or 0.0)
        eff_d2c = live_dc if live_dc > 1 else float(rates.get("divine_to_chaos") or 60.0)
    else:
        eff_d2c = float(rates.get("divine_to_chaos") or 60.0)
    e_per_c = eff_d2e / max(1.0, eff_d2c)

    cn_by_norm: dict[str, dict[str, Any]] = {}
    if active_realm == "cn" and cn_prices_map:
        for k_raw, rec in cn_prices_map.items():
            if not isinstance(rec, dict):
                continue
            for ck in (str(k_raw or ""), str(rec.get("name_cn") or ""), str(rec.get("name_en") or ""), str(rec.get("name") or "")):
                nk = _norm_ocr_key(ck)
                if nk:
                    cn_by_norm.setdefault(nk, rec)

    def _cn_rec_prices(rec: dict[str, Any]) -> tuple[float, float]:
        rd = float(rec.get("divine") or 0.0)
        re_v = float(rec.get("exalted") or 0.0)
        rc = float(rec.get("chaos") or 0.0)
        if re_v <= 0 and rd > 0:
            re_v = rd * eff_d2e
        elif re_v <= 0 and rc > 0:
            re_v = rc * e_per_c
        if rd <= 0 and re_v > 0:
            rd = re_v / eff_d2e
        return round(rd, 6), round(re_v, 3)

    # 若提供了 cfg 且 custom_price_engine 可用，先经 build_effective_market_items 注入用户自定义单品与覆写价
    work_items: list[dict[str, Any]] = list(items)
    if cfg is not None and _cpe_build_effective_items is not None and cp_ctx is not None and (cp_ctx["is_cn"] or cp_ctx["cp_enabled"]):
        try:
            eff_list, _, c_d2e, _ = _cpe_build_effective_items(
                work_items,
                intl_de=intl_de,
                intl_dc=intl_dc,
                realm_cp=cp_ctx["realm_cp"],
                legacy_cn_de=cp_ctx["legacy_cn_de"],
                legacy_cn_mult=cp_ctx["legacy_cn_mult"],
            )
            work_items = eff_list
            if c_d2e > 1.0 and float(d2e or 0.0) <= 0:
                eff_d2e = c_d2e
        except Exception:
            pass

    alias_by_norm: dict[str, tuple[str, ...]] = {}
    for grp in _RITUAL_EXPEDITION_BUILTIN_ALIASES:
        for gnm in grp:
            alias_by_norm[_norm_ocr_key(gnm)] = grp

    entries: list[tuple[str, str, str, dict[str, Any]]] = []
    seen: set[str] = set()

    def _add_entry_names(eff_it: dict[str, Any], extra_names: tuple[str, ...] = ()) -> None:
        raw_names = [
            str(eff_it.get("name_cn") or "").strip(),
            str(eff_it.get("name_en") or "").strip(),
            *(str(x or "").strip() for x in extra_names),
        ]
        for nm in raw_names:
            if not nm or len(nm) < 2:
                continue
            key = nm.lower()
            nkey = _norm_ocr_key(nm)
            if not nkey:
                continue
            if nkey not in seen:
                seen.add(nkey)
                entries.append((nm, key, nkey, eff_it))
            for al in alias_by_norm.get(nkey, ()):
                ank = _norm_ocr_key(al)
                if ank and len(ank) >= 2 and ank not in seen:
                    seen.add(ank)
                    entries.append((al, al.lower(), ank, eff_it))

    for it in work_items:
        if not isinstance(it, dict):
            continue
        if it.get("suppressed"):
            continue
        eff_it = dict(it)
        already_custom = bool(eff_it.get("is_custom"))
        if already_custom:
            d_val = float(eff_it.get("divine") or 0.0)
            e_val = float(eff_it.get("exalted") or 0.0)
            eff_it["is_custom_price"] = True
            eff_it["_cpe_applied"] = True
        elif active_realm == "cn":
            cn_hit = None
            if cn_prices_map or cn_by_norm:
                for kf in ("name_cn", "name_en"):
                    raw_n = str(it.get(kf) or "").strip()
                    if not raw_n:
                        continue
                    cand_rec = cn_prices_map.get(raw_n) or cn_prices_map.get(raw_n.lower()) or cn_by_norm.get(_norm_ocr_key(raw_n))
                    if isinstance(cand_rec, dict):
                        cn_hit = cand_rec
                        break
            if cn_hit is not None:
                d_val, e_val = _cn_rec_prices(cn_hit)
                eff_it["divine"] = d_val
                eff_it["exalted"] = e_val
                eff_it["price_source"] = "cn_live"
            else:
                d_val = float(it.get("divine") or 0.0)
                if d_val > 0:
                    e_val = round(d_val * eff_d2e, 3)
                    eff_it["price_source"] = "cn_rate_scaled"
                else:
                    e_val = float(it.get("exalted") or 0.0)
                    d_val = round(e_val / eff_d2e, 6) if e_val > 0 else 0.0
                    eff_it["price_source"] = "cn_fallback_ex"
                eff_it["divine"] = d_val
                eff_it["exalted"] = e_val
        else:
            d_val = float(it.get("divine") or 0.0)
            e_val = float(it.get("exalted") or 0.0)
            if e_val <= 0 and d_val > 0:
                e_val = round(d_val * eff_d2e, 3)
            elif d_val <= 0 and e_val > 0:
                d_val = round(e_val / eff_d2e, 6)
            eff_it["divine"] = d_val
            eff_it["exalted"] = e_val
            eff_it["price_source"] = "global_market"

        if d_val <= 0 and e_val < 0.2:
            continue
        _add_entry_names(eff_it)

    # 补充仅存在于 cn_live.prices_map 的国服实盘条目
    if active_realm == "cn" and cn_prices_map:
        for k_raw, rec in cn_prices_map.items():
            if not isinstance(rec, dict):
                continue
            d_val, e_val = _cn_rec_prices(rec)
            if d_val <= 0 and e_val < 0.2:
                continue
            eff_it = dict(rec)
            eff_it["name_cn"] = str(rec.get("name_cn") or k_raw or "").strip()
            eff_it["name_en"] = str(rec.get("name_en") or "").strip()
            eff_it["divine"] = d_val
            eff_it["exalted"] = e_val
            eff_it["price_source"] = "cn_live"
            _add_entry_names(eff_it, (str(k_raw or ""),))

    entries.sort(key=lambda x: len(x[2]), reverse=True)
    return entries


def _build_market_lookup(trade_client: Any, realm: str = "", d2e: float = 0.0) -> list[tuple[str, str, str, dict[str, Any]]]:
    """构建按名称长度降序排列的实时市价检索表（自动按当前服区、国服实盘与自定义物价口径构建）。"""
    snap = getattr(trade_client, "market_snap", None) or {}
    cfg = getattr(trade_client, "cfg", None)
    r = realm if realm in ("global", "cn") else ((cfg.get("realm") if cfg else None) or "global")
    use_d2e = float(d2e or 0.0)
    if use_d2e <= 0 and r == "cn":
        if hasattr(trade_client, "get_effective_rates"):
            use_d2e, _ = trade_client.get_effective_rates(is_cn=True)
        else:
            cn_rates = (snap.get("cn_live") or {}).get("rates") or {}
            live_de = float(cn_rates.get("divine_to_exalted") or 0.0)
            cfg_de = float((cfg.get("cn_de_rate") if cfg else 0) or 0.0)
            rates = snap.get("rates") or {}
            use_d2e = live_de if live_de > 10 else (cfg_de if cfg_de > 10 else float(rates.get("divine_to_exalted") or 180.0))
    return _build_price_index(snap, realm=r, d2e=use_d2e, cfg=cfg)


def _extract_stack_near_text(text: str) -> int:
    m = re.search(r"(?:^|\s)[x×]\s*(\d{1,4})\b|\b(\d{1,4})\s*[x×](?:\s|$)|[\(（]\s*(\d{1,4})\s*[\)）]", text, re.IGNORECASE)
    if m:
        for g in m.groups():
            if g and g.isdigit():
                return max(1, min(5000, int(g)))
    m2 = re.match(r"^\s*(\d{1,3})\s+[\u4e00-\u9fffA-Za-z]", text)
    if m2:
        val = int(m2.group(1))
        if 1 <= val <= 500:
            return val
    return 1


def _extract_tribute_near_row(row: dict[str, Any], all_lines: list[dict[str, Any]]) -> int | None:
    """在祭祀面板离线 OCR 行中查找当前物品下方/同行的贡品点数（如 4,850 / 2450）。"""
    txt = str(row.get("text") or "")
    m_inline = re.search(r"(?:贡品|tribute|favour)?\s*[:：]?\s*(\d{1,2},?\d{3}|\d{3,5})\s*(?:贡品|tribute|favour)?\s*$", txt, re.IGNORECASE)
    if m_inline:
        try:
            v = int(m_inline.group(1).replace(",", ""))
            if 50 <= v <= 50000:
                return v
        except Exception:
            pass

    rx = float(row.get("x") or 0.0)
    ry = float(row.get("y") or 0.0)
    rw = float(row.get("w") or 80.0)
    if rx == 0.0 and ry == 0.0:
        return None

    best_val: int | None = None
    best_dist = 9999.0
    for cand in all_lines:
        if cand is row:
            continue
        ct = str(cand.get("text") or "").strip().replace(",", "")
        if not re.fullmatch(r"\d{2,5}", ct):
            continue
        val = int(ct)
        if not (50 <= val <= 50000):
            continue
        dy = float(cand.get("y") or 0.0) - ry
        dx = abs((float(cand.get("x") or 0.0)) - (rx + rw * 0.25))
        if -12.0 <= dy <= 110.0 and dx <= 150.0:
            dist = abs(dy) + dx * 0.6
            if dist < best_dist:
                best_dist = dist
                best_val = val
    return best_val


# =====================================================================
# WELL OF SOULS (灵魂之井 · 渎灵三选一) SCORING ENGINE + AFFIX_VALUATION BRIDGE
# =====================================================================

_WOS_MARKET_RULES: tuple[tuple[str, int, str, str], ...] = (
    # (regex, base_market_score, short_tag, reason_cn)
    (r"(?:\+\d+|等级\s*\+\d+).*(?:all|所有).*(?:skill|技能)|(?:level of all|所有.*技能等级)", 92, "技能等级", "全技能等级属于 PoE2 1.0 最顶级硬通货词缀，市价溢价极高"),
    (r"(?:to spirit|最大精魂|精魂\s*\+|\+\d+\s*精魂|spirit\b)", 88, "精魂", "精魂（Spirit）全流派刚需稀缺属性，极易出高价"),
    (r"(?:movement speed|移动速度)", 87, "移速", "高档移速是鞋类/通用跑图核心刚需词缀，流通性极强"),
    (r"(?:gain\s+\d+%.*as\s+extra|获得相当于.*额外.*伤害|额外.*伤害)", 86, "额外伤", "额外伤害（Gain as Extra）属于独立乘区核心增伤，市价抢手"),
    (r"(?:critical.*damage|critical.*multiplier|暴击伤害|爆伤)", 84, "暴伤", "暴击伤害加成是中后期双暴 BD 毕业词缀，交易需求旺盛"),
    (r"(?:critical.*chance|暴击几率|暴击率)", 83, "暴率", "高档暴击几率极大放大输出上限，武器/饰品均很值钱"),
    (r"(?:attack speed|攻击速度)", 82, "攻速", "攻击速度兼具手感与总伤乘区，攻击流派核心高价值词缀"),
    (r"(?:cast speed|施法速度)", 82, "施速", "施法速度是法术 BD 核心乘区，法杖/法器/戒指极受欢迎"),
    (r"(?:increased physical damage|物理伤害提高|物理伤害增加)", 84, "高物伤", "高百分比物理伤害是物理武器/转伤底材最值钱的前缀之一"),
    (r"(?:elemental damage with attacks|攻击.*元素伤害|spell damage|法术伤害)", 80, "增伤", "核心百分比增伤词缀，通用适配度高且市价稳健"),
    (r"(?:adds\s+\d+\s+to\s+\d+.*damage|附加\s*\d+\s*[-~至到]\s*\d+.*伤害)", 79, "点伤", "高档附加点伤（Flat Damage）是武器/戒指/手套主力输出词缀"),
    (r"(?:rarity of items|物品稀有度)", 81, "稀有度", "PoE2 1.0 打宝（IIR）收益显著，高稀有度词缀市价溢价明显"),
    (r"(?:maximum energy shield|最大能量护盾|能量护盾提高|energy shield)", 79, "护盾", "ES 能量护盾在 1.0 终局防御体系极强势，高盾底材溢价高"),
    (r"(?:maximum life|最大生命)", 76, "生命", "高档最大生命全流派通吃，防具/饰品刚需保底词缀"),
    (r"(?:all elemental resistances|所有元素抗性)", 78, "全抗", "全元素抗性单条抵多抗，节省后缀孔位，市价远高于单抗"),
    (r"(?:chaos resistance|混沌抗性)", 77, "混抗", "混沌抗性在终局高危图极为稀缺，后缀价值高于普通单抗"),
    (r"(?:all attributes|所有属性)", 75, "全属性", "全属性缓解技能宝石与装备属性门槛，实用流通度高"),
    (r"(?:fire resistance|cold resistance|lightning resistance|火焰抗性|冰霜抗性|冰冷抗性|闪电抗性)", 62, "单抗", "常规单元素抗性，实用补抗但市价上限较一般"),
    (r"(?:maximum mana|最大魔力|mana regeneration|魔力回复)", 64, "魔力", "魔力/回蓝词缀对法系与 MOM 流派有用，泛用溢价中等"),
    (r"(?:strength|dexterity|intelligence|力量|敏捷|智慧)", 60, "单属性", "单属性词缀适合属性堆叠流派或凑门槛，普通场景市价中等"),
    (r"(?:armour|evasion|护甲|闪避)", 63, "基础防御", "基础护甲/闪避防御词缀，数值达高 T 阶才具溢价"),
    (r"(?:accuracy|命中)", 56, "命中", "命中值多用于攻击流派补足命中，单独市价溢价偏低"),
    (r"(?:life regeneration|生命回复|stun|眩晕|light radius|光照|thorns|荆棘|reduced attribute|需求降低)", 32, "弱词缀", "功能性/边缘生存词缀，市场交易几乎无溢价，不推荐优先选"),
)

_WOS_BUILD_PROFILES: tuple[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("锐眼", "deadeye", "游侠", "ranger", "闪电箭", "lightning arrow", "冰霜射击", "弓", "bow", "投射", "projectile", "弩", "crossbow", "亚马逊", "amazon"),
        ("投射", "projectile", "弓", "bow", "闪电", "lightning", "攻击", "attack", "元素", "elemental", "暴击", "crit", "攻速", "attack speed", "移速", "movement", "闪避", "evasion", "物理", "physical", "精魂", "spirit"),
        ("法术", "spell", "召唤", "minion", "施法", "cast speed", "图腾", "totem"),
        "投射/弓箭攻击流",
    ),
    (
        ("风暴编织", "stormweaver", "女巫", "sorceress", "电球", "spark", "法术", "spell", "大法师", "archmage", "时空", "chronomancer", "寒冰", "冰霜", "火球", "彗星"),
        ("法术", "spell", "施法", "cast speed", "魔力", "mana", "闪电", "lightning", "冰霜", "cold", "火焰", "fire", "能量护盾", "energy shield", "技能等级", "level of", "暴击", "crit", "精魂", "spirit", "额外", "extra"),
        ("攻击", "attack", "近战", "melee", "物理伤害", "physical damage", "护甲", "armour", "命中", "accuracy"),
        "法术/魔力护盾流",
    ),
    (
        ("祈求者", "invoker", "武僧", "monk", "细杖", "quarterstaff", "冰击", "风暴钟", "侍僧", "acolyte"),
        ("近战", "melee", "攻击", "attack", "暴击", "crit", "攻速", "attack speed", "闪电", "lightning", "冰霜", "cold", "物理", "physical", "能量护盾", "energy shield", "闪避", "evasion", "精魂", "spirit", "额外", "extra"),
        ("法术", "spell", "召唤", "minion", "施法", "cast speed"),
        "细杖双暴元素流",
    ),
    (
        ("炼狱师", "infernalist", "召唤", "minion", "巫妖", "lich", "血法师", "blood mage", "女巫", "witch", "骷髅", "幽魂", "混沌", "chaos"),
        ("召唤", "minion", "精魂", "spirit", "技能等级", "level of", "能量护盾", "energy shield", "最大生命", "maximum life", "火焰", "fire", "混沌", "chaos", "法术", "spell", "抗性", "resistance"),
        ("近战", "melee", "弓", "bow", "命中", "accuracy"),
        "精魂召唤/法术流",
    ),
    (
        ("泰坦", "titan", "战争使者", "warbringer", "战士", "warrior", "铁匠", "smith", "重击", "slam", "锤", "mace", "图腾", "totem"),
        ("近战", "melee", "物理", "physical", "最大生命", "maximum life", "护甲", "armour", "力量", "strength", "攻击", "attack", "技能等级", "level of", "抗性", "resistance", "攻速", "attack speed"),
        ("法术", "spell", "施法", "cast speed", "能量护盾", "energy shield", "魔力", "mana"),
        "近战物理/重甲生命流",
    ),
    (
        ("猎巫人", "witchhunter", "宝石", "gemling", "佣兵", "mercenary", "战术家", "tactician", "手雷", "grenade", "弩", "crossbow"),
        ("投射", "projectile", "物理", "physical", "元素", "elemental", "攻击", "attack", "攻速", "attack speed", "暴击", "crit", "技能等级", "level of", "生命", "life", "属性", "attribute", "精魂", "spirit"),
        ("召唤", "minion", "施法", "cast speed"),
        "战弩/全能佣兵流",
    ),
    (
        ("追猎者", "pathfinder", "毒", "poison", "混沌", "chaos", "药剂", "flask", "仪式师", "ritualist"),
        ("混沌", "chaos", "毒", "poison", "持续", "damage over time", "投射", "projectile", "攻速", "attack speed", "闪避", "evasion", "移速", "movement", "精魂", "spirit", "生命", "life"),
        ("法术", "spell", "护甲", "armour"),
        "混沌毒伤/高机动流",
    ),
)


def _extract_max_number_in_mod(text: str) -> float:
    nums = [abs(float(x)) for x in re.findall(r"[+-]?\d+(?:\.\d+)?", str(text or ""))]
    return max(nums) if nums else 0.0


def _fallback_evaluate_well_of_souls_choices(
    choices: list[dict[str, Any]],
    *,
    item_base: str = "",
    item_category: str = "",
    pob_class: str = "",
    pob_skill: str = "",
) -> dict[str, Any]:
    """内置 PoE2 1.0 灵魂之井渎灵三选一估值引擎（affix_valuation 尚未就绪时的完整高精兜底）。"""
    bd_query = f"{pob_class} {pob_skill}".strip().lower()
    matched_profile = None
    for triggers, pos_kws, neg_kws, label in _WOS_BUILD_PROFILES:
        if any(tk in bd_query for tk in triggers):
            matched_profile = (pos_kws, neg_kws, label)
            break

    scored: list[dict[str, Any]] = []
    for i, ch in enumerate(choices):
        txt = str(ch.get("text") or "").strip() if isinstance(ch, dict) else str(ch or "").strip()
        if not txt:
            continue
        tier_hint = str(ch.get("tier_hint") or "").strip() if isinstance(ch, dict) else ""
        affix_type = str(ch.get("affix_type") or "unknown").strip() if isinstance(ch, dict) else "unknown"
        low = txt.translate(_OCR_TC_TO_SC).lower()

        m_score = 48
        tag = "常规词缀"
        m_reason = "通用常规属性，建议结合装备现有前后缀空位决策"
        for pat, base_sc, r_tag, r_reason in _WOS_MARKET_RULES:
            if re.search(pat, low, re.IGNORECASE):
                if base_sc > m_score:
                    m_score = base_sc
                    tag = r_tag
                    m_reason = r_reason

        # 数值与 T 阶微调
        max_num = _extract_max_number_in_mod(txt)
        if tag == "技能等级":
            if max_num >= 4:
                m_score = min(99, m_score + 6)
            elif max_num >= 2:
                m_score = min(97, m_score + 3)
            elif max_num <= 1:
                m_score = max(72, m_score - 12)
        elif tag == "精魂":
            if max_num >= 45:
                m_score = min(98, m_score + 6)
            elif max_num >= 30:
                m_score = min(94, m_score + 3)
        elif tag == "移速":
            if max_num >= 30:
                m_score = min(96, m_score + 6)
            elif max_num <= 15:
                m_score = max(62, m_score - 14)
        elif tag in ("高物伤", "增伤", "护盾"):
            if max_num >= 100:
                m_score = min(96, m_score + 6)
            elif max_num >= 60:
                m_score = min(92, m_score + 3)
        elif tag in ("抗性", "单抗", "全抗", "混抗"):
            if max_num >= 35:
                m_score = min(90, m_score + 5)

        if re.search(r"\bT1\b|等阶\s*[:：]?\s*1\b", tier_hint, re.IGNORECASE):
            m_score = min(99, m_score + 4)
        elif re.search(r"\bT2\b|等阶\s*[:：]?\s*2\b", tier_hint, re.IGNORECASE):
            m_score = min(96, m_score + 2)

        # BD 契合分计算
        b_score = int(round(m_score * 0.78))
        b_reason = ""
        if matched_profile is not None:
            pos_kws, neg_kws, prof_label = matched_profile
            pos_hits = [kw for kw in pos_kws if kw in low]
            neg_hits = [kw for kw in neg_kws if kw in low]
            if pos_hits and not neg_hits:
                bonus = min(24, 12 + len(pos_hits) * 4)
                b_score = min(99, max(m_score, b_score) + bonus)
                b_reason = f"高度契合当前「{pob_class or prof_label}{('·' + pob_skill) if pob_skill else ''}」核心乘区"
            elif neg_hits and not pos_hits:
                b_score = max(18, b_score - 28)
                b_reason = f"偏向非当前「{pob_class or prof_label}」体系属性，自用收益较低"
            else:
                b_score = min(92, max(35, b_score + 6))
                b_reason = f"对当前「{pob_class or prof_label}」提供通用生存或功能补强"
        else:
            b_score = m_score
            b_reason = "未指定具体 BD 时按通用强力词缀强度评估"

        idx_val = len(scored)
        scored.append({
            "index": idx_val,
            "text": txt,
            "tier_hint": tier_hint,
            "affix_type": affix_type,
            "tag": tag,
            "market_score": int(max(1, min(99, m_score))),
            "build_score": int(max(1, min(99, b_score))),
            "market_reason": m_reason,
            "build_reason": b_reason,
            "reason": f"{m_reason}；{b_reason}" if b_reason else m_reason,
            "badges": [],
        })

    best_market_idx = -1
    best_build_idx = -1
    if scored:
        best_market_idx = max(range(len(scored)), key=lambda k: (scored[k]["market_score"], scored[k]["build_score"]))
        best_build_idx = max(range(len(scored)), key=lambda k: (scored[k]["build_score"], scored[k]["market_score"]))
        scored[best_market_idx]["badges"].append("💰 最值钱推荐")
        scored[best_build_idx]["badges"].append("⚔ 最配当前BD")

    return {
        "choices": scored,
        "best_market_idx": best_market_idx,
        "best_build_idx": best_build_idx,
        "item_base": item_base,
        "item_category": item_category,
        "pob_class": pob_class,
        "pob_skill": pob_skill,
        "evaluator": "builtin_wos_v1",
    }


def score_well_of_souls_choices(
    choices: list[Any],
    *,
    item_base: str = "",
    item_category: str = "",
    pob_class: str = "",
    pob_skill: str = "",
) -> dict[str, Any]:
    """评分灵魂之井（Well of Souls）三选一词缀：优先调用 affix_valuation.evaluate_well_of_souls_choices，不可用时自动无缝降级内置评分器。"""
    norm_choices: list[dict[str, Any]] = []
    for ch in (choices or []):
        if isinstance(ch, str) and ch.strip():
            norm_choices.append({"index": len(norm_choices), "text": ch.strip(), "tier_hint": "", "affix_type": "unknown"})
        elif isinstance(ch, dict):
            t = str(ch.get("text") or ch.get("mod_text") or "").strip()
            if t:
                norm_choices.append({
                    "index": len(norm_choices),
                    "text": t,
                    "tier_hint": str(ch.get("tier_hint") or ch.get("tier") or "").strip(),
                    "affix_type": str(ch.get("affix_type") or "unknown").strip(),
                })

    if not norm_choices:
        return {
            "choices": [],
            "best_market_idx": -1,
            "best_build_idx": -1,
            "item_base": item_base,
            "item_category": item_category,
            "pob_class": pob_class,
            "pob_skill": pob_skill,
            "evaluator": "empty",
        }

    eval_fn = None
    try:
        from affix_valuation import evaluate_well_of_souls_choices as _ext_eval
        eval_fn = _ext_eval
    except ImportError:
        try:
            from overlay_desktop.affix_valuation import evaluate_well_of_souls_choices as _ext_eval
            eval_fn = _ext_eval
        except ImportError:
            eval_fn = None

    if callable(eval_fn):
        try:
            sig = inspect.signature(eval_fn)
            kwargs: dict[str, Any] = {}
            cand_map = {
                "item_context": {
                    "base_type": item_base,
                    "name": item_base,
                    "item_class": item_category,
                } if (item_base or item_category) else None,
                "build_profile": {
                    "pob_class": pob_class,
                    "pob_skill": pob_skill,
                } if (pob_class or pob_skill) else None,
                "item_base": item_base,
                "base_type": item_base,
                "item_category": item_category,
                "item_class": item_category,
                "category": item_category,
                "pob_class": pob_class,
                "build_class": pob_class,
                "pob_skill": pob_skill,
                "build_skill": pob_skill,
            }
            for pname, pval in cand_map.items():
                if pname in sig.parameters and pval is not None:
                    kwargs[pname] = pval
            ext_res = eval_fn(norm_choices, **kwargs)
            if isinstance(ext_res, dict) and isinstance(ext_res.get("choices"), list) and ext_res["choices"]:
                # 标准化输出字段，确保 drop_overlay.html 与单测口径一致
                out_choices: list[dict[str, Any]] = []
                for idx, r in enumerate(ext_res["choices"]):
                    if not isinstance(r, dict):
                        continue
                    ms = int(round(float(r.get("market_score") or r.get("market_value") or r.get("score") or 50)))
                    bs = int(round(float(r.get("build_score") or r.get("build_fit") or ms)))
                    txt = str(r.get("text") or (norm_choices[idx]["text"] if idx < len(norm_choices) else "")).strip()
                    out_choices.append({
                        "index": idx,
                        "text": txt,
                        "short_text": str(r.get("short_text") or ""),
                        "tier_hint": str(r.get("tier_hint") or (norm_choices[idx]["tier_hint"] if idx < len(norm_choices) else "")),
                        "affix_type": str(r.get("affix_type") or (norm_choices[idx]["affix_type"] if idx < len(norm_choices) else "unknown")),
                        "tag": str(r.get("tag") or r.get("category") or ""),
                        "market_score": max(1, min(100, ms)),
                        "build_score": max(1, min(100, bs)),
                        "market_grade": str(r.get("market_grade") or ""),
                        "build_grade": str(r.get("build_grade") or ""),
                        "market_reason": str(r.get("market_reason") or r.get("reason") or ""),
                        "build_reason": str(r.get("build_reason") or ""),
                        "reason": str(r.get("reason") or r.get("market_reason") or r.get("summary") or ""),
                        "badges": list(r.get("badges") or []),
                    })
                if out_choices:
                    bm = ext_res.get("best_market_idx")
                    bb = ext_res.get("best_build_idx")
                    if not isinstance(bm, int) or not (0 <= bm < len(out_choices)):
                        bm = max(range(len(out_choices)), key=lambda k: out_choices[k]["market_score"])
                    if not isinstance(bb, int) or not (0 <= bb < len(out_choices)):
                        bb = max(range(len(out_choices)), key=lambda k: out_choices[k]["build_score"])
                    if "💰 最值钱推荐" not in out_choices[bm]["badges"]:
                        out_choices[bm]["badges"].append("💰 最值钱推荐")
                    if "⚔ 最配当前BD" not in out_choices[bb]["badges"]:
                        out_choices[bb]["badges"].append("⚔ 最配当前BD")
                    return {
                        "choices": out_choices,
                        "best_market_idx": bm,
                        "best_build_idx": bb,
                        "item_base": str(ext_res.get("item_base") or item_base),
                        "item_category": str(ext_res.get("item_category") or item_category),
                        "pob_class": pob_class,
                        "pob_skill": pob_skill,
                        "evaluator": "affix_valuation",
                    }
        except Exception:
            pass

    return _fallback_evaluate_well_of_souls_choices(
        norm_choices,
        item_base=item_base,
        item_category=item_category,
        pob_class=pob_class,
        pob_skill=pob_skill,
    )


def evaluate_well_of_souls_text(
    raw_text: str,
    *,
    cfg: Any = None,
    item_base: str = "",
    item_category: str = "",
) -> dict[str, Any]:
    """将用户手动粘贴/输入的 3 行灵魂之井词缀离线评分为标准结果载荷。"""
    pob_class = str(cfg.get("pob_class") or "") if (cfg is not None and hasattr(cfg, "get")) else ""
    pob_skill = str(cfg.get("pob_skill") or "") if (cfg is not None and hasattr(cfg, "get")) else ""
    lines = [ln.strip() for ln in str(raw_text or "").splitlines() if ln.strip()]
    choices = [{"index": i, "text": ln, "tier_hint": "", "affix_type": "unknown"} for i, ln in enumerate(lines[:6])]
    scored = score_well_of_souls_choices(
        choices,
        item_base=item_base,
        item_category=item_category,
        pob_class=pob_class,
        pob_skill=pob_skill,
    )
    return {
        "ok": bool(scored["choices"]),
        "scene": "well_of_souls",
        "detected_scene": "well_of_souls",
        "selected_mode": "well_of_souls",
        "source": "manual_offline",
        "source_label": f"🕯️ 离线手动输入评分（{pob_class or '通用'}{(' · ' + pob_skill) if pob_skill else ''}）",
        "item_name": "",
        "item_base": scored["item_base"],
        "item_category": scored["item_category"],
        "pob_class": pob_class,
        "pob_skill": pob_skill,
        "choices": scored["choices"],
        "best_market_idx": scored["best_market_idx"],
        "best_build_idx": scored["best_build_idx"],
        "evaluator": scored["evaluator"],
        "count": len(scored["choices"]),
        "drops": [],
        "total_divine": 0.0,
        "total_exalted": 0.0,
        "scanned_at": time.strftime("%H:%M:%S"),
    }


def _detect_offline_scene_from_lines(lines: list[dict[str, Any]], flags: dict[str, bool]) -> str:
    """在离线 OCR 模式下，根据画面文字线索自动判定场景（well_of_souls / ritual / expedition / ground）。"""
    joined = "\n".join(_clean_ocr_cjk_spaces(str(r.get("text") or "")).translate(_OCR_TC_TO_SC) for r in (lines or []))
    low = joined.lower()
    if flags.get("mod_well_of_souls", True):
        if any(kw in low for kw in ("灵魂之井", "well of souls", "渎灵", "亵渎", "desecrated", "选择一条词缀", "unveil")):
            return "well_of_souls"
    if flags.get("mod_ritual_expedition_scan", True):
        if any(kw in low for kw in ("祭祀", "贡品", "延后", "ritual altar", "favour", "tribute", "defer item", "reroll favours")):
            return "ritual"
        if any(kw in low for kw in ("先祖秘藏", "远征", "图金", "罗格", "格温妮", "丹宁", "tujen", "gwennen", "dannig", "expedition", "异域硬币", "exotic coinage")):
            return "expedition"
    return "ground"


def _extract_well_of_souls_from_ocr_lines(lines: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """从灵魂之井界面离线 WinRT OCR 行中提取目标底材与 3 条候选渎灵词缀。"""
    skip_pat = re.compile(
        r"^(?:灵魂之井|well of souls|揭示|揭露|unveil|确认|confirm|取消|cancel|选择|choose|按住|hold|press|shift|alt|ctrl|\d+[\s/%]*)$",
        re.IGNORECASE,
    )
    mod_hint_pat = re.compile(
        r"[+%]|\d|提高|增加|附加|获得|所有|技能等级|精魂|暴击|伤害|速度|抗性|生命|能量护盾|护甲|闪避|稀有度|魔力|属性|"
        r"increased|adds\s+\d|level of|spirit|critical|speed|resistance|maximum life|energy shield|damage|rarity|mana|attribute|gain\s+\d",
        re.IGNORECASE,
    )
    item_base = ""
    raw_mod_rows: list[dict[str, Any]] = []
    for r in (lines or []):
        txt = _clean_ocr_cjk_spaces(str(r.get("text") or "")).strip()
        if len(txt) < 3 or skip_pat.match(txt):
            continue
        if mod_hint_pat.search(txt):
            raw_mod_rows.append({"text": txt, "x": float(r.get("x") or 0), "y": float(r.get("y") or 0)})
        elif not item_base and 2 <= len(txt) <= 28:
            item_base = txt

    # 合并纵向相邻（同一选项折行）的 OCR 行
    grouped: list[dict[str, Any]] = []
    for mr in raw_mod_rows:
        if (
            grouped
            and mr["y"] > 0
            and grouped[-1]["y"] > 0
            and abs(mr["y"] - grouped[-1]["y"]) <= 28.0
            and abs(mr["x"] - grouped[-1]["x"]) <= 180.0
            and len(grouped) >= 3
        ):
            grouped[-1]["text"] = f"{grouped[-1]['text']}; {mr['text']}"
        else:
            grouped.append(dict(mr))

    choices = [
        {"index": i, "text": g["text"], "tier_hint": "", "affix_type": "unknown"}
        for i, g in enumerate(grouped[:6])
    ]
    return item_base, choices


def match_offline_ocr_lines_for_scene(
    lines: list[dict[str, Any]],
    trade_client: Any,
    *,
    scene: str = "ground",
    min_exalted: float = 0.5,
    realm: str = "",
    image_size: tuple[int, int] = (0, 0),
    selected_mode: str = "",
    feature_modules: dict[str, bool] | None = None,
    needs_login: bool = False,
    login_prompt: str = "",
    prefer_ai: bool = False,
) -> dict[str, Any]:
    """将离线 OCR 行列表匹配到指定场景（ground / ritual / expedition / well_of_souls），并严格套用自定义物价引擎。"""
    cfg = getattr(trade_client, "cfg", None)
    eff_realm = realm if realm in ("global", "cn") else ((cfg.get("realm") if (cfg is not None and hasattr(cfg, "get")) else None) or "global")
    sw, sh = image_size
    flags = feature_modules or _read_feature_modules_from_cfg(cfg)
    eff_scene = scene
    if eff_scene == "auto_scene":
        eff_scene = _detect_offline_scene_from_lines(lines, flags)

    if eff_scene == "well_of_souls":
        item_base, extracted_choices = _extract_well_of_souls_from_ocr_lines(lines)
        pob_class = str(cfg.get("pob_class") or "") if (cfg is not None and hasattr(cfg, "get")) else ""
        pob_skill = str(cfg.get("pob_skill") or "") if (cfg is not None and hasattr(cfg, "get")) else ""
        scored = score_well_of_souls_choices(
            extracted_choices,
            item_base=item_base,
            item_category="",
            pob_class=pob_class,
            pob_skill=pob_skill,
        )
        return {
            "ok": True,
            "scene": "well_of_souls",
            "detected_scene": "well_of_souls",
            "selected_mode": selected_mode or "well_of_souls",
            "source": "winrt_local_fallback" if prefer_ai else "winrt_local",
            "source_label": (
                "⚠️ 游客 AI 识图已达上限 · 灵魂之井已降级离线 OCR 评分"
                if needs_login
                else f"🕯️ 灵魂之井离线 OCR 评分（识别 {len(scored['choices'])} 条 · {pob_class or '通用'}）"
            ),
            "needs_login": needs_login,
            "login_prompt": login_prompt,
            "feature_modules": flags,
            "screen_w": sw,
            "screen_h": sh,
            "item_name": "",
            "item_base": scored["item_base"],
            "item_category": scored["item_category"],
            "pob_class": pob_class,
            "pob_skill": pob_skill,
            "choices": scored["choices"],
            "best_market_idx": scored["best_market_idx"],
            "best_build_idx": scored["best_build_idx"],
            "evaluator": scored["evaluator"],
            "count": len(scored["choices"]),
            "drops": [],
            "total_divine": 0.0,
            "total_exalted": 0.0,
            "scanned_at": time.strftime("%H:%M:%S"),
        }

    snap = getattr(trade_client, "market_snap", None) or {}
    cp_ctx = _resolve_custom_price_context(cfg, snap, eff_realm)
    if hasattr(trade_client, "get_effective_rates"):
        try:
            d2e, _ = trade_client.get_effective_rates(is_cn=(eff_realm == "cn"))
        except Exception:
            d2e = cp_ctx["d2e"]
    else:
        d2e = cp_ctx["d2e"]

    lookup = _build_price_index(snap, realm=eff_realm, d2e=d2e, cfg=cfg)
    raw_drops: list[dict[str, Any]] = []

    for row in (lines or []):
        cleaned = _clean_ocr_cjk_spaces(row.get("text") or "")
        low = cleaned.translate(_OCR_TC_TO_SC).lower()
        nlow = _norm_ocr_key(cleaned)
        if len(nlow) < 2:
            continue
        hit_item = None
        for _, key, nkey, it in lookup:
            if len(nkey) >= 2 and (key in low or nkey in nlow):
                hit_item = it
                break
        if not hit_item:
            continue
        stack = _extract_stack_near_text(cleaned)
        unit_d = float(hit_item.get("divine") or 0.0)
        unit_e = float(hit_item.get("exalted") or (unit_d * d2e))
        tribute_cost = _extract_tribute_near_row(row, lines) if eff_scene == "ritual" else None
        raw_drops.append({
            "name_cn": hit_item.get("name_cn") or hit_item.get("name_en") or cleaned,
            "name_en": hit_item.get("name_en") or "",
            "category": hit_item.get("category") or "",
            "matched_text": cleaned,
            "stack": stack,
            "unit_divine": round(unit_d, 4),
            "unit_exalted": round(unit_e, 2),
            "total_divine": round(unit_d * stack, 3),
            "total_exalted": round(unit_e * stack, 1),
            "price_source": str(hit_item.get("price_source") or ""),
            "is_custom_price": bool(hit_item.get("is_custom_price") or hit_item.get("is_custom")),
            "_cpe_applied": bool(hit_item.get("_cpe_applied")),
            "tribute_cost": tribute_cost,
            "x": float(row.get("x") or 0.0),
            "y": float(row.get("y") or 0.0),
            "w": float(row.get("w") or 0.0),
            "h": float(row.get("h") or 0.0),
        })

    drops, tot_d, tot_e, custom_applied, eff_d2e = _apply_custom_prices_to_drops(
        raw_drops,
        trade_client,
        realm=eff_realm,
        scene=eff_scene,
        min_exalted=min_exalted,
    )
    scene_title_map = {
        "ritual": "🔥 祭祀贡品离线 OCR 扫价",
        "expedition": "⚓ 先祖秘藏离线 OCR 扫价",
        "ground": "离线本机 OCR 兜底识别" if prefer_ai else "本机 Windows OCR 识别",
    }
    cp_note = " · 已套用国服自定价" if custom_applied else ""
    src_lbl = (
        f"⚠️ 游客 5 次 AI 识图已用完（免费登录享 30 次/天）· 临时降级本地 OCR{cp_note}"
        if needs_login
        else f"{scene_title_map.get(eff_scene, '离线 OCR 识别')}{cp_note}"
    )

    return {
        "ok": True,
        "scene": eff_scene,
        "detected_scene": eff_scene,
        "selected_mode": selected_mode or eff_scene,
        "realm": eff_realm,
        "rate_d2e": eff_d2e,
        "custom_prices_applied": custom_applied,
        "feature_modules": flags,
        "source": "winrt_local_fallback" if prefer_ai else "winrt_local",
        "source_label": src_lbl,
        "needs_login": needs_login,
        "login_prompt": login_prompt,
        "screen_w": sw,
        "screen_h": sh,
        "count": len(drops),
        "total_divine": tot_d,
        "total_exalted": tot_e,
        "drops": drops[:40],
        "scanned_at": time.strftime("%H:%M:%S"),
    }


def scan_ground_drops(
    trade_client: Any,
    *,
    image_pil: Any = None,
    min_exalted: float = 0.5,
    prefer_ai: bool = True,
    scene_mode: str | None = None,
) -> dict[str, Any]:
    """一键多场景扫描（Alt+G：智能识别 / 地面掉落 / 祭祀祭坛 / 先祖秘藏 / 灵魂之井），100% 兼容旧版调用签名。"""
    if image_pil is None:
        raw_png, sw, sh = capture_screen_region_png(None)
        from PIL import Image
        image_pil = Image.open(io.BytesIO(raw_png)).convert("RGB")
    else:
        sw, sh = image_pil.width, image_pil.height

    cfg = getattr(trade_client, "cfg", None)
    realm = "cn" if str((cfg.get("realm") if (cfg is not None and hasattr(cfg, "get")) else None) or "global").strip().lower() == "cn" else "global"
    eff_mode, feat_flags = get_scan_scene_mode(cfg, explicit_mode=scene_mode)
    pob_class = str(cfg.get("pob_class") or "") if (cfg is not None and hasattr(cfg, "get")) else ""
    pob_skill = str(cfg.get("pob_skill") or "") if (cfg is not None and hasattr(cfg, "get")) else ""

    allow_scenes = ["ground"]
    if feat_flags.get("mod_ritual_expedition_scan", True):
        allow_scenes.extend(["ritual", "expedition"])
    if feat_flags.get("mod_well_of_souls", True):
        allow_scenes.append("well_of_souls")

    # 1) 默认主通道：多模态视觉 AI + 1.0 市价库核验 + 本机国服自定义物价覆写
    needs_login = False
    login_prompt = ""
    if prefer_ai and cfg is not None:
        try:
            compact_url = _pil_to_compressed_jpeg_data_url(image_pil, max_side=1280, quality=84)
            extra = {
                "build_class": pob_class,
                "build_skill": pob_skill,
                "allow_scenes": allow_scenes if eff_mode == "auto_scene" else None,
            }
            v_res = _call_server_vision_scan(
                eff_mode,
                compact_url,
                cfg,
                realm=realm,
                timeout=45.0,
                extra_payload=extra,
            )
            # 兼容尚未升级的旧服务端：若返回 400 不支持新模式，auto_scene/ground 自动回退 "ground"
            if isinstance(v_res, dict) and not v_res.get("ok") and v_res.get("status_code") == 400 and eff_mode == "auto_scene":
                v_res = _call_server_vision_scan("ground", compact_url, cfg, realm=realm, timeout=45.0)

            if isinstance(v_res, dict) and v_res.get("ok"):
                det_scene = str(v_res.get("detected_scene") or v_res.get("scene") or (eff_mode if eff_mode != "auto_scene" else "ground")).strip().lower()
                if det_scene not in ("ground", "ritual", "expedition", "well_of_souls"):
                    det_scene = "ground"
                if det_scene in ("ritual", "expedition") and not feat_flags.get("mod_ritual_expedition_scan", True):
                    det_scene = "ground"
                if det_scene == "well_of_souls" and not feat_flags.get("mod_well_of_souls", True):
                    det_scene = "ground"

                vq = v_res.get("vision_quota") or {}
                vq_txt = f" · 剩余 {vq['remaining_today']}/{vq['daily_limit']} 次" if "remaining_today" in vq else ""

                if det_scene == "well_of_souls":
                    scored = score_well_of_souls_choices(
                        v_res.get("choices") or [],
                        item_base=str(v_res.get("item_base") or ""),
                        item_category=str(v_res.get("item_category") or ""),
                        pob_class=pob_class,
                        pob_skill=pob_skill,
                    )
                    return {
                        "ok": True,
                        "scene": "well_of_souls",
                        "detected_scene": "well_of_souls",
                        "selected_mode": eff_mode,
                        "realm": realm,
                        "feature_modules": feat_flags,
                        "source": "ai_vision_db",
                        "source_label": (v_res.get("source_label") or f"🕯️ 灵魂之井 AI 识别（{len(scored['choices'])} 条）") + vq_txt,
                        "vision_quota": vq,
                        "screen_w": sw,
                        "screen_h": sh,
                        "item_name": str(v_res.get("item_name") or ""),
                        "item_base": scored["item_base"],
                        "item_category": scored["item_category"],
                        "pob_class": pob_class,
                        "pob_skill": pob_skill,
                        "choices": scored["choices"],
                        "best_market_idx": scored["best_market_idx"],
                        "best_build_idx": scored["best_build_idx"],
                        "evaluator": scored["evaluator"],
                        "count": len(scored["choices"]),
                        "drops": [],
                        "total_divine": 0.0,
                        "total_exalted": 0.0,
                        "scanned_at": v_res.get("scanned_at") or time.strftime("%H:%M:%S"),
                    }

                drops, tot_d, tot_e, custom_applied, eff_d2e = _apply_custom_prices_to_drops(
                    v_res.get("drops") or [],
                    trade_client,
                    realm=realm,
                    scene=det_scene,
                    min_exalted=min_exalted,
                )
                cp_badge = " · 已套用国服自定价" if (custom_applied and "自定价" not in str(v_res.get("source_label") or "")) else ""
                return {
                    "ok": True,
                    "scene": det_scene,
                    "detected_scene": det_scene,
                    "selected_mode": eff_mode,
                    "realm": realm,
                    "rate_d2e": eff_d2e,
                    "custom_prices_applied": bool(custom_applied or v_res.get("custom_prices_applied")),
                    "feature_modules": feat_flags,
                    "current_tribute": v_res.get("current_tribute"),
                    "vendor_name": str(v_res.get("vendor_name") or ""),
                    "source": "ai_vision_db",
                    "source_label": (v_res.get("source_label") or f"🤖 AI 视觉识别 + 1.0 市价库核验（命中 {len(drops)} 项）") + cp_badge + vq_txt,
                    "vision_quota": vq,
                    "screen_w": sw,
                    "screen_h": sh,
                    "count": len(drops),
                    "total_divine": tot_d,
                    "total_exalted": tot_e,
                    "drops": drops[:40],
                    "unmatched": v_res.get("unmatched") or [],
                    "scanned_at": v_res.get("scanned_at") or time.strftime("%H:%M:%S"),
                }
            if isinstance(v_res, dict) and v_res.get("needs_login"):
                needs_login = True
                login_prompt = str(v_res.get("error") or "")
        except Exception:
            pass

    # 2) 离线兜底通道：本机 Windows WinRT OCR（完整支持 ground / ritual / expedition / well_of_souls + 国服自定义物价）
    if not (getattr(trade_client, "market_snap", None) or {}).get("items") and hasattr(trade_client, "sync_market"):
        try:
            trade_client.sync_market(force=False)
        except Exception:
            pass

    ocr_res = _pil_to_ocr(image_pil, upscale_small=False)
    if not ocr_res.get("ok"):
        return {
            "ok": False,
            "scene": eff_mode if eff_mode != "auto_scene" else "ground",
            "selected_mode": eff_mode,
            "feature_modules": feat_flags,
            "error": ocr_res.get("error") or "画面识别失败（云端不可达且本机 OCR 异常）",
            "drops": [],
        }

    return match_offline_ocr_lines_for_scene(
        ocr_res.get("lines") or [],
        trade_client,
        scene=eff_mode,
        min_exalted=min_exalted,
        realm=realm,
        image_size=(sw, sh),
        selected_mode=eff_mode,
        feature_modules=feat_flags,
        needs_login=needs_login,
        login_prompt=login_prompt,
        prefer_ai=prefer_ai,
    )


def scan_image_for_drops(
    trade_client: Any,
    image_pil: Any,
    *,
    min_exalted: float = 0.5,
    prefer_ai: bool = True,
    scene_mode: str | None = None,
) -> dict[str, Any]:
    """便捷别名：对指定 PIL 截图执行多场景扫描（兼容外部/测试调用）。"""
    return scan_ground_drops(
        trade_client,
        image_pil=image_pil,
        min_exalted=min_exalted,
        prefer_ai=prefer_ai,
        scene_mode=scene_mode,
    )


def scan_stash_screenshot(
    trade_client: Any,
    *,
    image_pil: Any = None,
    tab_name: str = "AI 视觉扫描仓库页",
    prefer_ai: bool = True,
) -> dict[str, Any]:
    """轨道 B：私人仓库页（通货/预兆/碎片/倾倒页）多模态 AI 图标+堆叠数识别与 1.0 市价库核验，断网回退本机 OCR。"""
    if image_pil is None:
        raw_png, sw, sh = capture_screen_region_png(None)
        from PIL import Image
        full = Image.open(io.BytesIO(raw_png)).convert("RGB")
        # PoE2 仓库面板位于屏幕左侧 (~58% 宽度)，裁切放大聚焦槽位图标与堆叠数字
        image_pil = full.crop((0, 0, int(sw * 0.58), sh))

    realm = trade_client.cfg.get("realm") or "global"

    # 1) 默认主通道：视觉 AI 直接辨认仓库图标与角标数字 + 592 实时市价库核验
    if prefer_ai:
        try:
            compact_url = _pil_to_compressed_jpeg_data_url(image_pil, max_side=1280, quality=86)
            v_res = _call_server_vision_scan(
                "stash",
                compact_url,
                trade_client.cfg,
                realm=realm,
                tab_name=tab_name,
                timeout=55.0,
            )
            if isinstance(v_res, dict) and v_res.get("ok"):
                vq = v_res.get("vision_quota") or {}
                vq_txt = f" · 剩余 {vq['remaining_today']}/{vq['daily_limit']} 次" if "remaining_today" in vq else ""
                return {
                    "ok": True,
                    "tab_name": v_res.get("tab_name") or tab_name or "AI 视觉扫描仓库页",
                    "source": "ai_vision_db",
                    "source_label": (v_res.get("source_label") or "🤖 AI 视觉识别图标+堆叠数 & 1.0 市价库核验") + vq_txt,
                    "vision_quota": vq,
                    "detected_tab_type": v_res.get("detected_tab_type") or "",
                    "item_count": int(v_res.get("item_count") or len(v_res.get("items") or [])),
                    "total_divine": round(float(v_res.get("total_divine") or 0), 2),
                    "total_exalted": round(float(v_res.get("total_exalted") or 0), 1),
                    "items": list(v_res.get("items") or []),
                    "unmatched": v_res.get("unmatched") or [],
                    "scanned_at": v_res.get("scanned_at") or time.strftime("%Y-%m-%d %H:%M"),
                }
            if isinstance(v_res, dict) and v_res.get("needs_login"):
                return {
                    "ok": False,
                    "needs_login": True,
                    "error": str(v_res.get("error") or "今日游客 5 次免费 AI 视觉识图已用完，免费登录流放实验室账号即可解锁 30 次/天仓库图标识图！"),
                }
        except Exception:
            pass

    # 2) 离线兜底通道：本机 WinRT OCR（仅对带文字标签的截图有效）
    res = scan_ground_drops(trade_client, image_pil=image_pil, min_exalted=0.2, prefer_ai=False, scene_mode="ground")
    if not res.get("ok"):
        return res

    merged: dict[str, dict[str, Any]] = {}
    for d in res.get("drops") or []:
        k = d["name_cn"]
        if k not in merged:
            merged[k] = {
                "name": d["name_cn"],
                "name_cn": d["name_cn"],
                "name_en": d["name_en"],
                "stack": int(d["stack"]),
                "unit_divine": float(d["unit_divine"]),
                "total_divine": float(d["total_divine"]),
                "total_exalted": float(d["total_exalted"]),
                "source": "离线本机 OCR 兜底",
                "listed_price": "私人仓未标价",
                "alert": "",
            }
        else:
            merged[k]["stack"] += int(d["stack"])
            merged[k]["total_divine"] = round(merged[k]["total_divine"] + float(d["total_divine"]), 3)
            merged[k]["total_exalted"] = round(merged[k]["total_exalted"] + float(d["total_exalted"]), 1)

    items_list = sorted(merged.values(), key=lambda x: x["total_divine"], reverse=True)
    tot_d = round(sum(x["total_divine"] for x in items_list), 2)
    tot_e = round(sum(x["total_exalted"] for x in items_list), 1)
    return {
        "ok": True,
        "tab_name": tab_name or "离线扫描仓库页",
        "source": "visual_ocr",
        "source_label": "离线本机 OCR 兜底（联网可自动启用 AI 图标识图）",
        "item_count": len(items_list),
        "total_divine": tot_d,
        "total_exalted": tot_e,
        "items": items_list,
        "scanned_at": time.strftime("%Y-%m-%d %H:%M"),
    }
