# -*- coding: utf-8 -*-
"""在头部区域画 5px 网格并放大，用来量出精确的眼框坐标。"""
import os

from PIL import Image, ImageDraw
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

im = Image.open(os.path.join(ASSETS, "idle.png")).convert("RGBA")
box = (95, 20, 235, 100)
crop = im.crop(box)
z = 8
big = crop.resize((crop.width * z, crop.height * z), Image.LANCZOS)
white = Image.new("RGBA", big.size, (255, 255, 255, 255))
white.alpha_composite(big)
d = ImageDraw.Draw(white)
for x in range(box[0], box[2] + 1, 5):
    px = (x - box[0]) * z
    d.line([(px, 0), (px, white.height)], fill=(0, 160, 255, 120))
    if x % 20 == 0:
        d.text((px + 2, 2), str(x), fill=(0, 90, 200))
for y in range(box[1], box[3] + 1, 5):
    py = (y - box[1]) * z
    d.line([(0, py), (white.width, py)], fill=(0, 160, 255, 120))
    if y % 20 == 0:
        d.text((2, py + 1), str(y), fill=(0, 90, 200))
white.save(os.path.join(OUT, "eye_grid.png"))
print(white.size)
