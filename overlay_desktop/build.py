"""一键编译流放实验室桌面悬浮助手 Windows 便携 EXE 并打包直链分发 ZIP。"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PYINSTALLER = ROOT / ".venv" / "Scripts" / "pyinstaller.exe"
DIST_EXE = ROOT / "dist" / "PoE2LabOverlay.exe"
OUT_ZIP = ROOT / "dist" / "PoE2Lab_Overlay_Win64.zip"
WEB_DOWNLOADS_ZIP = Path(r"C:\Users\公司\.gemini\antigravity\scratch\poe2-foundry-web\downloads\PoE2Lab_Overlay_Win64.zip")


def main() -> int:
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
        "--collect-all", "webview",
        "--collect-submodules", "pystray",
        "--hidden-import", "pystray._win32",
        "--hidden-import", "PIL._tkinter_finder",
        str(ROOT / "overlay_app.py"),
    ]
    print("Running PyInstaller...")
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

    WEB_DOWNLOADS_ZIP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_ZIP, WEB_DOWNLOADS_ZIP)

    h = hashlib.sha256(WEB_DOWNLOADS_ZIP.read_bytes()).hexdigest()
    print(f"Packaged ZIP: {WEB_DOWNLOADS_ZIP} ({WEB_DOWNLOADS_ZIP.stat().st_size / (1024*1024):.2f} MB) SHA256={h[:16].upper()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
