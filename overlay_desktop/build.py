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
    "tablet_patch_builder.py",
    "custom_price_engine.py",
    "affix_valuation.py",
    "patch_custom_catalog.py",
    "icon_patcher.py",
    "trade_client.py",
    "market_search.py",
    "filter_engine.py",
    "tablet_engine.py",
    "waystone_grid.py",
    "hollow_grid.py",
    "price_engine.py",
    "vision_ocr.py",
    "stash_ledger.py",
    "cloud_sync.py",
    "log_watcher.py",
    "auth_client.py",
    "ssl_helper.py",
    "updater.py",
    "win_bridge.py",
    "item_zh_en_map.json",
    "trade2_stats_tw.json",
    "affinity_data.json",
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
    "ui/market_overlay.html",
    "ui/market_overlay.css",
    "ui/market_overlay.js",
    "ui/affinity_hover.js",
    "ui/drop_lookup.js",
    "ui/filter_pro.js",
    "ui/filter_pro.css",
    "ui/custom_prices_ui.js",
    "ui/community_desktop.js",
    "ui/feature_modules_ui.js",
    "ui/icon_preview_sheet.png",
    "ui/expedition_runes_preview.png",
]
HOTFIX_ASSET_FILES = [
    "assets/poe2lab_bundle_tool.exe",
    "assets/poe2lab_hotkey.dll",
    "assets/icons/expedition_runes_banana.png",
    "assets/trade2_stats_map.json",
]

