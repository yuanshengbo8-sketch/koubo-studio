"""本机网页服务：只监听 127.0.0.1，浏览器里的页面通过 /api/... 和它说话。"""
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, backup, config, db, diag, update, winvoice, workflow

STATIC = Path(__file__).resolve().parent / "static"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _err(self, msg, code=400):
        self._json({"error": msg}, code)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def _static(self, rel):
        f = (STATIC / rel).resolve()
        if STATIC not in f.parents or not f.is_file():  # 不让路径跑到 static 文件夹外面去
            return self._err("not found", 404)
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _local_only(self):
        # 别的网站不能借用户的浏览器来调用这里的接口
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            self._err("forbidden", 403)
            return False
        return True

    def _safely(self, fn):
        # 哪里出了没想到的错，都记进日志（诊断信息里看得到），并给网页一句人话，而不是让请求断掉
        try:
            fn()
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as e:
            diag.log_error(self.path.split("?")[0], e)
            try:
                self._err("程序出了点问题。到「设置 → 遇到问题」复制诊断信息发给作者", 500)
            except Exception:
                pass

    def do_GET(self):
        self._safely(self._get)

    def do_POST(self):
        self._safely(self._post)

    def _base(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def _text(self, text):
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, f):
        """播放视频：支持 Range，网页里的播放器才能拖动进度条。"""
        size = f.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        m = re.match(r"bytes=(\d*)-(\d*)", rng or "")
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1024 * 1024, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def _upload(self, tid):
        """拖进来的视频：边收边写到 D 盘，不整个放进内存（几个 G 的视频也没问题）。"""
        t = db.get(tid)
        if not t:
            return self._err("找不到这个选题", 404)
        n = int(self.headers.get("Content-Length") or 0)
        name = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("name", [""])[0])
        ext = os.path.splitext(name)[1].lower()
        if ext not in workflow.VIDEO_EXT | workflow.AUDIO_EXT:
            self.rfile.read(n) if n < 50 * 1024 ** 2 else None
            return self._err(f"「{name}」不是视频或音频文件，没有收")
        try:
            d = workflow.folder(t, create=True) / workflow.RAW
            dest = workflow.unique_name(d, name)
            part = dest.with_name(dest.name + ".part")
            left = n
            with open(part, "wb") as fh:
                while left > 0:
                    chunk = self.rfile.read(min(1024 * 1024, left))
                    if not chunk:
                        break
                    fh.write(chunk)
                    left -= len(chunk)
            if left > 0:
                part.unlink(missing_ok=True)
                return self._err("传到一半断了，再拖一次试试")
            os.replace(part, dest)
        except OSError as e:
            diag.log(f"保存素材失败：{e.strerror or e}")
            return self._err(f"没存进去（{e.strerror or e}）。看看 D 盘空间够不够，或到设置里换个存放位置")
        db.log(tid, "me", f"加了素材 {dest.name}（{n / 1024 ** 2:.0f} MB）")
        if t["stage"] == "record" and t["status"] == "todo":
            db.update(tid, status="review")
        return self._json({"name": dest.name, "path": str(dest)})

    def _download(self, body: bytes, filename: str, ctype: str):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _get(self):
        u = urllib.parse.urlparse(self.path)
        path, q = u.path, urllib.parse.parse_qs(u.query)
        if path == "/":
            return self._static("index.html")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/state":
            update.maybe_check()
            return self._json({"version": __version__, "stats": db.stats(), "media": workflow.media_status(),
                               "platforms": config.PLATFORMS, "base": self._base(),
                               "recap_due": [{"id": t["id"], "title": t["title"], "due": workflow.recap_due(t)}
                                             for t in db.list_topics(view="done") if workflow.recap_due(t)],
                               "metrics": workflow.METRICS,
                               "settings": config.public(config.load()), "update": update.status(),
                               "backup": backup.status(), "win_voice": winvoice.available()})
        if path == "/api/backup":
            return self._download(backup.make(with_secrets=q.get("keys", ["0"])[0] == "1"), backup.filename(), "application/zip")
        if path == "/api/diagnostics":
            return self._json({"text": diag.report()})
        if path == "/api/topics":
            return self._json(db.list_topics(q=(q.get("q", [""])[0] or "").strip() or None, view=q.get("view", [None])[0]))
        m = re.fullmatch(r"/api/topics/(\d+)(/[a-z]+)?", path)
        if m:
            t = db.get(int(m.group(1)))
            if not t:
                return self._err("找不到这个选题", 404)
            sub = m.group(2)
            if sub is None:
                return self._json({**t, "files": workflow.files(t), "events": db.events(t["id"]),
                                   "recap_due": workflow.recap_due(t), "recap_plats": workflow.recap_plats(t), "live_at": workflow.live_at(t),
                                   "folder_path": str(workflow.folder(t)),
                                   "instruction": workflow.instruction(t, self._base())})
            if sub == "/media":
                f = workflow.resolve_media(t, q.get("f", [""])[0])
                if not f:
                    return self._err("找不到这个文件", 404)
                return self._file(f)
        if path == "/api/claude/next":
            return self._text(workflow.next_text(db.list_topics(), self._base()))
        m = re.fullmatch(r"/api/claude/task/(\d+)", path)
        if m:
            t = db.get(int(m.group(1)))
            return self._text(workflow.task_text(t, self._base()) if t else "找不到这个选题。读 /api/claude/next 看看有哪些单。")
        return self._err("not found", 404)

    def _post(self):
        if not self._local_only():
            return
        path = urllib.parse.urlparse(self.path).path
        if path in ("/api/restore", "/api/restore/check"):   # 请求内容就是备份 zip 本身
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > backup.MAX_BYTES:
                return self._err("没收到备份文件")
            raw = self.rfile.read(n)
            try:
                if path.endswith("/check"):
                    return self._json(backup.inspect(raw))
                r = backup.restore(raw)
                diag.log(f"恢复了备份：{r['stats']}")
                return self._json(r)
            except backup.BackupError as e:
                return self._err(str(e))
        m = re.fullmatch(r"/api/topics/(\d+)/upload", path)
        if m:
            return self._upload(int(m.group(1)))
        b = self._body()
        if path == "/api/voice-typing":
            try:
                winvoice.toggle()
            except OSError as e:
                diag.log(f"没弹出 Windows 语音输入：{e}")
                return self._err("没能弹出 Windows 的语音输入")
            return self._json({"ok": True})
        if path == "/api/restore/undo":
            try:
                return self._json(backup.undo())
            except backup.BackupError as e:
                return self._err(str(e))
        if path == "/api/topics":
            title = str(b.get("title") or "").strip()
            if not title:
                return self._err("先给选题起个名字")
            plats = [p for p in (b.get("platforms") or config.load()["default_platforms"].split(",")) if p in config.PLATFORMS]
            tid = db.add(title[:120], str(b.get("idea") or "")[:20000], plats or list(config.PLATFORMS))
            db.log(tid, "me", "记下了这个选题")
            return self._json(db.get(tid))
        m = re.fullmatch(r"/api/topics/(\d+)/(action|save|open)", path)
        if m:
            t = db.get(int(m.group(1)))
            if not t:
                return self._err("找不到这个选题", 404)
            kind = m.group(2)
            if kind == "save":    # 随时可以改：标题、想法、脚本、平台、文案
                f = {}
                if "title" in b and str(b["title"]).strip():
                    f["title"] = str(b["title"]).strip()[:120]
                for k, lim in (("idea", 20000), ("script", 100000)):
                    if k in b:
                        f[k] = str(b[k])[:lim]
                if "platforms" in b:
                    plats = [p for p in b["platforms"] if p in config.PLATFORMS]
                    if not plats:
                        return self._err("至少选一个平台")
                    workflow.set_platforms(t, plats)
                db.update(t["id"], **f)
                if "answers" in b:
                    workflow.save_answers(db.get(t["id"]), b["answers"])
                if "part" in b:
                    try:
                        pick = b.get("pick")
                        workflow.save_part(db.get(t["id"]), int(b["part"]), None if pick is None else int(pick), b.get("texts"))
                    except workflow.Refused as e:
                        return self._err(str(e))
                    except (TypeError, ValueError):
                        return self._err("这一段没存上，刷新一下页面再试")
                if "publish" in b:
                    workflow.save_copy(db.get(t["id"]), b["publish"])
                if "comments" in b:
                    workflow.save_replies(db.get(t["id"]), b["comments"])
                if "comment_topic" in b:
                    try:
                        return self._json(workflow.comment_to_topic(db.get(t["id"]), int(b["comment_topic"])))
                    except workflow.Refused as e:
                        return self._err(str(e))
                    except (TypeError, ValueError):
                        return self._err("没存上，刷新一下页面再试")
                return self._json(db.get(t["id"]))
            if kind == "open":    # 用电脑打开：选题文件夹、某个子文件夹，或者里面的一个文件
                d = workflow.folder(t, create=True)
                sub = b.get("sub")
                target = d / sub if sub in workflow.SUBS else d
                if b.get("rel"):
                    target = workflow.resolve_media(t, str(b["rel"]))
                    if not target:
                        return self._err("这个文件找不到了，可能被改名或者挪走了。刷新一下页面再看")
                if os.environ.get("KOUBO_STUDIO_NO_OPEN"):   # 测试时不真的弹窗口
                    return self._json({"path": str(target)})
                try:
                    if sys.platform == "win32":
                        os.startfile(target)
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", str(target)])
                    else:
                        subprocess.Popen(["xdg-open", str(target)])
                except OSError as e:
                    return self._err(f"没打开：{e}。可以自己到这个位置找：{target}")
                return self._json({"path": str(target)})
            if b.get("action") == "delete":
                db.delete(t["id"])
                return self._json({"deleted": True})
            try:
                return self._json(workflow.act(t, b.get("action"), b))
            except workflow.Refused as e:
                return self._err(str(e))
        if path == "/api/claude/lesson":
            try:
                return self._json(workflow.add_lesson(b.get("text")))
            except workflow.Refused as e:
                return self._err(str(e))
        m = re.fullmatch(r"/api/claude/(\d+)/([a-z]+)", path)
        if m:
            t = db.get(int(m.group(1)))
            if not t:
                return self._err("找不到这个选题。读 /api/claude/next 看看有哪些单", 404)
            try:
                return self._json(workflow.claude(t, m.group(2), b))
            except workflow.Refused as e:
                return self._err(str(e))
        if path == "/api/settings" and b.get("media_root"):
            root = os.path.abspath(os.path.expanduser(str(b["media_root"])))
            try:
                os.makedirs(root, exist_ok=True)
                probe = os.path.join(root, ".write-test")
                open(probe, "w").close()
                os.remove(probe)
            except OSError as e:
                return self._err(f"这个位置用不了（{e.strerror or e}）。换一个文件夹，比如 D:\\视频工作台")
            b["media_root"] = root
        if path == "/api/settings":
            return self._json(config.public(config.save(b)))
        if path == "/api/update/check":
            return self._json(update.check(force=True))
        return self._err("not found", 404)


def serve(port=8770, open_browser=True):
    db.init()
    srv = None
    for p in range(port, port + 20):  # 端口被占用就往后找一个
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("找不到可用端口")
    url = f"http://127.0.0.1:{port}/"
    print("=" * 56)
    print(f"  口播工作台 v{__version__} 已启动")
    print(f"  在浏览器打开：{url}")
    print("  关闭这个窗口即可退出程序")
    print("=" * 56, flush=True)
    diag.log(f"启动 v{__version__}，端口 {port}")
    update.check_in_background()
    if open_browser:
        import webbrowser
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
