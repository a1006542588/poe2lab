"""流放实验室桌面助手 · 一站式客户端汉化 / 掉落过滤 / 稳帧 INI / 油猴脚本管理引擎 (v1.2.0).

核心能力：
1. 严格仅识别《流放之路 2》（Steam / Epic / 官服独立端 / 腾讯国服降临），绝不误触流放之路 1。
2. Win32 SHGetFolderPathW 精准定位真实「我的文档」（完美兼容 OneDrive 重定向）下的过滤器与 INI 目录。
3. 国际服 Steam 客户端一键中文（内置 MIT 开源原生补丁子引擎 poe2_zh_patcher.exe，支持只读体检、自动备份、过场字幕与一键无损还原）。
4. 掉落过滤一键同步 poe2lab.cc 最新 1.0 实时市价分档并直接写入游戏目录（支持按 F6 秒重载 + 过滤文件管理）。
5. poe2_production_Config.ini 稳帧/画质补丁按 Section 无损合并（保留玩家全部键位与登录态）+ 原始备份一键还原。
6. 网页市集 & poe.ninja 零风险汉化油猴脚本一键导出。
"""
from __future__ import annotations

import base64
import ctypes
import io
import json
import math
import os
import re
import shutil
import ssl
import stat
import struct
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any

from config_store import APP_VERSION, ConfigStore, get_data_dir
try:
    from ssl_helper import create_ssl_context
except Exception:
    def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
        return ssl.create_default_context()
from log_watcher import (
    _detect_running_poe2_dirs,
    _is_poe2_game_dir,
    _registry_poe2_roots,
    _steam_library_roots,
    classify_poe2_dir_realm,
    is_likely_poe1_path,
)

CREATE_NO_WINDOW = 0x08000000
CSIDL_PERSONAL = 5  # My Documents (handles OneDrive redirection accurately)

INI_PRESETS: dict[str, dict[str, Any]] = {
    "fps_turbo": {
        "label": "团战极致稳帧（中低配 / 裂隙迷雾满油推荐）",
        "desc": "开启 DirectX12 + 动态分辨率(60FPS) + 粒子动态剔除 + 隐藏被过滤地面物品 + 低光影/屏幕空间特效 + 精简界面动画与小血条，大幅缓解裂隙/深渊掉帧。",
        "sections": {
            "DISPLAY": {
                "renderer_type": "DirectX12",
                "use_dynamic_resolution": "true",
                "dynamic_resolution_fps": "60",
                "use_dynamic_particle_culling2": "true",
                "shadow_type": "Low",
                "global_illumination_detail": "0",
                "light_quality": "0",
                "screenspace_effects": "0",
                "screenspace_effects_resolution": "0",
                "water_detail": "0",
                "texture_filtering": "1",
                "bloom_strength": "0.25",
                "vsync": "Off",
                "framerate_limit_enabled": "true",
                "framerate_limit": "144",
                "background_framerate_limit_enabled": "true",
                "background_framerate_limit": "30",
                "screen_shake_v2": "false",
                "time_manipulation_effects": "false",
            },
            "SOUND": {
                "reverb_enabled2": "false",
                "channel_count": "low",
                "ambient_sound_volume2": "0",
            },
            "NETWORKING": {
                "networking_type": "lockstep",
            },
            "GENERAL": {
                "engine_multithreading_mode": "enabled",
            },
            "UI": {
                "hide_all_filtered_ground_items": "true",
                "reduce_user_interface_animations": "true",
                "show_enemy_mini_life_bars": "false",
                "show_ally_mini_life_bars": "false",
            },
        },
    },
    "balanced": {
        "label": "画质帧率均衡（主流独显日常推荐）",
        "desc": "保留清晰暗黑质感与基础光影，同时启用 DX12 多核线程、粒子动态剔除与隐藏被过滤地面物品，兼顾流畅度与画面表现。",
        "sections": {
            "DISPLAY": {
                "renderer_type": "DirectX12",
                "use_dynamic_resolution": "true",
                "dynamic_resolution_fps": "60",
                "use_dynamic_particle_culling2": "true",
                "shadow_type": "Low",
                "global_illumination_detail": "1",
                "light_quality": "1",
                "screenspace_effects": "1",
                "screenspace_effects_resolution": "1",
                "water_detail": "1",
                "texture_filtering": "4",
                "bloom_strength": "0.5",
                "vsync": "Off",
                "framerate_limit_enabled": "true",
                "framerate_limit": "165",
                "background_framerate_limit_enabled": "true",
                "background_framerate_limit": "30",
                "screen_shake_v2": "false",
                "time_manipulation_effects": "false",
            },
            "SOUND": {
                "reverb_enabled2": "false",
                "channel_count": "medium",
                "ambient_sound_volume2": "35",
            },
            "NETWORKING": {
                "networking_type": "lockstep",
            },
            "GENERAL": {
                "engine_multithreading_mode": "enabled",
            },
            "UI": {
                "hide_all_filtered_ground_items": "true",
                "reduce_user_interface_animations": "true",
                "show_ally_mini_life_bars": "false",
            },
        },
    },
    "high_refresh": {
        "label": "高刷高清流畅（高端显卡 144Hz+ 推荐）",
        "desc": "关闭动态降分辨率保持原生锐利画质，开启 DX12 多核线程、高阴影与隐藏被过滤地面物品，保障高刷稳定输出。",
        "sections": {
            "DISPLAY": {
                "renderer_type": "DirectX12",
                "use_dynamic_resolution": "false",
                "dynamic_resolution_fps": "60",
                "use_dynamic_particle_culling2": "true",
                "shadow_type": "High",
                "global_illumination_detail": "2",
                "light_quality": "2",
                "screenspace_effects": "2",
                "screenspace_effects_resolution": "1",
                "water_detail": "1",
                "texture_filtering": "8",
                "bloom_strength": "0.65",
                "vsync": "Off",
                "framerate_limit_enabled": "true",
                "framerate_limit": "144",
                "background_framerate_limit_enabled": "true",
                "background_framerate_limit": "30",
                "screen_shake_v2": "false",
                "time_manipulation_effects": "true",
            },
            "SOUND": {
                "reverb_enabled2": "true",
                "channel_count": "high",
                "ambient_sound_volume2": "50",
            },
            "NETWORKING": {
                "networking_type": "lockstep",
            },
            "GENERAL": {
                "engine_multithreading_mode": "enabled",
            },
            "UI": {
                "hide_all_filtered_ground_items": "true",
            },
        },
    },
}

FALLBACK_FILTER_TEMPLATE_EN = """# ==============================================================================
# PoE2 Lab · Offline Fallback 1.0 Loot Filter (Global EN | {strictness})
# ==============================================================================

Show
    Class == "Stackable Currency"
    BaseType == "Mirror of Kalandra" "Divine Orb" "Hinekora's Lock" "Perfect Jeweller's Orb" "Fracturing Orb" "Greater Jeweller's Orb"
    SetFontSize 45
    SetTextColor 255 0 0 255
    SetBorderColor 255 0 0 255
    SetBackgroundColor 255 255 255 255
    PlayAlertSound 6 300
    PlayEffect Red
    MinimapIcon 0 Red Star

Show
    Class == "Stackable Currency" "Omen" "Augment"
    SetFontSize 38
    SetTextColor 255 215 110 255
    SetBorderColor 255 215 110 255
    SetBackgroundColor 30 22 14 245
    PlayAlertSound 1 240
    PlayEffect Yellow Temp
    MinimapIcon 1 Yellow Diamond

Show
    Rarity == Unique
    SetFontSize 38
    SetTextColor 255 140 40 255
    SetBorderColor 255 140 40 255
    SetBackgroundColor 42 18 8 240
    PlayAlertSound 3 260
    PlayEffect Orange
    MinimapIcon 1 Brown Star

Show
    Class == "Waystones"
    WaystoneTier >= {min_tier}
    SetFontSize 36
    SetTextColor 126 230 221 255
    SetBorderColor 126 230 221 255
    SetBackgroundColor 14 28 32 235
    PlayAlertSound 2 220
    PlayEffect Cyan
    MinimapIcon 1 Cyan Triangle

Show
    Class == "Pinnacle Keys" "Vault Keys" "Coin" "Expedition Logbook" "Jewels" "Support Gems"
    SetFontSize 40
    SetTextColor 255 230 150 255
    SetBorderColor 242 206 132 255
    SetBackgroundColor 38 22 52 240
    PlayAlertSound 4 240
    PlayEffect Purple

Show
    BaseType == "Gold"
    StackSize >= {min_gold}
    SetFontSize 30
    SetTextColor 235 205 130 255
    SetBackgroundColor 18 15 12 190

Show
    Rarity >= Rare
    SetFontSize 32
    SetBorderColor 216 168 90 190
"""

