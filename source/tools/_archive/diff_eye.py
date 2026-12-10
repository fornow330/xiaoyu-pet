# -*- coding: utf-8 -*-
"""把 idle→eye_left 的差异像素涂红，放大看到底是哪里变了。"""
import os

import numpy as np
from PIL import Image
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

a = np.asarray(Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")).astype(int)
b = np.asarray(Image.open(os.path.join(ASSETS, "eye_left.png")).convert("RGBA")).astype(int)
d = np.abs(a[:, :, :3] - b[:, :, :3]).max(axis=2)
mask = d > 12

img = Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")
px = np.asarray(img).copy()
px[mask] = [255, 0, 0, 255]
out = Image.fromarray(px, "RGBA").crop((95, 20, 235, 100))
out = out.resize((out.width * 8, out.height * 8), Image.NEAREST)
w = Image.new("RGBA", out.size, (255, 255, 255, 255))
w.alpha_composite(out)
w.save(os.path.join(OUT, "diff_eye.png"))

ys, xs = np.where(mask)
print("changed", len(xs), "bbox", (xs.min(), ys.min(), xs.max(), ys.max()))
rows = np.bincount(ys)[ys.min():ys.max() + 1]
print("rows with most changes:", np.argsort(rows)[-6:] + ys.min())
