"""选题怎么从一关走到下一关；视频文件放在哪；派给 Claude 的单子怎么写。"""
import os
import re
import time
from pathlib import Path

from . import config, db, diag

STAGE_NAMES = {"idea": "选题", "script": "拍剪脚本", "record": "录制", "edit": "ChatCut 剪辑", "publish": "分发", "done": "已发布"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".wmv", ".flv"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac"}
RAW, ROUGH, FINAL = "素材", "初剪", "成片"
SUBS = (RAW, ROUGH, FINAL)   # 录下来的 / 剪到一半的 / 最终成品


class Refused(Exception):
    """这一步现在不能做：消息直接给用户或 Claude 看。"""


# ---------------------------------------------------------------- 文件夹
def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name).strip(" .")
    return name[:40] or "未命名"


def folder(t, create=False) -> Path:
    p = Path(t["folder"]) if t.get("folder") else config.media_root() / f"{t['id']:03d}-{_safe(t['title'])}"
    if create:
        for sub in SUBS:
            (p / sub).mkdir(parents=True, exist_ok=True)
        if not t.get("folder"):
            db.update(t["id"], folder=str(p))
            t["folder"] = str(p)
    return p


def files(t):
    """素材、初剪、成片文件夹里现在有什么（直接读硬盘：你手动拷进去的也算）。"""
    out = {s: [] for s in SUBS}
    base = folder(t)   # 还没登记过文件夹的选题，也去默认位置看一眼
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
    base = folder(t).resolve()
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
    elif action == "send_critic":           # 成片剪好了：请一个没参与剪辑的审核员看一遍、提意见（只提意见，不动片子）
        need("edit", "review")
        if not (t["edit_result"] or {}).get("final_file"):
            raise Refused("还没有成片，先让 Claude 剪出来")
        db.update(tid, status="claude", critique={"job": True}, feedback=note, problem="")
        db.log(tid, "me", "请审核员看一遍成片、提意见")
    elif action == "cancel_critic":
        need("edit", "claude", "problem")
        if not (t["critique"] or {}).get("job"):
            raise Refused("现在没有在等审核")
        db.update(tid, status="review", critique={}, problem="")
        db.log(tid, "me", "不等审核了")
    elif action == "critic_pick":           # 勾选 / 取消一条审核意见（勾上的才会派给 Claude 改）
        need("edit", "review")
        cr = dict(t["critique"] or {})
        cr["items"] = [dict(x, pick=bool(b.get("on"))) if x["id"] == b.get("id") else x for x in cr.get("items") or []]
        db.update(tid, critique=cr)
    elif action == "redo_edit":
        need("edit", "review", "problem")
        cr = t["critique"] or {}
        if b.get("from_critic"):            # 把勾选的审核意见派给 Claude 改
            picked = [x for x in cr.get("items") or [] if x.get("pick")]
            if not picked and not note:
                raise Refused("先勾上想改的意见，或者自己写一句想怎么改")
            lines = [f"{i}. " + (f"[{x['at']}] " if x.get("at") else "") + f"{x['problem']} → {x['fix']}" for i, x in enumerate(picked, 1)]
            note = ("审核员提的意见里，我勾了这几条要改（没勾的不要动）：\n" + "\n".join(lines) if lines else "") + (f"\n\n我自己补充：{note}" if note and lines else note if not lines else "")
            db.log(tid, "me", f"按审核意见让 Claude 改剪辑：{len(picked)} 条" + ("，另有补充" if b.get("feedback") else ""))
        else:
            db.log(tid, "me", f"让 Claude 改剪辑：{note or '（没写意见）'}")
        db.update(tid, status="claude", feedback=note[:5000], problem="", critique=dict(cr, job=False))
    elif action == "set_final":             # 成片文件夹里有好几版：我指定发哪一版
        if st not in ("edit", "publish") or (st == "edit" and ss != "review") or not t["edit_result"]:
            raise Refused("成片确认之前、或者已经发完之后，换不了版本。刷新一下页面看看")
        f = resolve_media(t, str(b.get("rel") or ""))
        if not f or f.parent.name != FINAL or f.suffix.lower() not in VIDEO_EXT:
            raise Refused("只能选「成片」文件夹里的视频。刷新一下页面再试")
        new = str(folder(t) / FINAL / f.name)
        if new != t["edit_result"].get("final_file"):
            db.update(tid, edit_result=dict(t["edit_result"], final_file=new), **({"critique": {}} if st == "edit" else {}))
            db.log(tid, "me", f"要发的成片换成了 {f.name}")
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
    elif action.startswith("recap_"):       # 发布之后：看数据、回评论
        return recap_act(t, action, b)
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
CRITIC_LEVELS = {"must": "建议必改", "should": "值得改", "nice": "可改可不改"}     # 审核意见的轻重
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


