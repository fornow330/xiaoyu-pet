# -*- coding: utf-8 -*-
"""语音播报（Speaker）：缓存播放、edge-tts 合成、单线程有界队列。

从 main.py 整体搬出。main 在辅助函数/常量就绪后调用 build(globals())，
把 TTS_DIR、日志、链路号等依赖注入本模块，避免循环 import。
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import queue
import softlog
import threading
import time

from PyQt5 import QtCore
from PyQt5.QtCore import Qt, pyqtSignal

# 最多排 8 句待播；再多就丢最旧的，避免连续触发时把几分钟前的话补播出来。
_PLAY_QUEUE_MAX = 8
# 在线合成失败后，隔 5 分钟再试一次；成功就恢复语音，不必重启整个会话。
_OFFLINE_RETRY_SEC = 300


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__") or k == "Speaker":
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    class Speaker(QtCore.QObject):
        """语音播报：统一走 edge-tts 在线合成，本地只保留已合成过的缓存。

        - 先查本地缓存（按 音色_语速 分文件夹），有就直接播，不联网、不重新合成；
        - 没缓存才调 edge-tts 合成并落盘；合成失败就只回文字，不再用 Windows 离线语音；
        - 多条语音排队播，不会互相打断听不清。
        """

        play_wav = pyqtSignal(str)
        offline = pyqtSignal()
        say_bubble = pyqtSignal(str, str)
        def __init__(self, cfg):
            super().__init__()
            self.cfg = cfg
            self.player = None
            self._player_tried = False
            self._queue = []
            self._playing = False
            self._offline_notified = False
            self._offline_at = 0.0
            self._gen = 0
            self._lock = threading.Lock()
            # 合成本身只用一个后台线程；连续很多句时靠有界队列排队，避免一句一个线程。
            self._synth_q = queue.Queue(maxsize=12)
            self._synth_lock = threading.Lock()
            self._synth_thread = None
            # 出队/起播只在同一把锁里推进，防止“缓存命中”和“合成完成”
            # 两个线程同时看到 _playing=False，各起一首、互相打断。
            self._pump_lock = threading.Lock()
            # 播放看门狗：QMediaPlayer 在设备切换/文件损坏时可能既不报 End 也不报 Invalid，
            # 那样 _playing 永远停在 True，后面所有语音都排不出去（表现为"语音突然哑了"）。
            self._stall_timer = None
            self._play_at = 0.0
            self._stall_ms = 30000
            self.play_wav.connect(self._play_file, Qt.QueuedConnection)

        def _ensure_player(self):
            """首次真正要出声时才创建 QMediaPlayer，启动少等 100ms+。"""
            if self.player is not None or self._player_tried:
                return self.player
            self._player_tried = True
            try:
                from PyQt5.QtMultimedia import QMediaPlayer
                self.player = QMediaPlayer()
                self.player.setVolume(85)
                self.player.stateChanged.connect(self._on_state)
            except Exception:
                self.player = None
            return self.player

        # ---- 缓存目录：tts\<音色>_<语速>\
        def voice_key(self):
            return "%s_%d" % (self._voice(), self._rate())

        def _voice(self):
            voice = str(self.cfg.get("tts_voice") or "").strip()
            return voice or "zh-CN-XiaoyiNeural"

        def _rate(self):
            """语速来自配置（可能被手改成 null/“快”），坏值回落到 8。"""
            try:
                return int(self.cfg.get("tts_rate", 8))
            except Exception:
                return 8

        def cache_dir(self):
            return os.path.join(TTS_DIR, self.voice_key())

        def cache_path(self, text):
            key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]
            return os.path.join(self.cache_dir(), key + ".mp3")

        def reset_offline(self):
            self._offline_notified = False
            self._offline_at = 0.0

        def say(self, text, interrupt=False, source=""):
            if not text:
                return
            src = source or caller_source(2)
            fid = current_flow()
            # 总开关关闭时，所有调用点（气泡、聊天、提醒、启动问候）一律静音
            if not self.cfg.get("tts_enabled", True):
                return
            if self.cfg.get("tts_engine") == "off":
                return
            # 桌宠已经收起来时不单独出声：否则会变成“只有声音、没有气泡”
            owner = getattr(self, "owner", None)
            if owner is not None:
                try:
                    if not owner.isVisible():
                        return
                except Exception:
                    softlog.log_exception('main.Speaker.say@3435', gap=60)
                    pass
            # 语音和气泡一一对应：只要这次真的会出声，就让主人也看到同一句话。
            # 气泡自己触发的朗读会临时置 _suppress_bubble，避免同一条弹两次。
            if not getattr(self, "_suppress_bubble", False):
                try:
                    self.say_bubble.emit(str(text), src)
                except Exception:
                    softlog.log_exception('main.Speaker.say@3442', gap=60)
                    pass
            if interrupt:
                # 气泡已经换成新的一句，旧句还排在队列里就会出现“看到的和听到的不一样”
                with self._lock:
                    self._gen += 1
                    self._queue.clear()
                self._drop_synth()
                self._playing = False
                self._cancel_stall_guard()
                if self.player is not None:
                    try:
                        self.player.stop()
                    except Exception:
                        softlog.log_exception('main.Speaker.say@3453', gap=60)
                        pass
            gen = self._gen
            cached = self.cache_path(text)
            if os.path.exists(cached) and os.path.getsize(cached) > 1000:
                log_action("语音合成", "播放缓存",
                           "触发=%s · %d 字 · 音色=%s" % (
                               src, len(text), self.cfg.get("tts_voice", "")), "ok")
                _tts_index_touch(cached)
                self._enqueue(cached, gen)          # 本地已有缓存，直接播，断网也能用
                return
            if self._offline_notified:
                # 失败后不再每句都联网，但也不能永远不再试：隔一段时间放一次
                # 合成请求，成功就自动恢复；这期间用系统离线音色顶上，别只剩文字。
                if time.time() - self._offline_at < _OFFLINE_RETRY_SEC:
                    self._submit_synth(text, cached, gen, src, fid, offline_only=True)
                    return
            self._submit_synth(text, cached, gen, src, fid)

        def _ensure_synth_worker(self):
            with self._synth_lock:
                t = self._synth_thread
                if t is not None and t.is_alive():
                    return
                t = threading.Thread(target=self._synth_loop, name="xy-tts-synth",
                                     daemon=True)
                self._synth_thread = t
                t.start()

        def _submit_synth(self, text, cached, gen, src, fid, offline_only=False):
            if gen is not None and gen != self._gen:
                return
            self._ensure_synth_worker()
            item = (text, cached, gen, src, fid, bool(offline_only))
            try:
                self._synth_q.put_nowait(item)
            except queue.Full:
                # 连续触发太多句时丢最旧的一条，不让合成队列无限堆着。
                try:
                    self._synth_q.get_nowait()
                except queue.Empty:
                    return
                try:
                    self._synth_q.put_nowait(item)
                except queue.Full:
                    return

        def _drop_synth(self):
            while True:
                try:
                    self._synth_q.get_nowait()
                except queue.Empty:
                    break

        def _synth_loop(self):
            while True:
                try:
                    item = self._synth_q.get(timeout=1.0)
                except queue.Empty:
                    continue
                if item is None:
                    return
                text, cached, gen, src, fid = item[:5]
                offline_only = bool(item[5]) if len(item) > 5 else False
                if gen != self._gen:
                    continue
                self._work(text, cached, gen, src, fid, offline_only)

        def shutdown(self):
            """退出时不再收新语音；合成线程是 daemon，正在跑的那句让它自然结束。"""
            self._gen += 1
            self._drop_synth()
            self._cancel_stall_guard()
            try:
                self._synth_q.put_nowait(None)
            except queue.Full:
                return

        def _enqueue(self, path, gen=None):
            if gen is not None and gen != self._gen:
                return
            dropped = 0
            with self._lock:
                if gen is not None and gen != self._gen:
                    return
                # 同一句连续入队时只保留一份；合成完成和缓存命中都可能走到这里。
                if self._queue and self._queue[-1] == path:
                    return
                while len(self._queue) >= _PLAY_QUEUE_MAX:
                    self._queue.pop(0)
                    dropped += 1
                self._queue.append(path)
            if dropped:
                try:
                    log_action("语音合成", "丢弃最旧待播",
                               "队列已满 %d 句，丢掉 %d 句旧语音" % (
                                   _PLAY_QUEUE_MAX, dropped), "quiet")
                except Exception:
                    softlog.log_exception('voice.Speaker._enqueue', gap=60)
            self._pump()

        def _pump(self):
            """队列里没有在播时就取下一首；并发入队只会有一个线程真正开播。"""
            with self._pump_lock:
                with self._lock:
                    if self._playing or not self._queue:
                        return
                    path = self._queue.pop(0)
                    self._playing = True
                self.play_wav.emit(path)

        def _on_state(self, st):
            try:
                from PyQt5.QtMultimedia import QMediaPlayer
            except Exception:
                # 拿不到枚举值时至少别把 _playing 卡在 True，否则后面永远不播。
                softlog.log_exception("voice.Speaker._on_state", gap=60)
                with self._lock:
                    self._playing = False
                return
            if st in (QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia, QMediaPlayer.NoMedia):
                self._cancel_stall_guard()
                with self._lock:
                    self._playing = False
                self._pump()

        def _arm_stall_guard(self, ms=None):
            """起播时挂一个看门狗；到点还在播就续守，没在播就复位队列。"""
            try:
                if self._stall_timer is None:
                    self._stall_timer = QtCore.QTimer()
                    self._stall_timer.setSingleShot(True)
                    self._stall_timer.timeout.connect(self._on_stall)
                self._stall_ms = int(ms or 30000)
                self._stall_timer.start(self._stall_ms)
            except Exception:
                softlog.log_exception("voice.Speaker._arm_stall_guard", gap=60)

        def _cancel_stall_guard(self):
            try:
                if self._stall_timer is not None:
                    self._stall_timer.stop()
            except Exception:
                softlog.log_exception("voice.Speaker._cancel_stall_guard", gap=60)

        def _on_stall(self):
            with self._lock:
                if not self._playing:
                    return
            try:
                from PyQt5.QtMultimedia import QMediaPlayer
                if self.player is not None and self.player.state() == QMediaPlayer.PlayingState:
                    # 只是这句话比较长，还在正常播：继续守着，别把正在放的语音掐掉
                    self._stall_timer.start(self._stall_ms)
                    return
            except Exception:
                softlog.log_exception("voice.Speaker._on_stall.state", gap=60)
            with self._lock:
                if not self._playing:
                    return
                self._playing = False
            try:
                log_action("语音合成", "播放超时复位",
                           "超过 %.0f 秒没收到结束事件，放行队列" % (self._stall_ms / 1000.0), "quiet")
            except Exception:
                softlog.log_exception("voice.Speaker._on_stall.log", gap=60)
            self._pump()

        def _work(self, text, cached, gen, source="", trace="", offline_only=False):
            set_flow(trace)
            try:
                path = None if offline_only else self._edge(text, cached)
                if path:
                    if self._offline_notified:
                        self._offline_notified = False
                        self._offline_at = 0.0
                        log_action("语音合成", "恢复在线合成",
                                   "触发=%s · 音色=%s" % (
                                       source, self.cfg.get("tts_voice", "")), "ok")
                    log_action("语音合成", "合成完成",
                               "触发=%s · %d 字 · 音色=%s" % (
                                   source, len(text), self.cfg.get("tts_voice", "")), "ok")
                    self._enqueue(path, gen)
                    return
            except Exception as e:
                log_action("语音合成", "合成异常",
                           "触发=%s · %s: %s" % (source, type(e).__name__, str(e)[:120]), "failed")
            # 在线合成不通时用 Windows 自带 SAPI 顶上：断网、被墙也照样有声音。
            try:
                wav = self._sapi(text, cached)
            except Exception:
                softlog.log_exception("voice.Speaker._work.sapi", gap=60)
                wav = None
            if wav:
                self._offline_at = time.time()
                if not self._offline_notified:
                    self._offline_notified = True
                    log_action("语音合成", "改用系统离线音色",
                               "触发=%s · 在线合成不通 · %d 字" % (source, len(text)), "ok")
                self._enqueue(wav, gen)
                return
            if gen != self._gen:
                return                         # 这句已经过期，别用旧的失败关掉新陪聊
            self._offline_at = time.time()
            if not self._offline_notified:
                self._offline_notified = True
                log_action("语音合成", "合成失败，本次只回文字",
                           "触发=%s · 音色=%s · %d 字" % (
                               source, self.cfg.get("tts_voice", ""), len(text)), "failed")
                self.offline.emit()            # 在线和离线都失败：只回文字

        def _sapi_path(self, cached):
            return os.path.splitext(cached)[0] + ".sapi.wav"

        def _sapi(self, text, cached):
            """Windows 自带语音（SAPI）离线合成到 wav，供断网时兜底。"""
            wav = self._sapi_path(cached)
            try:
                if os.path.exists(wav) and os.path.getsize(wav) > 1000:
                    return wav                  # 这句之前离线合成过，直接复用
            except Exception:
                softlog.log_exception("voice.Speaker._sapi.cache", gap=60)
            try:
                import pythoncom
                from win32com.client import Dispatch
            except Exception:
                return None                     # 没装 pywin32 的旧环境：退回只回文字
            os.makedirs(os.path.dirname(wav), exist_ok=True)
            part = wav + ".part"
            ok = False
            try:
                pythoncom.CoInitialize()
                try:
                    fs = Dispatch("SAPI.SpFileStream")
                    fs.Format.Type = 22         # SAFT22kHz16BitMono
                    fs.Open(part, 3)            # SSFMCreateForWrite
                    v = Dispatch("SAPI.SpVoice")
                    v.AudioOutputStream = fs
                    # edge-tts 的 8% 语速在 SAPI 里约等于 0 速，粗换算一下
                    v.Rate = max(-4, min(6, int(round(self._rate() / 8.0))))
                    v.Speak(text)
                    fs.Close()
                    ok = os.path.getsize(part) > 500
                    if ok:
                        os.replace(part, wav)
                finally:
                    try:
                        pythoncom.CoUninitialize()
                    except Exception:
                        softlog.log_exception("voice.Speaker._sapi.uninit", gap=60)
            except Exception:
                softlog.log_exception("voice.Speaker._sapi", gap=60)
            if not ok:
                try:
                    if os.path.exists(part):
                        os.remove(part)
                except Exception:
                    softlog.log_exception("voice.Speaker._sapi.clean", gap=60)
                return None
            _tts_index_add(wav)
            return wav

        def _edge(self, text, cached):
            """edge-tts 合成到 缓存目录；同一句话第二次直接读文件。"""
            voice = self._voice()
            rate = self._rate()
            try:
                import edge_tts
            except Exception:
                return None
            os.makedirs(os.path.dirname(cached), exist_ok=True)
            part = cached + ".part"

            async def run():
                c = edge_tts.Communicate(text, voice, rate="%+d%%" % rate)
                await c.save(part)

            for attempt in (1, 2):      # 网络抽风时再试一次，减少"突然换了个声音"
                loop = asyncio.new_event_loop()
                try:
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(run())
                except Exception:
                    try:
                        if os.path.exists(part):
                            os.remove(part)
                    except Exception:
                        softlog.log_exception('main.Speaker._edge@3621', gap=60)
                        pass
                    time.sleep(0.8)
                    continue
                finally:
                    # 失败也要关掉 loop；否则每次网络抖动都会留下一个没关的事件循环。
                    try:
                        loop.close()
                    except Exception:
                        softlog.log_exception('main.Speaker._edge@3629', gap=60)
                        pass
                    try:
                        asyncio.set_event_loop(None)
                    except Exception:
                        softlog.log_exception('main.Speaker._edge@3633', gap=60)
                        pass
                try:
                    if os.path.getsize(part) > 1000:
                        # 先写 .part 再替换：半截文件不会被下一句当成有效缓存播出去。
                        os.replace(part, cached)
                        _tts_index_add(cached)
                        return cached
                except Exception:
                    softlog.log_exception('main.Speaker._edge@3641', gap=60)
                    pass
                try:
                    if os.path.exists(part):
                        os.remove(part)
                except Exception:
                    softlog.log_exception('main.Speaker._edge@3646', gap=60)
                    pass
                time.sleep(0.8)
            try:
                if os.path.exists(part):
                    os.remove(part)
            except Exception:
                softlog.log_exception('main.Speaker._edge@3652', gap=60)
                pass
            return None

        def _play_file(self, path):
            self._ensure_player()
            if self.player is None:
                # 没有可用音频设备时别把队列越堆越长：清空并复位，
                # 否则设备恢复后会把几分钟前的话一次性补播出来。
                with self._lock:
                    self._queue.clear()
                    self._playing = False
                return
            from PyQt5.QtMultimedia import QMediaContent
            self.player.setMedia(QMediaContent(QtCore.QUrl.fromLocalFile(path)))
            self.player.play()
            self._play_at = time.monotonic()
            self._arm_stall_guard()

    
    return Speaker
