# -*- coding: utf-8 -*-
"""提示词窗口与头顶浮层：PromptDialog / SpeechBubble / StickerPopup。

从 main.py 拆出；配置、气泡节流、朗读与日志仍由 build(globals()) 注入。
"""
from __future__ import annotations

import datetime
import json
import time
import urllib.error
import urllib.request

from PyQt5 import QtGui, QtWidgets
from PyQt5.QtCore import QPoint, QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPixmap
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit,
                             QPushButton, QScrollArea, QVBoxLayout, QWidget)

import softlog
from ui_kit import STYLE_SET, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
class PromptDialog(QDialog):
    """改她说话用的提示词：每条一个多行框，一行一句随机挑；改完立刻生效。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 提示词")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(520, 700, pet))
        self.editors = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)

        top = QHBoxLayout()
        info = QLabel("一行一句，用到时随机挑一句；改完<b>立刻生效</b>，不用点保存。")
        info.setWordWrap(True)
        info.setStyleSheet("color:#8b7663;font-size:11px;")
        top.addWidget(info, 1)
        btn_reset = QPushButton("重置默认")
        btn_reset.setToolTip("把所有提示词恢复成出厂默认")
        btn_reset.clicked.connect(self.reset_defaults)
        top.addWidget(btn_reset)
        outer.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(6)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        for gkey, gname, items in PROMPT_SPECS:
            lb = QLabel(gname)
            lb.setStyleSheet("color:#b06a52;font-weight:600;margin-top:12px;font-size:13px;")
            v.addWidget(lb)
            for key, label, _lines in items:
                v.addWidget(QLabel(label))
                ed = QPlainTextEdit()
                ed.setPlainText("\n".join(prompt_lines(key)))
                ed.setFixedHeight(58)
                ed.setTabChangesFocus(True)
                ed.textChanged.connect(self._later)
                v.addWidget(ed)
                self.editors[key] = ed
        v.addStretch(1)

        row = QHBoxLayout()
        self.lb_state = QLabel("")
        self.lb_state.setStyleSheet("color:#9a8471;font-size:11px;")
        row.addWidget(self.lb_state, 1)
        outer.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self._save_now)

        # 点外面就关（这里改完即时保存，不用问）
        attach_outside_close(self)

    # 点窗口外面就关（跟聊天窗、设置窗一致）
    def showEvent(self, ev):
        self._shown_at = time.time()
        attach_outside_close(self)      # 上一轮弹窗全关后监视器会停，这次要重新装上
        super().showEvent(ev)

    def request_outside_close(self):
        if outside_close_common(self):
            self.close()

    def closeEvent(self, ev):
        # 关掉前把还没落盘的改动立刻存掉
        self._timer.stop()
        try:
            self._save_now()
        except Exception:
            softlog.log_exception('main.PromptDialog.closeEvent@5928', gap=60)
            pass
        super().closeEvent(ev)

    # 输入时防抖，停下来 0.7 秒就落盘
    def _later(self):
        self._timer.start()

    def _collect(self):
        out = {}
        for key, ed in self.editors.items():
            lines = [s.strip() for s in ed.toPlainText().splitlines()]
            lines = [s for s in lines if s]
            if lines != DEFAULT_PROMPTS.get(key):
                out[key] = lines
        return out

    def _save_now(self):
        CFG["prompts"] = self._collect()
        save_cfg(CFG)
        n = len(CFG["prompts"])
        self.lb_state.setText("已生效：%d 条自定义，其余用默认" % n if n else "全部使用默认提示词")

    def reset_defaults(self):
        for key, ed in self.editors.items():
            ed.blockSignals(True)
            ed.setPlainText("\n".join(DEFAULT_PROMPTS[key]))
            ed.blockSignals(False)
        CFG["prompts"] = {}
        save_cfg(CFG)
        self.lb_state.setText("已全部恢复默认")


def force_topmost(win):
    """把窗口重新钉到最顶层：普通 raise_() 压不住同为置顶的豆包/浏览器窗口。"""
    try:
        import ctypes
        hwnd = int(win.winId())
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0,
                                          0x0001 | 0x0002 | 0x0010)  # NOSIZE|NOMOVE|NOACTIVATE
    except Exception:
        softlog.log_exception('main.force_topmost@5968', gap=60)
        pass


class SpeechBubble(QWidget):
    """提醒气泡：圆角、半透明、靠桌宠显示，几秒后自动消失。"""

    def __init__(self, pet=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.pet = pet
        self.text = ""
        self.tail = QPoint(0, 0)
        self.status = False
        self.resize(240, 80)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._next_or_hide)
        self.queue = []
        self._shown_at = 0.0
        self._last_display_at = 0.0
        self._cool = QTimer(self)
        self._cool.setSingleShot(True)
        self._cool.timeout.connect(self._show_deferred)
        self._deferred = None
        # 字体和量字器只建一次：以前每次重画都 new 一个 QFont/QFontMetrics，
        # 字体引擎跟着装修建句柄，长时间挂机光气泡就攒出一堆 GDI 对象。
        self._font = QFont("Microsoft YaHei", 13)
        self._fm = QtGui.QFontMetrics(self._font)

    @staticmethod
    def _quiet_now():
        """免打扰时段：只拦“随口一说”，聊天回复和提醒不拦，免得把用户的话吃掉。"""
        try:
            if not CFG.get("quiet_on", True):
                return False
            now = datetime.datetime.now().time()
            a = str(CFG.get("quiet_start") or "").strip()
            b = str(CFG.get("quiet_end") or "").strip()
            if not (a and b):
                return False
            def _hm(value):
                """只认 0-23:0-59；用户手填 \"9\"、\"24:00\" 时不能静默关掉免打扰。"""
                nums = [int(x) for x in value.replace("：", ":").split(":") if x.strip()]
                if len(nums) != 2:
                    raise ValueError(value)
                hh, mm = nums
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    raise ValueError(value)
                return hh, mm
            ah, am = _hm(a)
            bh, bm = _hm(b)
            start, end = datetime.time(ah, am), datetime.time(bh, bm)
            if start <= end:
                return start <= now < end
            return now >= start or now < end
        except Exception:
            return False

    def _show_deferred(self):
        item = self._deferred
        self._deferred = None
        if not item:
            return
        priority, text, tail, ms, speak, source = item[:6]
        self.show_text(text, tail, ms=ms, speak=speak, source=source, priority=priority)

    def _expired(self, item):
        """队列项是否已经过期（低优先级才判，提醒类不丢）。"""
        try:
            if len(item) >= 7 and item[6]:
                pri = int(item[0]) if len(item) >= 6 else 0
                if pri >= 2:
                    return False
                return (time.monotonic() - float(item[6])) > max(
                    12.0, float(self._as_ms(item[3])) / 1000.0 + 6.0)
        except Exception:
            return False
        return False

    def _purge_queue(self):
        """入队前先把已经没意义的旧话清掉，免得它们占着位置拖慢新话。"""
        keep = [it for it in self.queue if not self._expired(it)]
        if len(keep) != len(self.queue):
            log_action("气泡", "清掉过期队列", "丢了 %d 条" % (len(self.queue) - len(keep)), "quiet")
        self.queue = keep

    def _next_or_hide(self):
        """气泡到时：队列里还有就接着显示，没有才真正收起。

        队列项是 (优先级, 文本, 尾尖, 时长, 朗读, 来源, 入队时刻)，高优先级插队，
        同文案在队列里只保留一条，避免连点按钮时同一句刷屏。
        普通话在队列里等太久就作废——攒了七八条时排到后面的早就过期了，
        还照原样念出来只会让人莫名其妙；提醒（pri>=2）不改，宁可晚一点也不丢。
        """
        while self.queue:
            item = self.queue.pop(0)
            if len(item) >= 6:
                _pri, text, tail, ms, speak, source = item[:6]
            else:
                _pri, text, tail, ms, speak, source = 0, item[0], item[1], item[2], item[3], item[4]
            ts = item[6] if len(item) >= 7 else 0.0
            try:
                age = time.monotonic() - float(ts) if ts else 0.0
                limit = max(12.0, float(self._as_ms(ms)) / 1000.0 + 6.0)
            except Exception:
                age, limit = 0.0, 12.0
            if ts and _pri < 2 and age > limit:
                log_action("气泡", "过时丢弃", "“%s” · 排了 %.1f 秒" % (str(text)[:60], age), "quiet")
                continue
            self._display(text, tail, ms, speak, source)
            return
        self.hide()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        body_h = self.height() if self.status else max(20, self.height() - 10)
        path = QtGui.QPainterPath()
        path.addRoundedRect(2, 2, self.width() - 4, body_h - 4, 14, 14)
        if self.status:
            fill = QColor(255, 245, 239, 242)
            border = QColor(238, 188, 165, 190)
        else:
            fill = QColor(255, 252, 248, 245)
            border = QColor(214, 178, 154, 170)
        p.fillPath(path, fill)
        p.setPen(QtGui.QPen(border, 1))
        p.drawPath(path)
        # 气泡下方的小尖角，指住人物头顶，视觉上不再像浮在旁边
        if not self.status:
            tri = QtGui.QPainterPath()
            cx = self.width() // 2
            tri.moveTo(cx - 9, body_h - 2)
            tri.lineTo(cx + 9, body_h - 2)
            tri.lineTo(cx, self.height() - 1)
            tri.closeSubpath()
            p.fillPath(tri, fill)
        p.setPen(QColor(90, 70, 50))
        p.setFont(self._font)
        p.drawText(QRect(14, 8, self.width() - 28, body_h - 16),
                   Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, self.text)

    def _place(self, tail: QPoint):
        """气泡统一用 Qt 逻辑坐标定位：尾尖来自桌宠窗口，屏幕范围也取 Qt 可用区，
        不再把 GetDpiForSystem 的物理像素混进来；桌宠拖动时重新调用就能跟着走。"""
        g = geo_at(tail)
        w, h = self.width(), self.height()
        if self.status:
            y = tail.y() - h - 8
        else:
            try:
                pet_h = self.pet.height() if self.pet is not None else 300
            except Exception:
                pet_h = 300
            y = tail.y() - h + max(10, int(pet_h * 0.13))
        x = tail.x() - w // 2
        x = max(g.left() + 6, min(x, g.right() - w - 6))
        y = max(g.top() + 6, min(y, g.bottom() - h - 6))
        self.move(x, y)

    def follow(self, tail: QPoint):
        """桌宠移动/缩放后，已经显示的气泡跟着头顶走，不会留在原地。"""
        if self.isVisible():
            self._place(tail)

    def extend(self, ms):
        """语音回显命中正在显示的气泡时，把停留时间续到足够覆盖朗读。"""
        if self.isVisible() and self.text:
            self.timer.start(max(1200, self._as_ms(ms)))

    @staticmethod
    def _as_ms(ms, default=6000):
        """气泡时长/优先级来自说话流程，可能是字符串或空值，不能直接 int。"""
        try:
            return int(min(600000, max(0, int(float(ms)))))
        except Exception:
            return default

    def show_text(self, text, tail: QPoint, ms=6000, speak=True, source="", priority=0,
                  force=False):
        """显示一句气泡；忙时进队列，不再互相覆盖（之前“被吞”的根源）。

        priority 越大越靠前：2=提醒/内存守护这类不能错过的，1=普通回复，0=随口一说。
        正在显示 status（做事状态）时不抢占，先排队，等 clear_status() 收掉再接着播。
        force=True 表示“这是刚刚真的出声的语音回显”，跳过历史去重：否则同一句话
        先以文字气泡出现过、合成完成后再回显时，会被 said_recent 吞掉，只剩声音。
        """
        text = str(text or "").strip()
        if not text:
            return
        try:
            pri = int(float(priority))
        except Exception:
            pri = 0
        # 免打扰只压“随口一说”；聊天回复/提醒照常显示，不能把用户主动说的话吞掉。
        if pri <= 0 and self._quiet_now():
            log_action("气泡", "免打扰 · 未弹", "“%s”" % text[:80], "quiet")
            return
        # 相同内容刚说过就不再弹；用户主动聊天（priority=1）只做完全相同的去重。
        # 语音回显例外：它必须和正在播放的声音一一对应。
        if not force and pri <= 1 and text in said_recent(3):
            return
        # 低优先级随口话有全局冷却；不在冷却里丢掉，而是往后挪，避免真的“被吞”。
        if pri <= 0 and not self.isVisible():
            try:
                gap = max(0.0, float(CFG.get("bubble_cooldown_sec", 45) or 0))
            except Exception:
                gap = 45.0
            # 单调时钟：改系统时间不会让冷却变成负数或卡住很久
            left = gap - (time.monotonic() - self._last_display_at)
            if left > 0.8:
                self._deferred = (pri, text, QPoint(tail), ms, speak, source, time.monotonic())
                self._cool.start(int(left * 1000))
                return
        busy = self.isVisible()
        if busy and (self.status or self.text == text):
            # status 显示中或同一句已经在屏幕上：不重复弹，也不覆盖状态
            if not self.status and self.text == text:
                return
        if busy:
            self._purge_queue()
            if force:
                # 语音回显前先把队列里同文案的旧项去掉，保证只补一次，不重复。
                self.queue = [it for it in self.queue
                              if not (len(it) >= 2 and it[1] == text)]
            for item in self.queue:
                if len(item) >= 2 and item[1] == text:
                    return
            item = (pri, text, QPoint(tail), ms, speak, source, time.monotonic())
            if pri >= 2:
                # 高优先级放到队首，但别打断已经显示的那句（让它自然结束）
                self.queue.insert(0, item)
            else:
                self.queue.append(item)
            # 上限 8 条：只从"随口一说"里丢最早的，别把刚插到队首的高优先级提醒挤掉
            # （以前用 del queue[:-8]，队首正好是刚插进去的提醒，会先被删）
            while len(self.queue) > 8:
                victim = next((i for i, it in enumerate(self.queue)
                               if len(it) >= 1 and it[0] < 2), 0)
                del self.queue[victim]
            return
        self.queue.clear()      # 已经收起了，旧队列作废，避免过时的话突然冒出来
        self._display(text, tail, ms, speak, source)

    def _display(self, text, tail: QPoint, ms=6000, speak=True, source=""):
        # 领域展开时桌宠本体已经隐藏，气泡也不该再浮在桌面上
        if self.pet is not None and getattr(self.pet, "domain_on", False):
            self.timer.stop()
            self.hide()
            return
        # 桌宠已经收进托盘/被隐藏时，不要再单独弹气泡吓人
        if self.pet is not None and not getattr(self.pet, "isVisible", lambda: True)():
            self.timer.stop()
            self.hide()
            return
        self.status = False
        self.text = text
        self._last_display_at = time.monotonic()
        src = source or caller_source(2)
        log_action("气泡", "显示", "触发来源=%s · “%s” · %d 字 · 自动朗读=%s" % (
            src, str(text)[:160], len(str(text)),
            "开" if (speak and CFG.get("tts_enabled", True)
                     and CFG.get("tts_engine") != "off") else "关"),
            "ok" if speak else "quiet")
        if not src.startswith("费用控制") and not str(text).startswith("（"):
            mark_said(text)
        fm = self._fm
        br = fm.boundingRect(QRect(0, 0, 240, 1000), Qt.TextWordWrap, text)
        w = max(200, min(340, br.width() + 44))
        h = max(72, br.height() + 44)   # 多 10px 给下方指向头顶的小尖角
        self.resize(w, h)
        self._place(tail)
        self.show()
        self.raise_()
        force_topmost(self)
        self.update()
        # 字多就多留一会儿：按阅读速度（约 110ms/字）加基础时间，封顶 45 秒
        chars = len(str(text))
        need = 1400 + chars * 115
        dur = int(min(45000, max(self._as_ms(ms), need, 5000)))
        self.timer.start(dur)
        if speak:
            self._speak(text, src)

    def _speak(self, text, source=""):
        """气泡出现时同步朗读；语音播报关掉就只显示文字。"""
        if self.pet is None:
            return
        try:
            if not CFG.get("tts_enabled", True):
                return
            speaker = getattr(self.pet, "speaker", None)
            if speaker is None or getattr(speaker, "cfg", {}).get("tts_engine") == "off":
                return
            speaker._suppress_bubble = True
            try:
                speaker.say(text, interrupt=False, source=source or "气泡朗读")
            finally:
                speaker._suppress_bubble = False
        except Exception:
            softlog.log_exception('main.SpeechBubble._speak@6191', gap=60)
            pass

    def show_status(self, text):
        """做事时的头顶小状态：不自动消失，办完由 clear_status() 收掉。"""
        if self.pet is not None and getattr(self.pet, "domain_on", False):
            self.timer.stop()
            self.hide()
            return
        if self.pet is not None and not getattr(self.pet, "isVisible", lambda: True)():
            self.timer.stop()
            self.hide()
            return
        self.status = True
        self.text = text
        fm = self._fm
        br = fm.boundingRect(QRect(0, 0, 260, 1000), Qt.TextWordWrap, text)
        w = max(140, min(280, br.width() + 40))
        h = max(42, br.height() + 24)
        self.resize(w, h)
        tail = self.pet.tail_point() if self.pet is not None else QPoint(0, 0)
        self._place(tail)
        self.timer.stop()
        self.show()
        self.raise_()
        force_topmost(self)
        self.update()
        self._speak(text)

    def clear_status(self):
        if not self.status:
            return
        self.status = False
        self.timer.stop()
        self.hide()
        # 状态占着屏幕时排队的普通气泡，收掉状态后接着播，别让它们一直躺着。
        if self.queue:
            QTimer.singleShot(120, self._next_or_hide)


