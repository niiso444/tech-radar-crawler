# ============================================================
# GitHub Trending 爬虫 —— 获取 GitHub 热门项目
# 跑一次就能得到 Trending 上的热门仓库列表
# ============================================================

import requests
from bs4 import BeautifulSoup
import json
import csv
import os
import time

# ============================================================
# 第一部分：准备工作
# ============================================================

# 确保 data 文件夹存在
os.makedirs("data", exist_ok=True)

# headers 伪装成浏览器 —— GitHub 会检查你是不是真人
# 如果不加这一行，GitHub 会返回 403（拒绝访问）
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


# ============================================================
# 第二部分：安全爬取函数（复用基础教程里的思路）
# ============================================================
def 安全爬取(url, timeout=15):
    """带错误处理的请求函数，出问题不会崩溃"""
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        response.raise_for_status()
        return response
    except requests.exceptions.Timeout:
        print(f"  [超时] {url} - 等了 {timeout} 秒没回应")
    except requests.exceptions.HTTPError as e:
        print(f"  [HTTP错误] {url} - 状态码: {e.response.status_code}")
    except Exception as e:
        print(f"  [错误] {url} - {e}")
    return None


# ============================================================
# 第三部分：解析 GitHub Trending 页面
# ============================================================
def 爬取Trending(语言=None, 时间范围="daily"):
    """
    爬取 GitHub Trending 页面

    参数:
        语言: 编程语言筛选，如 "python", "javascript", "" 或不传 = 所有语言
        时间范围: "daily"(今日), "weekly"(本周), "monthly"(本月)

    返回:
        仓库列表，每个仓库是一个字典
    """
    # 拼接 URL
    base_url = "https://github.com/trending"
    if 语言:
        url = f"{base_url}/{语言}?since={时间范围}"
    else:
        url = f"{base_url}?since={时间范围}"

    print(f"正在爬取: {url}")

    response = 安全爬取(url)
    if response is None:
        return []

    soup = BeautifulSoup(response.text, "html.parser")

    # GitHub Trending 页面结构（2024-2026）:
    # 每个仓库都是一个 <article class="Box-row"> 元素
    repos = soup.find_all("article", class_="Box-row")
    print(f"  找到 {len(repos)} 个仓库")

    result = []

    for i, repo in enumerate(repos):
        try:
            # --- 1. 提取仓库名称和作者 ---
            # 结构: <h2> -> <a href="/作者/仓库名">
            h2 = repo.find("h2", class_="h3 lh-condensed")
            if not h2:
                continue
            link = h2.find("a")
            if not link:
                continue

            # href 长这样: "/作者名/仓库名"
            href = link.get("href", "").strip()
            # 去掉前后的 / 然后按 / 分割: ["作者名", "仓库名"]
            parts = href.strip("/").split("/")
            if len(parts) >= 2:
                author = parts[0]
                repo_name = parts[1]
            else:
                author = "未知"
                repo_name = "未知"

            # 去掉仓库名里的前后空格和换行
            repo_name = repo_name.strip()
            repo_url = f"https://github.com{href}"

            # --- 2. 提取描述 ---
            desc_elem = repo.find("p", class_="col-9 color-fg-muted my-1 pr-4")
            description = desc_elem.text.strip() if desc_elem else "（无描述）"

            # --- 3. 提取编程语言 ---
            lang_elem = repo.find("span", itemprop="programmingLanguage")
            language = lang_elem.text.strip() if lang_elem else "未知"

            # --- 4. 提取 Star 数 ---
            # Star 和 Fork 都在 class="d-inline-block float-sm-right" 的链接里
            stars_elem = repo.find("a", href=lambda h: h and "/stargazers" in h)
            stars = 0
            if stars_elem:
                stars_text = stars_elem.text.strip()
                # 提取数字，处理 "1,234" 或 "12.5k" 这样的格式
                stars = 解析数字(stars_text)

            # --- 5. 提取 Fork 数 ---
            forks_elem = repo.find("a", href=lambda h: h and "/forks" in h)
            forks = 0
            if forks_elem:
                forks_text = forks_elem.text.strip()
                forks = 解析数字(forks_text)

            # --- 6. 提取今日新增 Star ---
            today_elem = repo.find("span", class_="d-inline-block float-sm-right")
            stars_today_text = ""
            if today_elem:
                stars_today_text = today_elem.text.strip()
            stars_today = 解析数字(stars_today_text) if stars_today_text else 0

            # 打包成一个字典
            repo_data = {
                "排名": i + 1,
                "项目": f"{author}/{repo_name}",
                "作者": author,
                "仓库名": repo_name,
                "描述": description,
                "语言": language,
                "Star数": stars,
                "Fork数": forks,
                "今日新增Star": stars_today,
                "URL": repo_url,
            }

            result.append(repo_data)

        except Exception as e:
            print(f"  [警告] 解析第 {i+1} 个仓库时出错: {e}")
            continue

    return result


