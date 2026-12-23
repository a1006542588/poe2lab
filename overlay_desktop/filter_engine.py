"""流放实验室桌面悬浮助手 · 100% 离线 PoE2 1.0 专业掉落过滤编译、沙盒模拟与直装引擎。

零 Web 后端依赖（仅依赖 Python 标准库 + 本机内置 assets/filter_catalog.json + TradeClient 市价缓存）：
1. 完整支持 6 档实时市价分档、动态价值阈值、单品手动调档、积木式自定义规则（含穿透叠加 Continue）、
   未鉴定高阶装备（2–5 阶）、流派专属做装底材、4 套配色主题、6 档严格度与手工源码覆写。
2. 完整支持「显价补丁防冲突模式 (compat_price_patch)」：自动输出最长优先子串 BaseType（无 ==）
   并前置处理跨档位长名防误判（如「混沌石碎片」绝不误命中「混沌石」），完美兼容游戏内地面/炸坟显价！
3. 内置 PoE2 1.0 规则执行沙盒与逐行溯源器、官方 48 类/白名单实时纠错器、离线剪贴板装备解析器、
   客户端语言与显价补丁环境探测器，以及一键无 BOM 写盘 + 全量语音合成 + F6 `/reloaditemfilter` 热重载。
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import re
import struct
import subprocess
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from custom_price_engine import (
        DEFAULT_REALM_CUSTOM_PRICES,
        build_effective_market_items,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )
except ImportError:
    from overlay_desktop.custom_price_engine import (
        DEFAULT_REALM_CUSTOM_PRICES,
        build_effective_market_items,
        get_realm_custom_prices,
        resolve_effective_custom_rates,
        resolve_item_price_with_custom,
    )

CREATE_NO_WINDOW = 0x08000000

RARITY_RANK: dict[str, int] = {
    "normal": 1, "普通": 1,
    "magic": 2, "魔法": 2,
    "rare": 3, "稀有": 3,
    "unique": 4, "传奇": 4, "傳奇": 4,
}

RARITY_EN_TO_CN: dict[str, str] = {
    "Normal": "普通",
    "Magic": "魔法",
    "Rare": "稀有",
    "Unique": "传奇",
}

ACTION_EN_TO_CN: dict[str, str] = {
    "Show": "显示",
    "Hide": "隐藏",
    "Minimal": "极简",
}

POE1_OBSOLETE_KEYWORDS: dict[str, str] = {
    "LinkedSockets": "流放之路 2 已取消装备连孔机制，请改用插槽数量（Sockets）",
    "SocketGroup": "流放之路 2 无装备颜色连孔，请改用插槽数量（Sockets）",
    "ShaperItem": "旧版塑界者势力已移除，请删除此行",
    "ElderItem": "旧版裂界者势力已移除，请删除此行",
    "HasInfluence": "当前版本暂无此势力语法，请删除此行",
    "MapTier": "异界地图已更名为引路石，请改用引路石阶位（WaystoneTier）",
    "SynthesisedItem": "旧版追忆机制已移除，请删除此行",
    "Replica": "旧版仿品机制已移除，请删除此行",
}

BAD_EN_BASETYPE_AUTOFIX: dict[str, str] = {
    "Crimson Silver": "Sanguar Oil",
    "Crimson Copper": "Sanguar Resin",
    "Crimson Leather": "Sanguar Thread",
}

_QUOTED_OR_WORD_RE = re.compile(r'"([^"]+)"|(\S+)')
_PRICE_TAG_PREFIX_RE = re.compile(r"^(?:\[[^\[\]|]{1,32}\]\s*)")
_PRICE_TAG_SUFFIX_RE = re.compile(r"(?:\s*\[[^\[\]|]{1,32}\]|\s*=\s*[\d.]+\s*[DEC神崇]?)$")
_AUDIO_EXT_RE = re.compile(r"\.(wav|mp3|ogg)$", re.I)
_FLAT_UPLOAD_SOUND_RE = re.compile(r"^poe2lab_s_[a-z0-9_]{1,28}_[0-9a-f]{4}\.(wav|mp3|ogg)$")
_FLAT_VOICE_SOUND_RE = re.compile(r"^poe2lab_v_[a-z0-9_]{1,34}\.wav$")

POE1_SOUND_AUTOFIX: dict[str, str] = {
    "ShMirror": "6",
    "ShDivine": "1",
    "ShExalted": "2",
    "ShChaos": "1",
    "ShAlchemy": "2",
    "ShVaal": "2",
    "ShFusing": "2",
    "ShGeneral": "3",
    "ShBlessed": "2",
    "ShRegal": "2",
    "ShOrb": "2",
}


def _fnv1a_4hex(text: str) -> str:
    h = 0x811C9DC5
    for b in str(text or "").encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h & 0xFFFF:04x}"


def make_safe_uploaded_sound_filename(raw_name: str) -> str:
    """将任意上传音频名规整为纯 ASCII 扁平根目录安全名 poe2lab_s_<slug>_<4hex>.<ext>（总长 <= 48，绝不截断扩展名）。"""
    base = str(raw_name or "").strip().replace('"', "").replace("\\", "/").rsplit("/", 1)[-1]
    if not base:
        return ""
    m_ext = _AUDIO_EXT_RE.search(base)
    if not m_ext:
        return ""
    ext = "." + m_ext.group(1).lower()
    low_base = base[:-len(ext)] + ext
    if len(low_base) <= 48 and _FLAT_UPLOAD_SOUND_RE.match(low_base):
        return low_base
    stem = base[:-len(ext)]
    slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_") or "clip"
    h4 = _fnv1a_4hex(base)
    max_slug = max(4, 48 - len("poe2lab_s_") - 1 - 4 - len(ext))
    slug = slug[:max_slug].rstrip("_") or "clip"
    return f"poe2lab_s_{slug}_{h4}{ext}"


def make_voice_filename(kind: str, key: str) -> str:
    safe = re.sub(r"[^a-z0-9_]+", "_", str(key or "").lower()).strip("_")
    if kind == "tier":
        return f"poe2lab_v_tier_{(safe or 't0')[:24]}.wav"
    if kind == "item":
        return f"poe2lab_v_item_{(safe or 'drop')[:22]}.wav"
    if kind == "rule":
        return f"poe2lab_v_rule_{(safe or 'r1')[:24]}.wav"
    return f"poe2lab_v_{(safe or 'custom')[:26]}.wav"


def is_auto_price_voice_path(path: str) -> bool:
    s = str(path or "").strip().replace("\\", "/")
    return bool(re.match(r"^(?:poe2lab_voice/|poe2lab_v_)(?:tier_|item_)", s, re.I))


def migrate_audio_path(raw_path: str) -> str:
    """自动迁移旧版 poe2lab_voice/、poe2lab_sounds/ 路径为 PoE2 根目录扁平文件名；保留第三方相对音频路径绝不覆盖！"""
    raw = str(raw_path or "").strip().replace('"', "")
    if not raw:
        return ""
    norm = raw.replace("\\", "/")
    low = norm.lower()
    if low.startswith("poe2lab_voice/"):
        tail = norm.split("/", 1)[1]
        if tail.lower().endswith(".wav"):
            stem = tail[:-4]
            if stem.lower().startswith("custom_"):
                return make_voice_filename("custom", stem[7:])
            if stem.lower().startswith("tier_"):
                return make_voice_filename("tier", stem[5:])
            if stem.lower().startswith("item_"):
                return make_voice_filename("item", stem[5:])
            if stem.lower().startswith("rule_"):
                return make_voice_filename("rule", stem[5:])
            return make_voice_filename("custom", stem)
    if low.startswith("poe2lab_sounds/"):
        tail = norm.split("/", 1)[1]
        return make_safe_uploaded_sound_filename(tail) or tail
    base = norm.rsplit("/", 1)[-1]
    if _FLAT_VOICE_SOUND_RE.match(base) or _FLAT_UPLOAD_SOUND_RE.match(base):
        return base
    # 第三方过滤器自带的相对音频路径（如 "音效\\神圣.mp3" / "剑心音效/剥离石.mp3" / "sound.wav"）：原样保留！
    return raw


def scale_alert_sound_spec(sound_spec: str, sound_volume: int = 260) -> str:
    raw = str(sound_spec or "").strip()
    if not raw:
        return ""
    parts = raw.split()
    sid = parts[0]
    if sid in POE1_SOUND_AUTOFIX:
        sid = POE1_SOUND_AUTOFIX[sid]
    if not sid.isdigit():
        return ""
    sid_n = max(1, min(16, int(sid)))
    base_vol = 260
    if len(parts) >= 2 and parts[1].isdigit():
        base_vol = max(0, min(300, int(parts[1])))
    gvol = max(0, min(300, int(sound_volume)))
    if gvol == 0 or base_vol == 0:
        scaled = 0
    else:
        scaled = max(1, min(300, int(round(base_vol * (gvol / 260.0)))))
    return f"{sid_n} {scaled}"


def is_valid_pcm_wav(wav_path: Path, min_bytes: int = 2001, min_peak: int = 201) -> bool:
    """严格校验 WAV 文件 > 2000 字节且 16-bit PCM 峰值振幅 > 200（拦截 46 字节静音 WAV 覆写！）。"""
    try:
        if not wav_path.is_file() or wav_path.stat().st_size < min_bytes:
            return False
        with wave.open(str(wav_path), "rb") as wf:
            if wf.getsampwidth() != 2 or wf.getnframes() < 200:
                return False
            data = wf.readframes(wf.getnframes())
        if len(data) < 400:
            return False
        n_samples = len(data) // 2
        step = max(1, n_samples // 4000)
        for i in range(0, n_samples, step):
            sample = struct.unpack_from("<h", data, i * 2)[0]
            if abs(sample) >= min_peak:
                return True
        return False
    except Exception:
        return False


def build_hardened_tts_ps_code(jobs_file: Path) -> str:
    """构造三级中文 TTS 合成 PowerShell 脚本：SAPI5 44.1kHz PCM -> WinRT OneCore 中文 -> 静音熔断（绝不用英文语音覆写）。"""
    jf_esc = str(jobs_file).replace("'", "''")
    return (
        "$ErrorActionPreference = 'Stop'; "
        "function Test-ValidPcmWav([string]$p) { "
        "  if (-not (Test-Path -LiteralPath $p)) { return $false }; "
        "  $fi = Get-Item -LiteralPath $p -ErrorAction SilentlyContinue; "
        "  if (-not $fi -or $fi.Length -le 2000) { return $false }; "
        "  $bytes = [System.IO.File]::ReadAllBytes($p); "
        "  if ($bytes.Length -le 2000 -or $bytes[0] -ne 82 -or $bytes[1] -ne 73 -or $bytes[8] -ne 87 -or $bytes[9] -ne 65) { return $false }; "
        "  $pos = 12; $ds = -1; $dl = 0; "
        "  while ($pos + 8 -le $bytes.Length) { "
        "    $sz = [BitConverter]::ToInt32($bytes, $pos + 4); "
        "    if ($bytes[$pos] -eq 100 -and $bytes[$pos+1] -eq 97 -and $bytes[$pos+2] -eq 116 -and $bytes[$pos+3] -eq 97) { $ds = $pos + 8; $dl = [Math]::Min($sz, $bytes.Length - $ds); break }; "
        "    if ($sz -lt 0) { break }; "
        "    $pos += 8 + $sz + ($sz % 2); "
        "  }; "
        "  if ($ds -lt 0 -or $dl -lt 400) { return $false }; "
        "  $step = [Math]::Max(2, [int]([Math]::Floor($dl / 4000)) * 2); "
        "  for ($i = $ds; $i + 1 -lt $ds + $dl; $i += $step) { if ([Math]::Abs([int][BitConverter]::ToInt16($bytes, $i)) -gt 200) { return $true } }; "
        "  return $false; "
        "}; "
        f"$jobs = @(Get-Content -LiteralPath '{jf_esc}' -Raw -Encoding UTF8 | ConvertFrom-Json); "
        "$okCnt = 0; $engine = 'none'; "
        "try { "
        "  Add-Type -AssemblyName System.Speech; "
        "  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "  $zh = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh*' } | Select-Object -First 1; "
        "  if ($zh) { "
        "    $s.SelectVoice($zh.VoiceInfo.Name); $s.Rate = 1; $s.Volume = 100; "
        "    $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(44100, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono); "
        "    foreach ($j in $jobs) { "
        "      $tmp = \"$($j.path).tmp.wav\"; "
        "      try { $s.SetOutputToWaveFile($tmp, $fmt); $s.Speak([string]$j.text) } finally { $s.SetOutputToNull() }; "
        "      if (Test-ValidPcmWav $tmp) { Move-Item -LiteralPath $tmp -Destination $j.path -Force; $okCnt++ } elseif (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }; "
        "    }; "
        "    if ($okCnt -gt 0) { $engine = 'sapi5' }; "
        "  }; "
        "  $s.Dispose(); "
        "} catch {}; "
        "if ($okCnt -eq 0) { "
        "  try { "
        "    Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
        "    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
        "    function Await-RT($op, $rt) { $t = $asTask.MakeGenericMethod($rt).Invoke($null, @($op)); $t.Wait(); return $t.Result }; "
        "    [void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
        "    [void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
        "    [void][Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType=WindowsRuntime]; "
        "    $allRt = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -like 'zh*' }; "
        "    $rtV = $allRt | Where-Object { $_.DisplayName -match 'Xiaoxiao|Kangkang|Yaoyao|Huihui' } | Select-Object -First 1; "
        "    if (-not $rtV) { $rtV = $allRt | Select-Object -First 1 }; "
        "    if ($rtV) { "
        "      $rs = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; $rs.Voice = $rtV; "
        "      foreach ($j in $jobs) { "
        "        $tmp = \"$($j.path).tmp.wav\"; "
        "        try { "
        "          $st = Await-RT ($rs.SynthesizeTextToStreamAsync([string]$j.text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]); "
        "          $sz = [uint32]$st.Size; $rd = New-Object Windows.Storage.Streams.DataReader($st.GetInputStreamAt(0)); "
        "          [void](Await-RT ($rd.LoadAsync($sz)) ([uint32])); "
        "          $buf = New-Object byte[] $sz; $rd.ReadBytes($buf); [System.IO.File]::WriteAllBytes($tmp, $buf); "
        "          $rd.Dispose(); $st.Dispose(); "
        "          if (Test-ValidPcmWav $tmp) { Move-Item -LiteralPath $tmp -Destination $j.path -Force; $okCnt++ } elseif (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }; "
        "        } catch { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } }; "
        "      }; "
        "      if ($okCnt -gt 0) { $engine = 'winrt' }; "
        "      $rs.Dispose(); "
        "    }; "
        "  } catch {}; "
        "}; "
        "Write-Output \"$engine`:$okCnt\""
    )

_CATALOG_CACHE: dict[str, Any] | None = None


def _locate_catalog_path() -> Path:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "filter_catalog.json")
    here = Path(__file__).resolve().parent
    candidates.append(here / "assets" / "filter_catalog.json")
    for p in candidates:
        if p.is_file():
            return p
    return candidates[-1]


def _norm_en_key(s: str) -> str:
    return re.sub(r"['’`]+", "", str(s or "").strip().lower())


_CN_LIVE_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("神圣石", "神聖石", "Divine Orb"),
    ("崇高石", "Exalted Orb"),
    ("混沌石", "Chaos Orb"),
    ("无效石", "無效石", "剥离石", "剝離石", "Orb of Annulment"),
    ("机会石", "機會石", "Orb of Chance"),
    ("瓦尔宝珠", "瓦爾寶珠", "瓦尔石", "瓦爾石", "Vaal Orb"),
    ("点金石", "點金石", "Orb of Alchemy"),
    ("富豪石", "Regal Orb"),
    ("卡兰德的魔镜", "卡蘭德的魔鏡", "Mirror of Kalandra"),
    ("破溃宝珠", "破裂宝珠", "破裂寶珠", "Fracturing Orb"),
    ("辛格拉的发辫", "希内库拉的发丝", "Hinekora's Lock"),
    ("完美工匠石", "完美工匠宝珠", "Perfect Jeweller's Orb"),
    ("高等工匠石", "高级工匠石", "高级工匠宝珠", "Greater Jeweller's Orb"),
    ("低等工匠石", "低级工匠石", "低级工匠宝珠", "Lesser Jeweller's Orb"),
    ("巧匠石", "工匠石", "Artificer's Orb"),
    ("宝石匠的棱镜", "寶石匠的稜鏡", "Gemcutter's Prism"),
    ("猎首", "獵首", "Headhunter"),
)

_CN_TW_TO_SC = str.maketrans(
    "神聖崇高混沌點金富豪瓦爾寶珠鏡無效剝離機會破潰破裂獵首寶石匠稜鏡",
    "神圣崇高混沌点金富豪瓦尔宝珠镜无效剥离机会破溃破裂猎首宝石匠棱镜",
)


def _cn_norm_key(s: str) -> str:
    t = str(s or "").strip().translate(_CN_TW_TO_SC).lower()
    return re.sub(r"[\s'’`\-·•_()（）\[\]【】]+", "", t)


def load_filter_catalog() -> dict[str, Any]:
    """懒加载静态离线词库 assets/filter_catalog.json（含 70 官方双语类别、3170+ 底材与双语白名单）。"""
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None:
        return _CATALOG_CACHE
    p = _locate_catalog_path()
    raw = json.loads(p.read_text(encoding="utf-8"))

    classes_list = list(raw.get("classes") or [])
    en_to_cn_cls = {c["en"]: c["cn"] for c in classes_list if c.get("en") and c.get("cn")}
    cn_to_en_cls = {c["cn"]: c["en"] for c in classes_list if c.get("en") and c.get("cn")}
    valid_cls_en = frozenset(set(en_to_cn_cls.keys()) | set(raw.get("en_valid_classes") or []))
    valid_cls_cn = frozenset(set(en_to_cn_cls.values()) | set(raw.get("cn_valid_classes") or []))
    valid_cls_en_low = frozenset(c.lower() for c in valid_cls_en)
    valid_cls_cn_low = frozenset(c.lower() for c in valid_cls_cn)
    en_to_cn_cls_low = {k.lower(): v for k, v in en_to_cn_cls.items()}
    cn_to_en_cls_low = {k.lower(): v for k, v in cn_to_en_cls.items()}

    en_dat = frozenset(raw.get("en_dat_basetypes") or [])
    cn_qq = frozenset(raw.get("cn_qq_basetypes") or [])
    en_dat_low = frozenset(x.lower() for x in en_dat)
    cn_qq_low = frozenset(x.lower() for x in cn_qq)
    en_to_cn_qq = dict(raw.get("en_to_cn_qq") or {})
    cn_to_en_qq = {v: k for k, v in en_to_cn_qq.items() if v}
    en_norm_map: dict[str, str] = {}
    for e in en_dat:
        en_norm_map.setdefault(_norm_en_key(e), e)

    bad_en_autofix = dict(BAD_EN_BASETYPE_AUTOFIX)
    bad_en_autofix.update(dict(raw.get("bad_en_autofix") or {}))
    bad_en_autofix_low = {k.lower(): v for k, v in bad_en_autofix.items()}
    bad_cn_autofix = dict(raw.get("bad_cn_autofix") or {})
    bad_cn_autofix.setdefault("赤红之银", "血兽油脂")
    bad_cn_autofix.setdefault("赤红之铜", "血兽树脂")
    bad_cn_autofix.setdefault("赤红之革", "血兽丝线")

    _CATALOG_CACHE = {
        "version": str(raw.get("version") or "1.0.0c"),
        "classes": classes_list,
        "en_to_cn_cls": en_to_cn_cls,
        "cn_to_en_cls": cn_to_en_cls,
        "en_to_cn_cls_low": en_to_cn_cls_low,
        "cn_to_en_cls_low": cn_to_en_cls_low,
        "valid_cls_en": valid_cls_en,
        "valid_cls_cn": valid_cls_cn,
        "valid_cls_en_low": valid_cls_en_low,
        "valid_cls_cn_low": valid_cls_cn_low,
        "en_dat": en_dat,
        "cn_qq": cn_qq,
        "en_dat_low": en_dat_low,
        "cn_qq_low": cn_qq_low,
        "en_to_cn_qq": en_to_cn_qq,
        "cn_to_en_qq": cn_to_en_qq,
        "en_norm_map": en_norm_map,
        "bad_cn_autofix": bad_cn_autofix,
        "bad_en_autofix": bad_en_autofix,
        "bad_en_autofix_low": bad_en_autofix_low,
        "bases": list(raw.get("bases") or []),
        "default_sandbox_drops": list(raw.get("default_sandbox_drops") or []),
        "themes": dict(raw.get("themes") or {}),
        "strictness_presets": list(raw.get("strictness_presets") or []),
        "build_archetypes": dict(raw.get("build_archetypes") or {}),
        "builtin_sounds": list(raw.get("builtin_sounds") or []),
    }
    return _CATALOG_CACHE


def _quote_list(names: list[str], *, longest_first: bool = False) -> str:
    seen: list[str] = []
    for n in names:
        s = str(n or "").strip().replace('"', "")
        if s and s not in seen:
            seen.append(s)
    if longest_first:
        seen.sort(key=lambda x: (-len(x), x))
    return " ".join(f'"{x}"' for x in seen)


def _basetype_cond(names: list[str], compat_price_patch: bool = False) -> str:
    if compat_price_patch:
        return f"BaseType {_quote_list(names, longest_first=True)}"
    return f"BaseType == {_quote_list(names)}"


def _split_shadowed_longer_names(higher_names: list[str], lower_names: list[str]) -> tuple[list[str], list[str]]:
    higher_clean = [h for h in higher_names if h]
    shadowed: list[str] = []
    remaining: list[str] = []
    for nm in lower_names:
        if any(h != nm and h in nm for h in higher_clean):
            shadowed.append(nm)
        else:
            remaining.append(nm)
    shadowed.sort(key=lambda x: (-len(x), x))
    return shadowed, remaining


def _resolve_basetype(en_name: str, lang: str, cat: dict[str, Any]) -> str:
    en_raw = str(en_name or "").strip()
    if not en_raw:
        return ""
    en_dat: frozenset[str] = cat["en_dat"]
    cn_qq: frozenset[str] = cat["cn_qq"]
    en_to_cn_qq: dict[str, str] = cat["en_to_cn_qq"]
    en_norm_map: dict[str, str] = cat["en_norm_map"]

    exact_en = en_raw if (not en_dat or en_raw in en_dat) else en_norm_map.get(_norm_en_key(en_raw), "")
    if not exact_en:
        return ""
    if lang != "cn_zh":
        return exact_en
    cn = en_to_cn_qq.get(exact_en, "")
    if cn and (not cn_qq or cn in cn_qq):
        return cn
    return ""


def _filter_valid_basetypes(names: list[str], lang: str, cat: dict[str, Any], exact_only: bool = True) -> list[str]:
    valid_set: frozenset[str] = cat["cn_qq"] if lang == "cn_zh" else cat["en_dat"]
    out: list[str] = []
    seen: set[str] = set()
    for n in names:
        s = str(n or "").strip().replace('"', "")
        if not s or s in seen:
            continue
        if lang == "cn_zh" and re.search(r"[A-Za-z]", s):
            continue
        if lang != "cn_zh" and re.search(r"[\u4e00-\u9fa5]", s):
            continue
        if valid_set:
            if s in valid_set:
                seen.add(s)
                out.append(s)
            elif not exact_only and any(s in v for v in valid_set):
                seen.add(s)
                out.append(s)
        else:
            seen.add(s)
            out.append(s)
    return out


def _class_cond(en_classes: list[str], lang: str, cat: dict[str, Any], strict: bool = True) -> str:
    valid_en = [c for c in en_classes if c in cat["valid_cls_en"]]
    if not valid_en:
        valid_en = en_classes
    op = "Class ==" if strict else "Class"
    if lang == "cn_zh":
        cn_list = [cat["en_to_cn_cls"][c] for c in valid_en if c in cat["en_to_cn_cls"]]
        return f"{op} {_quote_list(cn_list)}"
    return f"{op} {_quote_list(valid_en)}"


FONT_SIZE_PRESETS: dict[str, dict[str, Any]] = {
    "standard": {
        "preset": "standard",
        "label": "标准原尺寸",
        "offset": 0,
        "min_show_size": 26,
        "high_min_size": 40,
    },
    "comfort": {
        "preset": "comfort",
        "label": "舒适加大",
        "offset": 4,
        "min_show_size": 36,
        "high_min_size": 43,
    },
    "elder": {
        "preset": "elder",
        "label": "老人护眼超大框",
        "offset": 8,
        "min_show_size": 42,
        "high_min_size": 45,
    },
}

_HIGH_TIER_STYLE_KEYS: frozenset[str] = frozenset({
    "t00", "t0", "t1", "unique_hi", "waystone_hi", "gem", "unid_hi", "build_base",
})


def _normalize_font_size_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """规整掉落框体字号缩放配置（兼容顶层 font_size_cfg 与 unid_tier_rules._font_size_cfg）。"""
    raw: dict[str, Any] | None = None
    if isinstance(cfg, dict):
        if isinstance(cfg.get("font_size_cfg"), dict):
            raw = cfg["font_size_cfg"]
        elif isinstance(cfg.get("unid_tier_rules"), dict) and isinstance(cfg["unid_tier_rules"].get("_font_size_cfg"), dict):
            raw = cfg["unid_tier_rules"]["_font_size_cfg"]
        elif any(k in cfg for k in ("preset", "offset", "min_show_size", "high_min_size")):
            raw = cfg

    std = FONT_SIZE_PRESETS["standard"]
    if not isinstance(raw, dict) or not raw:
        return {
            "preset": "standard",
            "label": std["label"],
            "offset": std["offset"],
            "min_show_size": std["min_show_size"],
            "high_min_size": std["high_min_size"],
            "active": False,
        }

    preset_raw = str(raw.get("preset") or "standard").strip().lower()
    base_preset = FONT_SIZE_PRESETS.get(preset_raw, std)

    def _clamp_int(val: Any, default_v: int, lo: int, hi: int) -> int:
        if val is None or val == "":
            return default_v
        try:
            return max(lo, min(hi, int(round(float(val)))))
        except Exception:
            return default_v

    offset = _clamp_int(raw.get("offset"), int(base_preset["offset"]), -6, 12)
    min_show = _clamp_int(raw.get("min_show_size"), int(base_preset["min_show_size"]), 18, 45)
    high_min = _clamp_int(raw.get("high_min_size"), int(base_preset["high_min_size"]), 34, 45)

    is_std_vals = (offset == std["offset"] and min_show == std["min_show_size"] and high_min == std["high_min_size"])
    if is_std_vals:
        preset = "standard"
        label = std["label"]
        active = False
    elif (
        offset == FONT_SIZE_PRESETS["comfort"]["offset"]
        and min_show == FONT_SIZE_PRESETS["comfort"]["min_show_size"]
        and high_min == FONT_SIZE_PRESETS["comfort"]["high_min_size"]
    ):
        preset = "comfort"
        label = FONT_SIZE_PRESETS["comfort"]["label"]
        active = True
    elif (
        offset == FONT_SIZE_PRESETS["elder"]["offset"]
        and min_show == FONT_SIZE_PRESETS["elder"]["min_show_size"]
        and high_min == FONT_SIZE_PRESETS["elder"]["high_min_size"]
    ):
        preset = "elder"
        label = FONT_SIZE_PRESETS["elder"]["label"]
        active = True
    else:
        preset = "custom"
        label = "自定义尺寸"
        active = True

    return {
        "preset": preset,
        "label": label,
        "offset": offset,
        "min_show_size": min_show,
        "high_min_size": high_min,
        "active": active,
    }


def _format_font_size_summary(fs_cfg: dict[str, Any]) -> str:
    if not isinstance(fs_cfg, dict) or not fs_cfg.get("active"):
        return "标准原尺寸（默认）"
    off = int(fs_cfg.get("offset") or 0)
    off_s = f"+{off}" if off > 0 else str(off)
    lbl = str(fs_cfg.get("label") or "自定义尺寸")
    return f"{lbl}（偏移 {off_s} · 小件保底 {int(fs_cfg['min_show_size'])} · 大货保底 {int(fs_cfg['high_min_size'])}）"


def _apply_font_size_scale(
    style: dict[str, Any] | None,
    *,
    action: str = "Show",
    high_tier: bool = False,
    fs_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按用户自定义框体大小配置缩放 Show/Minimal 块的 SetFontSize（绝不放大 Hide 块，严格钳制在 18..45）。"""
    out = dict(style or {})
    if action not in ("Show", "Minimal"):
        return out
    if not isinstance(fs_cfg, dict) or not fs_cfg.get("active"):
        return out
    raw_sz = out.get("size")
    try:
        base_sz = int(raw_sz) if raw_sz not in (None, "") else 32
    except Exception:
        base_sz = 32
    offset = int(fs_cfg.get("offset") or 0)
    min_show = int(fs_cfg.get("min_show_size") or 26)
    high_min = int(fs_cfg.get("high_min_size") or 40)
    scaled = base_sz + offset
    floor_sz = max(min_show, high_min) if high_tier else min_show
    out["size"] = max(18, min(45, max(scaled, floor_sz)))
    return out