class StickerPopup(QWidget):
    """表情包：贴着桌宠头顶侧面弹出来，几秒后自己收掉，跟着桌宠移动。"""

    def __init__(self, pet=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.pet = pet
        self.pm = QPixmap()
        self.path = ""
        self.resize(140, 140)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def paintEvent(self, ev):
        if self.pm.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        path = QtGui.QPainterPath()
        path.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 12, 12)
        p.fillPath(path, QColor(255, 252, 248, 235))
        p.setPen(QtGui.QPen(QColor(236, 198, 178, 170), 1))
        p.drawPath(path)
        p.drawPixmap(7, 7, self.width() - 14, self.height() - 14, self.pm)

    def _place(self, tail: QPoint):
        """放在头顶右侧，避开头顶气泡；再按 Qt 可用屏幕区收边。"""
        g = geo_at(tail)
        w, h = self.width(), self.height()
        x = tail.x() + max(30, int(w * 0.55))
        y = tail.y() - int(h * 0.35)
        if x + w > g.right() - 6:
            x = tail.x() - w - max(24, int(w * 0.4))
        x = max(g.left() + 6, min(x, g.right() - w - 6))
        y = max(g.top() + 6, min(y, g.bottom() - h - 6))
        self.move(int(x), int(y))

    def follow(self, tail: QPoint):
        if self.isVisible():
            self._place(tail)

    def show_sticker(self, path, tail, ms=4200):
        pm = QPixmap(path)
        if pm.isNull():
            return False
        try:
            pet_h = int(self.pet.height()) if self.pet is not None else 300
        except Exception:
            pet_h = 300
        side = max(110, min(180, int(pet_h * 0.5)))
        self.pm = pm.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.path = path
        self.resize(self.pm.width() + 14, self.pm.height() + 14)
        self._place(tail)
        self.show()
        self.raise_()
        self.update()
        self.timer.start(int(ms))
        return True



