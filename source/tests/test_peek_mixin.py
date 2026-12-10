# -*- coding: utf-8 -*-
"""让一让（peek）模块：QCursor / softlog 必须真的能拿到，tick 不能炸。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet"))

from PyQt5.QtCore import QRect

import pet_peek_mixin


class _Timer(object):
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class _Dummy(object):
    _peeking = False
    dragging = False

    def __init__(self):
        self.t_peek = _Timer()

    def isVisible(self):
        return True

    def peek_enabled(self):
        return True

    def frameGeometry(self):
        return QRect(0, 0, 10, 10)   # 鼠标不在里面 → 应当停表返回

    def _ctrl_down(self):
        return False


class PeekMixinTest(unittest.TestCase):
    def test_module_has_runtime_deps(self):
        self.assertTrue(callable(pet_peek_mixin.QCursor.pos))
        self.assertTrue(callable(pet_peek_mixin.softlog.log_exception))

    def test_tick_outside_window_stops_timer(self):
        dummy = _Dummy()
        pet_peek_mixin.PetPeekMixin._peek_tick(dummy)
        self.assertTrue(dummy.t_peek.stopped)


if __name__ == "__main__":
    unittest.main()
