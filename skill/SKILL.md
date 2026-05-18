---
name: github-trending
description: GitHub Trending 数据平台 —— 爬取 GitHub Trending 页面、存储到 PostgreSQL、Web 仪表盘展示（卡片式精选榜单）、飞书推送简报、CLI 管理工具。当用户需要查看 GitHub 热门项目、采集 Trending 数据、管理关注列表、添加中文推荐理由时使用。
---

# GitHub Trending 数据平台

每天自动采集 GitHub Trending 页面，存储热门开源项目排名数据，通过 Web 仪表盘以精选榜单形式展示，支持飞书推送简报。

线上 Demo：启动后访问 `http://localhost:5000`

## 快速开始

```bash
cd 爬虫/
pip install -r requirements.txt    # 安装依赖
cp .env.example .env               # 配置数据库连接（编辑 DATABASE_URL）
python cli.py crawl                # 首次采集
python web.py                      # 启动仪表盘 → http://localhost:5000
```

## 架构

```
GitHub Trending 页面                    GitHub 仓库详情页
      │                                       │
      ▼                                       ▼
┌──────────┐    ┌──────────────┐    ┌──────────────┐
│ crawler.py│───▶│ database.py  │◀───│  cli.py      │
│ 爬虫引擎  │    │ PostgreSQL   │    │ 命令行管理    │
└──────────┘    └──────┬───────┘    └──────────────┘
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
    ┌──────────┐ ┌──────────┐ ┌──────────┐
    │ web.py   │ │notify.py │ │scheduler │
    │ Web 仪表盘│ │飞书推送  │ │定时采集   │
    └──────────┘ └──────────┘ └──────────┘
```

**5 张表**：`repos` → `snapshots` → `repo_rankings` / `repo_engagement` + `watched_repos`

**数据流**：`crawler.fetch_trending()` → `database.upsert_repo()` + `save_ranking()` → `fetch_repo_detail()` → `save_engagement()`

## CLI 命令

```bash
python cli.py crawl                              # 采集一次 Trending 数据
python cli.py top --limit 20                     # 查看排名
python cli.py top --language Python --limit 10   # 按语言筛选
python cli.py detail --repo owner/name           # 查看仓库详情 (JSON)
python cli.py history --repo owner/name          # Star 历史记录
python cli.py report --format markdown           # 生成 Markdown 简报
python cli.py report --format json --limit 10    # JSON 格式简报
python cli.py watch --repo owner/name            # 关注仓库
python cli.py unwatch --repo owner/name          # 取消关注
python cli.py watched                            # 查看关注列表
python cli.py annotate --repo owner/name --text "中文说明"  # 添加中文推荐理由
```

## Web 仪表盘

| 路由 | 功能 |
|------|------|
| `GET /` | 首页：Hero 统计栏 + 筛选胶囊 + 卡片式排名列表 + 语言分布图 + 新秀榜 |
| `GET /repo/<owner>/<name>` | 详情页：推荐理由 + 统计数字 + Star 走势图 |
| `GET /watched` | 关注列表 |

支持查询参数：`?language=Python&time_range=weekly`

暗色模式：自动跟随系统，可手动切换（localStorage 持久化）。

## "推荐理由"工作流

这是平台的核心亮点。`description_cn` 字段存储编辑对仓库的中文推荐理由。

```bash
# 1. 采集数据
python cli.py crawl

# 2. 浏览首页，找到值得推荐的项目

# 3. 添加推荐理由
python cli.py annotate --repo microsoft/vscode --text "微软开源的代码编辑器，插件生态极其丰富，前端开发首选工具"

# 4. 在详情页查看高亮展示的推荐理由
```

推荐理由在详情页以左侧金色 accent border 卡片高亮展示，编辑质量直接影响榜单的可读性。

## 定时采集

```bash
python scheduler.py --once                     # 采集一次（含日志）
python scheduler.py --every 6                  # 每 6 小时采集
python scheduler.py --schedule 09:00,18:00     # 每天 9 点、18 点采集
```

## 飞书通知

`scheduler.py` 每次采集后自动调用 `notify.py` 生成 Markdown 简报，保存到 `data/latest_report.md`。

通知目标群在 `notify.py` 中配置（`CHAT_ID`）。

## 数据库表结构

| 表 | 用途 | 关键列 |
|---|------|--------|
| `repos` | 仓库主表 | owner, name, url, description, description_cn, language, topics[], first_seen |
| `snapshots` | 采集轮次 | crawled_at, time_range, language_filter |
| `repo_rankings` | 排名快照 | snapshot_id(FK), repo_id(FK), rank, stars, forks, stars_today |
| `repo_engagement` | 社区数据 | snapshot_id(FK), repo_id(FK), issues_open/total, prs_open/total, watchers, releases |
| `watched_repos` | 关注列表 | repo_id(FK), added_at |

## 配置 (.env)

```
DATABASE_URL=postgresql://user:pass@host:5432/dbname
LANGUAGES=python,javascript,go,rust,typescript
TIME_RANGES=daily,weekly
REQUEST_INTERVAL=2
DETAIL_PAGE_LIMIT=50
```

## 常见问题

**Q: GitHub 访问超时怎么办？**
A: 爬虫已内置指数退避重试（最多 3 次），429 限流会自动等待。大陆网络不稳定时部分请求失败不影响整体采集。

**Q: description_cn 被爬虫覆盖了？**
A: 不会。`upsert_repo` 的 `description_cn=None` 会保护已有值不覆盖。

**Q: Web 页面中文乱码？**
A: 所有入口脚本已处理 Windows GBK 兼容（`sys.stdout.reconfigure`）。

**Q: 如何添加新语言？**
A: 修改 `.env` 中的 `LANGUAGES`，语言筛选胶囊会自动更新。

## 文件清单

```
爬虫/
├── config.py           # 环境变量 + UA 配置
├── crawler.py          # 爬虫引擎（带重试）
├── database.py         # PostgreSQL ORM
├── cli.py              # CLI 入口
├── scheduler.py        # 定时调度
├── web.py              # Flask Web 服务
├── notify.py           # 飞书通知
├── requirements.txt    # Python 依赖
├── templates/          # Jinja2 页面模板
├── static/             # CSS + JS + 图片
├── skill/              # 本 Skill 定义
└── data/               # 日志 + 简报
```
