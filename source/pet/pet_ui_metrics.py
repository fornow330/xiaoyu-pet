# -*- coding: utf-8 -*-
"""分辨率适配与对话框尺寸 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""

_EXPORTS = ('FIT_RATIO', 'FIT_FLOOR_RATIO', 'FIT_CAP', '_valid_clipboard_sequence', 'dialog_size')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ------------------------------------------------------- 分辨率适配
FIT_RATIO = 0.28        # 人物高度 ≈ 屏幕可用高度的 28%（1080p≈300px，与旧默认一致）
FIT_FLOOR_RATIO = 0.16  # 小屏（720p/768p）不让它缩得太小
FIT_CAP = 480           # 立绘原始高度，再放大就糊


def _valid_clipboard_sequence(value):
    """0/None 都视为“序号不可用”，退回文本比对；只有正序号才能跳过读取。"""
    try:
        seq = int(value)
    except Exception:
        return None
    return seq if seq > 0 else None


def dialog_size(w, h, pet=None):
    """弹窗按所在屏幕留 20px 边，小屏/高分屏下不会被截到屏幕外。"""
    try:
        g = geo_at(pet.frameGeometry().center()) if pet is not None else geo_at()
    except Exception:
        g = geo_at()
    return (min(int(w), max(300, g.width() - 40)),
            min(int(h), max(240, g.height() - 40)))
