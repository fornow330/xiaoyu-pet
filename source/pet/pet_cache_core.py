# -*- coding: utf-8 -*-
"""通用 LRU 缓存工具 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import softlog

_EXPORTS = ('_lru_get', '_lru_put', '_lru_put_pix_budget')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


def _lru_get(d, key, default=None):
    """命中后把键移到末尾，保持“越近用的越不容易被淘汰”。"""
    try:
        v = d.pop(key)
    except KeyError:
        return default
    d[key] = v
    return v


def _lru_put(d, key, val, maxn):
    if key in d:
        d.pop(key, None)
    d[key] = val
    while len(d) > max(1, int(maxn)):
        try:
            d.pop(next(iter(d)), None)
        except Exception:
            break
    return val


def _lru_put_pix_budget(d, key, val, maxn, budget):
    """像 _lru_put 一样按条数保底，同时按 QPixmap 像素字节数淘汰，防 4K 合成层堆爆。"""
    _lru_put(d, key, val, maxn)
    try:
        def _bytes():
            total = 0
            for pm in d.values():
                total += max(0, int(pm.width())) * max(0, int(pm.height())) * 4
            return total
        while len(d) > 1 and _bytes() > int(budget):
            d.pop(next(iter(d)), None)
    except Exception:
        softlog.log_exception('main._lru_put_pix_budget@79', gap=60)
        pass
