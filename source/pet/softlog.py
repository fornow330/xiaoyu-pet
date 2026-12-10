# -*- coding: utf-8 -*-
"""给纯逻辑模块用的异常兜底记录。

main.py 里的 log_exception 依赖 log_action 和一堆全局配置，sprites/presence/update
这些被 main 导入的模块不能反过来导入 main。这里只做最小实现：把异常按 JSON 行
追加到 %APPDATA%\\XiaoyuPet\\debug.log，同一处 30 秒最多一条，任何失败都静默。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time

_LOCK = threading.Lock()
_LAST = {}


def _debug_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "XiaoyuPet", "debug.log")


def log_exception(where, exc=None, gap=30.0, detail=""):
    """记录一次被吞掉的异常；同一 where 在 gap 秒内只写一条，避免刷屏。"""
    try:
        now = time.time()
        key = str(where)
        with _LOCK:
            if now - _LAST.get(key, 0) < float(gap):
                return
            _LAST[key] = now
        if exc is None:
            exc = sys.exc_info()[1]
        msg = ("%s: %s" % (type(exc).__name__, str(exc)[:200])) if exc else "unknown"
        rec = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "trigger": "兜底",
            "action": "静默异常 · " + key,
            "detail": (msg + (" · " + str(detail)[:200] if detail else ""))[:600],
            "status": "soft",
            "flow": "",
        }
        path = _debug_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            if os.path.exists(path) and os.path.getsize(path) > 1024 * 1024:
                os.replace(path, path + ".1")
        except Exception:
            path = path      # 轮转失败也照常写；日志模块自己绝不能抛
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        return


def guard(where, fn, *args, **kwargs):
    """执行 fn，异常记一条后返回 None；适合替换只有 except: pass 的回调。"""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        log_exception(where, exc)
        return None