def _chat_ocr(img):
    """聊天窗口截图 OCR：交给独立进程，主进程不碰 onnxruntime。"""
    try:
        import time as _t
        _t0 = _t.time()
        text = ocr_bridge.read_text(img, max_width=1100, timeout=35)
        if text:
            log_action("OCR", "识别 · 聊天窗口",
                       "子进程 · %d 字 · %.1fs" % (len(text), _t.time() - _t0), "quiet")
        return text[:1800]
    except Exception:
        return ""


def _assist_llm_text(system, user, max_tokens=4000, timeout=90):
    """聊天助手专用的判断/起草调用：优先云端，没云端才退回本地小模型。"""
    key = str(CFG.get("api_key") or "")
    use_cloud = bool(key)
    if not use_cloud:
        return local_llm_once(system, user, max_tokens=700, timeout=120, temp=0.4)
    base = str(CFG.get("api_base") or BUILTIN_API_BASE).rstrip("/")
    if not base.endswith("/chat/completions"):
        base += "/chat/completions"
    model = str(CFG.get("api_model") or BUILTIN_API_MODEL)
    fixer = globals().get("resolve_model_id")
    if callable(fixer):
        try:
            model = fixer(base, key, model) or model
        except Exception:
            softlog.log_exception("bubble.fix_model", gap=60)
    payload = {"model": model, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user}],
        "temperature": 0.6, "max_tokens": max_tokens,
        "enable_thinking": False}      # 推理型模型不关思考会烧光预算、迟迟不给正文
    def _post():
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(base, data=body,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    try:
        data = _post()
    except urllib.error.HTTPError as e:
        if e.code in (400, 422) and "enable_thinking" in payload:
            payload.pop("enable_thinking", None)   # 老接口不认这个开关，按原样再发一次
            data = _post()
        else:
            try:
                detail = e.read().decode("utf-8", "ignore")[:160]
            except Exception:
                detail = ""
            raise RuntimeError("HTTP %s：%s" % (e.code, detail))
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    content = (msg.get("content") or "").strip()
    if not content:
        content = str(msg.get("reasoning_content") or "").strip()
    return content



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PromptDialog, SpeechBubble, StickerPopup, force_topmost, _chat_ocr, _assist_llm_text

