# -*- coding: utf-8 -*-
"""把抓图里的头部区域放大，方便肉眼确认有没有缺一块。"""
import os
import sys
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_ref_frames")
src = sys.argv[1]
box = tuple(int(v) for v in sys.argv[2:6])
im = Image.open(os.path.join(OUT, src)).convert("RGB")
c = im.crop(box)
c = c.resize((c.width * 3, c.height * 3), Image.LANCZOS)
name = "zoom_" + os.path.splitext(src)[0] + ".png"
c.save(os.path.join(OUT, name))
print(name, c.size)
