# -*- coding: utf-8 -*-
"""眼神跟随实机验证：先点一下取消闲置，再把鼠标放到四个方向，分别抓头部。"""
import ctypes
import subprocess
import time
from ctypes import wintypes

from PIL import ImageGrab
import os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

pids = []
out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq pythonw.exe", "/FO", "CSV"],
                     capture_output=True, text=True).stdout
for line in out.splitlines()[1:]:
    parts = [p.strip('"') for p in line.split('","')]
    if len(parts) >= 2 and parts[1].isdigit():
        pids.append(int(parts[1]))

best = None

@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(hwnd, lparam):
    global best
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value in pids and user32.IsWindowVisible(hwnd):
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        title = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, title, 128)
        if title.value == "小羽桌宠" and (r.bottom - r.top) > 150:
            best = (r.left, r.top, r.right, r.bottom)
    return True

user32.EnumWindows(cb, 0)
if not best:
    raise SystemExit("没找到桌宠窗口")
x0, y0, x1, y1 = best
print("pet window", best)
cx, cy = (x0 + x1) // 2, (y0 + y1) // 2

# 点一下：取消闲置状态，顺便看气泡
user32.SetCursorPos(cx, cy)
time.sleep(0.3)
user32.mouse_event(0x0002, 0, 0, 0, 0)
user32.mouse_event(0x0004, 0, 0, 0, 0)
time.sleep(1.2)

head = (x0 - 10, y0 - 10, x1 + 10, y0 + int((y1 - y0) * 0.34))
print("head box", head)


def shot(px, py, tag):
    user32.SetCursorPos(px, py)
    time.sleep(2.0)
    im = ImageGrab.grab(all_screens=True).crop(head)
    im = im.resize((im.width * 3, im.height * 3), 1)
    p = os.path.join(BASE, "_ref_frames", "eye_%s.png" % tag)
    im.save(p)
    print(tag, p)


shot(30, 900, "left")
shot(1880, 150, "right")
shot(cx, 40, "up")
shot(cx, 1160, "down")
print("done")
