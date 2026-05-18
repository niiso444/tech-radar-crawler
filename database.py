"""PostgreSQL 数据库操作：建表、写入、查询"""
import psycopg2
import psycopg2.extras
from datetime import datetime, timedelta
import config


def get_conn():
    """获取数据库连接，调用方负责关闭"""
    return psycopg2.connect(config.DATABASE_URL)


# ── 建表 ──────────────────────────────────────────

def init_db():
    """创建所有表（如果不存在）"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS repos (
            id          SERIAL PRIMARY KEY,
            owner       VARCHAR(255) NOT NULL,
            name        VARCHAR(255) NOT NULL,
            url         VARCHAR(512) NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            language    VARCHAR(64) DEFAULT '',
            topics      TEXT[] DEFAULT '{}',
            first_seen  TIMESTAMP DEFAULT NOW(),
            UNIQUE(owner, name)
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id               SERIAL PRIMARY KEY,
            crawled_at       TIMESTAMP DEFAULT NOW(),
            time_range       VARCHAR(16) NOT NULL,
            language_filter  VARCHAR(64) DEFAULT ''
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS repo_rankings (
            id           SERIAL PRIMARY KEY,
            snapshot_id  INT REFERENCES snapshots(id) ON DELETE CASCADE,
            repo_id      INT REFERENCES repos(id) ON DELETE CASCADE,
            rank         INT NOT NULL,
            stars        INT DEFAULT 0,
            forks        INT DEFAULT 0,
            stars_today  INT DEFAULT 0,
            UNIQUE(snapshot_id, repo_id)
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS repo_engagement (
            id             SERIAL PRIMARY KEY,
            snapshot_id    INT REFERENCES snapshots(id) ON DELETE CASCADE,
            repo_id        INT REFERENCES repos(id) ON DELETE CASCADE,
            issues_open    INT DEFAULT 0,
            issues_total   INT DEFAULT 0,
            prs_open       INT DEFAULT 0,
            prs_total      INT DEFAULT 0,
            watchers       INT DEFAULT 0,
            contributors   INT DEFAULT 0,
            last_commit_at TIMESTAMP,
            releases       INT DEFAULT 0,
            UNIQUE(snapshot_id, repo_id)
        );
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS watched_repos (
            id        SERIAL PRIMARY KEY,
            repo_id   INT REFERENCES repos(id) ON DELETE CASCADE UNIQUE,
            added_at  TIMESTAMP DEFAULT NOW()
        );
    """)
    # 给已有 repos 表加中文描述列（不影响已有数据）
    cur.execute("ALTER TABLE repos ADD COLUMN IF NOT EXISTS description_cn VARCHAR(512) DEFAULT '';")
    # 给 watched_repos 加 source 列
    cur.execute("ALTER TABLE watched_repos ADD COLUMN IF NOT EXISTS source VARCHAR(32) DEFAULT 'github';")

    # 统一跨源信息流
    cur.execute("""
        CREATE TABLE IF NOT EXISTS feed_items (
            id              SERIAL PRIMARY KEY,
            source          VARCHAR(32) NOT NULL,
            source_id       VARCHAR(255) NOT NULL,
            title           VARCHAR(512) NOT NULL,
            url             VARCHAR(1024) DEFAULT '',
            description     TEXT DEFAULT '',
            description_cn  VARCHAR(1024) DEFAULT '',
            author          VARCHAR(255) DEFAULT '',
            published_at    TIMESTAMP,
            fetched_at      TIMESTAMP DEFAULT NOW(),
            score           FLOAT DEFAULT 0,
            metadata        JSONB DEFAULT '{}',
            UNIQUE(source, source_id)
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_feed_items_source ON feed_items(source);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_feed_items_published ON feed_items(published_at DESC NULLS LAST);")
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_feed_items_search
            ON feed_items USING gin(to_tsvector('simple',
                coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(description_cn,'')
            ));
    """)

    # Linux.do 中文技术社区
    cur.execute("""
        CREATE TABLE IF NOT EXISTS linuxdo_topics (
            id              SERIAL PRIMARY KEY,
            topic_id        INT NOT NULL UNIQUE,
            title           VARCHAR(512) NOT NULL,
            url             VARCHAR(1024) DEFAULT '',
            category        VARCHAR(64) DEFAULT '',
            tags            TEXT[] DEFAULT '{}',
            author          VARCHAR(255) DEFAULT '',
            excerpt         TEXT DEFAULT '',
            posts_count     INT DEFAULT 0,
            views_count     INT DEFAULT 0,
            likes_count     INT DEFAULT 0,
            published_at    TIMESTAMP,
            fetched_at      TIMESTAMP DEFAULT NOW()
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_linuxdo_category ON linuxdo_topics(category);")
    cur.execute("ALTER TABLE linuxdo_topics ADD COLUMN IF NOT EXISTS topic_label VARCHAR(64) DEFAULT '';")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_linuxdo_topic_label ON linuxdo_topics(topic_label);")

    # Telegram 技术群消息
    cur.execute("""
        CREATE TABLE IF NOT EXISTS telegram_messages (
            id              SERIAL PRIMARY KEY,
            message_id      BIGINT NOT NULL,
            chat_id         VARCHAR(64) NOT NULL,
            chat_name       VARCHAR(255) DEFAULT '',
            author          VARCHAR(255) DEFAULT '',
            text            TEXT DEFAULT '',
            has_media       BOOLEAN DEFAULT FALSE,
            published_at    TIMESTAMP,
            fetched_at      TIMESTAMP DEFAULT NOW(),
            UNIQUE(chat_id, message_id)
        );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_telegram_chat ON telegram_messages(chat_id);")

    # 采集日志
    cur.execute("""
        CREATE TABLE IF NOT EXISTS crawl_log (
            id              SERIAL PRIMARY KEY,
            source          VARCHAR(32) NOT NULL,
            started_at      TIMESTAMP DEFAULT NOW(),
            finished_at     TIMESTAMP,
            items_fetched   INT DEFAULT 0,
            items_new       INT DEFAULT 0,
            status          VARCHAR(16) DEFAULT 'running',
            error_message   TEXT DEFAULT ''
        );
    """)

    conn.commit()
    cur.close()
    conn.close()


# ── 写入 ──────────────────────────────────────────

def upsert_repo(owner, name, url, description="", language="", topics=None, description_cn=None):
    """插入或更新仓库基础信息，返回 repo.id。
       description_cn 如果为 None，不覆盖已有值（保护手动标注不被爬虫覆盖）"""
    conn = get_conn()
    cur = conn.cursor()

    # 如果没传 description_cn，保持数据库里已有的值
    if description_cn is None:
        cur.execute("""
            INSERT INTO repos (owner, name, url, description, language, topics)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (owner, name) DO UPDATE SET
                description = EXCLUDED.description,
                language    = EXCLUDED.language,
                topics      = EXCLUDED.topics,
                url         = EXCLUDED.url
            RETURNING id;
        """, (owner, name, url, description, language, topics or []))
    else:
        cur.execute("""
            INSERT INTO repos (owner, name, url, description, language, topics, description_cn)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (owner, name) DO UPDATE SET
                description = EXCLUDED.description,
                language    = EXCLUDED.language,
                topics      = EXCLUDED.topics,
                url         = EXCLUDED.url,
                description_cn = EXCLUDED.description_cn
            RETURNING id;
        """, (owner, name, url, description, language, topics or [], description_cn))
    repo_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return repo_id


def create_snapshot(time_range, language_filter=""):
    """创建一次抓取快照，返回 snapshot.id"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO snapshots (time_range, language_filter) VALUES (%s, %s) RETURNING id;",
        (time_range, language_filter),
    )
    snap_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return snap_id


def save_ranking(snapshot_id, repo_id, rank, stars, forks, stars_today):
    """写入一条排名记录"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO repo_rankings (snapshot_id, repo_id, rank, stars, forks, stars_today)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (snapshot_id, repo_id) DO UPDATE SET
            rank = EXCLUDED.rank, stars = EXCLUDED.stars,
            forks = EXCLUDED.forks, stars_today = EXCLUDED.stars_today;
    """, (snapshot_id, repo_id, rank, stars, forks, stars_today))
    conn.commit()
    cur.close()
    conn.close()


def save_engagement(snapshot_id, repo_id, **kwargs):
    """写入仓库反馈数据"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO repo_engagement
            (snapshot_id, repo_id, issues_open, issues_total, prs_open, prs_total,
             watchers, contributors, last_commit_at, releases)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (snapshot_id, repo_id) DO UPDATE SET
            issues_open = EXCLUDED.issues_open, issues_total = EXCLUDED.issues_total,
            prs_open = EXCLUDED.prs_open, prs_total = EXCLUDED.prs_total,
            watchers = EXCLUDED.watchers, contributors = EXCLUDED.contributors,
            last_commit_at = EXCLUDED.last_commit_at, releases = EXCLUDED.releases;
    """, (
        snapshot_id, repo_id,
        kwargs.get("issues_open", 0), kwargs.get("issues_total", 0),
        kwargs.get("prs_open", 0), kwargs.get("prs_total", 0),
        kwargs.get("watchers", 0), kwargs.get("contributors", 0),
        kwargs.get("last_commit_at"), kwargs.get("releases", 0),
    ))
    conn.commit()
    cur.close()
    conn.close()


# ── 查询 ──────────────────────────────────────────

def get_snapshot_dates():
    """返回所有快照日期（YYYY-MM-DD），用于日期选择器"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT DISTINCT crawled_at::date AS d
        FROM snapshots
        ORDER BY d DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [r[0].strftime("%Y-%m-%d") for r in rows]


def get_top(snapshot_id=None, limit=50, language_filter=None, topic=None, date=None):
    """获取排名列表。默认取最近一次快照。date 为 'YYYY-MM-DD' 时取该日最新快照。"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    if date:
        cur.execute("""
            SELECT id FROM snapshots
            WHERE crawled_at::date = %s::date
            ORDER BY crawled_at DESC LIMIT 1;
        """, (date,))
        row = cur.fetchone()
        if not row:
            cur.close(); conn.close(); return []
        snapshot_id = row["id"]
    elif snapshot_id is None:
        cur.execute("SELECT id FROM snapshots ORDER BY crawled_at DESC LIMIT 1;")
        row = cur.fetchone()
        if not row:
            cur.close(); conn.close(); return []
        snapshot_id = row["id"]

    query = """
        SELECT r.owner, r.name, r.url, r.description, r.description_cn, r.language, r.topics,
               rr.rank, rr.stars, rr.forks, rr.stars_today
        FROM repo_rankings rr
        JOIN repos r ON r.id = rr.repo_id
        WHERE rr.snapshot_id = %s
    """
    params = [snapshot_id]

    if language_filter:
        query += " AND r.language = %s"
        params.append(language_filter)
    if topic:
        query += " AND %s = ANY(r.topics)"
        params.append(topic)

    query += " ORDER BY rr.rank LIMIT %s;"
    params.append(limit)

    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_history(owner, name):
    """获取一个仓库的 Star + 排名历史"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT s.crawled_at, s.time_range, rr.rank, rr.stars, rr.forks, rr.stars_today
        FROM repo_rankings rr
        JOIN snapshots s ON s.id = rr.snapshot_id
        JOIN repos r ON r.id = rr.repo_id
        WHERE r.owner = %s AND r.name = %s
        ORDER BY s.crawled_at DESC;
    """, (owner, name))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_detail(owner, name):
    """获取仓库最新反馈数据 + 排名"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT r.owner, r.name, r.url, r.description, r.description_cn, r.language, r.topics, r.first_seen,
               re.issues_open, re.issues_total, re.prs_open, re.prs_total,
               re.watchers, re.contributors, re.last_commit_at, re.releases,
               rr.stars, rr.forks, rr.rank
        FROM repos r
        LEFT JOIN LATERAL (
            SELECT * FROM repo_engagement WHERE repo_id = r.id ORDER BY id DESC LIMIT 1
        ) re ON true
        LEFT JOIN LATERAL (
            SELECT * FROM repo_rankings WHERE repo_id = r.id ORDER BY id DESC LIMIT 1
        ) rr ON true
        WHERE r.owner = %s AND r.name = %s;
    """, (owner, name))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else None


def get_newcomers(limit=20):
    """获取最近一周首次上榜的项目"""
    week_ago = datetime.now() - timedelta(days=7)
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT r.owner, r.name, r.url, r.description, r.description_cn, r.language,
               rr.stars, rr.stars_today, rr.rank
        FROM repos r
        JOIN repo_rankings rr ON rr.repo_id = r.id
        JOIN snapshots s ON s.id = rr.snapshot_id
        WHERE r.first_seen >= %s
          AND s.id = (SELECT MAX(id) FROM snapshots)
        ORDER BY rr.stars_today DESC NULLS LAST
        LIMIT %s;
    """, (week_ago, limit))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_available_languages():
    """返回最新快照中各语言及其项目数，按数量降序，用于动态筛选标签"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT r.language, COUNT(*) AS cnt
        FROM repo_rankings rr
        JOIN repos r ON r.id = rr.repo_id
        WHERE rr.snapshot_id = (SELECT MAX(id) FROM snapshots)
          AND r.language <> ''
        GROUP BY r.language
        ORDER BY cnt DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_summary_stats():
    """返回首页 hero 统计栏数据"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT
            COUNT(*) AS total_repos,
            COUNT(*) FILTER (WHERE rr.stars_today > 0) AS trending_today,
            (SELECT r2.language FROM repo_rankings rr2 JOIN repos r2 ON r2.id = rr2.repo_id
             WHERE rr2.snapshot_id = (SELECT MAX(id) FROM snapshots) AND r2.language <> ''
             GROUP BY r2.language ORDER BY COUNT(*) DESC LIMIT 1) AS top_language,
            (SELECT MAX(crawled_at) FROM snapshots) AS last_crawl
        FROM repo_rankings rr
        JOIN repos r ON r.id = rr.repo_id
        WHERE rr.snapshot_id = (SELECT MAX(id) FROM snapshots);
    """)
    row = cur.fetchone()
    cur.close()
    conn.close()
    return dict(row) if row else {}


def get_latest_snapshot_time():
    """最近一次抓取的时间"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT MAX(crawled_at) FROM snapshots;")
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None


