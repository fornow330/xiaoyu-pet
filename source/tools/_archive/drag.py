# -*- coding: utf-8 -*-
"""真实鼠标拖拽（用来验证桌宠被拖出屏幕边缘后是否切到扒边状态）。"""
import ctypes
import sys
import time

u = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def at(x, y):
    u.SetCursorPos(int(x), int(y))


def main():
    x1, y1, x2, y2 = (int(v) for v in sys.argv[1:5])
    steps = int(sys.argv[5]) if len(sys.argv) > 5 else 24
    at(x1, y1)
    time.sleep(0.12)
    u.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.15)
    for i in range(1, steps + 1):
        t = i / float(steps)
        at(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        time.sleep(0.035)
    time.sleep(0.1)
    u.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    print("dragged", x2, y2)


if __name__ == "__main__":
    main()
