"""往数据库里放一批演示选题：截图、录屏、自己试界面时用。

    python tools/seed_demo.py            # 放进一个新的临时文件夹，并打印它的位置
    python tools/seed_demo.py <文件夹>    # 放进指定文件夹

演示数据要像真的：每一关、每种状态都有，标题长短不一。不要用任何人的真实数据：截图是要公开的。
视频文件夹也指到临时位置（KOUBO_STUDIO_MEDIA），不会碰 D 盘。
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _demo  # noqa: E402

if len(sys.argv) > 1:
    os.environ[_demo.ENV] = sys.argv[1]
    sys.path.insert(0, str(_demo.ROOT))
    data = Path(sys.argv[1])
else:
    data = _demo.use_temp_data()
os.environ.setdefault("KOUBO_STUDIO_MEDIA", str(data / "media"))

from app import config, db, workflow  # noqa: E402

H = 3600
SCRIPT = """## 开头（3 选 1）

1. **反常识（推荐）**：你的口播没人看完，不是因为你讲得不好，是因为你开头在自我介绍。
2. 代价型：我删了 40 条视频才明白，前 3 秒决定了一切。
3. 直击痛点：播放量卡在 500 的人，先别改内容，改开头。

推荐 1：一句话同时给了「问题」和「意外的原因」。

## 口播稿

**第 1 段 · 钩子（0–5 秒）**
你的口播没人看完，不是因为你讲得不好，是因为你开头在自我介绍。
- 拍：近景，直视镜头，说完停半秒
- 剪：「自我介绍」四个字放大，加一声轻音效

**第 2 段 · 为什么（5–25 秒）**
刷视频的人，只给你 3 秒。这 3 秒里他只想知道一件事：这条跟我有什么关系。
- 拍：手比「3」
- 剪：数字 3 做弹出动画

**第 3 段 · 怎么做（25–70 秒）**
三个开头，直接拿去用。第一，说一个反常识的结论。第二，说你付出的代价。第三，直接点出他的痛。
- 拍：每说一个，换一下手势
- 剪：三条做成清单，一条一条出现

**第 4 段 · 收尾（70–80 秒）**
下一条视频，把自我介绍删掉，试一次。
- 拍：微笑，点头
- 剪：结尾留 0.5 秒

## 自审

1. 第 2 段原来有一句书面语，已改成口语
2. 第 3 段例子偏少，补了「直接拿去用」
3. 结尾原来在求关注，改成一个具体行动

## 预计时长

