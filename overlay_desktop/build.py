"""一键编译流放实验室桌面悬浮助手 v2.0+ Windows 安装包 (--onedir + Inno Setup 6) + 便携 ZIP + ~400KB 增量热更新包。

用法：
- 完整底座 + 官方安装包构建：
    python build.py
- 极速热更新构建（仅改 ui/* 或纯 Python 模块，省 98% 带宽！）：
    python build.py --hotfix-only
"""
from __future__ import annotations

import hashlib
import json
import os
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
DIST_DIR = ROOT / "dist" / "PoE2LabOverlay"
DIST_EXE = DIST_DIR / "PoE2LabOverlay.exe"
OUT_SETUP = ROOT / "dist" / "PoE2Lab_Overlay_Setup.exe"
OUT_ZIP = ROOT / "dist" / "PoE2Lab_Overlay_Win64.zip"

WEB_DOWNLOADS_DIR = Path(r"C:\Users\公司\.gemini\antigravity\scratch\poe2-foundry-web\downloads")
WEB_DOWNLOADS_SETUP = WEB_DOWNLOADS_DIR / "PoE2Lab_Overlay_Setup.exe"
WEB_DOWNLOADS_ZIP = WEB_DOWNLOADS_DIR / "PoE2Lab_Overlay_Win64.zip"
WEB_HOTFIX_DIR = WEB_DOWNLOADS_DIR / "hotfix"
WEB_MANIFEST_JSON = WEB_DOWNLOADS_DIR / "desktop_manifest.json"

HOTFIX_PY_FILES = [
    "patch_manager.py",
    "price_patch_engine.py",
    "trade_client.py",
    "tablet_engine.py",
    "hollow_grid.py",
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
    "ui/bag_overlay.html",
]

RELEASE_CHANGELOG = [
    "【v2.2.0 完整客户端 8 大全功能补丁工坊】升级自研 Rust 解包与写回引擎（支持国服 WeGame / 国际服 Steam·Epic 与独立端 GGPK）：新增全 16 阶引路石精准标阶与底价 + 高收益词缀高亮、8 大先驱碑牌精确 ID 显价 + 40+ 核心词缀 T0/T1/T2 实时区间价、28 项异界灭团高危词缀原生警报（禁回复/降抗上限/物反元反/怪暴击/诅咒/防具总降/燃烧感电地面）、全 38 种预兆 + 16 灵魂核心 + 常规符文 + 13 涂油情感 + 完美/腐化精髓一句话功能简称、38 种终局毕业做装底材防漏标示、可选装备极品词缀标星，内置 3 套一键预设与 100% SHA-256 无损还原！",
    "【v2.1.0 游戏内原生物价直显补丁】全新自研轻量 Rust 引擎 (poe2lab_bundle_tool.exe，零闭源 DLL)，实时通货（神圣石恒显今日 D:E 汇率）、传奇暗金原生写入游戏表。",
    "【v2.0.2 游戏内真镂空穿透浮层】Win32 逐像素透明 + 硬件点击穿透网格（12×5 背包 / 12×12 仓 / 24×24 大仓），修复扫包连扫与国服误读 1 代旧角色。",
]