# ── 关注 ──────────────────────────────────────────

def add_watch(owner, name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id FROM repos WHERE owner=%s AND name=%s;", (owner, name))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        raise ValueError(f"仓库 {owner}/{name} 不存在，请先 crawl 一次")
    cur.execute(
        "INSERT INTO watched_repos (repo_id) VALUES (%s) ON CONFLICT DO NOTHING;",
        (row[0],),
    )
    conn.commit()
    cur.close()
    conn.close()


def remove_watch(owner, name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM watched_repos WHERE repo_id = (SELECT id FROM repos WHERE owner=%s AND name=%s);",
        (owner, name),
    )
    conn.commit()
    cur.close()
    conn.close()


def get_watched():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT r.owner, r.name, r.url, r.description_cn, w.added_at
        FROM watched_repos w JOIN repos r ON r.id = w.repo_id
        ORDER BY w.added_at DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


# ── 标注 ──────────────────────────────────────────

def annotate_repo(owner, name, description_cn):
    """给仓库添加中文描述。description_cn 为空字符串则清空标注。"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE repos SET description_cn = %s WHERE owner = %s AND name = %s RETURNING id;",
        (description_cn, owner, name),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not row:
        raise ValueError(f"仓库 {owner}/{name} 不存在，请先 crawl 一次")
    return row[0]


# ── 统一 Feed ──────────────────────────────────────

def upsert_feed_item(source, source_id, title, url="", description="", author="",
                     published_at=None, metadata=None):
    """插入或更新统一 feed 条目，返回 id"""
    import json as _json
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO feed_items (source, source_id, title, url, description, author, published_at, metadata)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source, source_id) DO UPDATE SET
            title       = EXCLUDED.title,
            url         = EXCLUDED.url,
            description = EXCLUDED.description,
            author      = EXCLUDED.author,
            published_at = COALESCE(EXCLUDED.published_at, feed_items.published_at),
            metadata    = EXCLUDED.metadata
        RETURNING id;
    """, (source, str(source_id), title, url, description, author, published_at,
          _json.dumps(metadata or {}, ensure_ascii=False)))
    fid = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return fid


