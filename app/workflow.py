"""选题怎么从一关走到下一关；视频文件放在哪；派给 Claude 的单子怎么写。"""
import os
import re
import time
from pathlib import Path

from . import config, db, diag

STAGE_NAMES = {"idea": "选题", "script": "拍剪脚本", "record": "录制", "edit": "ChatCut 剪辑", "publish": "分发", "done": "已发布"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".wmv", ".flv"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac"}
RAW, FINAL = "素材", "成片"


class Refused(Exception):
    """这一步现在不能做：消息直接给用户或 Claude 看。"""


# ---------------------------------------------------------------- 文件夹
def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name).strip(" .")
    return name[:40] or "未命名"


def folder(t, create=False) -> Path:
    p = Path(t["folder"]) if t.get("folder") else config.media_root() / f"{t['id']:03d}-{_safe(t['title'])}"
    if create:
        for sub in (RAW, FINAL):
            (p / sub).mkdir(parents=True, exist_ok=True)
        if not t.get("folder"):
            db.update(t["id"], folder=str(p))
            t["folder"] = str(p)
    return p


def files(t):
    """素材和成片文件夹里现在有什么（直接读硬盘：你手动拷进去的也算）。"""
    out = {RAW: [], FINAL: []}
    if not t.get("folder"):
        return out
    base = Path(t["folder"])
    for sub in out:
        d = base / sub
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir(), key=lambda x: x.name):
            ext = f.suffix.lower()
            if f.is_file() and (ext in VIDEO_EXT or ext in AUDIO_EXT) and not f.name.endswith(".part"):
                st = f.stat()
                out[sub].append({"name": f.name, "rel": f"{sub}/{f.name}", "path": str(f), "size": st.st_size,
                                 "mtime": st.st_mtime, "kind": "video" if ext in VIDEO_EXT else "audio"})
    return out


def resolve_media(t, rel: str):
    """网页要播放的文件：只允许这个选题自己文件夹里的。"""
    if not t.get("folder"):
        return None
    base = Path(t["folder"]).resolve()
    f = (base / rel).resolve()
    return f if (base in f.parents and f.is_file()) else None


def unique_name(d: Path, name: str) -> Path:
    name = _safe(Path(name).stem) + Path(name).suffix.lower()
    p, i = d / name, 2
    while p.exists():
        p, i = d / f"{Path(name).stem}-{i}{Path(name).suffix}", i + 1
    return p


def media_status():
    root = config.media_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
        import shutil
        free = shutil.disk_usage(root).free
        return {"path": str(root), "ok": True, "free_gb": round(free / 1024 ** 3, 1)}
    except OSError as e:
        return {"path": str(root), "ok": False, "error": f"这个位置用不了（{e.strerror or e}），换一个文件夹试试"}


