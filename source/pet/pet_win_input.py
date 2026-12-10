# -*- coding: utf-8 -*-
"""键盘按下键号读取 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""

_EXPORTS = ('_keyboard_down_keys',)


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


def _keyboard_down_keys():
    """当前按下的键（只返回虚拟键号，不看键值内容）。

    用整块键盘状态做前后差分，只统计“新按下一个键”的次数，
    不会记录用户打了什么字，也不写日志。
    """
    try:
        import ctypes
        buf = (ctypes.c_ubyte * 256)()
        if not ctypes.windll.user32.GetKeyboardState(buf):
            return frozenset()
        # 1–7 是鼠标键，跳过；其余按下的键只保留编号
        return frozenset(i for i in range(8, 256) if buf[i] & 0x80)
    except Exception:
        return frozenset()
