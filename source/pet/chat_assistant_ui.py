# -*- coding: utf-8 -*-
"""聊天助手窗口：读屏判断对方意图，给 3 条候选，只填入不发送。

从 main.py 拆出；OCR worker、取窗口函数和后台执行仍由 build(globals()) 注入。
"""
from __future__ import annotations

import ctypes
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QApplication, QComboBox, QDialog, QHBoxLayout,
                             QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                             QVBoxLayout)

from ui_kit import STYLE_SET, _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class ChatAssistantDialog(_OutsideCloseMixin, QDialog):
    """聊天助手：读当前 QQ / 微信聊天 → 判断意图和风险 → 给 3 条候选，只填入不发送。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.worker = None
        self._pending = None
        self.setWindowTitle(PET_NAME + " · 聊天助手")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(640, 660, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)

        tip = QLabel("像 Jev 一样：先判断对方意图和风险，再给 3 条候选回复。"
                     "只把选中那条粘贴进输入框，发送键永远由你自己按；不碰转账、红包。"
                     "读到的聊天文字会发给你在设置里配置的云端模型；截图不落盘。"
                     "填入前先在聊天输入框点一下，让光标留在那儿。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(tip)

        row = QHBoxLayout()
        row.addWidget(QLabel("聊天窗口"))
        self.cb_win = QComboBox()
        row.addWidget(self.cb_win, 1)
        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self.refresh_windows)
        row.addWidget(btn_refresh)
        self.btn_read = QPushButton("读屏并判断")
        self.btn_read.clicked.connect(self.analyze)
        row.addWidget(self.btn_read)
        v.addLayout(row)

        row2 = QHBoxLayout()
        self.ed_profile = QLineEdit(str((CFG.get("chat_assistant") or {}).get("profile", "")))
        self.ed_profile.setPlaceholderText("对方是谁/关系（可留空），例如：客户、老同学、女朋友")
        row2.addWidget(self.ed_profile, 1)
        self.ed_tone = QLineEdit(str((CFG.get("chat_assistant") or {}).get("tone", "")))
        self.ed_tone.setPlaceholderText("我的语气，例如：简短自然、别太热情")
        row2.addWidget(self.ed_tone, 1)
        v.addLayout(row2)

        self.lb_judge = QLabel("还没读。先把聊天窗口打开，选中它，再点「读屏并判断」。")
        self.lb_judge.setWordWrap(True)
        self.lb_judge.setStyleSheet("color:#6b4130;font-size:12px;background:#fff7e8;"
                                    "border:1px solid #f0dcc2;border-radius:8px;padding:8px;")
        v.addWidget(self.lb_judge)

        self.reply_boxes = []
        self.reply_buttons = []
        for i in range(3):
            box = QPlainTextEdit()
            box.setReadOnly(True)
            box.setFixedHeight(62)
            box.setPlaceholderText("候选 %d" % (i + 1))
            v.addWidget(box)
            r = QHBoxLayout()
            r.addStretch(1)
            btn_copy = QPushButton("复制")
            btn_copy.clicked.connect(lambda _=False, idx=i: self.copy_reply(idx))
            r.addWidget(btn_copy)
            btn_fill = QPushButton("填入输入框")
            btn_fill.clicked.connect(lambda _=False, idx=i: self.fill_reply(idx))
            r.addWidget(btn_fill)
            v.addLayout(r)
            self.reply_boxes.append(box)
            self.reply_buttons.append((btn_copy, btn_fill))

        self.lb_state = QLabel("只读屏幕，不读聊天数据库；截图做完就丢，不落盘。")
        self.lb_state.setWordWrap(True)
        self.lb_state.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(self.lb_state)

        self.btn_ocr = QPushButton("查看 OCR 原文")
        self.btn_ocr.setCheckable(True)
        self.btn_ocr.clicked.connect(self.toggle_ocr)
        v.addWidget(self.btn_ocr)
        self.txt_ocr = QPlainTextEdit()
        self.txt_ocr.setReadOnly(True)
        self.txt_ocr.setFixedHeight(96)
        self.txt_ocr.setPlaceholderText("读屏之后在这里核对 OCR 有没有认错；不落盘。")
        self.txt_ocr.hide()
        v.addWidget(self.txt_ocr)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.reject)
        foot.addWidget(btn_close)
        v.addLayout(foot)
        attach_outside_close(self)
        self.refresh_windows()

    def refresh_windows(self):
        wins = chat_app_windows()
        self.cb_win.clear()
        for w in wins:
            self.cb_win.addItem("%s · %s" % (w["app"], (w["title"] or "")[:30]), w)
        if not wins:
            self.lb_state.setText("没检测到打开的 QQ / 微信聊天窗口。先打开聊天窗口，再点刷新。"
                                  "（这里不检查 QQ 是否安装）")
        else:
            self.lb_state.setText("检测到 %d 个聊天窗口；读之前确认选的是当前那段对话。" % len(wins))

    def current_window(self):
        return self.cb_win.currentData()

    def analyze(self):
        info = self.current_window()
        if not info:
            self.lb_state.setText("先选一个聊天窗口，点「刷新」重新扫一遍。")
            return
        if self.worker is not None and self.worker.isRunning():
            return
        if CFG.get("api_mode") == "local_model" and not str(CFG.get("api_key") or ""):
            self.lb_state.setText("聊天判断需要云端模型；先去设置里补个 Key 再来。")
            return
        CFG["chat_assistant"] = {"profile": self.ed_profile.text().strip(),
                                 "tone": self.ed_tone.text().strip()}
        save_cfg(CFG)
        try:
            user32 = ctypes.windll.user32
            hwnd = info["hwnd"]
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            softlog.log_exception('chat_assistant_ui.analyze', gap=60)
        self.hide()
        QTimer.singleShot(350, lambda: self._start_worker(info, self.ed_profile.text().strip(),
                                                        self.ed_tone.text().strip()))

    def _start_worker(self, info, profile, tone):
        self.worker = ChatAssistWorker(info, profile, tone, self)
        self.worker.result_ready.connect(self._on_result)
        self.worker.failed.connect(self._on_failed)
        self.worker.state.connect(self.lb_state.setText)
        self.worker.start()

    def _show_back(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def toggle_ocr(self):
        self.txt_ocr.setVisible(self.btn_ocr.isChecked())

    def _on_result(self, data):
        self._show_back()
        risk = _to_int(data.get("risk"))
        judge = "意图：%s\n危险：%s/9 · %s\n对方需要：%s\n怎么接：%s" % (
            data.get("intent") or "没判断出来", risk, data.get("urgency") or "",
            data.get("need") or "没判断出来",
            data.get("advice") or "稳一点，先别急着给实质")
        self.lb_judge.setText(judge)
        self.txt_ocr.setPlainText(str(data.get("ocr") or ""))
        reps = list(data.get("replies") or [])
        while len(reps) < 3:
            reps.append("")
        for i, box in enumerate(self.reply_boxes):
            box.setPlainText(reps[i])
        self.lb_state.setText("已给 3 条候选。选一条点「填入输入框」，发送请你自己按。")
        log_action("聊天助手", "分析 · 完成",
                   "意图=%s · 危险=%d/9 · 候选=%d 条" % (
                       data.get("intent", "")[:40], risk, len([x for x in reps if x])), "ok")

    def _on_failed(self, msg):
        self._show_back()
        self.lb_state.setText(msg)
        log_action("聊天助手", "分析 · 失败", msg[:200], "failed")

    def _reply_text(self, idx):
        try:
            return self.reply_boxes[idx].toPlainText().strip()
        except Exception:
            return ""

    def copy_reply(self, idx):
        text = self._reply_text(idx)
        if not text:
            self.lb_state.setText("这条还是空的，先读屏生成候选。")
            return
        QApplication.clipboard().setText(text)
        self.lb_state.setText("已复制第 %d 条，去聊天窗口粘贴；发送仍然你自己按。" % (idx + 1))

    def fill_reply(self, idx):
        text = self._reply_text(idx)
        info = self.current_window()
        if not text:
            self.lb_state.setText("这条还是空的，先读屏生成候选。")
            return
        if not info:
            self.lb_state.setText("聊天窗口不在了，刷新后重选。")
            return
        QApplication.clipboard().setText(text)

        def _paste():
            # 切前台 + 0.3 秒等待 + 模拟 Ctrl+V 全部在后台，别冻住桌宠和聊天窗。
            user32 = ctypes.windll.user32
            hwnd = info["hwnd"]
            user32.ShowWindow(hwnd, 9)
            try:
                user32.SetForegroundWindow(hwnd)
            except Exception:
                # 抢前台失败很常见（前台锁），下面会用 GetForegroundWindow 复核
                _ = hwnd
            time.sleep(0.3)
            # 前台没抢到就往别的窗口里打字了：宁可放弃，也不能贴错地方
            if user32.GetForegroundWindow() != hwnd:
                return "聊天窗口没抢到前台，先手动点一下再试"
            # 只在输入框里粘贴，绝不按回车/发送
            down = []
            try:
                user32.keybd_event(0x11, 0, 0, 0)
                down.append(0x11)
                user32.keybd_event(0x56, 0, 0, 0)
                down.append(0x56)
                time.sleep(0.08)
            finally:
                for vk in reversed(down):
                    user32.keybd_event(vk, 0, 2, 0)
            return ""

        res = run_off_main(_paste, timeout=10.0)
        if res:
            self.lb_state.setText("填入失败：%s；候选已复制到剪贴板，手动粘贴即可。" % str(res)[:80])
            return
        self.lb_state.setText("已粘贴进第 %d 条到聊天输入框；没有按发送，请自己检查后发送。" % (idx + 1))
        log_action("聊天助手", "填入 · 候选",
                   "第 %d 条 · %d 字 · 未发送" % (idx + 1, len(text)), "ok")


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return ChatAssistantDialog
