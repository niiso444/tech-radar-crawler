# ============================================================
# 爬虫基础教程 —— 从零开始抓取网页数据
# 跑一遍这个文件，每个部分都会教你一个核心概念
# ============================================================

import requests
from bs4 import BeautifulSoup
import json
import os

# ============================================================
# 第一部分：HTTP 请求 —— 把网页"下载"到你的电脑
# ============================================================
print("=" * 50)
print("第一部分：发送 HTTP 请求")
print("=" * 50)

# requests.get() 就像你在浏览器地址栏输入网址然后回车
# 不同的是，你拿到的不是"画面"，而是网页的"源代码"
url = "https://books.toscrape.com"
response = requests.get(url)

# 状态码：200 = 成功，404 = 页面不存在，403 = 被拒绝
# 就像快递：200 = 签收成功，404 = 查无此人，403 = 拒收
print(f"状态码: {response.status_code}")

# response.text 就是网页的 HTML 源代码
# HTML 翻译：网页的骨架，就像一栋房子的钢筋结构
# 你现在看到的是 100 多行的"钢筋"，我们来学怎么提取有用的东西
print(f"网页源代码长度: {len(response.text)} 个字符")
print(f"前 200 个字符预览:\n{response.text[:200]}")
print()

input(">>> 按回车继续到第二部分...")

# ============================================================
# 第二部分：解析 HTML —— 从"钢筋"里找到你想要的东西
# ============================================================
print("\n" + "=" * 50)
print("第二部分：用 BeautifulSoup 解析 HTML")
print("=" * 50)

# BeautifulSoup 翻译：一把"理解 HTML 结构"的瑞士军刀
# 把它想象成：你给它一堆乱糟糟的钢筋，它帮你画出结构图
soup = BeautifulSoup(response.text, "html.parser")

# 提取网页标题 —— <title> 标签里的内容
# soup.title = 找到第一个 <title> 标签
# .string = 拿出标签里的文字
title = soup.title.string
print(f"网页标题: {title}")

# 提取 <h1> 标题
h1 = soup.find("h1")
if h1:
    print(f"页面主标题: {h1.text.strip()}")

# 找所有 <a> 标签（链接）
# soup.find_all("a") = 找出网页里所有的链接
all_links = soup.find_all("a")
print(f"\n这个页面一共有 {len(all_links)} 个链接")

print()

input(">>> 按回车继续到第三部分...")

# ============================================================
# 第三部分：提取所有链接 —— 爬虫的"眼睛"
# ============================================================
print("\n" + "=" * 50)
print("第三部分：提取所有链接")
print("=" * 50)

# 遍历前 10 个链接，看看每个链接里有什么信息
# 一个 <a> 标签通常长这样：
# <a href="https://example.com" title="点我">链接文字</a>
for i, link in enumerate(all_links[:10]):
    # .get("href") = 拿出 href 属性的值（即网址）
    href = link.get("href")
    # .text.strip() = 拿出链接文字，去掉多余空格
    text = link.text.strip()
    if href and text:  # 只显示有网址也有文字的链接
        print(f"  {i+1}. {text}")
        print(f"     链接: {href}")

print()

input(">>> 按回车继续到第四部分...")

# ============================================================
# 第四部分：提取结构化数据 —— 这才是真正有用的
# ============================================================
print("\n" + "=" * 50)
print("第四部分：提取书籍信息（结构化数据）")
print("=" * 50)

# 网页里每个商品/文章都是一个"块"，结构都一样
# 我们找到"书的容器"，再从每个容器里提取书名、价格
# 翻译人话：就像你去超市，每个商品都有标签，标签上都有价格和名字

books = soup.find_all("article", class_="product_pod")
print(f"找到 {len(books)} 本书\n")

book_list = []  # 用列表存所有书的信息

for i, book in enumerate(books[:5]):  # 先看前 5 本
    # 从每个"容器"里找书名（在 <h3> -> <a> 的 title 属性里）
    title_elem = book.find("h3").find("a")
    name = title_elem.get("title")

    # 找价格（在 class="price_color" 的 <p> 标签里）
    price_elem = book.find("p", class_="price_color")
    price = price_elem.text if price_elem else "未知"

    # 找是否有货（在 class="instock availability" 的 <p> 标签里）
    stock_elem = book.find("p", class_="instock availability")
    stock = stock_elem.text.strip() if stock_elem else "未知"

    print(f"  {i+1}. 《{name}》")
    print(f"     价格: {price}")
    print(f"     库存: {stock}")

    # 存起来
    book_list.append({
        "书名": name,
        "价格": price,
        "库存": stock
    })

print()

input(">>> 按回车继续到第五部分...")

# ============================================================
# 第五部分：保存数据 —— 爬了不能白爬
# ============================================================
print("\n" + "=" * 50)
print("第五部分：把数据保存到文件")
print("=" * 50)

# 确保 data 文件夹存在
os.makedirs("data", exist_ok=True)

# 5.1 保存为 JSON（程序间交换数据最常用）
json_path = "data/books.json"
with open(json_path, "w", encoding="utf-8") as f:
    json.dump(book_list, f, ensure_ascii=False, indent=2)
print(f"已保存为 JSON: {json_path}")

# 5.2 保存为 TXT（人直接看）
txt_path = "data/books.txt"
with open(txt_path, "w", encoding="utf-8") as f:
    f.write("爬取结果 - books.toscrape.com\n")
    f.write("=" * 40 + "\n\n")
    for i, book in enumerate(book_list):
        f.write(f"{i+1}. 《{book['书名']}》\n")
        f.write(f"   价格: {book['价格']}\n")
        f.write(f"   库存: {book['库存']}\n\n")
print(f"已保存为 TXT: {txt_path}")

print()

input(">>> 按回车继续到第六部分...")

# ============================================================
# 第六部分：错误处理 —— 网络不是 100% 可靠的
# ============================================================
print("\n" + "=" * 50)
print("第六部分：错误处理（很重要！）")
print("=" * 50)


def 安全爬取(url, timeout=10):
    """
    翻译：给 requests.get 穿上防弹衣
    - 网络超时？不会卡死
    - 网站拒绝？不会崩溃
    - URL 写错了？不会报错退出
    出任何问题都会返回 None，调用方判断一下就行
    """
    try:
        # headers 翻译：伪装成浏览器，不然有些网站会拒绝你
        # 就像你进小区，穿个"快递员"马甲比穿"陌生人"更容易进
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0.0.0 Safari/537.36"
        }
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()  # 不是 200 就抛异常
        return response
    except requests.exceptions.Timeout:
        print(f"[超时] {url} - 等了 {timeout} 秒没回应，可能网络慢或网站挂了")
    except requests.exceptions.ConnectionError:
        print(f"[连接失败] {url} - DNS 解析失败或网站根本不存在")
    except requests.exceptions.HTTPError as e:
        print(f"[HTTP错误] {url} - {e}")
    except Exception as e:
        print(f"[未知错误] {url} - {e}")
    return None


# 测试一下安全爬取
print("测试正常网址:")
result = 安全爬取("https://books.toscrape.com")
if result:
    print(f"  成功! 状态码: {result.status_code}")

print("\n测试不存在的网址:")
result = 安全爬取("https://this-website-does-not-exist-12345.com", timeout=3)
if result is None:
    print("  正确处理了错误，程序没有崩溃")

print()

input(">>> 按回车继续到第七部分...")

# ============================================================
# 第七部分：分页 —— 不止爬一页
# ============================================================
print("\n" + "=" * 50)
print("第七部分：翻页爬取")
print("=" * 50)


def 爬取一页书籍(url):
    """爬取单页的所有书籍，返回列表"""
    response = 安全爬取(url)
    if response is None:
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    books = soup.find_all("article", class_="product_pod")
    result = []

    for book in books:
        title_elem = book.find("h3").find("a")
        name = title_elem.get("title")

        price_elem = book.find("p", class_="price_color")
        price = price_elem.text if price_elem else "未知"

        result.append({"书名": name, "价格": price})

    return result


# 爬取前 3 页
print("正在爬取第 1/2/3 页...")
all_books = []

for page_num in range(1, 4):
    # 翻页 URL 规律：
    # 首页 = .../index.html
    # 第二页 = .../catalogue/page-2.html
    if page_num == 1:
        url = "https://books.toscrape.com/index.html"
    else:
        url = f"https://books.toscrape.com/catalogue/page-{page_num}.html"

    page_books = 爬取一页书籍(url)
    all_books.extend(page_books)
    print(f"  第 {page_num} 页: 获取 {len(page_books)} 本书")

# 保存全部
all_path = "data/all_books.json"
with open(all_path, "w", encoding="utf-8") as f:
    json.dump(all_books, f, ensure_ascii=False, indent=2)

print(f"\n总共爬取 {len(all_books)} 本书，已保存到 {all_path}")

print()
print("=" * 50)
print("教程结束！你已经学会了：")
print("  1. 发送 HTTP 请求获取网页")
print("  2. 用 BeautifulSoup 解析 HTML")
print("  3. 提取链接和结构化数据")
print("  4. 保存为 JSON/TXT 文件")
print("  5. 处理网络错误")
print("  6. 翻页爬取多页数据")
print("=" * 50)
print("\n下一步：运行 crawler_github.py 来爬取真正的资源！")
