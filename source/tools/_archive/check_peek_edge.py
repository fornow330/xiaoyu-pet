# -*- coding: utf-8 -*-
"""检查 peek.png 左边缘是否残留墙的灰边。"""
import os
import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet", "assets")
im = Image.open(os.path.join(OUT, "peek.png")).convert("RGBA")
a = np.asarray(im)
print("size", im.size)
for x in range(0, 6):
    col = a[:, x]
    vis = col[col[:, 3] > 60]
    if len(vis) == 0:
        print("col", x, "empty")
        continue
    rgb = vis[:, :3].astype(int)
    print("col", x, "visible", len(vis), "meanRGB", rgb.mean(axis=0).round(1),
          "minRGB", rgb.min(axis=0), "maxRGB", rgb.max(axis=0))
# 统计左 2 列里"浅灰接近墙色"的像素数量
for x in range(0, 4):
    col = a[:, x][:, :3].astype(int)
    alpha = a[:, x][:, 3]
    grey = (col.max(axis=1) - col.min(axis=1) < 20) & (col.min(axis=1) > 150) & (alpha > 60)
    print("col", x, "浅灰像素数", int(grey.sum()))
