# -*- coding: utf-8 -*-
"""日志、流程号与脱敏 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import atexit
import json
import os
import queue
import re
import threading
import time
import traceback

import softlog

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")

_EXPORTS = ('DATA_DIR', 'ACTION_LOG_PATH', 'DEBUG_LOG_PATH', 'CRASH_LOG_PATH', '_tail_text', '_LOG_LOCK', '_FLOW_LOCAL', '_FLOW_SEQ', 'begin_flow', 'set_flow', 'current_flow', 'ensure_flow', '_SOURCE_BY_FUNC', 'caller_source', '_SENSITIVE_PATTERNS', '_mask_secret', 'redact_sensitive', 'is_sensitive_text', '_LOG_FILES', '_LOG_ROTATE_AT', '_LOG_Q', '_LOG_WRITER', '_log_writer_loop', '_start_log_writer', '_log_handle', '_close_log', 'run_off_main', 'log_action', 'log_exception', '_rotate_log', '_LOG_TAIL_CACHE', '_tail_records', 'read_action_log')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


ACTION_LOG_PATH = os.path.join(DATA_DIR, "action.log")
DEBUG_LOG_PATH = os.path.join(DATA_DIR, "debug.log")
CRASH_LOG_PATH = os.path.join(DATA_DIR, "crash.log")


def _tail_text(path, max_bytes=2500):
    try:
        size = os.path.getsize(path)
        start = max(0, size - int(max_bytes))
        with open(path, "rb") as f:
            if start:
                f.seek(start)
            return f.read().decode("utf-8", "ignore")
    except Exception:
        return ""
_LOG_LOCK = threading.Lock()
_FLOW_LOCAL = threading.local()
_FLOW_SEQ = [0]


def begin_flow(kind, ttl=8):
    """开一条调试链路（4 位流水号，如 0042），后续同线程日志自动挂同一个链路号。"""
    try:
        _FLOW_SEQ[0] = (_FLOW_SEQ[0] % 9999) + 1
        fid = "%04d" % _FLOW_SEQ[0]
    except Exception:
        fid = "flow"
    _FLOW_LOCAL.id = fid
    _FLOW_LOCAL.at = time.time()
    _FLOW_LOCAL.ttl = float(ttl or 8)
    return fid


def set_flow(fid, ttl=8):
    _FLOW_LOCAL.id = str(fid or "")
    _FLOW_LOCAL.at = time.time()
    _FLOW_LOCAL.ttl = float(ttl or 8)


def current_flow(max_age=None):
    fid = str(getattr(_FLOW_LOCAL, "id", "") or "")
    at = float(getattr(_FLOW_LOCAL, "at", 0) or 0)
    ttl = float(getattr(_FLOW_LOCAL, "ttl", 8) or 8)
    age = time.time() - at
    if not fid or age > (ttl if max_age is None else max(ttl, max_age)):
        return ""
    return fid[:32]


def ensure_flow(kind, ttl=8):
    """已有链路就沿用（比如唤醒→语音陪聊），没有才新开一条。"""
    fid = current_flow(ttl)
    return fid if fid else begin_flow(kind, ttl)

# 气泡/语音日志的“触发来源”：直接看调用函数名，比在 80 多个调用点逐个传参数可靠。
_SOURCE_BY_FUNC = {
    "_on_presence_context": "前台窗口 OCR 识别",
    "on_reminder": "定时提醒到点",
    "_fire_reminder": "定时提醒到点",
    "_show_custom_reminder": "定时提醒到点",
    "on_idle_check": "闲置状态检查",
    "_care_say": "主动关心",
    "_check_battery_alert": "电量提醒",
    "_maybe_auto_domain": "自动展开领域",
    "_say_reply": "聊天回复",
    "_deliver": "大模型回复",
    "on_voice_bubble": "语音播报回显",
    "_run_scene_reply": "聊天命中场景口令",
    "run_scene": "场景执行",
    "_on_wake_heard": "语音唤醒监听",
    "_wake_go": "语音唤醒执行命令",
    "_wake_fail": "语音唤醒故障",
    "toggle_wake": "语音唤醒开关",
    "start_focus_minutes": "开始专注",
    "toggle_focus": "专注开关",
    "on_focus_tick": "专注计时",
    "end_focus": "专注结束",
    "wake_from_sleep": "睡醒/被叫醒",
    "open_clipboard": "剪贴板",
    "wake_from_wing": "窗沿唤醒",
    "on_life_tick": "生活片段",
    "say_hello": "启动问候",
    "_tap_back_idle": "桌面互动",
    "_speak": "气泡朗读",
    "main": "启动流程",
    "<module>": "模块级调用",
}


def caller_source(depth=2):
    """返回调用点的中文来源，例如“前台窗口 OCR 识别”；未知函数名原样返回。"""
    try:
        frame = inspect.currentframe()
        for _ in range(depth):
            frame = frame.f_back if frame is not None else None
        if frame is None:
            return "未知"
        name = frame.f_code.co_name
        return _SOURCE_BY_FUNC.get(name, name)
    except Exception:
        return "未知"


_SENSITIVE_PATTERNS = (
    # 手机号
    re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"),
    # 18 位身份证
    re.compile(r"(?<!\d)(\d{17}[\dXx])(?!\d)"),
    # 16~19 位银行卡（允许空格/短横）
    re.compile(r"(?<!\d)(\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4,7})(?!\d)"),
    # 常见密钥 / Token
    re.compile(r"(?i)((?:sk|ak|pk)-[a-z0-9]{8,}|Bearer\s+[A-Za-z0-9._~+/=-]{12,}|"
               r"(?:access_token|api_key|secret|password)\s*[:=]\s*[^\s,;]{6,})"),
)


def _mask_secret(m):
    s = m.group(0)
    if len(s) <= 6:
        return "***"
    return s[:3] + "***" + s[-3:]


def redact_sensitive(text):
    """日志/剪贴板等落盘文本里抹掉手机号、证件号、银行卡和常见密钥。"""
    t = str(text or "")
    for pat in _SENSITIVE_PATTERNS:
        t = pat.sub(_mask_secret, t)
    return t


def is_sensitive_text(text):
    t = str(text or "")
    return any(pat.search(t) for pat in _SENSITIVE_PATTERNS)


_LOG_LOCK = threading.RLock()          # 日志写入/轮转互斥
_LOG_FILES = {}                        # path -> 常驻文件句柄，避免每条日志 open/close
_LOG_ROTATE_AT = {}                    # path -> 上次检查大小的时间
_LOG_Q = queue.Queue(maxsize=20000)    # 日志异步队列：GUI 线程只入队，不碰磁盘
_LOG_WRITER = [None]


def _log_writer_loop():
    while True:
        try:
            target, line = _LOG_Q.get(timeout=1.0)
        except queue.Empty:
            continue
        try:
            with _LOG_LOCK:
                now = time.time()
                if now - _LOG_ROTATE_AT.get(target, 0) > 60:
                    _rotate_log(target)
                    _LOG_ROTATE_AT[target] = now
                _log_handle(target).write(line)
        except Exception:
            softlog.log_exception('main._log_writer_loop@1201', gap=60)
            pass


def _start_log_writer():
    if _LOG_WRITER[0] is not None:
        return
    # 第一次写日志可能同时发生在 GUI 线程和后台线程，检查/创建要放在锁里，
    # 否则会起两个 writer 线程，同一条日志被写两遍、轮转也会互相抢。
    with _LOG_LOCK:
        if _LOG_WRITER[0] is not None:
            return
        t = threading.Thread(target=_log_writer_loop, name="xy-log-writer", daemon=True)
        t.start()
        _LOG_WRITER[0] = t


def _log_handle(path):
    f = _LOG_FILES.get(path)
    if f is None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        f = open(path, "a", encoding="utf-8", buffering=1)
        _LOG_FILES[path] = f
    return f


def _close_log(path=None):
    # 退出时把队列里的最后几行先写完，再关句柄
    if path is None:
        for _ in range(500):
            try:
                target, line = _LOG_Q.get_nowait()
            except Exception:
                break
            try:
                with _LOG_LOCK:
                    _log_handle(target).write(line)
            except Exception:
                softlog.log_exception('main._close_log@1233', gap=60)
                pass
    paths = [path] if path else list(_LOG_FILES)
    with _LOG_LOCK:
        for p in paths:
            f = _LOG_FILES.pop(p, None)
            if f is not None:
                try:
                    f.flush()
                    f.close()
                except Exception:
                    softlog.log_exception('main._close_log@1243', gap=60)
                    pass


atexit.register(_close_log)


def run_off_main(fn, timeout=45.0):
    """在后台线程跑一个不碰 Qt 的纯函数，主线程用局部事件循环等结果。

    这样上传图片/发请求的几秒钟里，桌宠动画和按钮不会跟着卡住；超时直接返回
    一句提示，不无限挂住调用方（线程是 daemon，回收时不会拖住退出）。
    """
    box = {}
    done = threading.Event()

    def work():
        try:
            box["r"] = fn()
        except Exception as e:
            box["r"] = "执行异常：%s" % str(e)[:120]
        finally:
            done.set()

    threading.Thread(target=work, daemon=True, name="xy-off-main").start()
    if done.is_set():                 # 极快的操作（读剪贴板等）不必再起事件循环
        return box.get("r", "")
    loop = QtCore.QEventLoop()
    timer = QTimer()
    timer.setInterval(50)
    deadline = time.time() + float(timeout)

    def poll():
        if done.is_set() or time.time() >= deadline:
            loop.quit()

    timer.timeout.connect(poll)
    timer.start()
    try:
        loop.exec_()
    finally:
        timer.stop()
    if not done.is_set():
        return "这个操作超过 %d 秒还没完成，先放弃，稍后再试" % int(timeout)
    return box.get("r", "")


def log_action(trigger, action, detail="", status="ok", flow=None):
    """把“谁触发、做了什么、结果如何”追加到本地操作日志（滚动保留约 5MB）。

    flow=None 表示沿用当前线程的链路号；显式传空字符串表示这次不挂链路。
    正文里的手机号、证件号、银行卡和密钥会先脱敏，避免日志比聊天内容还危险。
    """
    rec = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "trigger": str(trigger or "内部")[:60],
        "action": str(action or "")[:120],
        "detail": redact_sensitive(str(detail or ""))[:1500],
        "status": str(status or "ok")[:16],
        "flow": current_flow() if flow is None else str(flow or "")[:32],
    }
    try:
        _start_log_writer()
        target = ACTION_LOG_PATH
        # quiet 级默认只进 debug.log，主日志保持五段式干净
        if status == "quiet" and not CFG.get("debug_log", False):
            target = DEBUG_LOG_PATH
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        try:
            _LOG_Q.put_nowait((target, line))
        except queue.Full:
            # 队列积压到极端情况才退回同步写，保证不丢日志
            with _LOG_LOCK:
                _rotate_log(target)
                _log_handle(target).write(line)
    except Exception:
        softlog.log_exception('main.log_action@1316', gap=60)
        pass
    return rec


def log_exception(where, exc=None, gap=30):
    """兜底异常也留一条可查记录，但不刷屏：同一处 30 秒最多一条。"""
    try:
        _LAST_SOFT_ERR = globals().setdefault("_LAST_SOFT_ERR", {})
        now = time.time()
        if now - _LAST_SOFT_ERR.get(where, 0) < gap:
            return
        _LAST_SOFT_ERR[where] = now
        if exc is None:
            exc = sys.exc_info()[1]
        msg = "%s: %s" % (type(exc).__name__, str(exc)[:160]) if exc else "unknown"
        log_action("异常", "已兜底", "%s -> %s" % (where, msg), "quiet")
    except Exception:
        softlog.log_exception('main.log_exception@1333', gap=60)
        pass


def _rotate_log(path, keep=3, max_bytes=5 * 1024 * 1024):
    """操作日志按 5MB 轮转，保留 3 份历史；任何一步失败都不影响继续写。"""
    try:
        _close_log(path)
        if not os.path.exists(path) or os.path.getsize(path) <= max_bytes:
            return
        oldest = path + ".%d" % keep
        try:
            if os.path.exists(oldest):
                os.remove(oldest)
        except Exception:
            softlog.log_exception('main._rotate_log@1347', gap=60)
            pass
        for i in range(keep - 1, 0, -1):
            src = path + ".%d" % i
            dst = path + ".%d" % (i + 1)
            if os.path.exists(src):
                try:
                    os.replace(src, dst)
                except Exception:
                    softlog.log_exception('main._rotate_log@1355', gap=60)
                    pass
        os.replace(path, path + ".1")
    except Exception:
        softlog.log_exception('main._rotate_log@1358', gap=60)
        pass


_LOG_TAIL_CACHE = {}


def _tail_records(path, max_bytes):
    """只读文件尾部，避免日志涨到几十 MB 时日志窗打开要扫全文。

    结果按（文件、大小、修改时间）缓存：日志窗每 2 秒刷新一次，文件没变时
    直接复用上次解析结果，不再重复读 4×512KB 并逐行 json.loads。
    """
    try:
        st = os.stat(path)
        # 用纳秒：同一秒内写同样长度的两行时，秒级 mtime 会让缓存误判“没变”
        sig = (int(st.st_size), int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))))
    except OSError:
        return []
    key = (path, int(max_bytes))
    hit = _LOG_TAIL_CACHE.get(key)
    if hit is not None and hit[0] == sig:
        return list(hit[1])
    rows = []
    try:
        size = sig[0]
        start = max(0, size - max(0, int(max_bytes)))
        with open(path, "rb") as f:
            if start:
                f.seek(start)
            chunk = f.read()
        lines = chunk.decode("utf-8", "ignore").splitlines()
        if start and lines:
            lines = lines[1:]       # 第一行通常是被截断的半行
        for line in lines:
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
    if len(_LOG_TAIL_CACHE) > 8:
        _LOG_TAIL_CACHE.clear()
    _LOG_TAIL_CACHE[key] = (sig, rows)
    return list(rows)


def read_action_log(limit=800):
    """读取最近日志；先读主日志尾部，不够再往 .1/.2/.3 里补。"""
    limit = max(1, int(limit))
    per_file = max(512 * 1024, min(8 * 1024 * 1024, limit * 2200))
    all_rows = []
    for path in [ACTION_LOG_PATH] + [ACTION_LOG_PATH + ".%d" % i for i in (1, 2, 3)]:
        recs = _tail_records(path, per_file)
        if recs:
            all_rows = recs + all_rows          # 更老的放前面
        if len(all_rows) >= limit:
            break
    return all_rows[-limit:]
