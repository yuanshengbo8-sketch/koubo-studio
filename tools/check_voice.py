"""检查语音输入按钮。先查 Windows 那条路（后台按 Win + H，这里不真的按），
再用一个假的「语音识别」顶替浏览器的，查 Mac 和面板弹不出来时走的那条路：说的话有没有写进输入框并保存。

    python tools/check_voice.py

真的麦克风和真的识别服务测不了（要人说话），这里只检查按钮、写入、保存、出错提示这几步。用临时数据。
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _demo  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

PORT = 8770 + 32
demo = _demo.use_temp_data("voice-")
os.environ["KOUBO_STUDIO_NO_OPEN"] = "1"   # 不真的弹出 Windows 语音输入
os.environ["KOUBO_STUDIO_MEDIA"] = str(demo / "media")
subprocess.run([sys.executable, str(Path(__file__).with_name("seed_demo.py")), str(demo)], check=True, stdout=subprocess.DEVNULL)

FAKE = """
window.__mode = 'ok';
class FakeSR {
  start() {
    setTimeout(() => this.onstart && this.onstart(), 10);
    if (window.__mode === 'network') { setTimeout(() => { this.onerror({ error: 'network' }); this.onend(); }, 40); return; }
    const mk = (text, isFinal) => ({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal })] });
    setTimeout(() => this.onresult(mk('以前都是记在备忘录', false)), 40);
    setTimeout(() => this.onresult(mk('以前都是记在备忘录里月底再算', true)), 80);
  }
  stop() { setTimeout(() => this.onend && this.onend(), 10); }
}
window.SpeechRecognition = FakeSR; window.webkitSpeechRecognition = FakeSR;
"""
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
    page.add_init_script(FAKE)
    if sys.platform == "win32":
        calls = []
        page.on("request", lambda r: calls.append(r.url) if r.url.endswith("/api/voice-typing") else None)
        page.goto(f"http://127.0.0.1:{PORT}/#/topic/13")
        page.wait_for_selector(".qa .mic")
        btn = page.locator(".qa .mic").nth(2)
        btn.click()
        page.wait_for_function("document.querySelectorAll('.qa .mic-row')[2].innerText.includes('已弹出')")
        check("点一下就叫后台弹出 Windows 语音输入", len(calls) == 1, str(calls))
        check("光标在对应的输入框里", page.evaluate("document.activeElement.id") == "ans2")
        page.keyboard.insert_text("系统打进来的字")
        btn.click()
        page.wait_for_timeout(300)
        check("再点一下是停，光标没跑掉", len(calls) == 2 and page.evaluate("document.activeElement.id") == "ans2")
        page.wait_for_timeout(2000)
        check("不用点别处，说完自动保存", _demo.call(PORT, "/api/topics/13")["interview"][2]["a"] == "系统打进来的字")
        page.fill("#ans2", "")
        page.locator("#ans2").blur()
        page.wait_for_timeout(400)
    # 下面查浏览器识别那条路：让弹面板这一步失败，应该自动改用浏览器识别
    page.route("**/api/voice-typing", lambda r: r.fulfill(status=400, content_type="application/json", body='{"error":"x"}'))
    page.goto(f"http://127.0.0.1:{PORT}/#/home")
    page.goto(f"http://127.0.0.1:{PORT}/#/topic/13")
    page.reload()
    page.wait_for_selector(".qa .mic")
    check("每个回答框下面都有语音输入按钮", page.locator(".qa .mic").count() == 4, str(page.locator(".qa .mic").count()))
    btn = page.locator(".qa .mic").nth(1)
    btn.click()
    page.wait_for_function("document.querySelector('#ans1').value.includes('月底再算')")
    check("说话时按钮变成「正在听」", "正在听" in btn.inner_text(), btn.inner_text())
    page.screenshot(path=str(_demo.ROOT / "docs" / "screenshots" / "voice.png"))
    btn.click()
    page.wait_for_function("!document.querySelector('.mic.on')")
    page.wait_for_timeout(400)
    check("说的话写进了输入框", page.input_value("#ans1") == "以前都是记在备忘录里月底再算", page.input_value("#ans1"))
    check("停下后自动保存了", _demo.call(PORT, "/api/topics/13")["interview"][1]["a"] == "以前都是记在备忘录里月底再算")
    # 已经有字的框：接在后面，不覆盖
    page.locator(".qa .mic").nth(0).click()
    page.wait_for_function("document.querySelector('#ans0').value.includes('月底再算')")
    page.locator(".qa .mic").nth(0).click()
    page.wait_for_timeout(500)
    v = page.input_value("#ans0")
    check("原来写的字还在，新说的接在后面", v.startswith("用了三年的那个 App") and v.endswith("月底再算"), v)
    # 连不上识别服务时给出人话提示
    page.evaluate("window.__mode = 'network'")
    page.locator(".qa .mic").nth(2).click()
    page.wait_for_timeout(500)
    tip = page.locator(".qa .mic-row").nth(2).inner_text()
    check("连不上识别服务时告诉人怎么办", "Edge" in tip and "Win + H" in tip, tip)
    check("出错后输入框没被弄乱", page.input_value("#ans2") == "")
    # 说到一半直接点「答完了」：话不能丢
    page.evaluate("window.__mode = 'ok'")
    page.locator(".qa .mic").nth(3).click()
    page.wait_for_function("document.querySelector('#ans3').value.includes('月底再算')")
    page.click("[data-do=send_script]")
    page.wait_for_selector(".instr")
    t = _demo.call(PORT, "/api/topics/13")
    check("说到一半就点下一步，话也保存了", t["stage"] == "script" and "月底再算" in t["interview"][3]["a"], str(t["interview"][3]))
    page.goto(f"http://127.0.0.1:{PORT}/#/settings")
    page.wait_for_selector("#memCard .mic")
    check("设置页的风格、发布习惯和经验本也能语音输入", page.locator("#memCard .mic").count() == 3)
    browser.close()

print()
if fails:
    print(f"有 {len(fails)} 项没过：" + "、".join(fails))
    sys.exit(1)
print("全部通过")
