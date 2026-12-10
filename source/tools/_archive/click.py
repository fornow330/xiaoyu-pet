# -*- coding: utf-8 -*-
"""往屏幕指定坐标发一次真实鼠标点击（用于验收"点外面就关窗"等交互）。"""
import ctypes
import sys
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

x, y = int(sys.argv[1]), int(sys.argv[2])
button = sys.argv[3] if len(sys.argv) > 3 else "left"

user32.SetCursorPos(x, y)
time.sleep(0.15)
if button == "right":
    user32.mouse_event(0x0008, 0, 0, 0, 0)   # right down
    time.sleep(0.05)
    user32.mouse_event(0x0010, 0, 0, 0, 0)   # right up
elif button == "wheel":
    user32.mouse_event(0x0800, 0, 0, int(sys.argv[3]) if len(sys.argv) > 3 else 120, 0)
else:
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
print("clicked", x, y, button)