约 80 秒
"""
COPY = {
    "douyin": {"title": "口播没人看完？先删掉自我介绍", "body": "前 3 秒决定了一切。三个开头，直接拿去用。", "tags": "#口播 #短视频运营 #新手博主 #涨粉 #表达"},
    "xiaohongshu": {"title": "删掉自我介绍，完播率翻倍", "body": "做口播的姐妹先别改内容！\n\n我删了 40 条视频才发现，问题出在开头。\n\n三个我自己在用的开头👇\n1. 反常识\n2. 说代价\n3. 点痛点\n\n你平时怎么开头？评论区聊聊", "tags": "#口播 #自媒体干货 #新手博主 #短视频 #完播率 #表达力"},
    "x": {"title": "", "body": "口播没人看完，多半是开头在自我介绍。前 3 秒只回答一件事：这条跟观众有什么关系。\nYour hook is the whole video.", "tags": "#creator"},
}
#  (标题, 想法, 关卡, 状态, 几小时前, 其他字段)
TOPICS = [
    ("为什么你的口播没人看完", "我发现很多人做口播，开头都在自我介绍，3 秒就被划走了。想讲 3 个我自己试过有用的开头。", "script", "review", 0.2, {"script": SCRIPT}),
    ("AI 剪辑到底能省多少时间", "拿我上周那条视频做对比：手动剪 2 小时，AI 剪 15 分钟。讲讲哪些环节能交出去，哪些不能。", "edit", "claude", 1, {"script": SCRIPT}),
    ("固定一个口播角，再也不用每次搭灯", "灯、支架、麦克风一次调好，地上贴胶带。附一张我的布置图。", "record", "todo", 3, {"script": SCRIPT}),
    ("这是一个标题特别长的选题，用来检查一行放不下的时候卡片会不会被撑开或者文字溢出到外面去", "", "idea", "todo", 5, {}),
    ("数字分身值不值得做", "试了一个月，说说什么内容适合用分身、什么内容必须真人。", "publish", "review", 8, {"script": SCRIPT, "publish": COPY}),
    ("写稿先写结尾", "很多人写不下去是因为不知道要去哪。先定结尾那一句，再往回倒推。", "edit", "problem", 20, {"script": SCRIPT, "problem": "ChatCut 提示没有登录，素材传不上去。请在 Claude 里重新连接 ChatCut 后告诉我继续。"}),
    ("一条视频发三个平台，文案怎么改", "", "script", "claude", 26, {}),
    ("我的第一条 1 万播放是怎么来的", "复盘：选题、开头、发布时间。", "done", "todo", 50, {"script": SCRIPT, "publish": {k: {**v, "published_at": time.time() - 40 * H, "url": "https://example.com/demo"} for k, v in COPY.items()}}),
    ("提词器要不要用", "", "idea", "todo", 72, {}),
    ("三个让声音更好听的小设置", "麦克风距离一拳、关掉空调、后期人声分离。", "done", "todo", 120, {"script": SCRIPT, "publish": {k: {**v, "published_at": time.time() - 100 * H, "url": ""} for k, v in COPY.items()}}),
    ("选题从哪来：评论区是金矿", "把被问得最多的 5 个问题各做一条。", "idea", "todo", 150, {}),
    ("口播稿怎么改成人话", "读出来别扭的地方就是要改的地方。", "record", "review", 200, {"script": SCRIPT}),
    ("我做了一个记账小工具", "想介绍一下我自己做的记账小工具。", "idea", "review", 0.5, {"interview": [
        {"q": "你当初为什么想自己做一个记账工具，而不是用现成的？", "why": "说说当时让你下决心的那件事。比如：某个 App 突然要收费了、广告太多了。", "a": "用了三年的那个 App 突然要开会员才能导出，我的账一下子拿不出来了，特别气。"},
        {"q": "没有它的时候，你是怎么记账的？最烦的是哪一步？", "why": "越具体越好：在哪记、多久记一次、哪次差点出错。", "a": ""},
        {"q": "做的过程里，有没有哪一次差点放弃，或者特别意外的事？", "why": "翻车的经历比顺利的更好看。", "a": ""},
        {"q": "你最希望谁看到这条视频？他看完你想让他做什么？", "why": "比如：跟我一样不想被 App 绑住的人，看完去评论区要安装包。", "a": ""}]}),
]

db.init()
c = db.conn()
c.execute("DELETE FROM topics")
c.execute("DELETE FROM events")
c.commit()
now = time.time()
for title, idea, stage, status, hours, extra in TOPICS:
    t = now - hours * H
    tid = db.add(title, idea, created_at=t - 24 * H)
    db.log(tid, "me", "记下了这个选题", at=t - 24 * H)
    if stage != "idea":
        db.log(tid, "me", "派给 Claude 写拍剪脚本", at=t - 6 * H)
        db.log(tid, "claude", "接单了：拍剪脚本", at=t - 5.9 * H)
    if extra.get("script"):
        db.log(tid, "claude", "交了拍剪脚本，等你确认", at=t - 5.5 * H)
    if extra.get("problem"):
        db.log(tid, "claude", "卡住了：" + extra["problem"], at=t)
    f = dict(extra)
    if stage in ("record", "edit", "publish", "done"):
        d = workflow.folder(db.get(tid), create=True)
        if stage != "record" or status == "review":
            (d / workflow.RAW / "口播-第一遍.mp4").write_bytes(b"\0" * 4096)
            (d / workflow.RAW / "口播-补录.mp4").write_bytes(b"\0" * 2048)
        if stage in ("publish", "done"):
            (d / workflow.FINAL / "成片.mp4").write_bytes(b"\0" * 4096)
            f["edit_result"] = {"final_file": str(d / workflow.FINAL / "成片.mp4"), "chatcut_url": "",
                                "summary": "去掉了 6 处重复和 11 个口癖，总长 82 秒。\n\n- 字幕关键词做了放大\n- 第 3 段的清单做成了逐条出现的动画"}
    if stage == "done":
        f["done_at"] = t
    if stage == "publish" and status == "review":
        f["publish_go"] = 0
    db.update(tid, stage=stage, status=status, **f)
    c.execute("UPDATE topics SET updated_at=? WHERE id=?", (t, tid))
c.commit()
config.save({"welcome_done": True, "media_confirmed": True})
print(f"放好了 {len(TOPICS)} 个演示选题：{data}")
