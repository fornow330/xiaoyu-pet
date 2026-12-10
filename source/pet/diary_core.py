# -*- coding: utf-8 -*-
"""记忆日记的读写：当天流水、最近 N 天、给模型的摘要与日志还原素材。

从 main.py 拆出；日记目录、日志路径、配置和锁由 build(globals()) 注入。
"""
from __future__ import annotations

import datetime
import json
import os
import time

import softlog


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
def diary_add(kind, text, limit=400):
    """记一条当天流水：时间 + 类型 + 一句摘要；单日超过 limit 条只留最近的。"""
    if not CFG.get("diary_on", True):
        return None
    t = str(text or "").replace("\n", " ").strip()
    if not t:
        return None
    rec = {"time": time.strftime("%H:%M:%S"), "kind": str(kind or "")[:8],
           "text": t[:200]}
    path = diary_path()
    try:
        with _DIARY_LOCK:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            try:
                # 以前每写一条都要把当天文件整份读出来再整份重写：超过 400 条后
                # 等于每条消息都重写几十 KB。改成文件长到阈值才整理一次，
                # 并且用临时文件替换，写一半崩掉不会把当天日记截断。
                if os.path.getsize(path) > 256 * 1024:
                    with open(path, "r", encoding="utf-8") as f:
                        lines = [ln for ln in f if ln.strip()]
                    if len(lines) > limit:
                        tmp = path + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as f:
                            f.writelines(lines[-limit:])
                            f.flush()
                            os.fsync(f.fileno())
                        os.replace(tmp, path)
            except Exception:
                softlog.log_exception('main.diary_add@1848', gap=60)
                pass
    except Exception:
        return None
    return rec


def diary_read_day(day):
    rows = []
    try:
        with open(diary_path(day), "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if isinstance(rec, dict):
                    rows.append(rec)
    except Exception:
        return []
    return rows


def diary_recent(days=7, limit=200):
    """最近 N 天的日记，按时间先后返回。"""
    out = []
    today = datetime.date.today()
    for i in range(max(1, int(days)) - 1, -1, -1):
        day = (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        for rec in diary_read_day(day):
            row = dict(rec)
            row["day"] = day
            out.append(row)
    return out[-int(limit):]


def diary_days(days=7):
    """按天分组：[(日期, [记录…]), …]，新的在前，给日记窗口用。"""
    out = []
    today = datetime.date.today()
    for i in range(max(1, int(days))):
        day = (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        rows = diary_read_day(day)
        if rows:
            out.append((day, rows))
    return out


def diary_prompt_text(days=7, limit=8):
    """给大模型的“最近几天”摘要：只带最后几条，避免每轮把提示词喂胖。"""
    rows = diary_recent(days, limit=limit)
    if not rows:
        return ""
    lines = []
    for rec in rows:
        day = rec.get("day", "")[5:]          # 11-16
        lines.append("%s %s %s：%s" % (day, rec.get("time", ""),
                                       rec.get("kind", ""), rec.get("text", "")[:60]))
    return "；".join(lines)


# ------------------------------------------------- 从操作日志还原一天
def diary_log_lines(day, limit=600):
    """把某天的操作日志按“触发 · 动作 → 结果”压成人类能读的行。"""
    day = str(day or "")[:10]
    if not day:
        return []
    rows = []
    for path in (ACTION_LOG_PATH + ".1", ACTION_LOG_PATH):
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for raw in f:
                    raw = raw.strip()
                    if not raw or day not in raw[:32]:
                        continue
                    try:
                        r = json.loads(raw)
                    except Exception:
                        continue
                    # 日志里可能混进数组/数字这类合法 JSON；后面要按 dict 取字段，
                    # 不筛掉会让整张日记窗口直接 AttributeError。
                    if isinstance(r, dict):
                        rows.append(r)
        except Exception:
            continue
    rows.sort(key=lambda r: r.get("time", ""))
    out = []
    for r in rows[-int(limit):]:
        t = str(r.get("time", ""))[-8:]
        trig = str(r.get("trigger", "") or "")
        act = str(r.get("action", "") or "")
        det = str(r.get("detail", "") or "")
        st = str(r.get("status", "") or "")
        line = "%s %s · %s" % (t, trig, act)
        if det:
            line += " → " + det[:120]
        if st and st != "ok":
            line += "（%s）" % st
        out.append(line)
    return out


def diary_day_material(day):
    """整理一天：日志行 + 记忆日记条目，合并成给大模型的素材。"""
    parts = []
    rows = diary_read_day(day)
    for rec in rows[-60:]:
        parts.append("%s %s：%s" % (rec.get("time", ""), rec.get("kind", ""),
                                   rec.get("text", "")[:120]))
    parts.extend(diary_log_lines(day, 300))
    return "\n".join(parts)



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return (diary_add, diary_read_day, diary_recent, diary_days,
            diary_prompt_text, diary_log_lines, diary_day_material)
