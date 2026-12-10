# -*- coding: utf-8 -*-
"""用严格阈值找虹膜（橙褐色：蓝通道明显低于红通道），打印连通块尺寸。"""
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

im = Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")
a = np.asarray(im).astype(np.int32)
r, g, b = a[..., 0], a[..., 1], a[..., 2]
region = np.zeros(r.shape, dtype=bool)
region[38:82, 100:215] = True

masks = {
    "b<100": (r > 120) & (b < 110) & (r - b > 90) & region,
    "b<130": (r > 120) & (b < 130) & (r - b > 80) & (r - g > 40) & region,
}
for name, m in masks.items():
    lab, n = ndimage.label(ndimage.binary_closing(m, iterations=1))
    comps = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 15:
            continue
        comps.append((int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), len(xs)))
    comps.sort(key=lambda c: -c[4])
    print(name, comps[:5])

    dbg = im.copy()
    d = ImageDraw.Draw(dbg)
    px = np.asarray(dbg).copy()
    px[m] = [255, 0, 255, 255]
    dbg = Image.fromarray(px, "RGBA").crop((100, 35, 215, 85))
    dbg = dbg.resize((dbg.width * 9, dbg.height * 9), Image.NEAREST)
    w = Image.new("RGBA", dbg.size, (255, 255, 255, 255))
    w.alpha_composite(dbg)
    w.save(os.path.join(OUT, "iris_probe_%s.png" % name.replace("<", "lt")))
print("ok")
