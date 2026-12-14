"""tools 里几个脚本共用：在一个临时数据文件夹里启动程序，绝不碰真实数据。

关键是环境变量 KOUBO_STUDIO_DATA：设了它，程序就把数据放到那个文件夹，而不是程序目录下的 data。
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _s in (sys.stdout, sys.stderr):  # Windows 控制台默认不是 UTF-8，中文会变乱码
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
ENV = "KOUBO_STUDIO_DATA"


def use_temp_data(prefix="demo-"):
    """把数据目录指到一个新的临时文件夹（要在 import app 之前调用）。"""
    d = tempfile.mkdtemp(prefix=prefix)
    os.environ[ENV] = d
    sys.path.insert(0, str(ROOT))
    return Path(d)


def call(port, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


class Server:
    """with Server(port) as s: ... 启动一份用临时数据的程序，结束时一定关掉。"""

    def __init__(self, port, data_dir=None):
        self.port, self.data = port, Path(data_dir or os.environ.get(ENV) or tempfile.mkdtemp(prefix="demo-"))

    def __enter__(self):
        env = dict(os.environ, **{ENV: str(self.data), "PYTHONUTF8": "1"})
        self.proc = subprocess.Popen([sys.executable, "-m", "app", "--port", str(self.port), "--no-browser"],
                                     cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(60):
            try:
                call(self.port, "/api/state")
                return self
            except Exception:
                if self.proc.poll() is not None:
                    raise SystemExit("程序没启动起来：先单独运行 python -m app 看报错")
                time.sleep(0.3)
        self.__exit__()
        raise SystemExit(f"等了很久，端口 {self.port} 还是没反应")

    def __exit__(self, *a):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
