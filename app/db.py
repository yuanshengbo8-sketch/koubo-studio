"""SQLite 数据库：选题（topics）和每个选题的经过记录（events）。

一个选题依次走五个关卡（stage）：idea 选题 → script 脚本 → record 录制 → edit 剪辑 → publish 发布 → done。
每个关卡里的状态（status）：
  todo    等你动手（写想法、录视频）
  claude  已经派给 Claude，等它接单
  review  Claude 交回来了 / 素材到齐了，等你确认
  problem 卡住了，需要你帮忙
"""
import json
import sqlite3
import threading
import time

from .config import DB_PATH

STAGES = ("idea", "script", "record", "edit", "publish", "done")
STATUSES = ("todo", "claude", "review", "problem")

SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  idea TEXT NOT NULL DEFAULT '',
  stage TEXT NOT NULL DEFAULT 'idea',
  status TEXT NOT NULL DEFAULT 'todo',
  script TEXT NOT NULL DEFAULT '',
  feedback TEXT NOT NULL DEFAULT '',
  problem TEXT NOT NULL DEFAULT '',
  folder TEXT NOT NULL DEFAULT '',
  edit_result TEXT NOT NULL DEFAULT '{}',
  publish TEXT NOT NULL DEFAULT '{}',
  publish_go INTEGER NOT NULL DEFAULT 0,
  platforms TEXT NOT NULL DEFAULT 'douyin,xiaohongshu,x',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  done_at REAL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic_id INTEGER NOT NULL,
  at REAL NOT NULL,
  who TEXT NOT NULL,
  text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_topic ON events(topic_id);
"""
# 以后加字段写在这里：老用户的数据库启动时自动补上，不用他们做任何事
EXTRA_COLUMNS = {"interview": "TEXT NOT NULL DEFAULT '[]'",
                 # 分段的脚本：{"parts": [{title, options: [{text, shoot, edit, why}], pick}], "notes": "自审 Markdown"}
                 "script_parts": "TEXT NOT NULL DEFAULT '{}'",
                 # 发布后的复盘：{"stats": [{at, platforms: {douyin: {播放: ..}}, summary}], "comments": [{id, platform, author, text, reply, send, sent_at}],
                 #               "problem": "", "stuck": "卡住时在做的活", "skip": ["d2"]}
                 "recap": "TEXT NOT NULL DEFAULT '{}'",
                 # 复盘里派给 Claude 的活：stats 看数据 / comments 读评论 / send 发回复；空着就是没有
                 "recap_job": "TEXT NOT NULL DEFAULT ''",
                 # 成片的审核意见：{"job": 正在等 Claude 审, "verdict": 总评, "good": [做得好的], "items": [{id, at, level, problem, fix, pick}], "at": 时间}
                 "critique": "TEXT NOT NULL DEFAULT '{}'"}   # 写稿前的访谈：[{q, why, a}]
JSON_FIELDS = ("edit_result", "publish", "interview", "script_parts", "recap", "critique")

_local = threading.local()
_write_lock = threading.Lock()


def conn():
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        _local.conn = c
    return c


def init():
    with _write_lock:
        conn().executescript(SCHEMA)
        have = {r["name"] for r in conn().execute("PRAGMA table_info(topics)")}
        for col, typ in EXTRA_COLUMNS.items():
            if col not in have:
                conn().execute(f"ALTER TABLE topics ADD COLUMN {col} {typ}")
        conn().commit()


def _row(r):
    if not r:
        return None
    d = dict(r)
    for f in JSON_FIELDS:
        try:
            d[f] = json.loads(d.get(f) or "{}")
        except (ValueError, TypeError):
            d[f] = {}
    if not isinstance(d.get("interview"), list):
        d["interview"] = []
    d["platforms"] = [p for p in (d["platforms"] or "").split(",") if p]
    return d


def add(title, idea="", platforms=None, created_at=None):
    t = created_at or time.time()
    with _write_lock:
        cur = conn().execute("INSERT INTO topics (title, idea, platforms, created_at, updated_at) VALUES (?,?,?,?,?)",
                             (title, idea, ",".join(platforms or ["douyin", "xiaohongshu", "x"]), t, t))
        conn().commit()
        return cur.lastrowid


def get(topic_id):
    return _row(conn().execute("SELECT * FROM topics WHERE id=?", (topic_id,)).fetchone())


def list_topics(q=None, view=None):
    sql, args = "SELECT * FROM topics WHERE 1=1", []
    if q:
        sql += " AND (title LIKE ? OR idea LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if view == "me":        # 等我处理：要我确认、要我录、卡住了、还没派出去的想法
        sql += " AND stage!='done' AND status IN ('todo','review','problem')"
    elif view == "claude":
        sql += " AND ((stage!='done' AND status='claude') OR (stage='done' AND recap_job!=''))"
    elif view == "done":
        sql += " AND stage='done'"
    return [_row(r) for r in conn().execute(sql + " ORDER BY updated_at DESC", args)]


def update(topic_id, **fields):
    if not fields:
        return
    for f in JSON_FIELDS:
        if f in fields and not isinstance(fields[f], str):
            fields[f] = json.dumps(fields[f], ensure_ascii=False)
    if "platforms" in fields and not isinstance(fields["platforms"], str):
        fields["platforms"] = ",".join(fields["platforms"])
    fields["updated_at"] = time.time()
    with _write_lock:
        conn().execute(f"UPDATE topics SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                       (*fields.values(), topic_id))
        conn().commit()


def delete(topic_id):
    with _write_lock:
        conn().execute("DELETE FROM topics WHERE id=?", (topic_id,))
        conn().execute("DELETE FROM events WHERE topic_id=?", (topic_id,))
        conn().commit()


def log(topic_id, who, text, at=None):
    """选题的经过记录。who：me 我 / claude / app 工作台。"""
    with _write_lock:
        conn().execute("INSERT INTO events (topic_id, at, who, text) VALUES (?,?,?,?)",
                       (topic_id, at or time.time(), who, text[:2000]))
        conn().commit()


def events(topic_id):
    return [dict(r) for r in conn().execute("SELECT at, who, text FROM events WHERE topic_id=? ORDER BY at DESC, id DESC",
                                            (topic_id,))]


def stats():
    r = conn().execute("""SELECT COUNT(*) n,
        COALESCE(SUM(stage='done'),0) done,
        COALESCE(SUM((stage!='done' AND status='claude') OR (stage='done' AND recap_job!='')),0) claude,
        COALESCE(SUM(stage!='done' AND status IN ('todo','review')),0) me,
        COALESCE(SUM(stage!='done' AND status='problem'),0) problem,
        COALESCE(SUM(stage NOT IN ('idea')),0) started
        FROM topics""").fetchone()
    return {"total": r["n"], "done": r["done"], "claude": r["claude"], "me": r["me"],
            "problem": r["problem"], "started": r["started"]}
