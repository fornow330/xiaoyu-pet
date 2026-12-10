# -*- coding: utf-8 -*-
"""崩溃留痕与异常钩子 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
import sys
import threading
import time
import traceback

import softlog

_EXPORTS = ('_write_crash', '_install_crash_hook')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ----------------------------------------------------------------- 入口
def _write_crash(exc_type, exc_value, exc_tb, extra=""):
    """崩溃留痕：pythonw 没有控制台，出问题时至少能在配置目录查到原因。"""
    try:
        path = CRASH_LOG_PATH
        _rotate_log(path, keep=2, max_bytes=2 * 1024 * 1024)
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n===== %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            if extra:
                f.write(extra + "\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
    except Exception:
        # 崩溃留痕本身失败时不能再抛，避免把原始异常吞成二次异常。
        return


def _install_crash_hook():
    old = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        _write_crash(exc_type, exc_value, exc_tb)
        try:
            old(exc_type, exc_value, exc_tb)
        except Exception:
            softlog.log_exception('main._install_crash_hook.hook@13054', gap=60)
            pass

    sys.excepthook = hook
    try:
        def thread_hook(args):
            _write_crash(args.exc_type, args.exc_value, args.exc_traceback,
                         "thread=%s" % getattr(args.thread, "name", "?"))
        threading.excepthook = thread_hook
    except Exception:
        softlog.log_exception('main._install_crash_hook@13063', gap=60)
        pass
