# PoE2 Lab 公网多人版：部署与回滚

公网入口为 `python -m server.main`，使用 `web/` 前端。`python -m desktop` 启动 `desktop/` 中的桌面单机版。本说明对应单机 Nginx + systemd + SQLite WAL，`docker/nginx.conf` 则是 Docker 模板，不要直接覆盖已有 TLS 站点。

## 代码发布目录

公网运行需要 `server/`、`engine/`、`web/`、`VERSION`、`server/requirements.txt`、`output/` 和 `assets/`。启用自动更新时同时部署 `tools/` 和 `deploy/publish_data.py`。从旧版升级需要同步替换 `poe2-data-update.service` 并执行 `systemctl daemon-reload`，避免定时器调用已移除的旧脚本。仅发布代码时，保留服务器 `.env`、`.venv/`、`data/` 和 `output/`，不要把 `drafts/` 打包。先让新静态资源就位，再切换 `web/index.html`，并同步更新服务端的 Python 包。检查 `/api/health`、构筑广场与定时器状态。

## Docker Compose

在仓库根目录按照 [server/.env.example](../server/.env.example) 准备 `.env`，设置 `ADMIN_PASSWORD`，容器端口使用 `8765`。首次启动前确认 `output/` 和 `assets/` 已就位。

```bash
docker compose -f deploy/docker/compose.yaml config --quiet
docker compose -f deploy/docker/compose.yaml up -d --build
```

该模板由 Nginx 对外提供 HTTP 80 端口。`data/` 持久化，`output/` 只读。对外提供 HTTPS、自动刷新图鉴或使用可写知识库时，请按下方 systemd 部署方案配置。

## 部署约定

1. 在 `/opt/poe2-foundry` 创建虚拟环境，安装 `server/requirements.txt`。新环境从 `server/.env.example` 创建 `.env`，设置 `HOST=127.0.0.1`、`PORT=8765`、`COOKIE_SECURE=true` 和独立随机 `JWT_SECRET`。第一次建库必须填写至少 12 位的独立强密码 `ADMIN_PASSWORD`。已有管理员时，不会通过修改 `.env` 重置其密码。
2. 创建独立的系统用户和组 `poe2lab`，禁止交互登录。应用代码、静态文件和 `.venv` 由 root 管理，不允许组和其他用户写入。`.env` 应为 `root:poe2lab`、权限 `0640`。`data/` 及其内容由 `poe2lab` 管理，目录 `0700`，文件 `0600`。部署时保留现有数据、知识库文档和缓存，不要用仓库样例覆盖。
3. 预先创建 `output/rag_docs/` 和 `output/wiki/poe_ninja_economy.json`，确保应用账号能写入文档目录及缓存文件。将 [hardening.conf](poe2-foundry.service.d/hardening.conf) 安装至 `/etc/systemd/system/poe2-foundry.service.d/`。主单元应设置工作目录为项目根目录，使用虚拟环境的 Python 执行 `-m server.main`。执行 `systemctl daemon-reload` 后在低流量时切换。
4. Nginx 终止 TLS 并代理至本机 8765，所有代理位置均设置 `proxy_set_header X-Forwarded-For $remote_addr;`。SSE 关闭缓冲，单独设置长超时。执行 `nginx -t` 再 reload。若前面还有 CDN，应先限定可信来源并恢复访客地址。验证码和会话并发锁在进程内，常态保持单 worker。
5. 上线前用 SQLite 的 `Connection.backup()` 获取一致快照，检查 `PRAGMA quick_check`，保存旧代码、单元和站点配置。备份含私人数据，不可公开。测试在隔离目录中执行 `python -m pytest -q tests`，使用独立 `data/`，不要复制真实 `.env`。冷启动会加载星图和向量索引，等 `/api/health` 的 `ok` 为真再切换流量。

## 本机存储和迁移

公网版登录后，私人会话、个人参数、构筑逻辑与标签按账号保存在当前浏览器的 IndexedDB，天赋和 PoB 档案保存在分账号的 localStorage。换设备或清理站点数据前，在设置中导出本机 JSON（含私人内容）。AI 会在请求期间使用必要的历史与偏好；本服务不再写入新的会话、消息或偏好行。账号、验证与支付相关数据继续保存在服务器。公开广场只接受主动确认的公开分享。

旧用户在常用浏览器确认迁移后，前端写入、读回校验，再提交该用户旧记录的摘要。服务器校验通过才删除相应旧会话、消息和偏好。旧备份不会随线上迁移更新。迁移过程中请勿在不同设备同时操作。常规 Uvicorn 访问日志已关闭。线上 Nginx 站点配置在两个 server 块使用 `access_log off;`，HTTPS 代理使用 `proxy_request_buffering off;`、`proxy_http_version 1.1;` 与 `proxy_max_temp_file_size 0;`，减少访问记录和临时文件。

## AI 成本控制

