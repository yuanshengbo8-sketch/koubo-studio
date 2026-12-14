"""运行日志和「诊断信息」。

用户遇到问题时，在设置里点一下就能复制一段文字发给作者：版本、系统、数据量、设置、最近的日志。
里面不会有密钥，也不会有用户写的内容，只有数量和报错。
"""
import collections
import platform
import re
import sys
import threading
import time
import traceback

from . import __version__, config

_logs = collections.deque(maxlen=300)
_lock = threading.Lock()
# 像密钥的长串字符，万一出现在报错里也打上码
_SECRET_RE = re.compile(r"(sk-|key-|Bearer\s+)?[A-Za-z0-9_\-]{24,}")
_HOME_RE = re.compile(r"(?i)([A-Z]:\\Users\\|/Users/|/home/)[^\\/\s\"']+")


def scrub(text: str) -> str:
    text = _HOME_RE.sub(lambda m: m.group(1) + "<用户名>", str(text))
    return _SECRET_RE.sub("<已隐藏>", text)


def log(msg: str):
    with _lock:
        _logs.append(f"{time.strftime('%m-%d %H:%M:%S')} {msg}")


def log_error(where: str, exc: BaseException):
    log(f"出错：{where}：{type(exc).__name__}: {exc}")
    tb = traceback.format_exception(type(exc), exc, exc.__traceback__)
    log("".join(tb[-4:]).rstrip())


def recent(n=80):
    with _lock:
        return list(_logs)[-n:]


def report() -> str:
    from . import db, update   # 放在这里：diag 要能被别的模块最先导入
    s = config.load()
    shown = {}
    for k, v in s.items():
        if k in config.SECRET_FIELDS:
            shown[k] = "已填" if v else "没填"
        elif isinstance(v, (bool, int, float)) or v is None:
            shown[k] = v
        else:
            shown[k] = f"<{type(v).__name__}，长度 {len(v)}>"   # 用户写的内容不外传，只说有多长
    up = update.status()
    lines = [
        f"口播工作台 v{__version__}（{up['install_kind']}）",
        f"系统：{platform.platform()}",
        f"Python：{sys.version.split()[0]}",
        f"最新版本：{up['latest'] or '没查到'}" + (f"（检查出错：{up['error']}）" if up["error"] else ""),
        f"数据：{db.stats()}",
        f"设置：{shown}",
        "",
        "最近的日志：",
        *(recent() or ["（没有）"]),
    ]
    return scrub("\n".join(lines))
