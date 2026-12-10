# -*- coding: utf-8 -*-
"""立绘模块接线：把素材读取函数交给 sprites，并导出 Sprites 类。"""
import sprites


def build(ns):
    sprites.bind(ns["asset_bytes"], ns["asset_pixmap"], ns["load_custom_skin"])
    ns["Sprites"] = sprites.Sprites
