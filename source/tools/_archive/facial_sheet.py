# -*- coding: utf-8 -*-
"""把各变体帧对齐后的眼部区域放大拼版，检查变体本身的眼睛渲染质量。"""
import os

import numpy as np
from PIL import Image
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames")

tags = ["idle", "eye_left", "eye_right", "eye_up", "eye_down", "blink_half", "blink_closed"]
tiles = []
for t in tags:
    im = Image.open(os.path.join(ASSETS, t + ".png")).convert("RGBA")
    # 取脸部整体（含双眼），4 倍
    crop = im.crop((70, 40, 130, 78))
    crop = crop.resize((crop.width * 8, crop.height * 8), Image.LANCZOS)
    white = Image.new("RGBA", crop.size, (255, 255, 255, 255))
    white.alpha_composite(crop)
    tiles.append(white)

tw, th = tiles[0].size
sheet = Image.new("RGBA", (tw * 4, th * 2), (255, 255, 255, 255))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % 4) * tw, (i // 4) * th))
sheet.save(os.path.join(OUT, "facial_sheet.png"))
print("sheet", sheet.size, "order:", tags)
