"""Windows 自带的语音输入：替用户按一下 Win + H，面板会对着当前光标所在的输入框弹出来。

网页自己按不了系统快捷键，所以由本机后台来按。再按一次就是停。只有 Windows 10 / 11 有。
"""
import os
import sys

VK_LWIN, VK_H = 0x5B, 0x48
KEYUP, EXTENDED = 0x0002, 0x0001


def available():
    return sys.platform == "win32"


def toggle():
    """按一下 Win + H。按键没送出去时抛 OSError。"""
    if not available():
        raise OSError("not windows")
    if os.environ.get("KOUBO_STUDIO_NO_OPEN"):   # 测试时不真的弹面板
        return
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class MOUSEINPUT(ctypes.Structure):   # 用不到，但 INPUT 的大小要按它来算，否则系统不收
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class UNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", UNION)]

    def key(vk, flags):
        return INPUT(1, UNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))

    keys = (INPUT * 4)(key(VK_LWIN, EXTENDED), key(VK_H, 0), key(VK_H, KEYUP), key(VK_LWIN, EXTENDED | KEYUP))
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if user32.SendInput(4, keys, ctypes.sizeof(INPUT)) != 4:
        err = ctypes.get_last_error()
        user32.keybd_event(VK_LWIN, 0, EXTENDED | KEYUP, 0)   # 别让 Win 键卡在按下的状态
        raise OSError(err, "SendInput")
