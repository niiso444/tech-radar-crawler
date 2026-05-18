"""爬虫基类：共享 HTTP 请求、数据同步、日志"""
import time
import json
from abc import ABC, abstractmethod
from datetime import datetime

import requests
import config


def _parse_number(text):
    """把 '1,234'、'12.5k'、'3,281 stars today' 转成 int"""
    text = text.strip().replace(",", "")
    if not text:
        return 0
    first = text.split()[0].lower()
    if first.endswith("k"):
        try:
            return int(float(first[:-1]) * 1000)
        except ValueError:
            return 0
    try:
        return int(first)
    except ValueError:
        return 0


def _fetch_with_retry(url, max_retries=3, timeout=15, headers=None, cookies=None):
    """带 UA 和指数退避的 GET 请求"""
    if headers is None:
        headers = config.HEADERS
    proxies = None
    if config.HTTP_PROXY:
        proxies = {"http": config.HTTP_PROXY, "https": config.HTTP_PROXY}
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout, cookies=cookies, proxies=proxies)
            resp.raise_for_status()
            return resp
        except requests.exceptions.ConnectTimeout:
            wait = 2 ** attempt
            print(f"  [超时] {url}, {wait}s 后重试 ({attempt+1}/{max_retries})")
            time.sleep(wait)
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 429:
                wait = 10 * (attempt + 1)
                print(f"  [限流 429] {url}, {wait}s 后重试")
                time.sleep(wait)
            else:
                code = e.response.status_code if e.response is not None else "?"
                print(f"  [HTTP {code}] {url}")
                return None
        except Exception as e:
            print(f"  [请求失败] {url}: {e}")
            return None
    print(f"  [放弃] {url} 重试 {max_retries} 次后仍失败")
    return None


class BaseCrawler(ABC):
    """所有爬虫的抽象基类"""

    source_name = ""

    def __init__(self):
        if not self.source_name:
            raise ValueError(f"{self.__class__.__name__} 必须设置 source_name")

    def sync_to_feed(self, source_id, title, url="", description="", author="",
                     published_at=None, metadata=None):
        """写入统一 feed_items 表"""
        import database
        database.upsert_feed_item(
            source=self.source_name, source_id=str(source_id),
            title=title, url=url, description=description,
            author=author, published_at=published_at,
            metadata=metadata,
        )

    def _start_crawl_log(self):
        """创建一条 crawl_log 记录，返回 log_id"""
        import database
        return database.insert_crawl_log(
            source=self.source_name,
            started_at=datetime.now(),
            status="running",
        )

    def _finish_crawl_log(self, log_id, items_fetched, items_new, error=None):
        """结束 crawl_log 记录"""
        import database
        status = "error" if error else "success"
        database.update_crawl_log(
            log_id=log_id,
            finished_at=datetime.now(),
            items_fetched=items_fetched,
            items_new=items_new,
            status=status,
            error_message=str(error) if error else None,
        )

    @abstractmethod
    def crawl(self):
        """执行一次采集。返回 (items_fetched, items_new)。"""
        ...
