# -*- coding: utf-8 -*-
"""当前消息去重 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""

_EXPORTS = ('trim_current_from_history',)


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ----------------------------------------------------------------- API 对话
def trim_current_from_history(history, text):
    """调用方已把当前用户句 append 进 history 时，去掉末尾重复，避免请求里发两遍。"""
    hist = list(history or [])
    cur = str(text or "").strip()
    if (hist and str(hist[-1].get("role", "")) == "user"
            and str(hist[-1].get("content", "")).strip() == cur):
        hist = hist[:-1]
    return hist
