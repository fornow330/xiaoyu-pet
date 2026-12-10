# -*- coding: utf-8 -*-
"""私教后台线程：生成计划、回答提问、整理笔记。

从 main.py 拆出；模型调用与计划函数由 build(globals()) 注入。
"""
from __future__ import annotations

import datetime
import os
import re

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class TutorPlanWorker(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, subject, goal, days, minutes, level="入门"):
        super().__init__()
        self.subject, self.goal, self.days, self.minutes = subject, goal, days, minutes
        self.level = level

    def run(self):
        try:
            system = ("你是耐心的私教老师，负责给成年人做可执行、可验收的短期学习计划。"
                      "直接输出 JSON 数组，不要分析过程、不要解释、不要代码块标记。"
                      "每天一个对象："
                      '[{"day":1,"title":"…","tasks":["…","…"]}]。'
                      "每天固定 3-4 条任务，按这个顺序写："
                      "① 1 条“复习：”回顾前一天，第 1 天可省；"
                      "② 1-2 条“学习：”新知识；"
                      "③ 1 条“练习：”或“产出：”，必须能验收（写出/跑出/说出一个具体结果）；"
                      "④ 1 条“自测：”，用一句问题检验今天是否真会了。"
                      "每条不超过 30 字，结尾标建议用时，如“（5分钟）”；"
                      "总用时不超过每天可投入时间。不要写“了解/熟悉”这类无法验收的空话。"
                      "先易后难，第 1 天从最小可运行开始，最后一天做一个综合小项目。")
            user = ("科目/方向：%s\n目标：%s\n当前水平：%s\n周期：%d 天\n"
                    "每天可投入：%d 分钟\n请按水平控制难度，第 1 天要能立刻开始。") % (
                self.subject, self.goal, self.level, self.days, self.minutes)
            text = llm_once(system, user, 3500, 120)
            plan = tutor_parse_plan(text, self.days, self.subject, self.goal,
                                    self.minutes, self.level)
            if not plan.get("items"):
                self.failed.emit("模型没给出可用计划，换个说法再试一次")
                return
            self.done.emit(plan)
        except Exception as exc:
            self.failed.emit("生成计划失败：%s" % str(exc)[:80])


class TutorAskWorker(QThread):
    done = pyqtSignal(str)

    def __init__(self, question, st):
        super().__init__()
        self.question = question
        self.st = dict(st or {})

    def run(self):
        try:
            idx, tasks, title = tutor_today(self.st)
            ctx = "科目：%s\n目标：%s\n今天第 %s 天：%s\n今日任务：%s" % (
                self.st.get("subject", ""), self.st.get("goal", ""), idx, title,
                "；".join(tasks) or "（无）")
            system = ("你是桌面宠物小羽，也是主人的私教。回答要短、直接、能落地，"
                      "先给结论或步骤，必要时举一个小例子；不懂就说不懂，别编。")
            out = llm_once(system, ctx + "\n\n主人的问题：" + self.question, 700, 45)
            self.done.emit(out or "这个问题我一时没想清楚，换个说法再问我一次？")
        except Exception as exc:
            self.done.emit("问失败：%s" % str(exc)[:80])


class TutorNoteWorker(QThread):
    done = pyqtSignal(str)

    def __init__(self, material, topic):
        super().__init__()
        self.material = material
        self.topic = topic

    def run(self):
        try:
            system = ("你是学习助理，把用户给的资料整理成能复习的笔记："
                      "先一句话总览，再列 3-6 个要点（每条一行），最后给 2 个自测问题。"
                      "只保留原文有依据的内容，别扩写没说的东西。")
            out = llm_once(system, "主题：%s\n资料：\n%s" % (
                self.topic, self.material[:3000]), 900, 60) or ""
            if out:
                os.makedirs(os.path.join(TUTOR_DIR, "notes"), exist_ok=True)
                safe = re.sub(r"[\\/:*?\"<>|]", "_", (self.topic or "note")[:30])
                path = os.path.join(TUTOR_DIR, "notes",
                                    "%s-%s.md" % (datetime.date.today().strftime("%Y%m%d"), safe))
                with open(path, "w", encoding="utf-8") as f:
                    f.write(out)
            self.done.emit(out)
        except Exception as exc:
            self.done.emit("整理失败：%s" % str(exc)[:80])


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return TutorPlanWorker, TutorAskWorker, TutorNoteWorker
