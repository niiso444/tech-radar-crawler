"""飞书推送模块 —— 生成 Trending 简报并通过机器人发送到飞书"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import database


# 飞书机器人所在的群聊 ID（已配置好）
FEISHU_CHAT_ID = "oc_8be5a9f06b0d9b4c925631021faf2052"


def build_report_md(limit=20):
    """生成 Markdown 格式的 Trending 简报"""
    rows = database.get_top(limit=limit)
    if not rows:
        return None

    last_crawl = database.get_latest_snapshot_time()
    ts = last_crawl.strftime("%Y-%m-%d %H:%M") if last_crawl else "未知"

    # 标题
    lines = [f"**GitHub Trending 简报**  _{ts}_\n"]

    # 排名表格
    lines.append("| # | 项目 | Star | 今日 | 语言 |")
    lines.append("|---|---:|---:|---:|")
    for r in rows[:15]:
        lang = r["language"] or "-"
        desc = r.get("description_cn") or ""
        name = f"[{r['owner']}/{r['name']}]({r['url']})"
        line = f"| {r['rank']} | {name} | {r['stars']:,} | +{r['stars_today'] or 0} | {lang} |"
        if desc:
            line += f" _{desc}_ |"
        else:
            line += " |"
        lines.append(line)

    # 语言分布
    lines.append("\n**语言分布**")
    lang_count = {}
    for r in rows:
        l = r["language"] or "Unknown"
        lang_count[l] = lang_count.get(l, 0) + 1
    for l, c in sorted(lang_count.items(), key=lambda x: -x[1])[:8]:
        lines.append(f"- {l}: {c}")

    # 本周新秀
    newcomers = database.get_newcomers(5)
    if newcomers:
        lines.append("\n**本周新秀**")
        for n in newcomers:
            cn = f" ({n.get('description_cn')})" if n.get("description_cn") else ""
            lines.append(f"- [{n['owner']}/{n['name']}](https://github.com/{n['owner']}/{n['name']}) Star:{n['stars']:,}{cn}")

    return "\n".join(lines)


def push_to_feishu(text):
    """通过飞书机器人发送消息（使用 MCP 工具）"""
    # 这个函数由 Claude 的 MCP 工具调用
    # 在 Python 中无法直接调用 MCP，所以返回需要发送的内容，
    # 由调用方（Claude）负责执行发送
    return {
        "chat_id": FEISHU_CHAT_ID,
        "msg_type": "text",
        "content": {"text": text},
    }