RELEASE_CHANGELOG = [
    "v2.10.6.2 紧急修复 v2.10.6.1 热更新中 `patch_manager.py` 漏导入 `get_data_dir` 导致启动闪退的回归，并完整保留 SSL 证书链加固（过滤 Windows 过期旧证书 + 内置官方 ISRG Root X1）与国服近 12 小时卖均价同步。",
    "v2.10.6.1 热更新彻底根治部分 Windows 电脑桌面端登录/同步报「SSL: CERTIFICATE_VERIFY_FAILED: certificate has expired」顽疾：① 服务端已切换至纯净 RSA 证书链（彻底绕开部分 Windows 证书库残留的 2025-09 过期旧版 ISRG Root X2 中间证书冲突）；② 桌面端新增全链路加固 SSL 校验引擎（`ssl_helper.py`），自动过滤 Windows `ROOT`/`CA` 证书库中已过期的陈旧根/中间证书并内置官方未过期 `ISRG Root X1`（有效期至 2035 年），老旧精简版/LTSC/未开 Windows Update 系统亦可稳定直连；③ 遇本机系统时间错乱或杀软/代理 HTTPS 拦截时输出清晰中文排障引导；④ 同步接入服务端最新「近 12 小时卖均价」国服精准实盘物价！",
    "v2.10.6.0 客户端物价与碑牌补丁系统全面架构级大升级（8 大核心进化 · 热更新一键内置新版 Rust 底层引擎）：① 体检索引彻底告别整表解压，升级为纯 64 位哈希直查（100% 免疫第三方魔改索引如 V8.4/V9.x/A大 坏块导致体检或写入直接报错）；② 目标目录精准 Win32 进程守卫 + 写入前索引 SHA-256 防竞态锁 + Windows 8.3 短路径/超长路径安全清理（彻底消除僵尸进程与跨目录双端误拦截，写入期间游戏更新立即安全中止保护原文件）；③ 动态 5 档真彩色物价系统：基于全市场对数分位数与实时汇率自动推导 5 档色阶（低价 E / 常规 C `<cold>` / 高价 C `<prophecy>` / 常规 D `<rare>` / 顶价 T0 D 上红下金渐变 `<fire>{<gradient:rare>}`），新增「🎨 5 档动态真彩色调色盘」弹窗支持逐档自定义 HEX 颜色与暗/浅双底实时预览，并新增暗金紧凑 `[价|名]` 链接模式与隐藏混沌石冗余 `=1C` 开关；④ 精准外科手术式价格标签剥离器：100% 完整保留第三方补丁的装饰符号（`◆`/`★`）、方括号标注（`[L1]`/`[丰富宝箱]`）及尾部换行，杜绝二次打补丁破坏其他补丁格式；⑤ 8 大先驱碑牌真·独立 `.it` 模板 + 私有 `.csd` 隔离：通过 `BaseItemTypes` `+40` 指针隔离 8 种碑牌并接入后端全新 227 条分牌种实时词缀行情，同一词缀在裂隙/仪式/迷雾/先祖/深渊/霸主/辐照/神庙 8 张碑牌上各自显真价，绝不修改公共词缀表且强制断言英文 `BaseType` 名称零改动（100% 兼容 NeverSink / FilterBlade 过滤）；⑥ 后端国服行情新增多窗口 OCR 异常离群值与 10x/100x 漏小数点自动修复 + CN 1.0.0.137 征服者印记更名双向对齐（血兽树脂/丝线/油脂 ↔ 赤红之铜/革/银），国际服新增同赛区 `poe2scout` 缺口补全；⑦ 20 岛航海海洋传闻融合社区 S/A/B/C 收益评级并自动识别表内简/繁/英文字体系（完美兼容第三方简中补丁）；⑧ 全新「🧹 逻辑卸载物价层」：若打完补丁后又安装了其他第三方补丁，还原时可一键仅卸载流放实验室物价层并完整保留后装补丁！",
    "v2.10.5.4 全面排查并彻底修复客户端物价/功能补丁无法写入的 7 大核心根因：① 根治航海炸坟 33 枚符文（264 个标清/4K `.dds` 与 `.dds.header`）在精简/国服无 4K 高清包客户端上因缺少个别 `uiimages`/`HighQ` 分包导致整次解包直接中止的 Bug：将全部航海符文与非核心附加纹理正式纳入 `optional_paths` 优雅降级集合并放宽解包/BC7 超时至 240s，核心物价与词缀表仍严格 SHA-256 强校验；② 根治国服 `EndgameMaps.datc64` 海洋传闻列因译文差异触发 `ValueError` 直接打断补丁写入的致命问题：改用基于 `WorldAreas` 已知 20 岛稀疏行结构的语言无关精准定位，并为全量 `.datc64` / `.csd` / 图标逐表增加独立异常隔离与详细日志记录；③ 修复热更新层含 `expedition_runes_banana.png` 时屏蔽底座 `_MEIPASS/assets/icons` 导致引路石/碑牌/宝石 Banana 精绘图标丢失的回归（改按单文件逐层定位）；④ 加固国服 WeGame 目录指纹识别（补充 `Bundles2/HighQ`、`Tenio`、`ACE-BASE` 与 `2002320` 平台路径），避免国服客户端被误判为国际服而遭防错服保护拦截，同时保持国际服中文路径 100% 精准识别；⑤ 兼容 v2.10.3 底座「仅安装纯净汉化」自动关闭新增航海开关；⑥ 新增 Windows 拒绝访问（`os error 5` → 管理员运行引导）、文件占用（`os error 32`）与磁盘空间不足友好中文报错；⑦ 修复顶栏「一键更新游戏补丁」在表单尚未加载完前抢跑覆写配置的竞态，并在跨服拦截/未选目录时自动展开对应一键切换横幅与目录抽屉。",
    "v2.10.5.3 彻底根治碑牌/装备部分词缀无法勾选（无复选框）的四大深层根因：① 全面清洗 PoE2 1.0 行内图标隐藏字符（如先祖秘藏日志词缀中的 📘 图标私用区/零宽/对象替换码位）、`[Key|Display]` 超链接标记与孤立尖括号/方括号，骨架匹配升级为纯语义白名单（彻底免疫任意不可见图标字符或游戏原表多余 `]` 标点导致的词缀失配）；② 同步拉取并内置官方最新 1.0.x 三语全量词缀词典（国际服 EN 9,538 条 + 腾讯国服 CN 8,877 条含 1,341 条新译 + 繁中 TW 7,131 条），并正式将 `assets/trade2_stats_map.json` 纳入轻量热更新包且修复 `hotfix/assets/` 加载优先级，旧底座用户热更即享全量 1.0 词缀；③ 补全 20+ 条实机碑牌词缀复数/反极性/满概率(100%)匹配（含先祖秘藏日志、被坚冰包裹的首领、瓦尔遗物、埋藏的保险箱、维金哨兵、惊悸迷雾/裂隙减慢、额外裂隙/深渊/驱灵重骰等），并提升「日志 / 冰封首领 / 瓦尔遗物」碑牌价值权重使其稳压经验值自动预选；④ 过滤碑牌底部说明句「可以使用于个人的地图装置来增加地图的词缀。」不再误入词缀列表。",
    "v2.10.5.2 悬浮查价 (Ctrl+D) 四大核心体验大修：① 高价值词条 100% 精准识别并稳居自动勾选首位：统一繁简/补丁/英文三语技能等级与攻击点伤骨架（根治「全部近战技能的等级 +2」「所有近战技能的等级 +2」「+2 至全部元素技能的等级」「全部技能宝石等级」及手套/戒指攻击点伤漏识别），新增规范 Stat ID 级 S 阶白名单与手套/靴子/项链/头盔/武器/法器/戒指/腰带/胸甲全部位高价加权，稀有装备与含顶级 S 级词条（如近战技能 +2、30%+ 移速）的魔法做装胚子均自动锁定高价核心词，绝不再漏选；② 彻底根治查价浮窗随底部物品下沉挡价：重构 Win32 坐标定位与多屏/高 DPI（125%/150%/175%）自适应高度封顶，水平贴物品防遮挡、垂直稳锚屏幕上中黄金视线带绝不沉底裁切，同步将实时价格与挂单列表提至本地词缀拆解之上并默认精简折叠拆解栏，打开即一眼看全最低/中位价与在售挂单无需滚轮；③ 做装底材自动勾选精确物品等级：所有普通白底材（全物等）与魔法做装底材自动勾选精确「物等≥ N」（彻底取消旧版 -2 导致 iLvl 82 被放宽查成 ≥80 的失真，手动取消勾选即刻生效）；④ Ctrl+D 快捷芯片栏全新上线「稀有度」一键直选筛选（不限 / 普通 / 魔法 / 稀有 / 非传奇 / 传奇），白底材自动锁「普通」、稀有装备默认锁「非传奇」，连查暗金时也可一键切「普通/非传奇」秒看同底材白胚价！",
    "v2.10.5.1 国服全量 577 项真实每小时实盘行情接入（每 30 分钟自动同步 · 全链路直通）：① 服务端正式接入 21 类 577 项 PoE2 腾讯国服实时校验行情（覆盖全部通货、熔炉/血契印记、预兆、精华、亵渎骨头、灵魂核心、符文、液化情感、催化剂、门票碎片、血脉辅助、雕像与先祖圣典/溶剂，后台每 30 分钟自动静默刷新，同步输出国服真实 1D≈?E / 1C≈?E 实时汇率）；② 桌面端与网页版国服模式全面贯通：Ctrl+D 快速查价、客户端实时物价名牌补丁、桌面/网页专业掉落过滤分档、仓库/背包/刷图收益估值与快捷行情面板自动启用国服 577 项实盘价与真实汇率；③ 完整保留玩家「自定义国服物价」最高优先级（自定义单品/品类/汇率 > 国服 577 项实盘 > 未覆盖暗金/碑牌的国际服实时参考），所有界面清晰区分「国服实盘 / 国服自定 / 国际服参考」口径。",
    "v2.10.5.0 重磅上线「航海炸坟 33 枚符文 Banana 精致图标直显补丁」+「自由功能模块中心（5 大模块化工具想开啥开啥）」：① 客户端补丁工坊顶部全新推出显眼「⚓ 航海炸坟专精」卡片，新增全部 33 枚先祖秘藏符文图标重绘（10 枚稀有大符文：合怪/强化/词缀/升稀/聚魂/共血/召友/结界/风柱/尖塔 + 23 枚普通符文：掉宝/经验/重生/护盾/护甲/能盾/适应/腐血/破防/剧毒等，同时覆盖石碑底部符文条与符文之语配方书的标清 + 4K 共 132 张 BC7 纹理，支持 Banana 精绘徽记与原版卢恩双风格切换，并与 20 岛传闻直显挖坟合二为一，国际服与国服通用）；② 全新侧栏「自由功能模块」开关中心，5 大合规扩展功能全部独立开关（关闭即零后台干扰、自动云同步）：1) Ctrl+D 词缀价值拆解 & 0.1 秒本地透明估价（单条词缀 ▲加价/▼拉低 归因 + 空词做装提示，扫仓零限流且兼容聊天装备链接）；2) Alt+G 祭祀祭坛 & 先祖秘藏整屏一键扫价（联动国服自定义物价并红标高亮「必买/必延后」）；3) 灵魂之井（渎灵三选一）选词参谋（截屏识图 + 离线三选一快评器，双维度评出「💰 最值钱」与「⚔ 最配当前 BD」）；4) 剧情开荒自动跟图透明 HUD（只读 Client.txt 进图日志自动切换 Act 1–5 跑图口诀与永久奖励打卡，进异界自动切回刷图收益 HUD）；5) 合规密语交易管家 & 交易流水账本（严守一点击一动作：邀请/交易/稍等/感谢/+记账，买卖净盈亏与刷图收益合算，Alt+S 盯盘同步新增过期挂单自动折叠与防误触冷却）！",
    "v2.10.4.0 重磅上线「自定义国服物价工坊」+「社区分享广场（物价 / 补丁 / 过滤 / BD / 正则 / 公式）」：① 客户端补丁工坊新增「自定义物价」子页，彻底解决国服物价偏差痛点：支持 4 层叠加定价（单品固定价 > 品类倍率 > 自定义 1D=?E / 1D=?C 基准汇率与全局倍率 > 国际服实时参考），不设物品限制，全量 1,194+ 物品、T1–T16 引路石底价以及任意手动新增的未收录物品均可自由设定 D/C/E 价格或填 0 隐藏价签；② 提供 5 种零门槛录入方式：置顶「高频必改 Top 25」回车连填、全库毫秒级搜索与 23 品类筛选、Excel/多行文本批量粘贴导入、Ctrl+D 悬浮查价与热门市价行内「✏️ 改国服价」原地微调、以及社区一键抄作业，改完一处全链路同步生效（客户端物价补丁、重绘图标底价、桌面/网页掉落过滤分档、Ctrl+D 查价、刷图 HUD/背包/仓库估值与云端漫游）；③ 桌面端侧栏与网页版 poe2lab.cc 同步上线全新「社区分享广场」，支持一键公开分享与直装导入 6 大类方案（国服物价表 / 补丁配置 / 掉落过滤 / BD 构筑 / 引路石正则 / 伤害公式），内置温暖社区共建小贴士、点赞/导入统计、纠错举报（≥3 条自动预警）与管理员后台审核下线机制！",
    "v2.10.3.5 五大玩家呼声重磅落地（正则多方案保存 + 老人护眼掉落框大小自定义 + 网页市集 Alt+C 冲突根治 + 引路石 4 维核心查价 + 查价品质显式可改）：①「引路石避坑与高收益正则」全面支持自动持久化（重启不丢失）+ 自定义编辑 + 多方案命名保存（最多 16 套，一键加载/复制/删除）；② 桌面端与网页版掉落过滤工坊同步新增「🔍 自定义掉落物框框大小（护眼 / 防点不到小垃圾）」，内置「标准原尺寸 / 舒适加大 / 老人护眼超大框 (42–45)」3 套一键预设与全局增减、小垃圾最小保底、大货保底 3 条滑块 + 实时三档地面框体预览（严格限定 18–45 合法值，绝不放大已隐藏垃圾）；③ 彻底根治打开网页市集 / 游戏内市集时按 Alt+C 同步弹出 Ctrl+D 查价窗的冲突：加固剪贴板监听守卫（非 12×5 扫包状态、按住 Alt、打开中文市集或触发 Alt+C 后 1.5s 内绝不误弹查价）、收缩 Alt+C 作用域并同步重编原生 Rust 钩子引擎过滤主流浏览器与市集标题；④ 引路石 (Waystone) 查价全面重构：精准解析并接入官盘 4 大核心价值属性（物品稀有度 / 怪物群规模 / 怪物稀有度 / 引路石掉落几率 + 复活次数/怪物效能），默认 3 档梯度（同收益精查 / 核心双维 / 同阶底价）不再被随机显式词条卡死 0 挂单，且卖家挂单列表与悬停卡直显「稀+X%·群+X%·怪+X%·掉+X%」；⑤ Ctrl+D 悬浮查价标题栏醒目常驻显示装备品质（如「品质 0% → 查≥20%」），所有支持品质的装备/宝石均常驻可编辑「品质≥」芯片（支持输入、滚轮与一键 20% 快切），卖家挂单列表高亮标注「品+20%」！",
    "v2.10.3.4 热更新暂时隐藏依赖旧版 POESESSID 角色/仓库接口的「引路石词缀数直显」与「官盘背包 API 同步」入口（因 GGG 已停止旧版 Cookie 接口返回 PoE2 角色数据，待官方 OAuth 2.1 API 申请通过后再重新开放）；原有「12×5 背包/仓库悬停 Ctrl+C 扫包」「AI 截框估价」「8词/9词仓库高亮正则」均正常保留。",
    "v2.10.3.3 热更新紧急修复「后台自动静默刷新补丁市价」关闭后无法重新开启的双向死锁 Bug：① 关闭自动刷价后重新点击总开关可立刻恢复上次周期（默认每 6 小时），不再瞬间弹回关闭；② 在关闭状态下直接于下拉框选择「每 6 / 12 / 24 小时」或「每次关闭游戏后自动刷新」会自动同步打开开关并持久保存，不再跳回「仅手动刷新」。",
    "v2.10.3.2 彻底根治「浏览器能开网页市集，但工具查价报 <urlopen error timed out>」（4 层网络抗超时与加速器零配置兼容）：① 强制 IPv4 优先建连引擎：根治国内游戏加速器只接管 IPv4 路由时 Python urllib 死磕 Cloudflare IPv6 黑洞卡满 32 秒超时的通病；② 原生接入 Windows PAC 自动代理脚本解析（WinHttpGetProxyForUrl）+ 残留失效本地代理（如关闭后的 127.0.0.1:7890）自动 180ms 探测并旁路直连；③ 国际服直连超时自动无缝切换 poe2lab.cc 云端应急加速中转（80ms 秒出价 + 10 分钟粘性记忆免重复等待，100% 匿名公开查价绝不上传 POESESSID，彻底解决 UU/雷神/奇游等加速器未覆盖 PoE2LabOverlay.exe 的痛点）；④ 主控台「设置」新增「🌐 查价网络与加速器兼容」面板（支持智能自动/始终云端中转/仅本机直连/手动 HTTP 代理/忽略系统代理 5 种模式 + 一键 5 项并发网络诊断），并在 Ctrl+D 悬浮查价与 Alt+S 中文市集超时报错处新增「☁ 切云端中转重试」一键按钮！",
    "v2.10.3.1 热更新上线「💱 物价补丁通货单位与多币阶梯自定义」：① 在「客户端补丁工坊 → 物价单位 · 图标与风格」全新加入多币阶梯自定义工坊：自由开关神圣石(D) / 混沌石(C) / 崇高石(E) 任意组合（内置 D→C→E 三币阶梯 / D→E / D→C / C→E / 纯D / 纯C / 纯E 7套一键方案），以通货自身面值精准设置切换阈值（如 ≥1D 标 D、低于 1D 且 ≥3C 标 C、再小标 E）；② 设置页顶部实时展示当前通货比例（1D≈?E · 1D≈?C · 1C≈?E，国服自动标注国际服实时参考）与每档等价换算，并支持中英文单位快切（D/C/E ↔ 神/混/崇 ↔ 自定义简字）、神圣石自身名牌口径选择、阈值冲突智能预警，以及 6 件实机物品名牌实时联动预览；③ 全链路贯通文本物价名牌、碑牌词缀区间价与引路石/碑牌左下角重绘图标底价（中文字体零方框 + 同色阶渲染），配置自动本机+云端双备份，点击「仅刷市价」2 秒生效！",
    "v2.10.3 四大重磅功能全面升级（碑牌查价精准大修 + 国际服引路石图标直显词缀数 + 网页天赋树悬浮公式计算器 + 1.0 双工艺做装蓝图）：① 碑牌（先驱石板）快速查价彻底修准：全量归一化 1.0 中英文碑牌词缀模板（100% 命中官盘 stat_id，彻底隔离地图稀有度与装备稀有度）、精准剥离魔法蓝碑牌 8 大底材（绝不再跨类混搜）、独立剩余使用次数阶梯筛选（uses≥4 自动过滤 1~2 次残血垃圾牌且绝不抢占核心词位，Ctrl+D 浮窗新增可滚轮调节「次数 ≥ X」芯片）、新增碑牌专属价值权重与小数值精确容差（如 7% 物品数量不再被压成 5.9%），并升级 12×5 背包估价接入 1.0 实时底价与新词缀；② 国际服专属「🗺️ 引路石图标直显词缀数量」（零内存读取/100% 官方接口 + 透明点击穿透浮层）：直读国际服 12×5 背包、12×12 普通仓与 24×24 四倍大仓，0.3 秒在每个引路石图标中央叠加超大号彩色词缀数（9词紫金流光 / 8词鎏金 / 6-7词青色 / 高危致命词红标 `!`），支持一键灯塔式筛选「8词+ / 9词+ / 屏蔽致命高危词」（国服自动隔离提示并附带 8词/9词仓库一键高亮正则）；③ 网页版天赋构筑台重磅上线「🧮 悬浮伤害乘区公式计算器」（支持拖拽/一键把天赋总览词条塞进加算池/总增池/暴击池/自定义怒火与效率乘区，点天赋毫秒级看 Δ 涨幅 + AI 推断技能公式 + 云端公式库反哺 AI）；④ 同步修复 AI 错题本 #1：做装蓝图全面升级 PoE2 1.0 法杖/长杖/法器前缀技能等级与法伤总增规则，新增「阿斯特丽德的创造」双工艺与 1.0 熔炉印记毕业路线，贴入 6 词成品自动切成品反推！",
    "v2.10.2.6 重磅新增 PoE2 1.0 全物品「🎯 掉落百科（11 大巅峰 Boss 限定池 + 通货/印记/预兆最低掉落怪物等级）」：① 全面同步 poe2wiki.net 官方 Cargo 数据库（覆盖全 1,221 件暗金装备/通货/熔炉印记/预兆/符文/灵魂核心/碑牌/圣物与 1,956 件基底最低掉落等级），涵盖赛薇拉（苍白王谕 14% 等）、神圣仲裁者、红皇后阿兹里、时间之主扎罗克、试炼大师、渡鸦诡诈者、畸变体、博达赫、泽什特、库勒马克等 13 大 Boss/机制限定池与实测掉率；② Alt+S 游戏内中文市集与主控台新增「🎯 掉落百科」三标签速查弹窗：支持按 Boss 查限定掉落与当前参考市价、拖动怪物等级滑块（Lv 1–82，一键切换 Lv35 神圣/魔镜、Lv65 完美工匠、Lv75 完美印记/血瓶、Lv79 完美崇高/破裂宝珠、Lv80+ 20级宝石）查看各图阶解锁产出、全 1,221 物品中英文出处反查，并支持点击「⚖ 市集搜此物品」直接开搜；③ Alt+S 搜索结果卡片与 Ctrl+D 悬浮查价标题栏自动亮显掉落来源徽章（橙标「🎯 赛薇拉 14%」限定掉落 / 青标「📍 怪物 Lv79+」最低掉落门槛），点击徽章即可查看同池掉落与完整出处；④ 网页版 poe2lab.cc 顶栏、暗金图鉴、常规工艺库与 AI 知识库同步升级上线！",
    "v2.10.2.5 新增 PoE2 1.0「苍白王谕（玉珀 / Pale Sovereign's Demand）」全 97 条亲和词缀悬停详情卡片 & 亲和词典反查系统：① 全 97 条亲和词缀（低阶 19 / 中阶 59 / 高阶 19）完整官服简中翻译 + 「苍白王谕 / 玉珀 / 亲和珠宝」别名直搜，修复原市集与查价中亲和词缀显示半英文（获得 Lesser Elusion Affinity）的问题；② Alt+S 游戏内中文市集全面支持鼠标悬停即看：无论鼠标移到搜索结果卡片、词缀联想下拉还是已添加词缀筛选条上的任意亲和词缀，毫秒级弹出暗黑鎏金亲和详情卡（中英文名 + 对应装备计件标签 + 1~7 档完整中文加成 + 同装备只计 1 次说明），并支持在词缀搜索框直接输入具体效果反查（如搜「偏转」「抗性上限」直出对应亲和）；③ Alt+S 与主控台顶栏新增「💎 亲和词典」速查弹窗：按中英文名/装备标签/效果多关键词筛选全部 97 条亲和，并支持一键「去市集搜此亲和」自动锁定苍白王谕开搜；④ Ctrl+D 悬浮查价同步支持：查苍白王谕时主词缀列表悬停弹完整亲和卡，悬停卖家挂单对比卡时直接内联展示每条亲和的标签与全档位速览；⑤ 网页端同步集成：官方网页市集油猴脚本（国服 poe.game.qq.com/trade2 与国际服 pathofexile2.com/trade 通用）内置同款 97 条亲和悬停卡片！",
    "v2.10.2.4 查价词缀排序与悬停装备卡彻底修复 + 国服管理员引导 + 国服国际服物价参考明示：① 根治查价列表悬停对比浮卡打印原始词缀字典 ({'description': ...}) 的 Bug：全面解析 PoE2 1.0 结构化词缀、剥离 [Fire|Fire] 括号并汉化，升级为原生 PoE2 装备对比卡（按稀有度着色标题 + DPS/防御/攻速/暴击/空前后缀面板 + 严格按「附魔/符文 → 基底 → 破裂 → 前缀 T1→T9 → 后缀 T1→T9」分组排序，带彩色前T1/后T4角标与 Roll 区间）；② 主查价窗词缀列表同步按「破裂 → 前缀(T级升序) → 后缀(T级升序)」分组排序，并修复武器点伤等词缀缺失 T 阶时跳过补全的问题；③ 新增「腾讯国服必看指引」常驻横幅与切服引导弹窗：切换国服即醒目提示一键以管理员重启（可勾选下次自动提权）、关闭游戏/WeGame「官方 AI 助手」防抢 Ctrl+D（或一键改用 Alt+D）；④ 国服物价全面核查统一：屏蔽残缺 3 条旧国服缓存对 1,194 件全量市价的干扰，国服通货/印记/石板/补丁/过滤/仓库估值统一使用国际服 30 分钟实时行情，并在全界面醒目标注「国际服实时物价参考」（单件装备查价与 Alt+S 市集仍直连国服官盘）！",
    "v2.10.2.3 悬浮查价 (Ctrl+D) Exiled Exchange 2 级全面重构与提速：① 查价速度大幅提速：单次拉取前 10 条实盘（请求与频控消耗减半）、首屏优先查核心档（0~1件才自动放宽补查，其余档位点击即查）、已含阶位时不阻塞等待云端接口，且升级至 540×710 宽屏零拥挤布局；② 全新 EE2 快捷筛选芯片栏：一键切换同底材/同部位、物等≥、秒伤/物理DPS/护盾/闪避/护甲/精魂≥、插槽/品质≥、未腐化/已腐化、仅秒传一口价/全部在线、标价币种(E/C/D)，支持滚轮调数值与勾选后 420ms 自动防抖重查；③ 新增官方 1.0 伪词缀汇总（总元素抗性/总抗性/总属性/总生命/空前缀/空后缀）+ 整行点击勾选 + 上下限双框 + 80%/90%/原值/清空值一键缩放；④ 挂单列表全面升级：新增 5 档去噪价格分布直方图、精确上架时间（分/时/天，红绿区分新鲜与陈旧压价单）、对方物等/孔数/品质/DPS/腐化摘要，以及悬停任意挂单秒看完整 PoE2 词缀对比浮卡！",
    "v2.10.2.2 热更新补全 1.0 新赛季「熔炉/血契印记（Forgemarks）」+ 先驱碑牌 + 全 7 类 450+ 传奇暗金实时物价，并彻底统一国服通货参考国际服实时行情：① 服务端与桌面端同步新增 poe.ninja 1.0 全新 Forgemarks 分类（不朽之皮 Undying Hide、君王之铁 Sovereign Iron、永恒之金 Eternal Gold、纯黄之金 Auric Gold、科马基/塞维拉/艾德拉/里斯瓦血瓶等全 17 项 + 18 条工艺用途标注）、8 大先驱碑牌实时底价（覆盖游戏内文本与 8 张碑牌图标）及 450+ 去噪传奇暗金实时价（过滤 Runemastered 稀缺变体防虚高，且严防污染掉落过滤 BaseType）；② 国服无官方通货接口时全链路（Ctrl+D 查价、客户端物价补丁、掉落过滤分档、刷图 HUD、快捷市价与汇率换算）自动参考国际服 30 分钟实时行情与最新 D:E/D:C 汇率（老配置默认 180E 自动升级为自动同步，国服查通货/印记秒出参考价不再报错，装备/暗金仍直连国服官盘）！",
    "v2.10.2.1 热更新修复国际服安装在中文路径（如 D:\\流放之路2\\、E:\\游戏\\流放之路降临）被误判为国服导致无法打汉化/功能补丁的问题：① 统一改用磁盘真实客户端指纹优先识别（国际服 Content.ggpk / PathOfExileSteam.exe / PathOfExile.exe / 无腾讯组件的 Bundles2 vs 国服 AntiCheatExpert / WeGameLauncher / TCLS / rail_api64.dll / wegame.ini），彻底告别按路径含中文名「流放之路/降临」误判；② 同步修复 Client.txt 刷图日志归属识别、掉落过滤工坊客户端类型判定、补丁顶栏目录标签展示，并自动修复旧版本误存入错服槽位的配置目录！",
    "v2.10.2 国服/国际服快捷键底层彻底重构（零 GIL 原生最高优先级钩子 · 仅游戏内生效 · 永不间歇失效）：① 全新自研零 GIL 原生 Rust Win32 底层键盘钩子引擎（poe2lab_hotkey.dll，单次按键耗时 <3µs），彻底告别 RegisterHotKey 1409 冲突与 Windows LowLevelHooksTimeout 静默踢钩；切入游戏及启动后延迟/空闲定时自动重锚至 Windows 钩子链首位（LIFO 链头），稳压腾讯官方 AI 助手、WeGame 浮窗与第三方工具；② 全新「仅在游戏内生效」三态焦点隔离（默认开启）：切出游戏至浏览器/QQ/微信/桌面时所有快捷键 100% 透明放行，绝不再误抢 Ctrl+D/F5/F2/Alt+S/F9；按住 Alt 查看词缀阶位时按 Ctrl+D 也能无缝查价；③ 优先通过内核级 POEWindowClass 识别国服/国际服游戏窗口（100% 免疫腾讯 ACE 屏蔽 OpenProcess 导致的漏判，同时彻底杜绝误认同名文件夹或聊天窗口）；④ 修复 Ctrl+D 释放 Ctrl 竞态、新增纯硬件扫描码兜底、修复改键泄露重复剪贴板监听线程 Bug、游戏启动自动刷新 UIPI 权限诊断，并新增「🔝 强制置顶优先级」与「启动自动以管理员身份运行（国服 WeGame 推荐）」开关！",
    "v2.10.1.1 热更新修复国际服/国服市集偶发 HTTP 502/503/504 网关抖动：① Trade2 官方查价与 Alt+S 中文市集自动对 502/503/504 及 Cloudflare 520-525 瞬断执行最多 2 次指数退避重试，大部分波动无感恢复；② 重试仍失败时改为准确中文提示（区分 GGG 网关/代理波动与 404 赛区错误，不再误报物品名/赛区问题）；③ Alt+S 检索报错时自动隐藏上一次残留的最低/中位价统计栏，并在错误框新增「🔄 立即重试」一键按钮。",
    "v2.10.1 双服（国际服 / 腾讯国服）彻底隔离与国服实盘口径修复：① 双服独立游戏目录与刷图日志槽位：自动按 WeGame/Steam/Epic/独立端识别归属服区，切服自动切换对应游戏目录与 Client.txt，并新增防错服打补丁守卫与本机匹配目录一键切换；② 刷图收益账本与双轨仓库估值按服区分库隔离（国际服 100% 无损继承原账本，国服独立落盘绝不互串）；③ 盯盘价格提醒（支持按服区过滤）、12×5 背包估价与离线 Alt+G/Alt+V OCR 全面接入国服 cn_live 实盘价与国服汇率重算；④ 原子化切服全链路联动，一键切服实时刷新主控台、透明刷图 HUD、补丁/过滤面板及已打开的 Alt+S 中文市集浮窗！",
    "v2.10.0 三大玩家许愿重磅落地：① 客户端补丁新增「航海传闻直显 & 挖坟计数高亮」：未知水域全 20 张海洋传闻直接显示真实副本类型（11 宏大先祖秘藏挖坟 / 4 先祖 BOSS / 5 传奇商人城塞），换日志秒数挖坟配奥杜尔之传说；同步补齐 5 个航海传说预兆简称、4 条奥杜尔残片强化词缀高亮，并修复国服物价补丁实盘覆盖与汇率重算；② 掉落过滤工坊重构真·复选框底材多选器 & 全链路音频适配：局部刷新彻底解决搜索失焦/断输入法、消灭含撇号底材/通货报错、支持部位联动/全选/批量粘贴与桌面端专属做装底材高亮；音频全面改用扁平根目录纯 ASCII 命名 + 内置/语音双保险永不静音 + 44.1kHz WinRT 中文 TTS 静音熔断 + 桌面真语音试听；③ 查价精准识别 15 项全链路大修：统一剥离 =1.0D/◆/自定义补丁标签、接入 4,381 件 1.0 官盘权威词典（消除 105 件暗金/血脉辅助失配与跨类串台）、修复未鉴定暗金/20 级未切割宝石/已雕刻宝石/引路石/碑牌传参、移除子串误判、拆解 3,948 条 option 词缀、分层修复防具/武器局部词缀、全币种换算与卖家去重防压价去噪！",
    "v2.9.0 三大重磅全能升级：① 物价补丁 100% 精准显价全覆盖：接入只读英文原表按行号对齐（国服/国际服显价命中数由 335 跃升至 631 项！）、补齐 poe.ninja 缺失的炸坟(Expedition)/维金(Verisium)/雕像(Idols) 3 大 1.0 品类共 14 类 668 件、修复 1.0 Words.datc64 暗金列、新增等号紧凑后缀(=1.0D)、<1E 低门槛与第三方严格过滤零冲突开关，彻底杜绝误改英文根表；② 掉落过滤全修复 + 100% 纯中文桌面端 Pro 过滤工坊落地：修复更新后过滤器失效与云同步丢字段 Bug，新增「显价补丁防冲突（长名优先子串匹配）」与一键转换本地旧过滤，网页与桌面端 100% 清除残留英文并新增 4 大新手一键场景卡 + 6 套中文快捷规则模板；③ 游戏内中文市集浮窗 Alt+S 超级进化：补齐官方全部 6 大词缀运算符（与/非/如果/数量/加权求和/加权求和 v2，含游客本地加权兜底与加权总分排序）及全部 91 项 1.0 官盘筛选器，新增粘贴装备秒填筛选、价格分布去噪/防压价条、6 标签页同时比价、卖家黑名单、实时盯盘扫货与任意挂单内联 AI 评值！",
    "v2.8.0 重磅上线「游戏内中文市集搜索浮窗 (Alt+S)」+ 国际服汉化原生繁中槽位升级（100% 零注入零封号风险）：① 按 Alt+S（或顶栏/Ctrl+D 浮窗「⚖ 中文市集」）在游戏内直接呼出可缩放半透明中文市集，内置 4,381 件 PoE2 1.0 物品（99.9% 简中+猎首/独创/智行手等俗称）与 9,456 条官方词缀（99.2% 简中+移速/精魂/总抗等快捷简称），支持全部官盘筛选、多词缀组(AND/COUNT/NOT)、返回卡片实时简体转译+官方前T1/后T1阶位与Roll区间、简体/中英瞬切、收藏夹/历史/免重查翻页，以及一键秒传卖家藏身处/复制密语；② 国际服完整汉化默认改用原生繁中入口（可选回退日语槽位），游戏内置 `/` 市集、商城与聊天不再串日语，恢复清爽英文！",
    "v2.7.9 修复国际服官服独立端（Content.ggpk）安装第三方汉化补丁（如 EniBundle/Localization）后叠加本工具报错 not found in Content.ggpk 的兼容问题：支持独立端磁盘散包回退（<游戏目录>/Bundles2/ 散文件读取）、GGPK 多路径与非空终止名称兼容，并在第三方旧分包确实已损坏缺失时给出清晰中文修复引导。",
    "v2.7.8 紧急根治国际服完整简中汉化选角色进图/进藏身处 0xC0000005 闪退：全面加固 .datc64 列嗅探器彻底杜绝误改 30 个空/混合数组指针列（237 张游戏表逐列对照官方 schema 0 误报），并补齐游戏原生 4 字节双空字符串终止符（0x00000000）。",
    "v2.7.7 彻底修复国际服官服独立端（Content.ggpk）打完汉化/功能补丁后启动游戏即触发 142MB 更新把补丁还原的底层难题：完整保留四重官方 GGPK 头哈希并将补丁分包隔离至 Bundles2/Content/，当前版本免还原秒进，官方发新补丁时仍可正常自动更新。",
    "v2.7.6 彻底根治 Edge WebView2 跨版本永久缓存旧版前端界面的底层顽疾（修复更新后仍卡死/不弹「兼容更新/彻底覆盖」弹窗与内联按钮缺失问题）：内置无缓存版版本隔离前端服务 + 启动自动清理旧版缓存 + 防死锁弹窗保护。",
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
    for asset_rel in HOTFIX_ASSET_FILES:
        src = ROOT / asset_rel
        if src.is_file():
            files_sha[asset_rel] = sha256_file(src)
            entries.append((src, asset_rel))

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
        "--hidden-import", "waystone_grid",
        "--hidden-import", "market_search",
        "--hidden-import", "filter_engine",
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
