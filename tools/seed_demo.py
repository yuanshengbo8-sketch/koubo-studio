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
    "shipinhao": {"title": "口播开头别自我介绍", "body": "口播没人看完，问题多半出在开头。前 3 秒别介绍自己，先说这条跟观众有什么关系。我常用的三种开头，都在视频里。", "tags": "#口播 #短视频 #自媒体"},
    "x": {"title": "", "body": "口播没人看完，多半是开头在自我介绍。前 3 秒只回答一件事：这条跟观众有什么关系。\nYour hook is the whole video.", "tags": "#creator"},
}
PARTS = {"notes": "## 自审\n\n请了一个没看过思路的审稿人当挑剔观众：\n\n1. 原来第 2 段有一句书面语，已改成口语\n2. 收尾原来在求关注，改成一个具体行动\n\n## 需要你确认\n\n- 「删了 40 条视频」这个数字是不是真的\n\n## 预计时长\n\n约 80 秒", "parts": [
    {"title": "开头", "pick": 0, "options": [
        {"text": "你的口播没人看完，不是因为你讲得不好，是因为你开头在自我介绍。", "shoot": "近景，直视镜头，说完停半秒", "edit": "「自我介绍」四个字放大，加一声轻音效", "why": "反常识：一句话给了问题和意外的原因"},
        {"text": "我删了 40 条视频才明白，前 3 秒决定了一切。", "shoot": "近景，语气沉一点", "edit": "数字 40 弹出来", "why": "代价型：适合你想讲自己经历的时候"},
        {"text": "播放量卡在 500 的人，先别改内容，改开头。", "shoot": "近景，手比一个停", "edit": "「500」做成卡住的进度条", "why": "直击痛点：最直接"},
        {"text": "有三个开头，我用了以后完播率翻了一倍。最后一个最简单。", "shoot": "近景，手比 3", "edit": "三个圆点依次亮起", "why": "悬念型：让人想看到最后"}]},
    {"title": "第 1 段 · 为什么", "pick": 1, "options": [
        {"text": "刷视频的人，只给你 3 秒。这 3 秒里他只想知道一件事：这条跟我有什么关系。", "shoot": "手比「3」", "edit": "数字 3 做弹出动画", "why": "讲道理，短"},
        {"text": "你想想你自己刷视频：一个人上来说「大家好我是谁谁谁」，你划不划？划。因为这跟你没关系。", "shoot": "学一下划手机的动作", "edit": "画面做一个被划走的动效", "why": "让观众代入自己，更有画面"}]},
    {"title": "第 2 段 · 怎么做", "pick": None, "options": [
        {"text": "三个开头，直接拿去用。第一，说一个反常识的结论。第二，说你付出的代价。第三，直接点出他的痛。", "shoot": "每说一个，换一下手势", "edit": "三条做成清单，一条一条出现", "why": "清单式，信息密"},
        {"text": "我现在只用一种开头：先说结论，而且是他没想到的结论。比如这条视频的第一句。", "shoot": "说到「第一句」时指一下镜头", "edit": "回放本条视频的开头 1 秒", "why": "只讲一个，更好记"},
        {"text": "这是一个特别长的写法，用来检查文字很多的时候输入框和卡片会不会被撑坏：第一，说一个反常识的结论，比如「努力没用」；第二，说你付出的代价，比如「我花了三个月」；第三，直接点出他的痛，比如「你是不是也这样」；每一种我都试过，下面一个一个说。", "shoot": "", "edit": "", "why": ""}]},
    {"title": "互动引导", "pick": None, "options": [
        {"text": "觉得有用点个赞，赞多了我就接着拆别的开头。先收藏，下次写稿卡住翻出来直接套。你现在的第一句是什么？发评论区，我挑几个帮你改。想要我整理的开头清单，进群，我发在群里。", "shoot": "每说一个动作换一下手势，语速快一点", "edit": "点赞、收藏、评论、群四个图标依次亮起", "why": "一条一条说清楚"},
        {"text": "四件小事：点赞，我就多拆几个；收藏，写稿时翻得到；评论发你的第一句，我帮你改；进群，拿开头清单。", "shoot": "手比 4，一口气说完", "edit": "四行小字依次出现，每行一个图标", "why": "最短，一口气说完"},
        {"text": "开头清单我放在群里了，进群就能拿。顺手点个赞，我接着拆；收藏一下，写稿时好找；评论区发你的第一句，我帮你改。", "shoot": "先指一下主页方向", "edit": "先出「进群拿清单」，再亮其余三个图标", "why": "把进群放最前面强调"}]},
    {"title": "收尾", "pick": None, "options": [
        {"text": "下一条视频，把自我介绍删掉，试一次。", "shoot": "微笑，点头", "edit": "结尾留 0.5 秒", "why": "给一个马上能做的动作"},
        {"text": "试完回来评论区告诉我，完播率涨了多少。", "shoot": "指一下下方", "edit": "出一个指向评论区的箭头", "why": "引导互动"}]}]}
