# -*- coding: utf-8 -*-
"""剩余后台线程：本地模型准备、桌面 AI 委托。"""
from __future__ import annotations

import time

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class LocalModelPrepWorker(QThread):
    """设置里确认下载后，后台准备模型和运行库；不启动服务，下载完自动启用。"""
    progress = pyqtSignal(str)
    result = pyqtSignal(bool, str)

    def run(self):
        try:
            local_llm.prepare_local_model(progress=self.progress.emit)
            self.result.emit(True, "")
        except Exception as e:
            self.result.emit(False, str(e)[:200])


class DelegateWorker(QThread):
    """开发者模式专用：把桌宠办不到的任务交给桌面 AI（文心），等它答完再取回。"""

    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, task):
        super().__init__()
        self.task = task
        self._stop = False

    def request_stop(self):
        self._stop = True

    def run(self):
        t0 = time.time()
        log_action("桌面AI", "委托请求", str(self.task)[:200], "ok")
        try:
            result = desktop_ai.delegate(self.task, timeout=180)
            if self._stop:
                return
            log_action("桌面AI", "委托回复",
                       "耗时 %.1fs · %d 字 · 内容=“%s”" % (
                           time.time() - t0, len(str(result)), str(result)[:300]), "ok")
            self.done.emit(result)
        except Exception as e:
            if self._stop:
                return
            log_action("桌面AI", "委托失败", type(e).__name__ + ": " + str(e)[:160], "failed")
            self.failed.emit(type(e).__name__ + ": " + str(e)[:160])


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return LocalModelPrepWorker, DelegateWorker