# ---------------------------------------------------------------- 你在工作台里点的按钮
def act(t, action, b):
    tid, st, ss = t["id"], t["stage"], t["status"]
    note = str(b.get("feedback") or "").strip()[:5000]

    def need(stage, *statuses):
        if st != stage or (statuses and ss not in statuses):
            raise Refused(f"现在在「{STAGE_NAMES[st]}」这一关，这个按钮用不了。刷新一下页面看看")

    if action == "send_interview":       # 选题 → 让 Claude 先问我几个问题（为什么做、痛点是什么），问清楚再写稿
        need("idea")
        if "answers" in b:
            save_answers(t, b["answers"])
        db.update(tid, status="claude", feedback=note, problem="")
        db.log(tid, "me", "请 Claude 先问我几个问题" if not t["interview"] else "请 Claude 再多问几个")
    elif action == "send_script":        # 选题 → 派给 Claude 写脚本（也用于「让 Claude 改脚本」）
        if st == "idea":
            if "answers" in b:
                t = save_answers(t, b["answers"])
            answered = [x for x in t["interview"] if (x.get("a") or "").strip()]
            if not (t["idea"] or "").strip() and not answered:
                raise Refused("先写几句你的想法，或者回答 Claude 的提问，它才知道要讲什么")
        else:
            need("script", "review", "problem")
        db.update(tid, stage="script", status="claude", feedback=note, problem="")
        sp = t["script_parts"] or {}
        if st == "script" and sp.get("phase") == "final":
            if b.get("reselect"):      # 回去重新选段
                db.update(tid, script_parts=dict(sp, phase=""), status="review", script=assemble(sp))
                db.log(tid, "me", "回去重新选几段")
                return db.get(tid)
            db.update(tid, script_parts=dict(sp, phase="proof"))
            db.log(tid, "me", f"让 Claude 改定稿：{note or '（没写意见）'}")
            return db.get(tid)
        db.log(tid, "me", "派给 Claude 写拍剪脚本" if st == "idea" else f"让 Claude 改脚本：{note or '（没写意见）'}")
    elif action == "approve_script":
        need("script", "review")
        sp = t["script_parts"] or {}
        parts = sp.get("parts") or []
        if parts and sp.get("phase") != "final":      # 分段选择题：每段都要定下来（选一个，或者不要），然后交给 Claude 通读定稿
            left = [p["title"] for p in parts if p.get("pick") is None]
            if left:
                raise Refused("还有没定的：" + "、".join(left[:4]) + ("…" if len(left) > 4 else "") + "。每段选一个写法，不想要的段点「这段不要」")
            if all(p["pick"] == SKIP for p in parts):
                raise Refused("每一段都不要的话，就没有稿子了")
            db.update(tid, script_parts=dict(sp, phase="proof"), script=assemble(sp), status="claude", feedback="", problem="")
            db.log(tid, "me", "每段都选好了，请 Claude 通读定稿、给剪辑方案")
            return db.get(tid)
        elif not (b.get("script") or t["script"]).strip():
            raise Refused("脚本是空的")
        elif b.get("script"):
            db.update(tid, script=str(b["script"])[:100000])
        folder(t, create=True)
        db.update(tid, stage="record", status="todo", feedback="")
        db.log(tid, "me", "确认了脚本，开始录制")
    elif action == "send_avatar":           # 不自己录：让数字分身 + 克隆的声音照着脚本出片
        need("record")
        folder(t, create=True)
        db.update(tid, status="claude", feedback=note, problem="")
        db.log(tid, "me", "派给 Claude 用数字分身和我的声音生成视频")
    elif action == "cancel_avatar":
        need("record", "claude", "problem")
        db.update(tid, status="review" if files(t)[RAW] else "todo", problem="")
        db.log(tid, "me", "改成自己录")
    elif action == "approve_record":
        need("record")
        if not files(t)[RAW]:
            raise Refused("素材文件夹里还没有视频。把录好的视频拖进来，或者直接拷到素材文件夹里")
        db.update(tid, stage="edit", status="claude", feedback=note, problem="")
        db.log(tid, "me", f"素材到齐（{len(files(t)[RAW])} 个文件），派给 Claude 用 ChatCut 剪辑")
    elif action == "redo_edit":
        need("edit", "review", "problem")
        db.update(tid, status="claude", feedback=note, problem="")
        db.log(tid, "me", f"让 Claude 改剪辑：{note or '（没写意见）'}")
    elif action == "approve_edit":
        need("edit", "review")
        db.update(tid, stage="publish", status="claude", publish_go=0, feedback="")
        db.log(tid, "me", "确认了成片，派给 Claude 写各平台文案")
    elif action == "redo_copy":
        need("publish", "review", "problem")
        db.update(tid, status="claude", publish_go=0, feedback=note, problem="")
        db.log(tid, "me", f"让 Claude 改文案：{note or '（没写意见）'}")
    elif action == "approve_publish":
        need("publish", "review")
        if b.get("publish"):
            save_copy(t, b["publish"])
        db.update(tid, status="claude", publish_go=1, feedback="")
        db.log(tid, "me", "确认了文案，派给 Claude 发布")
    elif action == "resolve":               # 卡住的问题我处理好了，让 Claude 接着做
        if ss != "problem":
            raise Refused("这个选题没有卡住")
        db.update(tid, status="claude", feedback=note or t["feedback"], problem="")
        db.log(tid, "me", f"处理好了，让 Claude 继续：{note or '（没写说明）'}")
    elif action == "mark_done":
        need("publish")
        db.update(tid, stage="done", status="todo", done_at=time.time())
        db.log(tid, "me", "标记为已发布")
    elif action == "back":                  # 退回上一关重做（比如重新录）
        order = ["idea", "script", "record", "edit", "publish", "done"]
        if st in ("idea",):
            raise Refused("已经是第一关了")
        prev = order[order.index(st) - 1]
        status = {"idea": "review" if t["interview"] else "todo", "script": "review" if t["script"] else "todo", "record": "todo",
                  "edit": "review" if t["edit_result"] else "todo", "publish": "review"}[prev]
        db.update(tid, stage=prev, status=status, problem="", publish_go=0, done_at=None)
        db.log(tid, "me", f"退回到「{STAGE_NAMES[prev]}」")
    else:
        raise Refused("未知操作")
    return db.get(tid)


LETTERS = "ABCD"
SKIP = -1      # pick 的特殊值：这一段用户不要
CTA_WORDS = {"点赞": "赞", "收藏": "收藏|藏起来|存下来", "评论": "评论|留言", "进群": "群"}   # 互动引导里必须出现的四个动作


def clean_parts(raw):
    """检查并整理 Claude 交来的分段脚本。"""
    if not isinstance(raw, list) or not 2 <= len(raw) <= 12:
        raise Refused("parts 要是 2–12 段的列表：第一段是开头，后面每段一个意思")
    out = []
    for n, p in enumerate(raw, 1):
        title = str((p or {}).get("title") or "").strip()[:60]
        opts = [o for o in ((p or {}).get("options") or []) if isinstance(o, dict) and str(o.get("text") or "").strip()]
        if not title:
            raise Refused(f"第 {n} 段缺 title（比如「开头」「第 2 段 · 我的麻烦」）")
        if not 2 <= len(opts) <= 4:
            raise Refused(f"「{title}」要给 2–4 个不同的写法（options），现在是 {len(opts)} 个")
        out.append({"title": title, "pick": None, "options": [
            {"text": str(o["text"]).strip()[:2000], "shoot": str(o.get("shoot") or "").strip()[:500],
             "edit": str(o.get("edit") or "").strip()[:500], "why": str(o.get("why") or "").strip()[:300]} for o in opts]})
    return out