#  (标题, 想法, 关卡, 状态, 几小时前, 其他字段)
TOPICS = [
    ("为什么你的口播没人看完", "我发现很多人做口播，开头都在自我介绍，3 秒就被划走了。想讲 3 个我自己试过有用的开头。", "script", "review", 0.2, {"script": SCRIPT, "script_parts": PARTS}),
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
    ("封面标题怎么起", "同一条视频换三个标题，点击率差了一倍。", "edit", "review", 3, {"script": SCRIPT, "critique": {
        "verdict": "能发，但开头 3 秒还不够抓人：现在第一句是自我介绍，观众不知道这条跟自己有什么关系。先改开头，其他是锦上添花。",
        "good": ["三个标题并排对比的那张图很清楚", "结尾的四个互动动作都有画面提示"], "at": time.time() - 1 * H,
        "items": [
            {"id": 1, "at": "0:00–0:03", "level": "must", "pick": True, "problem": "开头先说「大家好我是…」，前 3 秒没有任何信息，不认识你的人会直接划走。", "fix": "把 0:21 那句「同一条视频，换个标题，点击率差一倍」剪到最前面，自我介绍删掉。"},
            {"id": 2, "at": "0:34–0:41", "level": "should", "pick": False, "problem": "这 7 秒只有人在说话，画面没有变化，前后都有图解，这里显得空。", "fix": "把正在说的三个标题做成逐条出现的字卡，放在人的上方。"},
            {"id": 3, "at": "0:52", "level": "should", "pick": True, "problem": "字幕把「点击率」打成了「点机率」。", "fix": "改这一条字幕的字。"},
            {"id": 4, "at": "全片", "level": "nice", "pick": False, "problem": "背景音乐的大小我量出来比人声低 14 分贝，偏大；实际听感我听不了，请你自己听一下。", "fix": "觉得吵的话，把音乐再降 3–4 分贝。"}]}}),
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
        if stage in ("publish", "done") or (stage == "edit" and status == "review"):
            (d / workflow.FINAL / "成片.mp4").write_bytes(b"\0" * 4096)
            last = "成片.mp4"
            if stage in ("edit", "publish"):      # 改过一版的：成片文件夹里有两版，标着「发这版」的是新的那个
                (d / workflow.FINAL / "成片-v2.mp4").write_bytes(b"\0" * 5120)
                last = "成片-v2.mp4"
            f["edit_result"] = {"final_file": str(d / workflow.FINAL / last), "chatcut_url": "",
                                "summary": "去掉了 6 处重复和 11 个口癖，总长 82 秒。\n\n- 字幕关键词做了放大\n- 第 3 段的清单做成了逐条出现的动画"}
    if stage == "done":
        f["done_at"] = t
        if "1 万播放" in title:
            f["recap"] = {"stats": [
                {"at": t + 26 * H, "platforms": {"douyin": {"播放": "3120", "完播率": "4.1%", "2秒跳出率": "38.2%", "点赞": "86", "评论": "12", "收藏": "41", "分享": "9", "涨粉": "23"},
                                                 "xiaohongshu": {"曝光": "5400", "观看": "1280", "点击率": "9.6%", "点赞": "64", "评论": "7", "收藏": "88", "涨粉": "15"}},
                 "summary": "还太早，先看趋势：抖音开头留住了六成的人，比你平时好。"},
                {"at": time.time() - 2 * H, "platforms": {"douyin": {"播放": "10480", "完播率": "5.3%", "2秒跳出率": "36.5%", "点赞": "312", "评论": "38", "收藏": "167", "分享": "41", "涨粉": "96"},
                                                         "xiaohongshu": {"曝光": "18200", "观看": "4310", "点击率": "11.2%", "点赞": "205", "评论": "19", "收藏": "356", "涨粉": "58"}},
                 "summary": "**哪里好**：开头那句「我第一条视频只有 200 播放」留住了人，2 秒跳出率 36.5%，是你最近最低的。小红书收藏比点赞还多，说明大家觉得有用。\n\n**哪里差**：抖音完播率 5.3%，中间讲发布时间那段掉人最多。\n\n**下一条改什么**：中间每 15 秒给一个新画面；把「发布时间」这种结论提前说，再讲原因。"}],
                "comments_at": time.time() - 2 * H, "comments": [
                {"id": 1, "platform": "douyin", "author": "小陈爱拍片", "text": "发布时间真的有用吗？我一直晚上 10 点发", "reply": "有用，但不是玄学：看你粉丝什么时候在线。后台「粉丝画像」里有活跃时间，照那个发就行～", "send": True, "sent_at": 0, "at": t},
                {"id": 2, "platform": "xiaohongshu", "author": "momo", "text": "求一期讲怎么写开头的！", "reply": "安排！已经记进选题里了，下周出～", "send": True, "sent_at": 0, "at": t},
                {"id": 3, "platform": "douyin", "author": "老王说车", "text": "讲得太快了，听不清", "reply": "收到，下一条我放慢一点，字幕也加大。", "send": False, "sent_at": 0, "at": t},
                {"id": 4, "platform": "douyin", "author": "阿杰", "text": "学到了，已收藏", "reply": "谢谢支持，有用就好！", "send": True, "sent_at": time.time() - 30 * H, "at": t}]}
    if stage == "publish" and status == "review":
        f["publish_go"] = 0
    db.update(tid, stage=stage, status=status, **f)
    c.execute("UPDATE topics SET updated_at=? WHERE id=?", (t, tid))
c.commit()
config.save({"welcome_done": True, "media_confirmed": True,
             "style_notes": "我做 AI 工具分享，讲给刚入门的上班族听。说话直接、爱举自己的例子，开头不自我介绍。每条 60–90 秒。",
             "publish_prefs": "定时发，北京时间早上 8 点。带上位置，不放合集。勾原创声明。封面用平台推荐的 AI 封面，横竖都要挑。",
             "lessons": "- 12-14 字幕不要挡住脸，放在下三分之一\n- 12-19 定时发布先核对时区：小红书按北京时间，抖音按电脑时间"})
print(f"放好了 {len(TOPICS)} 个演示选题：{data}")
