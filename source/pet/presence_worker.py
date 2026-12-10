# -*- coding: utf-8 -*-
"""屏幕陪伴话术：清理模型输出、重复时换说法、生活片段改写。

从 main.py 拆出；模型调用由 build(globals()) 注入。
"""
from __future__ import annotations

import difflib
import re

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def clean_presence_line(line, title=""):
    """清理模型话术：只留一行，拒绝空句、复述窗口名和过短碎句。"""
    line = str(line or "").strip().strip("“”\"'")
    line = line.replace("**", "").splitlines()[0].strip() if line else ""
    if not line or len(line) < 6:
        return ""
    core = re.sub(r"\s*[-–—|]\s*(WPS Office|Microsoft|Google Chrome|Edge|"
                  r"Visual Studio Code|Notepad|记事本).*$", "",
                  str(title or ""), flags=re.I).strip()
    if core and (line == core or line == str(title or "").strip()):
        return ""
    if core and core in line and len(line) <= len(core) + 5:
        return ""
    return line


class PresenceReplyWorker(QThread):
    """同一屏内容重复出现时，让大模型换个角度说一句，避免连着几句一样。"""
    done = pyqtSignal(str)

    def __init__(self, title, text, recent):
        super().__init__()
        self.title = str(title or "")[:60]
        self.text = str(text or "")[:600]
        self.recent = list(recent or [])[-12:]
        self._stop = False

    def request_stop(self):
        self._stop = True

    def _say(self, line):
        if not self._stop:
            self.done.emit(line)

    def run(self):
        if self._stop:
            return
        system = ("你就是小羽，桌面上的小天使女孩。看到主人屏幕上的内容，"
                  "说一句 15-30 字、口语化、关心或好奇的话，只输出这一句，不要解释。"
                  "必须和最近说过的话不同，换个说法或换个角度。")
        user = "当前窗口：%s\n识别到的文字：%s\n最近已经说过（不要重复）：%s" % (
            self.title, self.text, " / ".join(self.recent) or "（无）")
        line = local_llm_once(system, user, 120, 60)
        if self._stop:
            return
        if line:
            line = clean_presence_line(line, self.title)
            if line and not any(difflib.SequenceMatcher(None, line, r).ratio() > 0.75
                                for r in self.recent):
                self._say(line)
                return
        # 本地重复/空回复，再交给云端换一种说法
        try:
            cand = clean_presence_line(llm_once(system, user, 200, 30), self.title)
            if cand and not any(difflib.SequenceMatcher(None, cand, r).ratio() > 0.75
                                for r in self.recent):
                self._say(cand)
            else:
                self._say("")
        except Exception:
            self._say("")


class LifeLineWorker(QThread):
    """让内置小模型把生活片段原句换个说法，意思不变；重复/失败就用原句。"""
    done = pyqtSignal(int, str)

    def __init__(self, token, base_line, avoid=None):
        super().__init__()
        self.token = int(token)
        self.base_line = str(base_line or "")
        self.avoid = list(avoid or [])[-6:]
        self._stop = False

    def request_stop(self):
        self._stop = True

    def _say(self, line):
        if not self._stop:
            self.done.emit(self.token, line)

    def run(self):
        system = ("你就是小羽，住在桌面上的小天使女孩，说话口语化、甜美可爱。"
                  "把下面这句话只改虚词和语气，15字以内，意思和内容都不能变，"
                  "只输出一句，不要引号、不要解释、不要加新东西。")
        user = "原句：%s" % self.base_line
        base = self.base_line
        grams = {base[i:i + 2] for i in range(max(1, len(base) - 1))}
        for temp in (0.5, 0.7):
            if self._stop:
                return
            line = local_llm_once(system, user, 80, 45, temp)
            if self._stop:
                return
            cand = line.strip().strip("“”\"'") if line else ""
            cand_lines = cand.splitlines()
            line = cand_lines[0].strip() if cand_lines else ""
            if not line or len(line) > 24 or line == base:
                continue
            if any(difflib.SequenceMatcher(None, line, a).ratio() > 0.72
                   for a in self.avoid):
                continue
            overlap = len(grams & {line[i:i + 2] for i in range(max(1, len(line) - 1))})
            if overlap < 2:            # 说法变了但内容丢了，不算
                continue
            if difflib.SequenceMatcher(None, line, base).ratio() < 0.55:
                continue               # 改得太远，读着别扭，不如用原句
            # 字级兜底：原句的字至少覆盖 70%，新加的字不超过 2 个，防掉字/加戏
            skip = set("，。！？、；：,.!?;:～~“”\"'（）() ")
            base_chars = {c for c in base if c not in skip}
            line_chars = {c for c in line if c not in skip}
            if base_chars and len(base_chars & line_chars) / len(base_chars) < 0.7:
                continue
            if len(line_chars - base_chars) > 2:
                continue
            self._say(line)
            return
        self._say(base)          # 实在换不出来，用原句，但不硬造


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return clean_presence_line, PresenceReplyWorker, LifeLineWorker
