"""Build, self-test, and package PoE2 Lab Overlay v3.2.9 (Pure Rust Tauri v2).

Outputs:
- downloads/PoE2Lab_Overlay_Setup.exe  (Inno Setup 6 seamless upgrade installer)
- downloads/PoE2Lab_Overlay_Win64.zip  (Portable zero-install ZIP)
- downloads/desktop_manifest.json      (core_version=3.2.9, hotfix_version=3.2.9)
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

APP_VERSION = "3.2.9"
TAURI_DIR = Path(__file__).resolve().parent
REPO_ROOT = TAURI_DIR.parent
SRC_TAURI = TAURI_DIR / "src-tauri"
STAGE_DIR = TAURI_DIR / "release_stage" / "PoE2LabOverlay"
OUT_DIR = TAURI_DIR / "release_out"
OUT_SETUP = OUT_DIR / "PoE2Lab_Overlay_Setup.exe"
OUT_ZIP = OUT_DIR / "PoE2Lab_Overlay_Win64.zip"

WEB_DOWNLOADS_DIR = REPO_ROOT / "downloads"
WEB_DOWNLOADS_SETUP = WEB_DOWNLOADS_DIR / "PoE2Lab_Overlay_Setup.exe"
WEB_DOWNLOADS_ZIP = WEB_DOWNLOADS_DIR / "PoE2Lab_Overlay_Win64.zip"
WEB_MANIFEST_JSON = WEB_DOWNLOADS_DIR / "desktop_manifest.json"

V3_CHANGELOG_TOP = (
    "v3.2.9 全功能 25+2 项独立开关 + 词缀染色「T级染色 / 分类染色」自由切换：1) 全补丁功能 1 对 1 独立开关：一键安装中心新增 25 项全功能独立开关矩阵（与可视化补丁工坊双向实时同步），补齐自定义词缀规则总开关与单条规则启停、游戏字号缩放独立开关，并将 5 大预警（含预言悬赏）与 9 大终局玩法彻底拆分为逐项独立开关；2) 装备词缀染色二选一模式：新增「🏆 T 级染色」（按数值分 T1耀金/T2秘紫/T3冰青，低档保持原色不干扰视线）与「🎨 分类染色」（按物理/火/冰/电/混沌/生命/魔力/速度/暴击/技能/防御/属性语义着色，不拆 T 级、不加徽章），一键安装中心与桌面/网页补丁工坊均支持秒切并实时预览，双模式均保留破溃原生金色。"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def find_iscc() -> Path | None:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    for p in (
        Path(local_app) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ):
        if p.is_file():
            return p
    w = shutil.which("ISCC.exe")
    return Path(w) if w else None


def run_step(cmd: list[str], cwd: Path, label: str) -> None:
    print(f"\n=== [{label}] ===")
    print("CMD:", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(cwd))
    if proc.returncode != 0:
        raise RuntimeError(f"Step [{label}] failed with exit code {proc.returncode}")


def main() -> int:
    iscc = find_iscc()
    if not iscc:
        raise RuntimeError("Inno Setup 6 (ISCC.exe) not found!")

    # 1) Build Vite + TypeScript frontend into desktop_tauri/dist/
    npm = shutil.which("npm.cmd") or shutil.which("npm") or "npm"
    run_step([npm, "run", "build", "--", "--configLoader", "runner"], TAURI_DIR, "1/6 Build Frontend (tsc + vite)")

    # 2) Run full Rust workspace unit tests (poe2lab-desktop + poe2lab_engines)
    run_step(["cargo", "test", "--locked", "--workspace"], TAURI_DIR, "2/6 Rust Workspace Unit Tests")
    tests = sorted(str(p.relative_to(TAURI_DIR)) for p in (TAURI_DIR / "tests").glob("*.test.mjs"))
    if not tests:
        raise RuntimeError("Missing frontend regression tests")
    run_step(["node", "--test", *tests], TAURI_DIR, "Frontend regression tests")

    # 3) Build optimized Pure-Rust Tauri v2 release binary (MUST enable custom-protocol to embed dist/!)
    # Keep local usernames and checkout paths out of published Rust diagnostics.
    rustflags = os.environ.get("CARGO_ENCODED_RUSTFLAGS", "")
    if not rustflags and "RUSTFLAGS" not in os.environ:
        os.environ["CARGO_ENCODED_RUSTFLAGS"] = f"--remap-path-prefix={Path.home()}=/build"
    run_step(
        [
            "cargo",
            "build",
            "--locked",
            "--release",
            "-p",
            "poe2lab-desktop",
            "--features",
            "custom-protocol",
            "--bin",
            "PoE2LabOverlay",
        ],
        TAURI_DIR,
        "3/6 Compile Pure-Rust Release Binary (PoE2LabOverlay.exe + custom-protocol)",
    )
    release_exe = TAURI_DIR / "target" / "release" / "PoE2LabOverlay.exe"
    if not release_exe.is_file():
        raise RuntimeError(f"Missing release binary: {release_exe}")
    print(f"Compiled Rust binary: {release_exe} ({release_exe.stat().st_size / (1024*1024):.2f} MB)")
    local_only = "--local-only" in sys.argv[1:]
    return package_release(iscc, release_exe, local_only=local_only)


def package_release(iscc: Path, release_exe: Path, local_only: bool = False) -> int:
    # 4) Stage distribution directory cleanly
    if STAGE_DIR.exists():
        if STAGE_DIR.resolve() != TAURI_DIR.resolve() / "release_stage" / "PoE2LabOverlay":
            raise RuntimeError("Unexpected staging directory")
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    staged_exe = STAGE_DIR / "PoE2LabOverlay.exe"
    shutil.copy2(release_exe, staged_exe)
    shutil.copytree(SRC_TAURI / "resources", STAGE_DIR / "resources")

    # Copy open-source license notices
    lic_dir = STAGE_DIR / "licenses"
    lic_dir.mkdir(parents=True, exist_ok=True)
    for src_lic in (
        SRC_TAURI / "resources" / "fonts" / "OFL.txt",
        REPO_ROOT / "overlay_desktop" / "assets" / "zhtw_LICENSE",
        REPO_ROOT / "overlay_desktop" / "assets" / "zhtw_THIRD-PARTY-NOTICES.txt",
    ):
        if src_lic.is_file():
            shutil.copy2(src_lic, lic_dir / src_lic.name)

    # 5) Run compiled Release EXE headless --self-test!
    report_path = OUT_DIR / "self_test_report.json"
    if report_path.exists():
        report_path.unlink()
    run_step(
        [str(staged_exe), "--self-test", "--self-test-out", str(report_path)],
        STAGE_DIR,
        "4/6 Compiled Release EXE --self-test",
    )
    if not report_path.is_file():
        raise RuntimeError("Self-test did not produce report JSON!")
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    if not rep.get("ok") or rep.get("version") != APP_VERSION:
        raise RuntimeError("Compiled EXE self-test failed or release version does not match!")

    # 6) Compile Inno Setup 6 Windows Installer (ensure UTF-8 BOM for Chinese wizard strings)
    iss_path = TAURI_DIR / "installer.iss"
    raw_iss = iss_path.read_bytes()
    if not raw_iss.startswith(b"\xef\xbb\xbf"):
        iss_path.write_bytes(b"\xef\xbb\xbf" + raw_iss)
    run_step(
        [str(iscc), f"/DMyAppVersion={APP_VERSION}", str(iss_path)],
        TAURI_DIR,
        "5/6 Compile Windows Installer (Inno Setup 6)",
    )
    if not OUT_SETUP.is_file():
        raise RuntimeError(f"Missing installer: {OUT_SETUP}")

    # Build Portable ZIP
    print("\n=== [6/6 Build Portable ZIP & Update Manifest] ===")
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(STAGE_DIR.rglob("*")):
            if p.is_file():
                rel = p.relative_to(STAGE_DIR)
                zf.write(p, arcname=f"PoE2LabOverlay/{rel.as_posix()}")

    if local_only:
        setup_size = OUT_SETUP.stat().st_size
        setup_sha = sha256_file(OUT_SETUP)
        zip_size = OUT_ZIP.stat().st_size
        zip_sha = sha256_file(OUT_ZIP)
        print(
            f"[LOCAL ONLY] Setup: {OUT_SETUP} ({setup_size / (1024*1024):.2f} MB) SHA256={setup_sha[:16].upper()}"
        )
        print(
            f"[LOCAL ONLY] Portable ZIP: {OUT_ZIP} ({zip_size / (1024*1024):.2f} MB) SHA256={zip_sha[:16].upper()}"
        )
        print(f"[LOCAL ONLY] Portable Dir: {STAGE_DIR}")
        return 0

    WEB_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_SETUP, WEB_DOWNLOADS_SETUP)
    shutil.copy2(OUT_ZIP, WEB_DOWNLOADS_ZIP)

    # Preserve existing changelog history in desktop_manifest.json and prepend v3.2.3
    old_changelog: list[str] = []
    if WEB_MANIFEST_JSON.is_file():
        try:
            old_m = json.loads(WEB_MANIFEST_JSON.read_text(encoding="utf-8"))
            old_changelog = [
                str(x)
                for x in (old_m.get("changelog") or [])
                if not str(x).startswith(f"v{APP_VERSION}")
            ]
        except Exception:
            pass

    setup_size = WEB_DOWNLOADS_SETUP.stat().st_size
    setup_sha = sha256_file(WEB_DOWNLOADS_SETUP)
    zip_size = WEB_DOWNLOADS_ZIP.stat().st_size
    zip_sha = sha256_file(WEB_DOWNLOADS_ZIP)

    manifest = {
        "core_version": APP_VERSION,
        "hotfix_version": APP_VERSION,
        "min_core_for_hotfix": APP_VERSION,
        "runtime": "rust-tauri-v2",
        "hotfix_url": "",
        "hotfix_size_bytes": 0,
        "hotfix_size_kb": 0.0,
        "hotfix_sha256": "",
        "setup_url": "/downloads/PoE2Lab_Overlay_Setup.exe",
        "setup_size_bytes": setup_size,
        "setup_size_mb": f"{setup_size / (1024 * 1024):.1f} MB",
        "setup_sha256": setup_sha,
        "core_exe_url": "/downloads/PoE2Lab_Overlay_Setup.exe",
        "core_exe_size_bytes": setup_size,
        "core_exe_size_mb": f"{setup_size / (1024 * 1024):.1f} MB",
        "core_exe_sha256": setup_sha,
        "core_zip_url": "/downloads/PoE2Lab_Overlay_Win64.zip",
        "core_zip_size_bytes": zip_size,
        "core_zip_size_mb": f"{zip_size / (1024 * 1024):.1f} MB",
        "core_zip_sha256": zip_sha,
        "mirror_base_url": "",
        "changelog": [V3_CHANGELOG_TOP, *old_changelog],
        "updated_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    WEB_MANIFEST_JSON.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"[DONE] Setup: {WEB_DOWNLOADS_SETUP} ({setup_size / (1024*1024):.2f} MB) SHA256={setup_sha[:16].upper()}"
    )
    print(
        f"[DONE] Portable ZIP: {WEB_DOWNLOADS_ZIP} ({zip_size / (1024*1024):.2f} MB) SHA256={zip_sha[:16].upper()}"
    )
    print(f"[DONE] Manifest: {WEB_MANIFEST_JSON} (core={APP_VERSION}, hotfix={APP_VERSION})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
