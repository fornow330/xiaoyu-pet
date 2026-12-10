# -*- coding: utf-8 -*-
"""本地 MNN-Pocket-0.3B：首次下载模型/运行库，启动 llama.cpp sidecar。

桌宠聊天只认 OpenAI 兼容接口；这里把本地模型包装成
http://127.0.0.1:18080/v1 ，不改现有聊天气泡和语音链路。
模型用官方 GGUF（Q4_1，183MB，llama.cpp 可直接跑）。
"""
import atexit
import hashlib
import os
import subprocess
import softlog
import sys
import threading
import time
import urllib.request
import zipfile

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

LLM_DIR = os.path.join(APP_DIR, "models", "llm")
RUNTIME_DIR = os.path.join(LLM_DIR, "runtime")
MODEL_PATH = os.path.join(LLM_DIR, "MNN-Pocket-0.3B-Instruct-Q4_1.gguf")
ZIP_PATH = os.path.join(LLM_DIR, "llama-win-cpu.zip")
LOG_PATH = os.path.join(LLM_DIR, "server.log")

MODEL_SIZE = 191896672
MODEL_SHA256 = "a281c127e388b16537fd3f5d31ab32d3f87739e6dc514ac1093c80d9eac8d097"
MODEL_URLS = (
    "https://hf-mirror.com/taobao-mnn/MNN-Pocket-0.3B-GGUF/resolve/main/MNN-Pocket-0.3B-Instruct-Q4_1.gguf",
    "https://huggingface.co/taobao-mnn/MNN-Pocket-0.3B-GGUF/resolve/main/MNN-Pocket-0.3B-Instruct-Q4_1.gguf",
)
RUNTIME_URLS = (
    "https://ghproxy.net/https://github.com/ggml-org/llama.cpp/releases/download/b12283/llama-b12283-bin-win-cpu-x64.zip",
    "https://github.com/ggml-org/llama.cpp/releases/download/b12283/llama-b12283-bin-win-cpu-x64.zip",
)
PORT = 18080
BASE = "http://127.0.0.1:%d/v1" % PORT

_lock = threading.Lock()
_proc = None
_log = None
_ready = False
_exe = None
_last_use = time.time()


def _say(progress, msg, pct=None):
    if progress:
        try:
            progress(msg if pct is None else "%s %d%%" % (msg, pct))
        except Exception:
            softlog.log_exception('local_llm._say@56', gap=60)
            pass


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _download(url, dest, progress, label, expect_size=0):
    """断点续传；服务端不支持 Range 时从头下。"""
    last = -1
    if expect_size and os.path.exists(dest) and os.path.getsize(dest) > expect_size:
        # 半截文件比目标还大，只可能是上一次下载写坏/换了模型版本：
        # 留着它会让每个下载线路都直接“完成”，然后卡在校验失败的死循环里。
        try:
            os.remove(dest)
        except Exception as exc:
            _ = exc
    for attempt in range(3):
        pos = os.path.getsize(dest) if os.path.exists(dest) else 0
        if expect_size and pos >= expect_size:
            return
        headers = {"User-Agent": "XiaoyuPet/0.0.4"}
        if pos:
            headers["Range"] = "bytes=%d-" % pos
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                code = getattr(r, "getcode", lambda: 200)()
                total = expect_size
                try:
                    clen = int(r.headers.get("Content-Length") or 0)
                except Exception:
                    clen = 0
                if code == 206:
                    total = max(total, pos + clen)
                    mode = "ab"
                else:
                    pos = 0
                    total = max(total, clen)
                    mode = "wb"
                got = pos
                with open(dest, mode) as f:
                    while True:
                        b = r.read(1024 * 256)
                        if not b:
                            break
                        f.write(b)
                        got += len(b)
                        if total:
                            pct = int(got * 100 / total)
                            if pct != last and (pct % 2 == 0 or pct >= 99):
                                last = pct
                                _say(progress, label, pct)
            if expect_size and os.path.getsize(dest) < expect_size:
                raise IOError("下载不完整")
            return
        except Exception:
            if attempt >= 2:
                raise
            time.sleep(2)
    raise IOError("下载失败")


def _ensure_model(progress):
    if os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) == MODEL_SIZE:
        return
    os.makedirs(LLM_DIR, exist_ok=True)
    tmp = MODEL_PATH + ".part"
    last_err = None
    for url in MODEL_URLS:
        try:
            _say(progress, "正在下载本地模型 183MB")
            _download(url, tmp, progress, "正在下载本地模型", MODEL_SIZE)
            if os.path.getsize(tmp) != MODEL_SIZE:
                raise IOError("模型大小不对")
            if _sha256(tmp) != MODEL_SHA256:
                raise IOError("模型校验失败")
            os.replace(tmp, MODEL_PATH)
            _say(progress, "本地模型下载完成")
            return
        except Exception as e:
            last_err = e
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                softlog.log_exception('local_llm._ensure_model@142', gap=60)
                pass
    raise RuntimeError("下载模型失败：%s" % (last_err or "未知错误"))


