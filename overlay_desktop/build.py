"""一键编译流放实验室桌面悬浮助手 Windows 便携 EXE + ~60KB 增量热更新包 + 更新清单 (v1.3.0).

用法：
- 完整底座构建（首次发布或 PyInstaller/二进制依赖变动时）：
    python build.py
- 极速热更新构建（仅修改 ui/* 或纯 Python 业务模块，0.5 秒出 ~60KB 热更新包，省 99.6% 带宽！）：
    python build.py --hotfix-only
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from config_store import APP_VERSION, HOTFIX_VERSION

VENV_PYINSTALLER = ROOT / ".venv" / "Scripts" / "pyinstaller.exe"
DIST_EXE = ROOT / "dist" / "PoE2LabOverlay.exe"
OUT_ZIP = ROOT / "dist" / "PoE2Lab_Overlay_Win64.zip"

WEB_DOWNLOADS_DIR = Path(r"C:\Users\公司\.gemini\antigravity\scratch\poe2-foundry-web\downloads")
WEB_DOWNLOADS_ZIP = WEB_DOWNLOADS_DIR / "PoE2Lab_Overlay_Win64.zip"
WEB_DOWNLOADS_EXE = WEB_DOWNLOADS_DIR / "PoE2LabOverlay.exe"
WEB_HOTFIX_DIR = WEB_DOWNLOADS_DIR / "hotfix"
WEB_MANIFEST_JSON = WEB_DOWNLOADS_DIR / "desktop_manifest.json"

HOTFIX_PY_FILES = [
    "patch_manager.py",
    "trade_client.py",
    "price_engine.py",
    "vision_ocr.py",
    "stash_ledger.py",
    "cloud_sync.py",
    "log_watcher.py",
    "auth_client.py",
    "updater.py",
    "win_bridge.py",
    "item_zh_en_map.json",
    "trade2_stats_tw.json",
]
HOTFIX_UI_FILES = [
    "ui/index.html",
    "ui/app.css",
    "ui/app.js",
    "ui/popup.html",
    "ui/popup.css",
    "ui/popup.js",
    "ui/hud_maps.html",
    "ui/snip.html",
    "ui/drop_overlay.html",
]

RELEASE_CHANGELOG = [
    "【v1.5.2 关键修复】彻底修复管理员权限重启时触发「Failed to remove temporary directory (_MEI)」警告与「404 Not Found: index.html」白屏的问题：启动与提权前全面清理 PyInstaller 环境变量、前端界面持久化至 %APPDATA% 永不丢文件、管理员与普通模式隔离 WebView2 缓存目录！",
    "【v1.5.1 全新】悬浮窗内「🤖 一键 AI 问做装」：按 Ctrl+D 查完价不用切浏览器，直接在鼠标旁透明窗 5 秒出做装步骤与止损线；登录账号立享 20 次/天并自动同步到网页端历史对话！",
    "【v1.5.1 全新】网页 ↔ 桌面端「☁️ 云端漫游同步」：免费登录即可跨设备同步开荒进度、30 天仓库财富曲线、刷图账本、PoB2 角色与网页端「掉落过滤工坊」配置（一键云同步过滤直装进游戏 + F6 热重载）！",
    "【v1.5.1 全新】「🏆 全服 1.0 搬砖策略实测时薪榜」+「🔔 通货/暗金游戏内盯盘价格提醒」：实时对比各异界策略 D/小时并一键套用成本模板；神圣/预兆涨跌破目标价自动弹窗提醒！",
    "【v1.5.1 全新】「📸 刷图战报 & 鉴宝炫耀卡」一键直接复制到剪贴板（去 QQ 群直接 Ctrl+V 发高清暗金战报图）+ 登录后一键生成可点击的 poe2lab.cc/s/xxx 在线鉴宝短链！",
    "【v1.5.0.1】三大识图（Alt+A 截图查价 / Alt+G 地面掉落 / Alt+V 私人仓库图标估值）全面升级「多模态视觉 AI + 1.0 数据库交叉核验」（游客 5 次/天，免费登录解锁 30 次/天高速通道，不扣构筑提问次数）！",
    "【v1.5.0】智能多档词缀组合查价矩阵 + 假挂单压价去噪 + 一键传送卖家藏身处 + 透明穿透刷图收益 HUD (Alt+M/L) + 6 档 D 价语音过滤包！",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def build_hotfix_package() -> tuple[Path, str, int]:
    """打包仅含纯 Python 业务逻辑 + ui/* 的 ~60KB 增量热更新 ZIP（带逐文件 SHA-256 清单）。"""
    WEB_HOTFIX_DIR.mkdir(parents=True, exist_ok=True)
    hf_name = f"poe2lab_hotfix_{HOTFIX_VERSION}.zip"
    hf_path = WEB_HOTFIX_DIR / hf_name

    files_sha: dict[str, str] = {}
    entries: list[tuple[Path, str]] = []
    for py_fn in HOTFIX_PY_FILES:
        src = ROOT / py_fn
        if src.is_file():
            rel = f"py/{py_fn}"
            files_sha[rel] = sha256_file(src)
            entries.append((src, rel))
    for ui_rel in HOTFIX_UI_FILES:
        src = ROOT / ui_rel
        if src.is_file():
            files_sha[ui_rel] = sha256_file(src)
            entries.append((src, ui_rel))

    meta = {
        "core_version": APP_VERSION,
        "hotfix_version": HOTFIX_VERSION,
        "built_at": time.strftime("%Y-%m-%d %H:%M"),
        "files": files_sha,
    }
    with zipfile.ZipFile(hf_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr("hotfix_meta.json", json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"))
        for src, arc in entries:
            zf.write(src, arcname=arc)

    hf_sha = sha256_file(hf_path)
    hf_size = hf_path.stat().st_size
    print(f"Built Hotfix ZIP: {hf_path} ({hf_size / 1024:.1f} KB) SHA256={hf_sha[:16].upper()}")
    return hf_path, hf_sha, hf_size


def write_manifest(hf_path: Path, hf_sha: str, hf_size: int) -> None:
    exe_exists = WEB_DOWNLOADS_EXE.is_file()
    zip_exists = WEB_DOWNLOADS_ZIP.is_file()
    exe_size = WEB_DOWNLOADS_EXE.stat().st_size if exe_exists else 0
    zip_size = WEB_DOWNLOADS_ZIP.stat().st_size if zip_exists else 0
    manifest = {
        "core_version": APP_VERSION,
        "hotfix_version": HOTFIX_VERSION,
        "min_core_for_hotfix": APP_VERSION,
        "hotfix_url": f"/downloads/hotfix/{hf_path.name}",
        "hotfix_size_bytes": hf_size,
        "hotfix_size_kb": round(hf_size / 1024.0, 1),
        "hotfix_sha256": hf_sha,
        "core_exe_url": "/downloads/PoE2LabOverlay.exe" if exe_exists else "",
        "core_exe_size_bytes": exe_size,
        "core_exe_size_mb": f"{exe_size / (1024 * 1024):.1f} MB",
        "core_exe_sha256": sha256_file(WEB_DOWNLOADS_EXE) if exe_exists else "",
        "core_zip_url": "/downloads/PoE2Lab_Overlay_Win64.zip" if zip_exists else "",
        "core_zip_size_bytes": zip_size,
        "core_zip_size_mb": f"{zip_size / (1024 * 1024):.1f} MB",
        "core_zip_sha256": sha256_file(WEB_DOWNLOADS_ZIP) if zip_exists else "",
        "mirror_base_url": "",
        "changelog": RELEASE_CHANGELOG,
        "updated_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    WEB_MANIFEST_JSON.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote Manifest: {WEB_MANIFEST_JSON} (core={APP_VERSION}, hotfix={HOTFIX_VERSION})")


def main() -> int:
    hotfix_only = "--hotfix-only" in sys.argv
    WEB_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    if hotfix_only:
        hf_path, hf_sha, hf_size = build_hotfix_package()
        write_manifest(hf_path, hf_sha, hf_size)
        return 0

    if not VENV_PYINSTALLER.exists():
        print(f"ERROR: Missing pyinstaller at {VENV_PYINSTALLER}")
        return 1

    for d in (ROOT / "build", ROOT / "dist"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)

    cmd = [
        str(VENV_PYINSTALLER),
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "PoE2LabOverlay",
        "--icon", str(ROOT / "assets" / "app.ico"),
        "--add-data", f"{ROOT / 'ui'};ui",
        "--add-data", f"{ROOT / 'assets'};assets",
        "--add-data", f"{ROOT / 'item_zh_en_map.json'};.",
        "--add-data", f"{ROOT / 'trade2_stats_tw.json'};.",
        "--collect-all", "webview",
        "--collect-submodules", "pystray",
        "--hidden-import", "pystray._win32",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "PIL.ImageGrab",
        "--hidden-import", "auth_client",
        "--hidden-import", "updater",
        "--hidden-import", "price_engine",
        "--hidden-import", "vision_ocr",
        "--hidden-import", "stash_ledger",
        "--hidden-import", "cloud_sync",
        str(ROOT / "overlay_app.py"),
    ]
    print(f"Running PyInstaller (v{APP_VERSION})...")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0 or not DIST_EXE.exists():
        print("PyInstaller build failed!")
        return proc.returncode or 1

    print(f"Built EXE: {DIST_EXE} ({DIST_EXE.stat().st_size / (1024*1024):.2f} MB)")

    # Verify compiled EXE via headless --self-test
    print("Running compiled EXE --self-test ...")
    st = subprocess.run([str(DIST_EXE), "--self-test"], capture_output=True, timeout=45)
    if st.returncode != 0:
        print("WARNING: --windowed EXE returned non-zero:", st.returncode)
        return st.returncode

    # Create release ZIP (with Chinese manual + readme + MIT notices + portable exe)
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(DIST_EXE, arcname="PoE2LabOverlay/PoE2LabOverlay.exe")
        zf.write(ROOT / "manual.html", arcname="PoE2LabOverlay/使用说明.html")
        zf.write(ROOT / "启动前必看.txt", arcname="PoE2LabOverlay/启动前必看.txt")
        for notice in ("zhtw_LICENSE", "zhtw_THIRD-PARTY-NOTICES.txt"):
            np = ROOT / "assets" / notice
            if np.exists():
                zf.write(np, arcname=f"PoE2LabOverlay/licenses/{notice}")

    shutil.copy2(OUT_ZIP, WEB_DOWNLOADS_ZIP)
    shutil.copy2(DIST_EXE, WEB_DOWNLOADS_EXE)

    hf_path, hf_sha, hf_size = build_hotfix_package()
    write_manifest(hf_path, hf_sha, hf_size)

    h = sha256_file(WEB_DOWNLOADS_ZIP)
    print(f"Packaged ZIP: {WEB_DOWNLOADS_ZIP} ({WEB_DOWNLOADS_ZIP.stat().st_size / (1024*1024):.2f} MB) SHA256={h[:16].upper()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
