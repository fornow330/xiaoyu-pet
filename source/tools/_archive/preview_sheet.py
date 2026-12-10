# -*- coding: utf-8 -*-
"""把小羽的所有姿态拼成一张预览图，方便一眼看全。"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(HERE, "pet", "assets")
OUT = os.path.join(HERE, "_ref_frames", "xiaoyu_states.png")

ITEMS = [
    ("idle", "站立"),
    ("wave", "招手"),
    ("pose_tiptoe", "踮脚"),
    ("pose_shift", "换脚"),
    ("happy", "开心"),
    ("blink_closed", "眨眼"),
    ("eye_left", "看左边"),
    ("sleep", "打盹"),
]

CELL_W, CELL_H = 300, 400
COLS = 4
rows = (len(ITEMS) + COLS - 1) // COLS
sheet = Image.new("RGBA", (CELL_W * COLS, CELL_H * rows), (250, 246, 242, 255))
draw = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)
except Exception:
    font = ImageFont.load_default()

for i, (name, label) in enumerate(ITEMS):
    im = Image.open(os.path.join(ASSETS, name + ".png"))
    k = min((CELL_W - 40) / im.width, (CELL_H - 60) / im.height)
    im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    cx = (i % COLS) * CELL_W + (CELL_W - im.width) // 2
    cy = (i // COLS) * CELL_H + (CELL_H - 36 - im.height)
    sheet.alpha_composite(im, (cx, cy))
    draw.text(((i % COLS) * CELL_W + 16, (i // COLS) * CELL_H + CELL_H - 30),
              label, font=font, fill=(120, 96, 84, 255))

sheet.convert("RGB").save(OUT)
print("saved", OUT, sheet.size)
