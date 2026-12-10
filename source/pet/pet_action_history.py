# -*- coding: utf-8 -*-
"""成果记录：把工具/场景结果落到本地 action_history，最多保留 120 条。"""
import time

_EXPORTS = ('_history_list', 'add_action_history', 'clear_action_history')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


def _history_list():
    hs = CFG.get("action_history")
    if not isinstance(hs, list):
        hs = []
        CFG["action_history"] = hs
    return hs


def add_action_history(title, detail="", status="ok"):
    """把一次工具/场景结果落到本地成果库；只存短摘要，不存剪贴板正文。"""
    rec = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "title": str(title or "")[:80],
        "detail": str(detail or "")[:300],
        "status": str(status or "ok")[:16],
    }
    hs = _history_list()
    hs.append(rec)
    del hs[:-120]
    save_cfg(CFG)
    return rec


def clear_action_history():
    CFG["action_history"] = []
    save_cfg(CFG)
