# -*- coding: utf-8 -*-
"""配置数值的最后一层兜底。

config.json 可能被手改、被导入的旧配置覆盖、被设置页写成 "25 分钟" 这样的字符串。
任何 int(CFG[...]) 拿到脏值都会抛 ValueError，轻则某个功能不启动，重则窗口打不开。
这里把"能解析就用、解析不了就用默认、再夹到合理区间"做成两个函数。
"""


def num(value, default=0, lo=None, hi=None, integer=True):
    """把任意配置值转成数字；None / "" / "25分钟" / NaN / inf 都回落到默认值。"""
    v = None
    try:
        if value is not None and str(value).strip() != "":
            v = float(value)
            if v != v or v in (float("inf"), float("-inf")):     # NaN / inf
                v = None
    except Exception:
        v = None
    if v is None:
        try:
            v = float(default)
        except Exception:
            v = 0.0
        if v != v or v in (float("inf"), float("-inf")):
            v = 0.0
    if lo is not None and v < lo:
        v = lo
    if hi is not None and v > hi:
        v = hi
    return int(v) if integer else float(v)


def flag(value, default=True):
    """把 "开/关"、"1/0"、"true/false" 这类值转成 bool，认不出来用默认。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "on", "开", "是"):
        return True
    if s in ("0", "false", "no", "off", "关", "否"):
        return False
    return default
