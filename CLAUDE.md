# CLAUDE.md

## 命令

```bash
pip install -r requirements.txt      # 装依赖（首次）
python cli.py crawl                  # 采集一次 Trending 数据
python cli.py top --limit 20         # 查看排名
python cli.py report --format markdown   # 生成 Markdown 简报
python cli.py watch --repo owner/name    # 关注仓库
python cli.py annotate --repo owner/name --text "中文说明"  # 给仓库加中文描述
python cli.py brain                   # 知识库处理（爬虫数据 → Markdown 知识库）
python cli.py brain digest            # 仅生成每日简报
python cli.py brain projects          # 仅生成项目页面
python scheduler.py --once           # 采集一次（含日志）
python scheduler.py --schedule 09:00,18:00  # 每天 9 点、18 点自动采集
python web.py                        # 启动 Web 仪表盘 → http://localhost:5000
```

## 架构

```
爬虫/
├── config.py       # 环境变量 + UA 配置（.env → LANGUAGES, TIME_RANGES, DATABASE_URL）
├── crawler.py      # 爬 GitHub Trending + 仓库详情页（requests + BeautifulSoup）
├── database.py     # PostgreSQL 操作：建表、CRUD、聚合查询（psycopg2 + RealDictCursor）
├── cli.py          # 命令行入口（argparse，8 个子命令）
├── scheduler.py    # 定时采集（守护进程，支持 --every/--schedule/--once）
├── web.py          # Flask Web 仪表盘（Jinja2 + Chart.js CDN）
├── notify.py       # 飞书简报推送（生成 Markdown → 机器人发送）
├── templates/      # Jinja2 页面模板
└── data/           # 采集日志 + 简报缓存
```

**5 张表**：`repos` → `snapshots` → `repo_rankings` / `repo_engagement`（FK 到 snapshots+repos） + `watched_repos`

**数据流**：`crawler.fetch_trending()` → `database.upsert_repo()` + `save_ranking()` → `fetch_repo_detail()` → `save_engagement()`

**知识库**：`../second-brain/kb/` 目录是 LLM 维护的 Markdown 知识库（Karpathy 模式）
- `kb/daily/` 每日简报，`kb/projects/` 项目页，`kb/index.md` 索引
- `cli.py brain` 从数据库提取数据并生成/更新知识文件
- 推荐每次爬完就跑一次：`python cli.py crawl && python cli.py brain`

## 约定

- **Python 文件顶部 docstring 用中文**，一句话说明模块作用
- **数据库所有仓库必须有 `description_cn`**（中文说明），新仓库采集后立刻标注
- **Windows GBK 问题**：涉及打印的脚本顶部必须加 `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`
- **_parse_number** 处理 `"3,281 stars today"`、`"12.5k"`、`"1,234"` 三种格式
- **upsert_repo 的 `description_cn=None` 不覆盖已有值**，保护手动标注不被爬虫覆盖
- **所有查询走 database.py**，不在 crawler/cli/web 里直接写 SQL

## 禁止

- `.env` 绝不提交（含数据库密码）
- 爬虫请求必须间隔 `config.REQUEST_INTERVAL` 秒，不能连打
- 数据库密码不能硬编码，走环境变量 `DATABASE_URL`
- 不要修改 `crawler_basic.py` / `crawler_github.py`（早期教学脚本，已被模块化方案替代）

## Telegram 配置（Telethon MTProto）

在 `.env` 中设置：

```bash
TELEGRAM_API_ID=你的api_id          # 从 https://my.telegram.org/apps 获取
TELEGRAM_API_HASH=你的api_hash
TELEGRAM_CHAT_IDS=@channel1,@channel2,123456789  # 公开频道用 @用户名，群组/私聊用数字 ID
```

首次运行 `python cli.py crawl --source telegram` 会弹出终端交互：输入手机号 → 验证码 → 二次密码（如有）。之后 session 存在 `data/telegram_session.session`，无需重复登录。

查询 chat id 技巧：把群组消息转发给 `@userinfobot` 获取。

## 已知坑

- **GitHub 大陆访问不稳定**：超时是常态，爬虫已处理 ConnectTimeout，部分请求失败不影响整体采集
- **contributors 数无法从主页抓取**：GitHub 主页不含贡献者数量，详情页显示 `0` 是已知限制
- **飞书 cron 持久化**：cron 写在 `.claude/scheduled_tasks.json`，7 天过期，需要续期
- **web.py debug=True 有热重载**：改模板自动生效，改 Python 需要手动重启
- **PostgreSQL pg_hba.conf 必须是 scram-sha-256**：不能改成 trust（安全风险）