`gpt-6.2-sol` 采用 [OpenAI 标准价格](https://developers.openai.com/api/docs/models/gpt-6.2-sol)，按美元标价数字 1:1 作为人民币（2026-12-12 核对）。每百万 Token 输入 2 元、缓存命中 0.10 元、输出 10 元，已报告的 30 分钟与 12 小时缓存写入分别为 2.50 和 5 元，不重复计普通输入。每次上游调用的输入超过 272,000 时，该调用输入和缓存费用翻倍，输出单价乘 1.5。规则在 `server/billing.py` 维护，应用启动及后台保存模型时同步基础价格，不自动跟踪官方后续调价。历史账单不重算。

`AI_REQUEST_CNY=2`、`AI_USER_DAILY_CNY=10`、`AI_SITE_DAILY_CNY=100` 为默认值。修改 `.env` 后重启服务生效。当天从北京时间 00:00 开始，按结算时间归属；跨天仍在执行的任务继续占用额度。后台「今日 AI 预算」显示按模型配置价格计算的成本，已用加预占达到 80% 时标红。旁边的「近 24 小时消耗」是滚动统计。

对话、并行专家、装备截图、做装蓝图和修复调用共用预算逻辑。新请求按单次、用户和全站剩余额度以及钱包余额中的最小值预占，余额不足返回 402，预算不足返回 429。预占不扣款，结算时释放，进程异常遗留的预占两小时后失效。用户钱包按流水显示实扣，失败请求的已知成本仍计入后台。上游未返回用量时可能使用估算，输入估算、重试与供应商结算规则可能产生差额，供应商账户硬限额需要在其控制台另设。

## 图鉴自动更新

将项目的 `tools/`、`engine/`、`server/` 及 `deploy/publish_data.py` 作为 root 管理的只读源码部署，两个 `poe2-data-update.*` 单元安装到 `/etc/systemd/system/`。依赖上文指定的站点目录、本机 SQLite 及 8765 健康检查；`/opt`、暂存目录和备份目录须在同一文件系统。启动过新版站点并确认预算表已创建后执行：

```sh
systemctl daemon-reload
systemctl start poe2-data-update.service
systemctl enable --now poe2-data-update.timer
systemctl list-timers poe2-data-update.timer
journalctl -u poe2-data-update.service -n 50
```

每周日北京时间 04:30–05:00 检查 PoE2DB 天赋树版本。手动只查版本：在项目根目录运行 `runuser -u poe2lab -- .venv/bin/python -B -m tools.refresh --dry-run`。同版本热修复不会自动触发；必要时在定时服务空闲时以相同命令改用 `--force` 生成候选，再启动 `poe2-data-update.service` 发布。

抓取进程使用 `poe2lab`，在 `/var/lib/poe2-refresh` 构建，校验版本、各类记录数（减少超过 10% 时拒绝）、离线库健康和索引规模。独立发布步骤仅切换图鉴数据、图片及 RAG 索引，保留账号库、密钥及自定义文档。有未完成的 AI 任务时延后到下次检查。实际发布会短暂重启，健康检查失败会尝试恢复原文件，原数据保存在 `/var/backups/poe2lab-atlas/release-*/previous/`。定期检查日志和备份磁盘空间，暂停后续任务可执行 `systemctl disable --now poe2-data-update.timer`。

## 本轮验证（2026-12-12）

- 第二轮隔离验证通过 224 项测试及 18 个子测试，包含并发预占、北京时间跨日、OCR 失败及发布失败回滚。使用现有图鉴副本演练校验、索引重建、切换和重启；实际在线检测双方版本均为 1.0，未触发新赛季全量抓取。上线后浏览器实测六个模块、图鉴及聊天切换和后台页面。数据库检查正常，余额与流水一致。

- 与 `69d21ff` 对照，修改前 59 个 Python、前端和静态文件内容一致。线上使用 Python 3.14.4，本轮在隔离副本中跑通 216 项测试、18 个子测试。模型计费采用模拟上游。并行冷启动时出现过一次检索耗时超标，单独复测通过。
- 登录凭据版本列 `users.auth_version` 启动时自动添加，旧令牌默认为版本 0。修改密码、账号启停、角色变更会更新版本。已验证旧版测试库连续升级两次和旧会话兼容。
- 通过线上 Nginx 本机回环 HTTPS 请求，每组 3 次，带 `Accept-Encoding: gzip`。星图完整响应中位数 529 → 64 ms，压缩正文 345,179 → 376,567 字节。公网携带 ETag 复验得到 304，正文 0 字节。数据仅描述这组样本，不代表公网延迟或高并发表现。
- 切换后数据库 `quick_check` 正常、外键错误 0、用户余额与流水合计不符的账户 0。公网健康检查、星图及“狼头”检索正常。

## 回滚

第二轮备份位于 `/var/backups/poe2lab-20261212-140248/`，`site.tar.gz` 为站点文件备份，`site.db` 和 `predeploy.db` 分别为本轮开始及切换前的 SQLite 快照，`previous.tar.gz` 为被替换的旧文件，`previous-files.txt` 是清单，`runtime.sha256` 为本轮部署文件校验值。回退这一轮先停用更新定时器，确认更新服务没有运行，再恢复旧文件并重启；保留数据库中的新增预占表。`poe2-foundry` 是原 Nginx 配置，`nginx.warm` 仅供临时切换。

第一轮服务器备份位于 `/var/backups/poe2lab-20261212-133441/`。`previous.tar.gz` 只含切换前被替换的文件，`changes.txt` 是文件清单，`predeploy.db` 是切换前 SQLite 快照，`poe2-foundry` 是旧站点配置，`nginx.final` 是正式切回 8765 的配置。`nginx.warm` 仅供临时切换，不能用作常态配置。

优先回退受影响模块，保留账本和数据库新增列。先核对当前版本、备份当前状态，在隔离目录验证旧代码和现库兼容，再于无进行中请求时替换并重启，复核账号权限、账本和健康检查。整包回退会使旧版鉴权不再检查令牌版本，必须同时安排会话失效，且旧版存在多管理员启动问题。不要直接用旧数据库覆盖线上数据，恢复前先核对备份之后的充值和扣费。备份目前在同一台机器，需要另存加密的异地副本。
