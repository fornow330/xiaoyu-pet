# -*- coding: utf-8 -*-
"""把 RapidOCR 隔离到独立子进程，主界面只负责截图和收结果。

为什么不用线程：onnxruntime 和已加载的 Qt 同进程时容易崩；独立进程还能让
模型内存随进程退出一起释放，桌宠启动也不用等 OCR 初始化。

现在默认用一个常驻 worker：引擎只初始化一次，连续截图/QQ 监听不用反复
冷启动；空闲 10 分钟 worker 自己退出（presence 每 90~120 秒识别一次，
留足时间复用它）。worker 超时或崩了会自动清掉，并退回
一次性子进程，保证单次识别不把主流程卡死。
"""
import atexit
import json
import os
import queue
import subprocess
import softlog
import sys
import tempfile
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
_MAIN = os.path.join(APP_DIR, "main.py")
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_WORKER = [None]
_WORKER_LOCK = threading.Lock()
_WORKER_LAST = [0.0]
_WORKER_STARTED = [0.0]


def available():
    try:
        import importlib.util
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    except Exception:
        return False


def worker_alive():
    p = _WORKER[0]
    try:
        return p is not None and p.poll() is None
    except Exception:
        return False


def worker_pid():
    """给内存守护用：常驻 OCR worker 的 PID，没有就返回 0。"""
    try:
        p = _WORKER[0]
        if p is not None and p.poll() is None:
            return int(p.pid)
    except Exception:
        softlog.log_exception('ocr_bridge.worker_pid@56', gap=60)
        pass
    return 0


def _console_python():
    """pythonw 没有 stdout，子进程要用同目录的 python.exe。"""
    exe = sys.executable
    if os.name == "nt" and os.path.basename(exe).lower() == "pythonw.exe":
        cand = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(cand):
            return cand
    return exe


def _one_shot_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ocr-worker"]
    return [_console_python(), _MAIN, "--ocr-worker"]


def _serve_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ocr-worker-serve"]
    return [_console_python(), _MAIN, "--ocr-worker-serve"]


def _terminate_worker(p):
    """关掉 worker 进程；调用方负责先把 _WORKER[0] 置空，避免重复关。"""
    if p is None:
        return
    try:
        if p.stdin:
            p.stdin.close()
    except Exception:
        softlog.log_exception('ocr_bridge._terminate_worker@90', gap=60)
        pass
    try:
        p.terminate()
        p.wait(timeout=2)
    except Exception:
        try:
            p.kill()
        except Exception:
            softlog.log_exception('ocr_bridge._terminate_worker@98', gap=60)
            pass


def _close_worker():
    p = _WORKER[0]
    _WORKER[0] = None
    _terminate_worker(p)


def _start_worker():
    if worker_alive():
        return _WORKER[0]
    _close_worker()
    p = subprocess.Popen(
        _serve_command(),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace",
        bufsize=1, creationflags=_NO_WINDOW, cwd=APP_DIR,
    )
    _WORKER[0] = p
    _WORKER_STARTED[0] = time.time()
    _WORKER_LAST[0] = time.time()
    return p


_BUSY = object()


def _ask_worker(image_path, max_width=1100, timeout=35, wait=2.0):
    """成功返回 items（可能是空列表）；worker 不可用/超时返回 None。

    常驻 worker 一次只能跑一张图。等 wait 秒还拿不到就返回 _BUSY，让调用方
    改走一次性子进程：一张慢图不再把别的识别请求一起堵到 35 秒。
    """
    if not _WORKER_LOCK.acquire(timeout=max(0.1, float(wait))):
        return _BUSY
    try:
        try:
            p = _start_worker()
            req = json.dumps({"path": image_path,
                              "max_width": int(max_width)}, ensure_ascii=False)
            p.stdin.write(req + "\n")
            p.stdin.flush()
        except Exception:
            _close_worker()
            return None

        row = queue.Queue()

        def _reader():
            try:
                row.put(p.stdout.readline())
            except Exception:
                row.put("")

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        try:
            line = row.get(timeout=max(5, int(timeout)))
        except Exception:
            _close_worker()
            return None
        t.join(timeout=0.2)
        if not line:
            _close_worker()
            return None
        try:
            data = json.loads(str(line).strip().splitlines()[-1])
        except Exception:
            _close_worker()
            return None
        if not isinstance(data, dict):
            # 返回了非 JSON 对象说明 worker 的协议已经乱了，别再复用。
            _close_worker()
            return None
        _WORKER_LAST[0] = time.time()
        if data.get("ok"):
            return list(data.get("items") or [])
        # 单张图识别失败（坏图/格式）不算 worker 坏，保留进程等下一张。
        return []
    finally:
        _WORKER_LOCK.release()


_RUN_ONCE_SLOTS = threading.BoundedSemaphore(2)


def _run_once(image_path, max_width=1100, timeout=35):
    # 常驻 worker 忙时会走这里；最多同时开两个一次性进程，别让并发请求把内存打爆
    if not _RUN_ONCE_SLOTS.acquire(timeout=10):
        return []
    try:
        cmd = _one_shot_command() + [image_path, str(int(max_width))]
        try:
            p = subprocess.run(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace",
                timeout=timeout, creationflags=_NO_WINDOW,
                cwd=APP_DIR,
            )
            raw = (p.stdout or "").strip().splitlines()
            for line in reversed(raw):
                try:
                    data = json.loads(line)
                except Exception:
                    continue
                if isinstance(data, dict) and data.get("ok"):
                    return list(data.get("items") or [])
            return []
        except Exception:
            return []
    finally:
        _RUN_ONCE_SLOTS.release()


def read_image(img, max_width=1100, timeout=35):
    """传入 PIL 图片，返回 [{text, score, y}]；失败返回空列表，不抛异常。"""
    if img is None:
        return []
    path = ""
    try:
        fd, path = tempfile.mkstemp(prefix="xy_ocr_", suffix=".png")
        os.close(fd)
        img.convert("RGB").save(path, "PNG")
        items = _ask_worker(path, max_width=max_width, timeout=timeout)
        if items is not None and items is not _BUSY:
            return items
        # worker 冷启动失败/超时/正忙：退回一次性子进程，至少把这一张处理掉。
        return _run_once(path, max_width=max_width, timeout=timeout)
    except Exception:
        return []
    finally:
        if path:
            try:
                os.remove(path)
            except Exception:
                softlog.log_exception('ocr_bridge.read_image@226', gap=60)
                pass


def read_text(img, max_width=1100, timeout=35, min_score=0.5):
    items = read_image(img, max_width=max_width, timeout=timeout)
    lines = []
    for it in items:
        try:
            txt = str(it.get("text") or "").strip()
            score = float(it.get("score") or 0)
        except Exception:
            continue
        if not txt or score < min_score:
            continue
        if not lines or txt != lines[-1]:
            lines.append(txt)
    return "\n".join(lines)


def shutdown(timeout=0.5):
    """退出时收 worker；消化中的识别最多等 timeout 秒，别把主线程卡到 OCR 超时。"""
    if _WORKER_LOCK.acquire(timeout=float(timeout)):
        try:
            _close_worker()
            return True
        finally:
            _WORKER_LOCK.release()
    # 识别线程还拿着锁：直接杀掉 worker，让它读 stdout 的阻塞尽快返回。
    p = _WORKER[0]
    _WORKER[0] = None
    _terminate_worker(p)
    return False


atexit.register(shutdown)
