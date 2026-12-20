"""路径和设置。所有用户数据都在 data 文件夹里，程序文件和数据分开，升级时只换程序文件。"""
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 测试、截图、演示时用环境变量指到别的文件夹，绝不碰用户真实的数据
DATA = Path(os.environ.get("KOUBO_STUDIO_DATA") or ROOT / "data")
DB_PATH = DATA / "app.db"
SETTINGS_PATH = DATA / "settings.json"
DATA.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "check_update": True,     # 启动时去 GitHub 看看有没有新版本（只问版本号，不上传任何东西）
    "welcome_done": False,    # 新手引导已经关掉
    "media_root": "",         # 视频放在哪（空 = 默认：有 D 盘就 D:\视频工作台）
    "media_confirmed": False, # 用户在新手引导里确认过存放位置
    "x_lang": "zh+en",        # X 文案语言：zh / en / zh+en
    "default_platforms": "douyin,xiaohongshu,shipinhao,x",
    "publish_prefs": "",   # 发布习惯：定时几点、带不带位置、声明怎么选……写一次，每张发布单都带上
    "style_notes": "",        # 我的风格：我是谁、讲给谁听、说话的感觉、字幕和包装的喜好（每张单都会带上）
    "lessons": "",            # 经验本：Claude 每次复盘记下的教训，一行一条（每张单都会带上）
}
PLATFORMS = {"douyin": "抖音", "xiaohongshu": "小红书", "shipinhao": "视频号", "x": "X"}
_OLD_DEFAULT_PLATFORMS = "douyin,xiaohongshu,x"   # 加视频号之前的默认值


def media_root() -> Path:
    """视频、素材、成片的总文件夹。测试时用环境变量指到临时文件夹。"""
    env = os.environ.get("KOUBO_STUDIO_MEDIA")
    if env:
        return Path(env)
    s = load().get("media_root")
    if s:
        return Path(s)
    if os.name == "nt" and Path("D:/").exists():
        return Path("D:/视频工作台")
    return DATA / "media"
# 含密码、Key 的设置项写在这里：发给网页时只说「有没有填」，不把内容发出去
SECRET_FIELDS = ()

_lock = threading.Lock()


def _read():
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
    except Exception:
        pass
    if s.get("default_platforms") == _OLD_DEFAULT_PLATFORMS:   # 老用户没改过默认平台：跟着新默认走，新选题带上视频号
        s["default_platforms"] = DEFAULTS["default_platforms"]
    return s


def load() -> dict:
    with _lock:
        return _read()


def save(patch: dict) -> dict:
    with _lock:
        s = _read()
        for k, v in patch.items():
            if k in DEFAULTS:
                s[k] = v
        tmp = SETTINGS_PATH.with_suffix(".tmp")  # 先写临时文件再替换，断电也不会留下半个文件
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_PATH)
        return s


def public(s: dict) -> dict:
    out = dict(s)
    for f in SECRET_FIELDS:
        out[f + "_set"] = bool(out.pop(f, ""))
    out["secret_fields"] = list(SECRET_FIELDS)
    return out
