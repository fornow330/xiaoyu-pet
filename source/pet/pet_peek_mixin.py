# -*- coding: utf-8 -*-
"""PetWindow 的"让一让"方法组（mixin）：按住 Ctrl 悬停 → 变透明 + 放行点击。

桌宠挡住一段正文时，不用把她拖走：把鼠标放上去按住 Ctrl，她淡到几乎看不见，
点击也直接穿到下面的窗口；松开 Ctrl 或移开鼠标就恢复。用 Win32 的
WS_EX_TRANSPARENT 做真穿透（Qt 的 WA_TransparentForMouseEvents 对顶层窗口不可靠）。
"""
from __future__ import annotations

import softlog

from PyQt5.QtGui import QCursor


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


VK_CONTROL = 0x11
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000


class PetPeekMixin:
    def peek_enabled(self):
        try:
            return bool(CFG.get("peek_on", True))
        except Exception:
            return True

    def _ctrl_down(self):
        try:
            import ctypes
            return bool(ctypes.windll.user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        except Exception:
            return False

    def _set_click_through(self, on):
        """真实穿透：加 WS_EX_TRANSPARENT，鼠标事件直接落到下面的窗口。"""
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            ex = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
            if on:
                ex |= WS_EX_TRANSPARENT | WS_EX_LAYERED
            else:
                ex &= ~WS_EX_TRANSPARENT
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
            # 回读确认：句柄还没真正创建时 Set 会静默失败，
            # 这时候宁可不变透明，也不能让用户以为点得穿
            got = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
            return bool(got & WS_EX_TRANSPARENT) == bool(on)
        except Exception:
            softlog.log_exception('peek.set_click_through', gap=60)
            return False

    def enterEvent(self, ev):
        try:
            self.power_touch("鼠标靠近")
        except Exception:
            _ = None
        try:
            if self.peek_enabled() and not getattr(self, "_peeking", False):
                timer = getattr(self, "t_peek", None)
                if timer is not None and not timer.isActive():
                    timer.start()
        except Exception:
            softlog.log_exception('peek.enterEvent', gap=60)
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        try:
            if not getattr(self, "_peeking", False):
                timer = getattr(self, "t_peek", None)
                if timer is not None:
                    timer.stop()
        except Exception:
            softlog.log_exception('peek.leaveEvent', gap=60)
        super().leaveEvent(ev)

    def _peek_tick(self):
        try:
            if self._peeking:
                inside = self.frameGeometry().contains(QCursor.pos())
                if (not self._ctrl_down() or not inside
                        or getattr(self, "dragging", False)):
                    self._peek_end()
                    if not inside:
                        self.t_peek.stop()
                return
            if not self.isVisible() or getattr(self, "dragging", False):
                return
            if not self.peek_enabled():
                self.t_peek.stop()
                return
            if not self.frameGeometry().contains(QCursor.pos()):
                self.t_peek.stop()
                return
            if self._ctrl_down():
                self._peek_begin()
        except Exception:
            softlog.log_exception('peek.tick', gap=60)

    def _peek_begin(self):
        if getattr(self, "_peeking", False):
            return
        op = 0.22
        try:
            op = float(CFG.get("peek_opacity", 0.22))
        except Exception:
            op = 0.22
        op = max(0.06, min(0.65, op))
        self._peek_prev_opacity = float(self.windowOpacity())
        self._peeking = True
        try:
            self.setWindowOpacity(op)
        except Exception:
            softlog.log_exception('peek.set_opacity', gap=60)
        if not self._set_click_through(True):
            # 穿透失败就只透明、不假装能点下面
            self._peeking = False
            try:
                self.setWindowOpacity(self._peek_prev_opacity)
            except Exception:
                _ = None
            return
        log_action("遮挡", "让一让", "按住 Ctrl · 透明 %.2f · 点击放行" % op, "quiet")

    def _peek_end(self):
        if not getattr(self, "_peeking", False):
            return
        self._peeking = False
        self._set_click_through(False)
        try:
            self.setWindowOpacity(float(getattr(self, "_peek_prev_opacity", 1.0)))
        except Exception:
            softlog.log_exception('peek.restore_opacity', gap=60)
        log_action("遮挡", "恢复", "松开 Ctrl · 回到正常显示", "quiet")

    def hideEvent(self, ev):
        # 万一在透明状态里被托盘收起，样式位不能留在穿透上
        try:
            self._peek_end()
            timer = getattr(self, "t_peek", None)
            if timer is not None:
                timer.stop()
        except Exception:
            softlog.log_exception('peek.hideEvent', gap=60)
        super().hideEvent(ev)

    def toggle_peek(self):
        CFG["peek_on"] = not bool(CFG.get("peek_on", True))
        save_cfg(CFG)
        if not CFG["peek_on"]:
            self._peek_end()
        self.build_menu()
        self.bubble.show_text("按住 Ctrl 让一让：%s" % ("开" if CFG["peek_on"] else "关"),
                              self.tail_point(), 2600)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetPeekMixin