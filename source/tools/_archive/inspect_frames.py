# -*- coding: utf-8 -*-
"""检查 idle 与各表情帧的差异区域，并导出放大的脸部图。"""
import os

import numpy as np
from PIL import Image
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

idle = Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")
idle.crop((20, 0, 172, 100)).resize((152 * 6, 100 * 6), Image.LANCZOS).save(os.path.join(OUT, "idle_head.png"))

base = np.array(idle).astype(int)
for tag in ["blink_closed", "blink_half", "eye_left", "eye_right", "eye_up", "eye_down"]:
    v = np.array(Image.open(os.path.join(ASSETS, tag + ".png")).convert("RGBA")).astype(int)
    diff = np.abs(base[:, :, :3] - v[:, :, :3]).sum(axis=2)
    ys, xs = np.where(diff > 18)
    if len(xs):
        print(tag, "changed", len(xs), "bbox", (xs.min(), ys.min(), xs.max(), ys.max()))
    else:
        print(tag, "no change")
print("done")