def set_platforms(t, plats):
    """改这条要发到哪些平台。文案确认之后才加的平台还没有文案：退回去让 Claude 补写，用户再确认一次。"""
    tid, old = t["id"], t["platforms"]
    if plats == old:
        return
    db.update(tid, platforms=plats)
    if t["stage"] != "publish":
        return
    pub = t["publish"] or {}
    names = "、".join(config.PLATFORMS[p] for p in plats)
    new = [p for p in plats if p not in old and not (pub.get(p) or {}).get("body")]
    if new and (t["publish_go"] or t["status"] in ("review", "problem")):
        db.update(tid, status="claude", publish_go=0, problem="",
                  feedback="新加了平台：" + "、".join(config.PLATFORMS[p] for p in new) + "。只补写新加平台的文案，其他平台的文案原样带回，不要改。")
        db.log(tid, "me", f"发布平台改成：{names}。新加的平台还没有文案，派给 Claude 补写")
    elif t["publish_go"] and all((pub.get(p) or {}).get("published_at") for p in plats):
        db.update(tid, stage="done", status="todo", done_at=time.time())
        db.log(tid, "me", f"发布平台改成：{names}")
        db.log(tid, "app", "所有平台都发完了")
    else:
        db.log(tid, "me", f"发布平台改成：{names}")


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
        job = t.get("recap_job") if st == "done" else ""
        db.log(tid, "claude", f"接单了：{'复盘 · ' + RECAP_JOBS[job] if job else '审核成片' if is_critic(t) else STAGE_NAMES[st]}")
        return db.get(tid)
    if kind == "note":
        db.log(tid, "claude", str(b.get("text") or "")[:2000])
        return db.get(tid)
    if kind == "problem":
        msg = str(b.get("message") or "").strip()
        if not msg:
            raise Refused("message 不能为空：写清楚卡在哪、需要用户做什么")
        if st == "done":                 # 复盘里卡住：不动选题本身的状态，只记在复盘里
            if not t.get("recap_job"):
                raise Refused("这条已经发布了，现在没有派给你的活")
            db.update(tid, recap=dict(t["recap"] or {}, problem=msg[:3000], stuck=t["recap_job"]), recap_job="")
            db.log(tid, "claude", f"复盘卡住了：{msg}")
            diag.log(f"选题 #{tid} 复盘（{t['recap_job']}）卡住")
            return db.get(tid)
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
    if kind == "critique":
        need("edit")
        if not (t["critique"] or {}).get("job"):
            raise Refused("现在派给你的是剪辑，不是审核。重新读一次任务说明")
        raw = b.get("items")
        if not isinstance(raw, list) or len(raw) > 10:
            raise Refused("items 要是一个列表，最多 10 条：挑最值得改的，不要凑数")
        items = []
        for i, x in enumerate(raw):
            x = x if isinstance(x, dict) else {}
            prob, fix = str(x.get("problem") or "").strip()[:500], str(x.get("fix") or "").strip()[:500]
            if not prob or not fix:
                raise Refused(f"第 {i + 1} 条缺内容：每条都要有 problem（哪里不好、观众会怎么感觉）和 fix（具体怎么改）")
            lv = x.get("level") if x.get("level") in CRITIC_LEVELS else "should"
            items.append({"id": i + 1, "at": str(x.get("at") or "").strip()[:20], "level": lv, "problem": prob, "fix": fix, "pick": lv == "must"})
        verdict = str(b.get("verdict") or "").strip()[:1000]
        if not verdict:
            raise Refused("verdict 不能为空：用一两句话说这条片子现在能不能发、最该改的是什么")
        good = [str(g).strip()[:200] for g in (b.get("good") or []) if str(g).strip()][:5] if isinstance(b.get("good"), list) else []
        db.update(tid, critique={"job": False, "verdict": verdict, "good": good, "items": items, "at": time.time()}, status="review", problem="")
        db.log(tid, "claude", f"审核员看完了：提了 {len(items)} 条意见" if items else "审核员看完了：没有要改的")
        return db.get(tid)
    if kind == "edit":
        need("edit")
        if (t["critique"] or {}).get("job"):
            raise Refused("现在派给你的是审核：只提意见，不要动片子。交 critique，不是 edit")
        final = str(b.get("final_file") or "").strip()
        if not final or not Path(final).is_file():
            raise Refused(f"final_file 找不到：请把成片导出到 {folder(t) / FINAL} 里，再把完整路径填进来")
        res = {"final_file": final, "chatcut_url": str(b.get("chatcut_url") or ""),
               "summary": str(b.get("summary") or "")[:5000], "at": time.time()}
        db.update(tid, edit_result=res, status="review", problem="", critique={})     # 新的一版还没人审过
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
    if kind in ("stats", "comments", "replied"):
        return recap_claude(t, kind, b)
    if kind == "published" and st == "done":      # 已经发完的：补作品链接，或者补上定时发布实际发出去的时间
        p = b.get("platform")
        if p not in t["platforms"]:
            raise Refused(f"platform 要是这几个之一：{', '.join(t['platforms'])}")
        pub = dict(t["publish"] or {})
        row = dict(pub.get(p) or {})
        if str(b.get("url") or "").strip():
            row["url"] = str(b["url"]).strip()
        if b.get("live_at"):
            row["live_at"] = _epoch(b["live_at"])
        pub[p] = row
        db.update(tid, publish=pub)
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
        if b.get("live_at"):
            row["live_at"] = _epoch(b["live_at"])
        pub[p] = row
        done = all((pub.get(x) or {}).get("published_at") for x in t["platforms"])
        db.update(tid, publish=pub, **({"stage": "done", "status": "todo", "done_at": time.time()} if done else {}))
        db.log(tid, "claude", f"发到了{config.PLATFORMS[p]}" + (f"：{row['url']}" if row["url"] else ""))
        if done:
            db.log(tid, "app", "所有平台都发完了")
        return db.get(tid)
    raise Refused("未知操作：可以用 start / note / problem / questions / script / avatar / edit / critique / copy / published / stats / comments / replied")


