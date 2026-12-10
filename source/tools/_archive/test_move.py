# -*- coding: utf-8 -*-
"""验证移动动画：走/跳/飞/传送 各跑一遍并打印轨迹。"""
import os
import sys

from PyQt5 import QtWidgets
from PyQt5.QtCore import QTimer

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet")
sys.path.insert(0, HERE)
import main as M  # noqa: E402

app = QtWidgets.QApplication(sys.argv[:1])
pet = M.PetWindow()
pet.apply_scale(300, remember=False)
pet.move(300, 600)
trace = {}


def rec(tag):
    trace.setdefault(tag, []).append((pet.x(), pet.y(), pet.face))


def watch(tag, n=12, delay=600, gap=110):
    for i in range(n):
        QTimer.singleShot(delay + i * gap, lambda t=tag: rec(t))


QTimer.singleShot(500, lambda: (print("start", pet.x(), pet.y(), flush=True),
                               pet.walk_random("walk")))
watch("walk")
QTimer.singleShot(2100, lambda: print("walk", trace.get("walk"), flush=True))

QTimer.singleShot(2200, lambda: pet.walk_random("jump"))
watch("jump", 12, 2300)
QTimer.singleShot(3600, lambda: print("jump", trace.get("jump"), flush=True))

QTimer.singleShot(3700, lambda: pet.walk_random("fly"))
watch("fly", 12, 3800)
QTimer.singleShot(5000, lambda: print("fly", trace.get("fly"), flush=True))

QTimer.singleShot(5100, lambda: pet.move_to(M.QPoint(500, 700), "teleport"))
watch("tp", 8, 5200)
QTimer.singleShot(5800, lambda: print("tp", trace.get("tp"), flush=True))
QTimer.singleShot(6000, app.quit)

sys.exit(app.exec_())
