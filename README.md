<p align="center">
  <a href="https://poe2lab.cc/"><img src="assets/readme/cover.jpg" alt="PoE2 Lab · 流放实验室" width="100%"></a>
</p>

<p align="center">
  <img src="assets/logo/poe2lab-emblem-transparent.png" width="54" alt="PoE2 Lab 炼金徽章"><br>
  <strong>《流放之路 2》中文构筑工作台</strong><br>
  查词缀、配技能、看 1.0 天梯实装（26 套 poe.ninja 头部 BD 一键载入天赋盘）、规划做装路线。
</p>

<p align="center">
  <a href="https://poe2lab.cc/"><img src="assets/readme/open.png" width="140" alt="打开在线工作台"></a>&nbsp;
  <a href="https://poe2lab.cc/?plaza=Tactician10"><img src="assets/readme/guide.png" width="140" alt="查看战术家构筑"></a>
</p>

<p align="center">
  <a href="#本地启动">本地启动</a> · <a href="#交流与反馈">QQ 交流群：1132340079</a> · <a href="docs/TUTORIAL.md">图文教程</a> · <a href="deploy/README.md">部署指南</a> · <a href="docs/CHANGELOG.md">更新记录</a>
</p>

## 交流与反馈

> **流放实验室 · 官方玩家交流 QQ 群：`1132340079`**
>
> 桌面悬浮助手（`Ctrl+D` 悬浮查价 / `Alt+S` 游戏内中文市集 / 客户端物价与汉化补丁 / 护眼掉落过滤 / 1.0 掉落百科）及网页工作台的更新通知、问题反馈、功能许愿与构筑讨论，均在群内同步交流。欢迎加群一起共建！

## 战术家 · 换匣追雷

