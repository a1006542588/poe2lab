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
    "patch_custom_catalog.py",
    "icon_patcher.py",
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
    "ui/icon_preview_sheet.png",
]

RELEASE_CHANGELOG = [
    "【v2.7.3.1 紧急热更 · 修复检测到第三方补丁时「兼容更新 / 彻底覆盖」弹窗未显示】修复弹窗遮罩层样式类名错位导致弹窗落到可视区域外且背景锁死的问题；同步补齐 Esc 快捷取消、状态栏直达「选择更新 / 覆盖…」入口以及外部修改索引后点击「仅刷市价」同步触发冲突确认弹窗！",
    "【v2.7.3 查价全词缀可选升级 + 第三方补丁冲突查验（更新/覆盖） + 双端更新主动提醒】① 查价悬浮窗全面升级：彻底修复「— 数值不可调整」词缀、8 大先驱碑牌双行基底（辐照/裂隙/祭祀/惊悸等）、反向极性词缀（贡品消耗降低/冷却总降等）、Local 武器护甲局部词缀与国际服简中 500+ 术语词缀无法勾选问题；过滤碑牌/引路石/珠宝说明文案不再误识别成前缀，非穿戴物品（碑牌/引路石）不再误显「主手武器」强度评估，并修复浮窗「AI 问做装」按钮；② 补丁写入前自动查验第三方补丁（第三方自定义分包 / .poe2-zhtw-backups / 外部修改索引），发现冲突立即弹窗让您自由选择「🔄 兼容更新（保留其他补丁）」或「⚡ 彻底覆盖（清除替换）」；③ 客户端与补丁双端更新主动提醒：启动与后台自动检测「桌面端新版/热更」、「PoE2 游戏客户端刚更新冲掉旧补丁」与「内置补丁引擎/词库升级」，顶部醒目横幅一键直达更新；④ 补丁链路深度防损修复：修复游戏更新后首次写入导致极速刷价缓存中毒、修复写后校验异常漏回滚与纯净汉化误触发自动刷价、独立控制引路石/碑牌图标与 19-20 级宝石开关、并发原子保存配置与自动更新防死锁重启！",
    "【v2.7.2 补丁引擎深度防崩重构 · 彻底根治 3221226505 (0xC0000409) 解包报错】① 彻底重构底层 Rust 补丁引擎 poe2lab_bundle_tool.exe：改用 --paths-file 消除 10.5 KB 超长命令行截断/拦截隐患、流式扫描索引大幅削减 38%–45% 峰值内存占用（320MB 严苛内存环境下稳定通过）、默认栈空间扩容至 8 MB 并将 Oodle 解压器移至堆上复用、全链路异常捕获（异常永不裸崩）；② 全服补丁深度体检修复：官网独立端 Content.ggpk 多次极速刷价/重写入零体积膨胀（修复每次膨胀 ~218MB 问题）、原子写文件支持杀软短暂占用重试绝不误删原索引、修复「纯净汉化」误清已勾选 13 项功能开关、修复官方繁中模式字体标签显示、国服原生简中客户端自动锁定简中表、旧版 .poe2-zhtw-backups 全场景防污染迁移保护，以及收紧游戏进程检测避免误判第三方工具；③ 补丁报错升级：自动翻译 0xC0000409 等系统退出码并落盘本地 logs/patch_tool.log 便于秒定位！",
    "【v2.7.1 全新「许愿池」双端联动 · 提需求赢永不过期 AI 加油包】① 桌面端底部新增「许愿 / 反馈」快捷入口，支持直接提建议/报 Bug（自动附带当前客户端版本与区服、支持 Ctrl+V 贴图、输入标题实时查重助力 +1）；② 许愿被采纳或正式上线后，桌面端启动自动弹出暗金喜报横幅，自动获赠永不过期 AI 对话/识图双池加油包与全站共创勋章！",
    "【v2.7.0 国际服完整汉化 × 全功能补丁双包零冲突融合引擎】① 原生自研 Steam / Epic (Bundles2) 与官网独立端 (Content.ggpk) 三大国际服通用完整汉化：覆盖全 237 张 .datc64 游戏数据表 + 全 849 份 .csd 词缀/技能描述（提升客户端自带官方简中）+ 国服原版筑紫明朝体/思源黑体零方框字体 + 第 1–5 章与开场 CG 共 7 份过场中文字幕；支持「完整简体中文（国服术语对齐）」与「官方原版繁体中文（兼容 EE2）」双模式；② 革命性双独立补丁包隔离架构（zh_patch + price_patch）：与全 14 大功能补丁 100% 融合零冲突，2 秒极速「仅刷市价」与后台自动刷价绝不覆盖汉化；英文根表 100% 保持原版，完全兼容 NeverSink / FilterBlade 英文过滤器；旧版第三方汉化 (.poe2-zhtw-backups) 自动无损迁移，顶栏「无损还原」一键逐字节恢复原版含字幕；③ 同步升级国际服 Ctrl+D 查价 2,962 字繁简词库，汉化后查国际服市集依然精准直连！",
    "【v2.6.1 补丁配置全自动本地持久化 + 云端双端漫游备份】现在每一次调整补丁模块开关、图标风格、阿拉伯数字、自动刷价周期或 BD 词缀定制都会实时自动存盘本机，登录后更自动静默备份至流放实验室云端；重启软件、重装或换电脑登录自动恢复全套补丁配置，并跨重启精准保留「有未写入修改」提醒！",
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
        "--hidden-import", "patch_custom_catalog",
        "--hidden-import", "icon_patcher",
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
