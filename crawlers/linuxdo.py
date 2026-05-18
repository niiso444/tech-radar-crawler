"""Linux.do 中文技术社区爬虫 (通过 RSS 订阅源，内容智能分类)"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

from .base import BaseCrawler, _fetch_with_retry

# 内容分类规则：(标签, [关键词列表])
_CLASSIFY_RULES = [
    ("技术交流", ["代码", "编程", "开发", "API", "部署", "架构", "算法", "开源",
                  "框架", "数据库", "工具", "配置", "优化", "调试", "调优", "nginx",
                  "docker", "k8s", "linux", "git", "python", "js", "rust", "go",
                  "服务器", "运维", "安全", "测试", "自动化", "文档", "设计模式"]),
    ("最新趋势", ["发布", "更新", "最新", "趋势", "动态", "突破", "宣布", "新品",
                  "推出", "AI", "LLM", "GPT", "模型", "前沿", "快讯", "科技",
                  "融资", "收购", "合作", "开源项目", "release"]),
    ("变现赚钱", ["赚钱", "变现", "副业", "收入", "接单", "付费", "推广",
                  "收款", "广告", "营销", "出海", "创业", "客户", "流量",
                  "seo", "affiliate", "裂变", "增长", "网赚", "独立开发"]),
    ("福利羊毛", ["免费", "抽奖", "优惠", "羊毛", "领", "送", "折扣", "红包",
                  "福利", "活动", "薅", "白嫖", "限免", "赠品", "试用",
                  "学生包", "edu", "优惠券", "秒杀", "拼车"]),
]


def classify(title, excerpt, raw_category=""):
    """根据标题、摘要和原始分类，返回自定义内容标签"""
    # 原始分类直接映射
    raw_map = {
        "开发调优": "技术交流",
        "前沿快讯": "最新趋势",
        "福利羊毛": "福利羊毛",
    }
    if raw_category in raw_map:
        return raw_map[raw_category]

    # "搞七捻三" 等综合分类按关键词匹配
    text = f"{title} {excerpt}"
    scores = {}
    for label, keywords in _CLASSIFY_RULES:
        score = 0
        for kw in keywords:
            if kw.lower() in text.lower():
                score += 1
        if score > 0:
            scores[label] = score

    if scores:
        return max(scores, key=scores.get)
    return "综合讨论"


class LinuxDoCrawler(BaseCrawler):
    source_name = "linuxdo"

    def __init__(self):
        super().__init__()
        self.base_url = "https://linux.do"

    def _fetch_rss(self, feed_path="/latest.rss"):
        url = f"{self.base_url}{feed_path}"
        print(f"  正在获取 RSS: {url}")
        resp = _fetch_with_retry(url, timeout=15)
        if not resp:
            return []
        return self._parse_rss(resp.text)

    def _parse_rss(self, xml_text):
        topics = []
        ns = {
            "dc": "http://purl.org/dc/elements/1.1/",
            "discourse": "http://www.discourse.org/",
        }
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as e:
            print(f"  RSS 解析失败: {e}")
            return []

        for item in root.iter("item"):
            try:
                title = item.findtext("title", "")
                link = item.findtext("link", "")
                author = item.findtext("dc:creator", "", ns)
                category = item.findtext("category", "")
                pub_date = item.findtext("pubDate", "")
                description = item.findtext("description", "")
                source_url = item.findtext("source", "")

                guid = item.findtext("guid", "")
                topic_id = None
                for src in [guid, link, source_url]:
                    m = re.search(r"/t/.*?/(\d+)", src)
                    if m:
                        topic_id = int(m.group(1))
                        break
                if topic_id is None:
                    continue

                posts_count = 0
                participants = 0
                m_posts = re.search(r"(\d+)\s*个帖子", description)
                if m_posts:
                    posts_count = int(m_posts.group(1))
                m_part = re.search(r"(\d+)\s*位参与者", description)
                if m_part:
                    participants = int(m_part.group(1))

                excerpt = re.sub(r"<[^>]+>", " ", description).strip()
                excerpt = re.sub(r"\s+", " ", excerpt)
                excerpt = re.sub(rf"{posts_count}\s*个帖子\s*[-–—]\s*{participants}\s*位参与者.*$", "", excerpt, flags=re.DOTALL)
                excerpt = excerpt.strip()
                if len(excerpt) > 500:
                    excerpt = excerpt[:500] + "..."

                published_at = None
                if pub_date:
                    try:
                        published_at = parsedate_to_datetime(pub_date)
                    except Exception:
                        try:
                            published_at = datetime.strptime(pub_date, "%a, %d %b %Y %H:%M:%S %z")
                        except Exception:
                            pass

                topic_label = classify(title, excerpt, category)

                topics.append({
                    "topic_id": topic_id,
                    "title": title,
                    "url": link,
                    "category": category,
                    "topic_label": topic_label,
                    "tags": [],
                    "author": author,
                    "excerpt": excerpt,
                    "posts_count": posts_count,
                    "views_count": 0,
                    "likes_count": 0,
                    "published_at": published_at,
                })
            except Exception as e:
                print(f"  [跳过] RSS 条目解析出错: {e}")
                continue

        return topics

    def crawl(self):
        import database
        import os as _os
        database.init_db()

        _pause_file = _os.path.join(_os.path.dirname(__file__), "..", "data", "linuxdo_paused")
        if _os.path.exists(_pause_file):
            print("  Linux.do: 已暂停（上次超时），用 --source linuxdo 手动重试")
            return 0, 0

        fetched = 0
        new_items = 0

        topics = self._fetch_rss("/latest.rss")

        if not topics:
            _os.makedirs(_os.path.dirname(_pause_file), exist_ok=True)
            with open(_pause_file, "w") as _f:
                _f.write("paused")
            return 0, 0

        if _os.path.exists(_pause_file):
            _os.remove(_pause_file)

        for t in topics:
            try:
                existing = database.get_conn()
                existing_cur = existing.cursor()
                existing_cur.execute(
                    "SELECT id FROM linuxdo_topics WHERE topic_id = %s;", (t["topic_id"],)
                )
                is_new = existing_cur.fetchone() is None
                existing_cur.close()
                existing.close()
            except Exception:
                is_new = True

            database.upsert_linuxdo_topic(
                topic_id=t["topic_id"], title=t["title"], url=t["url"],
                category=t["category"], topic_label=t["topic_label"],
                tags=t["tags"], author=t["author"],
                excerpt=t["excerpt"], posts_count=t["posts_count"],
                views_count=t["views_count"], likes_count=t["likes_count"],
                published_at=t["published_at"],
            )

            if is_new:
                new_items += 1
                self.sync_to_feed(
                    source_id=str(t["topic_id"]),
                    title=t["title"],
                    url=t["url"],
                    description=t["excerpt"],
                    author=t["author"],
                    published_at=t["published_at"],
                    metadata={"category": t["category"], "topic_label": t["topic_label"],
                               "tags": t["tags"], "posts_count": t["posts_count"],
                               "views_count": t["views_count"]},
                )

            fetched += 1

        print(f"  Linux.do: 抓取 {fetched} 条，新增 {new_items}")
        return fetched, new_items
