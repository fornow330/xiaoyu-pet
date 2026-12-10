# -*- coding: utf-8 -*-
r"""轻量启动计时：每次启动追加一行，定位到底慢在哪个阶段。

只写本地 `%APPDATA%\XiaoyuPet\startup.log`，单文件超过 1 MB 自动轮转两份。
任何时候出错都静默，绝不允许计时把启动拖垮。
"""
from __future__ import annotations

import os
import softlog
import threading
import time


class StartupProfiler:
    def __init__(self, path: str, version: str = "", max_bytes: int = 1024 * 1024):
        self.path = path
        self.version = version
        self.max_bytes = max(64 * 1024, int(max_bytes))
        self.t0 = time.perf_counter()
        self.last = self.t0
        self._lock = threading.Lock()
        self._rotate()

    def _rotate(self):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > self.max_bytes:
                # 老日志依次后移：.2→.3、.1→.2，当前→.1。原来把当前直接搬到 .2，
                # 结果 .1 永远停在很久以前，排查启动问题时看到的都是过期数据。
                for i in (2, 1):
                    src = self.path + ".%d" % i
                    dst = self.path + ".%d" % (i + 1)
                    if os.path.exists(src):
                        try:
                            os.replace(src, dst)
                        except Exception:
                            softlog.log_exception('startup_profile.StartupProfiler._rotate@37', gap=60)
                            pass
                try:
                    os.replace(self.path, self.path + ".1")
                except Exception:
                    softlog.log_exception('startup_profile.StartupProfiler._rotate@41', gap=60)
                    pass
        except Exception:
            softlog.log_exception('startup_profile.StartupProfiler._rotate@43', gap=60)
            pass

    def mark(self, name: str, extra: str = ""):
        """记录阶段耗时：elapsed 从进程启动算，delta 从上个标记算。"""
        try:
            now = time.perf_counter()
            with self._lock:
                elapsed = now - self.t0
                delta = now - self.last
                self.last = now
                d = os.path.dirname(self.path)
                if d:
                    os.makedirs(d, exist_ok=True)
                line = ("%s v%s pid=%d +%.3fs (%.3fs) %s%s\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), self.version or "-",
                    os.getpid(), elapsed, delta, name,
                    (" · " + str(extra)) if extra else ""))
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line)
                    f.flush()
        except Exception:
            softlog.log_exception('startup_profile.StartupProfiler.mark@64', gap=60)
            pass

    def snapshot(self):
        now = time.perf_counter()
        return {"elapsed": now - self.t0, "since_last": now - self.last}
