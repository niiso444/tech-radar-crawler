"""命令行入口"""
import sys
import argparse
import json
import database

# Windows GBK 终端兼容：把 stdout 换成 UTF-8，遇到不支持的字符替换掉
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def cmd_crawl(args):
    from orchestrator import crawl_all, crawl_source
    if args.source:
        fetched, new_items = crawl_source(args.source, force=True)
        print(f"\n采集完成 [{args.source}]: 获取 {fetched} 条，新增 {new_items}")
    else:
        results = crawl_all(force=True)
        total_fetched = sum(r["fetched"] for r in results.values())
        total_new = sum(r["new"] for r in results.values())
        print(f"\n采集完成: 获取 {total_fetched} 条，新增 {total_new}")


def cmd_top(args):
    rows = database.get_top(
        limit=args.limit,
        language_filter=args.language,
        topic=args.topic,
    )
    if not rows:
        print("暂无数据，请先运行 python cli.py crawl")
        return

    print(f"{'排名':<5} {'项目':<40} {'Star':>10} {'今日':>8} {'语言':<12} {'描述'}")
    print("-" * 100)
    for r in rows:
        desc = (r["description"] or "")[:40]
        print(f"{r['rank']:<5} {r['owner']}/{r['name']:<36} {r['stars']:>10,} "
              f"{r['stars_today'] or 0:>8} {r['language'] or '-':<12} {desc}")


def cmd_detail(args):
    owner, name = _parse_repo(args.repo)
    data = database.get_detail(owner, name)
    if not data:
        print(f"未找到 {owner}/{name}，请先运行 crawl")
        return
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def cmd_history(args):
    owner, name = _parse_repo(args.repo)
    rows = database.get_history(owner, name)
    if not rows:
        print(f"未找到 {owner}/{name} 的历史数据")
        return
    print(f"\n{owner}/{name} Star 增长历史:")
    print(f"{'时间':<22} {'时间范围':<10} {'排名':<6} {'Star':>10} {'今日新增':>10}")
    print("-" * 70)
    for r in rows:
        ts = r["crawled_at"].strftime("%Y-%m-%d %H:%M") if r["crawled_at"] else "-"
        print(f"{ts:<22} {r['time_range']:<10} {r['rank']:<6} {r['stars']:>10,} {r['stars_today'] or 0:>10}")


def cmd_report(args):
    rows = database.get_top(limit=args.limit, language_filter=args.language, topic=args.topic)
    if not rows:
        print("暂无数据")
        return

    last_crawl = database.get_latest_snapshot_time()
    ts = last_crawl.strftime("%Y-%m-%d %H:%M") if last_crawl else "未知"

    if args.format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False, default=str))
    elif args.format == "markdown":
        _report_markdown(rows, ts)
    else:
        _report_text(rows, ts)


def _report_markdown(rows, ts):
    """输出飞书/微信可渲染的 Markdown"""
    print(f"# GitHub Trending 简报")
    print(f"> 更新时间: {ts}\n")
    print("| 排名 | 项目 | Star | 今日 | 语言 |")
    print("|------|------|------|------|------|")
    for r in rows[:20]:
        lang = (r["language"] or "-").replace("|", "\\|")
        name = f"{r['owner']}/{r['name']}".replace("|", "\\|")
        print(f"| {r['rank']} | {name} | {r['stars']:,} | +{r['stars_today'] or 0} | {lang} |")

    # 语言分布
    print(f"\n## 语言分布")
    lang_count = {}
    for r in rows:
        l = r["language"] or "Unknown"
        lang_count[l] = lang_count.get(l, 0) + 1
    for l, c in sorted(lang_count.items(), key=lambda x: -x[1])[:10]:
        print(f"- {l}: {c} 个项目")

    # 新秀
    newcomers = database.get_newcomers(10)
    if newcomers:
        print(f"\n## 本周新秀")
        for n in newcomers:
            print(f"- **{n['owner']}/{n['name']}** Star: {n['stars']:,} (+{n['stars_today'] or 0})")


def _report_text(rows, ts):
    print(f"GitHub Trending 简报 — {ts}")
    print("=" * 60)
    for r in rows[:20]:
        print(f"#{r['rank']} {r['owner']}/{r['name']}  Star:{r['stars']:,}  +{r['stars_today'] or 0}")


def cmd_watch(args):
    owner, name = _parse_repo(args.repo)
    try:
        database.add_watch(owner, name)
        print(f"已关注 {owner}/{name}")
    except ValueError as e:
        print(e)


def cmd_unwatch(args):
    owner, name = _parse_repo(args.repo)
    database.remove_watch(owner, name)
    print(f"已取消关注 {owner}/{name}")


def cmd_watched(_args):
    rows = database.get_watched()
    if not rows:
        print("暂无关注")
        return
    for r in rows:
        cn = f"  ({r['description_cn']})" if r.get("description_cn") else ""
        print(f"  {r['owner']}/{r['name']}{cn}  (关注于 {r['added_at']})")


def cmd_annotate(args):
    """给仓库添加一句话中文说明"""
    owner, name = _parse_repo(args.repo)
    try:
        database.annotate_repo(owner, name, args.text)
        print(f"已标注 {owner}/{name}: {args.text}")
    except ValueError as e:
        print(e)