def assemble(sp, notes=True):
    """把每一段选定的写法拼成一份完整的拍剪脚本（Markdown）。没选的段先用 A，不要的段跳过。"""
    lines = ["## 口播稿", ""]
    for p in (sp or {}).get("parts") or []:
        if p.get("pick") == SKIP:
            continue
        o = p["options"][p["pick"] if p.get("pick") is not None else 0]
        lines += [f"**{p['title']}**", o["text"]]
        if o.get("shoot"):
            lines.append(f"- 拍：{o['shoot']}")
        if o.get("edit"):
            lines.append(f"- 剪：{o['edit']}")
        lines.append("")
    if notes and (sp or {}).get("notes"):
        lines += [sp["notes"].strip(), ""]
    return "\n".join(lines)


def save_part(t, i, pick=None, texts=None):
    """用户在某一段里改了字、选了一个写法。"""
    sp = dict(t["script_parts"] or {})
    parts = [dict(p, options=[dict(o) for o in p["options"]]) for p in sp.get("parts") or []]
    if not 0 <= i < len(parts):
        raise Refused("找不到这一段，刷新一下页面")
    p = parts[i]
    for k, text in enumerate(texts or []):
        if k < len(p["options"]) and str(text or "").strip():
            p["options"][k]["text"] = str(text).strip()[:2000]
    if pick is not None:
        if pick == SKIP and "互动引导" in p["title"]:
            raise Refused("「互动引导」是你定的每条视频都要有的一段，不能跳过。嫌长可以选最短的那个写法，或者直接在框里删改")
        if pick != SKIP and not 0 <= pick < len(p["options"]):
            raise Refused("没有这个选项")
        p["pick"] = pick
        sp["phase"] = ""      # 改了选择，之前的定稿就不算数了
    sp["parts"] = parts
    db.update(t["id"], script_parts=sp, script=assemble(sp))
    return db.get(t["id"])


def save_answers(t, answers):
    """把用户对访谈问题的回答存进去（按顺序对应）。"""
    iv = [dict(x) for x in t["interview"]]
    for i, a in enumerate(answers or []):
        if i < len(iv):
            iv[i]["a"] = str(a or "")[:5000]
    db.update(t["id"], interview=iv)
    return db.get(t["id"])


def save_copy(t, publish):
    cur = dict(t["publish"] or {})
    for p, v in (publish or {}).items():
        if p in config.PLATFORMS and isinstance(v, dict):
            row = dict(cur.get(p) or {})
            for k in ("title", "body", "tags"):
                if k in v:
                    row[k] = str(v[k])[:5000]
            cur[p] = row
    db.update(t["id"], publish=cur)


