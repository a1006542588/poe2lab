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

from config_store import APP_VERSION, ConfigStore, get_data_dir

CREATE_NO_WINDOW = 0x08000000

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
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    ctx = ssl.create_default_context()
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
    ctx = ssl.create_default_context()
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
    return re.sub(r"[\s''`\-·•_]+", "", str(s or "").strip().lower())


def _build_price_index(
    market_snap: dict[str, Any] | None,
    realm: str = "global",
    d2e: float = 0.0,
) -> list[tuple[str, str, str, dict[str, Any]]]:
    """构建按名称长度降序排列的实时市价检索表（含去符号归一化键），全面支持国服实盘口径。

    - realm == 'cn'：优先命中 `market_snap['cn_live']['prices_map']` 国服实盘价（含国服独有条目）；
      未命中且条目有 `divine > 0` 时按国服 `d2e`（传入 `d2e` > `cn_live.rates.divine_to_exalted` > `rates.divine_to_exalted`）重算 `exalted`。
    - realm == 'global'：使用国际服实时 `items` 与 `rates`。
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

    if float(d2e or 0.0) > 0:
        eff_d2e = float(d2e)
    elif active_realm == "cn":
        live_de = float(cn_rates.get("divine_to_exalted") or 0.0)
        eff_d2e = live_de if live_de > 10 else float(rates.get("divine_to_exalted") or 180.0)
    else:
        eff_d2e = float(rates.get("divine_to_exalted") or 150.0)
    eff_d2e = max(1.0, eff_d2e)

    if active_realm == "cn":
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

    entries: list[tuple[str, str, str, dict[str, Any]]] = []
    seen: set[str] = set()

    for it in items:
        if not isinstance(it, dict):
            continue
        eff_it = dict(it)
        if active_realm == "cn":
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

        if d_val <= 0 and e_val < 0.4:
            continue
        for k_field in ("name_cn", "name_en"):
            nm = str(eff_it.get(k_field) or "").strip()
            if not nm or len(nm) < 2:
                continue
            key = nm.lower()
            nkey = _norm_ocr_key(nm)
            if not nkey or nkey in seen:
                continue
            seen.add(nkey)
            entries.append((nm, key, nkey, eff_it))

    # 补充仅存在于 cn_live.prices_map 的国服实盘条目
    if active_realm == "cn" and cn_prices_map:
        for k_raw, rec in cn_prices_map.items():
            if not isinstance(rec, dict):
                continue
            d_val, e_val = _cn_rec_prices(rec)
            if d_val <= 0 and e_val < 0.4:
                continue
            eff_it = dict(rec)
            eff_it["name_cn"] = str(rec.get("name_cn") or k_raw or "").strip()
            eff_it["name_en"] = str(rec.get("name_en") or "").strip()
            eff_it["divine"] = d_val
            eff_it["exalted"] = e_val
            eff_it["price_source"] = "cn_live"
            for nm_raw in (str(k_raw or ""), eff_it["name_cn"], eff_it["name_en"]):
                nm = nm_raw.strip()
                if not nm or len(nm) < 2:
                    continue
                key = nm.lower()
                nkey = _norm_ocr_key(nm)
                if not nkey or nkey in seen:
                    continue
                seen.add(nkey)
                entries.append((nm, key, nkey, eff_it))

    entries.sort(key=lambda x: len(x[2]), reverse=True)
    return entries


def _build_market_lookup(trade_client: Any, realm: str = "", d2e: float = 0.0) -> list[tuple[str, str, str, dict[str, Any]]]:
    """构建按名称长度降序排列的实时市价检索表（自动按当前服区与国服实盘口径构建）。"""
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
    return _build_price_index(snap, realm=r, d2e=use_d2e)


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


def scan_ground_drops(
    trade_client: Any,
    *,
    image_pil: Any = None,
    min_exalted: float = 0.5,
    prefer_ai: bool = True,
) -> dict[str, Any]:
    """一键扫描当前游戏画面地面掉落标签（Alt+G）：默认多模态 AI 视觉 + 592 实时市价库核验，断网回退本机 OCR。"""
    if image_pil is None:
        raw_png, sw, sh = capture_screen_region_png(None)
        from PIL import Image
        image_pil = Image.open(io.BytesIO(raw_png)).convert("RGB")
    else:
        sw, sh = image_pil.width, image_pil.height

    realm = trade_client.cfg.get("realm") or "global"

    # 1) 默认主通道：视觉 AI 过滤血球/技能栏/聊天框，仅提取地面掉落并与 592 实时市价库逐条核对
    needs_login = False
    login_prompt = ""
    if prefer_ai:
        try:
            compact_url = _pil_to_compressed_jpeg_data_url(image_pil, max_side=1280, quality=84)
            v_res = _call_server_vision_scan("ground", compact_url, trade_client.cfg, realm=realm, timeout=45.0)
            if isinstance(v_res, dict) and v_res.get("ok"):
                drops = [
                    d for d in (v_res.get("drops") or [])
                    if float(d.get("total_exalted") or 0) >= min_exalted or float(d.get("total_divine") or 0) >= 0.01
                ]
                tot_d = round(sum(float(d.get("total_divine") or 0) for d in drops), 2)
                tot_e = round(sum(float(d.get("total_exalted") or 0) for d in drops), 1)
                vq = v_res.get("vision_quota") or {}
                vq_txt = f" · 剩余 {vq['remaining_today']}/{vq['daily_limit']} 次" if "remaining_today" in vq else ""
                return {
                    "ok": True,
                    "source": "ai_vision_db",
                    "source_label": (v_res.get("source_label") or f"🤖 AI 视觉识别 + 1.0 市价库核验（命中 {len(drops)} 项）") + vq_txt,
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

    # 2) 离线兜底通道：本机 Windows WinRT OCR
    if not (trade_client.market_snap or {}).get("items"):
        trade_client.sync_market(force=False)

    ocr_res = _pil_to_ocr(image_pil, upscale_small=False)
    if not ocr_res.get("ok"):
        return {"ok": False, "error": ocr_res.get("error") or "地面掉落识别失败（云端不可达且本机 OCR 异常）", "drops": []}

    snap = trade_client.market_snap or {}
    rates = snap.get("rates") or {}
    cn_rates = (snap.get("cn_live") or {}).get("rates") or {}
    if hasattr(trade_client, "get_effective_rates"):
        d2e, _ = trade_client.get_effective_rates(is_cn=(realm == "cn"))
    elif realm == "cn":
        live_de = float(cn_rates.get("divine_to_exalted") or 0.0)
        cfg_de = float(trade_client.cfg.get("cn_de_rate") or 0.0)
        d2e = live_de if live_de > 10 else (cfg_de if cfg_de > 10 else float(rates.get("divine_to_exalted") or 180.0))
    else:
        d2e = float(rates.get("divine_to_exalted") or 150.0)
    lookup = _build_price_index(snap, realm=realm, d2e=d2e)

    drops: list[dict[str, Any]] = []
    total_div = 0.0
    total_ex = 0.0

    for row in ocr_res.get("lines") or []:
        cleaned = _clean_ocr_cjk_spaces(row.get("text") or "")
        low = cleaned.lower()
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
        unit_d = float(hit_item.get("divine") or 0)
        unit_e = float(hit_item.get("exalted") or unit_d * d2e)
        tot_e = unit_e * stack
        tot_d = unit_d * stack if unit_d > 0 else (tot_e / max(1.0, d2e))
        if tot_e < min_exalted and tot_d < 0.01:
            continue

        tier = "t00" if tot_d >= 5.0 else ("t0" if tot_d >= 1.0 else ("t1" if tot_d >= 0.2 else ("t2" if tot_e >= 10 else "t3")))
        price_badge = f"{tot_d:.2f} D" if tot_d >= 0.2 else f"{tot_e:.0f} E"
        drops.append({
            "name_cn": hit_item.get("name_cn") or hit_item.get("name_en") or cleaned,
            "name_en": hit_item.get("name_en") or "",
            "matched_text": cleaned,
            "stack": stack,
            "unit_divine": round(unit_d, 4),
            "total_divine": round(tot_d, 3),
            "total_exalted": round(tot_e, 1),
            "price_badge": price_badge,
            "tier": tier,
            "x": row["x"],
            "y": row["y"],
            "w": row["w"],
            "h": row["h"],
        })
        total_div += tot_d
        total_ex += tot_e

    drops.sort(key=lambda d: d["total_divine"], reverse=True)
    return {
        "ok": True,
        "source": "winrt_local_fallback" if prefer_ai else "winrt_local",
        "source_label": ("⚠️ 游客 5 次 AI 识图已用完（免费登录享 30 次/天）· 临时降级本地 OCR" if needs_login else ("离线本机 OCR 兜底识别" if prefer_ai else "本机 Windows OCR 识别")),
        "needs_login": needs_login,
        "login_prompt": login_prompt,
        "screen_w": sw,
        "screen_h": sh,
        "count": len(drops),
        "total_divine": round(total_div, 2),
        "total_exalted": round(total_ex, 1),
        "drops": drops[:40],
        "scanned_at": time.strftime("%H:%M:%S"),
    }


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
    res = scan_ground_drops(trade_client, image_pil=image_pil, min_exalted=0.2, prefer_ai=False)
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
