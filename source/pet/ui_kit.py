# -*- coding: utf-8 -*-
"""弹窗公共外壳：统一 QSS、点外面关闭、全局只装一个鼠标钩子。

几何尺寸/屏幕判断仍留在 main（`dialog_size` 依赖 `geo_at`），这里只收
“所有窗口都要用”的样式和关闭逻辑，避免每个窗口各写一套。
"""
from __future__ import annotations

import ctypes
import softlog
import time

from PyQt5 import QtGui
from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QApplication

SCROLLBAR_QSS = """
QScrollBar:vertical {
    background: #f3e6da;
    width: 10px;
    margin: 0px;
    border: none;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #dfa87e;
    min-height: 28px;
    border-radius: 4px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover { background: #d49466; }
QScrollBar::handle:vertical:pressed { background: #c47f4f; }
QScrollBar::handle:vertical:disabled { background: #d8c9bb; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px; background: none; border: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
QScrollBar:horizontal {
    background: #f3e6da;
    height: 10px;
    margin: 0px;
    border: none;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #dfa87e;
    min-width: 28px;
    border-radius: 4px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover { background: #d49466; }
QScrollBar::handle:horizontal:pressed { background: #c47f4f; }
QScrollBar::handle:horizontal:disabled { background: #d8c9bb; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px; background: none; border: none;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}
"""

STYLE_SET = """
QWidget { background: #fff8f3; color: #473a2c; font-size: 13px; }
QLabel.h { color: #b06a52; font-weight: 600; margin-top: 10px; }
QLineEdit, QComboBox, QSpinBox { background: #fff; border: 1px solid #e7cfc2; border-radius: 8px;
                                 padding: 5px 8px; }
QPlainTextEdit { background: #fff; border: 1px solid #e7cfc2; border-radius: 8px;
                 padding: 4px 6px; }
QPushButton { background: #f6d3c4; border: none; border-radius: 8px; padding: 6px 14px; color: #6b4130; }
QPushButton:hover { background: #efb8a2; }
QPushButton:disabled { background: #e9e3dd; color: #aaa19a; }
QCheckBox { padding: 3px 0; }
""" + SCROLLBAR_QSS

_OUTSIDE_WINS = []
_OUTSIDE_TIMER = None
_HOOK_HANDLE = None
_HOOK_CB = None
_HOOK_PENDING = False
_FALLBACK_EDGE = False
_HOOK_BRIDGE = None


class _HookBridge(QObject):
    """把全局钩子回调（消息泵线程）里发生的事，排队丢回 Qt 事件循环。

    钩子回调里不能干重活：手一慢，整台机器的鼠标都会顿。
    所以回调只 emit 一个信号，真正的分发交给事件循环下一轮。
    """

    pressed = pyqtSignal()


def _bridge():
    global _HOOK_BRIDGE
    if _HOOK_BRIDGE is None:
        _HOOK_BRIDGE = _HookBridge()
        _HOOK_BRIDGE.pressed.connect(_dispatch_outside_press,
                                     Qt.QueuedConnection)
    return _HOOK_BRIDGE


class _OutsideCloseMixin:
    """让弹窗和设置窗一样：点窗口外面就关。"""

    def showEvent(self, ev):
        self._shown_at = time.time()
        attach_outside_close(self)      # 上一轮弹窗全关后监视器会停，这次要重新装上
        super().showEvent(ev)

    def request_outside_close(self):
        if outside_close_common(self):
            self.close()


def _alive_outside_wins():
    """清掉已经关掉的窗口；全关了就返回空，调用方负责停表卸钩。"""
    alive = []
    for w in list(_OUTSIDE_WINS):
        try:
            if w.isVisible():
                alive.append(w)
        except Exception:
            continue
    _OUTSIDE_WINS[:] = alive
    return alive


def _uninstall_mouse_hook():
    global _HOOK_HANDLE, _HOOK_CB, _HOOK_PENDING
    if _HOOK_HANDLE:
        try:
            ctypes.windll.user32.UnhookWindowsHookEx(_HOOK_HANDLE)
        except Exception:
            softlog.log_exception('ui_kit._uninstall_mouse_hook@117', gap=60)
            pass
    _HOOK_HANDLE = None
    _HOOK_CB = None
    _HOOK_PENDING = False


def _stop_outside_monitor():
    """没有弹窗时彻底停掉 60ms 轮询和全局鼠标钩子，空闲不再被叫醒。"""
    if _OUTSIDE_TIMER is not None:
        try:
            _OUTSIDE_TIMER.stop()
        except Exception:
            softlog.log_exception('ui_kit._stop_outside_monitor@129', gap=60)
            pass
    _uninstall_mouse_hook()


def _dispatch_outside_press():
    wins = _alive_outside_wins()
    if not wins:
        # 没有窗口要关了：顺手卸钩子，平时不占任何资源
        _stop_outside_monitor()
        return
    for w in wins:
        try:
            w.request_outside_close()
        except Exception:
            softlog.log_exception('ui_kit._dispatch_outside_press@138', gap=60)
            pass
    if not _alive_outside_wins():
        _stop_outside_monitor()