# ---------------------------------------------------------------- Claude 交回来的东西
def claude(t, kind, b):
    tid, st, ss = t["id"], t["stage"], t["status"]

    def need(stage):
        if st != stage or ss not in ("claude", "problem"):
            raise Refused(f"这个选题现在在「{STAGE_NAMES[st]}」关、状态是 {ss}，不是在等你做这一步。"
                          f"重新读一次任务说明：/api/claude/task/{tid}")

    if kind == "start":
        db.log(tid, "claude", f"接单了：{STAGE_NAMES[st]}")
        return db.get(tid)
    if kind == "note":
        db.log(tid, "claude", str(b.get("text") or "")[:2000])
        return db.get(tid)
    if kind == "problem":
        msg = str(b.get("message") or "").strip()
        if not msg:
            raise Refused("message 不能为空：写清楚卡在哪、需要用户做什么")
        db.update(tid, status="problem", problem=msg[:3000])
        db.log(tid, "claude", f"卡住了：{msg}")
        diag.log(f"选题 #{tid} 在 {st} 关卡住")
        return db.get(tid)
    if kind == "questions":
        need("idea")
        qs = [x for x in (b.get("questions") or []) if isinstance(x, dict) and str(x.get("q") or "").strip()]
        if not 2 <= len(qs) <= 6:
            raise Refused("questions 要 2–6 个，每个是 {\"q\": \"问题\", \"why\": \"为什么问 / 可以怎么答的提示\"}")
        kept = [x for x in t["interview"] if (x.get("a") or "").strip()]   # 已经答过的留着，新问题接在后面
        iv = kept + [{"q": str(x["q"]).strip()[:500], "why": str(x.get("why") or "").strip()[:500], "a": ""} for x in qs]
        db.update(tid, interview=iv, status="review", problem="")
        db.log(tid, "claude", f"问了你 {len(qs)} 个问题，等你回答")
        return db.get(tid)
    if kind == "script":
        need("script")
        if "parts" not in b:
            raise Refused("请按分段选择题的形式交：body 里要有 parts（见任务说明）。读 /api/claude/task/" + str(tid))
        parts = clean_parts(b["parts"])
        cta = [p for p in parts if "互动引导" in p["title"]]
        if not cta:
            raise Refused("少了「互动引导」这一段。用户要求每条脚本都要引导点赞、收藏、评论、进群，每个动作给观众一个好处："
                          "加一段，title 里带「互动引导」，给 3–4 个写法（见任务说明第 7 条）")
        for p in cta:
            for k, x in enumerate(p["options"]):
                miss = [name for name, word in CTA_WORDS.items() if not re.search(word, x["text"])]
                if miss:
                    raise Refused(f"「{p['title']}」的写法 {LETTERS[k]} 里少了：{'、'.join(miss)}。"
                                  "每个写法都要把点赞、收藏、评论、进群四个动作和各自的好处说全（见任务说明第 7 条）")
        # 用户上一版已经选定、这一版又原样保留的段，选择不用重来
        old = {p["title"]: p for p in (t["script_parts"] or {}).get("parts") or []}
        for p in parts:
            was = old.get(p["title"])
            if was and was.get("pick") is not None and [x["text"] for x in was["options"]] == [x["text"] for x in p["options"]]:
                p["pick"] = was["pick"]
        sp = {"parts": parts, "notes": str(b.get("notes") or "").strip()[:20000]}
        db.update(tid, script_parts=sp, script=assemble(sp), status="review", problem="")
        db.log(tid, "claude", f"交了拍剪脚本（{len(sp['parts'])} 段，每段几个写法），等你一段一段选")
        return db.get(tid)
    if kind == "final":
        need("script")
        sp = t["script_parts"] or {}
        if sp.get("phase") != "proof":
            raise Refused("现在不是通读定稿这一步。重新读一次任务说明：/api/claude/task/" + str(tid))
        s = str(b.get("script") or "").strip()
        miss = [h for h in ("## 定稿口播稿", "## 改了哪些地方", "## 剪辑方案") if h not in s]
        if len(s) < 50 or miss:
            raise Refused("定稿里少了这几节：" + "、".join(miss or ["正文"]) + "。按任务说明里的结构交")
        db.update(tid, script=s[:100000], script_parts=dict(sp, phase="final"), status="review", problem="")
        db.log(tid, "claude", "通读完了，交了定稿和剪辑方案，等你最后确认")
        return db.get(tid)
    if kind == "avatar":
        need("record")
        f = str(b.get("file") or "").strip()
        raw = folder(t, create=True) / RAW
        if not f or not Path(f).is_file() or raw.resolve() not in Path(f).resolve().parents:
            raise Refused(f"file 找不到，或者不在素材文件夹里：请把生成的视频存到 {raw}，再把完整路径填进来")
        db.update(tid, status="review", problem="")
        db.log(tid, "claude", f"数字分身视频生成好了：{Path(f).name}。{str(b.get('summary') or '')[:500]}")
        return db.get(tid)
    if kind == "edit":
        need("edit")
        final = str(b.get("final_file") or "").strip()
        if not final or not Path(final).is_file():
            raise Refused(f"final_file 找不到：请把成片导出到 {folder(t) / FINAL} 里，再把完整路径填进来")
        res = {"final_file": final, "chatcut_url": str(b.get("chatcut_url") or ""),
               "summary": str(b.get("summary") or "")[:5000], "at": time.time()}
        db.update(tid, edit_result=res, status="review", problem="")
        db.log(tid, "claude", "剪好了，成片等你确认")
        return db.get(tid)
    if kind == "copy":
        need("publish")
        if t["publish_go"]:
            raise Refused("文案已经确认过了，现在是发布阶段：发完一个平台就调用 published")
        pub = b.get("platforms") or {}
        missing = [config.PLATFORMS[p] for p in t["platforms"] if not (pub.get(p) or {}).get("body")]
        if missing:
            raise Refused("这些平台还没写正文（body）：" + "、".join(missing))
        save_copy(t, pub)
        db.update(tid, status="review", problem="")
        db.log(tid, "claude", "写好了各平台文案，等你确认")
        return db.get(tid)
    if kind == "published":
        need("publish")
        if not t["publish_go"]:
            raise Refused("用户还没确认文案，不能发布。先交文案（copy），等用户在工作台点确认")
        p = b.get("platform")
        if p not in t["platforms"]:
            raise Refused(f"platform 要是这几个之一：{', '.join(t['platforms'])}")
        pub = dict(t["publish"] or {})
        row = dict(pub.get(p) or {})
        row.update({"url": str(b.get("url") or ""), "published_at": time.time()})
        pub[p] = row
        done = all((pub.get(x) or {}).get("published_at") for x in t["platforms"])
        db.update(tid, publish=pub, **({"stage": "done", "status": "todo", "done_at": time.time()} if done else {}))
        db.log(tid, "claude", f"发到了{config.PLATFORMS[p]}" + (f"：{row['url']}" if row["url"] else ""))
        if done:
            db.log(tid, "app", "所有平台都发完了")
        return db.get(tid)
    raise Refused("未知操作：可以用 start / note / problem / questions / script / avatar / edit / copy / published")


def add_lesson(text):
    """Claude 复盘后记一条经验。只留最近 40 条，免得越来越长。"""
    text = " ".join(str(text or "").split())[:300]
    if len(text) < 6:
        raise Refused("text 太短：写一句具体的、下次能照着做的经验")
    lines = [x for x in config.load().get("lessons", "").splitlines() if x.strip()]
    lines.append(f"- {time.strftime('%m-%d')} {text}")
    config.save({"lessons": "\n".join(lines[-40:])})
    return {"saved": True, "count": len(lines[-40:])}


