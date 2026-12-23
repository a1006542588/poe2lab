"""流放实验室桌面悬浮助手 · 低流量双层应用内自动更新引擎 (v1.3.0).

为什么采用「双层增量更新」来节省 100Mbps 服务器带宽？
1. 第 1 层 · 热更新层（~55–90 KB 压缩包，节省 99.6% 流量！）：
   绝大多数更新只改前端界面 (ui/*) 与纯 Python 业务模块 (patch_manager / trade_client / log_watcher / auth_client / updater)。
   客户端拉取 ~60 KB 的 hotfix ZIP，逐文件校验 SHA-256 后原子落盘到 %APPDATA%\\PoE2LabOverlay\\hotfix\\，
   下次/自动重启时由 bootstrap_hotfix() 抢先挂载，完全无需重下 20 MB 的 PyInstaller EXE！
2. 第 2 层 · 底座 EXE 自更新层（仅当底层 Python 依赖或内置二进制变动时触发）：
   客户端对比 core_version，支持优先走镜像站 (mirror_base_url) 否则回落本站直链，
   流式下载新 EXE 并校验完整 SHA-256，写出防占用自替换 .cmd 批处理等待当前进程退出后原子覆盖并自动重启。
3. 零流量版本检测：
   请求 /api/workshop/desktop_manifest（仅 ~600 字节）并携带 If-None-Match ETag，未更新时返回 304 Not Modified（0 字节正文）。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from config_store import APP_VERSION, HOTFIX_VERSION, ConfigStore, get_data_dir
try:
    from ssl_helper import create_ssl_context, format_ssl_network_error
except Exception:
    def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:  # type: ignore[misc]
        return ssl.create_default_context()

    def format_ssl_network_error(exc: Any, prefix: str = "暂无法连接更新服务器") -> str:  # type: ignore[misc]
        return f"{prefix}：{str(exc)[:100]}"

def _vbs_escape(s: str) -> str:
    return str(s or "").replace('"', '""')


def _spawn_silent_vbs_updater(
    vbs_path: Path,
    pid: int,
    exe_path: Path,
    new_exe_path: Path | None = None,
) -> None:
    """使用纯 GUI 子系统的 wscript.exe 执行静默等待/替换/重启（Windows 10/11 绝不弹出黑框或终端窗口，完整支持中文路径）。"""
    dst_s = _vbs_escape(str(exe_path))
    if new_exe_path is not None:
        src_s = _vbs_escape(str(new_exe_path))
        swap_block = (
            f'src = "{src_s}"\r\n'
            f'dst = "{dst_s}"\r\n'
            "For i = 1 To 40\r\n"
            "  Err.Clear\r\n"
            "  fso.CopyFile src, dst, True\r\n"
            "  If Err.Number = 0 Then\r\n"
            "    fso.DeleteFile src, True\r\n"
            "    Exit For\r\n"
            "  End If\r\n"
            "  WScript.Sleep 350\r\n"
            "Next\r\n"
        )
    else:
        swap_block = f'dst = "{dst_s}"\r\n'

    vbs_script = (
        "On Error Resume Next\r\n"
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        'Set sh = CreateObject("WScript.Shell")\r\n'
        'Set procEnv = sh.Environment("PROCESS")\r\n'
        'procEnv.Remove "_PYI_APPLICATION_HOME_DIR"\r\n'
        'procEnv.Remove "_PYI_ARCHIVE_FILE"\r\n'
        'procEnv.Remove "_PYI_PARENT_PROCESS_LEVEL"\r\n'
        'procEnv.Remove "_PYI_PARENT_PID"\r\n'
        'procEnv.Remove "_PYI_SPLASH_IPC"\r\n'
        'Set wmi = GetObject("winmgmts://./root/cimv2")\r\n'
        f"targetPid = {int(pid)}\r\n"
        "For i = 1 To 30\r\n"
        '  Set procs = wmi.ExecQuery("SELECT ProcessId FROM Win32_Process WHERE ProcessId = " & targetPid)\r\n'
        "  If procs.Count = 0 Then Exit For\r\n"
        "  WScript.Sleep 300\r\n"
        "Next\r\n"
        "WScript.Sleep 350\r\n"
        f"{swap_block}"
        'sh.Run """" & dst & """", 1, False\r\n'
        "fso.DeleteFile WScript.ScriptFullName, True\r\n"
    )
    # UTF-16 LE with BOM: Windows Script Host 原生支持完整 Unicode/中文路径，彻底避免 GBK 乱码
    vbs_path.write_bytes(b"\xff\xfe" + vbs_script.encode("utf-16-le"))
    # 关键修复：彻底剔除 PyInstaller 6.x 注入的 _PYI_* 环境变量，否则重启后的 onefile EXE 会误判父进程 PID 不存在报错！
    clean_env = {
        k: v for k, v in os.environ.items()
        if not k.upper().startswith("_PYI_") and k.upper() not in ("TCL_LIBRARY", "TK_LIBRARY")
    }
    subprocess.Popen(
        ["wscript.exe", "//B", "//Nologo", str(vbs_path)],
        env=clean_env,
        close_fds=True,
    )


def _spawn_silent_installer_updater(
    vbs_path: Path,
    pid: int,
    setup_exe: Path,
    install_dir: Path,
    app_exe: Path,
) -> None:
    """使用纯 GUI wscript.exe 等待旧进程退出 → 静默运行 Inno Setup 原地覆盖升级 → 自动重启新版（零黑框，支持中文路径）。"""
    setup_s = _vbs_escape(str(setup_exe))
    dir_s = _vbs_escape(str(install_dir))
    app_s = _vbs_escape(str(app_exe))
    err_log_s = _vbs_escape(str(setup_exe.parent / "last_install_error.txt"))
    vbs_script = (
        "On Error Resume Next\r\n"
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        'Set sh = CreateObject("WScript.Shell")\r\n'
        'Set procEnv = sh.Environment("PROCESS")\r\n'
        'procEnv.Remove "_PYI_APPLICATION_HOME_DIR"\r\n'
        'procEnv.Remove "_PYI_ARCHIVE_FILE"\r\n'
        'procEnv.Remove "_PYI_PARENT_PROCESS_LEVEL"\r\n'
        'procEnv.Remove "_PYI_PARENT_PID"\r\n'
        'procEnv.Remove "_PYI_SPLASH_IPC"\r\n'
        'Set wmi = Nothing\r\n'
        'Set wmi = GetObject("winmgmts://./root/cimv2")\r\n'
        f"targetPid = {int(pid)}\r\n"
        "If Not (wmi Is Nothing) Then\r\n"
        "  For i = 1 To 40\r\n"
        '    Set procs = wmi.ExecQuery("SELECT ProcessId FROM Win32_Process WHERE ProcessId = " & targetPid)\r\n'
        "    If Err.Number <> 0 Then Exit For\r\n"
        "    If procs.Count = 0 Then Exit For\r\n"
        "    WScript.Sleep 250\r\n"
        "  Next\r\n"
        "Else\r\n"
        "  WScript.Sleep 2000\r\n"
        "End If\r\n"
        "WScript.Sleep 400\r\n"
        "Err.Clear\r\n"
        f'cmd = """{setup_s}"" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /SP- /DIR=""{dir_s}"""\r\n'
        "rc = sh.Run(cmd, 0, True)\r\n"
        "If Err.Number <> 0 Or rc <> 0 Then\r\n"
        f'  Set ef = fso.CreateTextFile("{err_log_s}", True, False)\r\n'
        '  If Not (ef Is Nothing) Then ef.WriteLine("rc=" & rc & " err=" & Err.Number): ef.Close\r\n'
        "End If\r\n"
        "WScript.Sleep 300\r\n"
        f'If fso.FileExists("{app_s}") Then sh.Run """{app_s}""", 1, False\r\n'
        f'If fso.FileExists("{setup_s}") Then fso.DeleteFile "{setup_s}", True\r\n'
        "fso.DeleteFile WScript.ScriptFullName, True\r\n"
    )
    vbs_path.write_bytes(b"\xff\xfe" + vbs_script.encode("utf-16-le"))
    clean_env = {
        k: v for k, v in os.environ.items()
        if not k.upper().startswith("_PYI_") and k.upper() not in ("TCL_LIBRARY", "TK_LIBRARY")
    }
    subprocess.Popen(
        ["wscript.exe", "//B", "//Nologo", str(vbs_path)],
        env=clean_env,
        close_fds=True,
    )


def _schedule_clean_exit(on_schedule_quit: Callable[[], None] | None) -> None:
    """安全关闭非 UI 后台资源（托盘/热键/定时器）并在短延迟后硬退出，绝不跨线程调 WinForms destroy() 防死锁！"""
    def _hard_watchdog() -> None:
        time.sleep(1.8)
        os._exit(0)

    def _do_exit() -> None:
        # 独立看门狗保证即使清理回调阻塞也必定在 1.8 秒内退出释放 EXE 文件锁
        threading.Thread(target=_hard_watchdog, daemon=True).start()
        try:
            if on_schedule_quit:
                on_schedule_quit()
        except Exception:
            pass
        time.sleep(0.35)
        os._exit(0)

    threading.Timer(0.45, _do_exit).start()


def parse_ver(v: str) -> tuple[int, ...]:
    parts: list[int] = []
    for tok in str(v or "0").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in tok if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def get_hotfix_dir() -> Path:
    return get_data_dir() / "hotfix"


def bootstrap_hotfix() -> dict[str, Any]:
    """在主程序导入业务模块之前调用：校验并挂载 %APPDATA%\\PoE2LabOverlay\\hotfix\\ 增量热更新层。"""
    hf_dir = get_hotfix_dir()
    meta_path = hf_dir / "hotfix_meta.json"
    info: dict[str, Any] = {
        "active": False,
        "core_version": APP_VERSION,
        "hotfix_version": HOTFIX_VERSION,
        "ui_dir": None,
        "py_dir": None,
    }
    if not meta_path.is_file():
        return info
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if str(meta.get("core_version") or "") != APP_VERSION:
            # 底座 EXE 已升级到新版本，旧版热更新自动清理失效
            shutil.rmtree(hf_dir, ignore_errors=True)
            return info
        hf_ver = str(meta.get("hotfix_version") or "")
        if parse_ver(hf_ver) <= parse_ver(HOTFIX_VERSION):
            # 当前内嵌版本已 >= 本地热更新版本，无需挂载旧热更新
            return info
        files_map = meta.get("files") or {}
        if not isinstance(files_map, dict) or not files_map:
            return info
        # 逐文件 SHA-256 完整性校验（约 2–4 ms，彻底防损坏或半截解压）
        for rel, expected_sha in files_map.items():
            fp = (hf_dir / rel).resolve()
            if not str(fp).startswith(str(hf_dir.resolve())) or not fp.is_file():
                return info
            if _sha256_file(fp) != str(expected_sha or "").lower():
                return info
        py_dir = hf_dir / "py"
        ui_dir = hf_dir / "ui"
        if py_dir.is_dir():
            py_s = str(py_dir)
            if py_s not in sys.path:
                sys.path.insert(0, py_s)
        info["active"] = True
        info["hotfix_version"] = hf_ver
        info["ui_dir"] = ui_dir if (ui_dir / "index.html").is_file() else None
        info["py_dir"] = py_dir if py_dir.is_dir() else None
        return info
    except Exception:
        return info


def _resolve_download_urls(rel_or_abs: str, server_url: str, mirror_base: str = "") -> list[str]:
    u = (rel_or_abs or "").strip()
    if not u:
        return []
    if u.startswith(("http://", "https://")):
        return [u]
    path_part = u if u.startswith("/") else "/" + u
    urls: list[str] = []
    mb = (mirror_base or "").strip().rstrip("/")
    if mb:
        urls.append(mb + path_part)
    sv = (server_url or "https://poe2lab.cc").strip().rstrip("/")
    urls.append(sv + path_part)
    return urls


def _safe_extract_zip(zip_path: Path, dst_dir: Path) -> None:
    """带 zip-slip 路径穿越防护的安全解压。"""
    dst_resolved = dst_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            name = member.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"非法压缩包路径：{name}")
            target = (dst_resolved / name).resolve()
            if not str(target).startswith(str(dst_resolved)):
                raise ValueError(f"路径越界：{name}")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)


class DesktopUpdater:
    """应用内双层增量更新管理器（低带宽 + SHA-256 强校验 + 断网安全回退）。"""

    def __init__(self, cfg: ConfigStore, active_hotfix_version: str = HOTFIX_VERSION):
        self.cfg = cfg
        self.current_core = APP_VERSION
        self.current_hotfix = active_hotfix_version or HOTFIX_VERSION
        self._etag = ""
        self._last_manifest: dict[str, Any] | None = None
        self._last_check: dict[str, Any] = {
            "ok": True,
            "status": "unknown",
            "update_available": False,
            "update_kind": "none",
            "current_core": self.current_core,
            "current_hotfix": self.current_hotfix,
            "latest_core": self.current_core,
            "latest_hotfix": self.current_hotfix,
            "size_label": "",
            "changelog": [],
            "checked_at": "",
        }
        self._lock = threading.Lock()
        self._applying = False

    def get_status(self) -> dict[str, Any]:
        return dict(self._last_check)

    def check_update(self, force: bool = False) -> dict[str, Any]:
        base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
        url = f"{base}/api/workshop/desktop_manifest"
        headers = {"User-Agent": f"PoE2LabOverlay/{self.current_core}"}
        if self._etag and not force:
            headers["If-None-Match"] = self._etag

        manifest = self._last_manifest
        try:
            req = urllib.request.Request(url, headers=headers, method="GET")
            ctx = create_ssl_context()
            with urllib.request.urlopen(req, timeout=12.0, context=ctx) as resp:
                raw = resp.read().decode("utf-8")
                manifest = json.loads(raw)
                et = resp.headers.get("ETag") or ""
                if et:
                    self._etag = et
                self._last_manifest = manifest
        except urllib.error.HTTPError as he:
            if he.code == 304 and manifest is not None:
                pass
            else:
                return {
                    **self._last_check,
                    "ok": False,
                    "status": "error",
                    "error": f"检查更新失败 (HTTP {he.code})",
                }
        except Exception as exc:
            return {
                **self._last_check,
                "ok": False,
                "status": "error",
                "error": format_ssl_network_error(exc, "暂无法连接更新服务器"),
            }

        if not isinstance(manifest, dict):
            return {**self._last_check, "ok": False, "status": "error", "error": "更新清单格式异常"}

        latest_core = str(manifest.get("core_version") or self.current_core)
        latest_hotfix = str(manifest.get("hotfix_version") or latest_core)
        min_core_hf = str(manifest.get("min_core_for_hotfix") or latest_core)
        hotfix_url = str(manifest.get("hotfix_url") or "")
        setup_url = str(manifest.get("setup_url") or "")
        core_exe_url = str(manifest.get("core_exe_url") or "")
        changelog = manifest.get("changelog") or []

        need_core = parse_ver(latest_core) > parse_ver(self.current_core) and bool(setup_url or core_exe_url)
        can_hotfix = (
            not need_core
            and parse_ver(self.current_core) >= parse_ver(min_core_hf)
            and parse_ver(latest_hotfix) > parse_ver(self.current_hotfix)
            and bool(hotfix_url)
        )

        if can_hotfix:
            status = "hotfix_available"
            kind = "hotfix"
            kb = float(manifest.get("hotfix_size_kb") or 0)
            size_label = f"{kb:.1f} KB 极速热更新（省 98% 流量）" if kb > 0 else "轻量热更新包"
        elif need_core:
            status = "core_available"
            kind = "core"
            sz = manifest.get("setup_size_mb") or manifest.get("core_exe_size_mb") or "约 20 MB"
            size_label = f"{sz} 官方安装包静默升级" if setup_url else f"{sz} 完整底座升级"
        else:
            status = "up_to_date"
            kind = "none"
            size_label = "已是最新版本"

        res = {
            "ok": True,
            "status": status,
            "update_available": can_hotfix or need_core,
            "update_kind": kind,
            "current_core": self.current_core,
            "current_hotfix": self.current_hotfix,
            "latest_core": latest_core,
            "latest_hotfix": latest_hotfix,
            "size_label": size_label,
            "changelog": changelog if isinstance(changelog, list) else [],
            "updated_at": str(manifest.get("updated_at") or ""),
            "checked_at": time.strftime("%H:%M:%S"),
            "is_frozen": bool(getattr(sys, "frozen", False)),
        }
        self._last_check = res
        return res

    def _download_with_progress(
        self,
        urls: list[str],
        dest_path: Path,
        expected_sha256: str,
        on_progress: Callable[[int, str], None] | None = None,
    ) -> tuple[bool, str]:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        last_err = "下载地址为空"
        ctx = create_ssl_context()
        for idx, url in enumerate(urls):
            tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
            try:
                if on_progress:
                    on_progress(5, f"正在连接更新节点 ({idx + 1}/{len(urls)})…")
                req = urllib.request.Request(url, headers={"User-Agent": f"PoE2LabOverlay/{self.current_core}"})
                with urllib.request.urlopen(req, timeout=45.0, context=ctx) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    done = 0
                    h = hashlib.sha256()
                    with tmp_path.open("wb") as f:
                        while True:
                            chunk = resp.read(65536)
                            if not chunk:
                                break
                            f.write(chunk)
                            h.update(chunk)
                            done += len(chunk)
                            if on_progress:
                                if total > 0:
                                    pct = min(92, max(8, int(done * 88 / total) + 5))
                                    on_progress(pct, f"下载中 {done / 1024:.0f} KB / {total / 1024:.0f} KB…")
                                else:
                                    pct = min(90, 10 + int(done / (128 * 1024)) % 75)
                                    on_progress(pct, f"下载中 {done / 1024:.0f} KB…")
                actual_sha = h.hexdigest().lower()
                exp = (expected_sha256 or "").strip().lower()
                if not exp:
                    tmp_path.unlink(missing_ok=True)
                    last_err = "更新清单缺少 SHA-256 校验摘要，为确保安全已拒绝安装"
                    continue
                if actual_sha != exp:
                    tmp_path.unlink(missing_ok=True)
                    last_err = "SHA-256 完整性校验未通过（文件可能传输中断）"
                    continue
                if dest_path.exists():
                    dest_path.unlink(missing_ok=True)
                tmp_path.replace(dest_path)
                return True, ""
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                last_err = str(exc)[:140]
        return False, last_err

    def apply_update(
        self,
        on_progress: Callable[[int, str], None] | None = None,
        on_schedule_quit: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if self._applying:
                return {"ok": False, "error": "更新任务正在进行中，请稍候…"}
            self._applying = True
        try:
            chk = self.check_update(force=True)
            if not chk.get("ok"):
                return chk
            if not chk.get("update_available"):
                return {"ok": True, "restarting": False, "message": "当前已是最新版本，无需更新！"}

            manifest = self._last_manifest or {}
            base = (self.cfg.get("server_url") or "https://poe2lab.cc").rstrip("/")
            mirror = str(manifest.get("mirror_base_url") or "")
            upd_dir = get_data_dir() / "updates"
            upd_dir.mkdir(parents=True, exist_ok=True)

            if chk["update_kind"] == "hotfix":
                return self._apply_hotfix(manifest, base, mirror, upd_dir, on_progress, on_schedule_quit)
            return self._apply_core_exe(manifest, base, mirror, upd_dir, on_progress, on_schedule_quit)
        finally:
            with self._lock:
                self._applying = False

    def _apply_hotfix(
        self,
        manifest: dict[str, Any],
        base: str,
        mirror: str,
        upd_dir: Path,
        on_progress: Callable[[int, str], None] | None,
        on_schedule_quit: Callable[[], None] | None,
    ) -> dict[str, Any]:
        urls = _resolve_download_urls(str(manifest.get("hotfix_url") or ""), base, mirror)
        zip_path = upd_dir / "hotfix_download.zip"
        ok, err = self._download_with_progress(
            urls, zip_path, str(manifest.get("hotfix_sha256") or ""), on_progress
        )
        if not ok:
            return {"ok": False, "error": f"下载增量热更新包失败：{err}"}

        if on_progress:
            on_progress(94, "正在校验文件完整性并原子部署…")

        staging = get_data_dir() / "hotfix_staging"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)

        try:
            _safe_extract_zip(zip_path, staging)
            meta_p = staging / "hotfix_meta.json"
            if not meta_p.is_file():
                raise ValueError("热更新包缺少 hotfix_meta.json")
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            if str(meta.get("core_version") or "") != self.current_core:
                raise ValueError("热更新包与当前底座版本不匹配")
            files_map = meta.get("files") or {}
            if not files_map:
                raise ValueError("热更新清单为空")
            for rel, exp_sha in files_map.items():
                fp = (staging / rel).resolve()
                if not fp.is_file() or _sha256_file(fp) != str(exp_sha or "").lower():
                    raise ValueError(f"内部文件校验失败：{rel}")

            target = get_hotfix_dir()
            backup = get_data_dir() / "hotfix_prev"
            moved_old = False
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            if target.exists():
                target.replace(backup)
                moved_old = True
            try:
                staging.replace(target)
            except Exception:
                # 若替换目标目录因杀软占用失败，立即把原热更目录回滚还原！
                if moved_old and backup.exists() and not target.exists():
                    try:
                        backup.replace(target)
                    except Exception:
                        pass
                raise
            shutil.rmtree(backup, ignore_errors=True)
            zip_path.unlink(missing_ok=True)
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            return {"ok": False, "error": f"热更新部署失败（已保留原版）：{str(exc)[:140]}"}

        new_ver = str(manifest.get("hotfix_version") or "")
        self.current_hotfix = new_ver
        if on_progress:
            on_progress(100, f"热更新 v{new_ver} 部署完成，正在重启生效…")

        # 仅在冻结 EXE 下通过纯 GUI 的 wscript.exe 静默拉起新进程并退出（绝不弹黑框！）
        restarting = False
        if getattr(sys, "frozen", False):
            restarting = True
            exe_path = Path(sys.executable).resolve()
            vbs = upd_dir / "relaunch_hotfix.vbs"
            _spawn_silent_vbs_updater(vbs, os.getpid(), exe_path, new_exe_path=None)
            _schedule_clean_exit(on_schedule_quit)

        return {
            "ok": True,
            "kind": "hotfix",
            "new_version": new_ver,
            "restarting": restarting,
            "message": f"已完成增量热更新至 v{new_ver}（仅耗 {manifest.get('hotfix_size_kb', 60)} KB）！"
            + ("程序将在 1 秒内自动重启生效。" if restarting else "请重新启动程序生效。"),
        }

    def _apply_core_exe(
        self,
        manifest: dict[str, Any],
        base: str,
        mirror: str,
        upd_dir: Path,
        on_progress: Callable[[int, str], None] | None,
        on_schedule_quit: Callable[[], None] | None,
    ) -> dict[str, Any]:
        if not getattr(sys, "frozen", False):
            return {
                "ok": False,
                "error": "当前为源码开发运行模式，底座 EXE 自替换仅在打包版 PoE2LabOverlay.exe 中执行。",
            }

        setup_rel = str(manifest.get("setup_url") or "")
        if setup_rel:
            urls = _resolve_download_urls(setup_rel, base, mirror)
            setup_file = upd_dir / "PoE2Lab_Overlay_Setup_update.exe"
            ok, err = self._download_with_progress(
                urls, setup_file, str(manifest.get("setup_sha256") or ""), on_progress
            )
            if not ok:
                return {"ok": False, "error": f"下载新版安装包失败：{err}"}

            if on_progress:
                on_progress(96, "SHA-256 校验通过，正在准备静默升级并重启…")

            cur_exe = Path(sys.executable).resolve()
            if (cur_exe.parent / "_internal").is_dir():
                install_dir = cur_exe.parent
            else:
                local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
                install_dir = Path(local_app) / "Programs" / "PoE2LabOverlay"
            target_exe = install_dir / "PoE2LabOverlay.exe"
            vbs = upd_dir / "apply_installer_update.vbs"
            _spawn_silent_installer_updater(vbs, os.getpid(), setup_file, install_dir, target_exe)
            if on_progress:
                on_progress(100, "校验通过，正在静默安装新版并自动重启…")
            _schedule_clean_exit(on_schedule_quit)
            return {
                "ok": True,
                "kind": "core",
                "new_version": str(manifest.get("core_version") or ""),
                "restarting": True,
                "message": f"新版 v{manifest.get('core_version')} 安装包校验通过，正在后台静默升级并自动重启…",
            }

        urls = _resolve_download_urls(str(manifest.get("core_exe_url") or ""), base, mirror)
        new_exe = upd_dir / "PoE2LabOverlay_new.exe"
        ok, err = self._download_with_progress(
            urls, new_exe, str(manifest.get("core_exe_sha256") or ""), on_progress
        )
        if not ok:
            return {"ok": False, "error": f"下载新版底座程序失败：{err}"}

        if on_progress:
            on_progress(96, "SHA-256 校验通过，正在准备无缝替换并重启…")

        cur_exe = Path(sys.executable).resolve()
        vbs = upd_dir / "apply_core_update.vbs"
        _spawn_silent_vbs_updater(vbs, os.getpid(), cur_exe, new_exe_path=new_exe)
        if on_progress:
            on_progress(100, "校验通过，正在静默替换并自动重启新版…")
        _schedule_clean_exit(on_schedule_quit)
        return {
            "ok": True,
            "kind": "core",
            "new_version": str(manifest.get("core_version") or ""),
            "restarting": True,
            "message": f"新版底座 v{manifest.get('core_version')} 校验通过，程序正在自动替换并重启…",
        }
