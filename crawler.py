"""GitHub Trending + 仓库详情页爬虫 (向后兼容包装，实际逻辑在 crawlers/github.py)"""
from crawlers.github import GitHubCrawler


def _parse_number(text):
    from crawlers.base import _parse_number as _pn
    return _pn(text)


def _fetch_with_retry(url, max_retries=3, timeout=15):
    from crawlers.base import _fetch_with_retry as _fr
    return _fr(url, max_retries=max_retries, timeout=timeout)


def _safe_fetch(url, timeout=15):
    return _fetch_with_retry(url, max_retries=1, timeout=timeout)


def fetch_trending(language=None, time_range="daily"):
    return GitHubCrawler().fetch_trending(language=language, time_range=time_range)


def fetch_repo_detail(owner, name):
    return GitHubCrawler().fetch_repo_detail(owner, name)


def run_crawl(languages=None, time_ranges=None):
    crawler = GitHubCrawler()
    total, _ = crawler.crawl()
    return total