def get_feed(source=None, limit=50, offset=0, date=None):
    """获取统一信息流，按 published_at 倒序。date='YYYY-MM-DD' 筛选某一天。"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    params = []
    where = []
    if source:
        where.append("source = %s")
        params.append(source)
    if date:
        where.append("published_at::date = %s::date")
        params.append(date)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    query = f"""
        SELECT * FROM feed_items
        {where_clause}
        ORDER BY published_at DESC NULLS LAST, fetched_at DESC
        LIMIT %s OFFSET %s;
    """
    params.extend([limit, offset])
    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def search_feed(query, source=None, limit=50):
    """跨源全文检索，ILIKE 匹配 title + description"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    pattern = f"%{query}%"
    if source:
        cur.execute("""
            SELECT *, ts_rank(to_tsvector('simple',
                coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(description_cn,'')
            ), plainto_tsquery('simple', %s)) AS rank
            FROM feed_items
            WHERE source = %s AND (
                title ILIKE %s OR description ILIKE %s OR description_cn ILIKE %s
            )
            ORDER BY rank DESC, published_at DESC NULLS LAST
            LIMIT %s;
        """, (query, source, pattern, pattern, pattern, limit))
    else:
        cur.execute("""
            SELECT *, ts_rank(to_tsvector('simple',
                coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(description_cn,'')
            ), plainto_tsquery('simple', %s)) AS rank
            FROM feed_items
            WHERE title ILIKE %s OR description ILIKE %s OR description_cn ILIKE %s
            ORDER BY rank DESC, published_at DESC NULLS LAST
            LIMIT %s;
        """, (query, pattern, pattern, pattern, limit))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_feed_stats():
    """返回各源条目数量统计"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT source, COUNT(*) AS cnt, MAX(fetched_at) AS last_fetch
        FROM feed_items
        GROUP BY source
        ORDER BY cnt DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


# ── 采集日志 ────────────────────────────────────────

def insert_crawl_log(source, started_at, items_fetched=0, items_new=0, status="running",
                     error_message=None):
    """创建采集日志记录，返回 log_id"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO crawl_log (source, started_at, items_fetched, items_new, status, error_message)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id;
    """, (source, started_at, items_fetched, items_new, status, error_message))
    log_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return log_id


def update_crawl_log(log_id, finished_at=None, items_fetched=None, items_new=None,
                     status=None, error_message=None):
    """更新采集日志"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE crawl_log SET
            finished_at   = COALESCE(%s, finished_at),
            items_fetched = COALESCE(%s, items_fetched),
            items_new     = COALESCE(%s, items_new),
            status        = COALESCE(%s, status),
            error_message = COALESCE(%s, error_message)
        WHERE id = %s;
    """, (finished_at, items_fetched, items_new, status, error_message, log_id))
    conn.commit()
    cur.close()
    conn.close()


def get_last_crawl(source):
    """获取某源最后一次成功采集的时间"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT MAX(finished_at) FROM crawl_log
        WHERE source = %s AND status = 'success';
    """, (source,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None


# ── Linux.do ────────────────────────────────────────

def upsert_linuxdo_topic(topic_id, title, url="", category="", topic_label="",
                         tags=None, author="", excerpt="", posts_count=0,
                         views_count=0, likes_count=0, published_at=None):
    """插入或更新 Linux.do 话题"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO linuxdo_topics (topic_id, title, url, category, topic_label, tags, author, excerpt,
                                    posts_count, views_count, likes_count, published_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (topic_id) DO UPDATE SET
            title       = EXCLUDED.title,
            category    = EXCLUDED.category,
            topic_label = EXCLUDED.topic_label,
            tags        = EXCLUDED.tags,
            posts_count = EXCLUDED.posts_count,
            views_count = EXCLUDED.views_count,
            likes_count = EXCLUDED.likes_count
        RETURNING id;
    """, (topic_id, title, url, category, topic_label, tags or [], author, excerpt,
          posts_count, views_count, likes_count, published_at))
    tid = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return tid


def get_linuxdo_categories():
    """获取 Linux.do 所有分类标签及数量（按 topic_label 分组）"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT topic_label AS category, COUNT(*) AS cnt
        FROM linuxdo_topics
        GROUP BY topic_label
        ORDER BY cnt DESC;
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


