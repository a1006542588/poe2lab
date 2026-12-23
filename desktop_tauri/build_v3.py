"""Build, self-test, and package PoE2 Lab Overlay v3.0.0 (Pure Rust Tauri v2).

Outputs:
- downloads/PoE2Lab_Overlay_Setup.exe  (Inno Setup 6 seamless upgrade installer)
- downloads/PoE2Lab_Overlay_Win64.zip  (Portable zero-install ZIP)
- downloads/desktop_manifest.json      (core_version=3.0.0, hotfix_version=3.0.0)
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

APP_VERSION = "3.0.0"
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
    "v3.0.0 纯 Rust (Tauri v2) 桌面端大换代重磅发布（零 Python 运行库秒开 · 11 大升级全面落地）："
    "① 全新纯 Rust + Tauri v2 原生架构与黑金极简 UI：彻底分离「🚀 一键安装中心（小白默认首页）」与「🛠️ 进阶自定义工坊（极客专区）」，新增首次 3 步新手引导向导，顶栏常驻账号/POESESSID/实时汇率胶囊，内置官方 WebView2 窗口一键登录（国服支持微信/QQ扫码、国际服支持 Steam/账号）自动获取并本地保存 POESESSID，告别 F12 找 Cookie；"
    "② 8 套流放实验室原创 1.0 直用过滤 × 6 套一键视觉配色主题（共 48 种组合）+ 8 档文字色/边框色/底色透明度 RGBA、4 档框体大小（含老人护眼超大框）、全 12 种小地图图标与光柱精细定制 + 暗黑地面实时预览；"
    "③ 第三方过滤文件（.filter / .zip）零截断完整导入（支持 2,000+ 条规则）与树形可视化编辑器，内置一键去原署名、1.0.0c 过期底材自愈、安全音效加固与护眼放大；"
    "④ 5 套全新原创女性中文语音过滤音效包（星岚·元气甜妹 / 绯月·温柔御姐 / 霜语·清冷女播 / 糯米·软萌甜声 / 北北·俏皮东北妹，每套 112 条 PoE2 1.0 核心掉落播报，母带响度增强防削波，支持一键试听与全过滤秒切）；"
    "⑤ 自定义字体与 UI 字号缩放工坊：内置合规开源字体「寒蝉半圆体」+ 本机 Windows 字体直选 + 拖入任意本地 .ttf/.otf 包内注入（免装系统字体、免 UAC），新增万能动态 cmap 繁转简与聊天图标过胖预警；"
    "⑥ 双模式游戏内实时物价浮窗：模式 A「多物品实时行情看板 (Alt+M)」+ 模式 B「常驻透明框物价条（可锁穿透/调透明度/横竖排/仅游戏前台显）」，支持国际服与国服独立自定义刷新周期，改国服自定价 0ms 瞬推；"
    "⑦ 许愿池重磅落地「炸坟最优选择 & 33 枚符文优化推荐 (Alt+F)」：按本 BD 禁忌免疫自动标红避雷，规划最优引爆顺序并叠加透明序号气泡，附带 33 枚航海符文协同评估与奥杜尔之传说决策；"
    "⑧ 全面融合终局全玩法补丁（混沌试炼 62 词、瓦尔神庙 3 表、丝克玛三件套、Act1–6 地图针 57 处永久奖励、NPC 功能括号与对话着色、高频短命令、15 处高价预言赏金红警、装备仅染数值模式、程序化 .dds+.dds.header 图标扩容）+ 独立 3 号槽位 PoE2 1.0 技能特效简化与真键名稳帧 INI + 19,940 条离线词缀百科 (Ctrl+K)；"
    "⑨ 彻底修复 Steam 国际服因 Bundles2/HighQ 被误判为国服、EPIC 国际服探测漏项、过滤引擎 56 个 1.0.0c 缺失底材与 70 官方类校验误报、稳帧 INI 3 处失效键名及 Windows 证书库过期 SSL 报错！"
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
    run_step([npm, "run", "build"], TAURI_DIR, "1/6 Build Frontend (tsc + vite)")

    # 2) Run full Rust workspace unit tests (poe2lab-desktop + poe2lab_engines)
    run_step(["cargo", "test", "--workspace"], TAURI_DIR, "2/6 Rust Workspace Unit Tests")

    # 3) Build optimized Pure-Rust Tauri v2 release binary (embeds dist/ via generate_context!)
    run_step(
        ["cargo", "build", "--release", "--bin", "PoE2LabOverlay"],
        TAURI_DIR,
        "3/6 Compile Pure-Rust Release Binary (PoE2LabOverlay.exe)",
    )
    release_exe = TAURI_DIR / "target" / "release" / "PoE2LabOverlay.exe"
    if not release_exe.is_file():
        raise RuntimeError(f"Missing release binary: {release_exe}")
    print(f"Compiled Rust binary: {release_exe} ({release_exe.stat().st_size / (1024*1024):.2f} MB)")

    # 4) Stage distribution directory cleanly
    if STAGE_DIR.exists():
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
    if not rep.get("ok"):
        raise RuntimeError("Compiled EXE self-test reported failure!")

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

    WEB_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_SETUP, WEB_DOWNLOADS_SETUP)
    shutil.copy2(OUT_ZIP, WEB_DOWNLOADS_ZIP)

    # Preserve existing changelog history in desktop_manifest.json and prepend v3.0.0
    old_changelog: list[str] = []
    if WEB_MANIFEST_JSON.is_file():
        try:
            old_m = json.loads(WEB_MANIFEST_JSON.read_text(encoding="utf-8"))
            old_changelog = [
                str(x) for x in (old_m.get("changelog") or []) if not str(x).startswith("v3.0.0")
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
