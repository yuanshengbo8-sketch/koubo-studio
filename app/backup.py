"""备份与恢复：一个 zip 搬家。

备份里有数据库和设置；可以选要不要带上密钥。恢复前先把当前数据自动备份一份（留最近 5 个），
恢复错了可以一键撤销。应用里如果还有别的用户文件（笔记、图片），把文件夹名加进 EXTRA_DIRS。
"""
import io
import json
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path

from . import __version__, config, db

AUTO_DIR = config.DATA / "backups"
KEEP = 5
EXTRA_DIRS = ()   # data 文件夹里要一起备份的子文件夹，例如 ("notes",)
MAX_BYTES = 2 * 1024 ** 3


class BackupError(Exception):
    pass


def _db_snapshot() -> bytes:
    """数据库正在用也能拿到一份完整的拷贝（直接复制文件可能只拷到一半）。"""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "snap.db"
        dst = sqlite3.connect(tmp)
        try:
            db.conn().backup(dst)
        finally:
            dst.close()
        return tmp.read_bytes()


def make(with_secrets=False) -> bytes:
    s = config.load()
    if not with_secrets:
        for f in config.SECRET_FIELDS:
            s.pop(f, None)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"app": "KouboStudio", "version": __version__, "created_at": time.time(),
                                                "with_secrets": bool(with_secrets), "stats": db.stats()}, ensure_ascii=False))
        z.writestr("app.db", _db_snapshot())
        z.writestr("settings.json", json.dumps(s, ensure_ascii=False, indent=2))
        for name in EXTRA_DIRS:
            root = config.DATA / name
            for f in root.rglob("*") if root.is_dir() else ():
                if f.is_file():
                    z.write(f, f"files/{name}/{f.relative_to(root).as_posix()}")
    return buf.getvalue()


def filename():
    return f"KouboStudio-backup-{time.strftime('%Y%m%d-%H%M')}.zip"


def inspect(raw: bytes) -> dict:
    """看一眼这个 zip 是不是本程序的备份，里面有多少东西。不改任何数据。"""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        m = json.loads(z.read("manifest.json"))
        names = set(z.namelist())
    except Exception:
        raise BackupError("这不是口播工作台的备份文件")
    if m.get("app") != "KouboStudio" or "app.db" not in names:
        raise BackupError("这不是口播工作台的备份文件")
    return m


def _keep_recent():
    files = sorted(AUTO_DIR.glob("auto-*.zip"))
    for f in files[:-KEEP]:
        f.unlink(missing_ok=True)


def _apply(raw: bytes):
    z = zipfile.ZipFile(io.BytesIO(raw))
    # 数据库：用 SQLite 自己的拷贝功能把备份灌回正在用的库，不用关程序、不用换文件
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "restore.db"
        tmp.write_bytes(z.read("app.db"))
        src = sqlite3.connect(tmp)
        try:
            src.execute("SELECT count(*) FROM sqlite_master").fetchone()   # 文件坏了会在这里报错
            with db._write_lock:
                src.backup(db.conn())
        finally:
            src.close()
    db.init()   # 备份来自旧版本时，补上新版本才有的字段
    # 设置：备份里没带密钥的话，保留现在电脑上的密钥
    try:
        saved = json.loads(z.read("settings.json"))
    except Exception:
        saved = {}
    now = config.load()
    for f in config.SECRET_FIELDS:
        if not saved.get(f):
            saved[f] = now.get(f, "")
    config.save({**config.DEFAULTS, **{k: v for k, v in saved.items() if k in config.DEFAULTS}})
    for name in EXTRA_DIRS:
        root = (config.DATA / name).resolve()
        for n in z.namelist():
            if n.startswith(f"files/{name}/") and not n.endswith("/"):
                out = (root / n[len(f"files/{name}/"):]).resolve()
                if root in out.parents:   # 不让备份里的路径写到文件夹外面去
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(z.read(n))


def restore(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise BackupError("备份文件太大了")
    m = inspect(raw)
    AUTO_DIR.mkdir(parents=True, exist_ok=True)
    (AUTO_DIR / f"auto-{time.strftime('%Y%m%d-%H%M%S')}.zip").write_bytes(make(with_secrets=True))  # 先留底
    _keep_recent()
    try:
        _apply(raw)
    except BackupError:
        raise
    except Exception as e:
        raise BackupError(f"备份文件读不出来（{e}）。现在的数据没有变") from e
    return {"restored": True, "from_version": m.get("version"), "stats": db.stats(), "can_undo": True}


def undo() -> dict:
    """撤销上一次恢复：回到恢复之前自动留的那一份。"""
    files = sorted(AUTO_DIR.glob("auto-*.zip"))
    if not files:
        raise BackupError("没有可以撤销的恢复")
    last = files[-1]
    _apply(last.read_bytes())
    last.unlink(missing_ok=True)
    return {"restored": True, "stats": db.stats(), "can_undo": bool(files[:-1])}


def status() -> dict:
    files = sorted(AUTO_DIR.glob("auto-*.zip"))
    return {"can_undo": bool(files), "last_auto": files[-1].stat().st_mtime if files else 0}