def apply_font_size_scale_to_filter_text(
    raw_text: str,
    font_size_cfg: dict[str, Any] | None,
) -> tuple[str, int]:
    """将自定义掉落框体大小安全应用到任意外部/本地 .filter 文本（仅调整 Show/Minimal 块，绝不放大 Hide 块）。"""
    fs_cfg = _normalize_font_size_cfg(font_size_cfg)
    if not fs_cfg.get("active"):
        return raw_text, 0
    lines = (raw_text or "").replace("\r\n", "\n").split("\n")
    out_lines: list[str] = []
    block_buf: list[str] = []
    block_action = ""
    modified_blocks = 0

    def _flush_block():
        nonlocal block_buf, block_action, modified_blocks
        if not block_buf:
            return
        if block_action not in ("Show", "Minimal"):
            out_lines.extend(block_buf)
            block_buf = []
            block_action = ""
            return
        font_line_idx = -1
        cur_size = 32
        high_tier = False
        continue_idx = -1
        last_code_idx = 0
        for i, ln in enumerate(block_buf):
            code_part = ln.split("#", 1)[0].strip()
            if not code_part:
                continue
            if i > 0:
                last_code_idx = i
            parts = code_part.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            if head == "SetFontSize":
                toks = rest.split()
                if toks and toks[0].lstrip("-").isdigit():
                    cur_size = int(toks[0])
                    font_line_idx = i
                    if cur_size >= 40:
                        high_tier = True
            elif head == "MinimapIcon" and rest.startswith("0 "):
                high_tier = True
            elif head == "PlayEffect" and rest.split()[:1] in (["Red"], ["Yellow"], ["Pink"]):
                high_tier = True
            elif head in ("PlayAlertSound", "PlayAlertSoundPositional") and rest.split()[:1] in (["6"], ["1"]):
                high_tier = True
            elif head == "Continue":
                continue_idx = i

        target_sz = _apply_font_size_scale(
            {"size": cur_size},
            action=block_action,
            high_tier=high_tier,
            fs_cfg=fs_cfg,
        )["size"]
        if font_line_idx >= 0:
            orig_ln = block_buf[font_line_idx]
            code_p, sep, cmt_p = orig_ln.partition("#")
            indent = orig_ln[: len(orig_ln) - len(orig_ln.lstrip())] or "    "
            tail = f"  #{cmt_p}" if sep else ""
            if target_sz != cur_size:
                block_buf[font_line_idx] = f"{indent}SetFontSize {target_sz}{tail}"
                modified_blocks += 1
        elif last_code_idx > 0:
            ins_at = continue_idx if continue_idx > 0 else (last_code_idx + 1)
            block_buf.insert(ins_at, f"    SetFontSize {target_sz}")
            modified_blocks += 1
        out_lines.extend(block_buf)
        block_buf = []
        block_action = ""

    for ln in lines:
        code_part = ln.split("#", 1)[0].strip()
        head = code_part.split(None, 1)[0] if code_part else ""
        if head in ("Show", "Hide", "Minimal"):
            _flush_block()
            block_action = head
            block_buf = [ln]
        elif block_action:
            if not ln.strip():
                _flush_block()
                out_lines.append(ln)
            else:
                block_buf.append(ln)
        else:
            out_lines.append(ln)
    _flush_block()
    return "\n".join(out_lines), modified_blocks


def _emit_style_lines(
    st: dict[str, Any],
    custom_sound: str = "",
    sound_volume: int = 260,
    *,
    action: str = "Show",
    high_tier: bool = False,
    fs_cfg: dict[str, Any] | None = None,
    disable_drop_sound: bool = True,
) -> list[str]:
    eff_st = _apply_font_size_scale(st, action=action, high_tier=high_tier, fs_cfg=fs_cfg)
    lines: list[str] = []
    if eff_st.get("size") is not None and str(eff_st.get("size")).strip() != "":
        lines.append(f"    SetFontSize {max(18, min(45, int(eff_st['size'])))}")
    if eff_st.get("text"):
        lines.append(f"    SetTextColor {eff_st['text']}")
    if eff_st.get("border"):
        lines.append(f"    SetBorderColor {eff_st['border']}")
    if eff_st.get("bg"):
        lines.append(f"    SetBackgroundColor {eff_st['bg']}")
    if eff_st.get("beam"):
        lines.append(f"    PlayEffect {eff_st['beam']}")
    if eff_st.get("icon"):
        lines.append(f"    MinimapIcon {eff_st['icon']}")
    vol = max(0, min(300, int(sound_volume)))
    scaled_builtin = scale_alert_sound_spec(str(eff_st.get("sound") or ""), vol)
    safe_custom = migrate_audio_path(custom_sound) if custom_sound else ""
    if safe_custom:
        if disable_drop_sound:
            lines.append("    DisableDropSound")
        fallback_builtin = scaled_builtin or f"1 {vol}"
        lines.append(f"    PlayAlertSound {fallback_builtin}")
        lines.append(f'    CustomAlertSoundOptional "{safe_custom}" {vol}')
    elif scaled_builtin:
        lines.append(f"    PlayAlertSound {scaled_builtin}")
    return lines


def _format_rule_block(
    action: str,
    comment: str,
    conditions: list[str],
    style: dict[str, Any],
    custom_sound: str = "",
    sound_volume: int = 260,
    continue_flow: bool = False,
    fs_cfg: dict[str, Any] | None = None,
    high_tier: bool = False,
) -> str:
    out = [f"# {comment}"] if comment else []
    out.append(action)
    for c in conditions:
        out.append(f"    {c}")
    out.extend(_emit_style_lines(
        style,
        custom_sound=custom_sound,
        sound_volume=sound_volume,
        action=action,
        high_tier=high_tier,
        fs_cfg=fs_cfg,
    ))
    if continue_flow:
        out.append("    Continue")
    return "\n".join(out)


def _parse_tokens(rest: str) -> tuple[str, list[str]]:
    s = (rest or "").strip()
    op = ""
    for cand in ("==", ">=", "<=", "!=", "=", ">", "<"):
        if s.startswith(cand) and (len(s) == len(cand) or s[len(cand)] in (" ", '"') or s[len(cand)].isdigit()):
            op = cand
            s = s[len(cand):].strip()
            break
    vals = [m.group(1) if m.group(1) is not None else m.group(2) for m in _QUOTED_OR_WORD_RE.finditer(s)]
    return op, vals


def _cmp_num(actual: int, op: str, target: int) -> bool:
    if op in ("", "=", "=="):
        return actual == target
    if op == "!=":
        return actual != target
    if op == ">=":
        return actual >= target
    if op == "<=":
        return actual <= target
    if op == ">":
        return actual > target
    if op == "<":
        return actual < target
    return False


def _match_str_list(actual: str, op: str, targets: list[str]) -> bool:
    act = (actual or "").strip().lower()
    if not targets:
        return False
    if op == "==":
        return any(act == t.strip().lower() for t in targets)
    if op == "!=":
        return all(act != t.strip().lower() for t in targets)
    return any(t.strip().lower() in act for t in targets)