def 解析数字(text):
    """
    把 "1,234" 或 "12.5k" 转成真正的数字
    "1,234" -> 1234
    "12.5k" -> 12500
    "1.2k"  -> 1200
    """
    text = text.strip().replace(",", "")
    if not text:
        return 0

    # 处理带 k 的简写: 1k = 1000, 1.5k = 1500
    if text.lower().endswith("k"):
        try:
            num = float(text[:-1])
            return int(num * 1000)
        except ValueError:
            return 0

    try:
        return int(text)
    except ValueError:
        return 0


# ============================================================
# 第四部分：保存数据
# ============================================================
def 保存为JSON(data, filename):
    """保存为 JSON 格式 —— 程序间交换数据最方便"""
    path = f"data/{filename}"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  已保存 JSON: {path}")


def 保存为CSV(data, filename):
    """保存为 CSV 格式 —— 可以用 Excel 打开"""
    if not data:
        return
    path = f"data/{filename}"
    # 拿到所有字段名
    fieldnames = list(data[0].keys())
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
    print(f"  已保存 CSV: {path}（可用 Excel 打开）")


def 保存为TXT(data, filename):
    """保存为 TXT —— 人直接阅读"""
    path = f"data/{filename}"
    with open(path, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("GitHub Trending 热门项目\n")
        f.write("=" * 60 + "\n\n")
        for repo in data:
            f.write(f"#{repo['排名']}  {repo['项目']}\n")
            f.write(f"    语言: {repo['语言']}\n")
            f.write(f"    Star: {repo['Star数']:,}  |  Fork: {repo['Fork数']:,}")
            if repo['今日新增Star']:
                f.write(f"  |  今日 +{repo['今日新增Star']:,}")
            f.write(f"\n    描述: {repo['描述']}\n")
            f.write(f"    链接: {repo['URL']}\n")
            f.write("\n")
    print(f"  已保存 TXT: {path}")


# ============================================================
# 第五部分：主程序 —— 真正跑起来
# ============================================================
if __name__ == "__main__":
    print("=" * 50)
    print("GitHub Trending 爬虫")
    print("=" * 50)
    print()

    all_repos = []

    # ---- 配置：改这里来控制爬什么 ----
    # 语言: ""  = 所有语言,  "python" = 只看Python,  "javascript" = 只看JS
    # 也支持: go, rust, java, c++, typescript, etc.
    语言列表 = ["", "python"]  # 爬所有语言 + Python

    # 时间: "daily" = 今日, "weekly" = 本周, "monthly" = 本月
    时间 = "daily"
    # ---------------------------------

    for 语言 in 语言列表:
        lang_label = 语言 if 语言 else "全部语言"
        print(f"\n--- {lang_label} Trending ({时间}) ---")

        repos = 爬取Trending(语言=语言 if 语言 else None, 时间范围=时间)

        # 给每条数据加个标签，方便区分
        for r in repos:
            r["分类"] = lang_label

        all_repos.extend(repos)

        # 休息一下，别太频繁访问，礼貌爬虫
        if 语言 != 语言列表[-1]:
            print("  (休息 2 秒，别太快...)")
            time.sleep(2)

    print(f"\n总共爬取 {len(all_repos)} 个仓库\n")

    # 去重：同一个 URL 只保留一个
    seen = set()
    unique_repos = []
    for r in all_repos:
        if r["URL"] not in seen:
            seen.add(r["URL"])
            unique_repos.append(r)
    print(f"去重后: {len(unique_repos)} 个仓库")

    # 按 Star 数排序
    unique_repos.sort(key=lambda x: x["Star数"], reverse=True)

    # 重新排名
    for i, r in enumerate(unique_repos):
        r["排名"] = i + 1

    # 保存为三种格式
    print("\n--- 保存结果 ---")
    保存为JSON(unique_repos, "github_trending.json")
    保存为CSV(unique_repos, "github_trending.csv")
    保存为TXT(unique_repos, "github_trending.txt")

    # 打印摘要到屏幕
    print("\n--- 热门 Top 10 ---")
    for r in unique_repos[:10]:
        # 注意：Windows 中文终端用 GBK 编码，不能输出 emoji，用 "Star:" 代替
        print(f"  #{r['排名']} {r['项目']:<35s} Star:{r['Star数']:>10,}  [{r['语言']}]")

    print("\n搞定！打开 data/ 文件夹查看结果。")
