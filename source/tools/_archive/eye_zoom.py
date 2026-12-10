# -*- coding: utf-8 -*-
"""放大双眼区域，检查各眼神帧是否自然。"""
import os

from PIL import Image
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

tags = ["idle", "eye_left", "eye_right", "eye_up", "eye_down", "blink_closed"]
box = (128, 42, 196, 84)
z = 9
tiles = []
for t in tags:
    im = Image.open(os.path.join(ASSETS, t + ".png")).convert("RGBA").crop(box)
    big = im.resize((im.width * z, im.height * z), Image.LANCZOS)
    w = Image.new("RGBA", big.size, (255, 255, 255, 255))
    w.alpha_composite(big)
    tiles.append(w)

tw, th = tiles[0].size
sheet = Image.new("RGBA", (tw * 3, th * 2), (255, 255, 255, 255))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % 3) * tw, (i // 3) * th))
sheet.save(os.path.join(OUT, "eye_zoom.png"))
print(sheet.size, tags)
