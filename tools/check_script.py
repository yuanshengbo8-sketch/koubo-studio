"""检查脚本的逐段选择题：改字、选一个、自动跳下一段、全选完才能确认。用临时数据。

    python tools/check_script.py
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _demo  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

PORT = 8770 + 33
demo = _demo.use_temp_data("script-")
os.environ["KOUBO_STUDIO_MEDIA"] = str(demo / "media")
subprocess.run([sys.executable, str(Path(__file__).with_name("seed_demo.py")), str(demo)], check=True, stdout=subprocess.DEVNULL)
fails = []


def check(name, ok, detail=""):
    print(("  通过  " if ok else "  没过  ") + name + (f"  （{detail}）" if detail and not ok else ""))
    if not ok:
        fails.append(name)


with _demo.Server(PORT, demo), sync_playwright() as p:
    try:
        browser = p.chromium.launch(channel="msedge" if sys.platform == "win32" else "chrome")
    except Exception:
        browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1360, "height": 900})
    page.goto(f"http://127.0.0.1:{PORT}/#/topic/1")
    page.wait_for_selector("#chooser .opt")
    title = lambda: page.locator("#chooser h2").inner_text()
    check("打开就停在第一段没选的", "第 2 段" in title(), title())
    check("这一段有三个写法，每个都能改字", page.locator("#chooser textarea[data-opt]").count() == 3)
    page.fill("[data-opt='1']", "我自己改的第二段")
    page.click("[data-do=pick][data-k='1']")
    page.wait_for_function("document.querySelector('#chooser h2').innerText.includes('互动引导')")
    check("选完自动跳到下一段", "互动引导" in title(), title())
    page.click("[data-do=pick][data-k='0']")
    page.wait_for_function("document.querySelector('#chooser h2').innerText.includes('收尾')")
    t = _demo.call(PORT, "/api/topics/1")
    check("改的字和选择都存下了", t["script_parts"]["parts"][2]["pick"] == 1 and t["script_parts"]["parts"][2]["options"][1]["text"] == "我自己改的第二段")
    page.click("[data-do=pick][data-k='0']")
    page.wait_for_selector(".sumrow")
    check("全选完跳到全文", "都选好了" in title(), title())
    check("全文里是我改过的那句", "我自己改的第二段" in page.locator("#chooser").inner_text())
    page.screenshot(path=str(_demo.ROOT / "docs" / "screenshots" / "topic-script-all.png"), full_page=True)
    page.locator(".sumrow [data-do=goto]").first.click()
    page.wait_for_selector("#chooser .opt.picked")
    check("点「改」能回到那一段，之前选的有标记", "开头" in title() and page.locator(".opt.picked").count() == 1, title())
    page.fill("[data-opt='0']", "换了一个开头")
    page.click(".pdots .sum")
    page.wait_for_selector(".sumrow")
    check("改了字不点选、直接看全文，字也存了", "换了一个开头" in page.locator("#chooser").inner_text())
    page.click("[data-do=approve_script]")
    page.wait_for_selector(".drop")
    t = _demo.call(PORT, "/api/topics/1")
    check("确认后进入录制，脚本是选出来的那一版", t["stage"] == "record" and "换了一个开头" in t["script"] and "我自己改的第二段" in t["script"])
    browser.close()

print()
if fails:
    print(f"有 {len(fails)} 项没过：" + "、".join(fails))
    sys.exit(1)
print("全部通过")
