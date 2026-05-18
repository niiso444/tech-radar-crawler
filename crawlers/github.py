"""GitHub Trending 爬虫模块"""
import re
import time
from datetime import datetime

from bs4 import BeautifulSoup

import config
from .base import BaseCrawler, _parse_number, _fetch_with_retry


class GitHubCrawler(BaseCrawler):
    source_name = "github"

    def fetch_trending(self, language=None, time_range="daily"):
        if language:
            url = f"https://github.com/trending/{language}?since={time_range}"
        else:
            url = f"https://github.com/trending?since={time_range}"

        print(f"  正在爬取: {url}")
        resp = _fetch_with_retry(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        articles = soup.find_all("article", class_="Box-row")

        results = []
        for i, article in enumerate(articles):
            try:
                h2 = article.find("h2", class_="h3 lh-condensed") or article.find("h2")
                if not h2 or not h2.find("a"):
                    continue
                href = h2.find("a").get("href", "").strip()
                parts = href.strip("/").split("/")
                if len(parts) < 2:
                    continue
                owner, name = parts[0], parts[1]

                desc_elm = article.find("p", class_="col-9")
                description = desc_elm.text.strip() if desc_elm else ""

                lang_elm = article.find("span", itemprop="programmingLanguage")
                lang = lang_elm.text.strip() if lang_elm else ""

                stars_elm = article.find("a", href=re.compile(r"/stargazers"))
                stars = _parse_number(stars_elm.text) if stars_elm else 0

                forks_elm = article.find("a", href=re.compile(r"/forks"))
                forks = _parse_number(forks_elm.text) if forks_elm else 0

                today_elm = article.find("span", class_="d-inline-block float-sm-right")
                stars_today = _parse_number(today_elm.text) if today_elm else 0

                results.append({
                    "owner": owner,
                    "name": name,
                    "url": f"https://github.com{href}",
                    "description": description,
                    "language": lang,
                    "stars": stars,
                    "forks": forks,
                    "stars_today": stars_today,
                    "rank": i + 1,
                })
            except Exception as e:
                print(f"  [跳过] 解析第 {i+1} 个仓库出错: {e}")
                continue

        print(f"  获取 {len(results)} 个仓库")
        return results

    def fetch_repo_detail(self, owner, name):
        url = f"https://github.com/{owner}/{name}"
        resp = _fetch_with_retry(url)
        if not resp:
            return {}

        soup = BeautifulSoup(resp.text, "html.parser")
        result = {}

        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc:
            content = meta_desc.get("content", "")
            if ":" in content:
                result["description"] = content.split(":", 1)[1].strip().rstrip(" - GitHub")
            else:
                result["description"] = content

        topic_elms = soup.find_all("a", class_="topic-tag")
        result["topics"] = [t.text.strip() for t in topic_elms] if topic_elms else []

        def _get_counter(label):
            elm = soup.find("span", class_="Counter", title=re.compile(label, re.I))
            if not elm:
                elm = soup.find("a", id=re.compile(label, re.I))
                if elm:
                    counter = elm.find("span", class_="Counter")
                    return _parse_number(counter.text) if counter else 0
            return _parse_number(elm.text) if elm else 0

        result["issues_total"] = _get_counter("Issue")
        result["prs_total"] = _get_counter("Pull request")

        issues_open_elm = soup.find("a", id="issues-tab")
        if issues_open_elm:
            counter = issues_open_elm.find("span", class_="Counter")
            result["issues_open"] = _parse_number(counter.text) if counter else result["issues_total"]
        else:
            result["issues_open"] = 0

        prs_open_elm = soup.find("a", id="pull-requests-tab")
        if prs_open_elm:
            counter = prs_open_elm.find("span", class_="Counter")
            result["prs_open"] = _parse_number(counter.text) if counter else result["prs_total"]
        else:
            result["prs_open"] = 0

        watchers_elm = soup.find("a", href=re.compile(r"/watchers"))
        if watchers_elm:
            strong = watchers_elm.find("strong")
            result["watchers"] = _parse_number(strong.text) if strong else _parse_number(watchers_elm.text)
        else:
            result["watchers"] = 0

        result["contributors"] = 0

        commit_elm = soup.find("relative-time")
        if commit_elm:
            result["last_commit_at"] = commit_elm.get("datetime")

        release_elm = soup.find("a", href=re.compile(r"/releases"))
        if release_elm:
            counter = release_elm.find("span", class_="Counter")
            result["releases"] = _parse_number(counter.text) if counter else 0
        else:
            result["releases"] = 0

        return result

    def crawl(self):
        import database
        database.init_db()

        languages = config.LANGUAGES
        time_ranges = config.TIME_RANGES

        total = 0
        all_repos = []

        for time_range in time_ranges:
            for lang in languages:
                lang_filter = lang if lang else ""
                label = lang or "全部语言"
                print(f"\n[{label} / {time_range}]")

                repos = self.fetch_trending(language=lang if lang else None, time_range=time_range)
                if not repos:
                    continue

                snapshot_id = database.create_snapshot(time_range, lang_filter)

                for repo in repos:
                    repo_id = database.upsert_repo(
                        owner=repo["owner"], name=repo["name"], url=repo["url"],
                        description=repo["description"], language=repo["language"],
                    )
                    database.save_ranking(
                        snapshot_id, repo_id, repo["rank"],
                        repo["stars"], repo["forks"], repo["stars_today"],
                    )
                    repo["_repo_id"] = repo_id

                    # 同步到统一 feed
                    self.sync_to_feed(
                        source_id=f"{repo['owner']}/{repo['name']}",
                        title=f"{repo['owner']}/{repo['name']}",
                        url=repo["url"],
                        description=repo["description"],
                        author=repo["owner"],
                        published_at=datetime.now(),
                        metadata={"language": repo["language"], "stars": repo["stars"],
                                   "forks": repo["forks"], "stars_today": repo["stars_today"],
                                   "time_range": time_range},
                    )

                total += len(repos)
                all_repos.extend(repos)

                if lang != languages[-1] or time_range != time_ranges[-1]:
                    time.sleep(config.REQUEST_INTERVAL)

        print(f"\n爬取 Top {config.DETAIL_PAGE_LIMIT} 项目详情页...")
        detail_repos = sorted(all_repos, key=lambda r: r["stars"], reverse=True)[:config.DETAIL_PAGE_LIMIT]

        conn = database.get_conn()
        cur = conn.cursor()
        cur.execute("SELECT MAX(id) FROM snapshots;")
        latest_snapshot_id = cur.fetchone()[0]
        cur.close()
        conn.close()

        detail_ok = 0
        detail_fail = 0
        for i, repo in enumerate(detail_repos):
            print(f"  [{i+1}/{len(detail_repos)}] {repo['owner']}/{repo['name']}")
            detail = self.fetch_repo_detail(repo["owner"], repo["name"])
            if not detail:
                detail_fail += 1
                continue
            detail_ok += 1

            database.upsert_repo(
                owner=repo["owner"], name=repo["name"], url=repo["url"],
                description=detail.pop("description", repo.get("description", "")),
                language=repo.get("language", ""),
                topics=detail.pop("topics", []),
            )

            database.save_engagement(latest_snapshot_id, repo["_repo_id"], **detail)
            time.sleep(config.REQUEST_INTERVAL)

        print(f"\n完成：采集 {total} 个仓库，详情页 {detail_ok}/{detail_ok+detail_fail} 成功")
        return total, total  # (items_fetched, items_new) — 简化处理
