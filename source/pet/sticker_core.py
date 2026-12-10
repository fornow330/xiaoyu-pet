# -*- coding: utf-8 -*-
"""表情包扫描、情绪识别与挑选。

从 main.py 拆出；STICKER_DIR 与目录工具由 build(globals()) 注入。
"""
from __future__ import annotations

import hashlib
import os
import time

STICKER_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
MOOD_WORDS = (
    ("开心", ("开心", "好耶", "嘿嘿", "哈哈", "太棒", "喜欢", "谢谢", "爱你", "厉害", "顺利")),
    ("委屈", ("难过", "委屈", "唉", "不开心", "想哭", "烦", "累", "困")),
    ("害羞", ("害羞", "脸红", "不好意思", "讨厌")),
    ("得意", ("哼哼", "看我", "厉害吧", "夸我")),
    ("惊讶", ("哇", "居然", "没想到", "真的吗")),
)


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


_FILE_CACHE = {"at": 0.0, "dir": "", "files": []}
_FILE_TTL = 60.0


def sticker_files():
    """列表情包目录；同一个目录 60 秒内复用上一次的结果。

    以前每弹一次表情包都 os.listdir + isfile 一遍，在机械盘上会有几毫秒的卡顿。
    """
    global _FILE_CACHE
    now = time.time()
    if (_FILE_CACHE["files"] and _FILE_CACHE["dir"] == STICKER_DIR
            and now - _FILE_CACHE["at"] < _FILE_TTL):
        return list(_FILE_CACHE["files"])
    _ensure_dir(STICKER_DIR)
    out = []
    try:
        for fn in sorted(os.listdir(STICKER_DIR)):
            if fn.lower().endswith(STICKER_EXTS):
                path = os.path.join(STICKER_DIR, fn)
                if os.path.isfile(path):
                    out.append(path)
    except Exception:
        return []
    _FILE_CACHE = {"at": now, "dir": STICKER_DIR, "files": out}
    return list(out)


def sticker_mood(text):
    t = str(text or "")
    for mood, words in MOOD_WORDS:
        if any(w in t for w in words):
            return mood
    return ""


def pick_sticker(text=""):
    """按情绪挑一张：文件名带“开心/委屈”这类词的优先，否则按情绪稳定挑。"""
    files = sticker_files()
    if not files:
        return ""
    mood = sticker_mood(text)
    if mood:
        for path in files:
            if mood in os.path.basename(path).lower():
                return path
    seed = (mood or "日常") + str(len(files))
    idx = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(files)
    return files[idx]


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return sticker_files, sticker_mood, pick_sticker