def _install_mouse_hook():
    """装一个全局低级鼠标钩子，只记“左键按下过”这一个标记。"""
    global _HOOK_HANDLE, _HOOK_CB
    try:
        user32 = ctypes.windll.user32
        lresult = ctypes.c_ssize_t
        proto = ctypes.WINFUNCTYPE(lresult, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p)

        def _cb(n_code, w_param, l_param):
            global _HOOK_PENDING
            try:
                if n_code >= 0 and w_param in (0x0201, 0x0203):  # 左键按下 / 双击
                    _HOOK_PENDING = True
                    _bridge().pressed.emit()    # 排队，回调里不做任何分发
            except Exception:
                softlog.log_exception('ui_kit._install_mouse_hook._cb@155', gap=60)
                pass
            try:
                return user32.CallNextHookEx(None, n_code, w_param, l_param)
            except Exception:
                return 0

        _HOOK_CB = proto(_cb)
        _HOOK_HANDLE = user32.SetWindowsHookExW(14, _HOOK_CB, None, 0)  # WH_MOUSE_LL
        return bool(_HOOK_HANDLE)
    except Exception:
        _HOOK_HANDLE = None
        return False


def _poll_outside_all():
    """定时把钩子记下的点击分发给各窗口；钩子装不上时退回 GetAsyncKeyState 轮询。"""
    global _HOOK_PENDING, _FALLBACK_EDGE
    if not _alive_outside_wins():
        _stop_outside_monitor()
        return
    if _HOOK_HANDLE:
        if _HOOK_PENDING:
            _HOOK_PENDING = False
            _dispatch_outside_press()
        return
    try:
        state = int(ctypes.windll.user32.GetAsyncKeyState(0x01))
    except Exception:
        return
    down = bool(state & 0x8001)
    if down and not _FALLBACK_EDGE:
        _FALLBACK_EDGE = True
        _dispatch_outside_press()
    elif not down:
        _FALLBACK_EDGE = False


def attach_outside_close(win):
    """登记一个“点窗口外面就关”的窗口；窗口需自己实现 request_outside_close()。

    有全局鼠标钩子时完全事件驱动：钩子回调 emit 一次，事件循环里分发，
    不再需要 60ms 轮询（那是每秒 16 次唤醒，专门用来阻止 CPU 深睡的）。
    钩子装不上才退回轮询兜底。
    """
    global _OUTSIDE_TIMER
    if win not in _OUTSIDE_WINS:
        _OUTSIDE_WINS.append(win)
    if _HOOK_HANDLE is None:
        _install_mouse_hook()
    if _HOOK_HANDLE:
        _bridge()                       # 确保信号已连上分发函数
        if _OUTSIDE_TIMER is not None:
            try:
                _OUTSIDE_TIMER.stop()
            except Exception:
                softlog.log_exception('ui_kit.attach_outside_close@208', gap=60)
                pass
        return _OUTSIDE_TIMER
    if _OUTSIDE_TIMER is None:
        _OUTSIDE_TIMER = QTimer(QApplication.instance())
        _OUTSIDE_TIMER.setInterval(60)
        _OUTSIDE_TIMER.timeout.connect(_poll_outside_all)
        _OUTSIDE_TIMER.start()
    elif not _OUTSIDE_TIMER.isActive():
        _OUTSIDE_TIMER.start()
    return _OUTSIDE_TIMER


def attach_generic_outside_close(win, pet=None):
    """给 extras 里的现成 QDialog 补上“点外面就关”；每次 show 前调用刷新时间。"""
    if pet is not None and getattr(win, "pet", None) is None:
        win.pet = pet
    win._shown_at = time.time()

    def _request():
        if outside_close_common(win):
            win.close()

    win.request_outside_close = _request
    return attach_outside_close(win)


def outside_close_common(win):
    """通用判断：刚弹出 0.3 秒内不关；有下拉/菜单弹出层时不关；点在窗口矩形里不关。"""
    if time.time() - getattr(win, "_shown_at", 0.0) < 0.3:
        return False
    modal = QApplication.activeModalWidget()
    if modal is not None and modal is not win:
        return False
    popup = QApplication.activePopupWidget()
    if popup is not None and popup.isVisible():
        return False
    pos = QtGui.QCursor.pos()
    if win.frameGeometry().contains(pos):
        return False
    for w in QApplication.topLevelWidgets():
        if w is win or not w.isVisible():
            continue
        try:
            if (int(w.windowFlags()) & int(Qt.Popup)) and w.geometry().contains(pos):
                return False
        except Exception:
            softlog.log_exception('ui_kit.outside_close_common@242', gap=60)
            pass
    pet = getattr(win, "pet", None)
    if pet is not None:
        try:
            if pet.isVisible() and pet.geometry().contains(pos):
                return True
        except Exception:
            softlog.log_exception('ui_kit.outside_close_common@249', gap=60)
            pass
    return True
