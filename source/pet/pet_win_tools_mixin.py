# -*- coding: utf-8 -*-
"""PetWindow 的窗口枚举与定位方法组（mixin）。

从 main.py 拆出；Win32 调用与界面依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetWinToolsMixin:
    def _visible_windows(self):
        """返回当前可见、带标题的顶层窗口：[(hwnd, title), ...]。"""
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            own_pid = os.getpid()
            found = []
            seen = set()

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def _enum(hwnd, _lparam):
                try:
                    if not user32.IsWindowVisible(hwnd):
                        return True
                    if user32.GetWindowTextLengthW(hwnd) <= 0:
                        return True
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == own_pid:
                        return True
                    ex = user32.GetWindowLongW(hwnd, -20)
                    if ex & 0x00000080:  # WS_EX_TOOLWINDOW
                        return True
                    buf = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd, buf, 256)
                    title = buf.value.strip()
                    if title and title not in seen:
                        seen.add(title)
                        found.append((hwnd, title))
                except Exception:
                    softlog.log_exception('main.PetWindow._visible_windows._enum@12815', gap=60)
                    pass
                return True

            user32.EnumWindows(_enum, 0)
            return found
        except Exception:
            return []

    def _focus_by_title(self, title):
        """按标题切换窗口；返回 (message, ok)。"""
        try:
            import ctypes
            title = str(title or "").strip().casefold()
            if not title:
                return "要切到哪个窗口？告诉我标题关键词", False
            wins = self._visible_windows()
            exact = [w for w in wins if w[1].casefold() == title]
            loose = [w for w in wins if title in w[1].casefold()]
            picks = exact or loose
            if not picks:
                return "没找到标题含「%s」的窗口" % title, False
            if len(picks) > 1:
                names = "、".join("「%s」" % w[1] for w in picks[:6])
                return "找到多个：%s；说完整一点的标题我再切" % names, False
            hwnd, name = picks[0]
            user32 = ctypes.windll.user32
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.BringWindowToTop(hwnd)
            ok = bool(user32.SetForegroundWindow(hwnd))
            if ok:
                return "切到「%s」啦" % name, True
            return "系统没让切到「%s」，点一下任务栏试试" % name, False
        except Exception as e:
            return "切窗口没成功：" + str(e)[:60], False

    def _layout_by_title(self, title, action):
        """按标题布局窗口；返回 (message, ok)。"""
        try:
            import ctypes
            from ctypes import wintypes

            title = str(title or "").strip().casefold()
            action = str(action or "").strip().lower()
            if not title:
                return "要调整哪个窗口？告诉我标题关键词", False
            if action not in ("maximize", "minimize", "restore",
                              "snap_left", "snap_right", "center"):
                return "不认识这个窗口动作", False
            wins = self._visible_windows()
            exact = [w for w in wins if w[1].casefold() == title]
            loose = [w for w in wins if title in w[1].casefold()]
            picks = exact or loose
            if not picks:
                return "没找到标题含「%s」的窗口" % title, False
            if len(picks) > 1:
                names = "、".join("「%s」" % w[1] for w in picks[:6])
                return "找到多个：%s；说完整一点的标题我再调" % names, False
            hwnd, name = picks[0]
            user32 = ctypes.windll.user32

            class RECT(ctypes.Structure):
                _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                            ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD),
                            ("rcMonitor", RECT), ("rcWork", RECT),
                            ("dwFlags", wintypes.DWORD)]

            if action == "maximize":
                user32.ShowWindow(hwnd, 3)       # SW_MAXIMIZE
            elif action == "minimize":
                user32.ShowWindow(hwnd, 6)       # SW_MINIMIZE
                return "把「%s」最小化啦" % name, True
            elif action == "restore":
                user32.ShowWindow(hwnd, 9)       # SW_RESTORE
            else:
                user32.ShowWindow(hwnd, 9)
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                mon = user32.MonitorFromWindow(hwnd, 2)  # nearest
                if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                    return "没读到显示器工作区，没法摆窗口", False
                work = mi.rcWork
                ww, wh = work.right - work.left, work.bottom - work.top
                if action == "snap_left":
                    x, y, w, h = work.left, work.top, ww // 2, wh
                elif action == "snap_right":
                    x, y, w, h = work.left + ww // 2, work.top, ww // 2, wh
                else:  # center
                    rect = RECT()
                    user32.GetWindowRect(hwnd, ctypes.byref(rect))
                    cw = min(max(320, rect.right - rect.left), ww)
                    ch = min(max(240, rect.bottom - rect.top), wh)
                    x = work.left + (ww - cw) // 2
                    y = work.top + (wh - ch) // 2
                    w, h = cw, ch
                user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0044)  # NOZORDER|SHOWWINDOW
            ok = bool(user32.SetForegroundWindow(hwnd))
            labels = {"maximize": "最大化", "minimize": "最小化",
                      "restore": "还原", "snap_left": "摆到左半屏",
                      "snap_right": "摆到右半屏", "center": "居中"}
            if ok:
                return "把「%s」%s啦" % (name, labels[action]), True
            return "把「%s」%s了，系统没让切到前台" % (name, labels[action]), True
        except Exception as e:
            return "调窗口没成功：" + str(e)[:60], False

    # ---- 开机自启
    def _run_key(self):
        return r"Software\Microsoft\Windows\CurrentVersion\Run"


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetWinToolsMixin
