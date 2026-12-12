# PoE2 Lab 公网多人版：部署与回滚

公网入口为 `python -m server.main`，使用 `web/` 前端。根目录的 `web_ui.py` 与 `web_ui.html` 是桌面单机版。本说明对应单机 Nginx + systemd + SQLite WAL，仓库根目录的 `nginx.conf` 则是 Docker 模板，不要直接覆盖已有 TLS 站点。

## 部署约定

1. 在 `/opt/poe2-foundry` 创建虚拟环境，安装 `requirements.txt`。新环境从 `.env.example` 创建 `.env`，设置 `HOST=127.0.0.1`、`PORT=8765`、`COOKIE_SECURE=true` 和独立随机 `JWT_SECRET`。第一次建库必须填写至少 12 位的独立强密码 `ADMIN_PASSWORD`。已有管理员时，不会通过修改 `.env` 重置其密码。
2. 创建独立的系统用户和组 `poe2lab`，禁止交互登录。应用代码、静态文件和 `.venv` 由 root 管理，不允许组和其他用户写入。`.env` 应为 `root:poe2lab`、权限 `0640`。`data/` 及其内容由 `poe2lab` 管理，目录 `0700`，文件 `0600`。部署时保留现有数据、知识库文档和缓存，不要用仓库样例覆盖。
3. 预先创建 `output/rag_docs/` 和 `output/wiki/poe_ninja_economy.json`，确保应用账号能写入文档目录及缓存文件。将 [hardening.conf](poe2-foundry.service.d/hardening.conf) 安装至 `/etc/systemd/system/poe2-foundry.service.d/`。主单元应设置工作目录为项目根目录，使用虚拟环境的 Python 执行 `-m server.main`。执行 `systemctl daemon-reload` 后在低流量时切换。
4. Nginx 终止 TLS 并代理至本机 8765，所有代理位置均设置 `proxy_set_header X-Forwarded-For $remote_addr;`。SSE 关闭缓冲，单独设置长超时。执行 `nginx -t` 再 reload。若前面还有 CDN，应先限定可信来源并恢复访客地址。验证码和会话并发锁在进程内，常态保持单 worker。
5. 上线前用 SQLite 的 `Connection.backup()` 获取一致快照，检查 `PRAGMA quick_check`，保存旧代码、单元和站点配置。备份含私人数据，不可公开。测试在隔离目录中执行 `python -m pytest -q tests`，使用独立 `data/`，不要复制真实 `.env`。冷启动会加载星图和向量索引，等 `/api/health` 的 `ok` 为真再切换流量。

## 本轮验证（2026-12-12）

- 与 `69d21ff` 对照，修改前 59 个 Python、前端和静态文件内容一致。线上使用 Python 3.14.4，本轮在隔离副本中跑通 216 项测试、18 个子测试。模型计费采用模拟上游。并行冷启动时出现过一次检索耗时超标，单独复测通过。
- 登录凭据版本列 `users.auth_version` 启动时自动添加，旧令牌默认为版本 0。修改密码、账号启停、角色变更会更新版本。已验证旧版测试库连续升级两次和旧会话兼容。
- 通过线上 Nginx 本机回环 HTTPS 请求，每组 3 次，带 `Accept-Encoding: gzip`。星图完整响应中位数 529 → 64 ms，压缩正文 345,179 → 376,567 字节。公网携带 ETag 复验得到 304，正文 0 字节。数据仅描述这组样本，不代表公网延迟或高并发表现。
- 切换后数据库 `quick_check` 正常、外键错误 0、用户余额与流水合计不符的账户 0。公网健康检查、星图及“狼头”检索正常。

## 回滚

本轮服务器备份位于 `/var/backups/poe2lab-20261212-133441/`。`previous.tar.gz` 只含切换前被替换的文件，`changes.txt` 是文件清单，`predeploy.db` 是切换前 SQLite 快照，`poe2-foundry` 是旧站点配置，`nginx.final` 是正式切回 8765 的配置。`nginx.warm` 仅供临时切换，不能用作常态配置。

优先回退受影响模块，保留账本和数据库新增列。先核对当前版本、备份当前状态，在隔离目录验证旧代码和现库兼容，再于无进行中请求时替换并重启，复核账号权限、账本和健康检查。整包回退会使旧版鉴权不再检查令牌版本，必须同时安排会话失效，且旧版存在多管理员启动问题。不要直接用旧数据库覆盖线上数据，恢复前先核对备份之后的充值和扣费。备份目前在同一台机器，需要另存加密的异地副本。
