"""PoE2 Client.txt 本地实时监听与刷图效率引擎（零上传，纯本机只读）。"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

LOG_LINE_RE = re.compile(
    r"^\ufeff?(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[[^\]]+\]\s*(.*)$"
)
ENTERED_EN_RE = re.compile(r"[:：]\s*You have entered\s+(.+?)[.。]?\s*$", re.I)
ENTERED_CN_RE = re.compile(
    r"(?:[:：]\s*)?(?:你已进入|你已進入|你进入了|你已經進入|你已经进入|已进入|已進入|进入区域|進入區域)\s*[:：]?\s*(.+?)[.。]?\s*$"
)
GEN_AREA_RE = re.compile(r'Generating\s+level\s+(\d+)\s+area\s+"([^"]+)"', re.I)
DEATH_RE = re.compile(r"(has been slain|已被击杀|被击杀了|被殺死了|阵亡了|你死亡了)", re.IGNORECASE)
WHISPER_RE = re.compile(
    r"@(From|来自|來自)\s+(?:<[^>]+>\s*)?([^:：]+)[:：]\s*(.+)$",
    re.IGNORECASE,
)

NON_MAP_HINTS = (
    "hideout", "藏身处", "藏身處", "clearfell encampment", "清风营地", "清風營地",
    "ardura caravan", "阿杜拉商队", "阿杜拉商隊", "ziggurat encampment", "金字塔营地", "金字塔營地",
    "ziggurat refuge", "金字塔避难所", "金字塔避難所", "高塔避难所", "高塔避難所",
    "kingsmarch", "金司马区", "金司馬區", "the rogue harbour", "登录", "character selection", "角色选择",
    "trial of the sekhemas", "the temple of chaos", "town", "encampment", "refuge", "caravan", "hub",
)

_AREA_CODE_TOWN_RE = re.compile(r"(hideout|town|encampment|refuge|caravan|characterselect|login|hub|kingsmarch)", re.I)


def is_hideout_or_town(zone: str) -> bool:
    low = (zone or "").strip().lower()
    if not low:
        return True
    return any(h in low for h in NON_MAP_HINTS)


def is_likely_poe1_path(path_str: str) -> bool:
    """判断路径是否属于《流放之路 1》（严格排除，防止误识别 1 代）。"""
    low = (path_str or "").replace("/", "\\").lower()
    if not low:
        return False
    # 明确包含 2 代特征则不是 1 代
    if any(k in low for k in ("path of exile 2", "pathofexile2", "poe2", "poe 2", "降临", "流放之路2", "流放之路 2")):
        return False
    # WeGame 1 代固定 Rail ID 为 511，或目录名为 Path of Exile / 流放之路 且不含 2/降临
    if "(511)" in low or "\\path of exile\\" in low or "\\流放之路\\" in low or "\\流放之路(" in low:
        return True
    return False


def _is_poe2_game_dir(game_dir: Path) -> bool:
    """判定游戏目录为《流放之路 2》（兼容 Steam/独立端/WeGame 国服与自定义目录名，严格排除 1 代）。"""
    name_low = game_dir.name.lower()
    if "(511)" in name_low:
        return False
    if any(k in name_low for k in ("path of exile 2", "pathofexile2", "poe2", "poe 2", "降临", "降臨", "流放之路2", "流放之路 2", "流放2")):
        return True
    # 若目录名模糊（例如自定义盘符文件夹），检查 PoE2 专属特征（Bundles2 或 PathOfExile* 可执行文件且非 1 代路径）
    if is_likely_poe1_path(str(game_dir)):
        return False
    try:
        has_bundles = (game_dir / "Bundles2" / "_.index.bin").is_file()
        has_poe_exe = False
        for exe in game_dir.glob("*.exe"):
            el = exe.name.lower()
            if "poe2lab" in el or "patcher" in el:
                continue
            if "pathofexile2" in el or "poe2" in el:
                return True
            if "pathofexile" in el:
                has_poe_exe = True
        if has_poe_exe and (has_bundles or (game_dir / "logs" / "Client.txt").is_file() or (game_dir / "logs" / "KakaoClient.txt").is_file()):
            return True
    except Exception:
        pass
    return False


def _detect_running_poe2_dirs() -> list[Path]:
    """零侵入读取当前运行中的 PoE2 游戏进程所在目录（即使装在任意自定义路径也能 100% 瞬间命中）。"""
    dirs: list[Path] = []
    seen: set[str] = set()
    if os.name != "nt":
        return dirs
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == wintypes.HANDLE(-1).value:
            return dirs
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                exe_name = (pe.szExeFile or "").lower()
                if ("pathofexile" in exe_name or "poe2" in exe_name) and "poe2lab" not in exe_name and "patcher" not in exe_name:
                    hproc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pe.th32ProcessID)
                    if hproc:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            sz = wintypes.DWORD(1024)
                            if k32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)) and buf.value:
                                p_dir = Path(buf.value).parent
                                for cand_dir in (p_dir, p_dir.parent):
                                    s = str(cand_dir)
                                    if not is_likely_poe1_path(s) and s.lower() not in seen:
                                        seen.add(s.lower())
                                        dirs.append(cand_dir)
                        finally:
                            k32.CloseHandle(hproc)
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return dirs


def _registry_poe2_roots() -> list[Path]:
    """从 Windows 注册表读取 Steam / GGG 独立端 / WeGame 真实安装路径（支持任意盘符）。"""
    roots: list[Path] = []
    if os.name != "nt":
        return roots
    try:
        import winreg
    except Exception:
        return roots

    def _add(p: Path) -> None:
        try:
            if p.exists() and p.is_dir():
                roots.append(p)
        except Exception:
            pass

    reg_queries = [
        (winreg.HKEY_CURRENT_USER, r"Software\GrindingGearGames\Path of Exile 2", ("InstallLocation", "InstallDir", "Path")),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GrindingGearGames\Path of Exile 2", ("InstallLocation", "InstallDir", "Path")),
        (winreg.HKEY_CURRENT_USER, r"Software\Tencent\WeGame", ("InstallPath", "RailAppsPath", "GameInstallPath")),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Tencent\WeGame", ("InstallPath", "RailAppsPath")),
    ]
    for hive, sub, vals in reg_queries:
        try:
            with winreg.OpenKey(hive, sub) as k:
                for vn in vals:
                    try:
                        v, _ = winreg.QueryValueEx(k, vn)
                        if isinstance(v, str) and v.strip():
                            bp = Path(v.strip().strip('"'))
                            _add(bp)
                            _add(bp / "rail_apps")
                            _add(bp.parent / "WeGameApps" / "rail_apps")
                    except Exception:
                        pass
        except Exception:
            pass

    # 扫描标准 Uninstall 注册表中的 Path of Exile 2 / 流放之路：降临 条目
    uninstall_paths = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for hive, sub in uninstall_paths:
        try:
            with winreg.OpenKey(hive, sub) as k:
                i = 0
                while True:
                    try:
                        sk_name = winreg.EnumKey(k, i)
                        i += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(k, sk_name) as sk:
                            dn = ""
                            loc = ""
                            try:
                                dn = str(winreg.QueryValueEx(sk, "DisplayName")[0] or "")
                            except Exception:
                                pass
                            if not any(t in dn.lower() for t in ("path of exile 2", "流放之路：降临", "流放之路降临", "流放之路2")):
                                continue
                            for key_n in ("InstallLocation", "InstallPath"):
                                try:
                                    loc = str(winreg.QueryValueEx(sk, key_n)[0] or "").strip().strip('"')
                                    if loc:
                                        break
                                except Exception:
                                    pass
                            if loc:
                                _add(Path(loc))
                    except Exception:
                        continue
        except Exception:
            pass
    return roots


def _steam_library_roots() -> list[Path]:
    """解析注册表与各盘符的 Steam libraryfolders.vdf，自动覆盖用户自定义盘符的 Steam 库。"""
    roots: list[Path] = []
    seen: set[str] = set()
    vdf_candidates: list[Path] = [
        Path(r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"),
        Path(r"C:\Program Files\Steam\steamapps\libraryfolders.vdf"),
    ]
    if os.name == "nt":
        try:
            import winreg
            for hive, sub, vn in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        sp = str(winreg.QueryValueEx(k, vn)[0] or "").strip()
                        if sp:
                            p_steam = Path(sp.replace("/", "\\"))
                            vdf_candidates.insert(0, p_steam / "steamapps" / "libraryfolders.vdf")
                            lib0 = p_steam / "steamapps" / "common"
                            if lib0.exists() and lib0.is_dir() and str(lib0).lower() not in seen:
                                seen.add(str(lib0).lower())
                                roots.append(lib0)
                except Exception:
                    pass
        except Exception:
            pass

    for drv_c in range(ord("C"), ord("Z") + 1):
        drv = Path(f"{chr(drv_c)}:\\")
        if drv.exists():
            for rel in (r"Steam\steamapps\libraryfolders.vdf", r"Games\Steam\steamapps\libraryfolders.vdf", r"SteamLibrary\libraryfolders.vdf"):
                cand = drv / rel
                if cand.exists():
                    vdf_candidates.append(cand)

    for vdf in vdf_candidates:
        if not vdf.exists():
            continue
        try:
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                raw_p = m.group(1).replace("\\\\", "\\")
                lib = Path(raw_p) / "steamapps" / "common"
                if lib.exists() and lib.is_dir() and str(lib).lower() not in seen:
                    seen.add(str(lib).lower())
                    roots.append(lib)
        except Exception:
            pass
    return roots


def _candidate_log_files_in_dir(game_dir: Path) -> list[Path]:
    """在给定游戏目录下检查所有常见 PoE2 日志子路径（含国际服/WeGame/韩服/子目录）。"""
    out: list[Path] = []
    for rel in (
        Path("logs") / "Client.txt",
        Path("Logs") / "Client.txt",
        Path("logs") / "KakaoClient.txt",
        Path("logs") / "Client_CN.txt",
        Path("Client") / "logs" / "Client.txt",
        Path("x64") / "logs" / "Client.txt",
        Path("Client.txt"),
    ):
        p = game_dir / rel
        if p.exists() and p.is_file():
            out.append(p)
    return out


def detect_client_txt_paths(extra_dirs: list[str] | None = None) -> list[str]:
    """全维度扫描《流放之路 2》（运行中进程 / 注册表 / Steam VDF / WeGame 国服 / 全盘）的 logs\\Client.txt。"""
    drives = [f"{chr(c)}:\\" for c in range(ord("C"), ord("Z") + 1) if Path(f"{chr(c)}:\\").exists()]
    rel_paths = [
        r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Program Files\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Games\SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Games\Path of Exile 2\logs\Client.txt",
        r"Game\Path of Exile 2\logs\Client.txt",
        r"Path of Exile 2\logs\Client.txt",
        r"PoE2\logs\Client.txt",
        r"Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Grinding Gear Games\Path of Exile 2\logs\Client.txt",
        r"Program Files\Epic Games\Path of Exile 2\logs\Client.txt",
        r"Epic Games\Path of Exile 2\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路降临\logs\Client.txt",
        r"WeGameApps\rail_apps\流放之路2\logs\Client.txt",
        r"WeGameApps\rail_apps\Path of Exile 2\logs\Client.txt",
        r"Program Files (x86)\WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"Tencent\WeGameApps\rail_apps\流放之路：降临\logs\Client.txt",
        r"腾讯游戏\流放之路：降临\logs\Client.txt",
        r"流放之路：降临\logs\Client.txt",
    ]
    found: list[str] = []
    seen: set[str] = set()

    def _add_if_valid(p: Path) -> None:
        try:
            if not (p.exists() and p.is_file()):
                return
            s = str(p.resolve())
            if is_likely_poe1_path(s):
                return
            if s.lower() not in seen:
                seen.add(s.lower())
                found.append(s)
        except Exception:
            pass

    # 1) 最高优先级：正在运行的游戏进程目录 + 用户已配置的游戏目录
    for raw_d in (extra_dirs or []):
        if raw_d and str(raw_d).strip():
            for lf in _candidate_log_files_in_dir(Path(str(raw_d).strip())):
                _add_if_valid(lf)
    for rdir in _detect_running_poe2_dirs():
        for lf in _candidate_log_files_in_dir(rdir):
            _add_if_valid(lf)

    # 2) 注册表 & Steam libraryfolders.vdf
    for rroot in _registry_poe2_roots():
        for lf in _candidate_log_files_in_dir(rroot):
            _add_if_valid(lf)
        try:
            for ch in rroot.iterdir():
                if ch.is_dir() and _is_poe2_game_dir(ch):
                    for lf in _candidate_log_files_in_dir(ch):
                        _add_if_valid(lf)
        except Exception:
            pass

    for lib in _steam_library_roots():
        for lf in _candidate_log_files_in_dir(lib / "Path of Exile 2"):
            _add_if_valid(lf)

    # 3) 全盘常见安装目录与 WeGame rail_apps 动态子目录扫描
    scan_parent_rels = (
        r"WeGameApps\rail_apps",
        r"WeGame\rail_apps",
        r"TGP\rail_apps",
        r"Program Files (x86)\WeGameApps\rail_apps",
        r"Program Files\WeGameApps\rail_apps",
        r"Tencent\WeGameApps\rail_apps",
        r"Games\WeGameApps\rail_apps",
        r"Game\WeGameApps\rail_apps",
        r"Games",
        r"Game",
        r"腾讯游戏",
    )
    for drv in drives:
        for rel in rel_paths:
            _add_if_valid(Path(drv) / rel)
        for prel in scan_parent_rels:
            wg = Path(drv) / prel
            if wg.exists() and wg.is_dir():
                try:
                    for child in wg.iterdir():
                        if child.is_dir() and _is_poe2_game_dir(child):
                            for lf in _candidate_log_files_in_dir(child):
                                _add_if_valid(lf)
                except Exception:
                    pass

    # 按最近修改时间倒序排列，优先选中玩家今天正在玩的那一份 Client.txt！
    found.sort(key=lambda sp: Path(sp).stat().st_mtime if Path(sp).exists() else 0.0, reverse=True)
    return found


def parse_log_lines(lines: list[str], now_ts: float | None = None) -> dict[str, Any]:
    """解析 Client.txt 文本行，输出今日/全量刷图流水、当前图状态与最新交易密语。"""
    now = now_ts or time.time()
    runs: list[dict[str, Any]] = []
    whispers: list[dict[str, Any]] = []
    cur_zone = ""
    cur_zone_start = 0.0
    cur_map: dict[str, Any] | None = None
    hideout_sec = 0.0
    total_deaths = 0
    matched_log_lines = 0
    pending_area_lvl = 0
    pending_area_ts = 0.0
    last_chat_enter_ts = -1.0

    def _close_map(end_ts: float) -> None:
        nonlocal cur_map
        if not cur_map:
            return
        dur = max(1, int(end_ts - cur_map["start_ts"]))
        if dur <= 3600:
            cur_map["duration_sec"] = dur
            runs.append(cur_map)
        cur_map = None

    def _record_zone_enter(zone: str, ts: float, ts_str: str, area_lvl: int = 0) -> None:
        nonlocal cur_zone, cur_zone_start, cur_map, hideout_sec
        if cur_zone and cur_zone_start > 0 and is_hideout_or_town(cur_zone):
            gap = max(0.0, ts - cur_zone_start)
            if gap <= 1800:
                hideout_sec += gap

        if is_hideout_or_town(zone):
            if cur_map and (ts - cur_map["last_ts"]) > 600:
                _close_map(cur_map["last_ts"])
        else:
            disp_zone = f"{zone} (Lv.{area_lvl})" if (area_lvl >= 65 and f"Lv.{area_lvl}" not in zone) else zone
            if cur_map and (cur_map["zone"] == disp_zone or cur_map["zone"].split(" (Lv.")[0] == zone) and (ts - cur_map["last_ts"]) <= 600:
                cur_map["portals"] += 1
                cur_map["last_ts"] = ts
            else:
                if cur_map:
                    _close_map(ts)
                cur_map = {
                    "zone": disp_zone,
                    "start_time": ts_str[-8:],
                    "start_ts": ts,
                    "last_ts": ts,
                    "duration_sec": 0,
                    "portals": 1,
                    "deaths": 0,
                    "whispers": 0,
                    "area_level": area_lvl,
                }
        cur_zone = zone
        cur_zone_start = ts

    # 先扫描一遍是否包含标准聊天区切图文案，若玩家隐藏系统消息或国服改了措辞则自动启用 Generating level 通用引擎兜底！
    has_chat_enter = any(
        ENTERED_EN_RE.search(ln) or ENTERED_CN_RE.search(ln)
        for ln in lines
    )

    for raw in lines:
        m = LOG_LINE_RE.match(raw.strip())
        if not m:
            continue
        matched_log_lines += 1
        ts_str, msg = m.group(1), m.group(2)
        try:
            dt = datetime.strptime(ts_str, "%Y/%m/%d %H:%M:%S")
            ts = dt.timestamp()
        except Exception:
            continue

        # 捕获 PoE2 引擎底层区域生成日志（中英文客户端 100% 都有！）
        gm = GEN_AREA_RE.search(msg)
        if gm:
            pending_area_lvl = int(gm.group(1) or 0)
            pending_area_ts = ts
            if not has_chat_enter:
                area_code = gm.group(2).strip()
                if _AREA_CODE_TOWN_RE.search(area_code):
                    _record_zone_enter("藏身处 / 城镇", ts, ts_str, 0)
                else:
                    clean_code = re.sub(r"^Map", "", area_code)
                    clean_code = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean_code).strip() or area_code
                    _record_zone_enter(clean_code, ts, ts_str, pending_area_lvl)
            continue

        # 密语
        wm = WHISPER_RE.search(msg)
        if wm:
            sender = wm.group(2).strip()
            body = wm.group(3).strip()
            is_trade = any(k in body.lower() for k in ("hi, i would like to buy", "你好", "我想买", "购买", "wtb", "listed for", "神圣", "崇高", "混沌", "divine", "exalted", "chaos"))
            whispers.append({
                "time": ts_str[-8:],
                "ts": ts,
                "sender": sender,
                "message": body[:180],
                "is_trade": is_trade,
            })
            if cur_map and is_trade:
                cur_map["whispers"] += 1
            continue

        # 阵亡
        if DEATH_RE.search(msg):
            total_deaths += 1
            if cur_map:
                cur_map["deaths"] += 1
            continue

        # 进出区域
        em = ENTERED_EN_RE.search(msg) or ENTERED_CN_RE.search(msg)
        if em:
            zone = em.group(1).strip().lstrip(":： ").rstrip(".。")
            lvl_use = pending_area_lvl if (abs(ts - pending_area_ts) <= 25) else 0
            last_chat_enter_ts = ts
            _record_zone_enter(zone, ts, ts_str, lvl_use)

    # 当前进行中的地图状态
    active_run = None
    if cur_map:
        elapsed = max(0, int(now - cur_map["start_ts"]))
        if not is_hideout_or_town(cur_zone) and elapsed <= 3600:
            active_run = {
                "zone": cur_map["zone"],
                "start_time": cur_map["start_time"],
                "start_ts": cur_map["start_ts"],
                "elapsed_sec": elapsed,
                "deaths": cur_map["deaths"],
            }
        else:
            _close_map(cur_map["last_ts"] + 30)

    total_map_sec = sum(r["duration_sec"] for r in runs)
    avg_sec = int(round(total_map_sec / len(runs))) if runs else 0
    fast_sec = min((r["duration_sec"] for r in runs), default=0)
    total_active = total_map_sec + hideout_sec
    hide_pct = int(round((hideout_sec / total_active) * 100)) if total_active > 0 else 0
    maps_per_hour = round((len(runs) / (total_active / 3600.0)), 1) if total_active >= 60 else (float(len(runs)) if runs else 0.0)

    return {
        "current_zone": cur_zone or "等待进入游戏区域",
        "in_map": bool(active_run),
        "active_run": active_run,
        "run_count": len(runs),
        "avg_sec": avg_sec,
        "fast_sec": fast_sec,
        "maps_per_hour": maps_per_hour,
        "hideout_sec": int(hideout_sec),
        "hideout_pct": hide_pct,
        "total_deaths": total_deaths,
        "trade_whisper_count": sum(1 for w in whispers if w["is_trade"]),
        "recent_runs": list(reversed(runs[-40:])),
        "recent_whispers": list(reversed(whispers[-20:])),
    }


DEMO_CLIENT_LOG = """2026/12/14 19:10:02 120001 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:10:42 120042 8a1 [INFO Client 1001] : You have entered Blooming Field.
2026/12/14 19:13:55 120235 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:14:20 120260 8a1 [INFO Client 1001] @From ExileTrader99: Hi, I would like to buy your Omen of Whittling listed for 4 divine in Standard
2026/12/14 19:14:55 120295 8a1 [INFO Client 1001] : You have entered Savannah.
2026/12/14 19:17:44 120464 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
2026/12/14 19:18:10 120490 8a1 [INFO Client 1001] : 你已进入 绝望荒原。
2026/12/14 19:21:05 120665 8a1 [INFO Client 1001] @来自 瓦尔商贩: 你好，我想购买你在瓦尔克拉斯征服者中标价 1 神圣石的 远古颚骨
2026/12/14 19:21:30 120690 8a1 [INFO Client 1001] : 你已进入 藏身处。
2026/12/14 19:22:02 120722 8a1 [INFO Client 1001] : You have entered Mire.
2026/12/14 19:25:18 120918 8a1 [INFO Client 1001] : You have entered Limestone Hideout.
"""


class ClientLogWatcher:
    """后台非阻塞增量监听本地 Client.txt。"""

    def __init__(
        self,
        on_update: Callable[[dict[str, Any]], None] | None = None,
        on_trade_whisper: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.path: str = ""
        self.on_update = on_update
        self.on_trade_whisper = on_trade_whisper
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_size = -1
        self._last_mtime = 0.0
        self._initialized_whispers = False
        self._seen_whisper_keys: set[str] = set()
        self.snapshot: dict[str, Any] = {
            "watching": False,
            "path": "",
            "detected_paths": detect_client_txt_paths(),
            **parse_log_lines([]),
        }

    def set_path(self, path: str) -> dict[str, Any]:
        p = (path or "").strip()
        self.path = p
        self._last_size = -1
        self._last_mtime = 0.0
        self._initialized_whispers = False
        self._seen_whisper_keys.clear()
        self._read_now()
        return self.get_snapshot()

    def load_demo(self) -> dict[str, Any]:
        parsed = parse_log_lines(DEMO_CLIENT_LOG.splitlines())
        self.snapshot = {
            "watching": False,
            "demo": True,
            "path": "演示日志 (1.0 国际服 + 国服混合样本)",
            "detected_paths": detect_client_txt_paths(),
            **parsed,
        }
        return self.get_snapshot()

    def start(self, path: str = "") -> None:
        if path:
            self.path = path
        elif not self.path:
            found = detect_client_txt_paths()
            if found:
                self.path = found[0]
        self._read_now()
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="PoE2ClientLogWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()

    def get_snapshot(self) -> dict[str, Any]:
        snap = dict(self.snapshot)
        # 实时刷新当前图读秒
        if snap.get("active_run") and snap["active_run"].get("start_ts"):
            ar = dict(snap["active_run"])
            ar["elapsed_sec"] = max(0, int(time.time() - float(ar["start_ts"])))
            snap["active_run"] = ar
        return snap

    def _read_now(self) -> None:
        p = Path(self.path) if self.path else None
        if not p or not p.exists() or not p.is_file():
            self.snapshot["watching"] = False
            self.snapshot["path"] = self.path
            return
        try:
            st = p.stat()
            if st.st_size == self._last_size and st.st_mtime == self._last_mtime:
                return
            self._last_size = st.st_size
            self._last_mtime = st.st_mtime
            # 仅读取末尾 1.5MB，速度极快（<15ms）且覆盖近期刷图记录；自动兼容 UTF-8 / UTF-8-BOM / GB18030
            tail_bytes = 1_500_000
            with p.open("rb") as f:
                if st.st_size > tail_bytes:
                    f.seek(st.st_size - tail_bytes)
                    f.readline()  # 丢弃截断首行
                raw_bytes = f.read()
            raw = raw_bytes.decode("utf-8-sig", errors="replace")
            parsed = parse_log_lines(raw.splitlines())
            if parsed.get("run_count", 0) == 0 and not parsed.get("active_run") and parsed.get("current_zone") == "等待进入游戏区域":
                # 尝试 GB18030 兜底（防止极少数系统/导出日志采用 ANSI/GBK 编码）
                try:
                    raw_gb = raw_bytes.decode("gb18030", errors="replace")
                    parsed_gb = parse_log_lines(raw_gb.splitlines())
                    if parsed_gb.get("run_count", 0) > 0 or parsed_gb.get("active_run") or parsed_gb.get("current_zone") != "等待进入游戏区域":
                        parsed = parsed_gb
                except Exception:
                    pass
            self.snapshot = {
                "watching": True,
                "demo": False,
                "path": str(p),
                "detected_paths": self.snapshot.get("detected_paths") or detect_client_txt_paths(),
                **parsed,
            }
            # 检测新到达的交易密语（首次启动仅登记历史不弹窗，后续新增实时推送交易快捷条）
            whispers = parsed.get("recent_whispers") or []
            if not self._initialized_whispers:
                for w in whispers:
                    self._seen_whisper_keys.add(f"{w.get('ts')}|{w.get('sender')}|{w.get('message')}")
                self._initialized_whispers = True
            else:
                for w in reversed(whispers):
                    key = f"{w.get('ts')}|{w.get('sender')}|{w.get('message')}"
                    if key not in self._seen_whisper_keys:
                        self._seen_whisper_keys.add(key)
                        if w.get("is_trade") and self.on_trade_whisper:
                            try:
                                self.on_trade_whisper(w)
                            except Exception:
                                pass
            if self.on_update:
                self.on_update(self.get_snapshot())
        except Exception:
            pass

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            self._read_now()
            self._stop_evt.wait(1.5)
