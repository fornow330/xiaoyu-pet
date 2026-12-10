# -*- coding: utf-8 -*-
"""把 Sprites.swayed 的 10 个相位摊到棋盘底上，排查形变后是否出现色块。"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "pet"))

from PyQt5 import QtCore, QtGui, QtWidgets  # noqa: E402

import main as petmod  # noqa: E402


def main():
    app = QtWidgets.QApplication(sys.argv[:1])
    sp = petmod.Sprites(os.path.join(HERE, "pet", "assets"))
    cell_w, cell_h = sp.canvas_w, sp.canvas_h
    out = QtGui.QImage(cell_w * 5, cell_h * 2, QtGui.QImage.Format_ARGB32)
    out.fill(QtGui.QColor(40, 40, 40))
    p = QtGui.QPainter(out)
    for i in range(10):
        pm = sp.swayed("idle", i)
        x, y = (i % 5) * cell_w, (i // 5) * cell_h
        p.fillRect(x, y, cell_w, cell_h, QtGui.QColor(70, 70, 70) if (i % 2) else QtGui.QColor(45, 45, 45))
        p.drawPixmap(x, y, pm)
    p.end()
    path = os.path.join(HERE, "_ref_frames", "sway_check.png")
    out.save(path)
    print(path, out.width(), out.height())


if __name__ == "__main__":
    main()
