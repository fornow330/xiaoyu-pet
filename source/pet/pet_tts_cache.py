# -*- coding: utf-8 -*-
"""TTS 磁盘缓存索引与清理 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import json
import os
import threading
import time

import softlog

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")
TTS_DIR = os.path.join(DATA_DIR, "tts")

_EXPORTS = ('DATA_DIR', 'TTS_DIR', '_TTS_INDEX_PATH', '_TTS_INDEX', '_TTS_INDEX_TS', '_TTS_INDEX_LOCK', '_TTS_INDEX_WRITE_TS', '_tts_index_write', '_tts_index_build', '_tts_index_load', '_tts_index_add', '_TTS_TOUCH_GAP', '_tts_index_touch', 'clean_tts_cache')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


_TTS_INDEX_PATH = os.path.join(TTS_DIR, ".cache_index.json")
_TTS_INDEX = {}
_TTS_INDEX_TS = 0.0
_TTS_INDEX_LOCK = threading.RLock()
_TTS_INDEX_WRITE_TS = [0.0]


def _tts_index_write(force=False):
    """索引写临时文件再替换，避免进程被收掉时留下半个 JSON。

    新语音登记很密集时最多 2 秒落一次盘，退出时强制写一次。
    """
    now = time.time()
    if not force and now - _TTS_INDEX_WRITE_TS[0] < 2.0:
        return
    _TTS_INDEX_WRITE_TS[0] = now
    try:
        os.makedirs(TTS_DIR, exist_ok=True)
        tmp = _TTS_INDEX_PATH + ".tmp"
        with _TTS_INDEX_LOCK:
            data = json.dumps(_TTS_INDEX, ensure_ascii=False)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, _TTS_INDEX_PATH)
    except Exception:
        softlog.log_exception('main._tts_index_write@322', gap=60)
        pass


def _tts_index_build():
    """只在首次或索引过期时扫一次目录，之后都靠索引。"""
    global _TTS_INDEX, _TTS_INDEX_TS
    idx = {}
    try:
        for root, _dirs, names in os.walk(TTS_DIR):
            for name in names:
                if not name.lower().endswith((".mp3", ".wav")):
                    continue
                path = os.path.abspath(os.path.join(root, name))
                try:
                    st = os.stat(path)
                    idx[path] = [st.st_mtime, st.st_size]
                except Exception:
                    continue
    except Exception:
        idx = {}
    _TTS_INDEX = idx
    _TTS_INDEX_TS = time.time()
    _tts_index_write(True)
    return idx


def _tts_index_load():
    global _TTS_INDEX, _TTS_INDEX_TS
    if _TTS_INDEX:
        return _TTS_INDEX
    try:
        with open(_TTS_INDEX_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            _TTS_INDEX = {str(k): list(v)[:2] for k, v in raw.items() if isinstance(v, list)}
            _TTS_INDEX_TS = time.time()
            return _TTS_INDEX
    except Exception:
        softlog.log_exception('main._tts_index_load@360', gap=60)
        pass
    return _tts_index_build()


def _tts_index_add(path):
    """每合成一条新语音就登记一次，清理时不用再扫目录。"""
    try:
        path = os.path.abspath(path)
        with _TTS_INDEX_LOCK:
            _tts_index_load()
            st = os.stat(path)
            _TTS_INDEX[path] = [st.st_mtime, st.st_size]
            _tts_index_write()
    except Exception:
        softlog.log_exception('main._tts_index_add@374', gap=60)
        pass


_TTS_TOUCH_GAP = 60.0


def _tts_index_touch(path):
    """播缓存时记一次“最近使用”，清理才按真正 LRU 删除而不是按创建时间。

    同一文件一分钟内只刷一次索引，避免每句语音都写一遍 JSON。
    这一步原来在 GUI 线程里同步做（首次还要扫整个 tts 目录、写一次 JSON），
    语音一多就会在“刚要开口”的瞬间卡一下；现在整个丢到后台线程。
    """
    try:
        threading.Thread(target=_tts_index_touch_now, args=(path,), daemon=True,
                         name="xy-tts-touch").start()
    except Exception:
        softlog.log_exception('main._tts_index_touch.spawn', gap=60)


def _tts_index_touch_now(path):
    try:
        path = os.path.abspath(path)
        with _TTS_INDEX_LOCK:
            _tts_index_load()
            meta = _TTS_INDEX.get(path)
            if not meta:
                return
            now = time.time()
            try:
                last = float(meta[0])
            except Exception:
                last = 0.0          # 索引里混进坏值：当成"很久没用"，顺手刷成现在
            if now - last < _TTS_TOUCH_GAP:
                return
            meta[0] = now
            _tts_index_write()
    except Exception:
        softlog.log_exception('main._tts_index_touch', gap=60)


def clean_tts_cache(max_mb=1024):
    """语音缓存超过上限才开始清理：删最久没用的 mp3，保留最近 20 个。

    用 `tts/.cache_index.json` 记录路径/时间/大小：正常启动只读索引，
    只有索引缺失或超过 1 小时才重新扫一遍目录。
    """
    try:
        limit = max(50, int(max_mb)) * 1024 * 1024
        with _TTS_INDEX_LOCK:
            now = time.time()
            if (not os.path.exists(_TTS_INDEX_PATH)) or (now - _TTS_INDEX_TS > 3600):
                _tts_index_build()
            else:
                _tts_index_load()
            files = []
            for path, meta in list(_TTS_INDEX.items()):
                try:
                    if not os.path.exists(path):
                        _TTS_INDEX.pop(path, None)
                        continue
                    files.append((float(meta[0]), int(meta[1]), path))
                except Exception:
                    _TTS_INDEX.pop(path, None)
            total = sum(f[1] for f in files)
            if total <= limit:
                if files:
                    _tts_index_write()
                return 0
            files.sort(key=lambda x: x[0])       # 最久没用的先删
            removed = 0
            keep_newest = 20
            while total > limit * 0.8 and len(files) > keep_newest:
                _mtime, size, path = files.pop(0)
                try:
                    os.remove(path)
                    total -= size
                    removed += 1
                    _TTS_INDEX.pop(path, None)
                except Exception:
                    continue
            _tts_index_write()
            log_action("语音缓存", "清理 · 按上限回收",
                       "上限=%dMB · 当前≈%dMB · 删除=%d 个" %
                       (int(max_mb), total // (1024 * 1024), removed), "ok")
            return removed
    except Exception:
        return 0
