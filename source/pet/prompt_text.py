# -*- coding: utf-8 -*-
"""提示词取值与启动问候：按配置覆盖取备选句、避免重复、整点口语化。

从 main.py 拆出；DEFAULT_PROMPTS、CFG、pick_unsaid 与保存回调由 build(globals()) 注入。
"""
from __future__ import annotations

import random
import time


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def prompt_lines(key):
    """取某条提示词的所有备选句（用户改过优先），过滤空白。

    CFG["prompts"] 可能被导入的旧配置写成列表或 None，这里不能直接 .get。
    """
    prompts = CFG.get("prompts")
    if not isinstance(prompts, dict):
        prompts = {}
    lines = prompts.get(key) or DEFAULT_PROMPTS.get(key) or [""]
    if isinstance(lines, str):
        lines = [lines]          # 手改成一个字符串时也要能用
    out = [s.strip() for s in lines
           if isinstance(s, str) and s.strip()]
    return out or [""]


def startup_line():
    """启动问候：按时段挑、同一句 24 小时内不重复。"""
    hour = time.localtime().tm_hour
    if 6 <= hour < 11:
        seg = ["早安，今天也陪你慢慢来", "早上好呀，先喝杯水"]
    elif 11 <= hour < 14:
        seg = ["中午啦，记得吃饭", "午间到，先歇一会儿"]
    elif 14 <= hour < 19:
        seg = ["下午好，别硬撑", "下午容易困，起来动一动"]
    elif 19 <= hour < 23:
        seg = ["晚上好，今天辛苦了", "忙完这阵就收工吧"]
    else:
        seg = ["这么晚还没睡，我陪你", "夜深了，早点休息呀"]
    pool = seg + [s for s in prompt_lines("startup") if s not in seg]
    hist = CFG.get("startup_history")
    if not isinstance(hist, dict):
        hist = {}
    today = time.strftime("%Y-%m-%d")
    last = str(CFG.get("startup_last") or "")
    fresh = [s for s in pool if hist.get(s) != today]
    # 同一句今天都说过时，按“最久没出现”的顺序轮换，别又拿池子第一条。
    if fresh:
        cands = [s for s in fresh if s != last] or fresh
        line = pick_unsaid(cands, ratio=0.9) or random.choice(cands)
    else:
        used = [s for s in pool if s in hist]
        line = used[0] if used else pool[0]
        if line == last and len(pool) > 1:
            line = pool[(pool.index(line) + 1) % len(pool)]
    # 重新插入到字典末尾，让 dict 的插入顺序变成“最近使用顺序”。
    hist.pop(line, None)
    hist[line] = today
    CFG["startup_history"] = hist
    CFG["startup_last"] = line
    for k in list(hist)[:-40]:
        hist.pop(k, None)
    try:
        save_cfg(CFG, immediate=True)
    except Exception:
        save_cfg(CFG)
    return line


def prompt_one(key, **kw):
    """随机挑一句（尽量别和最近说过的重复）；支持 {hour} 这类占位符。"""
    lines = prompt_lines(key)
    text = pick_unsaid(lines) if len(lines) > 1 else random.choice(lines)
    try:
        return text.format(**kw)
    except Exception:
        return text


def cn_hour(hour):
    """整点报时用 12 小时口语：14 点 → 「下午2点」，不念 14 点。"""
    h = int(hour) % 24
    if h == 0:
        return "午夜12点"
    if h < 6:
        return "凌晨%d点" % h
    if h < 12:
        return "上午%d点" % h
    if h == 12:
        return "中午12点"
    if h < 18:
        return "下午%d点" % (h - 12)
    return "晚上%d点" % (h - 12)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return prompt_lines, startup_line, prompt_one, cn_hour
