# -*- coding: utf-8 -*-
"""Build Q-version sprites from generated green-screen frames."""
import os
import sys
import urllib.request
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(BASE, "tools")
sys.path.insert(0, TOOLS)
from make_sprites import key_out

OUT = os.path.join(BASE, "pet", "assets")
RAW = os.path.join(BASE, "_ref_frames", "raw")
os.makedirs(RAW, exist_ok=True)

SRC = {
    "q_idle": "https://aka.doubaocdn.com/s/RX1MFAP4KD",
    "q_wave": "https://aka.doubaocdn.com/s/Ed7ErEDauv",
    "q_happy": "https://aka.doubaocdn.com/s/V6ZY5U5F0h",
    "q_sleep": "https://aka.doubaocdn.com/s/Cei4fNZVVu",
    "q_blink": "https://aka.doubaocdn.com/s/ANxe5V7nmD",
    "q_walk_a": "https://aka.doubaocdn.com/s/K6I8wZS21n",
    "q_walk_b": "https://aka.doubaocdn.com/s/6vVKdVPPtf",
}
CANVAS = (408, 517)


def fetch(name, url):
    p = os.path.join(RAW, name + ".png")
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        return p
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(p, "wb") as f:
        f.write(r.read())
    return p


def fit(img):
    img = key_out(img.convert("RGB"))
    box = img.getbbox()
    if not box:
        raise RuntimeError("empty after key_out")
    img = img.crop(box)
    k = min(470.0 / img.height, 392.0 / img.width)
    w = max(1, int(round(img.width * k)))
    h = max(1, int(round(img.height * k)))
    img = img.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    x = (CANVAS[0] - w) // 2
    y = 500 - h
    canvas.alpha_composite(img, (x, y))
    return canvas


for name, url in SRC.items():
    p = fetch(name, url)
    out = os.path.join(OUT, name + ".png")
    fit(Image.open(p)).save(out, optimize=True)
    print(name, os.path.getsize(out), Image.open(out).size)
