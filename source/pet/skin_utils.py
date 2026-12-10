# -*- coding: utf-8 -*-
"""自定义立绘：用户导入的 PNG 按原画布等比缩放、底部居中，不撑坏桌宠窗口。

从 main.py 拆出；皮肤目录由 build(globals()) 注入。
"""
from __future__ import annotations

import os

from PyQt5 import QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPainter


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
def custom_skin_path(name="idle"):
    """用户自己导入的立绘放 AppData，不动 assets.pak；删掉就恢复默认。"""
    return os.path.join(SKIN_DIR, "%s.png" % name)


def custom_skin_active():
    return os.path.isfile(custom_skin_path("idle"))


def load_custom_skin(canvas_w, canvas_h):
    """把用户图片按原画布等比缩放、底部居中，避免尺寸不一致把桌宠窗口撑坏。"""
    path = custom_skin_path("idle")
    if not os.path.isfile(path):
        return None
    src = QtGui.QPixmap(path)
    if src.isNull():
        return None
    scaled = src.scaled(max(1, canvas_w), max(1, canvas_h),
                        Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QtGui.QPixmap(canvas_w, canvas_h)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.drawPixmap((canvas_w - scaled.width()) // 2,
                 canvas_h - scaled.height(), scaled)
    p.end()
    return out


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return custom_skin_path, custom_skin_active, load_custom_skin