def _memory():
    s = config.load()
    out = ""
    if s.get("style_notes", "").strip():
        out += f"\n## 用户的风格（每条视频都要遵守）\n\n{s['style_notes'].strip()}\n"
    if s.get("lessons", "").strip():
        out += f"\n## 经验本（以前踩过的坑，别再犯）\n\n{s['lessons'].strip()}\n"
    return out


LESSON_HELP = """
## 做完后：记一条经验

如果这次用户的修改意见，或者你自己踩的坑，**下次别的选题也用得上**（比如「开头不要自我介绍」「字幕不要挡脸」「某个工具要先做某一步」），
记进经验本：`POST {base}/api/claude/lesson`，body `{{"text": "一句具体的、能照着做的话"}}`。只对这一条视频有用的不要记。
"""


# ---------------------------------------------------------------- 派单说明（给 Claude 读的）
def instruction(t, base):
    """一句话，用户复制后粘贴给 Claude。"""
    return (f"请接一下口播工作台的单：选题 #{t['id']}「{t['title']}」（{STAGE_NAMES[t['stage']]}）。"
            f"先读 {base}/api/claude/task/{t['id']} 拿到完整说明，照着做，做完按说明交回工作台。")


def _post_help(base, tid):
    return f"""
## 怎么交回工作台

工作台在本机 {base}。交东西都是 POST JSON。中文内容先写进一个 UTF-8 的 .json 文件再发，避免命令行把中文弄乱：

    curl -s -X POST {base}/api/claude/{tid}/<动作> -H "Content-Type: application/json" --data-binary @body.json

- 开始做之前先发一次 `start`（body 写 `{{}}`），用户就知道你接单了
- 过程中想留一句进度：`note`，`{{"text": "……"}}`
- **遇到做不了、需要用户帮忙的事**（没登录、素材有问题、工具报错两次以上）：`problem`，`{{"message": "卡在哪 + 需要用户做什么"}}`，然后停下来，不要硬做
- 返回里有 `error` 就说明没交上，按它说的改了再交
"""


