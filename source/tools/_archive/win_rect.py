# -*- coding: utf-8 -*-
"""列出小羽进程的所有窗口矩形，用于精确定位截图区域。"""
import ctypes
import subprocess
import sys
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

pids = []
out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq pythonw.exe", "/FO", "CSV"],
                     capture_output=True, text=True).stdout
for line in out.splitlines()[1:]:
    parts = [p.strip('"') for p in line.split('","')]
    if len(parts) >= 2 and parts[1].isdigit():
        pids.append(int(parts[1]))

print("pids", pids)

found = []


@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(hwnd, lparam):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value in pids and user32.IsWindowVisible(hwnd):
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        title = ctypes.create_unicode_buffer(128)
        user32.GetWindowTextW(hwnd, title, 128)
        found.append((title.value, r.left, r.top, r.right, r.bottom))
    return True


user32.EnumWindows(cb, 0)
for f in found:
    print(f)
