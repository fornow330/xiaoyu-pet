# -*- coding: utf-8 -*-
"""私教计划的状态与纯逻辑。

这一层不依赖 PyQt，也不读全局配置：
- TutorStore 只管磁盘上的当前计划、回退副本、上一版和原子写入；
- 其余函数只做日期、完成进度和模型 JSON 的纯计算，方便单元测试。

清除语义：
- 清 active：plan.json / plan.json.bak1 / plan.json.tmp 全删；
- 默认保留 plan_prev.json，供“恢复上一版”；
- hard=True 时连 plan_prev.json 一起删，做到“清得一份不剩”。
"""
from __future__ import annotations

import datetime
import json
import os
import re
import softlog
import shutil
from typing import Optional


def _json_is_dict(path: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return isinstance(json.load(f), dict)
    except Exception:
        return False


class TutorStore:
    def __init__(self, base_dir: str):
        self.dir = base_dir
        self.plan_path = os.path.join(base_dir, "plan.json")
        self.prev_path = os.path.join(base_dir, "plan_prev.json")
        self.bak_path = self.plan_path + ".bak1"
        self.tmp_path = self.plan_path + ".tmp"

    def has_prev(self) -> bool:
        return _json_is_dict(self.prev_path)

    def archive_current(self) -> bool:
        """换计划/清计划前留一份上一版，误点或新计划不合适时能一键恢复。"""
        try:
            if os.path.exists(self.plan_path) and _json_is_dict(self.plan_path):
                os.makedirs(self.dir, exist_ok=True)
                shutil.copy2(self.plan_path, self.prev_path)
                return True
        except Exception:
            softlog.log_exception('tutor_core.TutorStore.archive_current@51', gap=60)
            pass
        return False

    def restore_prev(self) -> dict:
        try:
            if not _json_is_dict(self.prev_path):
                return {}
            os.makedirs(self.dir, exist_ok=True)
            shutil.copy2(self.prev_path, self.plan_path)
            st = self.load()
            return st if isinstance(st, dict) and st.get("items") else {}
        except Exception:
            return {}

    def load(self) -> dict:
        """主计划坏了才读 .bak1；主计划已被清除时直接返回空。"""
        if not os.path.exists(self.plan_path):
            return {}
        for path in (self.plan_path, self.bak_path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    st = json.load(f)
                if isinstance(st, dict):
                    return st
            except Exception:
                continue
        return {}

    def save(self, st: dict) -> bool:
        """原子写入：先写临时文件再替换，失败时保留原有计划。"""
        try:
            os.makedirs(self.dir, exist_ok=True)
            with open(self.tmp_path, "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.plan_path) and _json_is_dict(self.plan_path):
                try:
                    shutil.copy2(self.plan_path, self.bak_path)
                except Exception:
                    softlog.log_exception('tutor_core.TutorStore.save@91', gap=60)
                    pass
            os.replace(self.tmp_path, self.plan_path)
            return True
        except Exception:
            try:
                if os.path.exists(self.tmp_path):
                    os.remove(self.tmp_path)
            except Exception:
                softlog.log_exception('tutor_core.TutorStore.save@99', gap=60)
                pass
            return False

    def clear(self, hard: bool = False) -> bool:
        """删除当前计划与运行时回退副本；hard=True 时连上一版也删。"""
        paths = [self.plan_path, self.bak_path, self.tmp_path]
        if hard:
            paths.append(self.prev_path)
        ok = True
        for path in paths:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                ok = False
        return ok and not os.path.exists(self.plan_path)


def plan_ok(plan: dict) -> bool:
    """只有天数齐全、每天都有任务，才算一份可替换旧计划的新计划。"""
    try:
        days = int(plan.get("days") or 0)
        items = plan.get("items") or []
        if days <= 0 or len(items) < days:
            return False
        for it in items[:days]:
            if not (it.get("tasks") or []):
                return False
        return True
    except Exception:
        return False


def day_index(st: dict, today: Optional[datetime.date] = None) -> int:
    """今天是计划的第几天（从 1 开始）；计划开始前一天返回 0。"""
    start = str(st.get("start") or "")[:10]
    if not start:
        return 0
    try:
        d0 = datetime.datetime.strptime(start, "%Y-%m-%d").date()
        return ((today or datetime.date.today()) - d0).days + 1
    except Exception:
        return 0


def today(st: dict, now: Optional[datetime.date] = None):
    idx = day_index(st, now)
    items = st.get("items") or []
    if idx <= 0:
        return idx, [], ""
    for it in items:
        try:
            if int(it.get("day", 0)) == idx:
                return idx, list(it.get("tasks") or []), str(it.get("title") or "")
        except Exception:
            continue
    return idx, [], ""


def date_for_day(st: dict, day: int) -> str:
    """计划第 day 天对应的日历日期（YYYY-MM-DD）；算不出来返回空串。"""
    start = str(st.get("start") or "")[:10]
    try:
        d0 = datetime.datetime.strptime(start, "%Y-%m-%d").date()
        return (d0 + datetime.timedelta(days=max(1, int(day)) - 1)).strftime("%Y-%m-%d")
    except Exception:
        return ""


def done_for(st: dict, date_str: str) -> set:
    return set(int(i) for i in ((st.get("done") or {}).get(date_str) or [])
               if str(i).isdigit())


def pending_rows(st: dict, lookback: int = 2, include_done: bool = False,
                 today_date: Optional[datetime.date] = None) -> list:
    """今天 + 最近几天没做完的任务，供界面和提醒共用。"""
    now = today_date or datetime.date.today()
    idx = day_index(st, now)
    items = st.get("items") or []
    if idx <= 0 or not items:
        return []
    total = len(items)
    end = min(total, idx)
    try:
        lookback = max(1, int(lookback))
    except Exception:
        lookback = 2
    start = max(1, end - max(0, int(lookback)))
    today_str = now.strftime("%Y-%m-%d")
    rows = []
    for day in range(start, end + 1):
        it = next((x for x in items if int(x.get("day", 0) or 0) == day), None)
        if not it:
            continue
        dstr = date_for_day(st, day)
        done = done_for(st, dstr)
        skipped = set(int(i) for i in ((st.get("skipped") or {}).get(dstr) or [])
                      if str(i).isdigit())
        for i, text in enumerate(it.get("tasks") or []):
            if i in skipped:
                continue
            if i in done and not include_done:
                continue
            rows.append({"date": dstr, "day": day, "idx": i, "text": str(text),
                         "today": dstr == today_str, "done": i in done})
    return rows


def clean_task(text: str) -> str:
    """把模型爱写的“学习：学习…”和“自测：提问…”收敛成人话。"""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = re.sub(r"^(学习|复习|练习|产出|自测)：\1", r"\1：", t)
    t = t.replace("自测：提问", "自测：")
    return t[:200]


def parse_plan(text: str, days: int, subject: str, goal: str, minutes: int,
               level: str = "入门", today_date: Optional[datetime.date] = None) -> dict:
    """从模型输出里抠出 JSON 计划；输出被截断也尽量捞回前几天。"""
    raw = str(text or "").replace("```json", "").replace("```", "").strip()
    first = raw.find("[")
    chunk = raw[first:] if first >= 0 else raw

    def _items_from(seg):
        out = []
        try:
            data = json.loads(seg)
        except Exception:
            return out
        if not isinstance(data, list):
            return out
        for i, it in enumerate(data, 1):
            if not isinstance(it, dict):
                continue
            tasks = it.get("tasks") or []
            if isinstance(tasks, str):
                tasks = [t for t in tasks.split("\n") if t.strip()]
            try:
                day = max(1, int(it.get("day") or i))
            except Exception:
                # 模型偶尔写成 "第 1 天"/"Day 1"，不能让一个坏字段把整份计划解析炸掉。
                day = i
            out.append({"day": day,
                        "title": str(it.get("title") or "第 %d 天" % i)[:40],
                        "tasks": [clean_task(t) for t in tasks if str(t).strip()]})
        return out

    items = _items_from(chunk[:(chunk.rfind("]") + 1) or len(chunk)])
    if not items:
        cuts = [i for i, ch in enumerate(chunk) if ch == "}"]
        for pos in reversed(cuts[-40:]):
            items = _items_from(chunk[:pos + 1] + "]")
            if items:
                break
    if not items:
        for m in re.finditer(r"\{[^{}]*\}", chunk):
            items.extend(_items_from("[" + m.group(0) + "]"))
    items = [it for it in items if it["tasks"]]
    items.sort(key=lambda it: it["day"])
    for i, it in enumerate(items[:int(days)], 1):
        it["day"] = i
    items = items[:int(days)]
    return {"subject": subject, "goal": goal, "days": int(days),
            "minutes": int(minutes), "level": level,
            "start": (today_date or datetime.date.today()).strftime("%Y-%m-%d"),
            "items": items, "done": {}, "last_nag": 0,
            "last_nag_day": "", "nag_count": 0, "mute_day": ""}


def pending_count(st: dict, lookback: int = 2) -> int:
    return len(pending_rows(st, lookback))


def completion(st: dict) -> tuple:
    """返回（总任务数，已完成数，完成率整数）。"""
    items = st.get("items") or []
    total = sum(len(it.get("tasks") or []) for it in items)
    done = sum(len(v or []) for v in (st.get("done") or {}).values())
    pct = min(100, int(round(done * 100.0 / total))) if total else 0
    return total, done, pct