FALLBACK_FILTER_TEMPLATE_CN = """# ==============================================================================
# 流放实验室 PoE2 Lab · 腾讯国服 1.0 离线保底掉落过滤器 ({strictness})
# ==============================================================================

Show
    Class == "可堆叠通货"
    BaseType == "卡兰德的魔镜" "神圣石" "辛格拉的发辫" "完美工匠石" "破溃宝珠" "高等工匠石"
    SetFontSize 45
    SetTextColor 255 0 0 255
    SetBorderColor 255 0 0 255
    SetBackgroundColor 255 255 255 255
    PlayAlertSound 6 300
    PlayEffect Red
    MinimapIcon 0 Red Star

Show
    Class == "可堆叠通货" "预兆" "增幅器"
    SetFontSize 38
    SetTextColor 255 215 110 255
    SetBorderColor 255 215 110 255
    SetBackgroundColor 30 22 14 245
    PlayAlertSound 1 240
    PlayEffect Yellow Temp
    MinimapIcon 1 Yellow Diamond

Show
    Rarity == Unique
    SetFontSize 38
    SetTextColor 255 140 40 255
    SetBorderColor 255 140 40 255
    SetBackgroundColor 42 18 8 240
    PlayAlertSound 3 260
    PlayEffect Orange
    MinimapIcon 1 Brown Star

Show
    Class == "引路石"
    WaystoneTier >= {min_tier}
    SetFontSize 36
    SetTextColor 126 230 221 255
    SetBorderColor 126 230 221 255
    SetBackgroundColor 14 28 32 235
    PlayAlertSound 2 220
    PlayEffect Cyan
    MinimapIcon 1 Cyan Triangle

Show
    Class == "石板" "巅峰钥匙" "地图碎片" "珠宝" "辅助宝石"
    SetFontSize 40
    SetTextColor 255 230 150 255
    SetBorderColor 242 206 132 255
    SetBackgroundColor 38 22 52 240
    PlayAlertSound 4 240
    PlayEffect Purple

Show
    BaseType == "金币"
    StackSize >= {min_gold}
    SetFontSize 30
    SetTextColor 235 205 130 255
    SetBackgroundColor 18 15 12 190

Show
    Rarity >= Rare
    SetFontSize 32
    SetBorderColor 216 168 90 190
"""


def _synth_chime_wav_bytes(tier: str = "t1") -> bytes:
    """纯 Python 零依赖生成 44.1kHz 16-bit PCM 谐波提示音 WAV，作为 Windows TTS 缺失时的保底语音文件。"""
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


def _resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def get_documents_dir() -> Path:
    """使用 Win32 SHGetFolderPathW 获取真实 Windows「我的文档」（自动兼容 OneDrive 重定向）。"""
    try:
        buf = ctypes.create_unicode_buffer(260)
        rc = ctypes.windll.shell32.SHGetFolderPathW(0, CSIDL_PERSONAL, 0, 0, buf)
        if rc == 0 and buf.value:
            p = Path(buf.value)
            if p.exists():
                return p
    except Exception:
        pass
    home = Path.home()
    for cand in (home / "Documents", home / "OneDrive" / "Documents"):
        if cand.exists():
            return cand
    return home / "Documents"


def get_poe2_documents_dir() -> Path:
    """获取 PoE2 配置文件与掉落过滤器目录（Documents\\My Games\\Path of Exile 2）。"""
    docs = get_documents_dir()
    primary = docs / "My Games" / "Path of Exile 2"
    if primary.exists():
        return primary
    # 检查腾讯国服是否创建了中文文档子目录
    for alt_name in ("流放之路：降临", "流放之路降临", "Path of Exile 2"):
        alt = docs / "My Games" / alt_name
        if alt.exists():
            return alt
    return primary


def get_long_path_name(path_str: str) -> str:
    """将 Windows 8.3 短路径（如 C:\\Users\\XXXX~1\\...）规范化为真实 Win32 长路径，彻底杜绝短路径报错。"""
    s = str(path_str or "").strip()
    if not s or os.name != "nt":
        return s
    try:
        k32 = ctypes.windll.kernel32
        buf_len = k32.GetLongPathNameW(s, None, 0)
        if buf_len > 0:
            buf = ctypes.create_unicode_buffer(buf_len + 2)
            out_len = k32.GetLongPathNameW(s, buf, buf_len + 2)
            if out_len > 0:
                return buf.value
    except Exception:
        pass
    return s


def safe_rmtree(path: Path | str) -> None:
    """安全删除目录（支持 Win32 `\\\\?\\` 超 260 字符长路径、自动清除只读属性、绝不跟随目录联接）。"""
    p_str = str(path or "").strip()
    if not p_str:
        return
    p = Path(get_long_path_name(p_str))
    if not p.exists():
        return

    def _on_rm_error(func: Any, fpath: str, _exc_info: Any) -> None:
        try:
            os.chmod(fpath, stat.S_IWRITE | stat.S_IREAD)
            func(fpath)
        except Exception:
            pass

    target = str(p.resolve())
    if os.name == "nt" and not target.startswith("\\\\?\\") and len(target) >= 200:
        target = ("\\\\?\\UNC\\" + target[2:]) if target.startswith("\\\\") else ("\\\\?\\" + target)
    try:
        shutil.rmtree(target, onerror=_on_rm_error)
    except Exception:
        try:
            shutil.rmtree(str(p), ignore_errors=True)
        except Exception:
            pass


def _is_poe2_running_win32(target_game_dir: str = "") -> tuple[bool, list[str]] | None:
    """使用 Win32 Toolhelp32 + QueryFullProcessImageNameW + GetExitCodeProcess 精准检测目标目录的游戏/启动器进程。

    相比 tasklist：
    - 排除已确认退出但被其他程序持有句柄的僵尸残留进程 (`exit_code != STILL_ACTIVE`)；
    - 指定 `target_game_dir` 时，不再误把 PoE1 或另一盘符的客户端当成当前目标目录；
    - 仅当 `Client.exe` 位于当前目标游戏目录内时拦截（覆盖国服 WeGame 启动器，绝不误拦其他软件的 Client.exe）；
    - 若 PathOfExile* 进程仍在运行且路径不可读（如腾讯 ACE 保护），安全按运行中处理以防写损文件。
    """
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes

        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(wintypes.ULONG)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetExitCodeProcess.restype = wintypes.BOOL
        k32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        target_norm = ""
        if (target_game_dir or "").strip():
            try:
                target_norm = os.path.normcase(
                    os.path.abspath(get_long_path_name(target_game_dir.strip()))
                ).rstrip("\\/") + os.sep
            except Exception:
                target_norm = ""

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return None
        hits: list[str] = []
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                name = str(pe.szExeFile or "").strip()
                low = name.lower()
                if low and ("poe2lab" not in low) and ("poe2_zh_patcher" not in low) and ("poe2_price" not in low):
                    is_dedicated = ("pathofexile" in low) or low.startswith(("poe2client", "poe2.exe", "poe2-"))
                    is_client = low == "client.exe"
                    if is_dedicated or (is_client and bool(target_norm)):
                        pid = int(pe.th32ProcessID)
                        hproc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                        still_alive = True
                        img_path = ""
                        if hproc:
                            try:
                                exit_code = wintypes.DWORD(STILL_ACTIVE)
                                if k32.GetExitCodeProcess(hproc, ctypes.byref(exit_code)):
                                    if int(exit_code.value) != STILL_ACTIVE:
                                        still_alive = False
                                if still_alive:
                                    sz = wintypes.DWORD(1024)
                                    buf = ctypes.create_unicode_buffer(1024)
                                    if k32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
                                        img_path = os.path.normcase(
                                            os.path.abspath(get_long_path_name(buf.value))
                                        )
                            finally:
                                k32.CloseHandle(hproc)
                        if still_alive:
                            if target_norm:
                                if img_path:
                                    if img_path.startswith(target_norm):
                                        hits.append(name)
                                elif is_dedicated:
                                    # ACE 等保护导致无法读镜像路径的 PathOfExile* 进程：保守视为运行中防写坏文件
                                    hits.append(name)
                            elif is_dedicated:
                                hits.append(name)
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)
        return (len(hits) > 0, sorted(set(hits)))
    except Exception:
        return None


def is_poe2_running(target_game_dir: str = "") -> tuple[bool, list[str]]:
    """检测《流放之路 2》游戏进程是否在运行（支持按目标游戏目录精准隔离 + 排除僵尸残留 + 拦截目标目录 Client.exe）。"""
    win32_res = _is_poe2_running_win32(target_game_dir=target_game_dir)
    if win32_res is not None:
        return win32_res
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="gbk",
            errors="ignore",
            creationflags=CREATE_NO_WINDOW,
            timeout=5,
        )
        hits: list[str] = []
        for ln in (proc.stdout or "").splitlines():
            parts = [x.strip('"') for x in ln.split(",")]
            if not parts:
                continue
            name = parts[0].strip()
            low = name.lower()
            if "poe2lab" in low or "poe2_zh_patcher" in low or "poe2_price" in low:
                continue
            if "pathofexile" in low or low.startswith(("poe2client", "poe2.exe", "poe2-")):
                hits.append(name)
        return (len(hits) > 0, sorted(set(hits)))
    except Exception:
        return False, []


def classify_poe2_install_realm(game_dir: str) -> str:
    """识别《流放之路 2》游戏目录所属服区：返回 'cn' / 'global' / 'unknown'（磁盘真实指纹优先，免疫中文路径误判）。"""
    return classify_poe2_dir_realm(game_dir)


def detect_game_dir_for_realm(
    realm: str,
    installs: list[dict[str, Any]] | None = None,
) -> str:
    """遍历本机探测到的 PoE2 安装目录，按 classify_poe2_install_realm 优先返回匹配目标服区的游戏根目录；无匹配则返回空串。"""
    target_r = "cn" if str(realm or "").strip().lower() == "cn" else "global"
    items = list(installs) if installs is not None else detect_poe2_installations()
    for inst in items:
        if not isinstance(inst, dict):
            continue
        p = str(inst.get("path") or "").strip()
        if not p:
            continue
        det = classify_poe2_install_realm(p)
        if det == "unknown":
            if inst.get("kind") == "tencent_cn" or inst.get("realm") == "cn":
                det = "cn"
            elif inst.get("kind") in ("steam_bundles2", "standalone_ggpk") or inst.get("realm") == "global":
                det = "global"
        if det == target_r:
            return p
    return ""


