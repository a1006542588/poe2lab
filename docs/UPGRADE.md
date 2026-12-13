# 从根目录脚本迁移到模块入口

在项目根目录运行下列新命令。运行时使用的 `.env`、`data/` 和 `output/` 位置不变。

| 旧入口 | 新入口 |
| --- | --- |
| `start.bat`、`start.command` | [desktop/start.bat](../desktop/start.bat)、[desktop/start.command](../desktop/start.command) |
| `start_web.bat` | [server/start.bat](../server/start.bat) |
| `python web_ui.py` | `python -m desktop` |
| `python shortcut.py` | `python -m desktop.shortcut` |
| `python agent_demo.py --test-tools` | `python -m engine.agent --test-tools` |
| `python data_health.py` | `python -m tools.data_health` |
| `python update_data.py --dry-run` | `python -m tools.refresh --dry-run` |
| `requirements.txt` | `server/requirements.txt`（运行）或 `tests/requirements.txt`（含测试） |
| `docker-compose.yml` | [deploy/docker/compose.yaml](../deploy/docker/compose.yaml) |

**桌面版**：旧更新器如提示找不到 `web_ui.py`，用 Git 拉取新版或在新目录解压源码，保留自有 `.env`、`output/runtime_settings.json`、`output/uniques/unique_tags.json` 和 `output/custom_logic.md`。旧图标如果指向已移除的根目录脚本，运行 `python -m desktop.shortcut` 重新生成。

**已部署的站点**：`python -m server.main` 不变。启用过定时更新的服务器需要同步安装新版 [poe2-data-update.service](../deploy/poe2-data-update.service)，执行 `systemctl daemon-reload`，再按[运维说明](../deploy/README.md)检查运行状态。
