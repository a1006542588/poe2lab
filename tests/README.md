# 回归测试

在仓库根目录使用独立的 Python 3.12 虚拟环境。测试依赖包含服务端依赖；无需连接生产数据库或提供真实模型密钥。

```bash
python -m pip install -r tests/requirements.txt
python -m pytest tests -q
```

只检查一组功能时，把 `tests` 替换成下列路径：

| 路径 | 覆盖范围 |
| --- | --- |
| `tests/desktop` | 单机 HTTP、压缩、启动图标、桌面升级 |
| `tests/server` | 多人 API、登录、计费、构筑分享、做装和检索 |
| `tests/engine` | 工具调度、运行配置、上下文与对话 |
| `tests/tools` | 图鉴完整性、天赋数据解析、隔离更新与回滚 |

共享样例在 `fixtures.py`。单机 HTTP 测试使用本机随机端口；多人 API 测试使用临时 SQLite 库。请在开发副本中运行，避免加载生产 `.env`。
