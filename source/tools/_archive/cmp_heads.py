# -*- coding: utf-8 -*-
"""检查各变体与 idle 的头部差异：先做 alpha 掩膜配准，再出对比图。"""
import os

import numpy as np
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

names = ["idle", "eyes_left", "eyes_right", "eyes_up", "eyes_down", "blink_half", "blink_closed",
         "pose_tiptoe", "pose_shift"]

idle = Image.open(os.path.join(A, "idle.png")).convert("RGBA")
ia = np.asarray(idle)[..., 3]

def shift_best(img):
    """在 +-10px 内找让 alpha 重叠最大的位移。"""
    a = np.asarray(img)[..., 3]
    best = (0, 0, -1)
    for dy in range(-10, 11, 2):
        for dx in range(-10, 11, 2):
            b = np.roll(np.roll(a, dy, axis=0), dx, axis=1)
            score = np.logical_and(ia > 60, b > 60).sum()
            if score > best[2]:
                best = (dy, dx, score)
    return best

# 头部区域（idle 内容顶部往下 26%）
head_h = int(idle.height * 0.26)
sheet = Image.new("RGBA", (0, 0))
tiles = []
for n in names:
    im = Image.open(os.path.join(A, n + ".png")).convert("RGBA")
    if n != "idle":
        dy, dx, _ = shift_best(im)
        a = np.asarray(im)
        b = np.roll(np.roll(a, dy, axis=0), dx, axis=1)
        im = Image.fromarray(b, "RGBA")
        print(n, "shift", dy, dx)
    tile = im.crop((0, 0, im.width, head_h)).resize((im.width * 2, head_h * 2), Image.LANCZOS)
    tiles.append((n, tile))

w = max(t[1].width for t in tiles)
sheet = Image.new("RGBA", (w * 4 + 30, (head_h * 2 + 20) * 2 + 10), (250, 250, 250, 255))
for i, (n, tile) in enumerate(tiles):
    col, row = i % 4, i // 4
    sheet.alpha_composite(tile, (col * (w + 10), row * (head_h * 2 + 20)))
sheet.save(os.path.join(OUT, "cmp_heads.png"))
print("sheet", sheet.size)