def _synth_chime_wav_bytes(tier: str = "t1") -> bytes:
    sr = 44100
    chords = {
        "t00": [(523.25, 0.0, 0.55), (659.25, 0.06, 0.55), (783.99, 0.12, 0.6), (1046.5, 0.18, 0.72)],
        "t0": [(523.25, 0.0, 0.42), (659.25, 0.07, 0.45), (1046.5, 0.14, 0.55)],
        "t1": [(587.33, 0.0, 0.30), (880.0, 0.08, 0.40)],
        "t2": [(493.88, 0.0, 0.22), (659.25, 0.06, 0.25)],
    }
    notes = chords.get(tier, chords["t1"])
    dur = max(t + d for _, t, d in notes) + 0.05
    n_samples = int(sr * dur)
    pcm = [0.0] * n_samples
    for freq, start_t, ndur in notes:
        i0 = int(start_t * sr)
        i1 = min(n_samples, int((start_t + ndur) * sr))
        span = max(1, i1 - i0)
        for i in range(i0, i1):
            t = (i - i0) / sr
            env = min(1.0, t / 0.015) * math.exp(-3.8 * ((i - i0) / span))
            pcm[i] += 0.34 * env * (math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for sample in pcm:
            val = max(-32767, min(32767, int(sample * 30000)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class OfflineFilterEngine:
    """桌面端 100% 离线专业掉落过滤核心引擎。"""

    def __init__(self, cfg: Any = None, trade_client: Any = None, patch_manager: Any = None):
        self.cfg = cfg
        self.trade_client = trade_client
        self.patch_manager = patch_manager
        self.cat = load_filter_catalog()

    def _get_market_snap(self, market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
        if isinstance(market_snap, dict) and market_snap.get("items"):
            return market_snap
        if self.trade_client is not None:
            ms = getattr(self.trade_client, "market_snap", None)
            if isinstance(ms, dict) and ms.get("items"):
                return ms
        # 兜底读取本机磁盘缓存 market_cache.json
        try:
            from config_store import MARKET_CACHE_PATH

            if MARKET_CACHE_PATH.is_file():
                cached = json.loads(MARKET_CACHE_PATH.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and cached.get("items"):
                    return cached
        except Exception:
            pass
        return {
            "league": "Conquerors of Wraeclast",
            "league_cn": "1.0 瓦尔克拉斯征服者",
            "rates": {"divine_to_exalted": 180.0, "divine_to_chaos": 60.0},
            "items": [],
        }

    def _resolve_build_bases(
        self,
        archetype_id: str = "",
        class_name: str = "",
        custom_bases: list[str] | None = None,
        lang: str = "global_en",
    ) -> list[dict[str, Any]]:
        cat = self.cat
        archetypes = cat["build_archetypes"]
        picked_arch = archetypes.get(archetype_id)
        if not picked_arch and class_name:
            for spec in archetypes.values():
                if any(c in class_name for c in (spec.get("classes") or [])):
                    picked_arch = spec
                    break

        results: list[dict[str, Any]] = []
        seen_en: set[str] = set()

        custom_set = {str(s).strip() for s in (custom_bases or []) if str(s or "").strip()}
        if custom_set:
            for b in cat["bases"]:
                n_cn = b["name_cn"]
                n_en = b["name_en"]
                if n_cn in custom_set or n_en in custom_set:
                    en_ok = _resolve_basetype(n_en, "global_en", cat)
                    cn_ok = _resolve_basetype(n_en, "cn_zh", cat)
                    if en_ok and en_ok not in seen_en and (lang != "cn_zh" or cn_ok):
                        seen_en.add(en_ok)
                        results.append({
                            "name_cn": cn_ok or n_cn or en_ok,
                            "name_en": en_ok,
                            "category": b["category"],
                            "req_level": int(b.get("req_level") or 0),
                        })

        if picked_arch:
            target_cats = list(picked_arch.get("cats") or [])
            attr_pref = str(picked_arch.get("attr") or "any")
            by_cat: dict[str, list[dict[str, Any]]] = {}
            for b in cat["bases"]:
                bcat = b["category"]
                en_raw = b["name_en"]
                if bcat not in target_cats or not en_raw or en_raw.upper().startswith("DNT"):
                    continue
                if not _resolve_basetype(en_raw, lang, cat):
                    continue
                if bcat in ("头盔", "护甲", "手套", "鞋子"):
                    bucket = str(b.get("attr") or "any")
                    if attr_pref == "dex" and bucket not in ("dex", "dex_int", "str_dex"):
                        continue
                    if attr_pref == "int" and bucket not in ("int", "dex_int", "str_int"):
                        continue
                    if attr_pref == "str" and bucket not in ("str", "str_dex", "str_int"):
                        continue
                    if attr_pref == "dex_int" and bucket not in ("dex", "int", "dex_int"):
                        continue
                    if attr_pref == "str_dex" and bucket not in ("str", "dex", "str_dex"):
                        continue
                    if attr_pref == "str_int" and bucket not in ("str", "int", "str_int"):
                        continue
                by_cat.setdefault(bcat, []).append(b)
            for bcat in target_cats:
                cands = sorted(by_cat.get(bcat, []), key=lambda x: (int(x.get("req_level") or 0), x["name_en"]), reverse=True)
                for b in cands[:3]:
                    en_ok = _resolve_basetype(b["name_en"], "global_en", cat)
                    cn_ok = _resolve_basetype(b["name_en"], "cn_zh", cat)
                    if en_ok and en_ok not in seen_en and (lang != "cn_zh" or cn_ok):
                        seen_en.add(en_ok)
                        results.append({
                            "name_cn": cn_ok or b["name_cn"] or en_ok,
                            "name_en": en_ok,
                            "category": bcat,
                            "req_level": int(b.get("req_level") or 0),
                        })
        return results

    def _resolve_realm_custom_prices(
        self,
        filter_cfg: dict[str, Any] | None = None,
        realm: str = "cn",
        custom_prices_raw: Any = None,
    ) -> tuple[dict[str, Any], float, float]:
        r = "cn" if str(realm or "cn").strip().lower() in ("cn", "cn_zh") else "global"
        raw_cp = custom_prices_raw
        if raw_cp is None and isinstance(filter_cfg, dict):
            if filter_cfg.get("user_custom_prices") is not None:
                raw_cp = filter_cfg.get("user_custom_prices")
            elif filter_cfg.get("custom_prices") is not None:
                raw_cp = filter_cfg.get("custom_prices")
        if raw_cp is not None:
            realm_cp = get_realm_custom_prices(raw_cp, r)
        elif self.cfg is not None:
            realm_cp = get_realm_custom_prices(self.cfg, r)
        else:
            realm_cp = DEFAULT_REALM_CUSTOM_PRICES(enabled=(r == "cn"))

        legacy_cn_de = 0.0
        legacy_cn_mult = 1.0
        if r == "cn" and self.cfg is not None:
            try:
                legacy_cn_de = float(self.cfg.get("cn_de_rate") or 0.0)
            except Exception:
                legacy_cn_de = 0.0
            try:
                legacy_cn_mult = max(0.05, float(self.cfg.get("cn_mult") or 1.0))
            except Exception:
                legacy_cn_mult = 1.0
        return realm_cp, legacy_cn_de, legacy_cn_mult

    def _resolve_custom_item_basetype(
        self,
        en_name: str,
        cn_name: str,
        lang: str,
        cat: dict[str, Any],
    ) -> str:
        """解析用户自定义单品对应的合法游戏 BaseType（支持英文/简体/别名自动映射，严禁输出非法基底破坏游戏过滤加载）。"""
        en_s = str(en_name or "").strip()
        cn_s = str(cn_name or "").strip()
        if en_s:
            nm = _resolve_basetype(en_s, lang, cat)
            if nm:
                return nm
        if cn_s:
            fixed_cn = cat["bad_cn_autofix"].get(cn_s, cn_s)
            if lang == "cn_zh":
                if not cat["cn_qq"] or fixed_cn in cat["cn_qq"]:
                    return fixed_cn
                en_g = cat["cn_to_en_qq"].get(fixed_cn, "")
                if en_g:
                    nm = _resolve_basetype(en_g, lang, cat)
                    if nm:
                        return nm
            else:
                en_g = cat["cn_to_en_qq"].get(fixed_cn, fixed_cn)
                nm = _resolve_basetype(en_g, lang, cat)
                if nm:
                    return nm
        return ""

    def _build_cn_price_context(
        self,
        snap: dict[str, Any] | None,
        *,
        custom_prices_raw: Any = None,
    ) -> dict[str, Any]:
        """从国际服实时行情与自定义物价/汇率构造国服物价上下文（国服暂无官方通货接口，统一参考国际服 30 分钟实时行情并优先应用用户自定义）。"""
        s = snap or {}
        rates = s.get("rates") or {}
        intl_d2e = max(1.0, float(rates.get("divine_to_exalted") or 180.0))
        intl_d2c = max(1.0, float(rates.get("divine_to_chaos") or 60.0))
        raw_cn_live = s.get("cn_live") if isinstance(s.get("cn_live"), dict) else {}
        cn_live_full = int(raw_cn_live.get("item_count") or len(raw_cn_live.get("items") or [])) >= 50
        cn_live = raw_cn_live if cn_live_full else {}

        realm_cp, legacy_cn_de, legacy_cn_mult = self._resolve_realm_custom_prices(
            None, "cn", custom_prices_raw=custom_prices_raw
        )

        alias_expand: dict[str, tuple[str, ...]] = {}
        for grp in _CN_LIVE_ALIAS_GROUPS:
            for gname in grp:
                alias_expand[_cn_norm_key(gname)] = grp

        cn_prices_map: dict[str, dict[str, Any]] = {}
        cn_by_norm: dict[str, dict[str, Any]] = {}

        def _register_cn_rec(rec: dict[str, Any], extra_key: str = ""):
            cand_keys = [
                extra_key,
                str(rec.get("name_cn") or ""),
                str(rec.get("name_en") or ""),
                str(rec.get("name") or ""),
            ]
            for ck in cand_keys:
                cks = ck.strip()
                if not cks:
                    continue
                cn_prices_map.setdefault(cks, rec)
                cn_prices_map.setdefault(cks.lower(), rec)
                nk = _cn_norm_key(cks)
                if nk:
                    cn_by_norm.setdefault(nk, rec)
                    for al in alias_expand.get(nk, ()):
                        cn_prices_map.setdefault(al, rec)
                        cn_prices_map.setdefault(al.lower(), rec)
                        cn_by_norm.setdefault(_cn_norm_key(al), rec)

        raw_pmap = cn_live.get("prices_map")
        if isinstance(raw_pmap, dict):
            for k_raw, v_rec in raw_pmap.items():
                if isinstance(v_rec, dict):
                    _register_cn_rec(v_rec, str(k_raw or ""))
        for ci in (cn_live.get("items") or []):
            if isinstance(ci, dict):
                _register_cn_rec(ci)

        eff_d2e, eff_d2c, is_custom_rate = resolve_effective_custom_rates(
            intl_d2e, intl_d2c, realm_cp, legacy_cn_de=legacy_cn_de
        )

        cn_live_rates = cn_live.get("rates") if isinstance(cn_live.get("rates"), dict) else {}
        if is_custom_rate:
            cn_d2e = max(1.0, float(eff_d2e))
            cn_d2c = max(1.0, float(eff_d2c))
        else:
            cn_d2e = float(cn_live_rates.get("divine_to_exalted") or 0.0)
            if cn_d2e <= 0:
                div_rec = cn_by_norm.get(_cn_norm_key("Divine Orb"))
                if isinstance(div_rec, dict) and float(div_rec.get("exalted") or 0.0) > 0:
                    cn_d2e = float(div_rec["exalted"])
            if cn_d2e <= 0:
                cn_d2e = intl_d2e
            cn_d2e = max(1.0, cn_d2e)

            cn_d2c = float(cn_live_rates.get("divine_to_chaos") or 0.0)
            if cn_d2c <= 0:
                ch_rec = cn_by_norm.get(_cn_norm_key("Chaos Orb"))
                if isinstance(ch_rec, dict):
                    ch_ex = float(ch_rec.get("exalted") or 0.0)
                    ch_div = float(ch_rec.get("divine") or 0.0)
                    if ch_ex > 0:
                        cn_d2c = cn_d2e / ch_ex
                    elif ch_div > 0:
                        cn_d2c = 1.0 / ch_div
            if cn_d2c <= 0:
                cn_d2c = intl_d2c
            cn_d2c = max(1.0, cn_d2c)

        has_custom_any = bool(
            is_custom_rate
            or (
                realm_cp.get("enabled")
                and (
                    realm_cp.get("items")
                    or realm_cp.get("category_mults")
                    or abs(float(realm_cp.get("global_mult", 1.0)) - 1.0) > 1e-6
                )
            )
            or abs(legacy_cn_mult - 1.0) > 1e-6
        )

        cn_available = bool(cn_live.get("available") or cn_prices_map or has_custom_any)
        cn_updated_at = str(cn_live.get("updated_at") or cn_live.get("updated_at_iso") or "")

        return {
            "cn_d2e": round(cn_d2e, 2),
            "cn_d2c": round(cn_d2c, 2),
            "intl_d2e": intl_d2e,
            "intl_d2c": intl_d2c,
            "available": cn_available,
            "updated_at": cn_updated_at,
            "cn_prices_map": cn_prices_map,
            "cn_by_norm": cn_by_norm,
            "realm_cp": realm_cp,
            "legacy_cn_de": legacy_cn_de,
            "legacy_cn_mult": legacy_cn_mult,
            "is_custom_rate": is_custom_rate,
            "has_custom": has_custom_any,
            "cn_rates": {
                "divine_to_exalted": round(cn_d2e, 2),
                "divine_to_chaos": round(cn_d2c, 2),
                "available": cn_available,
                "live_count": int(cn_live.get("item_count") or len(cn_live.get("items") or [])) if cn_live_full else 0,
                "provider": str(cn_live.get("provider") or "") if cn_live_full else "",
                "is_custom": has_custom_any,
                "updated_at": cn_updated_at,
            },
        }

    def _resolve_cn_item_price(
        self,
        en_name: str,
        cn_name: str,
        raw_div: float,
        raw_ex: float,
        cn_ctx: dict[str, Any],
        category: str = "",
    ) -> tuple[float, float, str]:
        cn_d2e = max(1.0, float(cn_ctx.get("cn_d2e") or 180.0))
        cn_d2c = max(1.0, float(cn_ctx.get("cn_d2c") or 60.0))
        intl_d2e = max(1.0, float(cn_ctx.get("intl_d2e") or 180.0))
        intl_d2c = max(1.0, float(cn_ctx.get("intl_d2c") or 60.0))
        realm_cp = cn_ctx.get("realm_cp")
        if isinstance(realm_cp, dict):
            cp_res = resolve_item_price_with_custom(
                en_name,
                cn_name,
                category,
                raw_div,
                raw_ex,
                intl_de=intl_d2e,
                intl_dc=intl_d2c,
                realm_cp=realm_cp,
                legacy_cn_de=float(cn_ctx.get("legacy_cn_de") or 0.0),
                legacy_cn_mult=float(cn_ctx.get("legacy_cn_mult") or 1.0),
            )
            if cp_res.get("is_custom"):
                if cp_res.get("suppressed"):
                    return 0.0, 0.0, "custom_suppressed"
                return round(float(cp_res["divine"]), 4), round(float(cp_res["exalted"]), 2), str(cp_res["source"])

        cn_prices_map = cn_ctx.get("cn_prices_map") or {}
        cn_by_norm = cn_ctx.get("cn_by_norm") or {}

        hit = None
        for nm in (cn_name, en_name):
            s = str(nm or "").strip()
            if not s:
                continue
            hit = cn_prices_map.get(s) or cn_prices_map.get(s.lower()) or cn_by_norm.get(_cn_norm_key(s))
            if isinstance(hit, dict):
                break

        if isinstance(hit, dict):
            live_d = float(hit.get("divine") or 0.0)
            live_e = float(hit.get("exalted") or 0.0)
            live_c = float(hit.get("chaos") or 0.0)
            if live_d <= 0 and live_e > 0:
                live_d = live_e / cn_d2e
            elif live_d <= 0 and live_c > 0:
                live_d = live_c / cn_d2c
            if live_e <= 0 and live_d > 0:
                live_e = live_d * cn_d2e
            elif live_e <= 0 and live_c > 0:
                live_e = live_c * (cn_d2e / cn_d2c)
            if en_name == "Divine Orb":
                live_d = 1.0
                if live_e <= 0:
                    live_e = cn_d2e
            elif en_name == "Exalted Orb":
                live_e = 1.0
                if live_d <= 0:
                    live_d = 1.0 / cn_d2e
            return round(live_d, 4), round(live_e, 2), "cn_live"

        if en_name == "Divine Orb":
            return 1.0, round(cn_d2e, 2), "cn_scaled"
        if en_name == "Exalted Orb":
            return round(1.0 / cn_d2e, 4), 1.0, "cn_scaled"

        d_val = float(raw_div or 0.0)
        e_val = float(raw_ex or 0.0)
        if d_val <= 0 and e_val > 0:
            d_val = e_val / intl_d2e
        cn_e = d_val * cn_d2e if d_val > 0 else e_val * (cn_d2e / intl_d2e)
        return round(d_val, 4), round(cn_e, 2), "cn_scaled"

    def get_catalog(self, market_snap: dict[str, Any] | None = None, realm: str = "") -> dict[str, Any]:
        """返回与网页端 filter_pro.js 100% 同构的离线专业过滤目录 + 当前市价物品（含国服真实口径）+ 本机环境检测。"""
        cat = self.cat
        snap = self._get_market_snap(market_snap)
        items = snap.get("items") or []
        rates = snap.get("rates") or {"divine_to_exalted": 180.0, "divine_to_chaos": 60.0}
        cn_ctx = self._build_cn_price_context(snap)
        global_cp, _, _ = self._resolve_realm_custom_prices(None, "global")
        intl_d2e_cat = max(1.0, float(rates.get("divine_to_exalted") or 180.0))
        intl_d2c_cat = max(1.0, float(rates.get("divine_to_chaos") or 60.0))
        is_cn_req = str(realm or "").strip().lower() in ("cn", "cn_zh")

        seen_en: set[str] = set()
        market_all: list[dict[str, Any]] = []
        t0, t1, t2, t3 = [], [], [], []

        def _add_item(en_raw: str, cn_raw: str, icat: str, div_v: float, ex_v: float):
            en_ok = _resolve_basetype(en_raw, "global_en", cat)
            if not en_ok or en_ok in seen_en:
                return
            seen_en.add(en_ok)
            cn_ok = _resolve_basetype(en_ok, "cn_zh", cat)
            cn_disp = cn_ok or (cn_raw or en_ok).strip()
            div_cn, ex_cn, cn_src = self._resolve_cn_item_price(en_ok, cn_disp, div_v, ex_v, cn_ctx, category=icat)
            div_gl, ex_gl = float(div_v), float(ex_v)
            gl_suppressed = False
            if global_cp.get("enabled"):
                gl_res = resolve_item_price_with_custom(
                    en_ok, cn_disp, icat, div_v, ex_v,
                    intl_de=intl_d2e_cat, intl_dc=intl_d2c_cat, realm_cp=global_cp,
                )
                div_gl = float(gl_res["divine"])
                ex_gl = float(gl_res["exalted"])
                gl_suppressed = bool(gl_res["suppressed"])
            eff_d = div_cn if is_cn_req else div_gl
            eff_e = ex_cn if is_cn_req else ex_gl
            eff_suppressed = (cn_src == "custom_suppressed") if is_cn_req else gl_suppressed
            if eff_suppressed:
                tier = "t3"
            elif eff_d >= 5.0 or en_ok in ("Mirror of Kalandra", "Hinekora's Lock"):
                tier = "t00"
            elif eff_d >= 0.95 or en_ok in ("Divine Orb", "Perfect Jeweller's Orb"):
                tier = "t0"
            elif eff_d >= 0.20 or en_ok in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
                tier = "t1"
            elif eff_e >= 10.0 or en_ok in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
                tier = "t2"
            else:
                tier = "t3"
            row = {
                "name_en": en_ok,
                "name_cn": cn_disp,
                "cn_valid": bool(cn_ok),
                "category": icat or "通货",
                "divine": round(float(div_gl), 4),
                "exalted": round(float(ex_gl), 2),
                "divine_cn": div_cn,
                "exalted_cn": ex_cn,
                "cn_price_source": cn_src,
                "default_tier": tier,
            }
            market_all.append(row)
            if tier in ("t00", "t0"):
                t0.append(row)
            elif tier == "t1":
                t1.append(row)
            elif tier == "t2":
                t2.append(row)
            else:
                t3.append(row)

        # 优先载入实时市价快照，确保核心通货/熔炉印记/碑牌价格不被静态兜底覆盖（排除传奇暗金与带等级括号未雕刻宝石）
        for it in items:
            en = str(it.get("name_en") or "").strip()
            api_t = str(it.get("api_type") or "")
            cat_s = str(it.get("category") or "")
            if (
                not en
                or api_t.startswith("Unique")
                or cat_s.startswith("传奇")
                or cat_s == "未雕刻宝石"
                or "(" in en
                or "（" in str(it.get("name_cn") or "")
            ):
                continue
            _add_item(
                en,
                str(it.get("name_cn") or ""),
                cat_s or "通货",
                float(it.get("divine") or 0.0),
                float(it.get("exalted") or 0.0),
            )

        # 补齐用户自定义物价中的未收录合法基底单品
        active_cat_cp = cn_ctx.get("realm_cp") if is_cn_req else global_cp
        if isinstance(active_cat_cp, dict) and active_cat_cp.get("enabled") and active_cat_cp.get("items"):
            for k_raw, entry in (active_cat_cp.get("items") or {}).items():
                if not isinstance(entry, dict):
                    continue
                en_c = str(entry.get("name_en") or "").strip()
                cn_c = str(entry.get("name_cn") or "").strip()
                en_resolved = self._resolve_custom_item_basetype(en_c, cn_c or str(k_raw), "global_en", cat)
                if en_resolved:
                    _add_item(en_resolved, cn_c or en_resolved, str(entry.get("category") or "自定义物价"), 0.0, 0.0)

        # 保底核心高价通货（仅补齐快照中缺失项，确保断网冷启动看板也完整丰富）
        d2e_fb = float(rates.get("divine_to_exalted") or 180.0)
        _add_item("Mirror of Kalandra", "卡兰德的魔镜", "通货", 1200.0, 1200.0 * d2e_fb)
        _add_item("Hinekora's Lock", "辛格拉的发辫", "通货", 28.0, 28.0 * d2e_fb)
        _add_item("Divine Orb", "神圣石", "通货", 1.0, d2e_fb)
        _add_item("Perfect Jeweller's Orb", "完美工匠石", "通货", 1.15, 1.15 * d2e_fb)
        _add_item("Fracturing Orb", "破溃宝珠", "通货", 0.65, 0.65 * d2e_fb)
        _add_item("Orb of Annulment", "剥离石", "通货", 0.35, 0.35 * d2e_fb)
        _add_item("Greater Jeweller's Orb", "高等工匠石", "通货", 0.25, 0.25 * d2e_fb)
        _add_item("Chaos Orb", "混沌石", "通货", 0.22, 0.22 * d2e_fb)
        _add_item("Exalted Orb", "崇高石", "通货", round(1.0 / max(1.0, d2e_fb), 4), 1.0)
        _add_item("Orb of Alchemy", "点金石", "通货", 0.004, 0.7)
        _add_item("Regal Orb", "富豪石", "通货", 0.005, 0.9)
        _add_item("Vaal Orb", "瓦尔宝珠", "通货", 0.012, 2.2)
        _add_item("Gemcutter's Prism", "宝石匠的棱镜", "通货", 0.08, 14.0)
        _add_item("Artificer's Orb", "巧匠石", "通货", 0.01, 1.8)
        _add_item("Lesser Jeweller's Orb", "低等工匠石", "通货", 0.01, 1.8)
        _add_item("Orb of Chance", "机会石", "通货", 0.20, 36.0)
        _add_item("Orb of Transmutation", "蜕变石", "通货", 0.0005, 0.1)
        _add_item("Orb of Augmentation", "增幅石", "通货", 0.0005, 0.1)
        _add_item("Blacksmith's Whetstone", "磨刀石", "通货", 0.002, 0.35)
        _add_item("Armourer's Scrap", "护甲片", "通货", 0.002, 0.35)

        if is_cn_req:
            market_all.sort(key=lambda x: (-x["divine_cn"], -x["exalted_cn"], x["name_en"]))
        else:
            market_all.sort(key=lambda x: (-x["divine"], -x["exalted"], x["name_en"]))
        themes_payload = {
            k: {
                "name": v["name"],
                "desc": v["desc"],
                "palette": {pk: pv for pk, pv in v.items() if isinstance(pv, dict)},
            }
            for k, v in cat["themes"].items()
        }
        sort_d_key = "divine_cn" if is_cn_req else "divine"
        sort_e_key = "exalted_cn" if is_cn_req else "exalted"
        return {
            "ok": True,
            "offline": True,
            "league": snap.get("league", "Conquerors of Wraeclast"),
            "league_cn": snap.get("league_cn", "1.0 瓦尔克拉斯征服者"),
            "market_updated_at": snap.get("updated_at_iso", ""),
            "rates": rates,
            "cn_rates": cn_ctx["cn_rates"],
            "market_tiers": {
                "t0_count": len(t0),
                "t1_count": len(t1),
                "t2_count": len(t2),
                "t3_count": len(t3),
                "t0_top": sorted(t0, key=lambda x: -x[sort_d_key])[:16],
                "t1_top": sorted(t1, key=lambda x: -x[sort_d_key])[:20],
                "t2_top": sorted(t2, key=lambda x: -x[sort_e_key])[:16],
            },
            "market_all": market_all,
            "valid_classes": cat["classes"],
            "builtin_sounds": cat["builtin_sounds"],
            "sandbox_defaults": cat["default_sandbox_drops"],
            "strictness_presets": cat["strictness_presets"],
            "themes": themes_payload,
            "build_archetypes": {
                k: {"label": v["label"], "cats": v["cats"], "attr": v["attr"]}
                for k, v in cat["build_archetypes"].items()
            },
            "bases_count": len(cat["bases"]),
            "bases": cat["bases"],
            "env": self.detect_client_filter_env(),
            "installed_filters": self.list_installed_filters(),
        }

    def compile_rule_conditions(
        self,
        rule: dict[str, Any],
        lang: str = "global_en",
        compat_price_patch: bool = False,
    ) -> list[str]:
        cat = self.cat
        out: list[str] = []
        b = rule.get("builder")
        if isinstance(b, dict) and b:
            classes = [str(c).strip() for c in (b.get("classes") or []) if str(c).strip()]
            if classes:
                mapped_cls: list[str] = []
                for c in classes:
                    if lang == "cn_zh":
                        cn_c = cat["en_to_cn_cls"].get(c, c)
                        if cn_c in cat["valid_cls_cn"]:
                            mapped_cls.append(cn_c)
                    else:
                        en_c = cat["cn_to_en_cls"].get(c, c)
                        if en_c in cat["valid_cls_en"]:
                            mapped_cls.append(en_c)
                if mapped_cls:
                    out.append(f"Class == {_quote_list(mapped_cls)}")

            basetypes = [str(x).strip() for x in (b.get("basetypes") or []) if str(x).strip()]
            if basetypes:
                use_exact = bool(b.get("basetype_exact", True)) and not compat_price_patch
                resolved_bt: list[str] = []
                autofix = cat["bad_cn_autofix"]
                cn_to_en = cat["cn_to_en_qq"]
                for bt in basetypes:
                    fixed_bt = autofix.get(bt, bt)
                    if lang == "cn_zh":
                        cand = _resolve_basetype(fixed_bt, "cn_zh", cat) or fixed_bt
                        ok_l = _filter_valid_basetypes([cand], "cn_zh", cat, exact_only=use_exact)
                        if ok_l:
                            resolved_bt.append(ok_l[0])
                    else:
                        en_guess = cn_to_en.get(fixed_bt, fixed_bt)
                        cand = _resolve_basetype(en_guess, "global_en", cat) or en_guess
                        ok_l = _filter_valid_basetypes([cand], "global_en", cat, exact_only=use_exact)
                        if ok_l:
                            resolved_bt.append(ok_l[0])
                if resolved_bt:
                    if use_exact:
                        out.append(f"BaseType == {_quote_list(resolved_bt)}")
                    else:
                        out.append(f"BaseType {_quote_list(resolved_bt, longest_first=True)}")

            if b.get("rarity"):
                op = b.get("rarity_op") if b.get("rarity_op") in ("==", "<=", ">=", "<", ">", "=") else "=="
                r_val = str(b["rarity"]).strip()
                if r_val in ("Normal", "Magic", "Rare", "Unique"):
                    out.append(f"Rarity {op} {r_val}")

            num_specs = [
                ("ItemLevel", "ilvl_op", "ilvl", 1, 100),
                ("AreaLevel", "area_op", "area", 1, 100),
                ("WaystoneTier", "waystone_op", "waystone", 1, 16),
                ("UnidentifiedItemTier", "unid_tier_op", "unid_tier", 1, 5),
                ("Sockets", "sockets_op", "sockets", 0, 6),
                ("Quality", "quality_op", "quality", 0, 30),
                ("StackSize", "stack_op", "stack", 1, 100000),
            ]
            for kw, op_k, val_k, lo, hi in num_specs:
                val = b.get(val_k)
                if val not in (None, "", 0) or (val == 0 and val_k == "sockets" and b.get(op_k)):
                    try:
                        n = max(lo, min(hi, int(val)))
                        op = b.get(op_k) if b.get(op_k) in (">=", "<=", "==", ">", "<", "=") else ">="
                        out.append(f"{kw} {op} {n}")
                    except Exception:
                        pass

            if b.get("corrupted") in ("True", "False", True, False):
                c_str = "True" if str(b["corrupted"]).lower() == "true" else "False"
                out.append(f"Corrupted {c_str}")

            mods = [str(m).strip().replace('"', "") for m in (b.get("explicit_mods") or []) if str(m).strip()]
            if mods:
                out.append(f"HasExplicitMod {_quote_list(mods)}")

        for c in (rule.get("conditions") or []):
            cs = str(c).strip()
            if not cs:
                continue
            if compat_price_patch and re.match(r"^BaseType\s+==\s+", cs):
                _, bt_vals = _parse_tokens(cs[len("BaseType"):].strip())
                if bt_vals:
                    cs = f"BaseType {_quote_list(bt_vals, longest_first=True)}"
            if cs not in out:
                out.append(cs)
        return out

    def compile_filter(self, filter_cfg: dict[str, Any], market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
        """100% 离线编译完整 PoE2 1.0 专业掉落过滤器，并返回实时预览、沙盒模拟与白名单校验结果。"""
        cat = self.cat
        cfg = dict(filter_cfg or {})
        strictness = max(0, min(5, int(cfg.get("strictness", 2))))
        lang = "cn_zh" if cfg.get("server_lang") == "cn_zh" else "global_en"
        themes = cat["themes"]
        theme_id = cfg.get("theme") if cfg.get("theme") in themes else "sanctum_gold"
        theme = themes[theme_id]
        strict_presets = cat["strictness_presets"]

        use_live_market = bool(cfg.get("use_live_market", True))
        min_waystone_tier = max(1, min(16, int(cfg.get("min_waystone_tier", 1 if strictness <= 1 else (5 if strictness == 2 else (11 if strictness == 3 else 14))))))
        min_skill_gem_lvl = max(1, min(20, int(cfg.get("min_skill_gem_level", 1 if strictness <= 1 else (14 if strictness == 2 else (18 if strictness == 3 else 19))))))
        min_base_ilvl = max(1, min(86, int(cfg.get("min_base_ilvl", 78 if strictness <= 2 else 82))))
        min_gold = max(0, int(cfg.get("min_gold", 0 if strictness == 0 else (100 if strictness == 1 else (250 if strictness == 2 else (600 if strictness == 3 else 1200))))))
        show_salvage = bool(cfg.get("show_salvage", strictness <= 3))
        show_scrolls = bool(cfg.get("show_scrolls", strictness <= 1))
        show_rare_jewelry = bool(cfg.get("show_rare_jewelry", strictness <= 3))
        enable_price_voice = bool(cfg.get("enable_price_voice", False))
        unid_cfg = cfg.get("unid_tier_rules") or {}
        font_size_cfg = _normalize_font_size_cfg(cfg)

        if "compat_price_patch" in cfg and cfg["compat_price_patch"] is not None:
            compat_price_patch = bool(cfg["compat_price_patch"])
        elif isinstance(unid_cfg, dict) and "_compat_price_patch" in unid_cfg:
            compat_price_patch = bool(unid_cfg["_compat_price_patch"])
        else:
            compat_price_patch = (lang == "cn_zh")

        raw_custom_sounds = dict(cfg.get("custom_sounds") or {})
        custom_sounds: dict[str, str] = {}
        for ck, cv in raw_custom_sounds.items():
            cvs = str(cv or "").strip()
            if not cvs:
                continue
            if not enable_price_voice and is_auto_price_voice_path(cvs):
                continue
            migrated_snd = migrate_audio_path(cvs)
            if migrated_snd:
                custom_sounds[ck] = migrated_snd

        def _pick_custom_sound(*keys: str) -> str:
            for k in keys:
                v = custom_sounds.get(k)
                if v:
                    return v
            return ""

        voice_lines = dict(cfg.get("voice_lines") or {})
        voice_manifest_map: dict[str, str] = {}
        if enable_price_voice:
            for tk, flat_fn, spoken in (
                ("t00", make_voice_filename("tier", "5d"), "掉落五神圣以上超级大货"),
                ("t0", make_voice_filename("tier", "1d"), "掉落一神圣以上大货"),
                ("t1", make_voice_filename("tier", "02d"), "掉落高价通货预兆"),
                ("t2", make_voice_filename("tier", "10e"), "掉落十崇高以上通货"),
            ):
                custom_sounds.setdefault(tk, flat_fn)
                if custom_sounds.get(tk) == flat_fn:
                    voice_manifest_map[flat_fn] = spoken
        for vk, vtxt in voice_lines.items():
            v_clean = str(vtxt or "").strip()
            if v_clean:
                norm_vk = {"unique_hi": "unique", "waystone_hi": "waystone"}.get(str(vk), str(vk))
                flat_fn = make_voice_filename("custom", norm_vk)
                custom_sounds[vk] = flat_fn
                custom_sounds[norm_vk] = flat_fn
                voice_manifest_map[flat_fn] = v_clean

        sound_vol = max(0, min(300, int(cfg.get("sound_volume", 260))))
        style_overrides = cfg.get("style_overrides") or {}
        custom_rules = cfg.get("custom_rules") or []
        item_tier_overrides = cfg.get("item_tier_overrides") or {}
        tier_th = cfg.get("tier_thresholds") or {}
        th_t00_div = float(tier_th.get("t00_div") if tier_th.get("t00_div") is not None else 5.0)
        th_t0_div = float(tier_th.get("t0_div") if tier_th.get("t0_div") is not None else 0.95)
        th_t1_div = float(tier_th.get("t1_div") if tier_th.get("t1_div") is not None else 0.20)
        th_t2_ex = float(tier_th.get("t2_ex") if tier_th.get("t2_ex") is not None else 10.0)
        th_hide_ex = float(tier_th.get("hide_below_ex") if tier_th.get("hide_below_ex") is not None else 0.0)

        filter_name = (cfg.get("filter_name") or f"PoE2Lab_1.0_{strict_presets[strictness]['id']}_{'CN' if lang == 'cn_zh' else 'EN'}").strip()
        filter_name = re.sub(r'[\\/:*?"<>|]+', "_", filter_name)[:64]

        def st(key: str) -> dict[str, Any]:
            if key == "t00":
                base_st = dict(theme["t0"])
                base_st["size"] = 45
            elif key == "unid_hi":
                base_st = {"text": "130 245 255 255", "bg": "14 38 56 248", "border": "110 230 255 255", "size": 41, "beam": "Cyan", "icon": "0 Cyan Diamond", "sound": "5 260"}
            else:
                base_st = dict(theme.get(key, theme["t2"]))
            ov = style_overrides.get(key)
            if isinstance(ov, dict):
                for k in ("text", "bg", "border", "size", "beam", "icon", "sound"):
                    if k in ov and ov[k] is not None:
                        base_st[k] = ov[k]
            return base_st

        snap = self._get_market_snap(market_snap)
        market_items = snap.get("items") or []
        snap_rates = snap.get("rates") or {}
        intl_d2e_cf = max(1.0, float(snap_rates.get("divine_to_exalted") or 180.0))
        intl_d2c_cf = max(1.0, float(snap_rates.get("divine_to_chaos") or 60.0))
        raw_cp_override = (
            cfg.get("user_custom_prices")
            if cfg.get("user_custom_prices") is not None
            else cfg.get("custom_prices")
        )
        cn_ctx = self._build_cn_price_context(snap, custom_prices_raw=raw_cp_override) if lang == "cn_zh" else None
        active_realm = "cn" if lang == "cn_zh" else "global"
        active_realm_cp, active_leg_de, active_leg_mult = (
            (cn_ctx["realm_cp"], cn_ctx["legacy_cn_de"], cn_ctx["legacy_cn_mult"])
            if cn_ctx is not None
            else self._resolve_realm_custom_prices(cfg, "global", custom_prices_raw=raw_cp_override)
        )
        has_active_custom = bool(
            (cn_ctx is not None and cn_ctx.get("has_custom"))
            or (
                active_realm == "global"
                and active_realm_cp.get("enabled")
                and (
                    active_realm_cp.get("items")
                    or active_realm_cp.get("category_mults")
                    or float(active_realm_cp.get("de_rate") or 0) > 1
                    or float(active_realm_cp.get("dc_rate") or 0) > 1
                    or abs(float(active_realm_cp.get("global_mult", 1.0)) - 1.0) > 1e-6
                )
            )
        )
        t00_names, t0_names, t1_names, t2_names, t3_names, hide_econ_names = [], [], [], [], [], []
        voice_item_rules: list[tuple[str, str, str, float]] = []

        def _bucket_append(tier_key: str, nm_val: str):
            if tier_key == "t00":
                t00_names.append(nm_val)
            elif tier_key == "t0":
                t0_names.append(nm_val)
            elif tier_key == "t1":
                t1_names.append(nm_val)
            elif tier_key == "t2":
                t2_names.append(nm_val)
            elif tier_key == "t3":
                t3_names.append(nm_val)
            elif tier_key == "hide":
                hide_econ_names.append(nm_val)

        if use_live_market and (market_items or (active_realm_cp.get("enabled") and active_realm_cp.get("items"))):
            eff_items_cf, _, _, _ = build_effective_market_items(
                market_items,
                intl_de=intl_d2e_cf,
                intl_dc=intl_d2c_cf,
                realm_cp=active_realm_cp,
                legacy_cn_de=active_leg_de,
                legacy_cn_mult=active_leg_mult,
            )

            for must_en, def_t in (
                ("Mirror of Kalandra", "t00"),
                ("Hinekora's Lock", "t00"),
                ("Divine Orb", "t0"),
                ("Perfect Jeweller's Orb", "t0"),
            ):
                resolved_m = _resolve_basetype(must_en, lang, cat)
                if resolved_m:
                    chk_sup = resolve_item_price_with_custom(
                        must_en, resolved_m, "通货", 1.0, intl_d2e_cf,
                        intl_de=intl_d2e_cf, intl_dc=intl_d2c_cf,
                        realm_cp=active_realm_cp,
                        legacy_cn_de=active_leg_de,
                        legacy_cn_mult=active_leg_mult,
                    )
                    if chk_sup.get("suppressed") and not (item_tier_overrides.get(must_en) or item_tier_overrides.get(resolved_m)):
                        continue
                    ov_t = str(item_tier_overrides.get(must_en) or item_tier_overrides.get(resolved_m) or def_t).lower()
                    _bucket_append(ov_t, resolved_m)

            for it in eff_items_cf:
                en = str(it.get("name_en") or "").strip()
                cn_raw = str(it.get("name_cn") or "").strip()
                api_t = str(it.get("api_type") or "")
                cat_s = str(it.get("category") or "")
                is_unlisted_cp = bool(it.get("custom")) or api_t == "CustomItem"
                if (
                    (not en and not is_unlisted_cp)
                    or api_t.startswith("Unique")
                    or cat_s.startswith("传奇")
                    or cat_s == "未雕刻宝石"
                    or (not is_unlisted_cp and ("(" in en or "（" in cn_raw))
                ):
                    continue
                nm = (
                    self._resolve_custom_item_basetype(en, cn_raw or str(it.get("custom_key") or ""), lang, cat)
                    if is_unlisted_cp
                    else _resolve_basetype(en, lang, cat)
                )
                if not nm:
                    continue
                is_suppressed = bool(it.get("suppressed"))
                if lang == "cn_zh" and cn_ctx is not None and not it.get("is_custom"):
                    div_v, ex_v, cn_src = self._resolve_cn_item_price(
                        en, cn_raw or nm, float(it.get("divine") or 0.0), float(it.get("exalted") or 0.0), cn_ctx, category=cat_s
                    )
                    if cn_src == "custom_suppressed":
                        is_suppressed = True
                else:
                    div_v = float(it.get("divine") or 0.0)
                    ex_v = float(it.get("exalted") or 0.0)

                ov_t = str(item_tier_overrides.get(en) or item_tier_overrides.get(nm) or "").lower()
                if ov_t in ("t00", "t0", "t1", "t2", "t3", "hide"):
                    _bucket_append(ov_t, nm)
                elif is_suppressed:
                    _bucket_append("hide" if th_hide_ex > 0 else "t3", nm)
                elif div_v >= th_t00_div or en in ("Mirror of Kalandra", "Hinekora's Lock"):
                    t00_names.append(nm)
                elif div_v >= th_t0_div or en in ("Divine Orb", "Perfect Jeweller's Orb"):
                    t0_names.append(nm)
                elif div_v >= th_t1_div or en in ("Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"):
                    t1_names.append(nm)
                elif ex_v >= th_t2_ex or en in ("Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"):
                    t2_names.append(nm)
                elif th_hide_ex > 0 and ex_v < th_hide_ex and div_v < 0.05:
                    hide_econ_names.append(nm)
                else:
                    t3_names.append(nm)
                if enable_price_voice and (not is_suppressed) and div_v >= 0.95 and ov_t != "hide" and len(voice_item_rules) < 12:
                    valid_single = _filter_valid_basetypes([nm], lang, cat, exact_only=True)
                    if valid_single:
                        slug = re.sub(r"[^a-z0-9]+", "_", (en or nm).lower()).strip("_")[:28] or "custom_item"
                        cn_lbl = (cn_raw or en or nm).strip()
                        spoken_d = f"{div_v:.1f}" if div_v < 20 else f"{int(round(div_v))}"
                        voice_item_rules.append((
                            valid_single[0],
                            make_voice_filename("item", slug),
                            f"掉落{cn_lbl}，约{spoken_d}神圣",
                            div_v,
                        ))
        else:
            defaults_en = [
                (["Mirror of Kalandra", "Hinekora's Lock"], "t00"),
                (["Divine Orb", "Perfect Jeweller's Orb"], "t0"),
                (["Chaos Orb", "Orb of Annulment", "Orb of Chance", "Greater Jeweller's Orb", "Fracturing Orb"], "t1"),
                (["Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"], "t2"),
                (["Orb of Transmutation", "Orb of Augmentation", "Blacksmith's Whetstone", "Armourer's Scrap", "Glassblower's Bauble", "Chaos Shard", "Exalted Shard", "Regal Shard", "Alchemy Shard", "Chance Shard", "Artificer's Shard", "Transmutation Shard"], "t3"),
            ]
            for en_l, def_t in defaults_en:
                for en_nm in en_l:
                    resolved = _resolve_basetype(en_nm, lang, cat)
                    if resolved:
                        ov_t = str(item_tier_overrides.get(en_nm) or item_tier_overrides.get(resolved) or def_t).lower()
                        _bucket_append(ov_t, resolved)

        # 白名单校验与按优先级去重
        hide_econ_names = _filter_valid_basetypes(hide_econ_names, lang, cat, exact_only=True)
        hide_set = set(hide_econ_names)
        t00_names = [x for x in _filter_valid_basetypes(t00_names, lang, cat, exact_only=True) if x not in hide_set]
        used_econ = set(t00_names) | hide_set
        t0_names = [x for x in _filter_valid_basetypes(t0_names, lang, cat, exact_only=True) if x not in used_econ]
        used_econ |= set(t0_names)
        t1_names = [x for x in _filter_valid_basetypes(t1_names, lang, cat, exact_only=True) if x not in used_econ]
        used_econ |= set(t1_names)
        t2_names = [x for x in _filter_valid_basetypes(t2_names, lang, cat, exact_only=True) if x not in used_econ]
        used_econ |= set(t2_names)
        t3_names = [x for x in _filter_valid_basetypes(t3_names, lang, cat, exact_only=True) if x not in used_econ]

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        custom_suffix = " · 含自定义物价" if has_active_custom else ""
        market_basis_desc = (
            f"已开启（腾讯国服口径 1D≈{int(round(cn_ctx['cn_d2e']))}E · 接入 {len(market_items)} 项物价{custom_suffix}）"
            if (use_live_market and (market_items or has_active_custom) and lang == "cn_zh" and cn_ctx is not None)
            else (
                f"已开启（已接入 {len(market_items)} 项实时物价{custom_suffix}）"
                if (use_live_market and (market_items or has_active_custom))
                else "静态默认分档"
            )
        )
        blocks: list[str] = [
            "# ============================================================================",
            f"# 流放实验室桌面版 · 流放之路 2（1.0）专属掉落过滤器 — {filter_name}",
            f"# 生成时间：{now_iso} | 版本：1.0 瓦尔克拉斯征服者（离线引擎编译）",
            f"# 语言模式：{'国服简体中文' if lang == 'cn_zh' else '国际服英文'} | 严格度：{strict_presets[strictness]['name']} | 配色主题：{theme['name']}",
            f"# 实时市价分档：{market_basis_desc} | 显价补丁兼容：{'已开启（最长优先包含匹配）' if compat_price_patch else '精确匹配'}",
            f"# 掉落框体大小：{_format_font_size_summary(font_size_cfg)}",
            "# 安装路径：%USERPROFILE%\\Documents\\My Games\\Path of Exile 2\\",
            "# ============================================================================",
            "",
        ]

        # [0] 自定义置顶规则
        if custom_rules:
            blocks.append("# ======================== [0] 自定义与智能生成规则（最高优先级） ========================")
            for idx, r in enumerate(custom_rules, 1):
                if r.get("enabled", True) is False:
                    continue
                act = r.get("action") if r.get("action") in ("Show", "Hide", "Minimal") else "Show"
                conds = self.compile_rule_conditions(r, lang=lang, compat_price_patch=compat_price_patch)
                if not conds and not r.get("allow_empty_conds"):
                    continue
                r_style = r.get("style") or {}
                c_snd_raw = str(r.get("custom_sound") or "").strip()
                c_snd = migrate_audio_path(c_snd_raw) if c_snd_raw else ""
                v_txt = str(r.get("custom_voice_text") or "").strip()
                if not c_snd and v_txt:
                    rid = re.sub(r"[^a-z0-9_]+", "_", str(r.get("id") or f"r{idx}").lower()).strip("_")[:24] or f"r{idx}"
                    c_snd = make_voice_filename("rule", rid)
                    voice_manifest_map[c_snd] = v_txt
                elif c_snd.startswith("poe2lab_v_") and v_txt:
                    voice_manifest_map[c_snd] = v_txt
                r_vol = int(r["sound_volume"]) if r.get("sound_volume") is not None else sound_vol
                try:
                    r_is_high = int(r_style.get("size") or 0) >= 40
                except Exception:
                    r_is_high = False
                blocks.append(_format_rule_block(
                    act,
                    r.get("comment") or f"自定义规则 #{idx}",
                    conds,
                    r_style,
                    custom_sound=c_snd,
                    sound_volume=r_vol,
                    continue_flow=bool(r.get("continue_flow")),
                    fs_cfg=font_size_cfg,
                    high_tier=r_is_high,
                ))
                blocks.append("")

        # [1] 经济通货与实时市价分档
        blocks.append("# ======================== [1] 经济通货与实时市价分档（六档神圣石估价分级） ========================")
        if enable_price_voice and voice_item_rules:
            ordered_vr = sorted(voice_item_rules, key=lambda x: (-len(x[0]), -x[3])) if compat_price_patch else voice_item_rules
            blocks.append("# --- 高价值单品实时报价值语音播报（1 神圣以上专属语音，缺音频时自动静默回落） ---")
            for bt_nm, wav_rel, spoken_txt, dv in ordered_vr:
                voice_manifest_map[wav_rel] = spoken_txt
                blocks.append(_format_rule_block(
                    "Show",
                    f"{spoken_txt}（约 {dv:.2f} 神圣）",
                    [_basetype_cond([bt_nm], compat_price_patch)],
                    st("t00" if dv >= 5.0 else "t0"),
                    custom_sound=wav_rel,
                    sound_volume=sound_vol,
                    fs_cfg=font_size_cfg,
                    high_tier=True,
                ))
                blocks.append("")

        hide_t3 = strictness >= 4
        t00_emit, t0_emit, t1_emit, t2_emit = list(t00_names), list(t0_names), list(t1_names), list(t2_names)
        hide_emit, t3_emit = list(hide_econ_names[:120]), list(t3_names[:90])
        if compat_price_patch:
            upper_so_far: list[str] = list(t00_emit)
            shadow_t0, t0_emit = _split_shadowed_longer_names(upper_so_far, t0_emit)
            upper_so_far.extend(t0_emit)
            shadow_t1, t1_emit = _split_shadowed_longer_names(upper_so_far, t1_emit)
            upper_so_far.extend(t1_emit)
            shadow_t2, t2_emit = _split_shadowed_longer_names(upper_so_far, t2_emit)
            upper_so_far.extend(t2_emit)
            shadow_hide, hide_emit = _split_shadowed_longer_names(upper_so_far, hide_emit)
            shadow_t3, t3_emit = _split_shadowed_longer_names(upper_so_far, t3_emit)
            wl_set = cat["cn_qq"] if lang == "cn_zh" else cat["en_dat"]
            already_handled = set(upper_so_far) | set(shadow_hide) | set(shadow_t3) | set(hide_emit) | set(t3_emit)
            for cand_v in wl_set:
                if cand_v in already_handled:
                    continue
                if (cand_v.endswith("碎片") or cand_v.endswith(" Shard")) and any(h != cand_v and h in cand_v for h in upper_so_far):
                    shadow_t3.append(cand_v)
                    already_handled.add(cand_v)
            shadow_t3.sort(key=lambda x: (-len(x), x))
            if shadow_hide:
                blocks.append(_format_rule_block(
                    "Hide", "显价兼容优先屏蔽：名称更长的已屏蔽碎片 / 通货",
                    [_basetype_cond(shadow_hide, True)],
                    {"size": 22},
                    fs_cfg=font_size_cfg,
                ))
                blocks.append("")
            if shadow_t3:
                blocks.append(_format_rule_block(
                    "Hide" if hide_t3 else "Show",
                    "显价兼容优先分级：名称更长的低阶碎片 / 通货（防被短名主力通货误匹配）",
                    [_basetype_cond(shadow_t3, True)],
                    {"size": 24} if hide_t3 else st("t3"),
                    fs_cfg=font_size_cfg,
                    high_tier=False,
                ))
                blocks.append("")
            if shadow_t2:
                blocks.append(_format_rule_block(
                    "Show", "显价兼容优先分级：名称更长的常用做装通货",
                    [_basetype_cond(shadow_t2, True)],
                    st("t2"), custom_sound=_pick_custom_sound("t2"), sound_volume=sound_vol,
                    fs_cfg=font_size_cfg, high_tier=False,
                ))
                blocks.append("")
            if shadow_t1:
                blocks.append(_format_rule_block(
                    "Show", "显价兼容优先分级：名称更长的高价通货 / 预兆",
                    [_basetype_cond(shadow_t1, True)],
                    st("t1"), custom_sound=_pick_custom_sound("t1"), sound_volume=sound_vol,
                    fs_cfg=font_size_cfg, high_tier=True,
                ))
                blocks.append("")
            if shadow_t0:
                blocks.append(_format_rule_block(
                    "Show", "显价兼容优先分级：名称更长的神圣级大货",
                    [_basetype_cond(shadow_t0, True)],
                    st("t0"), custom_sound=_pick_custom_sound("t0"), sound_volume=sound_vol,
                    fs_cfg=font_size_cfg, high_tier=True,
                ))
                blocks.append("")

        if t00_emit:
            blocks.append(_format_rule_block(
                "Show", "巅峰级超级大货（5 神圣及以上）",
                [_basetype_cond(t00_emit, compat_price_patch)],
                st("t00"), custom_sound=_pick_custom_sound("t00", "t0"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        if t0_emit:
            blocks.append(_format_rule_block(
                "Show", "神圣级高价值掉落（1 至 5 神圣）",
                [_basetype_cond(t0_emit, compat_price_patch)],
                st("t0"), custom_sound=_pick_custom_sound("t0"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        if t1_emit:
            blocks.append(_format_rule_block(
                "Show", "高价通货 / 顶级预兆 / 极品门票（0.2 至 1 神圣）",
                [_basetype_cond(t1_emit, compat_price_patch)],
                st("t1"), custom_sound=_pick_custom_sound("t1"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        if t2_emit:
            blocks.append(_format_rule_block(
                "Show", "常用做装与主力通货（10 崇高以上或崇高/点金/富豪/瓦尔）",
                [_basetype_cond(t2_emit, compat_price_patch)],
                st("t2"), custom_sound=_pick_custom_sound("t2"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")

        scroll_name = "知识卷轴" if lang == "cn_zh" else "Scroll of Wisdom"
        blocks.append(_format_rule_block(
            "Show" if show_scrolls else "Hide",
            "鉴定卷轴（开荒与常规显示，后期隐藏）",
            [_basetype_cond([scroll_name], compat_price_patch)],
            st("t3") if show_scrolls else {"size": 24},
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

        if hide_emit:
            blocks.append(_format_rule_block(
                "Hide", "在市价分档看板中主动屏蔽隐藏的通货 / 碎片",
                [_basetype_cond(hide_emit, compat_price_patch)],
                {"size": 22},
                fs_cfg=font_size_cfg,
            ))
            blocks.append("")

        if t3_emit:
            blocks.append(_format_rule_block(
                "Hide" if hide_t3 else "Show",
                "低阶消耗通货 / 碎片（极严以上自动隐藏）",
                [_basetype_cond(t3_emit, compat_price_patch)],
                {"size": 24} if hide_t3 else st("t3"),
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")

        gold_name = "金币" if lang == "cn_zh" else "Gold"
        if min_gold > 0:
            blocks.append(_format_rule_block(
                "Show", f"大额金币堆（数量 ≥ {min_gold}）",
                [_basetype_cond([gold_name], compat_price_patch), f"StackSize >= {min_gold}"],
                {"text": "242 206 132 255", "bg": "20 16 10 215", "border": "165 130 62 180", "size": 34},
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append(_format_rule_block(
                "Hide", f"小额金币（数量 < {min_gold}）隐藏保持屏幕整洁",
                [_basetype_cond([gold_name], compat_price_patch)],
                {"size": 24},
                fs_cfg=font_size_cfg,
            ))
        else:
            blocks.append(_format_rule_block(
                "Show", "全部金币显示",
                [_basetype_cond([gold_name], compat_price_patch)],
                {"text": "235 200 120 255", "bg": "18 14 10 205", "border": "135 105 50 160", "size": 32},
                fs_cfg=font_size_cfg, high_tier=False,
            ))
        blocks.append("")

        # [2] 传奇暗金装备
        blocks.append("# ======================== [2] 传奇暗金装备 ========================")
        chase_uniques_en = ["Heavy Belt", "Stellar Amulet", "Sapphire Ring", "Gold Ring", "Emerald Ring", "Ruby Ring", "Ornate Belt", "Utility Belt"]
        chase_uniques = _filter_valid_basetypes([_resolve_basetype(x, lang, cat) for x in chase_uniques_en], lang, cat, exact_only=True)
        if chase_uniques:
            blocks.append(_format_rule_block(
                "Show", "高价值底子传奇（猎首/独创/星芒等热门传奇底材）",
                ["Rarity Unique", _basetype_cond(chase_uniques, compat_price_patch)],
                st("unique_hi"), custom_sound=_pick_custom_sound("unique_hi", "unique"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        blocks.append(_format_rule_block(
            "Show", "其他全部传奇装备", ["Rarity Unique"], st("unique_std"),
            sound_volume=sound_vol, fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

        # [3] 异界引路石 / 石板 / 终局门票
        blocks.append("# ======================== [3] 异界引路石 / 石板 / 终局门票 ========================")
        blocks.append(_format_rule_block(
            "Show", "15–16 阶高阶引路石（顶级终局地图）",
            [_class_cond(["Waystones"], lang, cat, strict=True), "WaystoneTier >= 15"],
            st("waystone_hi"), custom_sound=_pick_custom_sound("waystone_hi", "waystone"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")
        blocks.append(_format_rule_block(
            "Show", f"目标阶位引路石（{min_waystone_tier}–14 阶）",
            [_class_cond(["Waystones"], lang, cat, strict=True), f"WaystoneTier >= {min_waystone_tier}"],
            st("waystone_mid"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")
        if min_waystone_tier > 1:
            blocks.append(_format_rule_block(
                "Hide", f"低于 {min_waystone_tier} 阶的低阶引路石",
                [_class_cond(["Waystones"], lang, cat, strict=True), f"WaystoneTier < {min_waystone_tier}"],
                {"size": 24},
                fs_cfg=font_size_cfg,
            ))
            blocks.append("")
        if lang == "cn_zh":
            blocks.append(_format_rule_block(
                "Show", "异界石板 / 巅峰钥匙 / 地图碎片（国服官方核验类别）",
                [_class_cond(["Tablet", "Pinnacle Keys", "Map Fragments"], lang, cat, strict=True)],
                st("waystone_hi"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
            cn_endgame_bases = _filter_valid_basetypes(["圣物厅钥匙", "先祖秘藏日志", "巨灵币", "测试硬币"], "cn_zh", cat, exact_only=False)
            if cn_endgame_bases:
                blocks.append(_format_rule_block(
                    "Show", "圣物厅宝库钥匙 / 先祖秘藏日志 / 丝克玛巨灵币与试炼硬币",
                    [f"BaseType {_quote_list(cn_endgame_bases, longest_first=True)}"],
                    st("waystone_hi"), sound_volume=sound_vol,
                    fs_cfg=font_size_cfg, high_tier=True,
                ))
                blocks.append("")
        else:
            blocks.append(_format_rule_block(
                "Show", "巅峰钥匙 / 宝库钥匙 / 试炼硬币 / 先祖秘藏日志",
                [_class_cond(["Pinnacle Keys", "Vault Keys", "Coin", "Expedition Logbook"], lang, cat, strict=True)],
                st("waystone_hi"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
            blocks.append(_format_rule_block(
                "Show", "异界石板与地图碎片",
                [_class_cond(["Tablet", "Map Fragments"], lang, cat, strict=False)],
                st("waystone_hi"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")

        relic_en = ["Amphora Relic", "Coffer Relic", "Incense Relic", "Seal Relic", "Tapestry Relic", "Urn Relic", "Vase Relic"]
        relic_bases = _filter_valid_basetypes([_resolve_basetype(x, lang, cat) for x in relic_en], lang, cat, exact_only=True)
        if relic_bases:
            blocks.append(_format_rule_block(
                "Show", "丝克玛试炼遗物",
                [_basetype_cond(relic_bases, compat_price_patch)],
                st("waystone_mid"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")

        # [4] 未切割技能 / 精魂 / 辅助宝石
        blocks.append("# ======================== [4] 未切割技能 / 精魂 / 辅助宝石 ========================")
        uncut_lv20 = _filter_valid_basetypes(
            [_resolve_basetype(x, lang, cat) for x in ("Uncut Skill Gem (Level 20)", "Uncut Spirit Gem (Level 20)")],
            lang, cat, exact_only=True,
        )
        if uncut_lv20:
            blocks.append(_format_rule_block(
                "Show", "满级 20 级极品未切割技能 / 精魂宝石",
                [_basetype_cond(uncut_lv20, compat_price_patch)],
                st("t0"), custom_sound=_pick_custom_sound("gem", "t0"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")

        uncut_hi_en = [f"Uncut Skill Gem (Level {lv})" for lv in range(min_skill_gem_lvl, 20)] + [
            f"Uncut Spirit Gem (Level {lv})" for lv in range(max(4, min_skill_gem_lvl), 20)
        ] + ["Uncut Support Gem (Level 5)", "Uncut Support Gem (Level 4)"]
        if strictness <= 2:
            uncut_hi_en.extend(["Uncut Support Gem (Level 3)", "Uncut Support Gem (Level 2)", "Uncut Support Gem (Level 1)"])
        uncut_hi = _filter_valid_basetypes([_resolve_basetype(x, lang, cat) for x in uncut_hi_en], lang, cat, exact_only=True)
        if uncut_hi:
            blocks.append(_format_rule_block(
                "Show", f"目标等级以上未切割宝石（{min_skill_gem_lvl} 级及以上及高阶辅助宝石）",
                [_basetype_cond(uncut_hi, compat_price_patch)],
                st("gem"), custom_sound=_pick_custom_sound("gem"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")

        if min_skill_gem_lvl > 1:
            uncut_lo_en = [f"Uncut Skill Gem (Level {lv})" for lv in range(1, min_skill_gem_lvl)] + [
                f"Uncut Spirit Gem (Level {lv})" for lv in range(4, min_skill_gem_lvl)
            ]
            if strictness >= 3:
                uncut_lo_en.extend(["Uncut Support Gem (Level 1)", "Uncut Support Gem (Level 2)", "Uncut Support Gem (Level 3)"])
            uncut_lo = _filter_valid_basetypes([_resolve_basetype(x, lang, cat) for x in uncut_lo_en], lang, cat, exact_only=True)
            if uncut_lo:
                blocks.append(_format_rule_block(
                    "Hide", f"低于 {min_skill_gem_lvl} 级的低级未切割宝石",
                    [_basetype_cond(uncut_lo, compat_price_patch)],
                    {"size": 24},
                    fs_cfg=font_size_cfg,
                ))
                blocks.append("")

        blocks.append(_format_rule_block(
            "Show", "辅助宝石 / 血脉辅助宝石（防漏高价血脉辅助）",
            [_class_cond(["Support Gems"], lang, cat, strict=True)],
            st("gem"), custom_sound=_pick_custom_sound("gem"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")

        # [5] 未鉴定高阶装备 / 珠宝 / 流派专属做装底材
        blocks.append("# ======================== [5] 未鉴定高阶装备（4–5 阶）、珠宝与流派做装底材 ========================")
        if unid_cfg.get("enabled", True):
            unid_min = max(2, min(5, int(unid_cfg.get("min_tier") or (4 if strictness >= 2 else 3))))
            unid_conds = ["Rarity Rare", f"UnidentifiedItemTier >= {unid_min}"]
            if isinstance(unid_cfg.get("classes"), list) and unid_cfg["classes"]:
                unid_conds.append(_class_cond(unid_cfg["classes"], lang, cat, strict=True))
            blocks.append(_format_rule_block(
                "Show", f"高阶未鉴定稀有装备（未鉴定等阶 ≥ {unid_min} 阶）",
                unid_conds, st("unid_hi"),
                custom_sound=_pick_custom_sound("unid_hi"), sound_volume=sound_vol,
                fs_cfg=font_size_cfg, high_tier=True,
            ))
            blocks.append("")
        blocks.append(_format_rule_block(
            "Show", "全部珠宝（高价值词缀 / 腐化潜力）",
            [_class_cond(["Jewels"], lang, cat, strict=True)],
            st("gem"), sound_volume=sound_vol,
            fs_cfg=font_size_cfg, high_tier=True,
        ))
        blocks.append("")

        build_bases = self._resolve_build_bases(
            archetype_id=str(cfg.get("build_archetype") or ""),
            class_name=str(cfg.get("workbench_class") or ""),
            custom_bases=cfg.get("highlight_bases") or [],
            lang=lang,
        )
        if build_bases:
            base_names = _filter_valid_basetypes(
                [b["name_cn"] if lang == "cn_zh" else b["name_en"] for b in build_bases],
                lang, cat, exact_only=True,
            )
            if base_names:
                blocks.append(_format_rule_block(
                    "Show",
                    f"当前流派 / 手工勾选专属做装底材（共 {len(base_names)} 种，物品等级 ≥ {min_base_ilvl}）",
                    ["Rarity <= Rare", f"ItemLevel >= {min_base_ilvl}", _basetype_cond(base_names, compat_price_patch)],
                    st("build_base"), custom_sound=_pick_custom_sound("build_base"), sound_volume=sound_vol,
                    fs_cfg=font_size_cfg, high_tier=True,
                ))
                blocks.append("")

        # [6] 拆解材料装与稀有首饰
        blocks.append("# ======================== [6] 拆解材料装与稀有装备 ========================")
        if show_salvage:
            blocks.append(_format_rule_block(
                "Show", "带插槽装备（拆解获取巧匠石碎片）", ["Sockets >= 1", "Rarity <= Rare"],
                st("salvage"), sound_volume=sound_vol, fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")
            blocks.append(_format_rule_block(
                "Show", "带品质装备（品质 ≥ 10%，拆解获取磨刀石/护甲片/秘法蚀刻师）", ["Quality >= 10", "Rarity <= Rare"],
                st("salvage"), sound_volume=sound_vol, fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")
        if show_rare_jewelry:
            blocks.append(_format_rule_block(
                "Show", "稀有首饰（项链 / 戒指 / 腰带）",
                ["Rarity Rare", _class_cond(["Amulets", "Rings", "Belts"], lang, cat, strict=True)],
                st("rare_hi"), sound_volume=sound_vol, fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")

        blocks.append(_format_rule_block(
            "Show", "其余未列出的通货 / 预兆 / 符文 / 灵魂核心（安全兜底防漏新通货）",
            [_class_cond(["Stackable Currency", "Omen", "Augment"], lang, cat, strict=True)],
            st("t2"), sound_volume=sound_vol, fs_cfg=font_size_cfg, high_tier=False,
        ))
        blocks.append("")

        # [7] 装备兜底显示与屏蔽
        blocks.append("# ======================== [7] 装备兜底显示与屏蔽 ========================")
        if strictness <= 1:
            blocks.append(_format_rule_block(
                "Show", "开荒与常规模式保留全部稀有装备", ["Rarity Rare"], st("rare_hi"),
                fs_cfg=font_size_cfg, high_tier=False,
            ))
            blocks.append("")
            if strictness == 0:
                blocks.append(_format_rule_block(
                    "Show", "开荒模式保留魔法装备", ["Rarity Magic"],
                    {"text": "140 175 255 255", "bg": "14 18 28 210", "size": 30},
                    fs_cfg=font_size_cfg, high_tier=False,
                ))
            else:
                blocks.append(_format_rule_block(
                    "Hide", "常规模式隐藏普通白装与魔法装（按住 Alt 键随时查看）",
                    ["Rarity <= Magic", "AreaLevel >= 65"], {"size": 24},
                    fs_cfg=font_size_cfg,
                ))
        else:
            blocks.append(_format_rule_block(
                "Hide", "进阶及以上隐藏未命中的低阶稀有/魔法/普通装备（高价值与专属底材已由上方规则保留）",
                ["Rarity <= Rare", "AreaLevel >= 65"], {"size": 24},
                fs_cfg=font_size_cfg,
            ))
        blocks.append("")

        compiled_text = "\n".join(blocks)
        raw_override = str(cfg.get("raw_override_text") or "").strip()
        final_text = raw_override if raw_override else compiled_text

        def _scaled_preview(key: str) -> dict[str, Any]:
            return _apply_font_size_scale(
                st(key),
                action="Show",
                high_tier=(key in _HIGH_TIER_STYLE_KEYS),
                fs_cfg=font_size_cfg,
            )

        preview_drops = [
            {"tier": "t0", "label": "神圣石", "sub": "神圣级大货 · 光柱与星标", "style": _scaled_preview("t0"), "visible": True},
            {"tier": "t1", "label": "混沌石", "sub": "高价级通货 · 菱形图标", "style": _scaled_preview("t1"), "visible": True},
            {"tier": "t2", "label": "崇高石", "sub": "常用级做装通货", "style": _scaled_preview("t2"), "visible": True},
            {"tier": "unique_hi", "label": "重革腰带（传奇）", "sub": "热门传奇底材", "style": _scaled_preview("unique_hi"), "visible": True},
            {"tier": "waystone_hi", "label": "引路石（15 阶）", "sub": "终局高阶地图", "style": _scaled_preview("waystone_hi"), "visible": True},
            {"tier": "gem", "label": f"未切割的技能宝石（{min_skill_gem_lvl} 级）", "sub": "目标等级宝石", "style": _scaled_preview("gem"), "visible": True},
            {"tier": "build_base", "label": (build_bases[0]["name_cn"] if build_bases else "双弦弓"), "sub": f"流派专属底材（物等 {min_base_ilvl}+）", "style": _scaled_preview("build_base"), "visible": bool(build_bases)},
            {"tier": "t3", "label": "增幅石", "sub": "低阶级通货" + ("（当前严格度已隐藏）" if strictness >= 4 else ""), "style": _scaled_preview("t3"), "visible": strictness < 4},
        ]

        lint_info = self.lint_filter_text(final_text, server_lang=lang)
        sim_area = max(1, min(84, int(cfg.get("sandbox_area_level") or 79)))
        sandbox_res = self.simulate_drops(final_text, area_level=sim_area, server_lang=lang)
        voice_manifest = [{"rel_path": k, "text": v} for k, v in voice_manifest_map.items()]

        return {
            "ok": True,
            "filename": f"{filter_name}.filter",
            "filter_text": final_text,
            "compiled_text": compiled_text,
            "line_count": final_text.count("\n") + 1,
            "compat_price_patch": compat_price_patch,
            "font_size_cfg": {
                "preset": font_size_cfg["preset"],
                "offset": font_size_cfg["offset"],
                "min_show_size": font_size_cfg["min_show_size"],
                "high_min_size": font_size_cfg["high_min_size"],
            },
            "voice_manifest": voice_manifest,
            "build_bases": build_bases,
            "market_summary": {
                "t00": len(t00_names),
                "t0": len(t0_names),
                "t1": len(t1_names),
                "t2": len(t2_names),
                "t3": len(t3_names),
                "hidden": len(hide_econ_names),
            },
            "preview_drops": preview_drops,
            "sandbox": sandbox_res,
            "lint": {
                "valid": lint_info["valid"],
                "error_count": lint_info["error_count"],
                "warning_count": lint_info["warning_count"],
                "issues": lint_info["issues"],
            },
        }

    # =========================================================================
    # 沙盒模拟执行与命中溯源
    # =========================================================================
    def _parse_executable_rules(self, filter_text: str) -> list[dict[str, Any]]:
        lines = (filter_text or "").replace("\r\n", "\n").split("\n")
        rules: list[dict[str, Any]] = []
        pending_comment = ""
        cur: dict[str, Any] | None = None
        STYLE_MAP = {
            "SetTextColor": "text",
            "SetBackgroundColor": "bg",
            "SetBorderColor": "border",
            "SetFontSize": "size",
            "PlayEffect": "beam",
            "MinimapIcon": "icon",
            "PlayAlertSound": "sound",
            "PlayAlertSoundPositional": "sound",
        }
        for lineno, raw in enumerate(lines, 1):
            s = raw.strip()
            if not s:
                if cur is not None:
                    rules.append(cur)
                    cur = None
                continue
            if s.startswith("#"):
                if cur is not None:
                    rules.append(cur)
                    cur = None
                txt = s.lstrip("#").strip()
                if txt and "====" not in txt and not set(txt) <= {"=", "-", "*"}:
                    pending_comment = txt
                continue
            code_part, _, inline_cmt = s.partition("#")
            code = code_part.strip()
            inline_cmt = inline_cmt.strip()
            if not code:
                continue
            parts = code.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            if head in ("Show", "Hide", "Minimal"):
                if cur is not None:
                    rules.append(cur)
                cur = {
                    "rule_idx": len(rules) + 1,
                    "line_no": lineno,
                    "action": head,
                    "comment": inline_cmt or pending_comment or f"规则 #{len(rules) + 1}（第 {lineno} 行）",
                    "conditions": [],
                    "style": {},
                    "custom_sound": "",
                    "continue_flow": False,
                    "raw_lines": [raw],
                }
                pending_comment = ""
                continue
            if cur is None:
                continue
            cur["raw_lines"].append(raw)
            if head == "Continue":
                cur["continue_flow"] = True
            elif head in STYLE_MAP:
                sk = STYLE_MAP[head]
                cur["style"][sk] = int(rest) if sk == "size" and rest.isdigit() else rest
            elif head in ("CustomAlertSound", "CustomAlertSoundOptional"):
                m = re.match(r'"([^"]+)"', rest)
                cur["custom_sound"] = m.group(1) if m else rest.split()[0].strip('"')
            else:
                cur["conditions"].append((head, rest))
        if cur is not None:
            rules.append(cur)
        return rules

    def _rule_matches_drop(self, rule: dict[str, Any], drop: dict[str, Any], area_level: int, lang: str) -> bool:
        cat = self.cat
        name_cur = str(drop.get("name_cn" if lang == "cn_zh" else "name_en") or drop.get("name") or "").strip()
        cls_en = str(drop.get("class_en") or "").strip()
        cls_cur = cat["en_to_cn_cls"].get(cls_en, cls_en) if lang == "cn_zh" else cls_en
        if drop.get("class_cn") and lang == "cn_zh":
            cls_cur = str(drop["class_cn"]).strip()

        rarity_num = RARITY_RANK.get(str(drop.get("rarity") or "Normal").lower(), 1)
        ilvl = int(drop.get("ilvl") or 80)
        stack = int(drop.get("stack") or 1)
        ws_tier = int(drop.get("waystone_tier") or 0)
        unid_tier = int(drop.get("unid_tier") or 0)
        sockets = int(drop.get("sockets") or 0)
        quality = int(drop.get("quality") or 0)
        gem_level = int(drop.get("gem_level") or 0)
        corrupted = bool(drop.get("corrupted", False))
        mods = [str(m).lower() for m in (drop.get("explicit_mods") or [])]

        for head, rest in rule.get("conditions") or []:
            op, vals = _parse_tokens(rest)
            if head == "BaseType":
                if not _match_str_list(name_cur, op, vals):
                    return False
            elif head == "Class":
                if not _match_str_list(cls_cur, op, vals):
                    return False
            elif head == "Rarity":
                if not vals:
                    return False
                tgt = RARITY_RANK.get(vals[0].lower(), 0)
                if not _cmp_num(rarity_num, op, tgt):
                    return False
            elif head == "ItemLevel":
                if not vals or not vals[0].isdigit() or not _cmp_num(ilvl, op, int(vals[0])):
                    return False
            elif head == "AreaLevel":
                if not vals or not vals[0].isdigit() or not _cmp_num(area_level, op, int(vals[0])):
                    return False
            elif head == "StackSize":
                if not vals or not vals[0].isdigit() or not _cmp_num(stack, op, int(vals[0])):
                    return False
            elif head == "WaystoneTier":
                if not vals or not vals[0].isdigit() or ws_tier <= 0 or not _cmp_num(ws_tier, op, int(vals[0])):
                    return False
            elif head == "UnidentifiedItemTier":
                if not vals or not vals[0].isdigit() or not _cmp_num(unid_tier, op, int(vals[0])):
                    return False
            elif head == "Sockets":
                if not vals or not vals[0].isdigit() or not _cmp_num(sockets, op, int(vals[0])):
                    return False
            elif head == "Quality":
                if not vals or not vals[0].isdigit() or not _cmp_num(quality, op, int(vals[0])):
                    return False
            elif head == "GemLevel":
                if not vals or not vals[0].isdigit() or not _cmp_num(gem_level, op, int(vals[0])):
                    return False
            elif head == "Corrupted":
                want = bool(vals and vals[0].lower() == "true")
                if corrupted != want:
                    return False
            elif head == "HasExplicitMod":
                if not vals:
                    return False
                if vals[0].isdigit():
                    target_cnt = int(vals[0])
                    patterns = vals[1:]
                    cnt_op = op or ">="
                    exact_mod = False
                    if patterns and patterns[0] in ("==", "="):
                        exact_mod = patterns[0] == "=="
                        patterns = patterns[1:]
                    if not patterns:
                        matched_cnt = len(mods)
                    else:
                        pats_low = [t.lower() for t in patterns if t]
                        if exact_mod:
                            matched_cnt = sum(1 for m in mods if any(m == p for p in pats_low))
                        else:
                            matched_cnt = sum(1 for m in mods if any(p in m for p in pats_low))
                    if not _cmp_num(matched_cnt, cnt_op, target_cnt):
                        return False
                else:
                    pats_low = [t.lower() for t in vals if t]
                    if op == "==":
                        if not any(any(m == p for p in pats_low) for m in mods):
                            return False
                    elif op == "!=":
                        if any(any(p in m for p in pats_low) for m in mods):
                            return False
                    else:
                        if not any(any(p in m for p in pats_low) for m in mods):
                            return False
        return True

    def simulate_drops(
        self,
        filter_text: str,
        drops: list[dict[str, Any]] | None = None,
        *,
        area_level: int = 79,
        server_lang: str = "global_en",
    ) -> dict[str, Any]:
        lang = "cn_zh" if server_lang == "cn_zh" else "global_en"
        rules = self._parse_executable_rules(filter_text)
        test_drops = drops if (isinstance(drops, list) and drops) else self.cat["default_sandbox_drops"]
        default_style = {
            "text": "210 210 210 255",
            "bg": "12 12 16 220",
            "border": "90 90 100 180",
            "size": 32,
            "beam": "",
            "icon": "",
            "sound": "",
        }
        results: list[dict[str, Any]] = []
        shown_cnt = 0
        hidden_cnt = 0

        for d in test_drops:
            merged_style = dict(default_style)
            custom_sound = ""
            trace: list[dict[str, Any]] = []
            final_action = "Show"
            matched_terminal: dict[str, Any] | None = None

            for r in rules:
                if self._rule_matches_drop(r, d, area_level=area_level, lang=lang):
                    for k, v in (r.get("style") or {}).items():
                        if v not in (None, ""):
                            merged_style[k] = v
                    if r.get("custom_sound"):
                        custom_sound = r["custom_sound"]
                    step_info = {
                        "rule_idx": r["rule_idx"],
                        "line_no": r["line_no"],
                        "action": r["action"],
                        "action_cn": ACTION_EN_TO_CN.get(r["action"], "显示"),
                        "comment": r["comment"],
                        "continue_flow": bool(r.get("continue_flow")),
                        "raw_preview": "\n".join(r["raw_lines"][:12]),
                    }
                    trace.append(step_info)
                    final_action = r["action"]
                    if not r.get("continue_flow"):
                        matched_terminal = step_info
                        break

            visible = final_action != "Hide"
            if visible:
                shown_cnt += 1
            else:
                hidden_cnt += 1

            stack_n = int(d.get("stack") or 1)
            unid_n = int(d.get("unid_tier") or 0)
            base_cn = str(d.get("name_cn") or d.get("name") or d.get("name_en") or "未知物品").strip()
            label_cn = base_cn
            if stack_n > 1:
                label_cn = f"{label_cn} ×{stack_n}"
            if unid_n >= 2:
                label_cn = f"{label_cn}（未鉴定 {unid_n} 阶）"

            rar_en = str(d.get("rarity") or "Normal")
            rar_cn = RARITY_EN_TO_CN.get(rar_en, "普通")
            cls_en = str(d.get("class_en") or "")
            cls_cn = str(d.get("class_cn") or self.cat["en_to_cn_cls"].get(cls_en, cls_en))

            results.append({
                "id": d.get("id") or f"drop_{len(results) + 1}",
                "label": label_cn,
                "label_cn": label_cn,
                "name_en": d.get("name_en") or "",
                "name_cn": base_cn,
                "class_en": cls_en,
                "class_cn": cls_cn,
                "rarity": rar_en,
                "rarity_cn": rar_cn,
                "ilvl": int(d.get("ilvl") or 80),
                "unid_tier": unid_n,
                "waystone_tier": int(d.get("waystone_tier") or 0),
                "visible": visible,
                "action": final_action,
                "action_cn": ACTION_EN_TO_CN.get(final_action, "显示"),
                "style": merged_style,
                "custom_sound": custom_sound,
                "matched_rule": matched_terminal or (trace[-1] if trace else None),
                "trace_chain": trace,
            })

        return {
            "ok": True,
            "area_level": area_level,
            "total_rules": len(rules),
            "shown_count": shown_cnt,
            "hidden_count": hidden_cnt,
            "results": results,
        }

    # =========================================================================
    # 白名单与 PoE2 1.0 语法实时校验器
    # =========================================================================
    def lint_filter_text(self, raw_text: str, server_lang: str = "global_en") -> dict[str, Any]:
        cat = self.cat
        lang = "cn_zh" if server_lang == "cn_zh" else "global_en"
        valid_bt = cat["cn_qq"] if lang == "cn_zh" else cat["en_dat"]
        valid_bt_low = cat["cn_qq_low"] if lang == "cn_zh" else cat["en_dat_low"]
        valid_cls_low = cat["valid_cls_cn_low"] if lang == "cn_zh" else cat["valid_cls_en_low"]
        autofix = cat["bad_cn_autofix"]
        bad_en_autofix_low = cat["bad_en_autofix_low"]

        has_bom = (raw_text or "").startswith("\ufeff")
        clean_raw = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n")
        lines = clean_raw.split("\n")
        issues: list[dict[str, Any]] = []
        fixed_lines: list[str] = []

        if has_bom:
            issues.append({
                "line": 1,
                "severity": "warn",
                "token": "UTF-8 BOM",
                "message": "文件开头包含 UTF-8 BOM 字节头，建议另存为无 BOM UTF-8 以确保最大兼容性",
                "suggestion": "移除文件开头 BOM 字符",
            })

        # 预扫描每个 Show/Hide/Minimal 规则块是否涉及未切割宝石（用于 GemLevel 语境判断）
        block_is_uncut: list[bool] = [False] * len(lines)
        blk_start = -1
        blk_uncut = False
        for i, raw_ln in enumerate(lines):
            c_part = raw_ln.split("#", 1)[0].strip()
            if not c_part:
                continue
            h_tok = c_part.split(None, 1)[0]
            if h_tok in ("Show", "Hide", "Minimal"):
                if blk_start >= 0 and blk_uncut:
                    for j in range(blk_start, i):
                        block_is_uncut[j] = True
                blk_start = i
                blk_uncut = False
            elif blk_start >= 0 and h_tok in ("Class", "BaseType"):
                low_c = c_part.lower()
                if "uncut" in low_c or "未切割" in c_part or "未雕刻" in c_part:
                    blk_uncut = True
        if blk_start >= 0 and blk_uncut:
            for j in range(blk_start, len(lines)):
                block_is_uncut[j] = True

        for lineno, orig in enumerate(lines, 1):
            s = orig.strip()
            if not s or s.startswith("#"):
                fixed_lines.append(orig)
                continue
            code = s.split("#", 1)[0].strip()
            if not code:
                fixed_lines.append(orig)
                continue
            parts = code.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            indent = orig[: len(orig) - len(orig.lstrip())]

            if head == "GemLevel":
                if block_is_uncut[lineno - 1]:
                    issues.append({
                        "line": lineno,
                        "severity": "warn",
                        "token": head,
                        "message": "未切割宝石在 PoE2 1.0 中建议使用 ItemLevel 或带等级的完整 BaseType 过滤，GemLevel 仅适用于已切割宝石",
                        "suggestion": "改用 ItemLevel 或完整未切割宝石底材名",
                    })
                fixed_lines.append(orig)
                continue

            if head in POE1_OBSOLETE_KEYWORDS:
                sugg = (
                    "改为引路石阶位（WaystoneTier）" if head == "MapTier"
                    else ("改为插槽数量（Sockets）" if head == "LinkedSockets" else "删除该行")
                )
                issues.append({
                    "line": lineno,
                    "severity": "error",
                    "token": head,
                    "message": POE1_OBSOLETE_KEYWORDS[head],
                    "suggestion": sugg,
                })
                if head == "MapTier":
                    fixed_lines.append(f"{indent}WaystoneTier {rest}")
                elif head == "LinkedSockets":
                    fixed_lines.append(f"{indent}Sockets {rest}")
                else:
                    fixed_lines.append(f"{indent}# [流放实验室自动注释旧版废弃项] {code}")
                continue

            if head == "Class":
                op, vals = _parse_tokens(rest)
                exact = op == "=="
                good_vals: list[str] = []
                changed = False
                for v in vals:
                    v_low = v.lower()
                    hit = (v_low in valid_cls_low) if exact else any(v_low in c for c in valid_cls_low)
                    if hit:
                        good_vals.append(v)
                    else:
                        alt = (
                            cat["en_to_cn_cls_low"].get(v_low)
                            if lang == "cn_zh"
                            else cat["cn_to_en_cls_low"].get(v_low)
                        )
                        if alt and alt.lower() in valid_cls_low:
                            issues.append({
                                "line": lineno,
                                "severity": "error",
                                "token": v,
                                "message": f"物品类别「{v}」与当前{'国服简体' if lang == 'cn_zh' else '国际服英文'}客户端语言不匹配",
                                "suggestion": f"替换为「{alt}」",
                            })
                            good_vals.append(alt)
                            changed = True
                        elif exact:
                            issues.append({
                                "line": lineno,
                                "severity": "error",
                                "token": v,
                                "message": f"流放之路 2 客户端不存在精确物品类别「{v}」，Class == 严格匹配会导致读取过滤失败",
                                "suggestion": "移除无效类别或改用非严格 Class",
                            })
                            changed = True
                        else:
                            issues.append({
                                "line": lineno,
                                "severity": "warn",
                                "token": v,
                                "message": f"物品类别子串「{v}」未命中已知 70 类官方类别（PoE2 非严格 Class 不会报错，但可能不触发）",
                                "suggestion": "核对物品类别名称",
                            })
                            good_vals.append(v)
                if changed:
                    if good_vals:
                        fixed_lines.append(f"{indent}Class {op + ' ' if op else ''}{_quote_list(good_vals)}")
                    else:
                        fixed_lines.append(f"{indent}# [流放实验室移除无效物品类别] {code}")
                    continue

            if head == "BaseType" and valid_bt:
                op, vals = _parse_tokens(rest)
                exact = op == "=="
                good_bt: list[str] = []
                changed = False
                for v in vals:
                    v_low = v.lower()
                    migrated_en = bad_en_autofix_low.get(v_low, "") if lang != "cn_zh" else ""
                    if migrated_en:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"1.0.0c 已将底材「{v}」更名为「{migrated_en}」",
                            "suggestion": f"自动迁移为「{migrated_en}」",
                        })
                        good_bt.append(migrated_en)
                        changed = True
                        continue
                    migrated_cn = autofix.get(v, "") if lang == "cn_zh" else ""
                    if migrated_cn and migrated_cn.lower() in valid_bt_low:
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": v,
                            "message": f"国服底材名「{v}」已更名或需规整为「{migrated_cn}」",
                            "suggestion": f"替换为「{migrated_cn}」",
                        })
                        good_bt.append(migrated_cn)
                        changed = True
                        continue
                    hit = (v_low in valid_bt_low) if exact else (v_low in valid_bt_low or any(v_low in item for item in valid_bt_low))
                    if hit:
                        good_bt.append(v)
                    else:
                        auto_v = autofix.get(v, "") or _resolve_basetype(v, lang, cat)
                        if auto_v and auto_v.lower() in valid_bt_low:
                            issues.append({
                                "line": lineno,
                                "severity": "error",
                                "token": v,
                                "message": f"底材名「{v}」不在目标客户端白名单中，进游戏会导致加载失败",
                                "suggestion": f"替换为「{auto_v}」",
                            })
                            good_bt.append(auto_v)
                            changed = True
                        else:
                            issues.append({
                                "line": lineno,
                                "severity": "error",
                                "token": v,
                                "message": f"未在{'国服简体' if lang == 'cn_zh' else '国际服'}官方白名单中找到底材「{v}」",
                                "suggestion": "移除该项",
                            })
                            changed = True
                if changed:
                    if good_bt:
                        fixed_lines.append(f"{indent}BaseType {op + ' ' if op else ''}{_quote_list(good_bt)}")
                    else:
                        fixed_lines.append(f"{indent}# [流放实验室移除无效底材名] {code}")
                    continue

            if head in ("PlayAlertSound", "PlayAlertSoundPositional"):
                toks = rest.split()
                if not toks:
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": head,
                        "message": "缺少内置提示音编号（PoE2 合法编号为 1–16）",
                        "suggestion": "补全为 PlayAlertSound 1 260",
                    })
                    fixed_lines.append(f"{indent}{head} 1 260")
                    continue
                sid_raw = toks[0]
                vol_raw = toks[1] if len(toks) >= 2 else "260"
                new_sid = sid_raw
                new_vol = vol_raw
                changed = False
                if sid_raw in POE1_SOUND_AUTOFIX:
                    new_sid = POE1_SOUND_AUTOFIX[sid_raw]
                    changed = True
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": f"{head} {sid_raw}",
                        "message": f"PoE1 旧版内置音效名「{sid_raw}」在流放之路 2 中无效，进游戏会报错拒载",
                        "suggestion": f"替换为 PoE2 内置音 {new_sid}",
                    })
                elif not sid_raw.isdigit() or not (1 <= int(sid_raw) <= 16):
                    new_sid = str(max(1, min(16, int(sid_raw)))) if sid_raw.lstrip("-").isdigit() else "1"
                    changed = True
                    issues.append({
                        "line": lineno,
                        "severity": "error",
                        "token": f"{head} {sid_raw}",
                        "message": f"内置提示音编号「{sid_raw}」不在 PoE2 合法范围 1–16 内",
                        "suggestion": f"调整为 {new_sid}",
                    })
                try:
                    vi = int(vol_raw)
                    if not (0 <= vi <= 300):
                        new_vol = str(max(0, min(300, vi)))
                        changed = True
                        issues.append({
                            "line": lineno,
                            "severity": "error",
                            "token": f"{head} {sid_raw} {vol_raw}",
                            "message": f"提示音量 {vi} 超出 0–300 合法范围",
                            "suggestion": f"钳制为 {new_vol}",
                        })
                except Exception:
                    new_vol = "260"
                    changed = True
                if changed:
                    fixed_lines.append(f"{indent}{head} {new_sid} {new_vol}")
                    continue

            if head in ("CustomAlertSound", "CustomAlertSoundOptional"):
                m_fn = re.match(r'"([^"]+)"(?:\s+(\S+))?', rest)
                fn_raw = m_fn.group(1) if m_fn else (rest.split()[0].strip('"') if rest else "")
                vol_part = m_fn.group(2) if (m_fn and m_fn.group(2)) else (rest.split()[1] if len(rest.split()) >= 2 else "")
                fixed_fn = fn_raw
                fixed_vol = vol_part
                changed = False
                if head == "CustomAlertSound":
                    changed = True
                    issues.append({
                        "line": lineno,
                        "severity": "warn",
                        "token": head,
                        "message": "使用强依赖音频语法（CustomAlertSound）在缺少音频文件时会导致整份过滤器加载失败，建议改用容错音频语法（CustomAlertSoundOptional）",
                        "suggestion": "改为容错音频（CustomAlertSoundOptional）",
                    })
                norm_fn = fn_raw.replace("\\", "/").lower()
                if norm_fn.startswith(("poe2lab_voice/", "poe2lab_sounds/")):
                    fixed_fn = migrate_audio_path(fn_raw)
                    changed = True
                    issues.append({
                        "line": lineno,
                        "severity": "warn",
                        "token": fn_raw,
                        "message": f"旧版子目录音频路径「{fn_raw}」建议迁移为根目录扁平文件名",
                        "suggestion": f"改为扁平根目录文件名「{fixed_fn}」",
                    })
                if fixed_vol:
                    try:
                        vi = int(fixed_vol)
                        if not (0 <= vi <= 300):
                            fixed_vol = str(max(0, min(300, vi)))
                            changed = True
                            issues.append({
                                "line": lineno,
                                "severity": "error",
                                "token": f"{head} {vi}",
                                "message": f"自定义音频音量 {vi} 超出 0–300 合法范围",
                                "suggestion": f"钳制为 {fixed_vol}",
                            })
                    except Exception:
                        pass
                if changed:
                    if fixed_fn:
                        vol_suffix = f" {fixed_vol}" if fixed_vol else ""
                        fixed_lines.append(f'{indent}CustomAlertSoundOptional "{fixed_fn}"{vol_suffix}')
                    else:
                        fixed_lines.append(f"{indent}CustomAlertSoundOptional {rest}")
                    continue

            if head == "SetFontSize":
                try:
                    sz = int(rest.split()[0])
                    if sz < 18 or sz > 45:
                        clamped = max(18, min(45, sz))
                        issues.append({
                            "line": lineno,
                            "severity": "info",
                            "token": f"SetFontSize {sz}",
                            "message": f"字体大小 {sz} 超出 18–45 建议范围（PoE2 客户端会自动钳制，不会导致加载失败）",
                            "suggestion": f"建议调整为 {clamped}",
                        })
                        fixed_lines.append(f"{indent}SetFontSize {clamped}")
                        continue
                except Exception:
                    pass

            fixed_lines.append(orig)

        err_cnt = sum(1 for x in issues if x["severity"] == "error")
        warn_cnt = sum(1 for x in issues if x["severity"] == "warn")
        return {
            "ok": True,
            "valid": err_cnt == 0,
            "error_count": err_cnt,
            "warning_count": warn_cnt,
            "issues": issues[:80],
            "fixed_text": "\n".join(fixed_lines),
        }

    # =========================================================================
    # 导入 .filter 解析为积木规则
    # =========================================================================
    def parse_filter_to_rules(self, raw_text: str) -> dict[str, Any]:
        cat = self.cat
        lines = (raw_text or "").lstrip("\ufeff").replace("\r\n", "\n").split("\n")
        rules: list[dict[str, Any]] = []
        pending_comments: list[str] = []
        current: dict[str, Any] | None = None

        STYLE_KEYS = {
            "SetTextColor": "text",
            "SetBackgroundColor": "bg",
            "SetBorderColor": "border",
            "SetFontSize": "size",
            "PlayEffect": "beam",
            "MinimapIcon": "icon",
            "PlayAlertSound": "sound",
            "PlayAlertSoundPositional": "sound",
        }
        NUM_KEYS = {
            "ItemLevel": ("ilvl_op", "ilvl"),
            "AreaLevel": ("area_op", "area"),
            "WaystoneTier": ("waystone_op", "waystone"),
            "UnidentifiedItemTier": ("unid_tier_op", "unid_tier"),
            "Sockets": ("sockets_op", "sockets"),
            "Quality": ("quality_op", "quality"),
            "StackSize": ("stack_op", "stack"),
        }

        def flush():
            nonlocal current
            if current is not None:
                rules.append(current)
                current = None

        for raw in lines:
            s = raw.strip()
            if not s:
                continue
            if s.startswith("#"):
                c_txt = s.lstrip("#").strip()
                if c_txt and not set(c_txt) <= {"=", "-", "*"} and "====" not in c_txt:
                    if current is None:
                        pending_comments.append(c_txt)
                continue
            code = s.split("#", 1)[0].strip()
            if not code:
                continue
            parts = code.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            if head in ("Show", "Hide", "Minimal"):
                flush()
                current = {
                    "id": f"imp_{len(rules) + 1}",
                    "enabled": True,
                    "action": head,
                    "comment": pending_comments[-1] if pending_comments else f"导入规则 #{len(rules) + 1}",
                    "builder": {},
                    "conditions": [],
                    "style": {},
                    "custom_sound": "",
                    "continue_flow": False,
                }
                pending_comments = []
                continue
            if current is None:
                continue
            if head in STYLE_KEYS:
                key = STYLE_KEYS[head]
                current["style"][key] = int(rest) if key == "size" and rest.isdigit() else rest
            elif head in ("CustomAlertSound", "CustomAlertSoundOptional"):
                m = re.match(r'"([^"]+)"', rest)
                raw_snd = m.group(1) if m else (rest.split()[0].strip('"') if rest else "")
                current["custom_sound"] = migrate_audio_path(raw_snd) if raw_snd else ""
            elif head == "Continue":
                current["continue_flow"] = True
            elif head == "Class":
                _, vals = _parse_tokens(rest)
                mapped_en = []
                all_known = True
                for v in vals:
                    en_v = cat["cn_to_en_cls"].get(v, v)
                    if en_v in cat["valid_cls_en"]:
                        mapped_en.append(en_v)
                    else:
                        all_known = False
                if mapped_en and all_known:
                    current["builder"]["classes"] = mapped_en
                else:
                    current["conditions"].append(code)
            elif head == "BaseType":
                op, vals = _parse_tokens(rest)
                if vals:
                    en_list = [cat["cn_to_en_qq"].get(v, v) for v in vals]
                    current["builder"]["basetypes"] = en_list
                    current["builder"]["basetype_exact"] = (op == "==")
                else:
                    current["conditions"].append(code)
            elif head == "Rarity":
                op, vals = _parse_tokens(rest)
                if vals and vals[0] in ("Normal", "Magic", "Rare", "Unique"):
                    current["builder"]["rarity_op"] = op or "=="
                    current["builder"]["rarity"] = vals[0]
                else:
                    current["conditions"].append(code)
            elif head in NUM_KEYS:
                op, vals = _parse_tokens(rest)
                if vals and vals[0].isdigit():
                    op_k, val_k = NUM_KEYS[head]
                    current["builder"][op_k] = op or ">="
                    current["builder"][val_k] = int(vals[0])
                else:
                    current["conditions"].append(code)
            elif head == "Corrupted":
                _, vals = _parse_tokens(rest)
                if vals and vals[0].lower() in ("true", "false"):
                    current["builder"]["corrupted"] = "True" if vals[0].lower() == "true" else "False"
                else:
                    current["conditions"].append(code)
            elif head == "HasExplicitMod":
                op, vals = _parse_tokens(rest)
                if vals and not op and not vals[0].isdigit():
                    current["builder"]["explicit_mods"] = vals
                else:
                    current["conditions"].append(code)
            else:
                current["conditions"].append(code)

        flush()
        return {
            "ok": True,
            "rule_count": len(rules),
            "rules": rules[:2500],
            "truncated": len(rules) > 2500,
        }

    # =========================================================================
    # 离线解析游戏内 Ctrl+C 剪贴板装备文本 -> 沙盒掉落测试对象
    # =========================================================================
    def parse_pasted_item_to_drop(self, raw_text: str, server_lang: str = "global_en") -> dict[str, Any]:
        cat = self.cat
        txt = (raw_text or "").replace("\r\n", "\n").strip()
        if len(txt) < 4:
            return {"ok": False, "error": "剪贴板文本为空或过短，请在游戏内把鼠标停在物品上按 Ctrl+C 后再试。"}

        sections = [sec.strip() for sec in txt.split("--------") if sec.strip()]
        if not sections:
            return {"ok": False, "error": "未能识别游戏装备文本格式。"}

        hdr_lines = [ln.strip() for ln in sections[0].split("\n") if ln.strip()]
        cls_raw = ""
        rar_raw = ""
        name_lines: list[str] = []
        for ln in hdr_lines:
            m_c = re.match(r"^(?:Item Class|物品类别|物品種類)\s*[:：]\s*(.+)$", ln, re.I)
            if m_c:
                cls_raw = m_c.group(1).strip()
                continue
            m_r = re.match(r"^(?:Rarity|稀 有 度|稀有度)\s*[:：]\s*(.+)$", ln, re.I)
            if m_r:
                rar_raw = m_r.group(1).strip()
                continue
            name_lines.append(ln)

        if not name_lines:
            return {"ok": False, "error": "未在装备文本头部找到物品名称或底材名。"}

        # 稀有/传奇多行名称时最后一行通常是底材名，普通/通货第一行即底材名
        base_candidate = name_lines[-1] if len(name_lines) >= 2 else name_lines[0]
        base_candidate = _PRICE_TAG_PREFIX_RE.sub("", base_candidate)
        base_candidate = _PRICE_TAG_SUFFIX_RE.sub("", base_candidate).strip()
        base_candidate = cat["bad_cn_autofix"].get(base_candidate, base_candidate)

        en_base = _resolve_basetype(cat["cn_to_en_qq"].get(base_candidate, base_candidate), "global_en", cat)
        if not en_base and len(name_lines) >= 2:
            alt_cand = _PRICE_TAG_SUFFIX_RE.sub("", _PRICE_TAG_PREFIX_RE.sub("", name_lines[0])).strip()
            en_base = _resolve_basetype(cat["cn_to_en_qq"].get(alt_cand, alt_cand), "global_en", cat)
            if en_base:
                base_candidate = alt_cand
        if not en_base:
            # 在 1829 底材表按中文名查找
            for b in cat["bases"]:
                if b["name_cn"] == base_candidate or b["name_en"].lower() == base_candidate.lower():
                    en_base = b["name_en"]
                    break
        en_base = en_base or base_candidate
        cn_base = _resolve_basetype(en_base, "cn_zh", cat) or base_candidate

        r_low = rar_raw.lower()
        if "传奇" in r_low or "傳奇" in r_low or "unique" in r_low:
            rarity = "Unique"
        elif "稀有" in r_low or "rare" in r_low:
            rarity = "Rare"
        elif "魔法" in r_low or "magic" in r_low:
            rarity = "Magic"
        else:
            rarity = "Normal"

        m_ilvl = re.search(r"(?:Item Level|物品等级|物品等級)\s*[:：]\s*(\d+)", txt, re.I)
        m_ws = re.search(r"(?:Waystone Tier|引路石阶位|換界石階級|阶位)\s*[:：]?\s*(\d+)", txt, re.I)
        m_unid = re.search(r"(?:Unidentified\s*\(?Tier|未鉴定\s*[（(]?等阶|未鑑定\s*[（(]?階級)\s*(\d+)", txt, re.I)
        m_sock = re.search(r"(?:Sockets|插槽)\s*[:：]\s*(.+)", txt, re.I)
        sock_cnt = len(re.findall(r"[SRGBW]", m_sock.group(1))) if m_sock else 0
        m_qual = re.search(r"(?:Quality|品质|品質)\s*[:：]\s*\+?(\d+)%", txt, re.I)
        m_stack = re.search(r"(?:Stack Size|堆叠数量|堆疊數量)\s*[:：]\s*([\d,]+)", txt, re.I)
        corrupted = bool(re.search(r"(?m)^(?:Corrupted|已腐化|已汙染)\s*$", txt, re.I))

        alias_cn = {
            "护身符": "Amulets", "護身符": "Amulets", "项链": "Amulets", "項鍊": "Amulets",
            "戒指": "Rings", "腰带": "Belts", "腰帶": "Belts",
            "引路石": "Waystones", "换界石": "Waystones", "換界石": "Waystones",
            "胸甲": "Body Armours", "护甲": "Body Armours", "護甲": "Body Armours",
            "细杖": "Quarterstaves", "細杖": "Quarterstaves", "节杖": "Quarterstaves",
            "盾牌": "Tower Shields", "石板": "Tablet", "碑牌": "Tablet",
            "通货": "Stackable Currency", "通貨": "Stackable Currency", "可堆叠通货": "Stackable Currency",
            "未切割的技能宝石": "Skill Gems", "未切割的精魂宝石": "Skill Gems", "未切割的辅助宝石": "Support Gems",
            "试炼硬币": "Coin",
        }
        cls_guess = ""
        if cls_raw:
            if cls_raw in alias_cn:
                cls_guess = alias_cn[cls_raw]
            elif cls_raw in cat["cn_to_en_cls"]:
                cls_guess = cat["cn_to_en_cls"][cls_raw]
            elif cls_raw in cat["valid_cls_en"]:
                cls_guess = cls_raw
        if not cls_guess:
            if "通货" in r_low or "currency" in r_low:
                cls_guess = "Stackable Currency"
            elif m_ws:
                cls_guess = "Waystones"
            else:
                cls_guess = "Bows"

        explicit_mods: list[str] = []
        if len(sections) >= 2:
            for sec in sections[1:]:
                for ln in sec.split("\n"):
                    ls = ln.strip()
                    if ls and not re.match(r"^(?:Item Level|物品等级|Requirements|需求|Sockets|插槽|Quality|品质|Corrupted|已腐化|Unidentified|未鉴定)", ls, re.I):
                        explicit_mods.append(ls)

        return {
            "ok": True,
            "drop": {
                "id": f"pasted_{abs(hash(txt[:80])) % 100000}",
                "name_en": en_base,
                "name_cn": cn_base,
                "class_en": cls_guess,
                "class_cn": cat["en_to_cn_cls"].get(cls_guess, cls_guess),
                "rarity": rarity,
                "rarity_cn": RARITY_EN_TO_CN.get(rarity, "普通"),
                "ilvl": int(m_ilvl.group(1)) if m_ilvl else 80,
                "stack": int(m_stack.group(1).replace(",", "")) if m_stack else 1,
                "waystone_tier": int(m_ws.group(1)) if m_ws else 0,
                "unid_tier": int(m_unid.group(1)) if m_unid else 0,
                "sockets": sock_cnt,
                "quality": int(m_qual.group(1)) if m_qual else 0,
                "corrupted": corrupted,
                "explicit_mods": explicit_mods[:16],
            },
        }

    # =========================================================================
    # 客户端语言与显价补丁环境自动探测
    # =========================================================================
    def detect_client_filter_env(self, game_dir: str = "") -> dict[str, Any]:
        """读取游戏目录 patch_state.json / 补丁同步元数据 与 poe2_production_Config.ini / poe2_production1_tc_Config.ini / WeGameFilters 陷阱，精准推荐过滤语言与显价兼容模式。"""
        from config_store import get_data_dir
        from patch_manager import detect_poe2_installations, get_poe2_documents_dir

        docs_dir = get_poe2_documents_dir()
        ini_path = docs_dir / "poe2_production_Config.ini"
        tc_ini_path = docs_dir / "poe2_production1_tc_Config.ini"
        wegame_filter_cfg_path = docs_dir / "wegame_filter_Config.ini"
        wegame_filters_dir = docs_dir / "WeGameFilters"

        def _read_ini_lang(p_ini: Path) -> str:
            if not p_ini.is_file():
                return ""
            try:
                cur_sec = ""
                for ln in p_ini.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n").split("\n"):
                    s = ln.strip()
                    if not s or s.startswith(("#", ";")):
                        continue
                    if s.startswith("[") and s.endswith("]"):
                        cur_sec = s[1:-1].strip().upper()
                        continue
                    if cur_sec in ("", "LANGUAGE") and "=" in s:
                        k, v = s.split("=", 1)
                        if k.strip().lower() == "language":
                            return v.strip().strip('"').strip("'")
            except Exception:
                pass
            return ""

        tc_ini_exists = tc_ini_path.is_file()
        wegame_filter_cfg_exists = wegame_filter_cfg_path.is_file()
        wegame_filters_trap = wegame_filters_dir.is_dir()
        wegame_filters_files: list[str] = []
        if wegame_filters_trap:
            try:
                wegame_filters_files = sorted(f.name for f in wegame_filters_dir.glob("*.filter") if f.is_file())
            except Exception:
                wegame_filters_files = []

        ini_language = _read_ini_lang(ini_path)
        tc_ini_language = _read_ini_lang(tc_ini_path)
        if not ini_language and tc_ini_language:
            ini_language = tc_ini_language

        # 确定游戏安装目录与客户端类型
        saved_dir = str(game_dir or (self.cfg.get("poe2_game_dir") if self.cfg else "") or "").strip()
        installs = detect_poe2_installations()
        if not saved_dir and installs:
            saved_dir = installs[0]["path"]

        client_kind = "unknown"
        if saved_dir:
            from patch_manager import classify_poe2_install_realm

            det_realm = classify_poe2_install_realm(saved_dir)
            if det_realm == "cn":
                client_kind = "tencent_cn"
            elif (Path(saved_dir) / "Content.ggpk").is_file():
                client_kind = "standalone_ggpk"
            elif (Path(saved_dir) / "Bundles2" / "_.index.bin").is_file():
                client_kind = "steam_bundles2"
            elif det_realm == "global":
                client_kind = "steam_bundles2"
        elif self.cfg and self.cfg.get("realm") == "cn":
            client_kind = "tencent_cn"
        elif tc_ini_exists and not ini_path.is_file():
            client_kind = "tencent_cn"

        if client_kind == "tencent_cn" and tc_ini_language:
            ini_language = tc_ini_language

        # 检查 patch_state.json 与 price_patch_backups/<key>/poe2lab_sync_meta.json 及 cfg.price_patch_last_meta
        patch_state: dict[str, Any] = {}
        price_patch_active = False
        zh_patch_active = False
        zh_mode = ""

        if saved_dir and Path(saved_dir).is_dir():
            gp = Path(saved_dir)
            key = hashlib.sha1(str(gp.resolve()).lower().encode("utf-8", "ignore")).hexdigest()[:12]
            bak_dir = get_data_dir() / "price_patch_backups" / key
            for cand in (
                gp / "patch_state.json",
                bak_dir / "patch_state.json",
                bak_dir / "poe2lab_sync_meta.json",
            ):
                if cand.is_file():
                    try:
                        loaded = json.loads(cand.read_text(encoding="utf-8"))
                        if isinstance(loaded, dict):
                            patch_state.update(loaded)
                            price_patch_active = True
                    except Exception:
                        pass
            if (gp / ".poe2-zhtw-backups").exists():
                zh_patch_active = True

        last_meta = (self.cfg.get("price_patch_last_meta") if self.cfg else None) or {}
        if isinstance(last_meta, dict) and last_meta:
            if last_meta.get("base_items_patched") or last_meta.get("currency_patched") or last_meta.get("files_patched"):
                price_patch_active = True
            if last_meta.get("zh_active"):
                zh_patch_active = True
                zh_mode = str(last_meta.get("zh_mode") or "")

        if patch_state.get("zh_active"):
            zh_patch_active = True
            zh_mode = str(patch_state.get("zh_mode") or zh_mode)

        ini_low = ini_language.lower()
        if client_kind == "tencent_cn" or ini_low in ("zh-cn", "zh_cn", "simplified chinese"):
            rec_lang = "cn_zh"
        elif zh_patch_active and zh_mode == "zh_cn_full" and ini_low in ("zh-tw", "zh_tw", "ja-jp", "ja_jp"):
            rec_lang = "cn_zh"
        else:
            rec_lang = "global_en"

        rec_compat = bool(price_patch_active or rec_lang == "cn_zh")

        client_lbl = {
            "tencent_cn": "腾讯国服客户端",
            "steam_bundles2": "国际服客户端",
            "standalone_ggpk": "国际服独立客户端",
            "unknown": "未检测到游戏目录",
        }[client_kind]
        lang_lbl = "国服简体匹配" if rec_lang == "cn_zh" else "国际服英文匹配"
        patch_lbl = "已检测到游戏内物价补丁" if price_patch_active else "未检测到物价补丁"
        badge_text = f"{client_lbl} · {patch_lbl} · 推荐：{lang_lbl}" + (" + 显价防冲突" if rec_compat else "")
        advice_text = (
            "检测到你的客户端已启用物价显价或为国服环境，强烈建议保持「显价补丁防冲突开关」开启，防止地面/炸坟显价前后缀导致过滤器漏捡或报错。"
            if rec_compat
            else "当前为原生英文环境，可直接按精确底材名匹配；如后续开启地面显价补丁，勾选上方防冲突开关即可无缝兼容。"
        )

        wegame_filters_warning = ""
        if wegame_filters_trap or wegame_filter_cfg_exists:
            trapped_note = (
                f"（内含 {len(wegame_filters_files)} 份 .filter：{', '.join(wegame_filters_files[:3])}）"
                if wegame_filters_files
                else ""
            )
            wegame_filters_warning = (
                f"检测到 WeGame 过滤子目录 WeGameFilters\\{trapped_note} 或 wegame_filter_Config.ini："
                "PoE2 过滤器与自定义音频必须直接放在 Documents\\My Games\\Path of Exile 2\\ 根目录，"
                "误放入 WeGameFilters\\ 或开启 WeGame 云过滤接管会导致自定义过滤器/语音失效！"
            )
            advice_text = advice_text + " " + wegame_filters_warning

        return {
            "ok": True,
            "game_dir": saved_dir,
            "documents_dir": str(docs_dir),
            "client_kind": client_kind,
            "client_label": client_lbl,
            "ini_language": ini_language or "默认",
            "tc_ini_exists": tc_ini_exists,
            "tc_ini_path": str(tc_ini_path),
            "wegame_filter_config_exists": wegame_filter_cfg_exists,
            "wegame_filter_config_path": str(wegame_filter_cfg_path),
            "wegame_filters_trap": wegame_filters_trap,
            "wegame_filters_dir": str(wegame_filters_dir),
            "wegame_filters_files": wegame_filters_files,
            "wegame_filters_warning": wegame_filters_warning,
            "price_patch_active": price_patch_active,
            "zh_patch_active": zh_patch_active,
            "zh_mode": zh_mode,
            "recommended_server_lang": rec_lang,
            "recommended_compat_price_patch": rec_compat,
            "badge_text": badge_text,
            "advice_text": advice_text,
        }

    # =========================================================================
    # 已安装过滤器管理 & 一键装入游戏并热重载 (F6)
    # =========================================================================
    def list_installed_filters(self) -> list[dict[str, Any]]:
        if self.patch_manager is not None:
            return self.patch_manager.list_installed_filters()
        from patch_manager import get_poe2_documents_dir

        docs = get_poe2_documents_dir()
        if not docs.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for f in sorted(docs.glob("*.filter"), key=lambda x: x.stat().st_mtime, reverse=True):
                st_f = f.stat()
                rows.append({
                    "name": f.name,
                    "path": str(f),
                    "size_kb": round(st_f.st_size / 1024.0, 1),
                    "updated_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(st_f.st_mtime)),
                    "is_poe2lab": f.name.lower().startswith("poe2lab"),
                })
        except Exception:
            pass
        return rows

    def read_installed_filter(self, filename: str) -> dict[str, Any]:
        from patch_manager import get_poe2_documents_dir

        safe = Path(filename or "").name
        if not safe or not safe.lower().endswith(".filter"):
            return {"ok": False, "error": "仅支持读取 .filter 格式文件"}
        target = get_poe2_documents_dir() / safe
        if not target.is_file():
            return {"ok": False, "error": f"未找到过滤器文件：{safe}"}
        try:
            text = target.read_text(encoding="utf-8-sig", errors="replace")
            parsed = self.parse_filter_to_rules(text)
            return {
                "ok": True,
                "filename": safe,
                "filter_name": target.stem,
                "raw_text": text,
                "rule_count": parsed["rule_count"],
                "rules": parsed["rules"],
            }
        except Exception as exc:
            return {"ok": False, "error": f"读取过滤器失败：{str(exc)[:120]}"}

    def convert_installed_filter(
        self,
        filename: str,
        font_size_cfg: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self.patch_manager is not None:
            res = self.patch_manager.convert_existing_filter_for_price_patch(filename)
        else:
            from config_store import ConfigStore
            from patch_manager import PatchManager

            pm = PatchManager(self.cfg or ConfigStore())
            res = pm.convert_existing_filter_for_price_patch(filename)

        fs_cfg = _normalize_font_size_cfg(font_size_cfg)
        if res.get("ok") and fs_cfg.get("active") and res.get("path"):
            target = Path(str(res["path"]))
            if target.is_file():
                try:
                    raw_txt = target.read_text(encoding="utf-8-sig", errors="replace")
                    scaled_txt, scaled_cnt = apply_font_size_scale_to_filter_text(raw_txt, fs_cfg)
                    if scaled_cnt > 0:
                        if not scaled_txt.endswith("\n"):
                            scaled_txt += "\n"
                        tmp = target.with_name(f".{target.name}.poe2lab.tmp")
                        tmp.write_bytes(scaled_txt.lstrip("\ufeff").encode("utf-8"))
                        tmp.replace(target)
                    res["scaled_font_blocks"] = scaled_cnt
                    if scaled_cnt > 0:
                        res["message"] = (
                            str(res.get("message") or "").rstrip("！")
                            + f"；同步按「{_format_font_size_summary(fs_cfg)}」放大了 {scaled_cnt} 条显示规则框体！"
                        )
                except Exception:
                    pass
        return res

    def delete_installed_filter(self, filename: str) -> dict[str, Any]:
        if self.patch_manager is not None:
            return self.patch_manager.delete_installed_filter(filename)
        from config_store import ConfigStore
        from patch_manager import PatchManager

        pm = PatchManager(self.cfg or ConfigStore())
        return pm.delete_installed_filter(filename)

    def _custom_sounds_store_dir(self) -> Path:
        from config_store import get_data_dir

        d = get_data_dir() / "custom_sounds"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_uploaded_sound(self, item: dict[str, Any]) -> dict[str, Any]:
        """将用户上传的自定义音频持久化到本地 custom_sounds/（纯 ASCII 安全名）并记录原中文 display_name。"""
        if not isinstance(item, dict):
            return {"ok": False, "error": "无效的音频数据"}
        orig_name = str(item.get("display_name") or item.get("filename") or "").strip()
        safe_fn = make_safe_uploaded_sound_filename(str(item.get("filename") or orig_name))
        b64s = str(item.get("data_b64") or item.get("data_base64") or "")
        if not safe_fn or not b64s:
            return {"ok": False, "error": "仅支持 .wav / .mp3 / .ogg 音频文件"}
        if "," in b64s:
            b64s = b64s.split(",", 1)[1]
        try:
            raw_audio = base64.b64decode(b64s)
        except Exception:
            return {"ok": False, "error": "音频 Base64 解码失败"}
        if not (64 <= len(raw_audio) <= 2_500_000):
            return {"ok": False, "error": "音频文件大小需在 64B 至 2.5MB 之间"}
        sdir = self._custom_sounds_store_dir()
        (sdir / safe_fn).write_bytes(raw_audio)
        meta_path = sdir / "manifest.json"
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        ext = safe_fn.rsplit(".", 1)[-1].lower()
        mime = "audio/mpeg" if ext == "mp3" else ("audio/ogg" if ext == "ogg" else "audio/wav")
        meta[safe_fn] = {
            "filename": safe_fn,
            "display_name": orig_name or safe_fn,
            "mime": str(item.get("mime") or mime),
            "size": len(raw_audio),
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "item": meta[safe_fn]}

    def list_uploaded_sounds(self) -> list[dict[str, Any]]:
        sdir = self._custom_sounds_store_dir()
        meta_path = sdir / "manifest.json"
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        out: list[dict[str, Any]] = []
        for f in sorted(sdir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if not f.is_file() or not _AUDIO_EXT_RE.search(f.name):
                continue
            info = dict(meta.get(f.name) or {})
            ext = f.suffix.lower().lstrip(".")
            mime = "audio/mpeg" if ext == "mp3" else ("audio/ogg" if ext == "ogg" else "audio/wav")
            try:
                raw = f.read_bytes()
                b64 = base64.b64encode(raw).decode("ascii")
            except Exception:
                continue
            out.append({
                "filename": f.name,
                "display_name": str(info.get("display_name") or f.name),
                "mime": str(info.get("mime") or mime),
                "size": len(raw),
                "data_b64": b64,
            })
        return out[:12]

    def delete_uploaded_sound(self, filename: str) -> dict[str, Any]:
        safe_fn = make_safe_uploaded_sound_filename(filename) or Path(str(filename or "")).name
        if not safe_fn:
            return {"ok": False, "error": "无效文件名"}
        sdir = self._custom_sounds_store_dir()
        target = sdir / safe_fn
        if target.is_file():
            try:
                target.unlink()
            except Exception:
                pass
        meta_path = sdir / "manifest.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                meta.pop(safe_fn, None)
                meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
        return {"ok": True, "filename": safe_fn}

    def preview_voice_wav(self, text: str) -> dict[str, Any]:
        """用本机三级离线中文 TTS 引擎（SAPI5 44.1kHz -> WinRT OneCore -> 谐波兜底）合成单条试听 WAV 并返回 base64。"""
        from config_store import get_data_dir

        txt = str(text or "").strip()[:80]
        if not txt:
            return {"ok": False, "error": "播报台词为空"}
        cache_dir = get_data_dir() / "voice_preview_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha1(txt.encode("utf-8")).hexdigest()[:12]
        out_wav = cache_dir / f"preview_{h}.wav"
        engine = "cache"
        if not is_valid_pcm_wav(out_wav):
            jobs_file = cache_dir / f"job_{h}.json"
            jobs_file.write_text(json.dumps([{"path": str(out_wav), "rel": out_wav.name, "text": txt}], ensure_ascii=False), encoding="utf-8")
            ps_code = build_hardened_tts_ps_code(jobs_file)
            try:
                proc = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_code],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                    timeout=18,
                )
                out_s = (proc.stdout or "").strip()
                if ":" in out_s:
                    engine = out_s.split(":", 1)[0]
            except Exception:
                pass
            finally:
                try:
                    jobs_file.unlink()
                except Exception:
                    pass
            if not is_valid_pcm_wav(out_wav):
                out_wav.write_bytes(_synth_chime_wav_bytes("t0"))
                engine = "chime_fallback"
        try:
            raw = out_wav.read_bytes()
            return {
                "ok": True,
                "engine": engine,
                "mime": "audio/wav",
                "data_b64": base64.b64encode(raw).decode("ascii"),
            }
        except Exception as exc:
            return {"ok": False, "error": f"读取试听音频失败：{str(exc)[:100]}"}

    def _synthesize_voices_offline(
        self,
        docs_dir: Path,
        filter_text: str,
        voice_manifest: list[dict[str, str]],
        voice_lines: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """扫描过滤器中引用的全部扁平 poe2lab_v_*.wav，三级中文 TTS 引擎批量合成（44.1kHz PCM + 静音熔断），缺失则 44.1kHz 谐波兜底。"""
        from config_store import get_data_dir

        default_tier_spoken = {
            "poe2lab_v_tier_5d.wav": "掉落五神圣以上超级大货",
            "poe2lab_v_tier_1d.wav": "掉落一神圣以上大货",
            "poe2lab_v_tier_02d.wav": "掉落高价通货预兆",
            "poe2lab_v_tier_10e.wav": "掉落十崇高以上通货",
        }
        clip_map: dict[str, str] = {}
        for item in voice_manifest or []:
            raw_rel = str(item.get("rel_path") or "").strip()
            txt = str(item.get("text") or "").strip()
            if raw_rel and txt:
                flat_fn = migrate_audio_path(raw_rel)
                if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
                    clip_map[flat_fn] = txt
        for vk, vtxt in (voice_lines or {}).items():
            vc = str(vtxt or "").strip()
            if vc:
                vk_s = str(vk).strip()
                if vk_s.lower().endswith(".wav"):
                    flat_fn = migrate_audio_path(vk_s)
                else:
                    norm_vk = {"unique_hi": "unique", "waystone_hi": "waystone"}.get(vk_s, vk_s)
                    flat_fn = make_voice_filename("custom", norm_vk)
                if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
                    clip_map[flat_fn] = vc

        last_comment = ""
        for raw in (filter_text or "").replace("\r\n", "\n").split("\n"):
            s = raw.strip()
            if s.startswith("#"):
                t = s.lstrip("#").strip()
                if t and "====" not in t and "---" not in t:
                    last_comment = re.sub(r"[（(][^()（）]*[)）]", "", t).strip()
                continue
            m = re.search(r'CustomAlertSound(?:Optional)?\s+"((?:poe2lab_voice/|poe2lab_v_)[^"]+\.wav)"', s)
            if m:
                flat_fn = migrate_audio_path(m.group(1))
                clip_map.setdefault(flat_fn, default_tier_spoken.get(flat_fn) or (last_comment[:28] if last_comment else "高价值掉落提示"))

        if not clip_map:
            return {"ok": True, "count": 0, "fallback_count": 0, "engine": "none"}

        docs_dir.mkdir(parents=True, exist_ok=True)
        jobs = []
        for flat_fn, txt in clip_map.items():
            out_wav = docs_dir / flat_fn
            jobs.append({"path": str(out_wav), "rel": flat_fn, "text": txt})

        jobs_file = get_data_dir() / "voice_jobs.json"
        jobs_file.parent.mkdir(parents=True, exist_ok=True)
        jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        ps_code = build_hardened_tts_ps_code(jobs_file)
        engine_used = "fallback"
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_code],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
                timeout=45,
            )
            out_s = (proc.stdout or "").strip()
            if ":" in out_s:
                engine_used = out_s.split(":", 1)[0]
        except Exception:
            pass

        ready_cnt = 0
        fallback_cnt = 0
        for job in jobs:
            pw = Path(job["path"])
            if is_valid_pcm_wav(pw):
                ready_cnt += 1
                continue
            flat_fn = job["rel"]
            tier_hint = "t00" if ("5d" in flat_fn or "t00" in flat_fn) else ("t0" if ("1d" in flat_fn or "t0" in flat_fn or "item_" in flat_fn) else "t1")
            try:
                pw.write_bytes(_synth_chime_wav_bytes(tier_hint))
                ready_cnt += 1
                fallback_cnt += 1
            except Exception:
                pass
        return {"ok": ready_cnt > 0, "count": ready_cnt, "fallback_count": fallback_cnt, "engine": engine_used}

    def install_and_reload(
        self,
        filter_cfg: dict[str, Any],
        *,
        auto_reload: bool = True,
        market_snap: dict[str, Any] | None = None,
        target_hwnd: int = 0,
    ) -> dict[str, Any]:
        """离线编译 -> 原子写入无 BOM UTF-8 `.filter` -> 扁平根目录写入纯 ASCII 上传音效与 44.1kHz 中文语音 -> 可选 F6 热重载！"""
        from patch_manager import get_poe2_documents_dir, is_poe2_running

        compiled = self.compile_filter(filter_cfg, market_snap=market_snap)
        filter_text = str(compiled["filter_text"]).lstrip("\ufeff")
        filename = str(compiled["filename"])

        docs = get_poe2_documents_dir()
        docs.mkdir(parents=True, exist_ok=True)
        out_path = docs / filename
        tmp_path = out_path.with_name(f".{out_path.name}.poe2lab.tmp")
        tmp_path.write_bytes(filter_text.encode("utf-8"))
        tmp_path.replace(out_path)

        # 写入用户上传的本地自定义音效：直接落盘至 PoE2 根目录（纯 ASCII 扁平名，彻底淘汰子目录！）
        up_sounds = (filter_cfg or {}).get("uploaded_sounds") or []
        written_sounds: set[str] = set()
        if isinstance(up_sounds, list) and up_sounds:
            for u in up_sounds[:12]:
                if not isinstance(u, dict):
                    continue
                ufn = make_safe_uploaded_sound_filename(str(u.get("filename") or u.get("display_name") or ""))
                if not ufn:
                    continue
                b64s = str(u.get("data_b64") or u.get("data_base64") or "")
                if b64s:
                    if "," in b64s:
                        b64s = b64s.split(",", 1)[1]
                    try:
                        raw_audio = base64.b64decode(b64s)
                        if 64 <= len(raw_audio) <= 2_500_000:
                            (docs / ufn).write_bytes(raw_audio)
                            written_sounds.add(ufn)
                    except Exception:
                        pass
        # 若上传音频已持久化到本地 custom_sounds/ 且被过滤器引用但本次 payload 未携带字节，自动补拷贝到 PoE2 根目录
        try:
            sdir = self._custom_sounds_store_dir()
            for m in re.finditer(r'CustomAlertSound(?:Optional)?\s+"(poe2lab_s_[^"]+)"', filter_text):
                sfn = m.group(1)
                if sfn not in written_sounds and (sdir / sfn).is_file():
                    (docs / sfn).write_bytes((sdir / sfn).read_bytes())
                    written_sounds.add(sfn)
        except Exception:
            pass

        voice_res = self._synthesize_voices_offline(
            docs,
            filter_text,
            compiled.get("voice_manifest") or [],
            voice_lines=(filter_cfg or {}).get("voice_lines"),
        )

        reloaded = False
        reload_msg = ""
        if auto_reload:
            running, _ = is_poe2_running()
            if running:
                try:
                    from win_bridge import send_single_chat_command

                    ok_cmd, cmd_msg = send_single_chat_command("/reloaditemfilter", target_hwnd=target_hwnd)
                    reloaded = bool(ok_cmd)
                    reload_msg = cmd_msg or ("已向游戏发送热重载指令！" if ok_cmd else "请切回游戏按 F6 热重载")
                except Exception as exc:
                    reload_msg = f"请切回游戏按 F6 热重载（{str(exc)[:60]}）"
            else:
                reload_msg = "游戏暂未运行，进游戏后在选项中选中该过滤器即可生效"

        v_cnt = int(voice_res.get("count") or 0)
        voice_note = f" + 同步 {v_cnt} 条中文语音" if v_cnt else ""
        reload_note = "，并已向游戏发送热重载！" if reloaded else f"！（{reload_msg or '进游戏按 F6 即可热重载'}）"
        return {
            "ok": True,
            "filename": filename,
            "path": str(out_path),
            "lines": compiled["line_count"],
            "compat_price_patch": compiled["compat_price_patch"],
            "voice_count": v_cnt,
            "voice": voice_res,
            "reloaded": reloaded,
            "reload_message": reload_msg,
            "lint": compiled["lint"],
            "filters": self.list_installed_filters(),
            "message": f"⚡ 已一键装入「{filename}」（{compiled['line_count']} 行{voice_note}）{reload_note}",
        }


# 模块级便捷函数（供脚本、测试或轻量调用直接使用）
_DEFAULT_ENGINE: OfflineFilterEngine | None = None


def get_default_engine() -> OfflineFilterEngine:
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None:
        _DEFAULT_ENGINE = OfflineFilterEngine()
    return _DEFAULT_ENGINE


def compile_filter(filter_cfg: dict[str, Any], market_snap: dict[str, Any] | None = None) -> dict[str, Any]:
    return get_default_engine().compile_filter(filter_cfg, market_snap=market_snap)


def simulate_drops(
    filter_text: str,
    drops: list[dict[str, Any]] | None = None,
    *,
    area_level: int = 79,
    server_lang: str = "global_en",
) -> dict[str, Any]:
    return get_default_engine().simulate_drops(filter_text, drops, area_level=area_level, server_lang=server_lang)


def lint_filter_text(raw_text: str, server_lang: str = "global_en") -> dict[str, Any]:
    return get_default_engine().lint_filter_text(raw_text, server_lang=server_lang)


def parse_filter_to_rules(raw_text: str) -> dict[str, Any]:
    return get_default_engine().parse_filter_to_rules(raw_text)


def parse_pasted_item_to_drop(raw_text: str, server_lang: str = "global_en") -> dict[str, Any]:
    return get_default_engine().parse_pasted_item_to_drop(raw_text, server_lang=server_lang)


def detect_client_filter_env(game_dir: str = "") -> dict[str, Any]:
    return get_default_engine().detect_client_filter_env(game_dir=game_dir)


def install_and_reload(
    filter_cfg: dict[str, Any],
    *,
    auto_reload: bool = True,
    market_snap: dict[str, Any] | None = None,
    target_hwnd: int = 0,
) -> dict[str, Any]:
    return get_default_engine().install_and_reload(
        filter_cfg,
        auto_reload=auto_reload,
        market_snap=market_snap,
        target_hwnd=target_hwnd,
    )


def preview_voice_wav(text: str) -> dict[str, Any]:
    return get_default_engine().preview_voice_wav(text)


def save_uploaded_sound(item: dict[str, Any]) -> dict[str, Any]:
    return get_default_engine().save_uploaded_sound(item)


def list_uploaded_sounds() -> list[dict[str, Any]]:
    return get_default_engine().list_uploaded_sounds()


def delete_uploaded_sound(filename: str) -> dict[str, Any]:
    return get_default_engine().delete_uploaded_sound(filename)
