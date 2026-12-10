# -*- coding: utf-8 -*-
"""PetWindow 的语音会话、唤醒与按键说话方法组（mixin）。

从 main.py 拆出；录音线程、语音状态与界面依赖由 build(globals()) 注入。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetVoiceMixin:
    def toggle_voice_chat(self):
        """右键"语音陪聊"：点一次开、再点一次关；开着的时候一直听着。"""
        if getattr(self, "voice_on", False):
            self.stop_voice_chat()
            return
        if self.wake_on:
            self._wake_stop()
        self.voice_on = True
        self.chat.voice_mode = True
        self.speaker.reset_offline()
        try:
            EarWorker.preload()
        except Exception:
            softlog.log_exception('main.PetWindow.toggle_voice_chat@12125', gap=60)
            pass
        self.bubble.show_text(prompt_one("voice_start"), self.tail_point(), 2600)
        self._listen_once()

    def stop_voice_chat(self):
        self.voice_on = False
        self.chat.voice_mode = False
        self.clear_status()
        self.bubble.show_text(prompt_one("voice_stop"), self.tail_point(), 2000)
        self._sync_wake()

    # ---- 语音唤醒：常驻听“小羽”，听到就接一句命令
    def _wake_debug(self, msg):
        if not os.environ.get("XIAOYU_WAKE_DEBUG"):
            return
        try:
            with open(os.path.join(tempfile.gettempdir(), "xiaoyu_wake_debug.log"),
                      "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
        except Exception:
            softlog.log_exception('main.PetWindow._wake_debug@12145', gap=60)
            pass

    def _sync_wake(self):
        want = (bool(CFG.get("voice_wake", False))
                and bool(CFG.get("consent_wake", False))
                and not getattr(self, "voice_on", False))
        self._wake_debug("sync want=%s wake_on=%s voice_on=%s loading=%s" % (
            want, getattr(self, "wake_on", None), getattr(self, "voice_on", None),
            getattr(self, "_wake_loading", False)))
        if want and not self.wake_on:
            if self._wake_loading:
                return
            # Vosk 模型加载可能几百毫秒，放后台线程，别卡住动画和点击。
            self._wake_loading = True
            threading.Thread(target=self._wake_preload_worker,
                             name="wake-preload", daemon=True).start()
        elif not want and self.wake_on:
            self._wake_stop()

    def _wake_preload_worker(self):
        try:
            ok = bool(EarWorker.preload())
        except Exception:
            ok = False
        try:
            self.wake_preloaded.emit(ok)
        except Exception:
            softlog.log_exception('main.PetWindow._wake_preload_worker@12170', gap=60)
            pass

    def _on_wake_preloaded(self, ok):
        self._wake_loading = False
        want = (bool(CFG.get("voice_wake", False))
                and bool(CFG.get("consent_wake", False))
                and not getattr(self, "voice_on", False))
        if not ok:
            if want:
                CFG["voice_wake"] = False
                save_cfg(CFG)
                self.bubble.show_text("语音唤醒要 Vosk 语音模型，我先关掉它。",
                                      self.tail_point(), 3000)
            STARTUP.mark("wake_preload_failed")
            self._wake_debug("preload failed, wake disabled")
            return
        STARTUP.mark("wake_ready")
        if not want or self.wake_on:
            return
        self.wake_on = True
        self._wake_await = False
        self._wake_await_until = 0.0
        self._wake_paused = False
        self.bubble.show_text("语音唤醒开啦，说「小羽」叫我～", self.tail_point(), 2400)
        self._wake_listen(250)
        self._wake_debug("started listen")

    def _wake_stop(self):
        self.wake_on = False
        self._wake_await = False
        self._wake_await_until = 0.0
        self._wake_pending = False
        self._wake_paused = False
        self.wake_ear = None

    def toggle_wake(self):
        if self.wake_on:
            self.wake_on = False
            CFG["voice_wake"] = False
            save_cfg(CFG)
            self._wake_stop()
            self.bubble.show_text("语音唤醒关掉啦。", self.tail_point(), 2000)
            return
        if getattr(self, "voice_on", False):
            self.stop_voice_chat()
        try:
            if not self.ask_privacy_consent("wake"):
                self.bubble.show_text("语音唤醒没有开启：需要你明确同意常驻麦克风。",
                                      self.tail_point(), 2600)
                return
        except Exception:
            softlog.log_exception("voice.ask_wake_consent", gap=60)
        CFG["voice_wake"] = True
        save_cfg(CFG)
        self._sync_wake()

    def _wake_listen(self, delay=0):
        if self._voice_muted():
            return
        if not self.wake_on or getattr(self, "voice_on", False) or self._wake_paused:
            return
        if self.wake_ear is not None and self.wake_ear.isRunning():
            return
        if self._wake_pending:
            return
        self._wake_pending = True
        QTimer.singleShot(max(0, int(delay)), self._wake_start_ear)

    def _wake_resume(self, delay=2600):
        if not self.wake_on:
            return
        self._wake_paused = False
        self._wake_listen(delay)

    def _wake_start_ear(self):
        self._wake_pending = False
        if self._voice_muted():
            return
        if not self.wake_on or getattr(self, "voice_on", False) or self._wake_paused:
            return
        if self.wake_ear is not None and self.wake_ear.isRunning():
            return
        ear = EarWorker(seconds=6.0, tag="语音唤醒", verbose=False)
        self.wake_ear = ear
        ear.heard.connect(self._on_wake_heard)
        ear.failed.connect(self._on_wake_fail)
        ear.finished.connect(lambda: self._wake_ear_finished(ear))
        ear.start()
        self._wake_debug("ear started")

    def _wake_ear_finished(self, ear):
        if self.wake_ear is ear:
            self.wake_ear = None
        if (self.wake_on and not self._wake_paused
                and not getattr(self, "voice_on", False)):
            self._wake_listen(250)

    def _on_wake_heard(self, text):
        self._wake_debug("heard %r" % (text,))
        if not self.wake_on or getattr(self, "voice_on", False):
            return
        norm = "".join(str(text or "").split()).strip("，,。.!！?？、；;：:")
        log_action("语音唤醒", "唤醒监听识别", "“%s”" % norm[:60], "ok")
        wake_at = -1
        wake_len = 0
        for w in ("小羽小羽", "嘿小羽", "小羽", "小雨", "小宇", "小玉"):
            i = norm.find(w)
            if i >= 0:
                wake_at, wake_len = i, len(w)
                break
        if wake_at < 0:
            if (self._wake_await and time.time() <= self._wake_await_until
                    and norm):
                self._wake_await = False
                self._wake_await_until = 0.0
                self._wake_go(norm)
                return
            if self._wake_await and time.time() > self._wake_await_until:
                self._wake_await = False
                self._wake_await_until = 0.0
            # 不用先叫“小羽”，直接喊领域口令也能展开/收起/换景
            try:
                if domain.parse_command(norm) is not None:
                    self._wake_go(norm)
                    return
            except Exception:
                softlog.log_exception('main.PetWindow._on_wake_heard@12287', gap=60)
                pass
            self._wake_listen(700)
            return
        cmd = norm[wake_at + wake_len:].strip("，,。.!！?？、；;：:")
        if wake_at >= 0:
            log_action("语音唤醒", "命中唤醒词",
                       ("“%s” → 命令：“%s”" % (w, cmd)) if cmd else ("只喊了“%s”" % w), "ok")
            diary_add("唤醒", norm[:60])
        if not cmd or cmd in ("在吗", "在不在", "你好", "在么"):
            self._wake_await = True
            self._wake_await_until = time.time() + 12.0
            self._wake_paused = True
            self.bubble.show_text("我在～", self.tail_point(), 1800, speak=False)
            try:
                self.tray.showMessage(PET_NAME, "我在～", QSystemTrayIcon.Information, 2000)
            except Exception:
                softlog.log_exception('main.PetWindow._on_wake_heard@12303', gap=60)
                pass
            try:
                self.speaker.say("我在", interrupt=True)
            except Exception:
                softlog.log_exception('main.PetWindow._on_wake_heard@12307', gap=60)
                pass
            QTimer.singleShot(3000, lambda: self._wake_resume(0))
            return
        self._wake_go(cmd)

    def _wake_fail(self, msg):
        self._wake_debug("fail %r" % (msg,))
        if not self.wake_on:
            return
        if msg.startswith("麦克风打不开"):
            log_action("语音唤醒", "麦克风打不开，已关闭唤醒", msg, "failed")
            CFG["voice_wake"] = False
            save_cfg(CFG)
            self._wake_stop()
            self.bubble.show_text("麦克风打不开，语音唤醒先关了。", self.tail_point(), 3000)
            return
        # “没听到/没听清”不刷屏，安静地继续听下一句
        self._wake_listen(600)

    _on_wake_fail = _wake_fail

    def _wake_go(self, cmd):
        begin_flow("wake", 60)
        log_action("语音唤醒", "触发 · 唤醒命令", "“%s”" % str(cmd)[:120], "ok")
        log_action("语音唤醒", "处理 · 交给聊天", "进入语音陪聊链路", "ok")
        self._wake_await = False
        self._wake_await_until = 0.0
        self._wake_paused = True
        if self.sleeping:
            self.wake_from_sleep("voice", quiet=True)
        if self.face in ("sleep", "cling"):
            self.cur = "idle"
            self.set_face("wave", fade=0.2)
        self.bubble.show_text("“%s”" % cmd, self.tail_point(), 2000)
        try:
            handled = self.chat.ask(cmd)
        except Exception:
            handled = None
            self._wake_resume(2600)
        # ask() 命中本地口令时会同步返回；没命中则等 reply_out 收尾后再开麦
        if handled is not None:
            self._wake_resume(2600)

    def voice_mute_left(self):
        return self.voice_mute.left()

    def _voice_muted(self):
        return self.voice_mute_left() > 0

    def voice_mute_minutes(self, minutes=5, from_chat=False):
        """临时闭麦：语音唤醒/陪聊暂停，N 分钟后自动恢复。"""
        minutes = max(1, int(minutes or 5))
        self.voice_mute.start(minutes, getattr(self, "voice_on", False))
        try:
            if getattr(self, "voice_on", False):
                self.stop_voice_chat()
        except Exception:
            softlog.log_exception('main.PetWindow.voice_mute_minutes@12364', gap=60)
            pass
        try:
            if getattr(self, "wake_ear", None) is not None:
                self.wake_ear.stop()
        except Exception:
            softlog.log_exception('main.PetWindow.voice_mute_minutes@12369', gap=60)
            pass
        self.show_status("闭麦 %d 分钟" % minutes)
        self.bubble.show_text("好，我先闭麦 %d 分钟；要说话直接打字叫我。" % minutes,
                              self.tail_point(), 2600)
        log_action("语音", "隐私 · 临时闭麦", "%d 分钟" % minutes, "ok")
        QTimer.singleShot(minutes * 60 * 1000, self._voice_unmute)

    def _voice_unmute(self):
        if self.voice_mute.muted():
            return
        was_voice_on = self.voice_mute.clear()
        self.clear_status()
        if was_voice_on and not getattr(self, "voice_on", False):
            try:
                self.toggle_voice_chat()
            except Exception:
                softlog.log_exception('main.PetWindow._voice_unmute@12385', gap=60)
                pass
        self.bubble.show_text("闭麦结束，我又能听见啦。", self.tail_point(), 2200)

    def ptt_start(self):
        """按住说话：不依赖语音陪聊常驻开关，单独录一句。"""
        if self._voice_muted():
            self.bubble.show_text("现在在闭麦，先点“取消静音”或等几分钟。",
                                  self.tail_point(), 2400)
            return
        if getattr(self, "ptt_ear", None) is not None and self.ptt_ear.isRunning():
            return
        ear = EarWorker(seconds=30.0, tag="按住说话")
        self.ptt_ear = ear
        self._ptt_cancel = False
        ear.heard.connect(self._on_ptt_heard)
        ear.failed.connect(self._on_ptt_fail)
        ear.finished.connect(self._on_ptt_finished)
        ear.start()
        self.show_status("我在听你说…")

    def ptt_stop(self):
        ear = getattr(self, "ptt_ear", None)
        if ear is not None and ear.isRunning():
            ear.stop()

    def ptt_cancel(self):
        self._ptt_cancel = True
        ear = getattr(self, "ptt_ear", None)
        if ear is not None:
            try:
                ear.stop()
            except Exception:
                softlog.log_exception('main.PetWindow.ptt_cancel@12417', gap=60)
                pass
        self.clear_status()
        self.bubble.show_text("这次不听啦。", self.tail_point(), 1800)

    def _on_ptt_heard(self, text):
        self.clear_status()
        if getattr(self, "_ptt_cancel", False):
            return
        self.bubble.show_text("“%s”" % text, self.tail_point(), 2400)
        try:
            self.chat.ask(text)
        except Exception:
            softlog.log_exception('main.PetWindow._on_ptt_heard@12429', gap=60)
            pass

    def _on_ptt_fail(self, msg):
        self.clear_status()
        if getattr(self, "_ptt_cancel", False):
            return
        self.bubble.show_text(msg, self.tail_point(), 2400)

    def _on_ptt_finished(self, ear):
        if getattr(self, "ptt_ear", None) is ear:
            self.ptt_ear = None
        self.clear_status()

    def _listen_once(self):
        if not getattr(self, "voice_on", False):
            return
        if self._voice_muted():
            return
        if getattr(self, "ear", None) and self.ear.isRunning():
            return
        if self.face in ("sleep", "cling"):
            self.cur = "idle"
            self.set_face("wave", fade=0.2)
        self.ear = EarWorker(tag="语音陪聊")
        self.ear.state.connect(self._on_ear_state)
        self.ear.heard.connect(self._on_heard)
        self.ear.failed.connect(self._on_heard_fail)
        self.ear.start()

    def _on_ear_state(self, s):
        if not getattr(self, "voice_on", False):
            return
        if s.startswith("录音"):
            self.show_status("我在听你说…")
        elif s.startswith("识别"):
            self.show_status("听到了，正在整理…")
        else:
            self.bubble.show_text("…%s" % s, self.tail_point(), 1600)

    def _voice_again(self, delay=1500):
        if getattr(self, "voice_on", False):
            QTimer.singleShot(delay, self._listen_once)

    def _on_heard(self, text):
        if not getattr(self, "voice_on", False):
            return
        if self.sleeping:
            self.wake_from_sleep("voice", quiet=True)
        self.bubble.show_text("“%s”" % text, self.tail_point(), 2600)
        self.chat.ask(text)
        self.sleeping = False
        self.deep_sleep = False
        self._voice_again(1800)

    def _on_heard_fail(self, msg):
        if not getattr(self, "voice_on", False):
            return
        self.clear_status()
        self.bubble.show_text(msg, self.tail_point(), 2400)
        if msg.startswith("麦克风打不开"):
            self.voice_on = False
            self.chat.voice_mode = False
            return
        self._voice_again(1200)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetVoiceMixin
