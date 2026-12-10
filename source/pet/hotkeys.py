# -*- coding: utf-8 -*-
"""全局热键：解析组合键、常驻注册线程、可用性预检。

从 main.py 拆出来，便于单测；不依赖 main 的任何全局变量。
"""
from __future__ import annotations

from PyQt5.QtCore import QThread, pyqtSignal

import softlog

HOTKEY_MODS = {"ctrl": 0x0002, "shift": 0x0004, "alt": 0x0001, "win": 0x0008}


def parse_hotkey(text):
    """把 "Ctrl+Shift+A" 解析成 RegisterHotKey 的 (modifiers, vk)；解析不了返回 None。"""
    text = (text or "").strip()
    if not text:
        return None
    mods, vk = 0, None
    for raw in text.replace(" ", "").split("+"):
        low = raw.lower()
        if low in HOTKEY_MODS:
            mods |= HOTKEY_MODS[low]
            continue
        if len(raw) == 1 and raw.isalnum():
            vk = ord(raw.upper())
            continue
        if low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
            vk = 0x70 + int(low[1:]) - 1
            continue
        vk = None
    return (mods, vk) if vk else None


class HotKeyThread(QThread):
    """常驻热键线程：启动后注册全局热键并跑消息循环，退出时逐个注销。"""
    triggered = pyqtSignal(str)          # 参数是动作名：annot / domain

    BASE_ID = 0xB001
    IDS = {"annot": 0xB001, "domain": 0xB007}

    def __init__(self, bindings=None):
        super().__init__()
        self.bindings = list(bindings or [])      # [(action, "Ctrl+Shift+A"), ...]
        self.ok_map = {}                          # action -> 是否注册成功
        self._tid = 0
        self._registered = []

    def run(self):
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._tid = int(kernel32.GetCurrentThreadId())
            ids = {}
            for action, seq in self.bindings:
                parsed = parse_hotkey(seq)
                if not parsed:
                    self.ok_map[action] = False
                    continue
                hid = self.IDS.get(action, self.BASE_ID)
                user32.UnregisterHotKey(None, hid)      # 先清掉同 ID 的残留
                ok = bool(user32.RegisterHotKey(None, hid, parsed[0], parsed[1]))
                self.ok_map[action] = ok
                if ok:
                    ids[hid] = action
                    self._registered.append(hid)
            if not ids:
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == 0x0312 and msg.wParam in ids:
                    self.triggered.emit(ids[msg.wParam])
            for hid in self._registered:
                user32.UnregisterHotKey(None, hid)
            self._tid = 0
        except Exception:
            softlog.log_exception('hotkeys.HotKeyThread.run', gap=60)
            pass

    def stop(self):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            for hid in getattr(self, "_registered", []):
                user32.UnregisterHotKey(None, hid)
            tid = int(getattr(self, "_tid", 0) or 0)
            if tid:
                user32.PostThreadMessageW(tid, 0x0012, 0, 0)   # WM_QUIT
        except Exception:
            softlog.log_exception('hotkeys.HotKeyThread.stop', gap=60)
            pass
        self.quit()


def suggest_hotkey(action, used, checker=None, prefix="Ctrl+Alt+"):
    """从 A-Z 里找一个没被占用的组合；checker 可注入，方便单测。"""
    used = {str(x).upper() for x in (used or []) if str(x).strip()}
    checker = checker or check_hotkeys
    for letter in "QWERTYUIOPASDFGHJKLZXCVBNM":
        cand = prefix + letter
        if cand.upper() in used:
            continue
        try:
            if checker([(action, cand)]).get(action):
                return cand
        except Exception:
            softlog.log_exception('hotkeys.suggest_hotkey', gap=60)
    return ""


def check_hotkeys(bindings):
    """只做一次可用性检查：注册后立刻注销，不启动任何常驻消息循环。"""
    ok_map = {}
    try:
        import ctypes
        user32 = ctypes.windll.user32
    except Exception:
        return {str(a): False for a, _seq in (bindings or [])}
    for action, seq in (bindings or []):
        parsed = parse_hotkey(seq)
        if not parsed:
            ok_map[action] = False
            continue
        hid = HotKeyThread.IDS.get(action, HotKeyThread.BASE_ID)
        try:
            user32.UnregisterHotKey(None, hid)
            ok = bool(user32.RegisterHotKey(None, hid, parsed[0], parsed[1]))
            ok_map[action] = ok
            if ok:
                user32.UnregisterHotKey(None, hid)
        except Exception:
            ok_map[action] = False
    return ok_map
