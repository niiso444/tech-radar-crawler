"""Web 仪表盘 —— Flask 应用，提供数据浏览界面"""
import sys
import os

# 确保能 import 同目录下的模块（从任意目录启动 web.py 都能找到 database.py）
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, render_template, request, redirect, url_for
import database

# Windows GBK 终端兼容：把 stdout 换成 UTF-8，避免打印中文时报错
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 创建 Flask 应用实例
app = Flask(__name__)

import brain_routes
app.register_blueprint(brain_routes.brain_bp)


# ── 首页重定向 ────────────────────────────────────

@app.route("/")
def index():
    return redirect(url_for("all_feed"))


# ── 全部信息流 ────────────────────────────────────

@app.route("/all")
def all_feed():
    source = request.args.get("source", "")
    date = request.args.get("date", "")
    offset = int(request.args.get("offset", 0))
    items = database.get_feed(source=source or None, limit=50, offset=offset, date=date or None)
    stats = database.get_feed_stats()
    return render_template("feed.html", items=items, stats=stats, current_source=source, current_date=date)


# ── GitHub 排名 ────────────────────────────────────

@app.route("/github")
def github():
    language = request.args.get("language", "")
    time_range = request.args.get("time_range", "daily")
    date = request.args.get("date", "")

    rows = database.get_top(limit=50, language_filter=language or None, date=date or None)
    newcomers = database.get_newcomers(10)
    last_crawl = database.get_latest_snapshot_time()
    available_languages = database.get_available_languages()
    stats = database.get_summary_stats()
    snapshot_dates = database.get_snapshot_dates()

    lang_count = {}
    for r in rows:
        l = r["language"] or "Unknown"
        lang_count[l] = lang_count.get(l, 0) + 1

    return render_template(
        "index.html",
        repos=rows,
        newcomers=newcomers,
        last_crawl=last_crawl.strftime("%Y-%m-%d %H:%M") if last_crawl else "暂无",
        last_crawl_date=last_crawl.strftime("%m月%d日 %H:%M") if last_crawl else "",
        lang_count=lang_count,
        current_language=language,
        current_time_range=time_range,
        current_date=date,
        snapshot_dates=snapshot_dates,
        available_languages=available_languages,
        stats=stats,
    )


# ── Linux.do ───────────────────────────────────────

@app.route("/linuxdo")
def linuxdo():
    category = request.args.get("category", "")
    items = database.get_linuxdo_topics(category=category or None)
    categories = database.get_linuxdo_categories()
    return render_template("linuxdo.html", items=items, current_category=category, categories=categories)


# ── Telegram ───────────────────────────────────────

@app.route("/telegram")
def telegram():
    chat_id = request.args.get("chat_id", "")
    items = database.get_telegram_messages(chat_id=chat_id or None)
    return render_template("telegram.html", items=items, current_chat=chat_id)


# ── 跨源搜索 ───────────────────────────────────────

@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    source = request.args.get("source", "")
    if not query:
        return render_template("search.html", items=[], query="")
    items = database.search_feed(query, source=source or None)
    return render_template("search.html", items=items, query=query, source_filter=source)


# ── 仓库详情页：基础信息 + Star 走势图 + 社区数据 ────

@app.route("/repo/<owner>/<name>")
def repo_detail(owner, name):
    """单个仓库的详细信息页面"""
    # 查数据库，没有则返回 404
    data = database.get_detail(owner, name)
    if not data:
        return render_template("404.html", owner=owner, name=name), 404

    # 获取 Star 历史记录（用于折线图）
    history = database.get_history(owner, name)
    # get_history 返回按时间降序，图表需要升序（旧 → 新）
    history.reverse()

    # 拆成两个列表，方便 Chart.js 渲染
    labels = [h["crawled_at"].strftime("%m-%d %H:%M") for h in history]
    stars_data = [h["stars"] for h in history]

    return render_template(
        "detail.html",
        repo=data,
        history_labels=labels,
        history_stars=stars_data,
    )


# ── 关注列表：已关注的仓库及其最新数据 ──────────────

@app.route("/watched")
def watched():
    """用户关注的仓库列表，附带最新排名信息"""
    rows = database.get_watched()

    # 对每个关注的仓库，再查一次最新数据（排名、Star 等）
    enriched = []
    for w in rows:
        detail = database.get_detail(w["owner"], w["name"])
        if detail:
            enriched.append({**w, **detail})
        else:
            enriched.append(w)

    return render_template("watched.html", repos=enriched)


# ── 启动入口 ────────────────────────────────────────

if __name__ == "__main__":
    # 确保数据表存在
    database.init_db()
    print("GitHub Trending 仪表盘 → http://localhost:5000")
    # debug=True 让代码修改后自动重启，开发阶段方便
    app.run(debug=True, host="0.0.0.0", port=5000)