def get_linuxdo_topics(category=None, limit=50, offset=0):
    """获取 Linux.do 话题列表，按 topic_label 筛选"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    if category:
        cur.execute("""
            SELECT * FROM linuxdo_topics
            WHERE topic_label = %s
            ORDER BY published_at DESC NULLS LAST
            LIMIT %s OFFSET %s;
        """, (category, limit, offset))
    else:
        cur.execute("""
            SELECT * FROM linuxdo_topics
            ORDER BY published_at DESC NULLS LAST
            LIMIT %s OFFSET %s;
        """, (limit, offset))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


# ── Telegram ────────────────────────────────────────

def upsert_telegram_message(message_id, chat_id, chat_name="", author="", text="",
                            has_media=False, published_at=None):
    """插入或更新 Telegram 消息"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO telegram_messages (message_id, chat_id, chat_name, author, text, has_media, published_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (chat_id, message_id) DO UPDATE SET
            text      = EXCLUDED.text,
            has_media = EXCLUDED.has_media
        RETURNING id;
    """, (message_id, str(chat_id), chat_name, author, text, has_media, published_at))
    mid = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return mid


def get_telegram_messages(chat_id=None, limit=50, offset=0):
    """获取 Telegram 消息列表"""
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    if chat_id:
        cur.execute("""
            SELECT * FROM telegram_messages
            WHERE chat_id = %s
            ORDER BY published_at DESC NULLS LAST
            LIMIT %s OFFSET %s;
        """, (str(chat_id), limit, offset))
    else:
        cur.execute("""
            SELECT * FROM telegram_messages
            ORDER BY published_at DESC NULLS LAST
            LIMIT %s OFFSET %s;
        """, (limit, offset))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [dict(r) for r in rows]


