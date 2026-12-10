# -*- coding: utf-8 -*-
"""录音电平与语音门限：纯标准库，避免主进程为了几行统计导入 numpy。"""
from __future__ import annotations

from array import array


def pcm_level(data):
    """16bit 单声道 PCM 的平均绝对电平。"""
    try:
        samples = array("h")
        samples.frombytes(data)
    except Exception:
        return 0.0
    if not samples:
        return 0.0
    return sum(abs(s) for s in samples) / float(len(samples))


def vad_threshold(levels):
    """用前几帧环境噪声的中位数定门限，限制在 110~260 之间。"""
    clean = []
    for v in levels or ():
        try:
            f = float(v)
        except Exception:
            continue
        if f == f and f not in (float("inf"), float("-inf")):
            clean.append(f)
    if not clean:
        return 110.0
    ordered = sorted(clean)
    n = len(ordered)
    mid = n // 2
    base = float(ordered[mid]) if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0
    return max(110.0, min(260.0, base * 3.0))
