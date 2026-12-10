# -*- coding: utf-8 -*-
"""单独验证 jump 的抛物线。"""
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
pet.move(900, 600)

orig = pet._on_move_value
rows = []


def spy(t):
    orig(t)
    rows.append((round(float(t), 3), pet.x(), pet.y(), pet._kind, pet.face))


pet._on_move_value = spy

QTimer.singleShot(400, lambda: pet.move_to(M.QPoint(1200, 600), "jump"))
QTimer.singleShot(2400, lambda: (print("kind", pet._kind, flush=True),
                               print("rows", rows[:40], flush=True),
                               app.quit()))
sys.exit(app.exec_())