def find_iscc() -> Path | None:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    candidates = [
        Path(local_app) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    w = shutil.which("ISCC.exe")
    return Path(w) if w else None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def build_hotfix_package() -> tuple[Path, str, int]:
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
    setup_exists = WEB_DOWNLOADS_SETUP.is_file()
    zip_exists = WEB_DOWNLOADS_ZIP.is_file()
    setup_size = WEB_DOWNLOADS_SETUP.stat().st_size if setup_exists else 0
    zip_size = WEB_DOWNLOADS_ZIP.stat().st_size if zip_exists else 0
    setup_sha = sha256_file(WEB_DOWNLOADS_SETUP) if setup_exists else ""
    manifest = {
        "core_version": APP_VERSION,
        "hotfix_version": HOTFIX_VERSION,
        "min_core_for_hotfix": APP_VERSION,
        "hotfix_url": f"/downloads/hotfix/{hf_path.name}",
        "hotfix_size_bytes": hf_size,
        "hotfix_size_kb": round(hf_size / 1024.0, 1),
        "hotfix_sha256": hf_sha,
        # v2.0+ 官方安装包静默自动升级字段
        "setup_url": "/downloads/PoE2Lab_Overlay_Setup.exe" if setup_exists else "",
        "setup_size_bytes": setup_size,
        "setup_size_mb": f"{setup_size / (1024 * 1024):.1f} MB",
        "setup_sha256": setup_sha,
        # 兼容 v1.5.x 旧版单文件客户端：触发底座升级时引导运行官方安装包迁移至 v2.0
        "core_exe_url": "/downloads/PoE2Lab_Overlay_Setup.exe" if setup_exists else "",
        "core_exe_size_bytes": setup_size,
        "core_exe_size_mb": f"{setup_size / (1024 * 1024):.1f} MB",
        "core_exe_sha256": setup_sha,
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

    iscc = find_iscc()
    if not iscc:
        print("ERROR: Missing Inno Setup 6 (ISCC.exe)!")
        return 1

    for d in (ROOT / "build", ROOT / "dist"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)

    cmd = [
        str(VENV_PYINSTALLER),
        "--noconfirm",
        "--clean",
        "--onedir",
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
        "--hidden-import", "tablet_engine",
        "--hidden-import", "hollow_grid",
        "--hidden-import", "price_patch_engine",
        str(ROOT / "overlay_app.py"),
    ]
    print(f"Running PyInstaller --onedir (v{APP_VERSION})...")
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0 or not DIST_EXE.exists():
        print("PyInstaller build failed!")
        return proc.returncode or 1

    print(f"Built --onedir app: {DIST_EXE}")

    # Verify compiled EXE via headless --self-test
    print("Running compiled --onedir EXE --self-test ...")
    st = subprocess.run([str(DIST_EXE), "--self-test"], capture_output=True, timeout=45)
    if st.returncode != 0:
        print("ERROR: --self-test returned non-zero:", st.returncode)
        return st.returncode
    print("[PASS] --onedir EXE --self-test succeeded!")

    # Compile real Windows Installer via Inno Setup 6 (UTF-8 BOM ensured for Chinese strings)
    iss_path = ROOT / "installer.iss"
    raw_iss = iss_path.read_bytes()
    if not raw_iss.startswith(b"\xef\xbb\xbf"):
        iss_path.write_bytes(b"\xef\xbb\xbf" + raw_iss)

    print(f"Compiling Windows Installer via Inno Setup ({iscc})...")
    iproc = subprocess.run(
        [str(iscc), f"/DMyAppVersion={APP_VERSION}", str(iss_path)],
        cwd=str(ROOT),
    )
    if iproc.returncode != 0 or not OUT_SETUP.exists():
        print("Inno Setup compilation failed!")
        return iproc.returncode or 1

    print(f"Built Windows Installer: {OUT_SETUP} ({OUT_SETUP.stat().st_size / (1024*1024):.2f} MB)")

    # Also build portable --onedir ZIP as fallback
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in DIST_DIR.rglob("*"):
            if p.is_file():
                rel = p.relative_to(DIST_DIR)
                zf.write(p, arcname=f"PoE2LabOverlay/{rel.as_posix()}")
        zf.write(ROOT / "manual.html", arcname="PoE2LabOverlay/使用说明.html")
        zf.write(ROOT / "启动前必看.txt", arcname="PoE2LabOverlay/启动前必看.txt")
        for notice in ("zhtw_LICENSE", "zhtw_THIRD-PARTY-NOTICES.txt"):
            np = ROOT / "assets" / notice
            if np.exists():
                zf.write(np, arcname=f"PoE2LabOverlay/licenses/{notice}")

    shutil.copy2(OUT_SETUP, WEB_DOWNLOADS_SETUP)
    shutil.copy2(OUT_ZIP, WEB_DOWNLOADS_ZIP)

    hf_path, hf_sha, hf_size = build_hotfix_package()
    write_manifest(hf_path, hf_sha, hf_size)

    print(
        f"Published Setup: {WEB_DOWNLOADS_SETUP} ({WEB_DOWNLOADS_SETUP.stat().st_size / (1024*1024):.2f} MB) "
        f"SHA256={sha256_file(WEB_DOWNLOADS_SETUP)[:16].upper()}"
    )
    print(
        f"Published Portable ZIP: {WEB_DOWNLOADS_ZIP} ({WEB_DOWNLOADS_ZIP.stat().st_size / (1024*1024):.2f} MB) "
        f"SHA256={sha256_file(WEB_DOWNLOADS_ZIP)[:16].upper()}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