def _find_exe():
    global _exe
    if _exe and os.path.isfile(_exe):
        return _exe
    if not os.path.isdir(RUNTIME_DIR):
        return None
    for root, _dirs, files in os.walk(RUNTIME_DIR):
        if "llama-server.exe" in files:
            _exe = os.path.join(root, "llama-server.exe")
            return _exe
    return None


def _safe_target(base, name):
    """压缩包成员必须落在 base 目录内；处理大小写和 ..\\ 越界。"""
    base = os.path.abspath(base)
    target = os.path.abspath(os.path.join(base, name))
    if not os.path.normcase(target).startswith(os.path.normcase(base + os.sep)):
        raise IOError("压缩包路径异常：%s" % name)
    return target


def _extract_runtime(progress):
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    try:
        with zipfile.ZipFile(ZIP_PATH) as z:
            for name in z.namelist():
                _safe_target(RUNTIME_DIR, name)
            z.extractall(RUNTIME_DIR)
    except Exception as e:
        raise RuntimeError("解压运行库失败：%s" % e) from e
    _say(progress, "运行库解压完成")


def _zip_ok(path, deep=False):
    """上一次下载中断留下的半截包也能被识别出来，别再拿它去解压。

    deep=False 只读中央目录（毫秒级）：半截包缺 EOCD 会直接打不开，足够判断
    “下载没完成”；deep=True 才做完整 CRC，只在下完新包后跑一次。
    """
    try:
        with zipfile.ZipFile(path) as z:
            if not z.namelist():
                return False
            return True if not deep else z.testzip() is None
    except Exception:
        return False


def _ensure_runtime(progress):
    if _find_exe():
        return
    os.makedirs(LLM_DIR, exist_ok=True)
    if os.path.exists(ZIP_PATH) and not _zip_ok(ZIP_PATH, deep=True):
        # 已有的旧包也做一次完整 CRC：只读中央目录可能放过“能打开但内容坏”的包，
        # 下一次解压失败后用户会一直卡在“找不到 llama-server.exe”。
        try:
            os.remove(ZIP_PATH)
        except Exception:
            softlog.log_exception("local_llm.drop_bad_zip", detail=ZIP_PATH)
    if not os.path.exists(ZIP_PATH) or os.path.getsize(ZIP_PATH) < 5 * 1024 * 1024:
        last_err = None
        for url in RUNTIME_URLS:
            try:
                _say(progress, "正在下载本地运行库 24MB")
                _download(url, ZIP_PATH, progress, "正在下载本地运行库", 25058174)
                if os.path.getsize(ZIP_PATH) < 5 * 1024 * 1024:
                    raise IOError("运行库大小不对")
                if not _zip_ok(ZIP_PATH, deep=True):
                    raise IOError("运行库压缩包损坏")
                break
            except Exception as e:
                last_err = e
                try:
                    if os.path.exists(ZIP_PATH):
                        os.remove(ZIP_PATH)
                except Exception:
                    softlog.log_exception('local_llm._ensure_runtime@192', gap=60)
                    pass
        else:
            raise RuntimeError("下载运行库失败：%s" % (last_err or "未知错误"))
    _extract_runtime(progress)
    if not _find_exe():
        raise RuntimeError("运行库里找不到 llama-server.exe")


def _http_ok(url, timeout=2):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "XiaoyuPet/0.0.4"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return getattr(r, "getcode", lambda: 200)() == 200
    except Exception:
        return False


def _tail(path, n=160):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()[-n:].replace("\n", " ")
    except Exception:
        return ""


def _trim_server_log(max_bytes=2 * 1024 * 1024):
    """启动前把过大的旧日志挪到 .1，避免长期运行后无限增长。"""
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > max_bytes:
            os.replace(LOG_PATH, LOG_PATH + ".1")
    except Exception:
        softlog.log_exception('local_llm._trim_server_log@223', gap=60)
        pass


