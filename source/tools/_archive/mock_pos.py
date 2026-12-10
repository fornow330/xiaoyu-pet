# -*- coding: utf-8 -*-
"""把存档坐标设到屏幕左侧外（模拟上次扒在左边关掉），用于真机验证"启动即扒边"。"""
import json
import os
import sys

CFG = os.path.join(os.environ["APPDATA"], "XiaoyuPet", "config.json")
mode = sys.argv[1]

with open(CFG, "r", encoding="utf-8") as f:
    cfg = json.load(f)

if mode == "left":
    cfg["x"], cfg["y"] = -120, 320
elif mode == "bottom":
    cfg["x"], cfg["y"] = 700, 1300
elif mode == "reset":
    cfg["x"], cfg["y"] = None, None

with open(CFG, "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
print(mode, cfg["x"], cfg["y"])
