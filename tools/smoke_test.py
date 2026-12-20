"""冒烟测试：发版前跑一遍，确认最基本的东西没坏。用临时数据，不碰真实数据。

    python tools/smoke_test.py

每加一个功能，就在这里加一两行检查。它不是完整的测试，只回答一个问题：
「全新安装的人打开程序，主要功能能不能用？」
"""
import json
import sys
import time
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _demo  # noqa: E402

PORT = 8770 + 30   # 和正式端口错开，免得撞上正在用的程序
data = _demo.use_temp_data("smoke-")
import os
import urllib.parse
import urllib.request
media = data / "media"
os.environ["KOUBO_STUDIO_MEDIA"] = str(media)   # 视频也放临时文件夹，不碰 D 盘
os.environ["KOUBO_STUDIO_NO_OPEN"] = "1"   # 测试「打开文件」时不真的弹播放器
fails = []


def check(name, ok, detail=""):
    print(("  通过  " if ok else "  没过  ") + name + (f"  （{detail}）" if detail and not ok else ""))
    if not ok:
        fails.append(name)


# 假装 GitHub 上有一个很新的版本，检查「有新版本」的提示会不会出来（不联网）
(data / "update_check.json").write_text(json.dumps({"latest": "99.0.0", "checked_at": time.time(), "error": "",
                                                    "url": "", "notes": "测试用"}), encoding="utf-8")

