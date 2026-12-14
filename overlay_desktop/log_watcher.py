"""PoE2 Client.txt 本地实时监听与刷图效率引擎（零上传，纯本机只读）。"""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

LOG_LINE_RE = re.compile(
    r"^(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[[^\]]+\]\s*(.*)$"
)
ENTERED_EN_RE = re.compile(r":\s*You have entered\s+(.+?)\.\s*$")
ENTERED_CN_RE = re.compile(r"(?:你已进入|你进入了|你已经进入)\s*[:：]?\s*(.+?)[。.]?\s*$")
DEATH_RE = re.compile(r"(has been slain|已被击杀|阵亡了|你死亡了)", re.IGNORECASE)
WHISPER_RE = re.compile(
    r"@(From|来自)\s+(?:<[^>]+>\s*)?([^:：]+)[:：]\s*(.+)$",
    re.IGNORECASE,
)

NON_MAP_HINTS = (
    "hideout", "藏身处", "clearfell encampment", "清风营地",
    "ardura caravan", "阿杜拉商队", "ziggurat encampment", "金字塔营地",
    "ziggurat refuge", "金字塔避难所", "kingsmarch", "金司马区",
    "the rogue harbour", "登录", "character selection", "角色选择",
    "trial of the sekhemas", "the temple of chaos",
)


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
    """严格判定游戏目录为《流放之路 2》（绝不把流放之路 1 当成 2 代）。"""
    name_low = game_dir.name.lower()
    if "(511)" in name_low:
        return False
    if any(k in name_low for k in ("path of exile 2", "pathofexile2", "poe2", "poe 2", "降临", "流放之路2", "流放之路 2")):
        return True
    # 若目录名模糊（例如自定义安装名），检查目录内是否存在 PoE2 专属可执行文件
    try:
        for exe in game_dir.glob("*.exe"):
            el = exe.name.lower()
            if "pathofexile2" in el or "poe2" in el:
                return True
    except Exception:
        pass
    return False


def _steam_library_roots() -> list[Path]:
    """解析 Steam libraryfolders.vdf，自动覆盖用户自定义盘符的 Steam 库。"""
    roots: list[Path] = []
    vdf_candidates = [
        Path(r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"),
        Path(r"C:\Program Files\Steam\steamapps\libraryfolders.vdf"),
    ]
    for vdf in vdf_candidates:
        if not vdf.exists():
            continue
        try:
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                raw_p = m.group(1).replace("\\\\", "\\")
                lib = Path(raw_p) / "steamapps" / "common"
                if lib.exists() and lib.is_dir():
                    roots.append(lib)
        except Exception:
            pass
    return roots


def detect_client_txt_paths() -> list[str]:
    """严格仅扫描《流放之路 2》（Steam / 国际独立端 / Epic / 腾讯 WeGame 国服降临）的 logs\\Client.txt。"""
    drives = [f"{chr(c)}:\\" for c in range(ord("C"), ord("Z") + 1) if Path(f"{chr(c)}:\\").exists()]
    rel_paths = [
        r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Program Files\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
        r"Games\SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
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
    ]
    found: list[str] = []
    seen: set[str] = set()

    def _add_if_valid(p: Path) -> None:
        if not (p.exists() and p.is_file()):
            return
        s = str(p)
        if is_likely_poe1_path(s):
            return
        if s.lower() not in seen:
            seen.add(s.lower())
            found.append(s)

    for lib in _steam_library_roots():
        _add_if_valid(lib / "Path of Exile 2" / "logs" / "Client.txt")

    scan_parent_rels = (
        r"WeGameApps\rail_apps",
        r"Program Files (x86)\WeGameApps\rail_apps",
        r"Program Files\WeGameApps\rail_apps",
        r"Tencent\WeGameApps\rail_apps",
        r"Games\WeGameApps\rail_apps",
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
                            _add_if_valid(child / "logs" / "Client.txt")
                except Exception:
                    pass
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

    def _close_map(end_ts: float) -> None:
        nonlocal cur_map
        if not cur_map:
            return
        dur = max(1, int(end_ts - cur_map["start_ts"]))
        if dur <= 3600:
            cur_map["duration_sec"] = dur
            runs.append(cur_map)
        cur_map = None

    for raw in lines:
        m = LOG_LINE_RE.match(raw.strip())
        if not m:
            continue
        ts_str, msg = m.group(1), m.group(2)
        try:
            dt = datetime.strptime(ts_str, "%Y/%m/%d %H:%M:%S")
            ts = dt.timestamp()
        except Exception:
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
            if cur_zone and cur_zone_start > 0 and is_hideout_or_town(cur_zone):
                gap = max(0.0, ts - cur_zone_start)
                if gap <= 1800:
                    hideout_sec += gap

            if is_hideout_or_town(zone):
                # 回到藏身处：暂不立即结束，若换了新图才切；超过 10 分钟或切图自动结算
                if cur_map and (ts - cur_map["last_ts"]) > 600:
                    _close_map(cur_map["last_ts"])
            else:
                if cur_map and cur_map["zone"] == zone and (ts - cur_map["last_ts"]) <= 600:
                    cur_map["portals"] += 1
                    cur_map["last_ts"] = ts
                else:
                    if cur_map:
                        _close_map(ts)
                    cur_map = {
                        "zone": zone,
                        "start_time": ts_str[-8:],
                        "start_ts": ts,
                        "last_ts": ts,
                        "duration_sec": 0,
                        "portals": 1,
                        "deaths": 0,
                        "whispers": 0,
                    }
            cur_zone = zone
            cur_zone_start = ts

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
            # 仅读取末尾 1.5MB，速度极快（<15ms）且覆盖近期刷图记录
            tail_bytes = 1_500_000
            with p.open("rb") as f:
                if st.st_size > tail_bytes:
                    f.seek(st.st_size - tail_bytes)
                    f.readline()  # 丢弃截断首行
                raw = f.read().decode("utf-8", errors="ignore")
            parsed = parse_log_lines(raw.splitlines())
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