def cmd_search(args):
    """跨源全文检索"""
    items = database.search_feed(args.query, source=args.source or None, limit=args.limit)
    if not items:
        print(f"未找到匹配 \"{args.query}\" 的结果")
        return
    print(f"\n搜索 \"{args.query}\": {len(items)} 条结果")
    print("-" * 80)
    for item in items:
        source_tag = f"[{item['source']}]"
        title = item["title"][:60]
        desc = (item.get("description_cn") or item.get("description") or "")[:60]
        url = item.get("url", "")
        print(f"{source_tag:<10} {title}")
        if desc:
            print(f"           {desc}")
        if url:
            print(f"           {url}")
        print()


def cmd_summarize(args):
    """AI 批量摘要"""
    import codex_service
    if not codex_service.config.CODEX_ENABLED:
        print("Codex 未启用，请设置 CODEX_ENABLED=true")
        return
    count = codex_service.summarize_source(args.source or None, limit=args.limit)
    print(f"\nAI 摘要完成，处理了 {count} 条")


def cmd_brain(args):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "second-brain"))
    from processor import full_process, process_daily_digest, process_github_projects, rebuild_project_index
    if args.brain_action == "digest":
        r = process_daily_digest()
        print(f"每日简报: {r}")
    elif args.brain_action == "projects":
        r = process_github_projects(limit=args.limit)
        print(f"项目页面: {len(r)} 个")
    elif args.brain_action == "index":
        r = rebuild_project_index()
        print(f"索引: {r}")
    else:
        r = full_process()
        print(f"每日简报: {r['digest']}")
        print(f"项目页面: {len(r['projects'])} 个")
        print(f"索引: {r['index']}")


def _parse_repo(repo_str):
    """把 'owner/name' 或 'https://github.com/owner/name' 拆成 (owner, name)"""
    if "/" in repo_str:
        repo_str = repo_str.rstrip("/")
        parts = repo_str.replace("https://github.com/", "").split("/")
        return parts[-2], parts[-1]
    raise ValueError("格式错误，请用 owner/name 或 URL")


def main():
    parser = argparse.ArgumentParser(prog="tech-radar", description="多源技术信息聚合平台")
    sub = parser.add_subparsers(dest="command")

    p_crawl = sub.add_parser("crawl", help="立即采集数据")
    p_crawl.add_argument("--source", default=None, choices=["github", "linuxdo", "telegram"],
                         help="指定数据源，不指定则全部")

    p_top = sub.add_parser("top", help="查看 GitHub 排名")
    p_top.add_argument("--limit", type=int, default=50)
    p_top.add_argument("--language", default=None)
    p_top.add_argument("--topic", default=None)

    p_detail = sub.add_parser("detail", help="查看仓库反馈数据")
    p_detail.add_argument("--repo", required=True)

    p_history = sub.add_parser("history", help="查看 Star 增长历史")
    p_history.add_argument("--repo", required=True)

    p_report = sub.add_parser("report", help="生成简报")
    p_report.add_argument("--limit", type=int, default=50)
    p_report.add_argument("--language", default=None)
    p_report.add_argument("--topic", default=None)
    p_report.add_argument("--format", choices=["markdown", "json", "text"], default="markdown")

    p_watch = sub.add_parser("watch", help="关注仓库")
    p_watch.add_argument("--repo", required=True)

    p_unwatch = sub.add_parser("unwatch", help="取消关注")
    p_unwatch.add_argument("--repo", required=True)

    sub.add_parser("watched", help="查看关注列表")

    p_annotate = sub.add_parser("annotate", help="给仓库添加中文说明")
    p_annotate.add_argument("--repo", required=True)
    p_annotate.add_argument("--text", required=True, help="一句话中文说明")

    p_search = sub.add_parser("search", help="跨源全文检索")
    p_search.add_argument("query", help="搜索关键词")
    p_search.add_argument("--source", default=None, choices=["github", "linuxdo", "telegram"])
    p_search.add_argument("--limit", type=int, default=30)

    p_summarize = sub.add_parser("summarize", help="AI 批量生成中文摘要")
    p_summarize.add_argument("--source", default=None, choices=["github", "linuxdo", "telegram"])
    p_summarize.add_argument("--limit", type=int, default=20)

    p_brain = sub.add_parser("brain", help="知识库处理 (Second Brain)")
    p_brain.add_argument("brain_action", nargs="?", default="full",
                         choices=["full", "digest", "projects", "index"],
                         help="full=全部, digest=每日简报, projects=项目页, index=重建索引")
    p_brain.add_argument("--limit", type=int, default=20)

    args = parser.parse_args()

    cmds = {
        "crawl": cmd_crawl, "top": cmd_top, "detail": cmd_detail,
        "history": cmd_history, "report": cmd_report,
        "watch": cmd_watch, "unwatch": cmd_unwatch, "watched": cmd_watched,
        "annotate": cmd_annotate, "search": cmd_search, "summarize": cmd_summarize,
        "brain": cmd_brain,
    }

    if args.command in cmds:
        cmds[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
