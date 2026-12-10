# -*- coding: utf-8 -*-
"""往屏幕指定坐标发一次滚轮（验收悬停缩放）。"""
import ctypes
import sys
import time

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

x, y = int(sys.argv[1]), int(sys.argv[2])
delta = int(sys.argv[3])
user32.SetCursorPos(x, y)
time.sleep(0.3)
for _ in range(3):
    user32.mouse_event(0x0800, 0, 0, delta, 0)
    time.sleep(0.12)
print("wheel", x, y, delta)
