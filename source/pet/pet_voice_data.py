# -*- coding: utf-8 -*-
"""语音播报可选音色：中文默认与台湾腔女声列表。"""

EDGE_VOICES = [
    ("zh-CN-XiaoyiNeural", "晓依 · 甜美女声（默认）"),
    ("zh-CN-XiaoxiaoNeural", "晓晓 · 温柔活泼"),
    ("zh-CN-XiaoshuangNeural", "晓双 · 小女孩童声"),
    ("zh-CN-liaoning-XiaobeiNeural", "晓北 · 东北甜妹"),
    ("zh-CN-XiaomoNeural", "晓墨 · 软糯"),
    ("zh-CN-XiaoxuanNeural", "晓萱 · 清亮"),
    ("zh-TW-HsiaoChenNeural", "晓臻 · 台湾温柔女声"),
    ("zh-TW-HsiaoYuNeural", "晓雨 · 台湾清甜女声"),
]


def build(ns):
    ns["EDGE_VOICES"] = EDGE_VOICES
