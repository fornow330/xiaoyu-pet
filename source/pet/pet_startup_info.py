# -*- coding: utf-8 -*-
"""窗口标题、版本、启动计时、崩溃新旧判断与亲密度档位 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
import os
import time

import startup_profile

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")

_EXPORTS = ('DATA_DIR', 'WINDOW_TITLE', 'VERSION', 'STARTUP', 'RUN_STARTED_AT', 'crash_log_is_historical', 'AFFINITY_LEVELS')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


WINDOW_TITLE = "小羽桌宠"
VERSION = "0.0.17"
STARTUP = startup_profile.StartupProfiler(
    os.path.join(DATA_DIR, "startup.log"), VERSION)
RUN_STARTED_AT = time.time()


def crash_log_is_historical(path, run_started_at):
    """crash.log 最后一条是否早于本次启动：老崩溃不该在诊断页吓人。"""
    try:
        return os.path.getmtime(path) < float(run_started_at)
    except Exception:
        return False


# 亲密度：门槛按“摸头 +1 / 喂食 +3”的节奏排，既有早期反馈，也不至于一天满级
AFFINITY_LEVELS = (
    (0, "刚认识"),
    (10, "眼熟"),
    (30, "会打招呼"),
    (60, "有点熟"),
    (120, "愿意聊天"),
    (200, "好朋友"),
    (350, "很黏你"),
    (500, "最黏你"),
)
