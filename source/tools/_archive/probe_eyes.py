# -*- coding: utf-8 -*-
"""在 idle 帧里用眼白（近白且低饱和）定位左右眼，输出候选框和放大图。"""
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

im = Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")
W, H = im.size
a = np.asarray(im).astype(np.float32)
r, g, b = a[..., 0], a[..., 1], a[..., 2]
mx = np.maximum(np.maximum(r, g), b)
mn = np.minimum(np.minimum(r, g), b)
sclera = (mx > 225) & ((mx - mn) < 18) & (a[..., 3] > 200)
band = np.zeros((H, W), dtype=bool)
band[40:82, 58:142] = True
m = sclera & band
lab, n = ndimage.label(m)
comps = []
for i in range(1, n + 1):
    ys, xs = np.where(lab == i)
    if len(xs) < 8:
        continue
    comps.append((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1, len(xs)))
comps.sort(key=lambda c: -c[4])
print("sclera comps", comps[:6])
for c in comps[:2]:
    print("box", c)

# 画框检查
dbg = im.copy()
d = ImageDraw.Draw(dbg)
for c in comps[:2]:
    d.rectangle([c[0], c[1], c[2], c[3]], outline=(255, 0, 0))
dbg.crop((40, 30, 160, 100)).resize((120 * 6, 70 * 6), Image.LANCZOS).save(os.path.join(OUT, "eye_probe.png"))
print("ok")