[查看四阶段构筑](https://poe2lab.cc/?plaza=Tactician10) · 从 1 级冰弹开荒到 90 级速刷与攻坚。下图是第四阶段的目标装备与天赋路线。

<a href="https://poe2lab.cc/?plaza=Tactician10">
  <picture>
    <source media="(max-width: 640px)" srcset="assets/readme/tactician-mobile.jpg">
    <img src="assets/readme/tactician.jpg" width="100%" alt="战术家 90 级规划：典雅战弩的物理伤害与攻速词缀，70 点主树和 8 点升华">
  </picture>
</a>

- **想照着练？** 在构筑广场切换等级，查看各阶段的技能连法、升华顺序和换装建议。
- **想自己做装备？** 在装备卡上查看词缀，点「一键分析怎么做」，把目标装备送到做装台。
- **已有自己的角色？** 在天赋构筑台导入 PoB2 码。本站导出的指南 JSON 则可以在构筑广场用「打开本地指南」预览。

## 试试构筑推演

在[在线工作台](https://poe2lab.cc/)登录后，把下面任意一句发到聊天框。以 **本地推演** 开头时，服务端只查站内图鉴和 1.0 流派参考，不调用大模型，不扣 AI 费用。

| 想看什么 | 直接发这句话 |
| --- | --- |
| 两种升华的打法和取舍 | `本地推演：90 级暗影 BD，两种升华各一套` |
| 目前能用的技能和后续解锁等级 | `本地推演：25 级潜伏者，攻坚，1 个辅助槽` |
| 精魂不足时先关掉什么 | `本地推演：战术家，40 精魂，速刷` |

点回答中的宝石名查看图鉴。想检查自己的连线，打开「连线校验 / 概率速算」，填入主技能和辅助列表。遇到可修正的组合，工具会保留错误原因，另列经过复核的建议。

> 推演按玩法和宝石效果筛选。加点百分比只比较同一基准下的单点变化，不能代替穿戴装备后的整套伤害或生存面板。

## 本地启动

只查图鉴、规划天赋，选**单机版**即可，无需 API Key。需要账户、钱包、构筑广场和管理后台，选**多人版**。

建议使用 Python 3.12。[下载源码 ZIP](https://github.com/a1006542588/poe2lab/archive/refs/heads/main.zip) 并解压，或用 Git 获取源码：

```bash
git clone https://github.com/a1006542588/poe2lab.git
cd poe2lab
```

### 单机版

Windows 双击 [desktop/start.bat](desktop/start.bat)，macOS 双击 [desktop/start.command](desktop/start.command)。也可以在仓库根目录运行：

```bash
python -m desktop
```

macOS 和 Linux 可将 `python` 换成 `python3`。浏览器会自动打开 [本地工作台](http://127.0.0.1:8765/)，端口被占用时以终端显示的地址为准。按 `Ctrl+C` 停止。

需要 AI 分析时，在设置中填写模型信息，或参考[单机配置示例](desktop/.env.example) 在根目录创建 `.env`。

<details>
<summary><strong>查看单机版截图</strong> · 天赋规划与多专家分析</summary>

| 天赋路线与加成 | 多专家分析与图鉴联动 |
| :---: | :---: |
| ![天赋规划器](assets/screenshots/demo-passive-planner.jpg) | ![多专家构筑分析](assets/screenshots/demo-multi-expert-unique.jpg) |

</details>

<details>
<summary><strong>多人版安装</strong> · Windows / macOS / Linux</summary>

两种模式默认都使用 `8765` 端口，请先关闭单机版。参照[服务端配置示例](server/.env.example) 在根目录创建 `.env`，已有配置时只补齐缺少的项。首次建库需设置至少 12 位的独立强密码 `ADMIN_PASSWORD`。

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

启动后访问 [工作台](http://127.0.0.1:8765/) 或 [管理后台](http://127.0.0.1:8765/admin)。Windows 下次可直接双击 [server/start.bat](server/start.bat)。公网部署请参考 [Nginx、systemd 与 Docker 配置](deploy/README.md)。

</details>

## 数据与备份

> [!IMPORTANT]
> 在线版的私人对话、偏好和构筑档案按账号保存在当前浏览器。**换设备或清理浏览器数据前，请先在设置中导出备份。**

服务器保存账户、验证和消费记录，以及你主动确认发布的内容。使用 AI 时，模型会收到本次请求所需的上下文。

本地运行时，`.env` 存放配置，`data/` 存放数据库与索引，`drafts/` 存放私人构筑草稿。这三项均不进入 Git。

## 开发与维护

| 模块 | 常用入口 |
| :--- | :--- |
| [在线工作台](web/) | [构筑广场](web/static/app/plaza.js) · [构筑预览](web/static/bd_viewer.js) · [做装台](web/static/forge.js) · [实用工坊](web/static/app/workshop.js) |
| [服务端](server/) | [API 路由](server/routers/) · [计费](server/billing.py) · [AI 预算](server/ai_budget.py) |
| [共用引擎](engine/) | [图鉴与工具](engine/agent.py) · [多专家分析](engine/multi_agent.py) |
| [桌面应用](desktop/) | [启动入口](desktop/__main__.py) · [快捷方式](desktop/shortcut.py) · [版本更新](desktop/updater.py) |
| [离线图鉴](output/) | [采集脚本](tools/scrapers/) · [数据校验与刷新](tools/README.md) |
| [品牌视觉](assets/logo/) | [炼金徽章](assets/logo/poe2lab-emblem-transparent.png) · [星盘主视觉](assets/logo/poe2lab-crest.png) · [极简矢量标](assets/logo/poe2lab-minimal.svg) |
| [项目文档](docs/) | [回归测试](tests/README.md) · [部署与回滚](deploy/README.md) · [旧版迁移](docs/UPGRADE.md) |

```bash
python -m tools.data_health --quiet  # 校验本地图鉴和图片引用
python -m tools.refresh --dry-run    # 联网比较天赋树版本，不写入数据
```

---

代码采用 [MIT 许可](LICENSE)。游戏文本、数值与美术资源归 Grinding Gear Games 所有。离线图鉴整理自 [PoE2DB 中文站](https://poe2db.tw/cn/)，仅供学习与构筑研究。
