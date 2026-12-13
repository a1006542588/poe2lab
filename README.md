# PoE2 Lab · 流放实验室

《流放之路 2》的中文构筑工作台。查技能和词缀、规划天赋、预览 PoB2 角色，或从一件目标装备开始研究做装路线。

**[打开在线工作台](https://poe2lab.cc/)** · [单机版图文教程](docs/TUTORIAL.md) · [部署与回滚](deploy/README.md) · [图鉴维护](tools/README.md) · [更新记录](docs/CHANGELOG.md)

| 你想做什么 | 从这里开始 |
| --- | --- |
| 找一套 BD，从开荒看到后期 | 在线版 → **构筑广场** → 打开分阶段详卡，切换等级查看装备、技能、天赋和打法 |
| 研究一件装备怎么做 | 打开构筑的装备页，悬停看词缀，点 **一键分析怎么做** 送到做装台 |
| 导入自己的构筑 | 在天赋构筑台导入 PoB2 码；已有本站指南 JSON，可在构筑广场选 **打开本地指南** |
| 在自己电脑查图鉴、规划天赋 | 按下方步骤启动单机版。查本地图鉴不需要 API Key |

## 本地启动

建议用 Python 3.12。下载 [源码 ZIP](https://github.com/a1006542588/poe2lab/archive/refs/heads/main.zip) 并解压，或运行：

```bash
git clone https://github.com/a1006542588/poe2lab.git
cd poe2lab
```

以下命令都在**仓库根目录**执行。Windows 通常使用 `python`，macOS 和 Linux 可改为 `python3`。

### 单机版 · 自己使用

Windows 双击 [desktop/start.bat](desktop/start.bat)，macOS 双击 [desktop/start.command](desktop/start.command)。也可以直接执行：

```bash
python -m desktop
```

浏览器会自动打开 [本地工作台](http://127.0.0.1:8765/)。端口被占用时以终端打印的地址为准。按 `Ctrl+C` 停止。要用 AI，可在设置里填写模型信息，或参考 [单机配置示例](desktop/.env.example) 在根目录创建 `.env`。

<details>
<summary>查看单机版界面：天赋规划与多专家分析</summary>

| 天赋路线与加成 | 多专家分析与图鉴联动 |
| --- | --- |
| ![天赋规划器](assets/screenshots/demo-passive-planner.jpg) | ![多专家构筑分析](assets/screenshots/demo-multi-expert-unique.jpg) |

</details>

### 多人版 · 本地开发或自建站点

需要账户、钱包、构筑广场和管理后台时，启动多人版。两种模式默认都用 `8765` 端口，切换前先关闭正在运行的服务。

1. 按 [服务端配置示例](server/.env.example) 在根目录创建 `.env`。首次建库需设置至少 12 位的独立强密码 `ADMIN_PASSWORD`。已有 `.env` 时只补齐需要的配置。
2. 按系统创建虚拟环境、安装依赖并启动：

**Windows · PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
.\.venv\Scripts\python.exe -m server.main
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
.venv/bin/python -m server.main
```

打开 [工作台](http://127.0.0.1:8765/) 或 [管理后台](http://127.0.0.1:8765/admin)。Windows 下次可直接双击 [server/start.bat](server/start.bat)。公网部署请参考 [Nginx、systemd 与 Docker 配置](deploy/README.md)。

## 数据保存在哪里

在线版的私人对话、偏好和构筑档案按账号保存在当前浏览器。**换设备或清理浏览器数据前，请先在设置中导出备份。** 服务端保存账户、验证和消费记录，以及用户主动确认发布的内容。使用 AI 时，模型会收到本次请求所需的上下文。

本地运行时，`.env` 存放配置，`data/` 存放数据库与索引，`drafts/` 用于私人构筑草稿。这三项都不进入 Git。

## 开发与维护

| 任务 | 代码位置 |
| --- | --- |
| 修改在线页面、构筑广场和做装台 | [web/](web/) · [广场](web/static/app/plaza.js) · [构筑预览](web/static/bd_viewer.js) · [做装台](web/static/forge.js) |
| 修改 API、账户和计费 | [server/routers/](server/routers/) · [计费](server/billing.py) · [AI 预算](server/ai_budget.py) |
| 修改共用图鉴查询或多专家分析 | [engine/](engine/) |
| 修改桌面启动、快捷方式和版本更新 | [desktop/](desktop/) |
| 维护采集脚本和离线数据 | [tools/](tools/) · [output/](output/) |
| 运行回归测试或部署 | [测试说明](tests/README.md) · [运维说明](deploy/README.md) |

```bash
python -m tools.data_health --quiet  # 校验本地图鉴和图片引用
python -m tools.refresh --dry-run    # 联网比较天赋树版本，不写入数据
```

从旧版本升级？[查看启动命令与文件位置变更](docs/UPGRADE.md)。

代码采用 [MIT 许可](LICENSE)。游戏文本、数值与美术资源归 Grinding Gear Games 所有。离线图鉴整理自 [PoE2DB 中文站](https://poe2db.tw/cn/)，仅供学习与构筑研究。
