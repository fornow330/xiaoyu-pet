# -*- coding: utf-8 -*-
"""API 费用统计：按天/月累计 tokens，按配置单价折算金额并做预算提醒。

从 main.py 拆出；账单路径、配置和统计锁由 build(globals()) 注入。
"""
from __future__ import annotations
from cfg_safe import num as _num

import json
import os
import time

import softlog


def _safe_tokens(value):
    """token 数来自接口响应/账单文件，也可能是手改坏的字符串；一律按 0 处理。"""
    try:
        if isinstance(value, bool):
            return 0
        n = int(float(str(value).strip()) if isinstance(value, str) else float(value))
    except Exception:
        return 0
    if n < 0:
        return 0
    return min(n, 10 ** 12)


def _write_json_atomic(path, data):
    """账单先写 .tmp 再 replace：写一半掉电不会让下一轮统计读到坏 JSON。"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
# ------------------------------------------------- 费用控制（API 用量）
def _cost_blank():
    return {"req": 0, "in": 0, "out": 0}


def _cost_read():
    try:
        with open(COST_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    return data


def cost_rates():
    """单价：元 / 百万 tokens；没填就是 0，只统计不估钱。"""
    try:
        return (_num(CFG.get("cost_price_in", 0), 0.0, lo=0.0, integer=False),
                _num(CFG.get("cost_price_out", 0), 0.0, lo=0.0, integer=False))
    except Exception:
        return (0.0, 0.0)


def cost_est(tokens_in=0, tokens_out=0):
    pin, pout = cost_rates()
    return (_safe_tokens(tokens_in) / 1000000.0 * pin
            + _safe_tokens(tokens_out) / 1000000.0 * pout)


def cost_record(tokens_in=0, tokens_out=0, model="", local=False):
    """累计一次请求的用量；跨天/跨月自动归零，金额按 CFG 里的单价换算。"""
    month = time.strftime("%Y-%m")
    day = time.strftime("%Y-%m-%d")
    with _COST_LOCK:
        data = _cost_read()
        if str(data.get("month") or "") != month:
            data["month"] = month
            data["month_total"] = _cost_blank()
        if str(data.get("day") or "") != day:
            data["day"] = day
            data["today"] = _cost_blank()
        for key in ("today", "month_total", "total"):
            if not isinstance(data.get(key), dict):
                data[key] = _cost_blank()
        for key in ("today", "month_total", "total"):
            data[key]["req"] = _safe_tokens(data[key].get("req", 0)) + 1
            data[key]["in"] = _safe_tokens(data[key].get("in", 0)) + _safe_tokens(tokens_in)
            data[key]["out"] = _safe_tokens(data[key].get("out", 0)) + _safe_tokens(tokens_out)
        data["model"] = str(model or "")[:40]
        data["local"] = bool(local)
        try:
            _write_json_atomic(COST_PATH, data)
        except Exception:
            softlog.log_exception('main.cost_record@2385', gap=60)
    return data


def cost_stats():
    month = time.strftime("%Y-%m")
    day = time.strftime("%Y-%m-%d")
    data = _cost_read()
    if str(data.get("month") or "") != month:
        data["month"] = month
        data["month_total"] = _cost_blank()
    if str(data.get("day") or "") != day:
        data["day"] = day
        data["today"] = _cost_blank()
    for key in ("today", "month_total", "total"):
        if not isinstance(data.get(key), dict):
            data[key] = _cost_blank()
    return data


def _tok_text(n):
    n = _safe_tokens(n)
    if n >= 1000000:
        return "%.1fM" % (n / 1000000.0)
    if n >= 1000:
        return "%.1fk" % (n / 1000.0)
    return str(n)


def cost_text():
    """一句话账单：今日/本月请求次数与 tokens，填了单价才显示金额。"""
    s = cost_stats()
    t = s.get("today") or _cost_blank()
    m = s.get("month_total") or _cost_blank()
    txt = "今日 %d 次 · 输入 %s / 输出 %s" % (
        int(t.get("req", 0) or 0), _tok_text(t.get("in")), _tok_text(t.get("out")))
    txt += "\n本月 %d 次 · 输入 %s / 输出 %s" % (
        int(m.get("req", 0) or 0), _tok_text(m.get("in")), _tok_text(m.get("out")))
    pin, pout = cost_rates()
    if pin or pout:
        txt += "\n本月估算 ¥%.2f（输入 ¥%.2f/百万 · 输出 ¥%.2f/百万）" % (
            cost_est(m.get("in"), m.get("out")), pin, pout)
    else:
        txt += "\n没填单价，只统计用量；填了单价后自动折算金额"
    return txt


def cost_budget_alert():
    """本月估算超预算时给一次提醒；每天最多提醒一次。"""
    try:
        budget = _num(CFG.get("cost_budget", 0), 0.0, lo=0.0, integer=False)
    except Exception:
        budget = 0.0
    if budget <= 0:
        return ""
    m = cost_stats().get("month_total") or _cost_blank()
    spent = cost_est(m.get("in"), m.get("out"))
    if spent < budget:
        return ""
    day = time.strftime("%Y-%m-%d")
    with _COST_LOCK:
        data = _cost_read()
        if str(data.get("alert_day") or "") == day:
            return ""
        data["alert_day"] = day
        try:
            _write_json_atomic(COST_PATH, data)
        except Exception:
            softlog.log_exception('main.cost_budget_alert@2454', gap=60)
    return "本月 API 估算 ¥%.2f，已经超过预算 ¥%.2f" % (spent, budget)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return (_cost_blank, _cost_read, cost_rates, cost_est, cost_record,
            cost_stats, _tok_text, cost_text, cost_budget_alert)
