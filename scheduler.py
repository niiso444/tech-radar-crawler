"""定时任务：按指定间隔运行所有数据源采集"""
import time
import datetime
import signal
import sys
import os
from orchestrator import crawl_all as crawl_all_sources

LOG_DIR = os.path.join(os.path.dirname(__file__), "data")
LOG_FILE = os.path.join(LOG_DIR, "crawl.log")


def log(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def crawl_once():
    log("开始多源采集...")
    try:
        results = crawl_all_sources(force=True)
        total_fetched = sum(r["fetched"] for r in results.values())
        total_new = sum(r["new"] for r in results.values())
        log(f"采集完成，共获取 {total_fetched} 条，新增 {total_new} 条")

        # 生成 GitHub 简报（保持兼容）
        try:
            from notify import build_report_md
            report = build_report_md(20)
            if report:
                report_path = os.path.join(LOG_DIR, "latest_report.md")
                with open(report_path, "w", encoding="utf-8") as f:
                    f.write(report)
                log(f"GitHub 简报已生成: {report_path}")
        except Exception as e:
            log(f"简报生成跳过: {e}")
    except Exception as e:
        log(f"采集失败: {e}")


def parse_schedule_times(spec):
    """把 '09:00,18:00' 转成 [(9,0), (18,0)]"""
    times = []
    for t in spec.split(","):
        h, m = t.strip().split(":")
        times.append((int(h), int(m)))
    return sorted(times)


def next_run_time(schedule_times):
    """计算下一个到点的运行时间。如果今天所有时间都过了，返回明天第一个。"""
    now = datetime.datetime.now()
    today = now.date()
    for h, m in schedule_times:
        candidate = datetime.datetime(today.year, today.month, today.day, h, m)
        if candidate > now:
            return candidate
    # 全都过了，取明天第一个
    tomorrow = today + datetime.timedelta(days=1)
    h, m = schedule_times[0]
    return datetime.datetime(tomorrow.year, tomorrow.month, tomorrow.day, h, m)


def main():
    print("GitHub Trending 定时采集")
    print("用法：")
    print("  python scheduler.py --once              立即采集一次")
    print("  python scheduler.py --every 6            每6小时一次")
    print("  python scheduler.py --schedule 09:00,18:00  每天指定时间")

    if "--once" in sys.argv:
        log("单次采集")
        crawl_once()
        log("完成")
        return

    # 解析间隔
    interval = None
    schedule_times = None

    if "--every" in sys.argv:
        try:
            idx = sys.argv.index("--every")
            interval = int(sys.argv[idx + 1]) * 3600
        except (ValueError, IndexError):
            print("--every 后面需要小时数，如 --every 6")
            return

    if "--schedule" in sys.argv:
        try:
            idx = sys.argv.index("--schedule")
            schedule_times = parse_schedule_times(sys.argv[idx + 1])
        except (ValueError, IndexError):
            print("--schedule 格式错误，如 --schedule 09:00,18:00")
            return

    if not interval and not schedule_times:
        print("请指定 --every 或 --schedule，或 --once")
        return

    log("守护模式启动")

    running = True

    def _stop(sig, frame):
        nonlocal running
        running = False
        log("收到退出信号...")
    signal.signal(signal.SIGINT, _stop)

    while running:
        crawl_once()
        if not running:
            break

        if schedule_times:
            next_run = next_run_time(schedule_times)
        else:
            next_run = datetime.datetime.now() + datetime.timedelta(seconds=interval)

        log(f"下次采集: {next_run.strftime('%Y-%m-%d %H:%M')}")

        while running and datetime.datetime.now() < next_run:
            time.sleep(30)

    log("已退出")


if __name__ == "__main__":
    main()
