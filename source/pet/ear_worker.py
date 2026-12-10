# -*- coding: utf-8 -*-
"""语音识别线程：离线 Vosk 录音、边录边识别、静音断句。

从 main.py 拆出；模型目录与日志函数由 build(globals()) 注入。
"""
from __future__ import annotations

import json
import os
import time

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class EarWorker(QThread):
    """录一句人声，再转成文字：全程走离线 Vosk 中文模型，不联网、不拉 PowerShell。"""

    heard = pyqtSignal(str)
    failed = pyqtSignal(str)
    state = pyqtSignal(str)
    level = pyqtSignal(int)
    SILENCE_SEC = 0.45

    def __init__(self, seconds=8.0, tag="语音陪聊", verbose=True):
        super().__init__()
        self.seconds = seconds
        self.tag = tag
        self.verbose = verbose
        self.last_latency = 0.0
        self._stop = False

    def stop(self):
        """松开“按住说话”或点取消：尽量马上停止录音。"""
        self._stop = True

    @staticmethod
    def _model():
        if not os.path.isdir(MODEL_DIR):
            return None
        # models\ 下现在还有 llm\ 这类非 Vosk 目录；Vosk 模型一定有 am\ 子目录，
        # 不能直接取排序后的第一个目录，否则会把 llm\ 当成语音模型加载失败。
        model_dirs = []
        for n in sorted(os.listdir(MODEL_DIR)):
            p = os.path.join(MODEL_DIR, n)
            if os.path.isdir(os.path.join(p, "am")):
                model_dirs.append(p)
        if not model_dirs:
            return None
        try:
            import vosk
        except Exception:
            return None
        return _load_vosk_model(vosk, _ascii_model_dir(model_dirs[0]))

    @classmethod
    def preload(cls):
        """开启语音陪聊时先热身，别把首次加载的 0.3 秒算进第一句话。"""
        try:
            return cls._model() is not None
        except Exception:
            return False

    @staticmethod
    def _recognizer():
        try:
            model = EarWorker._model()
            if model is None:
                return None
            import vosk
            return vosk.KaldiRecognizer(model, 16000)
        except Exception:
            return None

    @staticmethod
    def _pcm_level(data):
        return audio_level.pcm_level(data)

    @staticmethod
    def _vad_threshold(levels):
        return audio_level.vad_threshold(levels)

    @staticmethod
    def _feed(rec, data):
        if rec is None:
            return ""
        try:
            if rec.AcceptWaveform(data):
                return json.loads(rec.Result()).get("text", "").replace(" ", "")
        except Exception:
            softlog.log_exception('main.EarWorker._feed@4111', gap=60)
            pass
        return ""

    # ---- 录音：边录边识别；说完一句（0.55 秒静音）就带着结果结束
    def _record(self):
        import pyaudio
        rate, chunk = 16000, 800
        pa = pyaudio.PyAudio()
        try:
            st = pa.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True,
                         frames_per_buffer=chunk)
        except Exception:
            # 麦克风被占用/采样率不支持时 open 会抛错；不在这里 terminate，
            # 每次失败都会漏掉一个 PyAudio 实例和底层 PortAudio 句柄。
            try:
                pa.terminate()
            except Exception:
                softlog.log_exception('main.EarWorker._record.open', gap=60)
            raise
        rec = self._recognizer()
        frames, spoken, silence, t0 = [], False, 0.0, time.time()
        last_voice_t = t0
        text = ""
        noise = []
        threshold = 120.0
        decoding = False
        preroll = []      # 说话前留 0.5 秒，别把第一个字切掉
        last_lv_t = 0.0
        try:
            while time.time() - t0 < self.seconds + 4:
                if self._stop:
                    break
                data = st.read(chunk, exception_on_overflow=False)
                frames.append(data)
                level = self._pcm_level(data)
                if time.time() - last_lv_t > 0.15:
                    last_lv_t = time.time()
                    try:
                        self.level.emit(min(100, int(level / 5.0)))
                    except Exception:
                        softlog.log_exception('main.EarWorker._record@4142', gap=60)
                        pass
                if level < 140.0 and not spoken and len(noise) < 6:
                    noise.append(level)
                    if len(noise) == 6:
                        threshold = self._vad_threshold(noise)
                if level > threshold:
                    if not spoken:
                        # 只在真正有人说话时才喂给识别器：常驻监听时 CPU 能降一大截
                        decoding = True
                        for pd in preroll:
                            seg = self._feed(rec, pd)
                            if seg:
                                text += seg
                        preroll = []
                    spoken = True
                    silence = 0.0
                    last_voice_t = time.time()
                elif spoken:
                    silence += chunk / float(rate)
                if decoding:
                    seg = self._feed(rec, data)
                    if seg:
                        text += seg
                else:
                    preroll.append(data)
                    if len(preroll) > 10:      # 800*10 = 0.5 秒
                        preroll.pop(0)
                if spoken and silence > self.SILENCE_SEC:
                    break
                if not spoken and time.time() - t0 > self.seconds:
                    break
        finally:
            st.stop_stream()
            st.close()
            pa.terminate()
        if rec is not None:
            try:
                text += json.loads(rec.FinalResult()).get("text", "").replace(" ", "")
            except Exception:
                softlog.log_exception('main.EarWorker._record@4181', gap=60)
                pass
        if spoken:
            self.last_latency = time.time() - last_voice_t
        return b"".join(frames), spoken, text.strip()

    def run(self):
        t0 = time.time()
        if self.verbose:
            log_action(self.tag, "开始识别", "最长 %.0f 秒" % self.seconds, "ok")
        try:
            if self._model() is None:
                if self.verbose:
                    log_action(self.tag, "语音模型未加载", "Vosk 模型目录里没找到可用模型", "failed")
                self.failed.emit("语音模型没有加载成功")
                return
            self.state.emit("录音中（边听边识别）")
            raw, spoken, text = self._record()
            if self._stop and not text.strip():
                return
        except Exception as e:
            if self.verbose:
                log_action(self.tag, "麦克风打开失败", type(e).__name__ + ": " + str(e)[:120], "failed")
            self.failed.emit("麦克风打不开：" + type(e).__name__)
            return
        if not spoken or not raw:
            if self.verbose:
                log_action(self.tag, "没听到人声",
                           "音频 %.1fKB / 耗时 %.2fs" % (len(raw) / 1024.0, time.time() - t0), "quiet")
            self.failed.emit("没听到你说什么")
            return
        if not text:
            if self.verbose:
                log_action(self.tag, "识别为空",
                           "音频 %.1fKB / 耗时 %.2fs / 静音 %.2fs" % (
                               len(raw) / 1024.0, time.time() - t0, self.last_latency), "quiet")
            self.failed.emit("没听清，再说一次？")
            return
        if self.verbose:
            log_action(self.tag, "识别成功",
                       "“%s” · %d 字 · 音频 %.1fKB · 时长 %.2fs" % (
                           text, len(text), len(raw) / 1024.0, time.time() - t0), "ok")
        self.heard.emit(text)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return EarWorker