with _demo.Server(PORT, data):
    def post_raw(path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=body, method="POST")
        try:
            return json.loads(urllib.request.urlopen(req, timeout=30).read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())

    def try_call(fn):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            return json.loads(e.read())

    def text(path):
        return urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=20).read().decode("utf-8")

    s = _demo.call(PORT, "/api/state")
    check("程序能启动，能读到状态", "version" in s and "stats" in s)
    s_version = "v" + s["version"]
    check("全新安装时是空的", s["stats"]["total"] == 0, str(s["stats"]))
    check("全新安装会显示新手引导", s["settings"]["welcome_done"] is False)
    check("有新版本时会提示", s["update"]["newer"] is True and s["update"]["latest"] == "99.0.0", str(s["update"]))

    check("视频文件夹能用", s["media"]["ok"] is True and str(media) in s["media"]["path"], str(s["media"]))

    # 一个选题从头走到尾：我点按钮，Claude 交东西，每一关都要我确认
    t = _demo.call(PORT, "/api/topics", {"title": "冒烟测试"})
    tid = t["id"]
    A = lambda body: _demo.call(PORT, f"/api/topics/{tid}/action", body)
    C = lambda kind, body: _demo.call(PORT, f"/api/claude/{tid}/{kind}", body)
    check("能存进一个选题", t["stage"] == "idea" and t["status"] == "todo")
    check("没写想法不能派单", "error" in try_call(lambda: A({"action": "send_script"})))
    _demo.call(PORT, f"/api/topics/{tid}/save", {"idea": "想讲开头怎么写"})
    t = A({"action": "send_interview"})
    check("可以先请 Claude 来提问", t["stage"] == "idea" and t["status"] == "claude")
    check("提问的单子里要求问为什么和痛点", "为什么" in text(f"/api/claude/task/{tid}") and "痛点" in text(f"/api/claude/task/{tid}"))
    check("只问一个问题会被拒绝", "error" in try_call(lambda: C("questions", {"questions": [{"q": "为什么做？"}]})))
    t = C("questions", {"questions": [{"q": "你为什么想讲这个？", "why": "说说当时的事"}, {"q": "这解决谁的什么麻烦？"}]})
    check("Claude 提问后等我回答", t["status"] == "review" and len(t["interview"]) == 2)
    _demo.call(PORT, f"/api/topics/{tid}/save", {"answers": ["因为我自己被划走过", ""]})
    check("回答能保存", _demo.call(PORT, f"/api/topics/{tid}")["interview"][0]["a"] == "因为我自己被划走过")
    check("答完派给 Claude 写脚本", A({"action": "send_script", "answers": ["因为我自己被划走过", "新手博主"]})["status"] == "claude")
    check("写脚本的单子里带着我的回答", "因为我自己被划走过" in text(f"/api/claude/task/{tid}") and "新手博主" in text(f"/api/claude/task/{tid}"))
    check("待接单列表里有它", f"/api/claude/task/{tid}" in text(f"/api/claude/next"))
    check("派单说明里有用户的想法", "想讲开头怎么写" in text(f"/api/claude/task/{tid}"))
    check("Claude 不能跳关交成片", "error" in try_call(lambda: C("edit", {"final_file": "x"})))
    check("整篇不分段的脚本不收", "error" in try_call(lambda: C("script", {"script": "## 开头\n一整篇"})))
    check("没有互动引导的脚本不收", "互动引导" in try_call(lambda: C("script", {"parts": [{"title": "开头", "options": [{"text": "a"}, {"text": "b"}]}, {"title": "收尾", "options": [{"text": "a"}, {"text": "b"}]}]})).get("error", ""))
    check("互动引导少了进群不收", "进群" in try_call(lambda: C("script", {"parts": [{"title": "开头", "options": [{"text": "a"}, {"text": "b"}]}, {"title": "互动引导", "options": [{"text": "点赞收藏评论"}, {"text": "点赞收藏评论进群"}]}]})).get("error", ""))
    check("写脚本的单子里要求互动引导", "互动引导" in text(f"/api/claude/task/{tid}") and "进群" in text(f"/api/claude/task/{tid}"))
    check("每段只给一个写法不收", "error" in try_call(lambda: C("script", {"parts": [{"title": "开头", "options": [{"text": "只有一个"}]}, {"title": "第 1 段", "options": [{"text": "a"}, {"text": "b"}]}]})))
    t = C("script", {"parts": [{"title": "开头", "options": [{"text": "第一版开头 A", "shoot": "近景", "edit": "大字"}, {"text": "第一版开头 B"}]}, {"title": "第 1 段", "options": [{"text": "第一段 A"}, {"text": "第一段 B"}]}, {"title": "互动引导", "options": [{"text": "点个赞我就更新，收藏不迷路，评论说想看啥，进群拿链接"}, {"text": "进群拿链接。点赞、收藏、评论一下"}]}], "notes": "## 自审\n没问题"})
    check("Claude 交分段脚本后等我选", t["status"] == "review" and len(t["script_parts"]["parts"]) == 3 and t["script_parts"]["parts"][0]["pick"] is None)
    check("没选完不能确认脚本", "error" in try_call(lambda: A({"action": "approve_script"})))
    A({"action": "send_script", "feedback": "开头再狠一点"})
    check("修改意见会写进派单说明", "开头再狠一点" in text(f"/api/claude/task/{tid}"))
    C("script", {"parts": [{"title": "开头", "options": [{"text": "第二版开头 A", "shoot": "近景", "edit": "大字"}, {"text": "第二版开头 B"}]}, {"title": "第 1 段", "options": [{"text": "第一段 A"}, {"text": "第一段 B"}]}, {"title": "互动引导", "options": [{"text": "点个赞我就更新，收藏不迷路，评论说想看啥，进群拿链接"}, {"text": "进群拿链接。点赞、收藏、评论一下"}]}], "notes": "## 自审\n没问题"})
    S = lambda body: _demo.call(PORT, f"/api/topics/{tid}/save", body)
    S({"part": 0, "pick": 1, "texts": ["第二版开头 A", "我自己改过的开头"]})
    S({"part": 1, "pick": 0})
    t = S({"part": 2, "pick": 0})
    check("每段能改字、能选一个", t["script_parts"]["parts"][0]["pick"] == 1 and t["script_parts"]["parts"][0]["options"][1]["text"] == "我自己改过的开头")
    check("选不存在的选项会被拒绝", "error" in try_call(lambda: S({"part": 1, "pick": 7})))
    check("互动引导不能跳过", "error" in try_call(lambda: S({"part": 2, "pick": -1})))
    t = S({"part": 1, "pick": -1})
    check("不想要的段可以跳过", t["script_parts"]["parts"][1]["pick"] == -1 and "第一段 A" not in t["script"])
    check("还没选完时 Claude 不能交定稿", "error" in try_call(lambda: C("final", {"script": "## 定稿口播稿\n**开头**\n我自己改过的开头\n\n## 改了哪些地方\n通读了一遍，没有要改的\n\n## 剪辑方案\nBGM 轻快，转场一个音效"})))
    t = A({"action": "approve_script"})
    check("选完先交给 Claude 通读，不直接去录制", t["stage"] == "script" and t["status"] == "claude" and t["script_parts"]["phase"] == "proof")
    tx = text(f"/api/claude/task/{tid}")
    check("通读的单子里有我选的全文、要求查标点和给剪辑方案", "我自己改过的开头" in tx and "标点" in tx and "BGM" in tx and "第一段 A" not in tx)
    check("定稿少了剪辑方案不收", "error" in try_call(lambda: C("final", {"script": "## 定稿口播稿\n够长的一份定稿，但是没有写打算怎么剪这一节，所以应该被退回去\n## 改了哪些地方\n无"})))
    t = C("final", {"script": "## 定稿口播稿\n**开头**\n我自己改过的开头\n\n## 改了哪些地方\n通读了一遍，没有要改的\n\n## 剪辑方案\nBGM 轻快，转场一个音效"})
    check("Claude 交定稿后等我最后确认", t["status"] == "review" and t["script_parts"]["phase"] == "final")
    check("定稿不满意可以让 Claude 再改", A({"action": "send_script", "feedback": "BGM 换一个"})["script_parts"]["phase"] == "proof")
    t = C("final", {"script": "## 定稿口播稿\n**开头**\n我自己改过的开头\n\n## 改了哪些地方\n通读了一遍，没有要改的\n\n## 剪辑方案\nBGM 轻快，转场一个音效"})
    t = A({"action": "approve_script"})
    check("确认定稿后进入录制，脚本里带剪辑方案", t["stage"] == "record" and "我自己改过的开头" in t["script"] and "剪辑方案" in t["script"] and "第二版开头 A" not in t["script"], t["script"])
    check("确认脚本后进入录制，文件夹建在视频目录里", t["stage"] == "record" and str(media) in t["folder"] and Path(t["folder"], "素材").is_dir())
    check("没有素材不能进剪辑", "error" in try_call(lambda: A({"action": "approve_record"})))
    up = post_raw(f"/api/topics/{tid}/upload?name=%E7%AC%AC%E4%B8%80%E9%81%8D.mp4", b"\0" * 300000)
    check("拖进来的视频存进了素材文件夹", Path(up.get("path", "x")).is_file() and Path(up["path"]).stat().st_size == 300000, str(up))
    check("不是视频的文件不收", "error" in post_raw(f"/api/topics/{tid}/upload?name=a.exe", b"x"))
    d = _demo.call(PORT, f"/api/topics/{tid}")
    check("详情里看得到素材", len(d["files"]["素材"]) == 1 and d["status"] == "review")
    r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/topics/{tid}/media?f=" + urllib.parse.quote(d["files"]["素材"][0]["rel"]), headers={"Range": "bytes=0-99"}))
    check("视频能分段播放", r.status == 206 and len(r.read()) == 100)
    check("视频文件分三个文件夹：素材、初剪、成片", list(d["files"]) == ["素材", "初剪", "成片"] and all((Path(up["path"]).parent.parent / k).is_dir() for k in d["files"]))
    op = _demo.call(PORT, f"/api/topics/{tid}/open", {"rel": d["files"]["素材"][0]["rel"]})
    check("点文件能打开的是素材文件夹里那一个", Path(op.get("path", "x")).resolve() == Path(up["path"]).resolve(), str(op))
    check("选题文件夹以外的文件不给打开", "error" in try_call(lambda: _demo.call(PORT, f"/api/topics/{tid}/open", {"rel": "../../app.db"})))
    check("别的文件夹里的文件读不到", "error" in try_call(lambda: _demo.call(PORT, f"/api/topics/{tid}/media?f=../../app.db")))
    check("可以改成数字分身生成", A({"action": "send_avatar"})["status"] == "claude" and "数字分身" in text(f"/api/claude/task/{tid}"))
    check("也可以改回自己录", A({"action": "cancel_avatar"})["status"] == "review")
    check("素材齐了派给 Claude 剪辑", A({"action": "approve_record"})["stage"] == "edit")
    check("剪辑说明里有素材路径和脚本", up["path"] in text(f"/api/claude/task/{tid}") and "我自己改过的开头" in text(f"/api/claude/task/{tid}"))
    check("Claude 报告卡住，状态变成需要帮忙", C("problem", {"message": "ChatCut 没登录"})["status"] == "problem")
    check("我处理好后 Claude 继续", A({"action": "resolve"})["status"] == "claude")
    check("成片文件不存在会被拒绝", "error" in try_call(lambda: C("edit", {"final_file": "Z:/no.mp4"})))
    final = Path(d["folder"], "成片", "成片.mp4"); final.write_bytes(b"\0" * 1000)
    check("Claude 交成片后等我确认", C("edit", {"final_file": str(final), "summary": "剪好了"})["status"] == "review")
    # 成片 → 审核员提意见 → 勾选 → 派回去改
    check("请审核员提意见：派的是审核的单", A({"action": "send_critic"})["status"] == "claude" and "审核成片" in _demo.call(PORT, f"/api/topics/{tid}")["instruction"] and "只提意见，不要动片子" in text(f"/api/claude/task/{tid}"))
    check("审核的时候不能交成片", "error" in try_call(lambda: C("edit", {"final_file": str(final)})))
    check("意见没写怎么改会被拒绝", "error" in try_call(lambda: C("critique", {"verdict": "还行", "items": [{"problem": "开头慢"}]})))
    t = C("critique", {"verdict": "能发，先改开头", "good": ["图解清楚"], "items": [
        {"at": "0:00–0:03", "level": "must", "problem": "开头没信息", "fix": "把结论提前"}, {"at": "0:30", "level": "nice", "problem": "这里有点空", "fix": "加一张字卡"}]})
    check("审核意见交回后等我看，必改的默认勾上", t["status"] == "review" and [x["pick"] for x in t["critique"]["items"]] == [True, False])
    A({"action": "critic_pick", "id": 2, "on": True}); A({"action": "critic_pick", "id": 1, "on": False})
    t = A({"action": "redo_edit", "from_critic": True})
    check("只把勾上的意见派给 Claude 改", t["status"] == "claude" and "加一张字卡" in t["feedback"] and "把结论提前" not in t["feedback"] and "加一张字卡" in text(f"/api/claude/task/{tid}"))
    t = C("edit", {"final_file": str(final), "summary": "按意见改了"})
    check("改完的新一版还没审过，意见清空", t["status"] == "review" and not t["critique"])
    A({"action": "send_critic"})
    check("可以不等审核", A({"action": "cancel_critic"})["status"] == "review")
    # 成片有好几版：我指定发哪一版
    v2 = final.with_name("成片-v2.mp4"); v2.write_bytes(b"\0" * 2000); os.utime(v2, (time.time() + 60, time.time() + 60))
    t = A({"action": "set_final", "rel": "成片/成片-v2.mp4"})
    check("可以改成发另一版成片", Path(t["edit_result"]["final_file"]).name == "成片-v2.mp4" and t["edit_result"]["summary"] == "按意见改了")
    check("素材文件夹里的视频不能当成片发", "error" in try_call(lambda: A({"action": "set_final", "rel": "素材/" + Path(up["path"]).name})))
    A({"action": "set_final", "rel": "成片/成片.mp4"})
    check("确认成片后派单写文案", A({"action": "approve_edit"})["stage"] == "publish")
    check("没确认文案 Claude 不能发布", "error" in try_call(lambda: C("published", {"platform": "x"})))
    copy = {p: {"title": "标题", "body": "正文" + p, "tags": "#a"} for p in ("douyin", "xiaohongshu", "x")}
    S = lambda body: _demo.call(PORT, f"/api/topics/{tid}/save", body)
    check("新选题默认带视频号", "shipinhao" in _demo.call(PORT, f"/api/topics/{tid}")["platforms"])
    S({"platforms": ["douyin", "xiaohongshu", "x"]})
    check("文案缺平台会被拒绝", "error" in try_call(lambda: C("copy", {"platforms": {"x": copy["x"]}})))
    check("Claude 交文案后等我确认", C("copy", {"platforms": copy})["status"] == "review")
    t = A({"action": "approve_publish", "publish": {"x": {"body": "我改过的正文"}}})
    check("确认文案时我改的字会保存", t["publish"]["x"]["body"] == "我改过的正文" and t["publish_go"] == 1)
    C("published", {"platform": "douyin", "url": "https://example.com/1"}); C("published", {"platform": "xiaohongshu"})
    check("没发完不算完成", _demo.call(PORT, f"/api/topics/{tid}")["stage"] == "publish")
    S({"platforms": ["douyin", "xiaohongshu", "shipinhao", "x"]})
    t = _demo.call(PORT, f"/api/topics/{tid}")
    check("发布中途加视频号：退回补文案，要我再确认", t["publish_go"] == 0 and t["status"] == "claude" and "视频号" in text(f"/api/claude/task/{tid}") and "原样带回" in text(f"/api/claude/task/{tid}"))
    check("没确认新文案不能发视频号", "error" in try_call(lambda: C("published", {"platform": "shipinhao"})))
    t = C("copy", {"platforms": {**{p: t["publish"][p] for p in copy}, "shipinhao": {"title": "短标题六个字", "body": "视频号正文", "tags": "#a"}}})
    check("补完文案，发过的平台还是已发布", t["status"] == "review" and t["publish"]["douyin"].get("published_at") and t["publish"]["douyin"]["url"] == "https://example.com/1")
    A({"action": "approve_publish"})
    tx = text(f"/api/claude/task/{tid}")
    check("成片文件夹里有更新的一版，发布说明会提醒先问我", "成片-v2.mp4" in tx and "发哪一版" in tx)
    check("没写发布习惯时，发布说明提醒可以写", "还没写" in tx)
    _demo.call(PORT, "/api/settings", {"publish_prefs": "定时发，北京时间早上八点整"})
    A({"action": "set_final", "rel": "成片/成片-v2.mp4"})
    tx = text(f"/api/claude/task/{tid}")
    check("发布习惯会带进发布单，换好版本后不再提醒", "北京时间早上八点整" in tx and "这些不用再问" in tx and "发哪一版" not in tx)
    check("发布说明里保留点发布前再问一次", "再问用户一次" in tx and "SHA-256" in tx and "不是停下来的理由" in tx)
    check("发布说明里有视频号的地址和定时提醒", "channels.weixin.qq.com" in text(f"/api/claude/task/{tid}") and "北京时间" in text(f"/api/claude/task/{tid}") and "先查登录" in text(f"/api/claude/task/{tid}"))
    C("published", {"platform": "shipinhao"})
    check("所有平台都发完就是已发布", C("published", {"platform": "x"})["stage"] == "done")
    # 发布之后的复盘：看数据、回评论、到点提醒
    T = lambda: _demo.call(PORT, f"/api/topics/{tid}")
    E = lambda fn: try_call(fn)
    check("刚发完不提醒看数据", T()["recap_due"] == "" and _demo.call(PORT, "/api/state")["recap_due"] == [])
    check("没派单时 Claude 不能交数据", "error" in E(lambda: C("stats", {"platforms": {"douyin": {"播放": "1"}}, "summary": "x" * 30})))
    C("published", {"platform": "douyin", "live_at": time.time() - 30 * 3600}); C("published", {"platform": "x", "live_at": time.time() - 30 * 3600})
    for p_ in ("xiaohongshu", "shipinhao"):
        C("published", {"platform": p_, "live_at": time.time() - 30 * 3600})
    t = T()
    check("发出去满一天，提醒看第一次数据", t["recap_due"] == "d2" and t["stage"] == "done" and _demo.call(PORT, "/api/state")["recap_due"][0]["id"] == tid, str(t["recap_due"]))
    check("补发布时间不会改掉作品链接", t["publish"]["douyin"]["url"] == "https://example.com/1")
    t = A({"action": "recap_stats"})
    tx = text(f"/api/claude/task/{tid}")
    check("派单看数据：说明里只有抖音和小红书", t["recap_job"] == "stats" and "完播率" in tx and "点击率" in tx and "不要估" in tx and "视频号" not in tx.split("## 你要做的")[1])
    check("复盘的单会出现在待接列表里", f"#{tid}" in text("/api/claude/next") and _demo.call(PORT, "/api/state")["stats"]["claude"] == 1)
    check("派单那句话写的是复盘", "复盘：看数据" in T()["instruction"])
    check("数据没有复盘结论会被拒绝", "error" in E(lambda: C("stats", {"platforms": {"douyin": {"播放": "1200"}}, "summary": "不错"})))
    check("复盘里卡住不改选题状态", C("problem", {"message": "抖音没登录"})["recap"]["problem"] == "抖音没登录" and T()["stage"] == "done" and T()["recap_job"] == "")
    check("我处理好后接着复盘", A({"action": "recap_resume", "feedback": "登好了"})["recap_job"] == "stats" and "登好了" in text(f"/api/claude/task/{tid}"))
    t = C("stats", {"platforms": {"douyin": {"播放": 1200, "完播率": "5.1%", "乱写的": "9"}, "x": {"播放": "5"}}, "summary": "哪里好：开头留住了人。哪里差：中间拖。下一条：结论提前说。"})
    snap = t["recap"]["stats"][-1]
    check("数据存下来了，只留认识的指标和平台", snap["platforms"] == {"douyin": {"播放": "1200", "完播率": "5.1%"}} and t["recap_job"] == "", str(snap))
    check("看过数据就不再提醒", T()["recap_due"] == "")
    A({"action": "recap_comments"})
    check("读评论的说明里写了这一步不发", "不发" in text(f"/api/claude/task/{tid}"))
    cs = [{"platform": "douyin", "author": "小陈", "text": "网址在哪", "reply": "在粉丝群里～"}, {"platform": "xiaohongshu", "author": "momo", "text": "求一期讲开头", "reply": "安排"},
          {"platform": "douyin", "author": "广告", "text": "加我", "reply": ""}, {"platform": "x", "author": "a", "text": "不看 X", "reply": "x"}]
    t = C("comments", {"comments": cs})
    rc = t["recap"]["comments"]
    check("评论读回来了，没起草回复的默认不发", len(rc) == 3 and [c["send"] for c in rc] == [True, True, False], str(rc))
    A({"action": "recap_comments"}); t = C("comments", {"comments": cs + [{"platform": "douyin", "author": "新人", "text": "新评论", "reply": "谢谢"}]})
    check("再读一次不会重复", len(t["recap"]["comments"]) == 4)
    S({"comments": [{"id": 1, "reply": "我改过的回复", "send": True}, {"id": 2, "send": False}, {"id": 4, "send": False}]})
    check("勾了一条回复就能派单去发", "error" not in E(lambda: A({"action": "recap_send"})) and T()["recap_job"] == "send")
    tx = text(f"/api/claude/task/{tid}")
    check("发回复的单里只有我勾选的那条，字是我改过的", "我改过的回复" in tx and "安排" not in tx and "一个都不要改" in tx)
    t = C("replied", {"ids": [1, 2]})
    rc = {c["id"]: c for c in t["recap"]["comments"]}
    check("只有真的派出去的那条记为已回复", rc[1]["sent_at"] > 0 and not rc[2]["sent_at"] and t["recap_job"] == "")
    S({"comments": [{"id": 1, "reply": "发出去之后再改"}]})
    check("已经发出去的回复改不了", T()["recap"]["comments"][0]["reply"] == "我改过的回复")
    check("没有要发的回复时会拦住", "error" in E(lambda: A({"action": "recap_send"})))
    nt = S({"comment_topic": 2})
    check("评论能存成新选题", nt["id"] != tid and "求一期讲开头" in nt["idea"] and T()["recap"]["comments"][1]["topic"] == nt["id"])
    _demo.call(PORT, f"/api/topics/{nt['id']}/action", {"action": "delete"})
    check("没发布的选题不能复盘", "error" in E(lambda: _demo.call(PORT, f"/api/topics/{_demo.call(PORT, '/api/topics', {'title': '临时'})['id']}/action", {"action": "recap_stats"})))
    [_demo.call(PORT, f"/api/topics/{x['id']}/action", {"action": "delete"}) for x in _demo.call(PORT, "/api/topics?q=%E4%B8%B4%E6%97%B6")]
    _demo.call(PORT, "/api/settings", {"style_notes": "开头不自我介绍"})
    check("Claude 能往经验本里记一条", _demo.call(PORT, "/api/claude/lesson", {"text": "字幕不要挡住脸，放在下三分之一"}).get("saved") is True)
    t2 = _demo.call(PORT, "/api/topics", {"title": "第二个", "idea": "试试经验本"})["id"]
    _demo.call(PORT, f"/api/topics/{t2}/action", {"action": "send_script"})
    tx = text(f"/api/claude/task/{t2}")
    check("风格和经验会带进下一张单", "开头不自我介绍" in tx and "字幕不要挡住脸" in tx)
    _demo.call(PORT, f"/api/topics/{t2}/action", {"action": "delete"})
    check("搜索能找到", len(_demo.call(PORT, "/api/topics?q=%E5%86%92%E7%83%9F")) == 1)
    st = _demo.call(PORT, "/api/state")["stats"]
    check("统计跟着变", st["total"] == 1 and st["done"] == 1, str(st))
    STATS = st

    _demo.call(PORT, "/api/settings", {"check_update": False, "welcome_done": True})
    s = _demo.call(PORT, "/api/state")["settings"]
    check("设置能保存，新手引导能关掉", s["check_update"] is False and s["welcome_done"] is True)
    # 备份与恢复：备份 → 改数据 → 恢复 → 数据回到备份时的样子 → 撤销 → 回到恢复前
    import urllib.request
    raw = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/backup", timeout=20).read()
    extra = _demo.call(PORT, "/api/topics", {"title": "备份之后才加的"})

    check("认得出自己的备份", post_raw("/api/restore/check", raw).get("stats") == STATS)
    check("不是备份的文件会被拒绝", "error" in post_raw("/api/restore", b"not a zip"))
    check("被拒绝后数据没变", _demo.call(PORT, "/api/state")["stats"]["total"] == 2)
    r = post_raw("/api/restore", raw)
    check("恢复后回到备份时的数据", r.get("stats") == STATS, str(r))
    check("恢复后可以撤销", _demo.call(PORT, "/api/state")["backup"]["can_undo"] is True)
    r = _demo.call(PORT, "/api/restore/undo", {})
    check("撤销后回到恢复之前", r.get("stats", {}).get("total") == 2, str(r))
    _demo.call(PORT, f"/api/topics/{extra['id']}/action", {"action": "delete"})

    # 诊断信息：有版本和日志，没有用户写的内容
    d = _demo.call(PORT, "/api/diagnostics")["text"]
    check("诊断信息里有版本和日志", s_version in d and "启动" in d, d[:200])
    check("诊断信息里没有用户写的内容", "冒烟测试" not in d and "备份之后才加的" not in d)

    check("不认识的设置项不会被写进去", "hack" not in _demo.call(PORT, "/api/settings", {"hack": 1}))

# 关掉再打开：数据还在
with _demo.Server(PORT, data):
    s = _demo.call(PORT, "/api/state")
    check("重新打开后数据和设置都在", s["stats"]["total"] == 1 and s["settings"]["check_update"] is False)

print()
if fails:
    print(f"有 {len(fails)} 项没过：" + "、".join(fails))
    sys.exit(1)
print("全部通过")
