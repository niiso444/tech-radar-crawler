"""Telegram 技术群消息爬虫（Telethon MTProto 方式，可获取完整历史）"""
import os
from datetime import datetime

from telethon import TelegramClient
from telethon.errors import ChannelPrivateError
from telethon.tl.types import MessageMediaPhoto, MessageMediaDocument

import config
from .base import BaseCrawler

SESSION_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
SESSION_PATH = os.path.join(SESSION_DIR, "telegram_session")


def _get_client():
    """创建或恢复 Telethon 客户端（首次运行会交互式要求输入手机号+验证码）"""
    os.makedirs(SESSION_DIR, exist_ok=True)
    client = TelegramClient(SESSION_PATH, config.TELEGRAM_API_ID, config.TELEGRAM_API_HASH)
    return client


async def _resolve_entity(client, chat_id):
    """把 username / 数字 ID / 邀请链接解析为 entity"""
    try:
        if chat_id.startswith("@"):
            return await client.get_entity(chat_id)
        if chat_id.startswith("https://t.me/"):
            username = chat_id.split("https://t.me/")[-1].split("/")[0]
            return await client.get_entity(f"@{username}")
        if chat_id.startswith("+"):
            chat_id = chat_id[1:]
        if chat_id.lstrip("-").isdigit():
            return await client.get_entity(int(chat_id))
        return await client.get_entity(chat_id)
    except ValueError:
        return None


async def _fetch_messages(client, chat_id, since_id=0, limit=100):
    """从指定 chat 拉取消息（since_id 用于增量抓取）"""
    entity = await _resolve_entity(client, chat_id)
    if entity is None:
        print(f"  [TG] 无法找到: {chat_id}")
        return [], ""

    chat_name = getattr(entity, "title", None) or getattr(entity, "username", "") or str(chat_id)

    kwargs = {"entity": entity, "limit": limit}
    if since_id > 0:
        kwargs["min_id"] = since_id

    messages = []
    try:
        async for msg in client.iter_messages(**kwargs):
            if not msg.message and not msg.media:
                continue

            has_media = msg.media is not None
            messages.append({
                "message_id": msg.id,
                "chat_id": str(chat_id),
                "chat_name": chat_name,
                "author": (msg.sender.username or msg.sender.first_name or "")
                          if msg.sender else "",
                "text": msg.message or "",
                "has_media": has_media,
                "published_at": msg.date,
            })
    except ChannelPrivateError:
        print(f"  [TG] 频道/群组为私有或无权访问: {chat_name} ({chat_id})")
    except Exception as e:
        print(f"  [TG] 拉取消息失败 {chat_name}: {e}")

    return messages, chat_name


class TelegramCrawler(BaseCrawler):
    source_name = "telegram"

    def __init__(self):
        super().__init__()
        self.api_id = config.TELEGRAM_API_ID
        self.api_hash = config.TELEGRAM_API_HASH
        self.chat_ids = config.TELEGRAM_CHAT_IDS

    def crawl(self):
        import database
        database.init_db()

        if not self.api_id or not self.api_hash:
            print("  [TG] 未配置 TELEGRAM_API_ID / TELEGRAM_API_HASH，跳过")
            return 0, 0

        if not self.chat_ids:
            print("  [TG] 未配置 TELEGRAM_CHAT_IDS，跳过")
            return 0, 0

        import asyncio
        return asyncio.run(self._crawl_async())

    async def _crawl_async(self):
        import database

        client = _get_client()
        await client.start()

        fetched = 0
        new_items = 0

        try:
            for chat_id in self.chat_ids:
                since_id = self._get_last_message_id(chat_id)
                print(f"  正在拉取: {chat_id} (since_id={since_id})")

                messages, chat_name = await _fetch_messages(
                    client, chat_id, since_id=since_id, limit=100,
                )
                print(f"    获取 {len(messages)} 条消息")

                for msg in messages:
                    is_new = not self._message_exists(msg["chat_id"], msg["message_id"])

                    database.upsert_telegram_message(
                        message_id=msg["message_id"], chat_id=msg["chat_id"],
                        chat_name=msg["chat_name"], author=msg["author"],
                        text=msg["text"], has_media=msg["has_media"],
                        published_at=msg["published_at"],
                    )

                    if is_new and msg["text"]:
                        new_items += 1
                        title = msg["text"][:120]
                        if len(msg["text"]) > 120:
                            title += "..."
                        self.sync_to_feed(
                            source_id=f"{msg['chat_id']}_{msg['message_id']}",
                            title=title,
                            description=msg["text"],
                            author=msg["author"],
                            published_at=msg["published_at"],
                            metadata={"chat_name": msg["chat_name"],
                                       "has_media": msg["has_media"]},
                        )

                    fetched += 1
        finally:
            await client.disconnect()

        print(f"  Telegram: 抓取 {fetched} 条，新增 {new_items}")
        return fetched, new_items

    def _get_last_message_id(self, chat_id):
        """查数据库中该 chat 的最大 message_id，用于增量抓取"""
        import database
        conn = database.get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT MAX(message_id) FROM telegram_messages WHERE chat_id = %s",
            (str(chat_id),),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row and row[0] else 0

    def _message_exists(self, chat_id, message_id):
        """检查消息是否已存在"""
        import database
        conn = database.get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM telegram_messages WHERE chat_id = %s AND message_id = %s",
            (str(chat_id), message_id),
        )
        exists = cur.fetchone() is not None
        cur.close()
        conn.close()
        return exists
