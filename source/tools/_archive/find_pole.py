# -*- coding: utf-8 -*-
"""找全身扒边图里那根竖柱的左边缘。"""
import os
import glob
import numpy as np
from PIL import Image

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_ref_frames", "raw")
paths = sorted(glob.glob(os.path.join(RAW, "peek_*.png")), key=os.path.getmtime)
p = paths[-1]
print("file", os.path.basename(p))
im = Image.open(p).convert("RGB")
a = np.asarray(im).astype(np.int16)
h, w = a.shape[:2]
mn, mx = a.min(axis=2), a.max(axis=2)
light = (mn > 150) & ((mx - mn) < 30)
g = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
green = g > 50
print("size", (w, h))
for x in range(int(w * 0.45), w, 20):
    print(x, "light %.2f" % light[:, x].mean(), "green %.2f" % green[:, x].mean(),
          "mid rgb", a[h // 2, x].tolist())