# ---------------------------------------------------------------- 发布之后：复盘（看数据、回评论）
RECAP_PLATFORMS = ("douyin", "xiaohongshu")      # 用户只要分析这两个平台
METRICS = {"douyin": ("播放", "完播率", "2秒跳出率", "点赞", "评论", "收藏", "分享", "涨粉"),
           "xiaohongshu": ("曝光", "观看", "点击率", "点赞", "评论", "收藏", "涨粉")}
RECAP_JOBS = {"stats": "看数据", "comments": "读评论、起草回复", "send": "发评论回复"}
DAY = 86400


def _epoch(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise Refused("live_at 要是 Unix 时间（秒），比如 1797724800")
    if not 1.5e9 < x < 4e9:
        raise Refused("live_at 要是 Unix 时间（秒），比如 1797724800")
    return x


def recap_plats(t):
    return [p for p in RECAP_PLATFORMS if p in t["platforms"]]


def live_at(t):
    """这条视频真正发出去的时间：定时发布的看 live_at，否则就是交回「已发布」的时间。"""
    pub = t["publish"] or {}
    times = [(pub.get(p) or {}).get("live_at") or (pub.get(p) or {}).get("published_at") or 0 for p in t["platforms"]]
    return max(times, default=0) or t.get("done_at") or 0


def recap_due(t, now=None):
    """该提醒用户看数据了吗：发出去满 1 天看一次（d2），满 7 天再看一次（d7）。不用看了返回空。"""
    if t["stage"] != "done" or t.get("recap_job") or not recap_plats(t):
        return ""
    rc, live = t["recap"] or {}, live_at(t)
    age = (now or time.time()) - live
    if not live or age < DAY or age > 21 * DAY or rc.get("problem"):
        return ""
    want = "d7" if age >= 7 * DAY else "d2"
    after = live + (7 * DAY if want == "d7" else DAY)
    if want in (rc.get("skip") or []) or any((s.get("at") or 0) >= after for s in rc.get("stats") or []):
        return ""
    return want


def save_replies(t, rows):
    """用户在工作台里改回复的字、勾选发不发。已经发出去的不能再改。"""
    rc = dict(t["recap"] or {})
    by = {int(x["id"]): x for x in rows or [] if isinstance(x, dict) and str(x.get("id", "")).lstrip("-").isdigit()}
    out = []
    for c in rc.get("comments") or []:
        x = by.get(c["id"])
        if x and not c.get("sent_at"):
            c = dict(c)
            if "reply" in x:
                c["reply"] = str(x["reply"])[:500]
            if "send" in x:
                c["send"] = bool(x["send"])
        out.append(c)
    rc["comments"] = out
    db.update(t["id"], recap=rc)
    return db.get(t["id"])


def comment_to_topic(t, cid):
    """评论里有人问的问题，存成一个新选题。"""
    rc = dict(t["recap"] or {})
    c = next((c for c in rc.get("comments") or [] if c["id"] == cid), None)
    if not c:
        raise Refused("找不到这条评论，刷新一下页面再试")
    if c.get("topic") and db.get(c["topic"]):
        raise Refused("这条评论已经存成选题了")
    new = db.add(c["text"][:40], f"来自评论（{config.PLATFORMS[c['platform']]} · {c['author'] or '观众'}）：\n{c['text']}\n\n"
                                 f"原视频：选题 #{t['id']}「{t['title']}」", t["platforms"])
    db.log(new, "me", f"从选题 #{t['id']} 的评论里存下来的")
    rc["comments"] = [dict(x, topic=new) if x["id"] == cid else x for x in rc["comments"]]
    db.update(t["id"], recap=rc)
    return db.get(new)


def recap_act(t, action, b):
    tid = t["id"]
    if t["stage"] != "done":
        raise Refused("这条还没发布。发完之后才有数据和评论可看")
    if "comments" in b:
        t = save_replies(t, b["comments"])
    rc, job = dict(t["recap"] or {}), t.get("recap_job") or ""
    note = str(b.get("feedback") or "").strip()[:2000]
    if action == "recap_skip":
        due = recap_due(t)
        if due:
            rc["skip"] = sorted(set(rc.get("skip") or []) | {due})
            db.log(tid, "me", "这次的数据不看了")
    elif action == "recap_cancel":
        job, rc["problem"], rc["stuck"] = "", "", ""
        db.log(tid, "me", "取消了派给 Claude 的复盘")
    elif action == "recap_resume":
        if not rc.get("problem"):
            raise Refused("复盘现在没有卡住")
        job, rc["problem"], rc["note"] = rc.get("stuck") or "stats", "", note
        rc["stuck"] = ""
        db.log(tid, "me", f"处理好了，让 Claude 继续：{note or '（没写说明）'}")
    elif action in ("recap_stats", "recap_comments", "recap_send"):
        if not recap_plats(t):
            raise Refused("这条没发到抖音或小红书，复盘现在只看这两个平台")
        job = action[len("recap_"):]
        if job == "send":
            todo = [c for c in rc.get("comments") or [] if c.get("send") and (c.get("reply") or "").strip() and not c.get("sent_at")]
            if not todo:
                raise Refused("还没有要发的回复：给想回的评论写上回复、打上勾，再点这个按钮")
            db.log(tid, "me", f"确认了 {len(todo)} 条回复，派给 Claude 去发")
        else:
            db.log(tid, "me", {"stats": "派给 Claude 去看数据", "comments": "派给 Claude 去读评论、起草回复"}[job])
        rc["problem"], rc["stuck"], rc["note"] = "", "", note
    else:
        raise Refused("未知操作")
    db.update(tid, recap=rc, recap_job=job)
    return db.get(tid)


def recap_claude(t, kind, b):
    tid, rc, now = t["id"], dict(t["recap"] or {}), time.time()
    want = {"stats": "stats", "comments": "comments", "replied": "send"}[kind]
    if t["stage"] != "done" or t.get("recap_job") != want:
        raise Refused(f"这个选题现在没有在等你做这一步。重新读一次任务说明：/api/claude/task/{tid}")
    plats = recap_plats(t)
    if kind == "stats":
        snap = {}
        for p in plats:
            row = (b.get("platforms") or {}).get(p) or {}
            clean = {k: str(row[k]).strip()[:20] for k in METRICS[p] if row.get(k) is not None and str(row[k]).strip()}
            if clean:
                snap[p] = clean
        if not snap:
            raise Refused("platforms 里没有读到数据。格式：" + "；".join(f'"{p}": {{' + "、".join(METRICS[p]) + "}" for p in plats))
        summary = str(b.get("summary") or "").strip()
        if len(summary) < 20:
            raise Refused("summary 太短：写清楚哪里好、哪里差、下一条改什么，给不懂数据的人看")
        rc["stats"] = ((rc.get("stats") or []) + [{"at": now, "platforms": snap, "summary": summary[:3000]}])[-10:]
        db.log(tid, "claude", "数据看回来了，复盘写好了")
    elif kind == "comments":
        raw = b.get("comments")
        if not isinstance(raw, list):
            raise Refused('comments 要是一个列表：[{"platform": "douyin", "author": "昵称", "text": "评论原文", "reply": "你起草的回复"}]。没有新评论就交空列表')
        old = rc.get("comments") or []
        have = {(c["platform"], c["author"], c["text"]) for c in old}
        nid, new = max([c["id"] for c in old], default=0), []
        for x in raw[:60]:
            if not isinstance(x, dict) or x.get("platform") not in plats or not str(x.get("text") or "").strip():
                continue
            key = (x["platform"], str(x.get("author") or "").strip()[:60], str(x["text"]).strip()[:1000])
            if key in have:
                continue
            have.add(key)
            nid += 1
            reply = str(x.get("reply") or "").strip()[:500]
            new.append({"id": nid, "platform": key[0], "author": key[1], "text": key[2], "reply": reply, "send": bool(reply), "sent_at": 0, "at": now})
        rc["comments"], rc["comments_at"] = (old + new)[-200:], now
        db.log(tid, "claude", f"读回了 {len(new)} 条新评论，回复起草好了，等你看" if new else "看过了，没有新评论")
    else:
        ids = {int(i) for i in b.get("ids") or [] if str(i).isdigit()}
        todo = [c for c in rc.get("comments") or [] if c.get("send") and (c.get("reply") or "").strip() and not c.get("sent_at")]
        hit = {c["id"] for c in todo} & ids
        rc["comments"] = [dict(c, sent_at=now) if c["id"] in hit else c for c in rc.get("comments") or []]
        left = len(todo) - len(hit)
        db.log(tid, "claude", f"回复了 {len(hit)} 条评论" + (f"，还有 {left} 条没发上" if left else ""))
    rc["note"] = ""
    db.update(tid, recap=rc, recap_job="")
    return db.get(tid)


def recap_text(t, base):
    import json
    tid, job, rc = t["id"], t["recap_job"], t["recap"] or {}
    plats = recap_plats(t)
    names = "、".join(config.PLATFORMS[p] for p in plats)
    pub = t["publish"] or {}
    head = f"# 口播工作台 · 选题 #{tid}「{t['title']}」\n\n这条已经发布了。现在是发布后的复盘：**{RECAP_JOBS[job]}**（只看 {names}）\n" + _memory()
    head += "\n## 这条发在哪\n\n" + "\n".join(
        f"- {config.PLATFORMS[p]}：标题「{(pub.get(p) or {}).get('title') or t['title']}」{(pub.get(p) or {}).get('url') or ''}" for p in plats) + "\n"
    if rc.get("note"):
        head += f"\n## 用户留的话\n\n{rc['note']}\n"
    login = "\n没登录、要扫码、要验证：发 `problem` 请用户处理，不要自己输密码或验证码。用用户自己登录好的浏览器。\n"
    if job == "stats":
        others = []
        for o in db.list_topics(view="done"):
            snaps = (o["recap"] or {}).get("stats") or []
            if o["id"] != tid and snaps:
                others.append(f"- #{o['id']}「{o['title']}」：" + json.dumps(snaps[-1]["platforms"], ensure_ascii=False))
        mine = rc.get("stats") or []
        return head + (f"\n## 这条上一次看的数据（{time.strftime('%m-%d %H:%M', time.localtime(mine[-1]['at']))}）\n\n"
                       + json.dumps(mine[-1]["platforms"], ensure_ascii=False) + "\n" if mine else "") + (
            "\n## 用户以前的视频（拿来比）\n\n" + "\n".join(others[:8]) + "\n" if others else "") + f"""
## 你要做的：把数据读回来，写一段复盘

1. 打开创作者后台，找到这条作品的数据（入口可能会变，找不到就在后台里找「内容管理」「数据」）：
   - 抖音：https://creator.douyin.com/creator-micro/content/manage （作品列表里就有播放、完播率、2 秒跳出率）
   - 小红书：https://creator.xiaohongshu.com/ → 数据 / 笔记管理
2. 只记页面上真的看到的数字，看不到的那一项就不写，**不要估、不要编**
3. 顺手看一眼用户前几条视频在同一页上的数字，拿来比（上面有工作台记过的）
4. 写 summary，给不懂数据的人看，大白话，三件事：**哪里好、哪里差、下一条改什么**。
   - 2 秒跳出率高 = 开头没抓住人；完播率低 = 中间拖了；点击率低 = 封面和标题不行；收藏高 = 内容有用
   - 发出去不到一天、数字还很小的时候，直接说「还太早，看不出来」，不要硬下结论

交回：`stats`，body 是
`{{"platforms": {{{", ".join(f'"{p}": {{' + ", ".join(f'"{k}": ""' for k in METRICS[p]) + "}" for p in plats)}}}, "summary": "……"}}`
（值照页面上的写，比如 "1234"、"35.4%"。）
""" + login + _post_help(base, tid) + LESSON_HELP.format(base=base)
    if job == "comments":
        old = [c for c in rc.get("comments") or []]
        return head + (f"\n## 工作台里已经有的评论（{len(old)} 条，不用再交）\n\n" + "\n".join(
            f"- {config.PLATFORMS[c['platform']]} · {c['author']}：{c['text'][:60]}" for c in old[-40:]) + "\n" if old else "") + f"""
## 你要做的：把新评论读回来，每条起草一个回复（这一步**不发**）

1. 打开这条作品的评论（入口可能会变，找不到就在后台里找「评论管理」「互动管理」）：
   - 抖音：https://creator.douyin.com/creator-micro/interactive/comment
   - 小红书：在创作者后台的笔记管理里打开这条笔记，看评论
2. 只读这条视频下面、别人写的评论；用户自己的回复、已经回过的不用交
3. 每条起草一个回复：像用户本人在说话，口语、短（一两句），先接住对方的话再回答；问网址、问怎么用的，按视频里说的引导（比如进粉丝群拿）。
   广告、骂人、看不懂的：reply 留空，用户自己决定理不理
4. 评论里有人提需求、问问题，是下一条选题的线索，在 note 里跟用户说一声

交回：`comments`，body 是
`{{"comments": [{{"platform": "douyin", "author": "昵称", "text": "评论原文，一个字不改", "reply": "你起草的回复"}}]}}`
没有新评论就交 `{{"comments": []}}`。用户会在工作台里改字、勾选，确认后再派一次单让你去发。
""" + login + _post_help(base, tid)
    todo = [c for c in rc.get("comments") or [] if c.get("send") and (c.get("reply") or "").strip() and not c.get("sent_at")]
    return head + f"""
## 用户确认要发的回复（{len(todo)} 条）

```json
{json.dumps([{"id": c["id"], "platform": c["platform"], "author": c["author"], "text": c["text"], "reply": c["reply"]} for c in todo], ensure_ascii=False, indent=2)}
```

## 你要做的：把这几条回复发出去

用户已经在工作台里逐条看过、改过、勾选了。

- **只发上面列出的这几条，回复的字一个都不要改**，不要顺手回别的评论、不要点赞、不要删评论
- 在这条作品的评论里找到对应的那条（昵称和原文都对得上），在它下面回复。找不到（被删了、对不上）就跳过，不要回到别人的评论下面
- 全部发完交一次：`replied`，body 是 `{{"ids": [<发成功的 id>]}}`。没发上的不要写进去，并用 `note` 说一句是哪条、为什么
""" + login + _post_help(base, tid)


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


def newer_finals(t):
    """成片文件夹里，比登记的那一版更新的视频（用户可能在工作台外面又改了一版）。"""
    cur = Path((t["edit_result"] or {}).get("final_file") or "")
    vids = [f for f in files(t)[FINAL] if f["kind"] == "video"]
    mine = next((f for f in vids if f["name"] == cur.name), None)
    return [f["name"] for f in vids if mine and f["mtime"] > mine["mtime"] + 1]


# ---------------------------------------------------------------- 派单说明（给 Claude 读的）
def is_critic(t):
    """现在派给 Claude 的活是不是「审核成片」。"""
    return t["stage"] == "edit" and bool((t.get("critique") or {}).get("job"))


def instruction(t, base):
    """一句话，用户复制后粘贴给 Claude。"""
    job = t.get("recap_job") if t["stage"] == "done" else ""
    name = '复盘：' + RECAP_JOBS[job] if job else "审核成片" if is_critic(t) else STAGE_NAMES[t['stage']]
    return (f"请接一下口播工作台的单：选题 #{t['id']}「{t['title']}」（{name}）。"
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
    if st == "done" and t.get("recap_job"):
        return recap_text(t, base)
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

    if st == "edit" and is_critic(t):
        r = t["edit_result"] or {}
        return head + fb + prob + f"""
## 你这次的角色：审核员

成片已经剪好了。用户想在发出去之前，请一个**没参与剪辑的人**看一遍，说说还能在哪里更好。
**你只提意见，不要动片子**：不打开 ChatCut 改东西、不重新导出。改不改、改哪几条，由用户在工作台里勾选。

**如果这条片子就是你在这个对话里剪的**：不要自己审。开一个全新的子代理（它没看过剪辑过程），把下面的成片路径、脚本和「怎么看」「看什么」原样交给它，让它出意见，你只负责核对格式后交回。自己审自己剪的东西，看到的都是「我本来想做成什么样」，不是观众实际看到的。

## 成片

{r.get('final_file', '')}

剪辑的人留的说明（只当背景，不要被它带着走）：

{r.get('summary') or '（没留）'}

## 拍剪脚本（用户确认过的，片子应该讲的内容）

{t['script']}

## 怎么看

像一个刷到这条视频的陌生人那样看，不是像剪辑师那样看。

1. 画面：用 ffmpeg 抽帧。前 3 秒每 0.5 秒一张，之后每 2 秒一张，拼成几张拼图逐张看；看到可疑的地方再单独抽那一秒的原尺寸画面
2. 声音：用 ffmpeg 的 loudnorm 和 volumedetect 量整体响度、有没有爆音；你听不到声音的部分要在意见里老实写「这一点我听不了，请你自己听」，不要假装听过
3. 字幕和口播对不对得上：对照上面的脚本看画面里的字

## 看什么（按这个顺序，前面的更重要）

1. **开头 3 秒**：不认识博主的人，第一眼能不能看懂这条在讲什么、跟自己有什么关系？有没有理由不划走？
2. **节奏**：有没有哪一段画面超过 5 秒没变化、信息在原地打转？哪里可以更快，哪里太赶观众跟不上？
3. **画面有没有在帮忙讲**：图解、截图、动画和正在说的话对不对得上？手机上字看不看得清（小于 30 像素的正文、挤在一起的字）？
4. **字幕**：错字、和口播不一致、断句别扭、挡脸、压在平台按钮和文案区上（竖屏右侧和底部约四分之一）
5. **声音**：人声和背景音乐的比例、音效是不是太多太吵、结尾有没有戛然而止
6. **结尾和互动引导**：点赞、收藏、评论、进群说清楚了没有，画面上有没有对应的提示
7. **风险**：有没有没有依据的数字、可能被平台判违规的说法或画面、拿不准版权的素材

## 意见怎么写

- 最多 10 条，**按重要程度排**，挑真正值得改的，不要凑数。片子没问题就少写，一条没有也可以
- 每条都要具体到**哪一秒、观众会怎么感觉、具体怎么改**。「节奏可以再紧凑一些」这种话不算意见；「0:17–0:24 英文条款截图停了 7 秒，手机上字太小读不了，建议只留高亮的那一句放大到占屏幕宽度」才算
- 改法要是剪辑里做得到的（调字幕、换画面、删一段、调音量）。需要重录才能改的，明说「这条要重录才能改」
- 分轻重：`must` 不改会明显影响效果或有风险；`should` 改了会更好；`nice` 可改可不改
- 另外写 1–3 条做得好的地方（`good`），让用户知道哪些别动

## 交回

`critique`，body 是：

    {{"verdict": "一两句话：现在这样能不能发、最该改的是什么",
      "good": ["做得好、别动的地方"],
      "items": [{{"at": "0:17–0:24", "level": "must", "problem": "哪里不好、观众会怎么感觉", "fix": "具体怎么改"}}]}}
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
        newer = newer_finals(t)
        if newer:
            final += ("\n\n**注意**：成片文件夹里还有比它更新的视频：" + "、".join(newer)
                      + "。动手之前先在对话里问用户发哪一版；要换的话请用户在工作台右上角「视频文件 → 成片」里点那一版后面的「换成这版」，再重新读这份说明。")
        prefs = (s.get("publish_prefs") or "").strip()
        prefs_text = (f"\n## 用户的发布习惯（已经定好的，照做，这些不用再问）\n\n{prefs}\n" if prefs else
                      "\n## 用户的发布习惯\n\n（还没写。这次问到的答案，发完后提醒用户可以写进「设置 → 发布习惯」，下次就不用再答。）\n")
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
- 视频号 `shipinhao`：title 是「短标题」，6–16 个字，不带标点和表情（视频号的要求）；正文 1–3 句，像发给朋友看的，少用网络梗；3–5 个话题标签
- X `x`：{lang}；正文 ≤ 260 字符；1–2 个标签

上一版文案里已经有、用户也没提意见的平台，原样带回，不要改；已经发布的平台也原样带回。

交回：`copy`，body 是
`{{"platforms": {{"douyin": {{"title": "", "body": "", "tags": "#a #b"}}, "xiaohongshu": {{...}}, "shipinhao": {{...}}, "x": {{...}}}}`
（只写上面列出的平台。）用户确认后会再派一次单，让你去发布。
""" + _post_help(base, tid)
        import json
        left = [p for p in t["platforms"] if not (t["publish"].get(p) or {}).get("published_at")]
        return head + prob + prefs_text + f"""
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
- 视频号：https://channels.weixin.qq.com/platform/post/create （要用户拿微信扫码登录，先请用户扫好）
- X：https://x.com/compose/post

**第一步，先查登录，再动手上传**：把上面要发的平台后台挨个打开，只看登没登录，别的都先不做。哪几个没登录（要扫码、要密码、要验证），一次列给用户，请用户都登好；等用户回一句「好了」，再确认一遍都进得去，然后才开始上传。不要传到一半才发现下一个平台没登录。

第二步，把要问的事**一次问完**：对照上面「用户的发布习惯」和下面的发布设置，习惯里写了的照做、不要再问；没写到又拿不准的，攒成一条消息一次问用户，不要传一个平台问一次。

第三步，每个平台：上传成片 → 填标题、正文、标签 → 弄好封面 → 过一遍发布设置。**先都只填好、不点发布。**

上传成片：
- 传的必须是上面「成片」那个原文件，不要为了好传去压小、转码
- 浏览器工具的文件上传有大小上限（约 10 MB），成片一般超了。可行的办法：在本机起一个只听 127.0.0.1 的临时文件服务（带跨域头），在平台页面里把文件取下来放进它的上传框；页面不让连本机的（比如 X），把文件切成 10 MB 以内的小块分次送进页面、在页面里拼回去，核对大小和 SHA-256 和原文件一致再交给上传框。发完把临时服务关掉
- **「超过 10 MB」不是停下来的理由**：不要跟用户说传不了，不要请用户自己传，也不要先发一个压小的版本顶着。第一次就直接用上面的办法传原片；X 直接用切块这一招（已经成功过，不用先试别的）。两种办法都真的试过还不行，才发 `problem`，并写清楚试了什么、卡在哪一步
- 传完看一眼页面上显示的时长、画面比例对不对

发布设置（平台有这一项才做；习惯里没写、又拿不准的才问）：
- 封面：成片文件夹里有封面图就用它；没有就按用户的习惯来（比如用平台推荐的 AI 封面）。竖封面、横封面是分开的两张，都要看一眼：平台自动裁出来的横封面常常把标题和脸裁掉，要单独挑。**封面在点发布之前弄好**，定时发布的作品之后不一定改得了
- 章节：能自动生成就用，生成失败就按脚本手动加
- 话题标签：打完字要从下拉列表里选中才算数（变成能点的蓝字）；位置要用中文地名搜
- 位置、合集、官方活动、关联热点：只选和内容对得上的，没有合适的就不选，并告诉用户
- 声明：内容是 AI 生成的（数字人、AI 配音、AI 画面）要选上「AI 生成」；「原创声明」要同意平台协议，用户没说过同意就先问
- 发布时间：立即发还是定时。**定时一定要核对时区，以页面上写的为准**。已知的情况：小红书的时间框是北京时间；抖音、视频号、X 按这台电脑的当地时间填。电脑不在北京时间的话要换算，换算完在对话里写清楚「页面上填的是几点 = 北京时间几点」

第四步，**点「发布」之前在对话里再问用户一次**：把每个平台要发的版本、封面、几点发（北京时间）列成一张小清单，等用户回「好」再点。可以一次问完所有平台，但用户没点头的平台不能点。这一步不能省，习惯里写了「不用问」也要问。

第五步，点完去各平台的作品列表（定时的看定时 / 草稿列表）核对：作品在不在、状态对不对、定时的时间对不对。核对过了才算发完。

- 发完一个平台就交一次：`published`，body 是 `{{"platform": "douyin", "url": "<作品链接，拿不到就留空>"}}`。是定时发布的，再带上 `"live_at": <实际会发出去的时间，Unix 秒>`，工作台靠它算什么时候提醒用户看数据
- 没登录、要验证码、要人脸、上传失败：发 `problem`，请用户处理，不要自己去输密码或验证码
- 全部发完后做一次复盘：这条从脚本到发布，哪里返工了、为什么。值得留下的记进经验本
""" + _post_help(base, tid) + LESSON_HELP.format(base=base)
    return head + "\n这个选题现在不需要你做什么。\n"


def next_text(topics, base):
    waiting = [t for t in topics if (t["stage"] != "done" and t["status"] == "claude") or (t["stage"] == "done" and t.get("recap_job"))]
    if not waiting:
        return "# 口播工作台\n\n现在没有派给你的单。告诉用户：没有待办，所有选题都在等用户自己操作。\n"
    lines = "\n".join(f"- 选题 #{t['id']}「{t['title']}」· {'复盘：' + RECAP_JOBS[t['recap_job']] if t['stage'] == 'done' else STAGE_NAMES[t['stage']]}"
                      f"{'（发布）' if t['stage'] == 'publish' and t['publish_go'] else ''} → {base}/api/claude/task/{t['id']}"
                      for t in waiting)
    return f"""# 口播工作台 · 待接的单（{len(waiting)} 个）

{lines}

一个一个来：读对应链接里的说明，做完交回，再做下一个。先做最上面的。
"""
