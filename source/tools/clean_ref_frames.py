# -*- coding: utf-8 -*-
"""参考帧保留策略：只留最近 20 张、总量不超过 30MB。

用法：
    python tools\\clean_ref_frames.py            # 只报告
    python tools\\clean_ref_frames.py --apply    # 真正删除

规则：
- 按修改时间从新到旧，保留最近 20 张；
- 总量超过 30MB 时继续删最旧的；
- 名字以 q_peek_ 开头的资产参考图不参与删除，避免误删立绘源图；
- 只处理 _ref_frames 根目录里的图片，不碰子目录。
"""
from __future__ import annotations

import argparse
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "_ref_frames")
KEEP_COUNT = 20
MAX_BYTES = 30 * 1024 * 1024
PROTECT = re.compile(r"^q_peek_", re.I)
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def plan():
    if not os.path.isdir(REF):
        return []
    files = [
        os.path.join(REF, n) for n in os.listdir(REF)
        if n.lower().endswith(IMAGE_EXT) and os.path.isfile(os.path.join(REF, n))
    ]
    files.sort(key=_mtime, reverse=True)
    protected = set(p for p in files if PROTECT.match(os.path.basename(p)))
    keep = set(files[:KEEP_COUNT]) | protected
    total = sum(os.path.getsize(p) for p in files)
    todo = []
    # 先按数量算，超出的直接删；再按总量从最旧的开始补删，直到回到预算内。
    for p in reversed(files):
        if p in keep:
            continue
        todo.append(p)
        total -= os.path.getsize(p)
    for p in reversed(files):
        if total <= MAX_BYTES:
            break
        if p in todo or p in protected:
            continue
        todo.append(p)
        total -= os.path.getsize(p)
    return todo


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="真正删除；默认只报告")
    args = ap.parse_args(argv)
    todo = plan()
    if not todo:
        print("参考帧在预算内，无需清理。")
        return 0
    total = sum(os.path.getsize(p) for p in todo)
    print("可清理 %d 张，共 %.2f MB：" % (len(todo), total / 1048576.0))
    for p in todo:
        print("  %6.1f KB  %s" % (os.path.getsize(p) / 1024.0, os.path.basename(p)))
    if not args.apply:
        print("\n这是预演。确认后加 --apply 才会删除。")
        return 0
    for p in todo:
        try:
            os.remove(p)
            print("已删除：%s" % os.path.basename(p))
        except Exception as e:
            print("删除失败：%s (%s)" % (p, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
