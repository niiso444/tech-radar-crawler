"""多源爬虫编排器：统一调度所有数据源"""
from datetime import datetime
import config


def _should_crawl(source, interval_seconds):
    """检查某源是否到了采集时间"""
    import database
    last = database.get_last_crawl(source)
    if not last:
        return True
    elapsed = (datetime.now() - last).total_seconds()
    return elapsed >= interval_seconds


def crawl_source(source_name, force=False):
    """运行单个源的采集。force=True 时忽略 linuxdo 暂停状态"""
    if source_name == "linuxdo" and force:
        import os as _os
        _pause_file = _os.path.join(_os.path.dirname(__file__), "data", "linuxdo_paused")
        if _os.path.exists(_pause_file):
            _os.remove(_pause_file)
            print("  [linuxdo] 已恢复，重新尝试连接...")
    from crawlers.github import GitHubCrawler
    from crawlers.linuxdo import LinuxDoCrawler
    from crawlers.telegram import TelegramCrawler
    crawlers = {
        "github": GitHubCrawler,
        "linuxdo": LinuxDoCrawler,
        "telegram": TelegramCrawler,
    }

    if source_name not in crawlers:
        print(f"未知数据源: {source_name}")
        return 0, 0

    crawler = crawlers[source_name]()
    log_id = crawler._start_crawl_log()

    try:
        fetched, new_items = crawler.crawl()
        crawler._finish_crawl_log(log_id, fetched, new_items)
        return fetched, new_items
    except Exception as e:
        print(f"  [{source_name}] 采集异常: {e}")
        crawler._finish_crawl_log(log_id, 0, 0, error=e)
        return 0, 0


def crawl_all(sources=None, force=False):
    """
    运行所有启用的数据源。

    Args:
        sources: 指定要运行的源列表，None = 全部启用源
        force: True 跳过间隔检查，强制采集
    """
    if sources is None:
        sources = config.SOURCES_ENABLED

    intervals = {
        "github": config.CRAWL_INTERVAL_GITHUB,
        "linuxdo": config.CRAWL_INTERVAL_LINUXDO,
        "telegram": config.CRAWL_INTERVAL_TELEGRAM,
    }

    results = {}
    for source in sources:
        if source not in config.SOURCES_ENABLED:
            print(f"  [{source}] 未在 SOURCES_ENABLED 中，跳过")
            continue

        if not force and not _should_crawl(source, intervals.get(source, 3600)):
            print(f"  [{source}] 距上次采集未到间隔，跳过")
            continue

        print(f"\n{'='*50}")
        print(f"  [{source}] 开始采集 {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*50}")

        fetched, new_items = crawl_source(source)
        results[source] = {"fetched": fetched, "new": new_items}

    # AI 后处理
    if config.CODEX_ENABLED and results:
        print(f"\n{'='*50}")
        print(f"  Codex AI 后处理")
        print(f"{'='*50}")
        import codex_service
        for source in results:
            if results[source]["new"] > 0:
                codex_service.summarize_source(source)

    return results


if __name__ == "__main__":
    import sys
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    import database
    database.init_db()
    crawl_all(force=True)
