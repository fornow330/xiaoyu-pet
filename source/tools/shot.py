# -*- coding: utf-8 -*-
"""截图桌面，用来验收桌宠显示效果。"""
import os
import sys

from PyQt5 import QtWidgets
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OUT = os.path.join(BASE, "_ref_frames")
name = sys.argv[1] if len(sys.argv) > 1 else "shot.png"

app = QtWidgets.QApplication(sys.argv[:1])
scr = app.primaryScreen()
pg = scr.grabWindow(0)
pg.save(os.path.join(OUT, name))
print(pg.width(), pg.height())