def task_text(t, base):
    tid, st, ss = t["id"], t["stage"], t["status"]
    head = f"# 口播工作台 · 选题 #{tid}「{t['title']}」\n\n当前关卡：{STAGE_NAMES[st]}（状态 {ss}）\n"
    if ss not in ("claude", "problem") or st == "done":
        return head + "\n这个选题现在**不需要你做什么**（在等用户）。告诉用户这一点就好。\n"
    head += _memory()
    idea = f"\n## 用户的想法\n\n{t['idea'] or '（没写）'}\n"
    fb = f"\n## 用户这次的修改意见（最重要，优先照这个改）\n\n{t['feedback']}\n" if t["feedback"] else ""
    prob = f"\n## 上次卡住的问题\n\n{t['problem']}\n\n用户已经处理过了，接着做。\n" if t["problem"] else ""
    s = config.load()

    qa = ""
    if t["interview"]:
        qa = "\n## 访谈（用户亲口回答的，写稿最重要的依据）\n\n" + "\n\n".join(
            f"**问：{x['q']}**\n答：{(x.get('a') or '').strip() or '（没答）'}" for x in t["interview"]) + "\n"

    if st == "idea":
        return head + idea + qa + fb + prob + f"""
## 你要做的：先采访用户，**这一步不写脚本**

用户给了一个选题。动笔之前，你要像一个好编导一样先把他问清楚：稿子抓不抓人，取决于他自己的动机和经历，这些只有他知道，不能替他编。

问 3–5 个问题，交回工作台，用户会在工作台里一条一条回答。要求：

- **围绕这个选题来问，不要问放之四海皆准的套话。** 先读上面用户已经写的想法，已经说清楚的不要再问
- 一定要覆盖这三件事（已经知道的除外）：
  1. **为什么**：他为什么要做这件事 / 讲这个话题？当时遇到了什么事？
  2. **痛点**：这解决的是谁的什么麻烦？没有它的时候，那个人是怎么凑合的、有多难受？
  3. **故事和细节**：过程里有什么具体的经历、数字、翻车、意外，是别人讲不出来的？
- 其余可以问：想讲给谁听、希望观众看完做什么、有没有一句他自己常说的话
- 每个问题一句大白话，像朋友聊天，一次只问一件事。不要用「请阐述」「核心价值」这种词
- 每个问题配一句 `why`：告诉他为什么问这个，或者给一个「可以这样答」的例子，让他好开口
- 涉及事实的地方（是不是他自己做的、数据是多少）如果拿不准，直接问，不要猜

交回：`questions`，body 是 `{{"questions": [{{"q": "问题", "why": "提示"}}, ...]}}`
交完就停下，告诉用户去工作台回答。用户答完会再派一张写脚本的单。
""" + _post_help(base, tid)

    if st == "script" and (t["script_parts"] or {}).get("phase") == "proof":
        return head + fb + prob + qa + f"""
## 要做的事：通读定稿 + 给出剪辑方案

用户已经一段一段选完了（有的段他改过字，有的段他选择不要）。下面是他选出来拼成的全文。**这是他定下来的内容，你的任务是把关，不是重写。**

{assemble(t["script_parts"], notes=False)}

### 第一步：通读，挑错

稿子是几段拼起来的，最容易出问题的是衔接。逐句检查：

- 错别字、标点（口播稿标点就是气口：该停的地方有没有句号，一口气念不完的长句要断开）
- 语句通不通顺，读出来别不别扭；段和段之间接不接得上（上一段的最后一句和下一段的第一句连起来念一遍）
- 有没有前后重复说同一件事、同一个词连着出现好几次
- 事实前后一致不一致（数字、名字、说法）
- 点赞、收藏、评论、进群四个动作和各自的好处还在不在
- 用户跳过了某一段的话，前后还接不接得上

**改动要小**：只改错的和不顺的，不改意思，不换掉用户自己的说法，不加新内容。没问题就不改，老实说「没有要改的」。
每一处改动都要列出来：原来怎么写 → 改成什么 → 为什么。拿不准的事实不要自己改，列进「需要你确认」。

### 第二步：告诉用户你打算怎么剪

用户要在这里看到你的剪辑想法，同意了才往下走。按这条视频的内容具体写，不要写放之四海而皆准的套话：

- **出镜方式**：看上面「用户的风格」里有没有说用数字人（数字分身 + 他自己的声音）。是的话按数字人来设计：数字人画面占多少、什么时候切走
- **整体节奏**：大概多长、哪里快哪里慢、几秒换一次画面
- **每一段的画面**：哪段是人、哪段是录屏 / B-roll / 动画，要用户提前准备什么素材（比如要录哪几段屏）
- **字幕**：样式、哪些词要放大强调
- **BGM**：什么风格和情绪、音量大概多少、从哪里进、哪里收、哪里要压低或停一下
- **音效**：哪几个点用什么音效（转场、强调、点击、图标弹出），宁少勿多
- **封面和标题**：一个想法就行
- 风格本里如果已经定了固定的 BGM / 音效 / 包装，就照那个用，并说明你用了哪条；没有定的地方，说你的想法，并在最后提一句「这些如果满意可以固定下来，以后每条都这样」

### 交回

`final`，body 是 `{{"script": "<整份 Markdown>"}}`，结构固定：

    ## 定稿口播稿
    **开头**
    口播词……
    - 拍：……
    - 剪：……
    （每一段都这样，保留用户选的那个写法的拍 / 剪提示，可以按你的剪辑方案微调）

    ## 改了哪些地方
    1. 第 2 段：「原来的话」→「改后的话」。原因
    （没有就写「通读了一遍，没有要改的」）

    ## 需要你确认
    （没有就不写这一节）

    ## 剪辑方案
    ……

    ## 预计时长
""" + _post_help(base, tid) + (LESSON_HELP.format(base=base) if t["feedback"] else "")

    if st == "script":
        prev = ""
        old = (t["script_parts"] or {}).get("parts") or []
        if old:      # 上一版是选择题：告诉 Claude 用户每段选了哪个、改成了什么
            rows = []
            for p in old:
                rows.append(f"**{p['title']}**" + ("（用户还没选）" if p.get("pick") is None else "（用户说这段不要：新一版里去掉它，或者换个角度重写）" if p.get("pick") == SKIP else ""))
                for k, o in enumerate(p["options"]):
                    mark = " ← 用户选了这个" if p.get("pick") == k else ""
                    rows.append(f"- {LETTERS[k]}{mark}：{o['text']}")
            prev = "\n## 上一版脚本（用户选过、改过的字都在里面；他选定的写法尽量保留，只改他提了意见的地方）\n\n" + "\n".join(rows) + "\n"
        elif t["script"]:
            prev = f"\n## 上一版脚本\n\n{t['script']}\n"
        return head + idea + qa + fb + prob + prev + f"""
## 你要做的：写一份口播「拍剪脚本」

用户是做口播 / 知识分享的博主，痛点是「稿子不够抓人」。

**稿子要从访谈里长出来**：钩子、例子、故事尽量用用户亲口说的经历和原话，不要用说明书式的功能介绍顶替。
访谈和想法里没有的事实不要编；确实需要但不知道的，写进「自审」最后的「需要你确认」里。按这个顺序做：

用户要的交稿形式是**逐段选择题**：工作台会把稿子一段一段摆给他，每段几个写法（A / B / C / D），他可以直接改字，选定一个就跳到下一段。所以你交的不是一整篇，而是「每段几个可选的写法」。

1. **先定骨架**：整条 60–120 秒（约 250–450 字），拆成「开头」加 4–8 段，每段一个意思（比如：我的麻烦 / 所以我做了什么 / 举个例子 / 怎么用 / 收尾）
2. **开头给 3–4 个写法**，风格要真的不一样（反常识 / 代价型 / 直击痛点 / 悬念型 / 身份反差 里挑）。把你最推荐的放在 A
3. **后面每段给 2–3 个写法**：是不同的角度、例子、长短或语气，不是换几个近义词。每个写法单独拿出来都要能接上前后段（因为用户会自由组合）。最推荐的放 A
4. 全部写成口语：短句、好念、不用书面词
5. **每个写法都带上自己的拍摄提示和剪辑提示**：`shoot` 一句怎么拍（景别、表情、手势、要不要停顿）；`edit` 一句怎么剪（强调哪个字幕关键词、配什么 B-roll / 动画 / 音效）。
   录制方式是「说错了停一下、整句重说」，后期会自动去掉重复的那遍
6. 每个写法可以带一句 `why`（给用户看的大白话：这个写法好在哪、适合什么时候选）。不超过 30 个字
7. **必须有一段「互动引导」**（title 里带「互动引导」四个字）。这是用户定的硬规则：每条视频都要引导观众做四个动作，**点赞、收藏、评论、进群**，
   而且每个动作都要给观众一个「对他有什么好处」的理由（奖励），不能只喊「求三连」。少一个动作工作台不收。
   - 四个奖励都要从这条视频的内容里长出来。用户自己举的例子（讲他做的一个找剧工具的那条）：
     点赞 → 「让我知道有很多人喜欢，我就持续更新它」；收藏 → 「这条视频以后不会找不着」；
     评论 → 「说说你更喜欢哪个题材，我优先去搜罗那一类」；进群 → 「我会在群里发网址，进群就能拿到」
   - 进群的奖励必须是真能兑现的东西（链接、资料、安装包、更新通知、答疑）。访谈和想法里没说群里发什么，就写一个最合理的，并在「需要你确认」里问用户
   - 给 3–4 个写法，**每个写法都要把四个动作和各自的好处说全**，区别在说法上：
     一条一条说清楚的 / 压得最短的（四句以内，一口气说完）/ 把最重要的那个动作放最前面强调的 / 更像聊天的
   - 口语、短句，整段控制在 15 秒左右（60–90 字）。四件事说得越快越好，别让它变成念广告
   - 这一段通常放在收尾前。收尾段就不要再重复这四件事，只留一句干脆的结束语；别的段里也不要另外再求赞
8. **请一个新的审稿人审一遍**：写完后开一个全新的子代理（它没看过你的思路，不会被带偏），把每段的 A 写法连成一篇给它，让它扮演手指随时要划走的观众，
   指出 3 处最可能让人划走的地方、哪句不像人话。你再照着改（其他写法里同样的毛病也一起改）。没法开子代理就自己审，但要在「自审」里说明
9. `notes` 里用 Markdown 写：`## 自审`（审稿人指出了什么、你怎么改的）、`## 需要你确认`（拿不准的事实）、`## 预计时长`

交回：`script`，body 是

    {{"parts": [
        {{"title": "开头", "options": [
            {{"text": "口播词", "shoot": "怎么拍", "edit": "怎么剪", "why": "为什么推荐"}},
            {{"text": "另一个写法", "shoot": "…", "edit": "…", "why": "…"}}]}},
        {{"title": "第 1 段 · 我的麻烦", "options": [ … 2–3 个 … ]}}
     ],
     "notes": "## 自审\\n…"}}

`title` 用「开头」「第 1 段 · 小标题」「收尾」这样的写法，用户靠它知道自己选到哪了。
""" + _post_help(base, tid) + (LESSON_HELP.format(base=base) if t["feedback"] else "")

    if st == "record":
        raw = folder(t, create=True) / RAW
        return head + fb + prob + f"""
## 拍剪脚本（用户确认过的）

{t['script']}

## 你要做的：用用户的数字分身 + 用户自己的声音，把口播稿生成视频

用户这条不想自己录。先加载 Skill `chatcut:chatcut-plugin-basics-claude`，再按 `chatcut:digital-human`（数字人）和 `chatcut:voice`（声音克隆）的说明做：

1. 只取脚本里「口播稿」的台词（不要把「拍：」「剪：」提示、标题、自审念出来），用用户选定的那个开头
2. 找用户已经存好的数字分身和克隆声音。**没有就停下来发 `problem`**：告诉用户需要先准备一段 1–2 分钟的正面口播视频（做分身）和一段干净的录音（克隆声音），并且必须是用户本人、本人同意。不要用别人的脸或声音，也不要用官方形象顶替
3. 生成会花 ChatCut 积分：**先估价，在对话里告诉用户大概花多少、等用户说「好」再生成**
4. 竖屏 9:16。生成后把视频下载到 `{raw}`，文件名 `数字分身.mp4`（已有就加 -v2）
5. 交回：`avatar`，body 是 `{{"file": "<视频完整路径>", "summary": "<用了哪个分身、哪个声音、时长、花了多少积分>"}}`
""" + _post_help(base, tid)

    if st == "edit":
        fs = files(t)
        raw = "\n".join(f"- {f['path']}（{f['size'] / 1024 ** 2:.0f} MB）" for f in fs[RAW]) or "- （没有文件！先 problem 告诉用户）"
        out = folder(t) / FINAL
        prev = ""
        if t["edit_result"]:
            prev = f"\n## 上一版剪辑\n\nChatCut 项目：{t['edit_result'].get('chatcut_url') or '（没记）'}\n说明：{t['edit_result'].get('summary', '')}\n**在上一版的 ChatCut 项目上改**，不要从头再剪。\n"
        return head + fb + prob + prev + f"""
## 素材（用户录好的原始视频）

{raw}

## 拍剪脚本（用户确认过的）

{t['script']}

## 你要做的：用 ChatCut 剪成成片

1. 先加载 ChatCut 插件的说明（Skill `chatcut:chatcut-plugin-basics-claude`），口播的剪法看 `chatcut:talking-head-guide`
2. 新建 ChatCut 项目，名字叫「口播工作台 #{tid} {t['title']}」，把上面的素材导入（导入方法看 `chatcut:asset-import`）
3. 粗剪：按脚本的顺序，去掉口误、重复说的句子（保留最后一遍好的）、口癖和长停顿
4. 包装：按脚本里的「剪：」提示加字幕（关键词强调）、需要的 B-roll 或动画；竖屏 9:16
5. 交之前先像观众一样看一遍：抽看成片的画面（开头 3 秒、每个包装出现的地方、结尾），检查字幕有没有挡脸、有没有错字、有没有黑屏或跳帧。有条件就让一个新的子代理来看
6. 导出成片，**存到 `{out}`**，文件名用 `成片.mp4`（已有就加版本号，比如 `成片-v2.mp4`）
7. 交回：`edit`，body 是 `{{"final_file": "<成片完整路径>", "chatcut_url": "<ChatCut 项目链接>", "summary": "<剪了什么、去掉了什么、哪里需要用户特别看一眼>"}}`

ChatCut 没登录、导入失败、导出失败这类事，不要绕过去，发 `problem` 告诉用户。
""" + _post_help(base, tid) + LESSON_HELP.format(base=base)

    if st == "publish":
        names = "、".join(config.PLATFORMS[p] for p in t["platforms"])
        final = (t["edit_result"] or {}).get("final_file", "")
        if not t["publish_go"]:
            lang = {"zh": "中文", "en": "英文", "zh+en": "中文为主，末尾附一句英文"}.get(s.get("x_lang"), "中文")
            prev = ""
            if t["publish"]:
                import json
                prev = f"\n## 上一版文案\n\n```json\n{json.dumps(t['publish'], ensure_ascii=False, indent=2)}\n```\n"
            return head + fb + prob + prev + f"""
## 拍剪脚本

{t['script']}

## 成片

{final}

## 你要做的：写各平台文案（这一步**不发布**）

平台：{names}

- 抖音 `douyin`：标题 ≤ 30 字，有钩子；正文 1–3 句；5 个左右话题标签
- 小红书 `xiaohongshu`：标题 ≤ 20 字，口语、有情绪；正文分段、可以带少量 emoji，结尾引导互动；5–8 个标签
- X `x`：{lang}；正文 ≤ 260 字符；1–2 个标签

交回：`copy`，body 是
`{{"platforms": {{"douyin": {{"title": "", "body": "", "tags": "#a #b"}}, "xiaohongshu": {{...}}, "x": {{...}}}}}}`
（只写上面列出的平台。）用户确认后会再派一次单，让你去发布。
""" + _post_help(base, tid)
        import json
        left = [p for p in t["platforms"] if not (t["publish"].get(p) or {}).get("published_at")]
        return head + prob + f"""
## 成片

{final}

## 用户确认过的文案

```json
{json.dumps({p: t['publish'].get(p) for p in left}, ensure_ascii=False, indent=2)}
```

## 你要做的：发布到 {"、".join(config.PLATFORMS[p] for p in left)}

用户已经在工作台确认了文案。用浏览器（用户自己登录好的 Chrome）打开各平台的创作者后台：

- 抖音：https://creator.douyin.com/creator-micro/content/upload
- 小红书：https://creator.xiaohongshu.com/publish/publish
- X：https://x.com/compose/post

每个平台：上传成片 → 填标题、正文、标签 → **点「发布」之前，在对话里跟用户说一声要发哪个平台、等用户回「好」再点**。

- 发完一个平台就交一次：`published`，body 是 `{{"platform": "douyin", "url": "<作品链接，拿不到就留空>"}}`
- 没登录、要验证码、要人脸、上传失败：发 `problem`，请用户处理，不要自己去输密码或验证码
- 全部发完后做一次复盘：这条从脚本到发布，哪里返工了、为什么。值得留下的记进经验本
""" + _post_help(base, tid) + LESSON_HELP.format(base=base)
    return head + "\n这个选题现在不需要你做什么。\n"


def next_text(topics, base):
    waiting = [t for t in topics if t["stage"] != "done" and t["status"] == "claude"]
    if not waiting:
        return "# 口播工作台\n\n现在没有派给你的单。告诉用户：没有待办，所有选题都在等用户自己操作。\n"
    lines = "\n".join(f"- 选题 #{t['id']}「{t['title']}」· {STAGE_NAMES[t['stage']]}"
                      f"{'（发布）' if t['stage'] == 'publish' and t['publish_go'] else ''} → {base}/api/claude/task/{t['id']}"
                      for t in waiting)
    return f"""# 口播工作台 · 待接的单（{len(waiting)} 个）

{lines}

一个一个来：读对应链接里的说明，做完交回，再做下一个。先做最上面的。
"""
