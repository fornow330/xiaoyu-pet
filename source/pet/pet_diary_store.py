# -*- coding: utf-8 -*-
"""日记读写与 AI 日记 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import datetime
import json
import os
import re
import threading

from PyQt5.QtCore import QThread, pyqtSignal

import softlog

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")

_EXPORTS = ('DATA_DIR', 'DIARY_DIR', 'STICKER_DIR', 'COST_PATH', '_DIARY_LOCK', '_COST_LOCK', '_ensure_dir', 'open_path', 'diary_path', 'DIARY_AI_DIR', 'diary_ai_path', 'diary_ai_save', 'diary_ai_load', 'clean_diary_text', 'diary_text_ok', 'diary_log_fallback', 'diary_ai_compose', 'DiaryComposeWorker')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ------------------------------------------------- 记忆日记（最近 7 天）
# 与“专属记忆库”分开：记忆库是用户画像，日记是按天流水，专门给
# “新会话读最近 7 天”用；也方便自己回头看清哪天聊了什么。
DIARY_DIR = os.path.join(DATA_DIR, "diary")
STICKER_DIR = os.path.join(DATA_DIR, "stickers")
COST_PATH = os.path.join(DATA_DIR, "cost.json")
_DIARY_LOCK = threading.Lock()
_COST_LOCK = threading.Lock()


def _ensure_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        softlog.log_exception('main._ensure_dir@1805', gap=60)
        pass
    return path


def open_path(path):
    """用系统默认方式打开文件夹/文件；失败再退回浏览器 file://。"""
    try:
        os.startfile(path)
        return True
    except Exception:
        try:
            webbrowser.open("file:///" + str(path).replace("\\", "/"))
            return True
        except Exception:
            return False


def diary_path(day=None):
    day = day or time.strftime("%Y-%m-%d")
    return os.path.join(_ensure_dir(DIARY_DIR), "%s.jsonl" % day)


DIARY_AI_DIR = os.path.join(DATA_DIR, "diary_ai")



def diary_ai_path(day):
    return os.path.join(DIARY_AI_DIR, "%s.txt" % str(day)[:10])


def diary_ai_save(day, text):
    try:
        os.makedirs(DIARY_AI_DIR, exist_ok=True)
        with open(diary_ai_path(day), "w", encoding="utf-8") as f:
            f.write(str(text))
    except Exception:
        softlog.log_exception('main.diary_ai_save@2043', gap=60)
        pass


def diary_ai_load(day):
    try:
        with open(diary_ai_path(day), "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def clean_diary_text(text):
    """去掉模型爱加的标题、星号和引号，只留正文。"""
    text = str(text or "").replace("**", "").strip().strip("“”\"'")
    lines = [ln.strip() for ln in text.splitlines()]
    # 模型常把 prompt 里的「日期：2026-12-09」原样抄回来，那行不是日记正文。
    lines = [ln for ln in lines
             if ln and not ln.startswith(("#", "日记", "原文"))
             and not re.match(r"^日期\s*[:：]?\s*\d{4}[-/年]", ln)]
    # 整行抬头：「2026年12月9日，今天的记录。」——直接丢掉这一行；要在剪日期前缀之前判断。
    if lines and re.match(r"^\d{4}年\d{1,2}月\d{1,2}日?[，,：:\s]*.*(记录|日记)\s*[。.!！]?$",
                          lines[0]) and len(lines[0]) <= 30:
        lines = lines[1:]
    out = "\n".join(lines).strip()
    # 日期跟正文挤在同一行时，把行首那段日期（连同「的」/冒号/逗号）剪掉。
    out = re.sub(r"^\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?\s*(?:的|[:：，,])?\s*", "", out)
    return out


def diary_text_ok(text):
    """日记质量闸门：太短、被截断、带 AI 自称的，都不能拿去当成品。"""
    t = clean_diary_text(text)
    if len(t) < 40:
        return False
    if not re.search(r"[。！？…!?~～]$", t):
        return False
    if re.search(r"(作为 ?AI|语言模型|我是一个模型)", t, re.I):
        return False
    return True


def diary_log_fallback(day):
    """模型没返回时，用当天真实片段拼一段兜底，不编造没发生的事。"""
    snippets = []
    for line in diary_log_lines(day, 300):
        m = re.search(r"“([^”]{6,60})”", line)
        if not m:
            continue
        s = m.group(1).strip().strip("。！？…；，,.")
        if (not s or s in snippets or "失败" in s or "错误" in s
                or "模型" in s or "窗口=" in s):
            continue
        snippets.append(s)
    if not snippets:
        for rec in diary_read_day(day)[-8:]:
            s = str(rec.get("text", "") or "").strip()[:50]
            if s and s not in snippets:
                snippets.append(s)
    if not snippets:
        return ""
    picked = snippets[-5:]
    return ("今天零零碎碎记了几笔：%s。忙着的时候没多说，不过我一直在旁边。"
            % "；".join(picked))[:200]


def diary_ai_compose(day):
    """让大模型按经典 AI 日记模板，把这一天的日志写成一小段第一人称日记。"""
    material = diary_day_material(day)
    if len(material.strip()) < 20:
        # 素材太薄时别再空等模型；先让“当天真实片段”兜底，避免整天空白。
        fallback = diary_log_fallback(day)
        if diary_text_ok(fallback):
            diary_ai_save(day, fallback)
            log_action("记忆日记", "兜底 · 素材不足",
                       "%s · 已用当天片段拼成日记" % day, "ok")
            return fallback, ""
        return "", "素材不足"
    system = ("你在替桌面宠物小羽写一天结束后的日记，第一人称、观察者视角、"
              "像人类女孩随手记下的一天：今天发生了什么、和主人一起做了什么、"
              "自己注意到的小细节、一点情绪或想法。不要罗列日志、不要提日志/系统/模型/API，"
              "不要用“作为AI”这类说法，80-150字，温柔、具体、不煽情。")
    user = "日期：" + str(day) + "\n这一天的记录（供参考，不必逐条写）：\n" + material[-2500:]
    reason = "模型没返回"
    for _attempt in range(2):
        try:
            raw = llm_once(system, user, max_tokens=260)
        except Exception as e:
            reason = type(e).__name__
            continue
        text = clean_diary_text(raw)
        if diary_text_ok(text):
            diary_ai_save(day, text)
            return text, ""
        reason = "模型返回过短或截断"
    # 两次都失败时，用当天真实片段兜底；没有片段就如实报错，不硬编。
    fallback = diary_log_fallback(day)
    if diary_text_ok(fallback):
        diary_ai_save(day, fallback)
        log_action("记忆日记", "兜底 · 模型未返回",
                   "%s · %s · 已用当天片段拼成日记" % (day, reason), "ok")
        return fallback, ""
    return "", reason




class DiaryComposeWorker(QThread):
    done = pyqtSignal(str, str)
    def __init__(self, day):
        super().__init__()
        self.day = day
        self._stop = False

    def request_stop(self):
        self._stop = True

    def run(self):
        try:
            text, reason = diary_ai_compose(self.day)
            if not self._stop:
                self.done.emit(text, reason)
        except Exception as e:
            softlog.log_exception('main.DiaryComposeWorker.run', e, detail=self.day)
            if not self._stop:
                self.done.emit("", type(e).__name__)
