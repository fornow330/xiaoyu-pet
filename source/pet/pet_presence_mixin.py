# -*- coding: utf-8 -*-
"""PetWindow 的屏幕陪伴方法组（mixin）。

从 main.py 拆出；OCR 线程、话术与日志函数由 build(globals()) 注入。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetPresenceMixin:

    def _sync_presence(self):
        if getattr(self, "_quitting", False):
            return
        if (self._presence_retired or _rapidocr is None
                or not CFG.get("ocr_on", False)
                or not CFG.get("consent_ocr", False)
                or not self.isVisible()):
            self._stop_presence()
            return
        if self._presence is not None:
            return
        try:
            try:
                _interval = int(float(CFG.get("ocr_interval", 90)))
            except Exception:
                _interval = 90
            _interval = max(20, min(1800, _interval))     # 太小会疯狂截图，太大等于关掉
            self._presence = presence.PresenceWorker(interval=_interval)
            self._presence.context.connect(self._on_presence_context)
            self._presence.start()
        except Exception:
            self._presence = None

    def _stop_presence(self, wait_ms=0, force=False):
        """请求停止但不阻塞 UI；线程没退就先放进 retired，退完再 deleteLater。"""
        worker = self._presence
        self._presence = None
        if worker is None:
            return
        try:
            still_running = worker.stop(wait_ms=wait_ms, force=force)
        except Exception:
            still_running = False
        if still_running:
            self._presence_retired.append(worker)
            try:
                worker.finished.connect(
                    lambda w=worker: self._on_presence_retired(w))
            except Exception:
                softlog.log_exception('main.PetWindow._stop_presence@7616', gap=60)
                pass
            # 线程可能刚好在 stop() 返回和 connect 之间结束，补一次收尾，避免漏信号
            try:
                if not worker.isRunning():
                    self._on_presence_retired(worker)
            except Exception:
                softlog.log_exception('main.PetWindow._stop_presence@7622', gap=60)
                pass
            return
        try:
            worker.deleteLater()
        except Exception:
            softlog.log_exception('main.PetWindow._stop_presence@7627', gap=60)
            pass

    def _on_presence_retired(self, worker):
        removed = False
        try:
            if worker in self._presence_retired:
                self._presence_retired.remove(worker)
                removed = True
        except Exception:
            softlog.log_exception('main.PetWindow._on_presence_retired@7636', gap=60)
            pass
        if removed:
            try:
                worker.deleteLater()
            except Exception:
                softlog.log_exception('main.PetWindow._on_presence_retired@7641', gap=60)
                pass
        if not getattr(self, "_quitting", False):
            QTimer.singleShot(0, self._sync_presence)

    def _stop_retired_presence(self):
        for worker in list(getattr(self, "_presence_retired", [])):
            try:
                worker.stop(wait_ms=2000, force=True)
            except Exception:
                softlog.log_exception('main.PetWindow._stop_retired_presence@7650', gap=60)
                pass
            try:
                worker.deleteLater()
            except Exception:
                softlog.log_exception('main.PetWindow._stop_retired_presence@7654', gap=60)
                pass
        try:
            self._presence_retired.clear()
        except Exception:
            softlog.log_exception('main.PetWindow._stop_retired_presence@7658', gap=60)
            pass

    def _start_presence_reply(self, title, text, recent, gap):
        old = getattr(self, "_presence_worker", None)
        if old is not None:
            try:
                if old.isRunning():
                    return False      # 上一句还在生成，别覆盖仍在运行的 QThread
            except Exception:
                softlog.log_exception('main.PetWindow._start_presence_reply@7667', gap=60)
                pass
        try:
            worker = PresenceReplyWorker(title, text, recent)
            worker.done.connect(
                lambda t: self._say_presence_line(t, gap, LLM=True))
            worker.finished.connect(
                lambda w=worker: self._on_presence_reply_finished(w))
            self._presence_worker = worker
            worker.start()
            return True
        except Exception:
            return False

    def _on_presence_reply_finished(self, worker):
        if getattr(self, "_presence_worker", None) is worker:
            self._presence_worker = None
        try:
            worker.deleteLater()
        except Exception:
            softlog.log_exception('main.PetWindow._on_presence_reply_finished@7686', gap=60)
            pass

    def _stop_presence_reply(self):
        worker = getattr(self, "_presence_worker", None)
        self._presence_worker = None
        if worker is None:
            return
        try:
            if worker.isRunning():
                stop = getattr(worker, "request_stop", None)
                if callable(stop):
                    stop()
                worker.wait(600)
                if worker.isRunning():
                    worker.terminate()
                    worker.wait(600)
        except Exception:
            softlog.log_exception('main.PetWindow._stop_presence_reply@7698', gap=60)
            pass
        try:
            worker.deleteLater()
        except Exception:
            softlog.log_exception('main.PetWindow._stop_presence_reply@7702', gap=60)
            pass

    def _stop_text_workers(self):
        """退出时收掉生活片段/前台话术/日记这类一次性文本线程。"""
        for name in ("_presence_line_worker", "_life_worker", "diary_worker",
                     "_delegate_worker"):
            worker = getattr(self, name, None)
            if worker is None:
                continue
            try:
                if worker.isRunning():
                    # 先礼貌请它别再发信号，等不到再 terminate 兜底
                    stop = getattr(worker, "request_stop", None)
                    if callable(stop):
                        stop()
                    worker.wait(500)
                if worker.isRunning():
                    worker.terminate()
                    worker.wait(400)
            except Exception:
                softlog.log_exception('main.PetWindow._stop_text_workers@7718', gap=60)
                pass
            try:
                worker.deleteLater()
            except Exception:
                softlog.log_exception('main.PetWindow._stop_text_workers@7722', gap=60)
                pass
            try:
                setattr(self, name, None)
            except Exception:
                softlog.log_exception('main.PetWindow._stop_text_workers@7726', gap=60)
                pass

    def _on_presence_context(self, data):
        if (not CFG.get("ocr_on", False) or not CFG.get("consent_ocr", False)
                or self.sleeping or self.domain_on
                or getattr(self, "focus_on", False)
                or getattr(self, "_dnd_reason", "")
                or not self.isVisible()):
            return
        if self.bubble.isVisible():
            return
        now = time.time()
        if now < self._presence_say_at:
            return
        title = str(data.get("title", ""))
        text = str(data.get("text", ""))
        key = (title + "|" + text[:120]).strip()
        self._presence_last_title = title
        gap = random.uniform(90, 150)
        recent = (list(getattr(self, "_presence_history", []))
                  + list(getattr(self, "_presence_recent", []))
                  + said_recent(8))[-20:]
        # 同一屏内容又来一次：优先从固定句里挑一句最近没说的，固定句用尽再让模型换角度
        if key and key == getattr(self, "_presence_key", ""):
            self._presence_say_at = now + gap
            line = presence.topic_reply(title, text, avoid=recent)
            if line and not line_said(line, 0.72):
                begin_flow("ocr", 15)
                log_action("前台感知", "触发 · 同一画面换固定句",
                           "窗口=“%s” · “%s”" % (title[:40], line[:40]), "ok")
                self._say_presence_line(line, gap)
                return
            begin_flow("ocr", 15)
            log_action("前台感知", "触发 · 同一画面再识别",
                       "窗口=“%s” · 固定句已用尽，换种说法" % title[:60], "ok")
            self._start_presence_reply(title, text, recent, gap)
            return
        line = presence.topic_reply(title, text, avoid=recent)
        if not line:
            return
        self._presence_say_at = now + gap
        self._presence_key = key
        if line_said(line, 0.72):
            # 这个话题的固定句最近都说过了：让模型现写一句，别原地复读
            log_action("前台感知", "触发 · 话题句用尽换新说法",
                       "窗口=“%s” · 旧句=“%s”" % (title[:40], line[:40]), "ok")
            self._start_presence_reply(title, text, recent, gap)
            return
        begin_flow("ocr", 15)
        log_action("前台感知", "触发 · OCR到窗口",
                   "窗口=“%s” · 文字 %d 字 · 匹配到话题" % (title[:60], len(text)), "ok")
        # 规则句先交给内置小模型换个说法，4 秒没回来就直接说规则句
        self._presence_line_token = int(getattr(self, "_presence_line_token", 0)) + 1
        token = self._presence_line_token
        self._presence_line_gap = gap
        old = getattr(self, "_presence_line_worker", None)
        if not (old is not None and old.isRunning()):
            self._presence_line_worker = LifeLineWorker(token, line, avoid=recent)
            self._presence_line_worker.done.connect(
                lambda tok, s: self._presence_line_ready(tok, s, gap))
            self._presence_line_worker.start()
        QTimer.singleShot(4000, lambda: self._presence_line_ready(token, line, gap))

    def _presence_line_ready(self, token, line, gap):
        if token != getattr(self, "_presence_line_token", 0):
            return
        if token == getattr(self, "_presence_line_shown_token", 0):
            return
        self._presence_line_shown_token = token
        self._say_presence_line(line, gap)

    def _say_presence_line(self, line, gap, LLM=False):
        title = getattr(self, "_presence_last_title", "")
        line = clean_presence_line(line, title)
        recent = (list(getattr(self, "_presence_history", []))
                  + list(getattr(self, "_presence_recent", []))
                  + said_recent(8))[-20:]
        if not line:
            line = clean_presence_line(
                presence.topic_reply(title, "", avoid=recent) or "", title)
        if not line or line in recent[-3:] or line_said(line, 0.75):
            pool = ["你还在忙这个呀，我陪着你。", "盯着这页好一会儿了，眼睛歇一下。",
                    "慢慢来，我不催你。", "这一屏我看过了，换个角度陪你。",
                    "这事不急，先喘口气。", "我先不吵你，需要我就叫一声。",
                    "看累了就靠一会儿，我在。", "你把事情做完，我负责陪着。",
                    "我在这儿呢，别急。", "忙完这段就起身走两步。",
                    "今天也辛苦你了。", "有我在旁边，慢慢来。",
                    "不用一直盯着屏幕，抬眼看看我。", "手边有水吗？喝一口再继续。",
                    "这一小段做完就伸个懒腰。", "我不走，你安心忙。",
                    "屏幕再亮，也记得眨眨眼。", "你专注的样子，我记着呢。",
                    "有进展就跟我说一声。", "卡住的话，先离开两分钟。",
                    "我数着时间，等你忙完。", "别把肩一直扛着，放松点。",
                    "这会儿不用赶，稳一点。", "忙完记得吃点东西。"]
            line = pick_unsaid(pool, avoid=recent) or random.choice(pool)
        self._presence_history = (list(getattr(self, "_presence_history", [])) + [line])[-30:]
        CFG["presence_history"] = self._presence_history
        try:
            save_cfg(CFG)
        except Exception:
            softlog.log_exception('main.PetWindow._say_presence_line', gap=60)
            pass
        recent.append(line)
        self._presence_recent = recent[-8:]
        self._presence_say_at = max(getattr(self, "_presence_say_at", 0),
                                    time.time()) + (gap if not LLM else 0)
        log_action("前台感知", "处理 · 生成陪伴话术",
                   "话术=“%s” · %s" % (line[:100], "大模型" if LLM else "规则"), "ok")
        self.bubble.show_text(line, self.tail_point(), 4200)



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetPresenceMixin
