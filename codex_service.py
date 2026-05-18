"""Codex AI 协作服务：摘要、翻译、打分、推荐"""
import json
import subprocess
import os
import config


def _call_codex(prompt, model="gpt-5-codex", timeout=120):
    """
    调用 Codex CLI 执行单次任务。
    实际部署时通过 MCP tool (mcp__codex-cli__ask-codex) 调用。
    这里提供 CLI 模式作为本地调试入口。
    """
    if not config.CODEX_ENABLED:
        return None

    try:
        cmd = [
            "npx", "codex", "ask",
            "--model", model,
            "--prompt", prompt,
            "--timeout", str(timeout),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30)
        if result.returncode == 0:
            return result.stdout.strip()
        return None
    except Exception as e:
        print(f"  [Codex] 调用失败: {e}")
        return None


def summarize_text(text, max_length=200):
    """为一段文本生成中文摘要"""
    if not text or not text.strip():
        return ""
    prompt = (
        f"请用中文简洁总结以下技术内容，不超过{max_length}字，只输出摘要：\n\n{text[:2000]}"
    )
    result = _call_codex(prompt)
    return result[:max_length] if result else ""


def translate_to_cn(text):
    """英译中"""
    if not text or not text.strip():
        return ""
    prompt = f"请将以下英文技术文本翻译成中文，只输出译文：\n\n{text[:1500]}"
    return _call_codex(prompt) or ""


def score_quality(title, description=""):
    """给信息项打分 (0-100)，基于技术价值和内容质量"""
    if not title:
        return 0
    prompt = (
        "你是一个技术内容评估员。请对以下信息技术项目从 0 到 100 打分，"
        "只输出一个整数。评分标准：技术新颖度、实用价值、内容深度。\n\n"
        f"标题：{title[:200]}\n描述：{description[:500]}"
    )
    result = _call_codex(prompt)
    if result:
        try:
            score = int(result.strip())
            return max(0, min(100, score))
        except ValueError:
            return 50
    return 0


def generate_recommendation(item_title, item_description=""):
    """为技术项目生成中文推荐理由"""
    prompt = (
        "你是技术编辑。请为以下技术项目写一段中文推荐理由（50-100字），"
        "说明为什么值得关注，只输出推荐理由：\n\n"
        f"项目：{item_title[:200]}\n描述：{item_description[:500]}"
    )
    return _call_codex(prompt) or ""


def batch_process(db_items, tasks=None):
    """
    批量 AI 处理数据库条目。
    将结果写回 feed_items 的 description_cn / score 字段。

    db_items: list of dict from feed_items 表 (含 id, title, description)
    tasks: list of str, 可选 ["summarize", "score", "recommend"]
    """
    import database

    if tasks is None:
        tasks = ["summarize", "score"]

    if not config.CODEX_ENABLED:
        print("  [Codex] 未启用 (CODEX_ENABLED=false)，跳过")
        return 0

    processed = 0
    conn = database.get_conn()
    cur = conn.cursor()

    for item in db_items:
        title = item.get("title", "")
        description = item.get("description", "")

        if "summarize" in tasks and not item.get("description_cn"):
            cn = summarize_text(description or title)
            if cn:
                cur.execute(
                    "UPDATE feed_items SET description_cn = %s WHERE id = %s;",
                    (cn, item["id"]),
                )

        if "score" in tasks:
            score = score_quality(title, description)
            if score > 0:
                cur.execute(
                    "UPDATE feed_items SET score = %s WHERE id = %s;",
                    (score, item["id"]),
                )

        if "recommend" in tasks and not item.get("description_cn"):
            rec = generate_recommendation(title, description)
            if rec:
                cur.execute(
                    "UPDATE feed_items SET description_cn = %s WHERE id = %s;",
                    (rec, item["id"]),
                )

        processed += 1
        if processed % 5 == 0:
            conn.commit()

    conn.commit()
    cur.close()
    conn.close()

    print(f"  [Codex] 批量处理完成: {processed} 条")
    return processed


def summarize_source(source, limit=None):
    """对指定来源未标注的项目进行 AI 摘要"""
    import database

    if limit is None:
        limit = config.CODEX_SUMMARIZE_LIMIT

    items = database.get_feed(source=source, limit=limit)
    unprocessed = [i for i in items if not i.get("description_cn")]
    if not unprocessed:
        print(f"  [{source}] 所有项目已标注，无需处理")
        return 0

    print(f"  [{source}] 待 AI 处理: {len(unprocessed)} 条")
    return batch_process(unprocessed, tasks=["summarize", "score"])
