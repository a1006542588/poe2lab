# 离线图鉴维护

以下命令在仓库根目录执行。单项采集会直接写入 `output/`；生产环境请使用[隔离构建与发布流程](../deploy/README.md#图鉴自动更新)。只检查版本可用 `python -m tools.refresh --dry-run`。

当《流放之路 2》发布新赛季或数值补丁时，可按需重新运行对应的零依赖爬虫脚本刷新本地离线库：

```bash
python3 -m tools.scrapers.mods fetch
python3 -m tools.scrapers.mods build  # 装备词缀
python3 -m tools.scrapers.bases  # 装备底材
python3 -m tools.scrapers.vaal_enchants  # 瓦尔宝珠腐化附魔
python3 -m tools.scrapers.crafting  # 常规工艺与做装预兆
python3 -m tools.scrapers.uniques fetch
python3 -m tools.scrapers.uniques build       # 刷新暗金列表与图片
python3 -m tools.scrapers.details       # 刷新暗金游戏内完整详情卡
python3 -m tools.scrapers.gems fetch
python3 -m tools.scrapers.gems build          # 刷新全量技能/辅助宝石与图标
python3 -m tools.scrapers.gem_details fetch
python3 -m tools.scrapers.gem_details build  # 1-40 级数值表与推荐辅助
python3 -m tools.scrapers.keywords      # 刷新官方机制词典
python3 -m tools.scrapers.tree          # 刷新天赋树节点、坐标、边图、分组轨道与图标图集
python3 -m tools.scrapers.ascendancies  # 升华职业与节点依赖
python3 -m tools.scrapers.emotions      # 刷新液化情感与涂油配方
```

### 天赋树（新赛季 / 1.0 上线）

天赋树数据版本**不写死**：脚本会先打开 poe2db 的天赋树页面，从它的画布脚本里读出当前 `poe2version`，再按这个版本抓数据与图集。所以 1.0 上线后通常只要重跑：

```bash
python3 -m tools.scrapers.tree            # 自动探测版本 → 重抓 data_cn.json + 图标/边框图集 → 重建图与索引
python3 -m tools.scrapers.tree --force    # 本地有旧缓存但想强制重下（比如官方热修）
python3 -m tools.scrapers.tree --version 1.0 --force   # 探测失败/想指定版本时
```

重跑后会自动刷新 `poe2_passive_graph.json`、`poe2_passives.jsonl`、`poe2_passive_atlas.json` 与 `assets/`；重启桌面版或公网服务 即可生效（图只构建一次并缓存在内存里）。

**哪些是数据驱动、哪些可能要动一行代码**：

- 点数（123/8）、职业与升华列表、升华起点、节点坐标/轨道/图标、涂油配方——全部来自数据，不用改代码。
- 节点样式按「节点类型 + isNotable/isKeystone/isJewelSocket/isBlighted」映射，在 `desktop/index.html` 的 `treeKind()` 里；如果 1.0 新增了全新节点类型（比如新的特殊机制节点），它会先按小天赋样式显示，补一行映射即可。
- 图集文件名（`skills.webp` / `frame.webp`）如果官方改名，改脚本顶部的 `ASSETS` 常量。

### 抓完自检

刷新数据后跑一遍结构自检，避免把半截数据带进仓库：

```bash
python3 -m tools.data_health            # 人类可读报告；有 error 时退出码 1
python3 -m tools.data_health --quiet    # 只输出结论（适合塞进脚本/CI）
python3 -m tools.data_health --json     # 机器可读
python3 -m tools.data_health --no-assets  # 跳过图片落地检查（只想查 JSON 时更快）
```

它校验的是**结构与引用完整性**：词缀字段是否齐全、天赋图邻居是否可解析、主树是否连通、机制别名索引是否自洽、涂油是否标准 3 瓶、引用的图标是否真的落在磁盘上。规模异常、少量孤点这类「数据源本身就不完美」的情况只报 warn，不会把自检判死。

退出码：`0` 无 error ｜ `1` 有 error ｜ `2` 数据文件读不出来。
