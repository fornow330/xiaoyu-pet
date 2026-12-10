# -*- coding: utf-8 -*-
"""列出 python/pythonw 进程的所有可见窗口矩形（含类名），排查桌宠窗口。"""
import ctypes
import subprocess
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

pids = []
for exe in ("python.exe", "pythonw.exe"):
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + exe, "/FO", "CSV"],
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
        title = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(hwnd, title, 200)
        cls = ctypes.create_unicode_buffer(200)
        user32.GetClassNameW(hwnd, cls, 200)
        found.append((title.value, cls.value, r.left, r.top, r.right, r.bottom))
    return True


user32.EnumWindows(cb, 0)
for f in found:
    print(f)
print("total", len(found))