def detect_poe2_installations() -> list[dict[str, Any]]:
    """自动全盘探测《流放之路 2》安装目录（区分 Steam/Epic 国际服、独立官服与 WeGame 国服，严格排除 1 代）。"""
    drives = [f"{chr(c)}:\\" for c in range(ord("C"), ord("Z") + 1) if Path(f"{chr(c)}:\\").exists()]
    rel_dirs = [
        r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2",
        r"Program Files\Steam\steamapps\common\Path of Exile 2",
        r"SteamLibrary\steamapps\common\Path of Exile 2",
        r"Steam\steamapps\common\Path of Exile 2",
        r"Games\SteamLibrary\steamapps\common\Path of Exile 2",
        r"Program Files (x86)\Grinding Gear Games\Path of Exile 2",
        r"Program Files\Grinding Gear Games\Path of Exile 2",
        r"Grinding Gear Games\Path of Exile 2",
        r"Program Files\Epic Games\Path of Exile 2",
        r"Program Files\Epic Games\PathOfExile2",
        r"Program Files (x86)\Epic Games\Path of Exile 2",
        r"Program Files (x86)\Epic Games\PathOfExile2",
        r"Epic Games\Path of Exile 2",
        r"Epic Games\PathOfExile2",
        r"WeGameApps\rail_apps\流放之路：降临",
        r"WeGameApps\rail_apps\流放之路降临",
        r"WeGameApps\rail_apps\流放之路2",
        r"WeGameApps\rail_apps\Path of Exile 2",
        r"Program Files (x86)\WeGameApps\rail_apps\流放之路：降临",
        r"Tencent\WeGameApps\rail_apps\流放之路：降临",
    ]
    candidates: list[Path] = []
    candidates.extend(_detect_running_poe2_dirs())
    for rroot in _registry_poe2_roots():
        candidates.append(rroot)
        try:
            for ch in rroot.iterdir():
                if ch.is_dir() and _is_poe2_game_dir(ch):
                    candidates.append(ch)
        except Exception:
            pass
    for lib in _steam_library_roots():
        candidates.append(lib / "Path of Exile 2")
    for drv in drives:
        for rel in rel_dirs:
            candidates.append(Path(drv) / rel)
        for prel in (
            r"Program Files\Epic Games",
            r"Program Files (x86)\Epic Games",
            r"Epic Games",
            r"WeGameApps\rail_apps",
            r"Program Files (x86)\WeGameApps\rail_apps",
            r"Program Files\WeGameApps\rail_apps",
            r"Tencent\WeGameApps\rail_apps",
            r"Games\WeGameApps\rail_apps",
        ):
            wg = Path(drv) / prel
            if wg.exists() and wg.is_dir():
                try:
                    for ch in wg.iterdir():
                        if ch.is_dir() and _is_poe2_game_dir(ch):
                            candidates.append(ch)
                except Exception:
                    pass

    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for d in candidates:
        try:
            if not (d.exists() and d.is_dir()):
                continue
            # 若为 Epic 包装目录，自动下探至 PathOfExile2\Bundles2
            if not (d / "Bundles2" / "_.index.bin").is_file() and (d / "PathOfExile2" / "Bundles2" / "_.index.bin").is_file():
                d = d / "PathOfExile2"
            s = str(d.resolve())
            if is_likely_poe1_path(s) or s.lower() in seen:
                continue
            has_bundles = (d / "Bundles2" / "_.index.bin").is_file()
            has_ggpk = (d / "Content.ggpk").is_file()
            if not (has_bundles or has_ggpk or (d / "logs" / "Client.txt").is_file()):
                continue
            seen.add(s.lower())
            inst_realm = classify_poe2_install_realm(s)
            is_cn = inst_realm == "cn"
            if is_cn:
                kind = "tencent_cn"
                label = "腾讯 WeGame 国服（自带简体中文）"
            elif has_bundles:
                kind = "steam_bundles2"
                label = "Steam / Epic 国际服（支持一键客户端中文补丁）"
            else:
                kind = "standalone_ggpk"
                label = "官网独立端国际服 Content.ggpk（支持一键客户端中文补丁）"
            found.append({
                "path": s,
                "kind": kind,
                "realm": "cn" if is_cn else (inst_realm if inst_realm != "unknown" else "global"),
                "label": label,
                "supports_client_zh": bool((has_bundles or has_ggpk) and not is_cn),
                "has_bundles": has_bundles,
                "has_ggpk": has_ggpk,
            })
        except Exception:
            continue
    # Steam/Epic 国际服排在前面便于国际服玩家直接操作
    found.sort(key=lambda x: (0 if x["supports_client_zh"] else 1, x["path"]))
    return found


def _merge_ini_text(orig_text: str, updates: dict[str, dict[str, str]]) -> str:
    """按 INI [SECTION] 无损合并目标键值，100% 保留原有键位绑定、账号与未提及的设置项。"""
    lines = (orig_text or "").replace("\r\n", "\n").split("\n")
    if lines == [""]:
        lines = []

    pending: dict[str, dict[str, str]] = {sec.upper(): dict(kv) for sec, kv in updates.items()}
    sec_orig_case: dict[str, str] = {sec.upper(): sec for sec in updates.keys()}
    out_lines: list[str] = []
    cur_sec = ""

    def _flush_remaining_for_sec(sec_key: str) -> None:
        rem = pending.get(sec_key)
        if not rem:
            return
        for k, v in rem.items():
            out_lines.append(f"{k}={v}")
        rem.clear()

    for ln in lines:
        stripped = ln.strip()
        m_sec = re.match(r"^\[([^\]]+)\]\s*$", stripped)
        if m_sec:
            if cur_sec:
                _flush_remaining_for_sec(cur_sec)
            cur_sec = m_sec.group(1).strip().upper()
            out_lines.append(ln)
            continue
        if cur_sec and cur_sec in pending and "=" in stripped and not stripped.startswith(("#", ";")):
            k_part = stripped.split("=", 1)[0].strip()
            matched_k = next((pk for pk in list(pending[cur_sec].keys()) if pk.lower() == k_part.lower()), None)
            if matched_k is not None:
                out_lines.append(f"{k_part}={pending[cur_sec].pop(matched_k)}")
                continue
        out_lines.append(ln)

    if cur_sec:
        _flush_remaining_for_sec(cur_sec)

    # 追加原文件里尚不存在的新 Section
    for sec_key, rem in pending.items():
        if not rem:
            continue
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.append(f"[{sec_orig_case.get(sec_key, sec_key)}]")
        for k, v in rem.items():
            out_lines.append(f"{k}={v}")

    return "\r\n".join(out_lines).rstrip("\r\n") + "\r\n"


def _has_unified_bundle_tool() -> bool:
    mod_dir = Path(__file__).resolve().parent
    for cand in (
        _resource_path("assets/poe2lab_bundle_tool.exe"),
        mod_dir / "assets" / "poe2lab_bundle_tool.exe",
        mod_dir / "bundle_tool_rs" / "target" / "release" / "poe2lab_bundle_tool.exe",
    ):
        if cand.is_file():
            return True
    return False


def ensure_subtitles_enabled_in_ini(
    backups_dir: Path | None = None,
    ini_path: Path | None = None,
) -> bool:
    """安全无损合并 [GENERAL] enable_subtitles=true 到 poe2_production_Config.ini（仅当 INI 已存在时生效）。

    - 首次修改前自动创建 poe2_production_Config.ini.orig.bak 备份；
    - 绝不触碰键位、画质、登录态等任何其他字段；
    - 若玩家尚未启动过游戏生成 INI，则静默跳过并返回 False。
    """
    try:
        target_ini = ini_path if ini_path is not None else (get_poe2_documents_dir() / "poe2_production_Config.ini")
        if not target_ini.is_file():
            return False
        orig_text = target_ini.read_text(encoding="utf-8", errors="ignore")
        merged = _merge_ini_text(orig_text, {"GENERAL": {"enable_subtitles": "true"}})
        if merged.replace("\r\n", "\n") == orig_text.replace("\r\n", "\n"):
            return True
        bdir = backups_dir if backups_dir is not None else (get_data_dir() / "backups")
        bdir.mkdir(parents=True, exist_ok=True)
        orig_bak = bdir / "poe2_production_Config.ini.orig.bak"
        if not orig_bak.exists():
            shutil.copy2(target_ini, orig_bak)
        shutil.copy2(target_ini, bdir / "poe2_production_Config.ini.latest.bak")
        tmp = target_ini.with_name(f".{target_ini.name}.poe2lab.tmp")
        tmp.write_bytes(merged.encode("utf-8"))
        tmp.replace(target_ini)
        return True
    except Exception:
        return False


_FORBIDDEN_GLOBAL_INI_LANGS: frozenset[str] = frozenset({
    "zh-cn",
    "zh_cn",
    "zh-hans",
    "zh_hans",
    "zh-hans-cn",
    "simplified chinese",
    "简体中文",
})


