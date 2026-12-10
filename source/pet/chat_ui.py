# -*- coding: utf-8 -*-
"""聊天窗：输入、消息级操作、语音按钮和快捷入口。

从 main.py 整体搬出。main 在全部辅助函数/类定义完成后调用 build(globals())，
把依赖注入本模块；这样不用在方法里逐个改成 main.xxx，也不会循环 import。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__") or k in ("ChatWindow",):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    class ChatWindow(QWidget):
        """半透明圆角聊天窗；点窗口以外任何地方、或窗口失焦都会自动关闭。"""

        def __init__(self, pet):
            super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setObjectName("chat")
            self.history = []
            self.worker = None
            self._retired_workers = []
            self._escalated = False
            self._auto_retry = 0
            self.voice_mode = False
            self.domain = False
            self._drag_active = False
            self._drag_off = QPoint(0, 0)
            self.setStyleSheet(STYLE_CHAT)
            self.resize(360, 500)

            lay = QVBoxLayout(self)
            lay.setContentsMargins(16, 12, 16, 14)
            lay.setSpacing(8)

            bar = QHBoxLayout()
            title = QLabel("小羽")
            title.setObjectName("title")
            btn_close = QPushButton("×")
            btn_close.setObjectName("close")
            btn_close.setFixedSize(24, 24)
            btn_close.clicked.connect(self.hide)
            bar.addWidget(title)
            bar.addStretch(1)
            bar.addWidget(btn_close)
            lay.addLayout(bar)

            # 聊天框上方快捷按钮：固定「领域展开」+ 最多 3 个自动学习的常用短语
            self.quick_row = QHBoxLayout()
            self.quick_row.setSpacing(5)
            self._quick_btns = []
            lay.addLayout(self.quick_row)
            self.refresh_quick_buttons()

            self.lb_cost = QLabel(model_cost_text(False))
            self.lb_cost.setObjectName("cost")
            self.lb_cost.setWordWrap(True)
            lay.addWidget(self.lb_cost)

            self.view = QTextBrowser()
            self.view.setOpenLinks(False)
            self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lay.addWidget(self.view, 1)

            # 消息级操作：停止生成 / 重试 / 复制回复 / 编辑上一条
            act_row = QHBoxLayout()
            act_row.setSpacing(5)
            self.btn_stop = QPushButton("停止生成")
            self.btn_retry = QPushButton("重试")
            self.btn_copy = QPushButton("复制回复")
            self.btn_edit = QPushButton("编辑上一条")
            for b in (self.btn_stop, self.btn_retry, self.btn_copy, self.btn_edit):
                b.setObjectName("mini")
                b.setFixedHeight(22)
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                act_row.addWidget(b)
            self.btn_stop.clicked.connect(self.stop_generate)
            self.btn_retry.clicked.connect(self.retry_last)
            self.btn_copy.clicked.connect(self.copy_last_reply)
            self.btn_edit.clicked.connect(self.edit_last_user)
            self.btn_stop.hide()
            lay.addLayout(act_row)

            mic_row = QHBoxLayout()
            mic_row.setSpacing(5)
            self.lb_mic = QLabel("麦克风：待机")
            self.lb_mic.setObjectName("cost")
            self.btn_ptt = QPushButton("按住说话")
            self.btn_ptt.setObjectName("mini")
            self.btn_ptt.setFixedHeight(24)
            self.btn_cancel_voice = QPushButton("取消")
            self.btn_cancel_voice.setObjectName("mini")
            self.btn_cancel_voice.setFixedHeight(24)
            self.btn_mute_voice = QPushButton("静音5分钟")
            self.btn_mute_voice.setObjectName("mini")
            self.btn_mute_voice.setFixedHeight(24)
            self.btn_ptt.pressed.connect(self.start_ptt)
            self.btn_ptt.released.connect(self.stop_ptt)
            self.btn_cancel_voice.clicked.connect(self.cancel_voice)
            self.btn_mute_voice.clicked.connect(self.mute_voice)
            mic_row.addWidget(self.lb_mic, 1)
            mic_row.addWidget(self.btn_ptt)
            mic_row.addWidget(self.btn_cancel_voice)
            mic_row.addWidget(self.btn_mute_voice)
            lay.addLayout(mic_row)

            row = QHBoxLayout()
            self.input = QLineEdit()
            self.input.setPlaceholderText("跟小羽说点什么…")
            self.input.returnPressed.connect(self.send)
            self.input.textChanged.connect(self._update_model_hint)
            btn = QPushButton("发送")
            btn.setObjectName("send")
            btn.clicked.connect(self.send)
            row.addWidget(self.input, 1)
            row.addWidget(btn)
            lay.addLayout(row)

            self._log = []
            greets = ("我在～有什么想说的？",
                      "嗯哼，来聊两句吧",
                      "今天过得怎么样呀？",
                      "我在听，慢慢说。",
                      "想聊什么都可以。")
            i = (getattr(pet, "_chat_greet_i", -1) + 1) % len(greets)
            pet._chat_greet_i = i
            self.append_pet(greets[i])
            QApplication.instance().installEventFilter(self)
            # 点外面就关：统一走全局轮询（自己再单开一个会抢掉按键状态位）
            attach_outside_close(self)

        def refresh_quick_buttons(self):
            """固定「领域展开」+ 手动置顶 + 使用次数≥2 的常用短语，最多 4 个。"""
            layout = getattr(self, "quick_row", None)
            if layout is None:
                return
            while layout.count():
                item = layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            self._quick_btns = []
            pins = [str(x) for x in (CFG.get("chat_quick_pin") or [])]
            mute = {str(x) for x in (CFG.get("chat_quick_mute") or [])}
            items = [("领域展开", "直接进入领域展开界面")]
            for text in pins:
                if len(items) >= 4:
                    break
                if text and text not in mute and text != "领域展开":
                    items.append((text, "已置顶 · 右键可管理"))
            quick = CFG.get("chat_quick")
            if isinstance(quick, dict):
                def _cnt(v):
                    # 配置里混进字符串/None 时排序和阈值判断都不能崩
                    try:
                        return int(v)
                    except Exception:
                        return 0

                for text, count in sorted(quick.items(),
                                          key=lambda kv: (-_cnt(kv[1]), str(kv[0]))):
                    if len(items) >= 4:
                        break
                    text = str(text)
                    if _cnt(count) < 2 or text in mute or text in pins or "领域" in text:
                        continue
                    items.append((text, "常用聊天 · 右键可置顶 / 不再推荐"))
            for text, tip in items:
                show = text if len(text) <= 6 else text[:5] + "…"
                b = QPushButton(show)
                b.setObjectName("mini")
                b.setToolTip(tip)
                b.setFixedHeight(22)
                b.setMinimumWidth(0)
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                b.clicked.connect(lambda _checked=False, t=text: self._quick_send(t))
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(
                    lambda pos, t=text, btn=b: self._quick_context(t, btn, pos))
                layout.addWidget(b)
                self._quick_btns.append(b)
            layout.addStretch(1)

        def _quick_context(self, text, btn, pos):
            """快捷按钮右键：置顶 / 不再推荐 / 清空学习。"""
            menu = QMenu(self)
            if text == "领域展开":
                act_clear = menu.addAction("清空学习记录")
                act_pin = act_mgr = None
            else:
                pinned = text in (CFG.get("chat_quick_pin") or [])
                act_pin = menu.addAction("取消置顶" if pinned else "置顶这个短语")
                act_mgr = menu.addAction("不再推荐这个短语")
                menu.addSeparator()
                act_clear = menu.addAction("清空学习记录")
            act = menu.exec_(btn.mapToGlobal(pos))
            if act is None:
                return
            if act is act_pin:
                pins = [str(x) for x in (CFG.get("chat_quick_pin") or [])]
                if text in pins:
                    pins = [x for x in pins if x != text]
                else:
                    pins = ([text] + pins)[:3]
                CFG["chat_quick_pin"] = pins
                mute = [x for x in (CFG.get("chat_quick_mute") or []) if x != text]
                CFG["chat_quick_mute"] = mute
                save_cfg(CFG)
                self.refresh_quick_buttons()
            elif act is act_mgr:
                pins = [x for x in (CFG.get("chat_quick_pin") or []) if x != text]
                mute = [str(x) for x in (CFG.get("chat_quick_mute") or [])]
                if text not in mute:
                    mute = (mute + [text])[-20:]
                CFG["chat_quick_pin"] = pins
                CFG["chat_quick_mute"] = mute
                save_cfg(CFG)
                self.refresh_quick_buttons()
            elif act is act_clear:
                CFG["chat_quick"] = {}
                CFG["chat_quick_mute"] = []
                save_cfg(CFG)
                self.refresh_quick_buttons()

        def _quick_send(self, text):
            """快捷按钮等同于把这句话打进输入框并发送。"""
            if not self.isVisible():
                return
            self.input.setText(text)
            self.send()

        def _learn_quick(self, text):
            """记录常用聊天短语；同一句用到第 2 次才会出现在快捷栏。"""
            t = text.strip()
            if not t or len(t) > 20 or "领域" in t or "://" in t:
                return
            quick = CFG.get("chat_quick")
            if not isinstance(quick, dict):
                quick = {}
            try:
                n = int(quick.get(t, 0)) + 1
            except Exception:
                n = 1
            quick[t] = min(n, 9999)
            if len(quick) > 40:
                def _keep(kv):
                    try:
                        return -int(kv[1])
                    except Exception:
                        return 0
                quick = dict(sorted(quick.items(),
                                    key=lambda kv: (_keep(kv), str(kv[0])))[:40])
            CFG["chat_quick"] = quick
            save_cfg(CFG)
            self.refresh_quick_buttons()

        def _own_rects(self):
            """点这些地方算"自己人"，聊天窗不关：她自己、设置窗、提示词窗。"""
            out = [self.geometry(), self.pet.geometry()]
            for name in ("settings_win", "prompt_win", "memory_win", "scene_win",
                         "scene_run_win", "task_win", "shop_win"):
                w = getattr(self.pet, name, None)
                if w is not None and w.isVisible():
                    out.append(w.geometry())
            return out

        def request_outside_close(self):
            if not self.isVisible():
                return
            if time.time() - getattr(self, "_shown_at", 0.0) < 0.3:
                return
            gp = QtGui.QCursor.pos()
            for r in self._own_rects():
                if r.contains(gp):
                    return
            self.hide()

        # 圆角半透明底
        def paintEvent(self, ev):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing, True)
            path = QtGui.QPainterPath()
            path.addRoundedRect(0, 0, self.width(), self.height(), 18, 18)
            g = QLinearGradient(0, 0, 0, self.height())
            if self.domain:
                g.setColorAt(0, QColor(8, 24, 40, 236))
                g.setColorAt(1, QColor(4, 13, 24, 230))
                p.fillPath(path, g)
                p.setPen(QtGui.QPen(QColor(100, 220, 250, 160), 1))
                p.drawPath(path)
                p.setPen(QtGui.QPen(QColor(120, 245, 255, 70), 1))
                p.drawLine(22, 1, self.width() - 22, 1)
            else:
                g.setColorAt(0, QColor(255, 250, 245, 212))
                g.setColorAt(1, QColor(255, 243, 238, 200))
                p.fillPath(path, g)
                p.setPen(QtGui.QPen(QColor(214, 178, 154, 130), 1))
                p.drawPath(path)

        def set_domain(self, on):
            self.domain = bool(on)
            self.setStyleSheet(STYLE_CHAT_DOMAIN if self.domain else STYLE_CHAT)
            self._render_log()
            self.update()

        # 点窗口外面就关（点桌宠、点桌面、点别的窗口都算）
        def eventFilter(self, obj, ev):
            if self.isVisible() and ev.type() in (QtCore.QEvent.MouseButtonPress,
                                                 QtCore.QEvent.MouseButtonDblClick):
                try:
                    gp = ev.globalPos()
                except Exception:
                    gp = None
                if gp is not None and not self.geometry().contains(gp):
                    keep = False
                    for r in self._own_rects()[1:]:
                        if r.contains(gp):
                            keep = True
                            break
                    if not keep:
                        self.hide()
            # 聊天记录页（QTextBrowser 的 viewport）按住可直接拖窗；输入框、按钮、滚动条不受影响
            view = getattr(self, "view", None)
            if self.isVisible() and view is not None and obj is view.viewport():
                et = ev.type()
                if et == QtCore.QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                    self._begin_drag(ev)
                    return True
                if et == QtCore.QEvent.MouseMove and self._drag_active:
                    self._drag_move(ev)
                    return True
                if et == QtCore.QEvent.MouseButtonRelease:
                    self._drag_active = False
                    return True
            return False

        def _begin_drag(self, ev):
            if ev.button() != Qt.LeftButton:
                return False
            self._drag_active = True
            self._drag_off = ev.globalPos() - self.pos()
            return True

        def _drag_move(self, ev):
            if self._drag_active and (ev.buttons() & Qt.LeftButton):
                self.move(ev.globalPos() - self._drag_off)
                return True
            return False

        def mousePressEvent(self, ev):
            if self._begin_drag(ev):
                ev.accept()
                return
            super().mousePressEvent(ev)

        def mouseMoveEvent(self, ev):
            if self._drag_move(ev):
                ev.accept()
                return
            super().mouseMoveEvent(ev)

        def mouseReleaseEvent(self, ev):
            self._drag_active = False
            super().mouseReleaseEvent(ev)

        def showEvent(self, ev):
            attach_outside_close(self)
            self._start_voice_tick()
            super().showEvent(ev)

        def hideEvent(self, ev):
            # 打断正在排队的语音状态刷新，避免“隐藏→立刻再弹”时两条计时链并行
            self._voice_gen = getattr(self, "_voice_gen", 0) + 1
            self._drag_active = False
            super().hideEvent(ev)

        def event(self, ev):
            # 失焦就关：点桌面、点别的程序、点桌宠都会让聊天窗失去激活，这里直接收起。
            # 刚 show 出来的 0.35 秒内忽略（那时候焦点还没落稳，否则会"刚开就被关"）。
            # 领域展开时聊天窗要一直留在领域层上，失焦不自动收；仍由点窗口外/Esc 关闭。
            if ev.type() == QtCore.QEvent.WindowDeactivate and self.isVisible():
                if getattr(self, "domain", False) and getattr(self.pet, "domain_on", False):
                    return super().event(ev)
                if time.time() - getattr(self, "_shown_at", 0.0) > 0.35:
                    self.hide()
            return super().event(ev)


        def keyPressEvent(self, ev):
            if ev.key() == Qt.Key_Escape:
                if getattr(self, "domain", False) and self.pet.domain_on:
                    self.pet.stop_domain(by_key=True)
                else:
                    self.hide()
            else:
                super().keyPressEvent(ev)

        def popup_near(self, anchor: QPoint):
            g = geo_at(anchor)
            x = min(max(g.left() + 8, anchor.x() - self.width() + 120), g.right() - self.width() - 8)
            y = anchor.y() - self.height() - 12
            if y < g.top() + 8:
                y = min(anchor.y() + 40, g.bottom() - self.height() - 8)
            self.move(x, y)
            self.show()
            self.raise_()
            self.activateWindow()
            self.input.setFocus()
            self._update_model_hint()
            self._shown_at = time.time()

        def popup_left(self):
            """领域展开时：聊天窗贴左侧第二栏，别糊住巨眼和小羽。"""
            g = geo_at(self.pet.geometry().center())
            x = g.left() + 280
            y = g.top() + max(300, int(g.height() * 0.26))
            x = min(x, g.right() - self.width() - 8)
            y = min(y, g.bottom() - self.height() - 8)
            self.move(x, y)
            self.show()
            self.raise_()
            self.activateWindow()
            self.input.setFocus()
            self._update_model_hint()
            self._shown_at = time.time()

        LOG_MAX = 200
        HISTORY_MAX = 40

        def _row_html(self, kind, text):
            """单条消息的 HTML；整段重排和增量追加共用，保证两种路径样式一致。"""
            pet_name = "#7ef0d8" if self.domain else "#b06a52"
            pet_body = "#d8f2ff" if self.domain else "#443728"
            me_name = "#77a9c4" if self.domain else "#8c8c8c"
            me_body = "#a9d4e8" if self.domain else "#443728"
            sys_col = "#6fc8de" if self.domain else "#a06a5a"
            t = str(text).replace("<", "&lt;")
            if kind == "pet":
                return ('<div style="margin:6px 2px;"><span style="color:%s;">小羽：</span>'
                        '<span style="color:%s;">%s</span></div>' % (pet_name, pet_body, t))
            if kind == "me":
                return ('<div style="margin:6px 2px;text-align:right;">'
                        '<span style="color:%s;">我：</span>'
                        '<span style="color:%s;">%s</span></div>' % (me_name, me_body, t))
            return '<div style="color:%s;font-size:11px;">%s</div>' % (sys_col, t)

        def _render_log(self):
            """按当前明/暗配色重排整段聊天记录，切换领域时旧消息也跟着换色。"""
            self.view.setHtml("".join(self._row_html(k, t) for k, t in self._log))
            self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

        def _trim_history(self):
            """只保留最近 40 条上下文；长时间聊天不把整段对话一直留在内存里。"""
            if len(self.history) <= self.HISTORY_MAX:
                return
            del self.history[:-self.HISTORY_MAX]
            while self.history and self.history[0].get("role") != "user":
                del self.history[0]

        def _append(self, kind, text):
            """只把新的一条追加进文档；超过上限才整段重排一次，长会话不会越聊越卡。"""
            self._log.append((kind, text))
            extra = len(self._log) - self.LOG_MAX
            if extra > 0:
                del self._log[:extra]
                self._render_log()
            else:
                self.view.append(self._row_html(kind, text))
                self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

        def append_pet(self, text):
            self._append("pet", text)

        def append_me(self, text):
            self._append("me", text)

        def append_sys(self, text):
            self._append("sys", text)

        def _update_model_hint(self):
            """输入前就把这次走不走云端、大概多久、Key 还剩几天说清楚。"""
            try:
                typing = bool(self.input.text().strip())
                self.lb_cost.setText(model_cost_text(typing))
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow._update_model_hint@475', gap=60)
                pass

        def _run_scene_reply(self, text, scene, speak=False):
            log_action("聊天", "命中场景口令", "场景=“%s”" % scene.get("title", ""), "ok")
            msg = "好，我来跑「%s」，每步结果都会显示。" % scene.get("title", "")
            self.append_me(text)
            if self.isVisible():
                self.append_pet(msg)
            else:
                self.pet.bubble.show_text(msg, self.pet.tail_point(), 2600)
            if speak:
                self._say_reply(msg)
            self.pet.run_scene(scene)
            return msg

        def _set_busy(self, on):
            try:
                self.btn_stop.setVisible(bool(on))
                self.btn_retry.setEnabled(not on)
                self.btn_edit.setEnabled(not on)
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow._set_busy@496', gap=60)
                pass

        def _last_user_text(self):
            for role, text in reversed(self._log):
                if role == "me" and str(text).strip():
                    return str(text)
            return ""

        def _last_reply_text(self):
            for role, text in reversed(self._log):
                if role == "pet" and str(text).strip() and "想了想" not in str(text):
                    return str(text)
            return ""

        def stop_generate(self):
            w = self.worker
            self.worker = None
            try:
                if w is not None:
                    w.request_stop()
                    self._retire_worker(w)
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.stop_generate@518', gap=60)
                pass
            self._set_busy(False)
            self.input.setEnabled(True)
            self.pet.clear_status()
            if self._log and self._log[-1][0] == "pet" and "想了想" in self._log[-1][1]:
                self._log.pop()
            self.append_sys("（已停止这次回复，可以接着改问法）")
            self._render_log()
            log_action("聊天", "操作 · 停止生成", "手动停止当前回复", "ok")

        def _retire_worker(self, worker):
            """停掉的请求线程先保活到 finished，避免 QThread 运行中被回收。"""
            if worker is None:
                return
            try:
                self._retired_workers.append(worker)
                worker.finished.connect(
                    lambda w=worker: self._retired_worker_done(w))
                if not worker.isRunning():
                    self._retired_worker_done(worker)
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow._retire_worker@539', gap=60)
                pass

        def _retired_worker_done(self, worker):
            try:
                if worker in self._retired_workers:
                    self._retired_workers.remove(worker)
                    worker.deleteLater()
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow._retired_worker_done@547', gap=60)
                pass

        def shutdown(self):
            """退出前收掉当前和已停止但仍在跑的请求线程。"""
            workers = []
            current = self.worker
            self.worker = None
            if current is not None:
                workers.append(current)
            workers.extend(list(getattr(self, "_retired_workers", [])))
            self._retired_workers = []
            for w in workers:
                try:
                    w.request_stop()
                except Exception:
                    softlog.log_exception('chat_ui.build.ChatWindow.shutdown@562', gap=60)
                    pass
                try:
                    if w.isRunning():
                        w.wait(700)
                    if w.isRunning():
                        w.terminate()
                        w.wait(400)
                except Exception:
                    softlog.log_exception('chat_ui.build.ChatWindow.shutdown@570', gap=60)
                    pass
                try:
                    w.deleteLater()
                except Exception:
                    softlog.log_exception('chat_ui.build.ChatWindow.shutdown@574', gap=60)
                    pass

        def _rollback_last_turn(self):
            """把最后一条用户消息及其后的回复从历史和界面里退掉，返回原文。"""
            text = self._last_user_text()
            if not text:
                return ""
            while self.history and self.history[-1].get("role") == "assistant":
                self.history.pop()
            if self.history and self.history[-1].get("role") == "user":
                self.history.pop()
            # 日志里退掉这条“我”以及它后面的所有小羽/系统行
            idx = None
            for i in range(len(self._log) - 1, -1, -1):
                if self._log[i][0] == "me" and self._log[i][1] == text:
                    idx = i
                    break
            if idx is not None:
                del self._log[idx:]
            self._render_log()
            return text

        def retry_last(self):
            text = self._rollback_last_turn()
            if not text:
                self.append_sys("（还没有可以重试的话）")
                return
            self.input.setText(text)
            self.send()

        def edit_last_user(self):
            text = self._rollback_last_turn()
            if not text:
                self.append_sys("（还没有可以编辑的话）")
                return
            self.input.setText(text)
            self.input.setFocus()

        def copy_last_reply(self):
            text = self._last_reply_text()
            if not text:
                self.append_sys("（还没有可复制的回复）")
                return
            try:
                QApplication.clipboard().setText(text)
                self.append_sys("（回复已复制到剪贴板）")
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.copy_last_reply@621', gap=60)
                pass

        def start_ptt(self):
            self.lb_mic.setText("麦克风：录音中… 松开结束")
            self.pet.ptt_start()
            w = getattr(self.pet, "ptt_ear", None)
            if w is not None:
                try:
                    w.level.connect(self.set_mic_level)
                except Exception:
                    softlog.log_exception('chat_ui.build.ChatWindow.start_ptt@631', gap=60)
                    pass

        def stop_ptt(self):
            self.lb_mic.setText("麦克风：识别中…")
            self.pet.ptt_stop()

        def cancel_voice(self):
            self.lb_mic.setText("麦克风：已取消")
            self.pet.ptt_cancel()

        def mute_voice(self):
            self.pet.voice_mute_minutes(5, from_chat=True)
            self.lb_mic.setText("麦克风：已静音 5 分钟")

        def set_mic_level(self, lv):
            try:
                n = max(0, min(10, int(lv) // 10))
                self.lb_mic.setText("麦克风：录音中 " + "▮" * n + "▯" * (10 - n))
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.set_mic_level@650', gap=60)
                pass

        def _start_voice_tick(self):
            """每次露面都换一代编号：旧的 singleShot 到期后发现自己过期就不再续命。"""
            self._voice_gen = getattr(self, "_voice_gen", 0) + 1
            self._voice_bar_tick(self._voice_gen)

        def _voice_bar_tick(self, gen=None):
            if gen is None or gen != getattr(self, "_voice_gen", None):
                return
            if not self.isVisible():
                return
            try:
                left = self.pet.voice_mute_left()
                if left > 0:
                    self.lb_mic.setText("麦克风：已静音 %d 分 %02d 秒" % (left // 60, left % 60))
                elif getattr(self.pet, "ptt_ear", None) is not None and self.pet.ptt_ear.isRunning():
                    pass
                elif getattr(self.pet, "voice_on", False):
                    self.lb_mic.setText("麦克风：语音陪聊监听中")
                else:
                    self.lb_mic.setText("麦克风：待机")
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow._voice_bar_tick@673', gap=60)
                pass
            QTimer.singleShot(1000, lambda: self._voice_bar_tick(gen))

        def send(self):
            text = self.input.text().strip()
            if not text:
                return
            self._learn_quick(text)
            begin_flow("chat", 180)
            self.input.clear()
            self.voice_mode = False
            log_action("聊天", "触发 · 收到文字",
                       "方式=键盘输入 · %d 字 · “%s”" % (len(text), text[:120]), "ok")
            scene = self.pet.match_scene(text)
            if scene is not None:
                self._run_scene_reply(text, scene)
                return
            handled = self.pet.handle_domain_text(text)
            if handled is not None:
                log_action("聊天", "命中领域口令", "回复=%d 字" % len(handled), "ok")
                self.append_me(text)
                self.append_pet(handled)
                return
            dev = self.pet.handle_dev_text(text)
            if dev is not None:
                log_action("聊天", "命中开发者口令", "回复=%d 字" % len(dev), "ok")
                self.append_me(text)
                self.append_pet(dev)
                return
            mem = self.pet.memory_summary_reply(text)
            if mem is not None:
                log_action("聊天", "命中记忆查询", "回复=%d 字" % len(mem), "ok")
                self.append_me(text)
                self.append_pet(mem)
                return
            macro = self.pet.try_macro_command(text)
            if macro is not None:
                log_action("聊天", "命中键鼠脚本口令", "回复=%d 字" % len(str(macro)), "ok")
                self.append_me(text)
                self.append_pet(macro)
                return
            # 打字路径也要先落“我”这一行；语音 ask() 自己已经落过，不能重复
            self.append_me(text)
            self._deliver(text)

        def ask(self, text, tag="我"):
            """语音陪聊用：识别结果先过领域口令，没命中再走普通对话。"""
            if not text:
                return None
            ensure_flow("voice", 180)
            log_action("语音", "触发 · 语音输入",
                       "方式=语音陪聊 · 识别原文=“%s” · %d 字" % (text[:120], len(text)), "ok")
            scene = self.pet.match_scene(text)
            if scene is not None:
                return self._run_scene_reply(text, scene, speak=True)
            handled = self.pet.handle_domain_text(text)
            if handled is not None:
                log_action("语音", "命中领域口令", "回复=%d 字" % len(handled), "ok")
                self.append_me(text)
                if self.isVisible():
                    self.append_pet(handled)
                else:
                    self.pet.bubble.show_text(handled, self.pet.tail_point(), 5000)
                self._say_reply(handled)
                return handled
            dev = self.pet.handle_dev_text(text)
            if dev is not None:
                log_action("语音", "命中开发者口令", "回复=%d 字" % len(str(dev)), "ok")
                self.append_me(text)
                if self.isVisible():
                    self.append_pet(dev)
                else:
                    self.pet.bubble.show_text(dev, self.pet.tail_point(), 5000)
                self._say_reply(dev)
                return dev
            mem = self.pet.memory_summary_reply(text)
            if mem is not None:
                log_action("语音", "命中记忆查询", "回复=%d 字" % len(str(mem)), "ok")
                self.append_me(text)
                if self.isVisible():
                    self.append_pet(mem)
                else:
                    self.pet.bubble.show_text(mem, self.pet.tail_point(), 5000)
                self._say_reply(mem)
                return mem
            macro = self.pet.try_macro_command(text)
            if macro is not None:
                log_action("语音", "命中键鼠脚本口令", "回复=%d 字" % len(str(macro)), "ok")
                self.append_me(text)
                if self.isVisible():
                    self.append_pet(macro)
                else:
                    self.pet.bubble.show_text(macro, self.pet.tail_point(), 5000)
                self._say_reply(macro)
                return macro
            self.append_me(text)
            self._deliver(text)
            return None

        def _deliver(self, text):
            log_action("聊天", "处理 · 收到输入",
                       "历史=%d条 · 原文=“%s”" % (len(self.history), text[:120]), "ok")
            self._escalated = False
            self._auto_retry = 0
            diary_add("我说", text)
            self.history.append({"role": "user", "content": text})
            self._trim_history()
            learned = self.pet.remember_from_text(text)
            if learned and self.isVisible():
                self.append_sys("（小羽记住了：%s）" % learned)
            self.pet.show_think()
            self._update_model_hint()
            expired = (CFG.get("api_mode") == "api"
                       and not str(CFG.get("api_key") or "").strip())
            if expired:
                if local_llm.can_run_local():
                    # 预置台词已并入本地小模型：没 Key 就现场切过去，别让她“不会聊天”
                    CFG["api_mode"] = "local_model"
                    save_cfg(CFG)
                    self._update_model_hint()
                    log_action("聊天", "处理 · 未配置云端 Key 转本地模型",
                               "本地模型齐全，直接接管", "ok")
                    self.append_sys("（还没填云端 Key，这次改用本地小模型）")
                else:
                    log_action("聊天", "处理 · 回退预置台词",
                               "没有云端 Key，本地模型未就绪", "quiet")
                    self.append_sys("（还没填云端 Key，这次不调云端，先用预置台词）")
                    self.lb_cost.setText("本次用预置台词 · 未配置云端 Key")
                    QTimer.singleShot(400, lambda: self.reply_out(local_reply(text)))
                    return
            local = CFG.get("api_mode") == "local_model"
            cloud_ok = bool(CFG.get("api_key"))
            if local and cloud_ok:
                why = needs_cloud_text(text)
                if why:
                    log_action("聊天", "路由 · 本地转云端",
                               "原因=%s · 原文=“%s”" % (why, text[:80]), "ok")
                    local = False
            if local or (CFG.get("api_mode") == "api" and CFG.get("api_key")):
                log_action("聊天", "处理 · 交给模型",
                           "模式=%s · 模型=%s" % ("本地" if local else "云端",
                                                  CFG.get("api_model", "")), "ok")
                self.append_pet("……（想了想）")
                self.input.setEnabled(False)
                cfg2 = dict(CFG)
                mem_pick = memory_relevant(text)
                cfg2["_memory"] = mem_pick
                if mem_pick:
                    log_action("记忆", "检索 · 按需命中",
                               "问题=“%s” · 带入=%s" % (
                                   text[:60], "；".join(mem_pick)[:300]), "ok")
                cfg2["_persona"] = {cat: persona_lines(cat) for cat, _label, _hint in PERSONA_CATS}
                cfg2["_local_model"] = local
                cfg2["_diary"] = diary_prompt_text(7, 10)
                self.worker = ChatWorker(cfg2, text, list(self.history), trace=current_flow())
                self.worker.done.connect(self.on_api_ok)
                self.worker.failed.connect(self.on_api_fail)
                self.worker.state.connect(self.on_api_state)
                self.worker.tool_requested.connect(self.on_tool_requested)
                self._set_busy(True)
                self.worker.start()
            else:
                log_action("聊天", "处理 · 预置台词", "本地模型未就绪，用预置台词", "quiet")
                reply = local_reply(text)
                QTimer.singleShot(400, lambda: self.reply_out(reply))

        def on_api_state(self, msg):
            # 首次下载 183MB 时给个可见进度，但不刷聊天记录
            if not self.isVisible():
                self.pet.bubble.show_text(msg, self.pet.tail_point(), 3000)
            else:
                self.pet.show_think()

        def on_tool_requested(self, call_id, name, args_json):
            """工具在主线程执行，避免 QWidget/剪贴板从子线程调用。"""
            worker = self.worker
            if worker is not None:
                set_flow(getattr(worker, "trace", "") or current_flow())
            try:
                args = json.loads(args_json) if args_json else {}
            except Exception:
                args = {}
            log_action("聊天", "处理 · 收到工具请求",
                       "工具=%s · 参数=%s" % (name, str(args_json)[:300]), "ok")
            old_trigger = getattr(self.pet, "_log_trigger", "内部")
            self.pet._log_trigger = "聊天工具"
            try:
                result = self.pet.run_ai_tool(name, args)
            except Exception as e:
                result = "工具没做成：" + type(e).__name__ + " " + str(e)[:80]
            finally:
                self.pet._log_trigger = old_trigger
            try:
                bad = any(k in str(result) for k in ("失败", "没成", "没找到", "不支持",
                                                    "没调成", "打不开", "超时"))
                add_action_history("工具 · " + TOOL_TITLES.get(name, name),
                                   result, "failed" if bad else "ok")
                if self.pet.task_win is not None and self.pet.task_win.isVisible():
                    self.pet.task_win.reload()
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.on_tool_requested@865', gap=60)
                pass
            if worker is not None:
                worker.deliver_tool_result(call_id, result)

        def _cloud_ok(self):
            return bool(CFG.get("api_key"))

        def _reply_repeat(self, txt):
            """本地模型是不是在说同一句（近五条 + 最近的全局气泡都算）。

            除了整体相似度，还看句内复读：0.3B 小模型很容易“小羽小羽小羽”打转，
            这种情况即使和历史不相似，也不该直接给用户看。
            """
            import difflib
            t = str(txt or "").strip()
            if not t or repeated_fragment(t):
                return True
            prev = [m.get("content", "") for m in self.history if m.get("role") == "assistant"][-5:]
            prev += said_recent(8)
            for p in prev:
                p = str(p or "").strip()
                if not p:
                    continue
                # 短句用更严格的阈值；长句允许一点措辞变化，但仍然挡住模板复读
                limit = 0.55 if min(len(p), len(t)) <= 16 else 0.62
                if p == t or difflib.SequenceMatcher(None, p, t).ratio() > limit:
                    return True
            return False

        def on_api_ok(self, txt):
            # 停止生成或被新请求取代后，旧线程晚到的结果直接丢掉
            try:
                if self.sender() is not None and self.worker is not None and self.sender() is not self.worker:
                    return
                if self.sender() is not None and self.worker is None:
                    return
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.on_api_ok@903', gap=60)
                pass
            # 本地小模型反复说同一句：这一次改问云端，别让用户看复读
            if (CFG.get("api_mode") == "local_model" and not self._escalated
                    and self._cloud_ok() and self._reply_repeat(txt)):
                self._escalated = True
                log_action("聊天", "路由 · 重复转云端",
                           "本地回复=“%s”" % str(txt)[:80], "ok")
                text = self.history[-1]["content"] if self.history else ""
                cfg3 = dict(self.worker.cfg) if self.worker is not None else dict(CFG)
                cfg3["_local_model"] = False
                self.worker = ChatWorker(cfg3, text, list(self.history), trace=current_flow())
                self.worker.done.connect(self.on_api_ok)
                self.worker.failed.connect(self.on_api_fail)
                self.worker.state.connect(self.on_api_state)
                self.worker.tool_requested.connect(self.on_tool_requested)
                self.worker.start()
                return
            self._escalated = False
            self.input.setEnabled(True)
            self._set_busy(False)
            self.reply_out(txt)

        def on_api_fail(self, msg):
            try:
                if self.sender() is not None and self.worker is not None and self.sender() is not self.worker:
                    return
                if self.sender() is not None and self.worker is None:
                    return
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.on_api_fail@932', gap=60)
                pass
            log_action("大模型", "回复失败 · 转另一路或预置台词", str(msg)[:200], "failed")
            # 本地失败且云端可用：自动换一路再试一次，别让用户只看到“连不上”。
            worker = self.worker
            was_local = bool(getattr(worker, "cfg", {}).get("_local_model"))
            if (worker is not None and self._auto_retry < 1
                    and CFG.get("auto_cloud_fallback", True)):
                text = self.history[-1]["content"] if self.history else ""
                if was_local and self._cloud_ok():
                    self._auto_retry = 1
                    self.append_sys("（本地模型这次没接住，换云端再试一次）")
                    log_action("聊天", "路由 · 本地失败转云端",
                               "原因=%s" % str(msg)[:100], "ok")
                    cfg3 = dict(worker.cfg)
                    cfg3["_local_model"] = False
                    self.worker = ChatWorker(cfg3, text, list(self.history), trace=current_flow())
                    self.worker.done.connect(self.on_api_ok)
                    self.worker.failed.connect(self.on_api_fail)
                    self.worker.state.connect(self.on_api_state)
                    self.worker.tool_requested.connect(self.on_tool_requested)
                    self.worker.start()
                    return
                if (not was_local) and local_llm.can_run_local():
                    self._auto_retry = 1
                    self.append_sys("（云端这次没接住，换本地小模型再试一次）")
                    log_action("聊天", "路由 · 云端失败转本地",
                               "原因=%s" % str(msg)[:100], "ok")
                    cfg3 = dict(worker.cfg)
                    cfg3["_local_model"] = True
                    self.worker = ChatWorker(cfg3, text, list(self.history), trace=current_flow())
                    self.worker.done.connect(self.on_api_ok)
                    self.worker.failed.connect(self.on_api_fail)
                    self.worker.state.connect(self.on_api_state)
                    self.worker.tool_requested.connect(self.on_tool_requested)
                    self.worker.start()
                    return
            self.input.setEnabled(True)
            self._set_busy(False)
            self.pet.clear_status()
            self.append_sys("（连不上模型：%s，先用预置台词）" % msg.replace("<", "&lt;"))
            try:
                self.lb_cost.setText("本次用预置台词 · 不耗云端额度")
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.on_api_fail@975', gap=60)
                pass
            self.reply_out(local_reply(self.history[-1]["content"] if self.history else ""))

        def _say_reply(self, text):
            """聊天和语音交互的回复一律朗读；是否真正出声仍由 tts_engine 决定。"""
            try:
                self.pet.speaker.say(str(text).replace("（", "").replace("）", ""),
                                     interrupt=True)
            except Exception as e:
                log_action("语音合成", "朗读调用失败", type(e).__name__ + ": " + str(e)[:120], "failed")

        def reply_out(self, txt):
            log_action("回复", "回复 · 输出给用户",
                       "“%s” · %d 字 · 界面=%s · 语音=%s" % (
                           str(txt)[:160], len(str(txt)),
                           "聊天窗" if self.isVisible() else "头顶气泡",
                           "开" if CFG.get("tts_enabled", True) and CFG.get("tts_engine") != "off" else "关"),
                       "ok")
            diary_add("小羽", txt)
            self.pet.clear_status()
            self.history.append({"role": "assistant", "content": txt})
            self._trim_history()
            if self.isVisible():
                self.append_pet(txt)
            else:
                # 语音陪聊不弹窗，答案直接走气泡
                self.pet.bubble.show_text(txt, self.pet.tail_point(), 5000, speak=False)
            self._say_reply(txt)
            try:
                self.pet.show_sticker(txt)
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.reply_out@1006', gap=60)
                pass
            try:
                alert = cost_budget_alert()
                if alert:
                    self.append_sys("（%s）" % alert)
                    self.pet.bubble.show_text(alert, self.pet.tail_point(), 6000,
                                              source="费用控制")
            except Exception:
                softlog.log_exception('chat_ui.build.ChatWindow.reply_out@1014', gap=60)
                pass
            if getattr(self.pet, "wake_on", False):
                QTimer.singleShot(3200, lambda: self.pet._wake_resume(0))

    return ChatWindow