def _kill_orphan_servers():
    """上次崩溃/强杀后可能留下 sidecar，占着 18080 会让下次启动直接失败。"""
    try:
        import psutil
    except Exception:
        return
    root = os.path.abspath(RUNTIME_DIR).lower()
    me = os.getpid()
    try:
        for p in psutil.process_iter(["pid", "name", "exe"]):
            try:
                if int(p.info.get("pid") or 0) == me:
                    continue
                exe = str(p.info.get("exe") or "")
                if os.path.basename(exe).lower() != "llama-server.exe":
                    continue
                if not os.path.abspath(exe).lower().startswith(root + os.sep):
                    continue
                p.terminate()
                p.wait(timeout=2)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    continue
    except Exception:
        return


def _start_server(exe, progress):
    global _proc, _log, _ready
    if _proc is not None or _log is not None:
        stop_local_model()
    _kill_orphan_servers()
    os.makedirs(LLM_DIR, exist_ok=True)
    _trim_server_log()
    _log = open(LOG_PATH, "ab", buffering=0)
    threads = max(4, min(8, (os.cpu_count() or 4) // 2))
    cmd = [
        exe, "-m", MODEL_PATH,
        "--host", "127.0.0.1", "--port", str(PORT),
        "-c", "4096", "-t", str(threads), "--jinja",
        "-rea", "off", "--no-webui",
    ]
    flags = 0
    if os.name == "nt":
        flags = 0x08000000  # CREATE_NO_WINDOW，pythonw 下不弹黑框
    _say(progress, "正在启动本地模型")
    try:
        _proc = subprocess.Popen(cmd, cwd=os.path.dirname(exe),
                                 stdout=_log, stderr=subprocess.STDOUT,
                                 creationflags=flags)
        for _ in range(180):
            if _proc.poll() is not None:
                raise RuntimeError("本地模型启动失败：%s" % _tail(LOG_PATH))
            if _http_ok(BASE + "/models"):
                _ready = True
                _say(progress, "本地模型已就绪")
                return
            time.sleep(0.5)
        raise RuntimeError("本地模型启动超时：%s" % _tail(LOG_PATH))
    except Exception:
        # 启动失败别把半启动的进程和日志句柄留着；下一次聊天还能干净重试。
        stop_local_model()
        raise


def prepare_local_model(progress=None):
    """只下载/校验模型和运行库，不启动服务；用户在设置里确认下载时调用。"""
    with _lock:
        _ensure_model(progress)
        _ensure_runtime(progress)
    return True


def model_present():
    return os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) == MODEL_SIZE


def can_run_local():
    """模型和 llama-server 都在，才算可直接启用。"""
    return model_present() and _find_exe() is not None


def ensure_local_model(progress=None):
    """返回 OpenAI 兼容 base；首次调用可能下载约 183MB。"""
    global _ready, _last_use
    with _lock:
        _last_use = time.time()
        if _proc is not None and _proc.poll() is None and _http_ok(BASE + "/models"):
            _ready = True
            return BASE
        _ready = False
        _ensure_model(progress)
        exe = _find_exe()
        if not exe:
            _ensure_runtime(progress)
            exe = _find_exe()
        if not exe:
            raise RuntimeError("找不到 llama-server.exe")
        _start_server(exe, progress)
        return BASE


def is_process_alive():
    return _proc is not None and _proc.poll() is None


def process_pid():
    """给内存守护用：sidecar 还在跑就返回 PID。"""
    try:
        if _proc is not None and _proc.poll() is None:
            return int(_proc.pid)
    except Exception:
        softlog.log_exception('local_llm.process_pid@340', gap=60)
        pass
    return 0


def health_check():
    """确认 sidecar 还活着；进程在但接口挂了就收掉，下次聊天自动重启。"""
    global _ready
    if _proc is None:
        _ready = False
        return False
    if _proc.poll() is not None:
        _ready = False
        return False
    ok = _http_ok(BASE + "/models", timeout=2)
    _ready = bool(ok)
    return bool(ok)


def status_text():
    if _proc is not None and _proc.poll() is None and _http_ok(BASE + "/models", timeout=1):
        return "本地 MNN-Pocket-0.3B 运行中"
    if model_present():
        if _find_exe():
            return "本地模型已下载，可直接启用"
        return "模型已下载，选择后自动补齐运行库（24MB）"
    return "本地模型未下载；选择本模型时会提示下载约 183MB"


def stop_local_model():
    global _proc, _log, _ready
    p = _proc
    _proc = None
    _ready = False
    if p is not None and p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            try:
                p.kill()
            except Exception:
                softlog.log_exception('local_llm.stop_local_model@381', gap=60)
                pass
    try:
        if _log is not None:
            _log.close()
    except Exception:
        softlog.log_exception('local_llm.stop_local_model@386', gap=60)
        pass
    _log = None


atexit.register(stop_local_model)
