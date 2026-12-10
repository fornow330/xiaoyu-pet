# -*- coding: utf-8 -*-
"""列出标题含「小羽」的可见顶层窗口（不限定进程）。"""
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()
hits = []


@ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
def cb(hwnd, _):
    if not user32.IsWindowVisible(hwnd):
        return True
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    title = buf.value
    if "小羽" not in title:
        return True
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    hits.append((title, cls.value, pid.value, r.left, r.top, r.right, r.bottom))
    return True


user32.EnumWindows(cb, 0)
for h in hits:
    print(h)
print("total %d" % len(hits))
