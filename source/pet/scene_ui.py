# -*- coding: utf-8 -*-
"""场景卡片与场景执行面板。

从 main.py 拆出；场景定义、工具调度、成果库和日志仍由 build(globals()) 注入。
"""
from __future__ import annotations

from PyQt5 import QtWidgets
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QCursor
from PyQt5.QtWidgets import (QApplication, QDialog, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QProgressBar, QPushButton,
                             QVBoxLayout)

from ui_kit import STYLE_SET, _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class SceneDialog(_OutsideCloseMixin, QDialog):
    """场景卡片：把一串工具打包成一次点击，全部走本机已有能力。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 场景卡片")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(560, 520, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("点一张卡片，小羽就把这串动作依次做完；每步结果都会如实显示，"
                     "不支持的接口不会假装成功。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#6b4130;font-size:14px;font-weight:600;")
        v.addWidget(tip)
        self.lb_status = QLabel("")
        self.lb_status.setWordWrap(True)
        self.lb_status.setStyleSheet("color:#6f5a49;font-size:12px;background:#fffdfb;"
                                     "border:1px solid #eadfd2;border-radius:8px;"
                                     "padding:7px 9px;")
        v.addWidget(self.lb_status)
        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, scene in enumerate(SCENE_CARDS):
            b = QPushButton("%s\n%s" % (scene["title"], scene["desc"]))
            b.setMinimumHeight(66)
            b.setStyleSheet("QPushButton{background:#fff;border:1px solid #e7cfc2;"
                            "border-radius:10px;color:#5d4433;text-align:left;"
                            "padding:8px 10px;font-size:12px;}"
                            "QPushButton:hover{background:#fff1e8;border-color:#e0a98f;}")
            b.clicked.connect(lambda _=False, s=scene: self._pick(s))
            grid.addWidget(b, idx // 2, idx % 2)
        v.addLayout(grid, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        row.addWidget(btn_close)
        v.addLayout(row)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_status)
        self._timer.start()
        self._update_status()
        attach_outside_close(self)

    def _update_status(self):
        pet = self.pet
        focus = pet.focus_left_text() if getattr(pet, "focus_on", False) else "未开始"
        try:
            theme = extras.THEMES[extras.theme_index(getattr(pet, "theme", "default"))][0]
        except Exception:
            theme = "原色"
        paused = getattr(pet, "media_paused", None)
        media = "未记录" if paused is None else ("已暂停" if paused else "播放中")
        self.lb_status.setText("当前音量：%s    专注剩余：%s\n主题：%s    媒体：%s"
                               % (system_volume_text(), focus, theme, media))

    def showEvent(self, ev):
        super().showEvent(ev)
        self._update_status()

    def closeEvent(self, ev):
        self._timer.stop()
        super().closeEvent(ev)

    def _pick(self, scene):
        self.accept()
        self.pet.run_scene(scene)


class _SceneCard(QFrame):
    """场景窗的实心底卡片；点空白/文字等非按钮区域直接关窗。"""

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.window().close()
            ev.accept()
            return
        super().mousePressEvent(ev)


class SceneRunnerDialog(_OutsideCloseMixin, QDialog):
    """场景执行面板：逐条显示进度，失败继续跑完，最后给明确结果。"""

    def __init__(self, pet, scene):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.scene = scene
        self.steps = list(scene.get("steps") or [])
        self.idx = 0
        self.fail = 0
        self.cancelled = False
        self._finished = False
        self._lines = []
        self.flow = current_flow() or begin_flow("scene", 120)
        self.setWindowTitle(PET_NAME + " · " + scene.get("title", "场景"))
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(*dialog_size(430, 260, pet))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.card = _SceneCard()
        self.card.setObjectName("sceneCard")
        self.card.setAttribute(Qt.WA_StyledBackground, True)
        root.addWidget(self.card)

        v = QVBoxLayout(self.card)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(10)

        self.lb_title = QLabel(scene.get("title", "场景"))
        self.lb_title.setObjectName("sceneTitle")
        self.lb_title.setWordWrap(True)
        self.lb_title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        v.addWidget(self.lb_title)

        self.lb_state = QLabel("准备开始…")
        self.lb_state.setObjectName("sceneState")
        self.lb_state.setWordWrap(True)
        self.lb_state.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        v.addWidget(self.lb_state)

        self.bar = QProgressBar()
        self.bar.setRange(0, max(1, len(self.steps)))
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        v.addWidget(self.bar)

        self.lb_log = QLabel("一步一步来，结果会如实显示。")
        self.lb_log.setObjectName("sceneLog")
        self.lb_log.setWordWrap(True)
        self.lb_log.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.lb_log.setMinimumHeight(72)
        self.lb_log.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        v.addWidget(self.lb_log, 1)

        self._text_effects = []
        for lab in (self.lb_title, self.lb_state, self.lb_log):
            eff = QtWidgets.QGraphicsDropShadowEffect(lab)
            eff.setBlurRadius(4)
            eff.setOffset(0, 1)
            lab.setGraphicsEffect(eff)
            self._text_effects.append(eff)

        foot = QHBoxLayout()
        foot.setSpacing(20)
        foot.addStretch(1)
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setObjectName("sceneStop")
        self.btn_stop.setFixedSize(82, 30)
        self.btn_stop.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_stop.clicked.connect(self._stop)
        foot.addWidget(self.btn_stop)
        self.btn_close = QPushButton("关闭")
        self.btn_close.setObjectName("sceneClose")
        self.btn_close.setFixedSize(92, 30)
        self.btn_close.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_close.clicked.connect(self.accept)
        self.btn_close.setEnabled(False)
        foot.addWidget(self.btn_close)
        v.addLayout(foot)

        self._card_dark = False
        self._apply_theme(False)
        QTimer.singleShot(260, self._step)
        attach_outside_close(self)

    def _theme(self, dark):
        if dark:
            return {
                "bg": "transparent", "border": "transparent",
                "accent": "#e0a080",
                "title": "#ffeede", "state": "#ead7c7", "log": "#dfc9b7",
                "stop_bg": "#17FFFFFF",
                "stop_border": "#73E0A080",
                "stop_text": "#ffeede",
                "close_bg": "#d98f70", "close_text": "#2b1b12",
                "close_hover": "#e3a084",
                "track": "#2EFFFFFF", "chunk": "#d98f70",
                "disabled_bg": "#0DFFFFFF",
                "disabled_text": "#59FFEEDE",
                "disabled_border": "#2EBEA08C",
            }
        return {
            "bg": "transparent", "border": "transparent",
            "accent": "#e8a888",
            "title": "#5b3d2b", "state": "#75523f", "log": "#624838",
            "stop_bg": "#6BFFFAF6",
            "stop_border": "#85BE967D",
            "stop_text": "#6d3f2a",
            "close_bg": "#e8a888", "close_text": "#4a2b1e",
            "close_hover": "#df9679",
            "track": "#29785A46", "chunk": "#e8a888",
            "disabled_bg": "#24FFFFFF",
            "disabled_text": "#475B3D2B",
            "disabled_border": "#29967058",
        }

    def _apply_theme(self, dark):
        self._card_dark = bool(dark)
        c = self._theme(self._card_dark)
        self._colors = c
        self.setStyleSheet("""
            QDialog { background: transparent; }
            QFrame#sceneCard {
                background:transparent; border:none;
            }
            QLabel#sceneTitle { color:%(title)s; font-size:15px; font-weight:700; background:transparent; }
            QLabel#sceneState { color:%(state)s; font-size:12px; font-weight:600; background:transparent; }
            QLabel#sceneLog { color:%(log)s; font-size:12px; background:transparent; padding:4px 2px; }
            QPushButton#sceneStop {
                background:%(stop_bg)s; border:1px solid %(stop_border)s;
                border-radius:15px; color:%(stop_text)s; font-size:12px; padding:0;
            }
            QPushButton#sceneStop:hover { border-color:%(accent)s; }
            QPushButton#sceneStop:disabled {
                background:%(disabled_bg)s; border-color:%(disabled_border)s; color:%(disabled_text)s;
            }
            QPushButton#sceneClose {
                background:%(close_bg)s; border:none; border-radius:15px;
                color:%(close_text)s; font-size:12px; font-weight:600; padding:0;
            }
            QPushButton#sceneClose:hover { background:%(close_hover)s; }
            QPushButton#sceneClose:disabled {
                background:%(disabled_bg)s; color:%(disabled_text)s;
            }
            QProgressBar { background:%(track)s; border:none; border-radius:4px; }
            QProgressBar::chunk { background:%(chunk)s; border-radius:4px; }
        """ % c)
        shadow = QColor(0, 0, 0, 190) if self._card_dark else QColor(255, 255, 255, 200)
        for eff in getattr(self, "_text_effects", []):
            eff.setColor(shadow)
        self.update()

    def _desktop_luminance(self):
        """取窗口四周的桌面平均亮度；窗口自身区域排除，避免把卡片颜色算进去。"""
        try:
            import privacy_guard
            if privacy_guard.check()[0]:
                return None       # 密码场景下连亮度都不采，直接用默认配色
        except Exception:
            _ = None
        try:
            scr = self.screen() or QApplication.primaryScreen()
            geo = scr.geometry()
            img = scr.grabWindow(0)
            if img.isNull():
                return None
            small = img.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).toImage()
            fg = self.frameGeometry()
            total = 0.0
            count = 0
            for yy in range(small.height()):
                py = geo.top() + int((yy + 0.5) * geo.height() / small.height())
                for xx in range(small.width()):
                    px = geo.left() + int((xx + 0.5) * geo.width() / small.width())
                    if fg.adjusted(-6, -6, 6, 6).contains(px, py):
                        continue
                    col = small.pixelColor(xx, yy)
                    total += (0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()) / 255.0
                    count += 1
            if not count:
                return None
            return total / count
        except Exception:
            return None

    def _refresh_theme(self):
        lum = self._desktop_luminance()
        # 透明底没有卡片，文字直接压在桌面上：桌面亮 -> 深色字；桌面暗 -> 浅色字。
        self._apply_theme(bool(lum is not None and lum < 0.55))

    def showEvent(self, ev):
        super().showEvent(ev)
        self._refresh_theme()

    def _append(self, text):
        self._lines.append(str(text))
        self._lines = self._lines[-3:]
        self.lb_log.setText("\n".join(self._lines))

    def _step(self):
        if self.cancelled or self._finished:
            return
        if self.idx >= len(self.steps):
            self._finish()
            return
        tool, args, label = self.steps[self.idx]
        set_flow(self.flow, 120)
        log_action("场景卡片", "处理 · 第 %d/%d 步" % (self.idx + 1, len(self.steps)),
                   "步骤=“%s” · 工具=%s" % (label, tool), "ok")
        self.lb_state.setText("正在：%s" % label)
        self._append("▶ %s" % label)
        QApplication.processEvents()
        # processEvents 会把“停止/关窗”的点击也派发进来；这之后必须再确认一次，
        # 否则用户已经取消，工具还会继续往桌面上执行。
        if self.cancelled or self._finished:
            return
        old_trigger = getattr(self.pet, "_log_trigger", "内部")
        try:
            self.pet._log_trigger = "场景 · " + self.scene.get("title", "")
            result = self.pet.run_ai_tool(tool, dict(args or {}))
        except Exception as e:
            result = "工具没做成：" + type(e).__name__ + " " + str(e)[:80]
        finally:
            try:
                self.pet._log_trigger = old_trigger
            except Exception:
                softlog.log_exception('scene_ui.SceneRunnerDialog._step', gap=60)
        bad = any(k in str(result) for k in ("失败", "没成", "没找到", "不支持",
                                            "没调成", "打不开", "超时", "取消了"))
        if bad:
            self.fail += 1
        add_action_history("场景 · %s · %s" % (self.scene.get("title", ""), label),
                           result, "failed" if bad else "ok")
        log_action("场景卡片", "结果 · 步骤%s" % ("没成" if bad else "完成"),
                   "步骤=“%s” · 结果=“%s”" % (label, str(result)[:160]),
                   "failed" if bad else "ok")
        self._append("  %s" % str(result)[:220])
        self.idx += 1
        self.bar.setValue(self.idx)
        if self.pet.task_win is not None and self.pet.task_win.isVisible():
            try:
                self.pet.task_win.reload()
            except Exception:
                softlog.log_exception('scene_ui.SceneRunnerDialog._step.reload', gap=60)
        if self.idx < len(self.steps):
            QTimer.singleShot(360, self._step)
        else:
            QTimer.singleShot(200, self._finish)

    def _finish(self):
        if self._finished:
            return
        self._finished = True
        if self.cancelled:
            return
        self.btn_stop.setEnabled(False)
        self.btn_close.setEnabled(True)
        total = len(self.steps)
        if self.fail:
            self.lb_state.setText("跑完了：%d/%d 步完成，%d 步没成（已如实记在成果库）"
                                  % (total - self.fail, total, self.fail))
        else:
            self.lb_state.setText("全部完成：%d 步" % total)
        add_action_history("场景 · " + self.scene.get("title", ""),
                           self.lb_state.text(),
                           "failed" if self.fail else "ok")
        set_flow(self.flow, 120)
        log_action("场景卡片", "结果 · 场景跑完", self.lb_state.text(),
                   "failed" if self.fail else "ok")
        try:
            if not self.pet.domain_on:
                self.pet.bubble.show_text(self.scene.get("title", "") + "：" +
                                          self.lb_state.text(),
                                          self.pet.tail_point(), 5000)
        except Exception:
            softlog.log_exception('scene_ui.SceneRunnerDialog._finish', gap=60)

    def _stop(self):
        self.cancelled = True
        self.lb_state.setText("已停止；已经做完的步骤保留，后面没跑的不会再跑。")
        self.btn_stop.setEnabled(False)
        self.btn_close.setEnabled(True)

    def closeEvent(self, ev):
        self.cancelled = True
        super().closeEvent(ev)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return SceneDialog, SceneRunnerDialog
