# -*- coding: utf-8 -*-
"""运行态采样：常驻内存、私有字节、句柄、线程与 CPU 占用。

只做“看一眼记一笔”，不主动清理任何东西，也不依赖 psutil：
psutil 每次 import / process_iter 的代价比直接问内核高一个量级，
而这里 60 秒才采一次，用户更关心的是趋势而不是瞬时精确值。

采样结果滚动写进 memory.log（保留最近若干条），诊断面板读它显示趋势。
"""
from __future__ import annotations

import ctypes
import os
import time

LOG_NAME = "memory.log"
LOG_KEEP = 720          # 约 12 小时（60 秒一条）


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_ulong), ("hi", ctypes.c_ulong)]


_k32 = ctypes.windll.kernel32
_psapi = ctypes.windll.psapi
_user32 = ctypes.windll.user32


def _ft(v):
    return (int(v.hi) << 32) | int(v.lo)


def _mem(pid):
    h = _k32.OpenProcess(0x0400 | 0x0010, False, int(pid))   # QUERY_INFORMATION | VM_READ
    if not h:
        return None
    try:
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        if not _psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return None
        return {
            "rss": int(pmc.WorkingSetSize),
            "private": int(pmc.PrivateUsage),
            "peak": int(pmc.PeakWorkingSetSize),
        }
    finally:
        _k32.CloseHandle(h)


def _cpu_seconds(pid):
    h = _k32.OpenProcess(0x0400, False, int(pid))
    if not h:
        return None
    try:
        c = _FILETIME()
        e = _FILETIME()
        k = _FILETIME()
        u = _FILETIME()
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e),
                                    ctypes.byref(k), ctypes.byref(u)):
            return None
        return (_ft(k) + _ft(u)) / 1e7
    finally:
        _k32.CloseHandle(h)


def _counts(pid):
    """句柄 / GDI / USER 对象数：这三个只涨不降基本就是泄漏。"""
    out = {"handles": 0, "gdi": 0, "user": 0, "threads": 0}
    h = _k32.OpenProcess(0x0400, False, int(pid))
    if not h:
        return out
    try:
        try:
            n = ctypes.c_ulong(0)
            if _k32.GetProcessHandleCount(h, ctypes.byref(n)):
                out["handles"] = int(n.value)
        except Exception:
            _ = None
        try:
            out["gdi"] = int(_user32.GetGuiResources(h, 0))
            out["user"] = int(_user32.GetGuiResources(h, 1))
        except Exception:
            _ = None
    finally:
        _k32.CloseHandle(h)
    try:
        # 线程数只统计解释器自己的线程：取系统线程数要走 WMI/NtQuery，太重。
        import threading
        out["threads"] = int(threading.active_count())
    except Exception:
        _ = None
    return out


def sample(pid=None):
    """采一次。任何一项读不到就填 0，绝不抛异常打断调用方。"""
    pid = int(pid or os.getpid())
    rec = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pid": pid,
        "rss_mb": 0.0,
        "private_mb": 0.0,
        "peak_mb": 0.0,
        "cpu_pct": 0.0,
        "cpu_s": 0.0,
        "handles": 0,
        "gdi": 0,
        "user": 0,
        "threads": 0,
    }
    try:
        m = _mem(pid)
        if m:
            rec["rss_mb"] = round(m["rss"] / 1048576.0, 1)
            rec["private_mb"] = round(m["private"] / 1048576.0, 1)
            rec["peak_mb"] = round(m["peak"] / 1048576.0, 1)
    except Exception:
        _ = None
    try:
        c = _cpu_seconds(pid)
        if c is not None:
            rec["cpu_s"] = round(c, 2)
    except Exception:
        _ = None
    try:
        rec.update(_counts(pid))
    except Exception:
        _ = None
    return rec


def _cpu_pct(prev, cur):
    """两条采样之间的平均 CPU 占比（单核百分比）。"""
    try:
        dt = float(cur.get("_at", 0)) - float(prev.get("_at", 0))
        dc = float(cur.get("cpu_s", 0)) - float(prev.get("cpu_s", 0))
        if dt > 0.5 and dc >= 0:
            return round(max(0.0, dc) / dt * 100.0, 2)
    except Exception:
        _ = None
    return 0.0


class Sampler:
    """60 秒一条，滚动保留；顺便算出与上一条之间的平均 CPU。"""

    def __init__(self, log_path, keep=LOG_KEEP):
        self.path = log_path
        self.keep = int(keep)
        self.trim_at = int(keep) + 60      # 多攒 60 条才裁剪，平时只追加
        self.last = None
        self.last_row = None
        self._lines = self._count()      # 已写条数，够 trim_at 才裁剪重写一次

    def _count(self):
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8", errors="replace") as f:
                    return sum(1 for _ in f)
        except Exception:
            _ = None
        return 0

    def note(self, extra=None):
        cur = sample()
        cur["_at"] = time.time()
        if self.last is not None:
            cur["cpu_pct"] = _cpu_pct(self.last, cur)
        self.last = cur
        row = dict(cur)
        row.pop("_at", None)
        if extra:
            row.update(extra)
        self.last_row = row
        try:
            self._append(row)
        except Exception:
            _ = None
        return row

    def _append(self, row):
        """平时只追加一行（O(1)），攒够 keep 才整体裁剪重写一次。

        原来每分钟把整个 720 行读出来再写回去，等于一天往盘上多写 ~200MB。
        """
        import json
        line = json.dumps(row, ensure_ascii=False)
        if self._lines < self.trim_at:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
                self._lines += 1
                return
            except Exception:
                _ = None
        self._rewrite(line)

    def _rewrite(self, line):
        lines = []
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
        except Exception:
            _ = None
        lines.append(line)
        if len(lines) > self.keep:
            lines = lines[-self.keep:]
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(tmp, self.path)
            self._lines = len(lines)
        except Exception:
            _ = None
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                _ = None


def read_rows(path, n=20):
    """读最近 n 条采样，给诊断面板画趋势。"""
    import json
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f.read().splitlines()[-max(1, int(n)):]:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    return rows


def trend_text(path, n=30):
    """人话版趋势：当前 / 30 分钟前 / 峰值 / 增量。"""
    rows = read_rows(path, n)
    if not rows:
        return ""
    head = rows[0]
    tail = rows[-1]
    peak = max(float(r.get("rss_mb") or 0) for r in rows)
    try:
        delta = float(tail.get("rss_mb") or 0) - float(head.get("rss_mb") or 0)
    except Exception:
        delta = 0.0
    return ("当前 %.1fMB · %s %.1fMB · 峰值 %.1fMB · 增减 %+.1fMB · 句柄 %d · CPU %.2f%%"
            % (float(tail.get("rss_mb") or 0),
               ("%d 分钟前" % len(rows)) if len(rows) > 1 else "起始",
               float(head.get("rss_mb") or 0), peak, delta,
               int(tail.get("handles") or 0), float(tail.get("cpu_pct") or 0)))


if __name__ == "__main__":      # 手动采样一次，方便探针
    print(sample())
    import sys as _sys
    if len(_sys.argv) > 1:
        print(trend_text(_sys.argv[1]))