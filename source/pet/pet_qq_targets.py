# -*- coding: utf-8 -*-
"""QQ 可执行文件候选路径：只做本机打开与文案辅助，不做账号接管。"""
import os

QQ_CANDIDATES = (
    r"C:\Program Files\Tencent\QQNT\QQ.exe",
    r"C:\Program Files (x86)\Tencent\QQNT\QQ.exe",
    r"C:\Program Files\Tencent\QQ\Bin\QQ.exe",
    r"C:\Program Files (x86)\Tencent\QQ\Bin\QQ.exe",
    r"C:\Program Files\Tencent\QQ\QQ.exe",
    r"D:\Tencent\QQNT\QQ.exe",
    r"D:\soft\QQ\QQ.exe",
    r"D:\soft\QQNT\QQ.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tencent", "QQNT", "QQ.exe"),
)


def build(ns):
    ns["QQ_CANDIDATES"] = QQ_CANDIDATES
