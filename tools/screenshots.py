"""一条命令生成 README 用的全部截图（演示数据，1360x900，浅色 + 一张深色）。

    pip install playwright        # 只有开发的人需要，不写进 requirements.txt
    python tools/screenshots.py

每加一个页面，就在 SHOTS 里加一行。截完一定要自己打开图片看一眼：
很多界面问题（挤在边上、文字重叠、空白太多）只有在放了像样的数据以后才看得出来。
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _demo  # noqa: E402

PORT = 8770 + 31
OUT = _demo.ROOT / "docs" / "screenshots"
# (文件名, 地址, 等哪个元素出现, 浅色还是深色, 用什么数据：demo = 演示数据，empty = 全新安装的样子)
SHOTS = [
    ("start.png", "#/start", ".ob-step", "light", "empty"),   # 新手引导：新用户第一眼看到的页面
    ("home-empty.png", "#/home", ".empty-state", "light", "empty"),
    ("home.png", "#/home", ".tcard", "light", "demo"),
    ("topic-script.png", "#/topic/1", ".stage-card", "light", "demo"),
    ("topic-dispatch.png", "#/topic/2", ".stage-card", "light", "demo"),
    ("topic-record.png", "#/topic/3", ".stage-card", "light", "demo"),
    ("topic-idea.png", "#/topic/4", ".stage-card", "light", "demo"),
    ("topic-interview.png", "#/topic/13", ".qa", "light", "demo"),
    ("topic-critic.png", "#/topic/14", ".cr-item", "light", "demo"),
    ("topic-publish.png", "#/topic/5", ".stage-card", "light", "demo"),
    ("topic-problem.png", "#/topic/6", ".stage-card", "light", "demo"),
    ("topic-done.png", "#/topic/8", ".stage-card", "light", "demo"),
    ("settings.png", "#/settings", "#updateCard", "light", "demo"),
    ("home-dark.png", "#/home", ".tcard", "dark", "demo"),
    ("topic-dark.png", "#/topic/1", ".stage-card", "dark", "demo"),
    ("topic-critic-dark.png", "#/topic/14", ".cr-item", "dark", "demo"),
    ("home-narrow.png", "#/home", ".tcard", "light", "demo"),
    ("topic-narrow.png", "#/topic/3", ".stage-card", "light", "demo"),
]

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    raise SystemExit("先运行：pip install playwright")

demo = _demo.use_temp_data("shots-")
subprocess.run([sys.executable, str(Path(__file__).with_name("seed_demo.py")), str(demo)], check=True)
empty = _demo.use_temp_data("shots-empty-")
import os
os.environ["KOUBO_STUDIO_MEDIA"] = str(demo / "media")   # 视频文件夹也用临时的，不碰 D 盘
os.environ["KOUBO_STUDIO_NO_OPEN"] = "1"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    try:
        browser = p.chromium.launch(channel="msedge" if sys.platform == "win32" else "chrome")
    except Exception:
        browser = p.chromium.launch()  # 没有 Edge / Chrome：先运行 playwright install chromium
    for kind, folder in (("empty", empty), ("demo", demo)):
        with _demo.Server(PORT, folder):
            for name, hash_, wait_for, scheme, data in SHOTS:
                if data != kind:
                    continue
                page = browser.new_page(viewport={"width": 420 if "narrow" in name else 1360, "height": 900}, device_scale_factor=1, color_scheme=scheme)
                page.goto(f"http://127.0.0.1:{PORT}/{hash_}")
                page.wait_for_selector(wait_for)
                page.wait_for_timeout(800)   # 等进场动画播完
                page.screenshot(path=str(OUT / name), full_page="topic" in name or "narrow" in name or "settings" in name)
                page.close()
                print("截好了", OUT / name)
    browser.close()
