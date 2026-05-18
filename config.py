"""爬虫配置，从环境变量读取"""
import os
from dotenv import load_dotenv

load_dotenv()


def _list(value, default):
    """把逗号分隔的字符串拆成列表，去除空字符串和前后空格"""
    if not value:
        return default
    return [v.strip() for v in value.split(",") if v.strip()]


DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost:5432/github_trending")
LANGUAGES = _list(os.getenv("LANGUAGES"), ["", "python", "javascript", "go", "rust", "typescript"])
TIME_RANGES = _list(os.getenv("TIME_RANGES"), ["daily", "weekly"])
REQUEST_INTERVAL = int(os.getenv("REQUEST_INTERVAL", "2"))
DETAIL_PAGE_LIMIT = int(os.getenv("DETAIL_PAGE_LIMIT", "50"))

# 启用的数据源
SOURCES_ENABLED = _list(os.getenv("SOURCES_ENABLED"), ["github"])

# Linux.do 中文技术社区
LINUXDO_BASE_URL = os.getenv("LINUXDO_BASE_URL", "https://linux.do")
LINUXDO_CATEGORIES = _list(os.getenv("LINUXDO_CATEGORIES"), ["latest"])
LINUXDO_COOKIE = os.getenv("LINUXDO_COOKIE", "")
LINUXDO_MAX_PAGES = int(os.getenv("LINUXDO_MAX_PAGES", "5"))

# Telegram 技术群（Telethon MTProto 方式，可获取完整历史）
TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "")
TELEGRAM_CHAT_IDS = _list(os.getenv("TELEGRAM_CHAT_IDS"), "")
# 兼容旧配置：遗留的 Bot Token（不再使用）
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# 代理
HTTP_PROXY = os.getenv("HTTP_PROXY", "")

# Codex AI 协作
CODEX_ENABLED = os.getenv("CODEX_ENABLED", "false").lower() == "true"
CODEX_SUMMARIZE_LIMIT = int(os.getenv("CODEX_SUMMARIZE_LIMIT", "20"))

# 各源采集间隔（秒）
CRAWL_INTERVAL_GITHUB = int(os.getenv("CRAWL_INTERVAL_GITHUB", "21600"))
CRAWL_INTERVAL_LINUXDO = int(os.getenv("CRAWL_INTERVAL_LINUXDO", "3600"))
CRAWL_INTERVAL_TELEGRAM = int(os.getenv("CRAWL_INTERVAL_TELEGRAM", "900"))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