def sync_global_ini_language_for_slot(
    *,
    slot: str = "native_zhtw",
    backups_dir: Path | None = None,
    ini_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """在国际服汉化切换入口槽位时平滑迁移 poe2_production_Config.ini 语言配置。

    - slot == "native_zhtw"：若 INI 当前为旧补丁遗留的 `ja-JP`（或非法 `zh-CN`），自动改为 `zh-TW`（原生入口，内置 `/` 市集立刻恢复英文不串日语！）；
    - slot == "ja_jp"：若 INI 当前为 `zh-TW`（或非法 `zh-CN`），自动改为 `ja-JP`；
    - 保留全部其他配置项并先备份 `.orig.bak`。
    """
    targets = list(ini_paths) if ini_paths is not None else find_all_global_poe2_config_inis()
    want_lang = "ja-JP" if slot == "ja_jp" else "zh-TW"
    from_langs = {"zh-tw", "zh_tw", "zh-cn", "zh_cn"} if slot == "ja_jp" else {"ja-jp", "ja_jp", "zh-cn", "zh_cn"}
    bdir = backups_dir if backups_dir is not None else (get_data_dir() / "backups")
    migrated_files: list[str] = []
    old_values: list[str] = []
    for target_ini in targets:
        if not target_ini.is_file():
            continue
        try:
            orig_text = target_ini.read_text(encoding="utf-8", errors="ignore")
            lines = orig_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            cur_sec = ""
            changed = False
            out_lines: list[str] = []
            for ln in lines:
                s = ln.strip()
                if s.startswith("[") and s.endswith("]"):
                    cur_sec = s[1:-1].strip().upper()
                    out_lines.append(ln)
                    continue
                if cur_sec in ("", "LANGUAGE") and "=" in s and not s.startswith((";", "#")):
                    k, v = ln.split("=", 1)
                    k_clean = k.strip()
                    if k_clean.lower() == "language":
                        raw_v = v.strip().strip('"').strip("'")
                        if raw_v.lower() in from_langs:
                            changed = True
                            if raw_v not in old_values:
                                old_values.append(raw_v)
                            out_lines.append(f"{k_clean}={want_lang}")
                            continue
                out_lines.append(ln)
            if not changed:
                continue
            new_text = "\r\n".join(out_lines).rstrip("\r\n") + "\r\n"
            bdir.mkdir(parents=True, exist_ok=True)
            orig_bak = bdir / "poe2_production_Config.ini.orig.bak"
            if not orig_bak.exists():
                shutil.copy2(target_ini, orig_bak)
            try:
                os.chmod(target_ini, 0o666)
            except Exception:
                pass
            tmp = target_ini.with_name(f".{target_ini.name}.poe2lab.tmp")
            tmp.write_bytes(new_text.encode("utf-8"))
            tmp.replace(target_ini)
            migrated_files.append(str(target_ini))
        except Exception:
            pass
    return {"migrated": bool(migrated_files), "files": migrated_files, "old_values": old_values, "target_lang": want_lang}


def find_all_global_poe2_config_inis() -> list[Path]:
    """定位所有可能的国际服 PoE2 配置文件 poe2_production_Config.ini（兼容 OneDrive 重定向，严格排除国服文档目录）。"""
    doc_roots: list[Path] = []
    try:
        doc_roots.append(get_documents_dir())
    except Exception:
        pass
    home = Path.home()
    doc_roots.extend([
        home / "Documents",
        home / "OneDrive" / "Documents",
    ])
    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        val = (os.environ.get(env_key) or "").strip()
        if val:
            doc_roots.append(Path(val) / "Documents")

    found: list[Path] = []
    seen: set[str] = set()
    for root in doc_roots:
        cand = root / "My Games" / "Path of Exile 2" / "poe2_production_Config.ini"
        if not cand.is_file():
            continue
        try:
            key = str(cand.resolve()).lower()
        except Exception:
            key = str(cand).lower()
        if key not in seen:
            seen.add(key)
            found.append(cand)
    return found


def detect_broken_global_ini_language(
    ini_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """只读检测国际服 poe2_production_Config.ini 是否残留会导致启动闪退的 language=zh-CN / zh-TW 配置。"""
    targets = list(ini_paths) if ini_paths is not None else find_all_global_poe2_config_inis()
    broken_files: list[str] = []
    bad_values: list[str] = []
    for target_ini in targets:
        if not target_ini.is_file():
            continue
        try:
            text = target_ini.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        cur_sec = ""
        file_broken = False
        for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            s = ln.strip()
            if not s or s.startswith((";", "#")):
                continue
            if s.startswith("[") and s.endswith("]"):
                cur_sec = s[1:-1].strip().upper()
                continue
            if cur_sec in ("", "LANGUAGE") and "=" in s:
                k, v = s.split("=", 1)
                if k.strip().lower() in ("language", "chat_language"):
                    raw_v = v.strip().strip('"').strip("'")
                    if raw_v.lower() in _FORBIDDEN_GLOBAL_INI_LANGS:
                        file_broken = True
                        if raw_v not in bad_values:
                            bad_values.append(raw_v)
        if file_broken:
            broken_files.append(str(target_ini))
    return {
        "broken": bool(broken_files),
        "files": broken_files,
        "bad_values": bad_values,
    }


def sanitize_global_language_in_ini(
    *,
    backups_dir: Path | None = None,
    ini_paths: list[Path] | None = None,
    target_lang: str = "en",
) -> dict[str, Any]:
    """自动自愈国际服 poe2_production_Config.ini 中残留的非法语言项（zh-CN / zh-TW 等 → en）。

    - 仅用于国际服（Steam / Epic / 独立端）；调用方必须在确认非腾讯国服原生客户端后调用；
    - 仅替换已知会触发 `Failed to set language to "zh-CN"` / `"zh-TW"` 崩溃的语言值，保留有效 `en` / `ja-JP` 与全部其他设置；
    - 修改前自动备份 `poe2_production_Config.ini.orig.bak` 并自动解除只读属性，原子落盘。
    """
    targets = list(ini_paths) if ini_paths is not None else find_all_global_poe2_config_inis()
    repaired_files: list[str] = []
    old_values: list[str] = []
    errors: list[str] = []
    bdir = backups_dir if backups_dir is not None else (get_data_dir() / "backups")

    for target_ini in targets:
        if not target_ini.is_file():
            continue
        try:
            orig_text = target_ini.read_text(encoding="utf-8", errors="ignore")
            lines = orig_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            cur_sec = ""
            changed = False
            out_lines: list[str] = []
            for ln in lines:
                s = ln.strip()
                if s.startswith("[") and s.endswith("]"):
                    cur_sec = s[1:-1].strip().upper()
                    out_lines.append(ln)
                    continue
                if cur_sec in ("", "LANGUAGE") and "=" in s and not s.startswith((";", "#")):
                    k, v = ln.split("=", 1)
                    k_clean = k.strip()
                    if k_clean.lower() in ("language", "chat_language"):
                        raw_v = v.strip().strip('"').strip("'")
                        if raw_v.lower() in _FORBIDDEN_GLOBAL_INI_LANGS:
                            changed = True
                            if raw_v not in old_values:
                                old_values.append(raw_v)
                            out_lines.append(f"{k_clean}={target_lang}")
                            continue
                out_lines.append(ln)
            if not changed:
                continue

            new_text = "\r\n".join(out_lines).rstrip("\r\n") + "\r\n"
            bdir.mkdir(parents=True, exist_ok=True)
            orig_bak = bdir / "poe2_production_Config.ini.orig.bak"
            if not orig_bak.exists():
                shutil.copy2(target_ini, orig_bak)
            shutil.copy2(target_ini, bdir / "poe2_production_Config.ini.latest.bak")

            # 若用户此前按网传教程勾选了「只读」，自动解除只读后再原子写回
            try:
                mode_bits = target_ini.stat().st_mode
                if not (mode_bits & stat.S_IWRITE):
                    os.chmod(target_ini, mode_bits | stat.S_IWRITE | stat.S_IREAD)
            except Exception:
                pass

            tmp = target_ini.with_name(f".{target_ini.name}.poe2lab.tmp")
            tmp.write_bytes(new_text.encode("utf-8"))
            tmp.replace(target_ini)
            repaired_files.append(str(target_ini))
        except Exception as exc:
            errors.append(f"{target_ini}: {str(exc)[:120]}")

    return {
        "repaired": bool(repaired_files),
        "files": repaired_files,
        "old_values": old_values,
        "target_lang": target_lang,
        "errors": errors,
    }


class PatchManager:
    """桌面端一站式补丁、过滤、INI 与客户端汉化管理器。"""

    def __init__(self, cfg: ConfigStore):
        self.cfg = cfg
        self.backups_dir = get_data_dir() / "backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def get_overview(self) -> dict[str, Any]:
        realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        installs = detect_poe2_installations()
        realm_matching_dir = detect_game_dir_for_realm(realm, installs=installs)
        saved_dir = str(self.cfg.get("poe2_game_dir") or "").strip()
        if saved_dir and (not Path(saved_dir).exists() or is_likely_poe1_path(saved_dir)):
            saved_dir = ""
        if not saved_dir:
            slot_dir = str(self.cfg.get(f"poe2_game_dir_{realm}") or "").strip()
            slot_valid = bool(slot_dir and Path(slot_dir).exists() and not is_likely_poe1_path(slot_dir))
            if slot_valid:
                slot_det = classify_poe2_install_realm(slot_dir)
                if slot_det in ("cn", "global") and slot_det != realm:
                    # 自愈旧版本因中文路径误存到错服槽位的目录，归还给正确服区并优先选用当前服目录
                    heal_patch: dict[str, Any] = {f"poe2_game_dir_{realm}": ""}
                    if not str(self.cfg.get(f"poe2_game_dir_{slot_det}") or "").strip():
                        heal_patch[f"poe2_game_dir_{slot_det}"] = slot_dir
                    self.cfg.update(heal_patch)
                    slot_dir = ""
                    slot_valid = False
            if slot_valid:
                saved_dir = slot_dir
            elif realm_matching_dir:
                saved_dir = realm_matching_dir
            if saved_dir:
                self.cfg.update({"poe2_game_dir": saved_dir, f"poe2_game_dir_{realm}": saved_dir})

        game_dir_realm = classify_poe2_install_realm(saved_dir) if saved_dir else "unknown"
        realm_dir_mismatch = bool(saved_dir and game_dir_realm in ("cn", "global") and game_dir_realm != realm)

        docs_dir = get_poe2_documents_dir()
        running, procs = is_poe2_running()
        patcher_exe = _resource_path("assets/poe2_zh_patcher.exe")
        bundle_tool_ready = _has_unified_bundle_tool()
        legacy_zhtw_detected = bool(saved_dir and (Path(saved_dir) / ".poe2-zhtw-backups").exists())
        return {
            "ok": True,
            "version": APP_VERSION,
            "realm": realm,
            "game_dir": saved_dir,
            "game_dir_realm": game_dir_realm,
            "realm_dir_mismatch": realm_dir_mismatch,
            "realm_matching_dir": realm_matching_dir,
            "installations": installs,
            "documents_dir": str(docs_dir),
            "documents_exists": docs_dir.exists(),
            "poe2_running": running,
            "poe2_procs": procs,
            "patcher_bundled": bool(bundle_tool_ready or patcher_exe.exists()),
            "legacy_zhtw_detected": legacy_zhtw_detected,
            "filters": self.list_installed_filters(),
            "ini": self.get_ini_status(),
            "ini_presets": [
                {"key": k, "label": v["label"], "desc": v["desc"]}
                for k, v in INI_PRESETS.items()
            ],
        }

    def set_game_dir(self, path_str: str) -> dict[str, Any]:
        p = (path_str or "").strip()
        if p and is_likely_poe1_path(p):
            return {"ok": False, "error": "检测到所选目录为《流放之路 1》，已自动拦截！请选择《流放之路 2》游戏根目录。"}
        if p and not Path(p).is_dir():
            return {"ok": False, "error": "所选游戏目录不存在"}
        realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        self.cfg.update({"poe2_game_dir": p, f"poe2_game_dir_{realm}": p})
        return {"ok": True, "overview": self.get_overview()}

    # ------------------------------------------------------------------
    # A. 旧版独立汉化兼容恢复/状态检查（v2.7.0 起国际服汉化已全面整合至统一补丁引擎）
    # ------------------------------------------------------------------
    def run_client_zh_patch(self, action: str = "status", game_dir: str = "") -> dict[str, Any]:
        act = (action or "status").strip().lower()
        if act not in ("status", "apply", "restore"):
            return {"ok": False, "error": f"不支持的操作：{act}"}

        target = (game_dir or self.cfg.get("poe2_game_dir") or "").strip()
        if not target:
            installs = [x for x in detect_poe2_installations() if x["supports_client_zh"]]
            if installs:
                target = installs[0]["path"]
                self.cfg.update({"poe2_game_dir": target})
        if not target or not Path(target).is_dir():
            return {
                "ok": False,
                "state": "missing_dir",
                "error": "尚未定位国际服《Path of Exile 2》游戏目录，请点击「手动选择游戏目录」指向包含 Bundles2 或 Content.ggpk 的根目录。",
            }
        if is_likely_poe1_path(target):
            return {"ok": False, "state": "poe1_blocked", "error": "检测到该目录为《流放之路 1》，已拒绝修改！"}
        if classify_poe2_install_realm(target) == "cn":
            return {
                "ok": False,
                "state": "realm_dir_mismatch",
                "error": "检测到所选目录为腾讯 WeGame 国服客户端（自带官方简体中文），已拦截国际服汉化补丁，请切换至国际服目录后再操作！",
            }

        gpath = Path(target)
        has_legacy_backup = (gpath / ".poe2-zhtw-backups").exists()
        patcher = _resource_path("assets/poe2_zh_patcher.exe")
        if not patcher.is_file():
            alt_patcher = Path(__file__).resolve().parent / "assets" / "poe2_zh_patcher.exe"
            if alt_patcher.is_file():
                patcher = alt_patcher

        if act == "apply":
            return {
                "ok": False,
                "action": "apply",
                "state": "use_unified_engine",
                "game_dir": str(gpath),
                "error": "国际服客户端汉化已升级整合至「全功能统一原生补丁引擎」（支持大陆全词库简体中文、独立端 Content.ggpk 及与物价/高危补丁 100% 兼容叠加）。请在客户端补丁区勾选「国际服完整汉化」后点击「写入补丁」！",
            }

        if act == "restore" and not has_legacy_backup:
            return {
                "ok": True,
                "action": "restore",
                "state": "original",
                "game_dir": str(gpath),
                "output": "未检测到旧版独立汉化备份 (.poe2-zhtw-backups)；如需还原统一补丁（含汉化与功能补丁），请点击「一键无损还原」。",
            }

        if act == "status" and not has_legacy_backup:
            return {
                "ok": True,
                "action": "status",
                "state": "original",
                "game_dir": str(gpath),
                "legacy_zhtw_detected": False,
                "output": "已就绪 · 国际服汉化已升级至统一原生补丁引擎（支持 Steam / Epic / 独立端 Content.ggpk），请在客户端补丁区勾选「国际服完整汉化」一键写入。",
            }

        if not patcher.is_file():
            return {"ok": False, "error": "检测到旧版汉化备份 (.poe2-zhtw-backups)，但未找到内置旧版还原工具 poe2_zh_patcher.exe，请先在 Steam 验证游戏文件完整性。"}

        if not (gpath / "Bundles2" / "_.index.bin").is_file():
            return {
                "ok": False,
                "state": "no_bundles2",
                "error": f"所选目录下未找到 Bundles2\\_.index.bin：{target}。请确认选择的是 Path of Exile 2 游戏根目录。",
            }

        if act == "restore":
            running, procs = is_poe2_running()
            if running:
                return {
                    "ok": False,
                    "state": "game_running",
                    "error": f"检测到游戏正在运行 ({', '.join(procs)})！请先完全退出《流放之路 2》并等待 Steam 同步完成后再点击还原。",
                }

        try:
            proc = subprocess.run(
                [str(patcher), act, "--game", str(gpath)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
                timeout=90,
            )
            output = "\n".join(x for x in [proc.stdout.strip(), proc.stderr.strip()] if x).strip()
            ok = proc.returncode == 0
            state = "unknown"
            if "已安装" in output or "安装完成" in output:
                state = "patched"
            elif "还原完成" in output or "已是原版" in output or "原版，内存校验通过" in output:
                state = "original"
            elif not ok:
                state = "error"
            return {
                "ok": ok,
                "action": act,
                "state": state,
                "game_dir": str(gpath),
                "legacy_zhtw_detected": (gpath / ".poe2-zhtw-backups").exists(),
                "output": output or ("执行成功" if ok else f"退出码 {proc.returncode}"),
            }
        except subprocess.TimeoutExpired:
            return {"ok": False, "state": "timeout", "error": "处理超大 Bundles2 资源超时，请确认磁盘空闲且游戏已关闭后重试。"}
        except Exception as exc:
            return {"ok": False, "state": "error", "error": f"执行客户端补丁异常：{str(exc)[:180]}"}

    # ------------------------------------------------------------------
    # B. 掉落过滤一键生成 & 一键直装到游戏目录
    # ------------------------------------------------------------------
    def list_installed_filters(self) -> list[dict[str, Any]]:
        docs = get_poe2_documents_dir()
        if not docs.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for f in sorted(docs.glob("*.filter"), key=lambda x: x.stat().st_mtime, reverse=True):
                st = f.stat()
                rows.append({
                    "name": f.name,
                    "path": str(f),
                    "size_kb": round(st.st_size / 1024.0, 1),
                    "updated_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                    "is_poe2lab": f.name.lower().startswith("poe2lab"),
                })
        except Exception:
            pass
        return rows

    def generate_price_voice_pack(
        self,
        market_items: list[dict[str, Any]] | None = None,
        *,
        filter_text: str = "",
        voice_lines: dict[str, str] | None = None,
        custom_rules: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """利用 Windows 三级离线中文 TTS 引擎（SAPI5 44.1kHz -> WinRT OneCore -> 44.1kHz 谐波兜底 + 静音熔断）直接在 PoE2 根目录生成扁平纯 ASCII 语音文件 poe2lab_v_*.wav。"""
        from filter_engine import (
            build_hardened_tts_ps_code,
            is_valid_pcm_wav,
            make_voice_filename,
            migrate_audio_path,
        )

        docs = get_poe2_documents_dir()
        docs.mkdir(parents=True, exist_ok=True)

        default_tier_clips = {
            "poe2lab_v_tier_5d.wav": "掉落五神圣以上超级大货",
            "poe2lab_v_tier_1d.wav": "掉落一神圣以上大货",
            "poe2lab_v_tier_02d.wav": "掉落高价通货预兆",
            "poe2lab_v_tier_10e.wav": "掉落十崇高以上通货",
        }
        clip_map: dict[str, str] = {}

        # 1) 用户在音效工坊自定义的各档位中文台词
        for vk, vtxt in (voice_lines or {}).items():
            v_clean = str(vtxt or "").strip()
            if not v_clean:
                continue
            vk_s = str(vk).strip()
            if vk_s.lower().endswith(".wav"):
                flat_fn = migrate_audio_path(vk_s)
            else:
                norm_vk = {"unique_hi": "unique", "waystone_hi": "waystone"}.get(vk_s, vk_s)
                flat_fn = make_voice_filename("custom", norm_vk)
            if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
                clip_map[flat_fn] = v_clean

        # 2) 自定义规则中的专属中文语音台词
        for idx, r in enumerate(custom_rules or [], 1):
            if not isinstance(r, dict):
                continue
            v_txt = str(r.get("custom_voice_text") or "").strip()
            if not v_txt:
                continue
            c_snd_raw = str(r.get("custom_sound") or "").strip()
            if c_snd_raw:
                flat_fn = migrate_audio_path(c_snd_raw)
            else:
                rid = re.sub(r"[^a-z0-9_]+", "_", str(r.get("id") or f"r{idx}").lower()).strip("_")[:24] or f"r{idx}"
                flat_fn = make_voice_filename("rule", rid)
            if flat_fn.startswith("poe2lab_v_") and flat_fn.endswith(".wav"):
                clip_map[flat_fn] = v_txt

        # 3) 扫描过滤器正文里所有实际引用的扁平 poe2lab_v_*.wav（兼容旧版 poe2lab_voice/*.wav）
        referenced_in_filter: set[str] = set()
        if filter_text:
            last_comment = ""
            for raw in filter_text.replace("\r\n", "\n").split("\n"):
                s = raw.strip()
                if s.startswith("#"):
                    txt = s.lstrip("#").strip()
                    if txt and "====" not in txt and "---" not in txt:
                        last_comment = re.sub(r"[（(][^()（）]*[)）]", "", txt).strip()
                    continue
                m = re.search(r'CustomAlertSound(?:Optional)?\s+"((?:poe2lab_voice/|poe2lab_v_)[^"]+\.wav)"', s)
                if m:
                    flat_fn = migrate_audio_path(m.group(1))
                    referenced_in_filter.add(flat_fn)
                    if flat_fn not in clip_map:
                        clip_map[flat_fn] = default_tier_clips.get(flat_fn) or (last_comment[:28] if last_comment else "高价值掉落提示")

        # 4) 若未传 filter_text 或开启了实时报价值，补齐标准 4 档 + 高价单品语音
        if not filter_text:
            for flat_fn, txt in default_tier_clips.items():
                clip_map.setdefault(flat_fn, txt)
        seen_slugs: set[str] = set()
        for it in (market_items or []):
            en = str(it.get("name_en") or "").strip()
            div_v = float(it.get("divine") or 0.0)
            if not en or div_v < 0.95 or len(seen_slugs) >= 12:
                continue
            slug = re.sub(r"[^a-z0-9]+", "_", en.lower()).strip("_")[:22]
            if not slug or slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            flat_fn = make_voice_filename("item", slug)
            if not filter_text or flat_fn in referenced_in_filter:
                cn_lbl = str(it.get("name_cn") or en).strip()
                spoken_d = f"{div_v:.1f}" if div_v < 20 else f"{int(round(div_v))}"
                clip_map[flat_fn] = f"掉落{cn_lbl}，约{spoken_d}神圣"

        if not clip_map:
            return {"ok": True, "voice_dir": str(docs), "count": 0, "message": "当前过滤器未引用自定义语音文件。"}

        # 三级引擎离线批量合成：直接落盘 PoE2 根目录（.tmp.wav 原子替换 + 静音 WAV 熔断）
        jobs = []
        for flat_fn, txt in clip_map.items():
            out_wav = docs / flat_fn
            jobs.append({"path": str(out_wav), "rel": flat_fn, "text": txt})

        jobs_file = get_data_dir() / "voice_jobs.json"
        jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        ps_code = build_hardened_tts_ps_code(jobs_file)
        ps_ok = False
        engine_used = "fallback"
        err_msg = ""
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
            ps_ok = proc.returncode == 0
            out_s = (proc.stdout or "").strip()
            if ":" in out_s:
                engine_used = out_s.split(":", 1)[0]
        except Exception as exc:
            err_msg = str(exc)[:120]

        # 强兜底与静音熔断：严格校验 > 2000 字节且 PCM 峰值振幅 > 200，异常则写 44.1kHz 谐波提示音
        fallback_cnt = 0
        ready_cnt = 0
        for job in jobs:
            p_wav = Path(job["path"])
            if is_valid_pcm_wav(p_wav):
                ready_cnt += 1
                continue
            flat_fn = job["rel"]
            tier_hint = "t00" if ("5d" in flat_fn or "t00" in flat_fn) else ("t0" if ("1d" in flat_fn or "t0" in flat_fn or "item_" in flat_fn) else "t1")
            try:
                p_wav.write_bytes(_synth_chime_wav_bytes(tier_hint))
                fallback_cnt += 1
                ready_cnt += 1
            except Exception:
                pass

        note = f"（其中 {fallback_cnt} 条使用 44.1kHz 谐波提示音兜底）" if fallback_cnt else ""
        return {
            "ok": ready_cnt > 0,
            "voice_dir": str(docs),
            "count": ready_cnt,
            "tts_ok": ps_ok and engine_used in ("sapi5", "winrt"),
            "engine": engine_used,
            "fallback_count": fallback_cnt,
            "message": f"已为过滤器全部 {ready_cnt} 条语音写入 PoE2 根目录{note}！" if ready_cnt else f"语音包生成失败：{err_msg}",
        }

    def install_loot_filter(self, opts: dict[str, Any], market_items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        strictness = max(0, min(5, int(opts.get("strictness", 2))))
        server_lang = "cn_zh" if opts.get("server_lang") == "cn_zh" else "global_en"
        theme = str(opts.get("theme") or "sanctum_gold")
        archetype = str(opts.get("build_archetype") or "")
        min_tier = max(1, min(16, int(opts.get("min_waystone_tier", 5))))
        min_gem = max(1, min(20, int(opts.get("min_skill_gem_level", 14))))
        min_ilvl = max(1, min(86, int(opts.get("min_base_ilvl", 78))))
        min_gold = max(0, min(50000, int(opts.get("min_gold", 250))))
        use_live = bool(opts.get("use_live_market", True))
        enable_voice = bool(opts.get("enable_price_voice", self.cfg.get("filter_price_voice", False)))
        unid_rules = dict(opts.get("unid_tier_rules") or {})
        if "compat_price_patch" in opts and opts["compat_price_patch"] is not None:
            compat_pp = bool(opts["compat_price_patch"])
        elif "_compat_price_patch" in unid_rules:
            compat_pp = bool(unid_rules["_compat_price_patch"])
        else:
            compat_pp = (server_lang == "cn_zh")
        unid_rules["_compat_price_patch"] = compat_pp

        strict_names = ["0_开荒全显", "1_常规过渡", "2_进阶刷图", "3_严格速刷", "4_极严打宝", "5_终局极简"]
        lang_tag = "CN" if server_lang == "cn_zh" else "Global"
        custom_name = re.sub(r"[^\w\u4e00-\u9fa5\-]+", "_", str(opts.get("filter_name") or "").strip())
        base_fname = custom_name or f"PoE2Lab_1.0_{lang_tag}_S{strictness}"
        if not base_fname.lower().endswith(".filter"):
            base_fname += ".filter"

        full_cfg: dict[str, Any] = {
            "filter_name": base_fname.rsplit(".", 1)[0],
            "strictness": strictness,
            "server_lang": server_lang,
            "theme": theme,
            "use_live_market": use_live,
            "enable_price_voice": enable_voice,
            "compat_price_patch": compat_pp,
            "min_waystone_tier": min_tier,
            "min_skill_gem_level": min_gem,
            "min_base_ilvl": min_ilvl,
            "min_gold": min_gold,
            "show_salvage": bool(opts.get("show_salvage", strictness <= 3)),
            "show_scrolls": bool(opts.get("show_scrolls", strictness <= 1)),
            "show_rare_jewelry": bool(opts.get("show_rare_jewelry", strictness <= 3)),
            "build_archetype": archetype,
            "workbench_class": str(opts.get("workbench_class") or ""),
            "highlight_bases": list(opts.get("highlight_bases") or []),
            "custom_sounds": dict(opts.get("custom_sounds") or {}),
            "voice_lines": dict(opts.get("voice_lines") or {}),
            "sound_volume": max(0, min(300, int(opts.get("sound_volume", 260)))),
            "style_overrides": dict(opts.get("style_overrides") or {}),
            "item_tier_overrides": dict(opts.get("item_tier_overrides") or {}),
            "tier_thresholds": dict(opts.get("tier_thresholds") or {}),
            "unid_tier_rules": unid_rules,
            "sandbox_area_level": int(opts.get("sandbox_area_level", 79)),
            "custom_rules": list(opts.get("custom_rules") or []),
            "raw_override_text": str(opts.get("raw_override_text") or ""),
            "format": "filter",
        }

        filter_text = ""
        source_note = "云端实时 1.0 六档市价分档引擎 (poe2lab.cc)"
        raw_override = full_cfg["raw_override_text"].strip()
        if raw_override:
            filter_text = raw_override
            source_note = "手工源码直出模式"
        elif bool(opts.get("prefer_offline")):
            try:
                from filter_engine import OfflineFilterEngine

                eng = OfflineFilterEngine(cfg=self.cfg, patch_manager=self)
                msnap = {"items": list(market_items or [])} if market_items else None
                res_off = eng.compile_filter(full_cfg, market_snap=msnap)
                filter_text = str(res_off.get("filter_text") or "")
                source_note = "本地离线专业过滤引擎（零延迟全功能编译）"
            except Exception:
                filter_text = ""

        if not filter_text:
            base_url = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
            try:
                req = urllib.request.Request(
                    f"{base_url}/api/workshop/filter/export",
                    data=json.dumps(full_cfg, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": f"PoE2LabOverlay/{APP_VERSION}"},
                    method="POST",
                )
                ctx = create_ssl_context()
                with urllib.request.urlopen(req, timeout=16.0, context=ctx) as resp:
                    filter_text = resp.read().decode("utf-8")
            except Exception:
                try:
                    from filter_engine import OfflineFilterEngine

                    eng = OfflineFilterEngine(cfg=self.cfg, patch_manager=self)
                    msnap = {"items": list(market_items or [])} if market_items else None
                    res_off = eng.compile_filter(full_cfg, market_snap=msnap)
                    filter_text = str(res_off.get("filter_text") or "")
                    source_note = "本地离线专业过滤引擎（断网无损全功能编译）"
                except Exception:
                    tpl = FALLBACK_FILTER_TEMPLATE_CN if server_lang == "cn_zh" else FALLBACK_FILTER_TEMPLATE_EN
                    filter_text = tpl.format(
                        strictness=strict_names[strictness],
                        min_tier=min_tier,
                        min_gold=min_gold,
                    )
                    if compat_pp:
                        filter_text = re.sub(r"(?m)^(\s*)BaseType\s+==\s+", r"\1BaseType ", filter_text)
                    source_note = "本地离线保底规则（未连上云端，联网后点更新可同步最新物价）"

        docs = get_poe2_documents_dir()
        docs.mkdir(parents=True, exist_ok=True)
        out_path = docs / base_fname
        # PoE2 1.0 官方规范要求无 BOM 的纯净 UTF-8 编码（原子写盘防损坏）
        tmp_path = out_path.with_name(f".{out_path.name}.poe2lab.tmp")
        tmp_path.write_bytes(filter_text.lstrip("\ufeff").encode("utf-8"))
        tmp_path.replace(out_path)
        lines_cnt = len(filter_text.splitlines())

        # 同步写入用户上传的本地自定义音效：直接落盘至 PoE2 根目录（纯 ASCII 扁平名，彻底淘汰子目录！）
        from filter_engine import make_safe_uploaded_sound_filename

        up_sounds = opts.get("uploaded_sounds") or []
        written_sounds: set[str] = set()
        if isinstance(up_sounds, list) and up_sounds:
            for u in up_sounds[:12]:
                if not isinstance(u, dict):
                    continue
                ufn = make_safe_uploaded_sound_filename(str(u.get("filename") or u.get("display_name") or ""))
                b64s = str(u.get("data_b64") or u.get("data_base64") or "")
                if not ufn or not b64s:
                    continue
                if "," in b64s:
                    b64s = b64s.split(",", 1)[1]
                try:
                    raw_audio = base64.b64decode(b64s)
                    if 64 <= len(raw_audio) <= 2_500_000:
                        (docs / ufn).write_bytes(raw_audio)
                        written_sounds.add(ufn)
                except Exception:
                    pass
        try:
            sdir = get_data_dir() / "custom_sounds"
            if sdir.is_dir():
                for m in re.finditer(r'CustomAlertSound(?:Optional)?\s+"(poe2lab_s_[^"]+)"', filter_text):
                    sfn = m.group(1)
                    if sfn not in written_sounds and (sdir / sfn).is_file():
                        (docs / sfn).write_bytes((sdir / sfn).read_bytes())
                        written_sounds.add(sfn)
        except Exception:
            pass

        voice_res = None
        voice_note = ""
        has_voice_refs = bool(re.search(r'CustomAlertSound(?:Optional)?\s+"(?:poe2lab_voice/|poe2lab_v_)[^"]+\.wav"', filter_text))
        if enable_voice or has_voice_refs or full_cfg["voice_lines"]:
            voice_res = self.generate_price_voice_pack(
                market_items=market_items,
                filter_text=filter_text,
                voice_lines=full_cfg["voice_lines"],
                custom_rules=full_cfg["custom_rules"],
            )
            if voice_res.get("ok") and voice_res.get("count", 0) > 0:
                voice_note = f" + 已同步生成 {voice_res['count']} 条语音文件"

        return {
            "ok": True,
            "filename": base_fname,
            "path": str(out_path),
            "lines": lines_cnt,
            "source": source_note,
            "compat_price_patch": compat_pp,
            "voice": voice_res,
            "filters": self.list_installed_filters(),
            "message": f"已直装过滤器 {base_fname}（共 {lines_cnt} 行{voice_note}）！进游戏选中后按 F6 即可热重载。",
        }

    def convert_existing_filter_for_price_patch(self, filename: str) -> dict[str, Any]:
        """将游戏目录中已有的 .filter 文件自动备份，并安全转换为「显价补丁防冲突格式」（BaseType == -> 最长优先子串 BaseType）。"""
        safe = Path(filename or "").name
        if not safe or not safe.lower().endswith(".filter"):
            return {"ok": False, "error": "仅支持转换 .filter 格式的掉落过滤器文件"}
        docs = get_poe2_documents_dir()
        target = docs / safe
        if not target.is_file():
            return {"ok": False, "error": f"未找到过滤器文件：{safe}"}

        try:
            raw_bytes = target.read_bytes()
            orig_text = raw_bytes.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        except Exception as exc:
            return {"ok": False, "error": f"读取过滤器失败：{str(exc)[:120]}"}

        # 原子备份原文件（保留首次 .orig.bak 与本次时间戳备份）
        bak_dir = self.backups_dir / "filters"
        bak_dir.mkdir(parents=True, exist_ok=True)
        stem = target.stem
        orig_bak = bak_dir / f"{stem}.orig.filter.bak"
        if not orig_bak.exists():
            shutil.copy2(target, orig_bak)
        ts_bak = bak_dir / f"{stem}.{time.strftime('%Y%m%d_%H%M%S')}.filter.bak"
        shutil.copy2(target, ts_bak)

        tok_re = re.compile(r'"([^"]+)"|(\S+)')
        out_lines: list[str] = []
        converted_lines = 0
        reordered_lines = 0

        for line in orig_text.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                out_lines.append(line)
                continue
            code_part, sep, comment_part = line.partition("#")
            m = re.match(r"^(\s*)BaseType\s+(==\s+)?(.+?)\s*$", code_part)
            if not m:
                out_lines.append(line)
                continue
            indent, eq_op, rest = m.group(1), m.group(2), m.group(3)
            vals = [tm.group(1) if tm.group(1) is not None else tm.group(2) for tm in tok_re.finditer(rest)]
            dedup: list[str] = []
            seen: set[str] = set()
            for v in vals:
                vc = v.strip().replace('"', "")
                if vc and vc not in seen:
                    seen.add(vc)
                    dedup.append(vc)
            if not dedup:
                out_lines.append(line)
                continue
            sorted_vals = sorted(dedup, key=lambda x: (-len(x), x))
            if eq_op:
                converted_lines += 1
            if sorted_vals != dedup:
                reordered_lines += 1
            quoted = " ".join(f'"{v}"' for v in sorted_vals)
            tail = f"  #{comment_part}" if sep else ""
            out_lines.append(f"{indent}BaseType {quoted}{tail}")

        new_text = "\n".join(out_lines)
        if not new_text.endswith("\n"):
            new_text += "\n"

        try:
            tmp = target.with_name(f".{target.name}.poe2lab.tmp")
            tmp.write_bytes(new_text.lstrip("\ufeff").encode("utf-8"))
            tmp.replace(target)
        except Exception as exc:
            return {"ok": False, "error": f"写回转换结果失败：{str(exc)[:120]}"}

        return {
            "ok": True,
            "filename": safe,
            "path": str(target),
            "backup_path": str(ts_bak),
            "converted_lines": converted_lines,
            "reordered_lines": reordered_lines,
            "filters": self.list_installed_filters(),
            "message": (
                f"已将「{safe}」转换为显价补丁防冲突格式（转换 {converted_lines} 处精确匹配、优化 {reordered_lines} 行最长优先顺序，原文件已备份）！游戏内按 F6 重载即可生效。"
                if (converted_lines or reordered_lines)
                else f"「{safe}」已符合显价补丁兼容格式（无须修改，已顺手校验无 BOM 编码）！"
            ),
        }

    def delete_installed_filter(self, filename: str) -> dict[str, Any]:
        safe = Path(filename or "").name
        if not safe or not safe.lower().endswith(".filter"):
            return {"ok": False, "error": "仅允许删除 .filter 过滤文件"}
        target = get_poe2_documents_dir() / safe
        if not target.exists():
            return {"ok": False, "error": "文件不存在"}
        try:
            target.unlink()
            return {"ok": True, "filters": self.list_installed_filters(), "message": f"已移除过滤器：{safe}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:120]}

    # ------------------------------------------------------------------
    # C. 性能稳帧配置补丁（poe2_production_Config.ini / poe2_production1_tc_Config.ini 安全合并 + 备份还原）
    # ------------------------------------------------------------------
    def _discover_config_inis(self, docs: Path | None = None) -> dict[str, Path]:
        d = docs if docs is not None else get_poe2_documents_dir()
        return {
            "production": d / "poe2_production_Config.ini",
            "tc": d / "poe2_production1_tc_Config.ini",
            "wegame_filter": d / "wegame_filter_Config.ini",
        }

    def _select_primary_ini(self, docs: Path | None = None, explicit_path: str = "") -> Path:
        if (explicit_path or "").strip():
            return Path(explicit_path.strip())
        inis = self._discover_config_inis(docs)
        realm = "cn" if str(self.cfg.get("realm") or "global").strip().lower() == "cn" else "global"
        if realm == "cn" and inis["tc"].is_file():
            return inis["tc"]
        if inis["production"].is_file():
            return inis["production"]
        if inis["tc"].is_file():
            return inis["tc"]
        return inis["tc"] if realm == "cn" else inis["production"]

    def get_ini_status(self) -> dict[str, Any]:
        docs = get_poe2_documents_dir()
        inis = self._discover_config_inis(docs)
        ini_path = self._select_primary_ini(docs)
        orig_bak = self.backups_dir / f"{ini_path.name}.orig.bak"
        latest_bak = self.backups_dir / f"{ini_path.name}.latest.bak"
        if not orig_bak.exists():
            fallback_orig = self.backups_dir / "poe2_production_Config.ini.orig.bak"
            if fallback_orig.exists():
                orig_bak = fallback_orig
        if not latest_bak.exists():
            fallback_latest = self.backups_dir / "poe2_production_Config.ini.latest.bak"
            if fallback_latest.exists():
                latest_bak = fallback_latest
        cur_renderer = ""
        cur_subtitles = ""
        if ini_path.is_file():
            try:
                txt = ini_path.read_text(encoding="utf-8", errors="ignore")
                m1 = re.search(r"(?im)^renderer_type\s*=\s*(\S+)", txt)
                if m1:
                    cur_renderer = m1.group(1).strip()
                m2 = re.search(r"(?im)^enable_subtitles\s*=\s*(\S+)", txt)
                if m2:
                    cur_subtitles = m2.group(1).strip()
            except Exception:
                pass
        bak_used = orig_bak if orig_bak.exists() else (latest_bak if latest_bak.exists() else None)
        detected_inis = [
            {"key": k, "name": p.name, "path": str(p), "exists": p.is_file()}
            for k, p in inis.items()
        ]
        return {
            "path": str(ini_path),
            "name": ini_path.name,
            "exists": ini_path.is_file(),
            "tc_ini_exists": inis["tc"].is_file(),
            "tc_ini_path": str(inis["tc"]),
            "wegame_filter_config_exists": inis["wegame_filter"].is_file(),
            "wegame_filter_config_path": str(inis["wegame_filter"]),
            "detected_inis": detected_inis,
            "renderer": cur_renderer or "未读取",
            "subtitles": cur_subtitles or "默认",
            "has_backup": bak_used is not None,
            "backup_time": time.strftime("%Y-%m-%d %H:%M", time.localtime(bak_used.stat().st_mtime)) if bak_used else "",
        }

    def apply_ini_patch(self, opts: dict[str, Any]) -> dict[str, Any]:
        running, procs = is_poe2_running()
        if running:
            return {
                "ok": False,
                "error": f"检测到游戏正在运行 ({', '.join(procs)})！游戏退出时会覆写配置，请先完全退出《流放之路 2》后再点合并写入。",
            }

        preset_key = str(opts.get("preset") or "fps_turbo")
        preset = INI_PRESETS.get(preset_key, INI_PRESETS["fps_turbo"])
        updates: dict[str, dict[str, str]] = {
            sec: dict(kv) for sec, kv in preset["sections"].items()
        }

        # 应用用户在桌面端勾选的精细覆写项（全部使用 PoE2 1.0 真实有效键名）
        renderer = str(opts.get("renderer_type") or "").strip()
        if renderer in ("DirectX12", "Vulkan", "DirectX11"):
            updates.setdefault("DISPLAY", {})["renderer_type"] = renderer
        if opts.get("enable_subtitles") is True:
            updates.setdefault("GENERAL", {})["enable_subtitles"] = "true"
        if opts.get("replay_intro") is True:
            updates.setdefault("LOGIN", {})["seen_intro"] = "false"
            updates.setdefault("GENERAL", {})["enable_subtitles"] = "true"
        if opts.get("disable_reverb") is True:
            updates.setdefault("SOUND", {})["reverb_enabled2"] = "false"
        if opts.get("hide_all_filtered_ground_items") is not None:
            updates.setdefault("UI", {})["hide_all_filtered_ground_items"] = "true" if opts["hide_all_filtered_ground_items"] else "false"
        if opts.get("reduce_user_interface_animations") is not None:
            updates.setdefault("UI", {})["reduce_user_interface_animations"] = "true" if opts["reduce_user_interface_animations"] else "false"
        if opts.get("show_enemy_mini_life_bars") is not None:
            updates.setdefault("UI", {})["show_enemy_mini_life_bars"] = "true" if opts["show_enemy_mini_life_bars"] else "false"
        if opts.get("show_ally_mini_life_bars") is not None:
            updates.setdefault("UI", {})["show_ally_mini_life_bars"] = "true" if opts["show_ally_mini_life_bars"] else "false"
        if opts.get("time_manipulation_effects") is not None:
            updates.setdefault("DISPLAY", {})["time_manipulation_effects"] = "true" if opts["time_manipulation_effects"] else "false"
        if opts.get("light_quality") is not None:
            updates.setdefault("DISPLAY", {})["light_quality"] = str(max(0, min(2, int(opts["light_quality"]))))
        if opts.get("screenspace_effects") is not None:
            updates.setdefault("DISPLAY", {})["screenspace_effects"] = str(max(0, min(2, int(opts["screenspace_effects"]))))
        if opts.get("screenspace_effects_resolution") is not None:
            updates.setdefault("DISPLAY", {})["screenspace_effects_resolution"] = str(max(0, min(2, int(opts["screenspace_effects_resolution"]))))
        if opts.get("framerate_limit") is not None:
            updates.setdefault("DISPLAY", {})["framerate_limit"] = str(max(30, min(360, int(opts["framerate_limit"]))))
        if opts.get("background_framerate_limit") is not None:
            updates.setdefault("DISPLAY", {})["background_framerate_limit"] = str(max(10, min(144, int(opts["background_framerate_limit"]))))

        docs = get_poe2_documents_dir()
        docs.mkdir(parents=True, exist_ok=True)
        ini_path = self._select_primary_ini(docs, explicit_path=str(opts.get("ini_path") or ""))
        orig_text = ""
        if ini_path.is_file():
            orig_text = ini_path.read_text(encoding="utf-8", errors="ignore")
            orig_bak = self.backups_dir / f"{ini_path.name}.orig.bak"
            if not orig_bak.exists():
                shutil.copy2(ini_path, orig_bak)
            shutil.copy2(ini_path, self.backups_dir / f"{ini_path.name}.latest.bak")

        merged = _merge_ini_text(orig_text, updates)
        tmp_ini = ini_path.with_name(f".{ini_path.name}.poe2lab.tmp")
        tmp_ini.write_bytes(merged.encode("utf-8"))
        tmp_ini.replace(ini_path)
        return {
            "ok": True,
            "path": str(ini_path),
            "preset": preset_key,
            "ini": self.get_ini_status(),
            "message": f"已安全合并写入「{preset['label'].split('（')[0]}」配置至 {ini_path.name}（原键位/登录项 100% 保留，原版已自动备份）！",
        }

    def restore_ini_backup(self) -> dict[str, Any]:
        running, procs = is_poe2_running()
        if running:
            return {"ok": False, "error": f"请先完全退出游戏 ({', '.join(procs)}) 后再还原配置文件。"}
        docs = get_poe2_documents_dir()
        ini_path = self._select_primary_ini(docs)
        orig_bak = self.backups_dir / f"{ini_path.name}.orig.bak"
        latest_bak = self.backups_dir / f"{ini_path.name}.latest.bak"
        if not orig_bak.exists():
            orig_bak = self.backups_dir / "poe2_production_Config.ini.orig.bak"
        if not latest_bak.exists():
            latest_bak = self.backups_dir / "poe2_production_Config.ini.latest.bak"
        src = orig_bak if orig_bak.exists() else (latest_bak if latest_bak.exists() else None)
        if not src:
            return {"ok": False, "error": "暂未找到可还原的配置文件备份。"}
        ini_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, ini_path)
        return {
            "ok": True,
            "ini": self.get_ini_status(),
            "message": f"已将 {ini_path.name} 无损恢复为备份原版！",
        }

    # ------------------------------------------------------------------
    # D. 网页市集 & 忍者网 0 风险汉化油猴脚本一键导出
    # ------------------------------------------------------------------
    def export_trade_userscript(self, mode: str = "bilingual") -> dict[str, Any]:
        m = mode if mode in ("bilingual", "zh_cn", "zh_cn_slang") else "bilingual"
        base_url = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        payload = {
            "mode": m,
            "scopes": ["currency", "uniques", "skills", "bases", "ui"],
            "custom_overrides": {},
            "format": "userscript",
        }
        try:
            req = urllib.request.Request(
                f"{base_url}/api/workshop/i18n/export",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": f"PoE2LabOverlay/{APP_VERSION}"},
                method="POST",
            )
            ctx = create_ssl_context()
            with urllib.request.urlopen(req, timeout=20.0, context=ctx) as resp:
                js_bytes = resp.read()
        except Exception as exc:
            return {"ok": False, "error": f"拉取云端最新汉化词库失败：{str(exc)[:140]}"}

        desk = Path.home() / "Desktop"
        out_dir = (desk if desk.exists() else Path.home()) / "PoE2Lab_Patches"
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"poe2lab_trade_i18n_{m}.user.js"
        out_file = out_dir / fname
        out_file.write_bytes(js_bytes)
        return {
            "ok": True,
            "path": str(out_file),
            "dir": str(out_dir),
            "size_kb": round(len(js_bytes) / 1024.0, 1),
            "message": f"已导出最新 1.0 网页市集汉化油猴脚本：{fname}（{round(len(js_bytes)/1024.0, 1)} KB），拖进 Tampermonkey 即可零风险生效！",
        }

    def open_folder(self, target_kind: str = "documents") -> dict[str, Any]:
        if target_kind == "game":
            p = Path(self.cfg.get("poe2_game_dir") or "")
        elif target_kind == "backups":
            p = self.backups_dir
        elif target_kind == "patches":
            desk = Path.home() / "Desktop"
            p = (desk if desk.exists() else Path.home()) / "PoE2Lab_Patches"
            p.mkdir(parents=True, exist_ok=True)
        else:
            p = get_poe2_documents_dir()
            p.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            return {"ok": False, "error": f"目录不存在：{p}"}
        try:
            os.startfile(str(p))
            return {"ok": True, "path": str(p)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:120]}
