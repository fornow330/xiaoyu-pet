# -*- coding: utf-8 -*-
"""把新加的几帧拼成一张检查图（深色棋盘底，方便看透明边缘和缺腿）。"""
import os

from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(BASE, "pet", "assets")
OUT = os.path.join(BASE, "_ref_frames", "new_frames.png")

NAMES = ["idle", "pose_shift", "pose_tiptoe", "walk_a", "walk_b", "cling", "wave", "sleep"]
CELL = 300
PAD = 12


def checker(w, h, s=24):
    im = Image.new("RGB", (w, h), (58, 58, 62))
    d = ImageDraw.Draw(im)
    for y in range(0, h, s):
        for x in range(0, w, s):
            if (x // s + y // s) % 2 == 0:
                d.rectangle([x, y, x + s - 1, y + s - 1], fill=(74, 74, 80))
    return im


try:
    font = ImageFont.truetype("msyh.ttc", 20)
except Exception:
    font = ImageFont.load_default()

cols = 4
rows = (len(NAMES) + cols - 1) // cols
sheet = checker(cols * (CELL + PAD) + PAD, rows * (CELL + PAD + 26) + PAD)
d = ImageDraw.Draw(sheet)
for i, n in enumerate(NAMES):
    p = os.path.join(A, n + ".png")
    im = Image.open(p).convert("RGBA")
    im.thumbnail((CELL, CELL), Image.LANCZOS)
    cx = (i % cols) * (CELL + PAD) + PAD
    cy = (i // cols) * (CELL + PAD + 26) + PAD
    im2 = checker(CELL, CELL)
    im2.paste(im, ((CELL - im.width) // 2, CELL - im.height), im)
    sheet.paste(im2, (cx, cy))
    d.text((cx + 4, cy + CELL + 3), "%s %dx%d" % (n, Image.open(p).width, Image.open(p).height), fill=(255, 255, 255), font=font)

wing = Image.open(os.path.join(A, "wing.png")).convert("RGBA")
w2 = checker(CELL, CELL)
w2.paste(wing, ((CELL - wing.width) // 2, (CELL - wing.height) // 2), wing)
sheet.paste(w2, (PAD, (rows - 1) * (CELL + PAD + 26) + PAD)) if False else None

sheet.save(OUT)
print(OUT, sheet.size)
