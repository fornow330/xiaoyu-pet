# -*- coding: utf-8 -*-
"""模型状态与成本提示：给聊天窗、关于窗和生成前提示共用。"""
import datetime

_EXPORTS = ('_builtin_days_left', 'model_status_text', 'model_cost_text')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


def _builtin_days_left():
    """旧版内置 Key 的剩余天数（仅为兼容旧调用保留；随包 Key 已移除）。"""
    try:
        return (BUILTIN_API_UNTIL - datetime.date.today()).days
    except Exception:
        return -1


def model_status_text():
    """当前到底走云端、还是本地：给聊天窗和关于窗共用，不暴露 Key。"""
    mode = str(CFG.get("api_mode") or "local")
    if mode == "api":
        key = str(CFG.get("api_key") or "")
        if not key:
            return "未配置云端 Key · 走本地小模型"
        return "云端 %s · 自定义 Key" % (CFG.get("api_model") or "模型")
    if mode == "local_model":
        return "内置本地模型 MNN-Pocket-0.3B · 不耗云端额度"
    return "本地小模型未就绪 · 只用预置台词"


def model_cost_text(typing=False):
    """生成前的成本提示；typing=True 时更明确说“这次”。"""
    mode = str(CFG.get("api_mode") or "local")
    prefix = "本次：" if typing else ""
    if mode == "api":
        key = str(CFG.get("api_key") or "")
        if not key:
            return "%s未配置云端 Key，走本地小模型" % prefix
        return "%s云端模型，约 1–3 秒；按你填的 Key 计费" % prefix
    if mode == "local_model":
        return "%s本地 MNN-Pocket-0.3B，约 1–5 秒；不耗云端额度" % prefix
    return "%s预置台词（本地模型未就绪），不联网、不耗云端额度" % prefix
