# -*- coding: utf-8 -*-
"""快捷控制面板：音量、亮度、专注、场景和常用入口。

从 main.py 拆出；音量和亮度的系统接口、场景卡片与配置仍由 build(globals()) 注入。
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QApplication, QDialog, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QPushButton, QVBoxLayout)

from ui_kit import STYLE_SET, _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class QuickPanelDialog(_OutsideCloseMixin, QDialog):
    """快捷控制：音量、亮度、专注、截屏批注和备忘，一个窗口搞定。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 快捷控制")
        self.setStyleSheet(STYLE_SET)
        w, h = dialog_size(400, 520, pet)
        self.setFixedSize(w, h)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)

        tip = QLabel("常用开关放这里；接口不支持时会在下面如实提示，不会假装成功。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#6b4130;font-size:13px;font-weight:600;")
        v.addWidget(tip)

        self.lb_vol = QLabel("")
        self.lb_vol.setStyleSheet("color:#6f5a49;font-size:12px;background:#fffdfb;"
                                  "border:1px solid #eadfd2;border-radius:8px;padding:6px 9px;")
        v.addWidget(self.lb_vol)

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("音量"))
        for text, slot in (("静音", lambda _=False: self._mute()),
                           ("10%", lambda _=False: self._vol_to(10)),
                           ("80%", lambda _=False: self._vol_to(80)),
                           ("+10%", lambda _=False: self._vol(10)),
                           ("-10%", lambda _=False: self._vol(-10))):
            b = QPushButton(text)
            # 五个按钮挤在 400px 的固定面板里：缩小左右内边距，避免右侧被裁掉。
            b.setStyleSheet("QPushButton{padding:4px 6px;font-size:12px;}")
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("亮度"))
        for text, slot in (("10%", lambda _=False: self._bright(10)),
                           ("80%", lambda _=False: self._bright(80)),
                           ("100%", lambda _=False: self._bright(100)),
                           ("+10%", lambda _=False: self._bright_delta(10)),
                           ("-10%", lambda _=False: self._bright_delta(-10))):
            b = QPushButton(text)
            b.setStyleSheet("QPushButton{padding:4px 6px;font-size:12px;}")
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        self.lb_msg = QLabel("")
        self.lb_msg.setWordWrap(True)
        self.lb_msg.setStyleSheet("color:#7d5c4a;font-size:13px;font-weight:600;")
        v.addWidget(self.lb_msg)

        self.lb_focus = QLabel("")
        self.lb_focus.setStyleSheet("color:#6f5a49;font-size:12px;background:#fffdfb;"
                                    "border:1px solid #eadfd2;border-radius:8px;padding:6px 9px;")
        v.addWidget(self.lb_focus)

        scene_tip = QLabel("场景（点一下就跑完，结果会如实显示）")
        scene_tip.setStyleSheet("color:#6b4130;font-size:12px;font-weight:600;")
        v.addWidget(scene_tip)
        scene_grid = QGridLayout()
        scene_grid.setSpacing(4)
        for idx, scene in enumerate(SCENE_CARDS):
            short = scene["title"].replace("模式", "")
            b = QPushButton(short)
            b.setMinimumHeight(28)
            b.setStyleSheet("QPushButton{padding:2px 4px;font-size:12px;}")
            b.setToolTip(scene["desc"])
            b.clicked.connect(lambda _=False, s=scene: self._run_scene(s))
            scene_grid.addWidget(b, idx // 4, idx % 4)
        v.addLayout(scene_grid)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color:#e6d6c8;background:#e6d6c8;max-height:1px;")
        v.addWidget(sep)
        sep_tip = QLabel("常用操作")
        sep_tip.setStyleSheet("color:#8b6a55;font-size:12px;font-weight:600;")
        v.addWidget(sep_tip)

        row = QHBoxLayout()
        row.setSpacing(6)
        b = QPushButton("保持唤醒 30 分")
        b.clicked.connect(lambda _=False: self._awake())
        row.addWidget(b)
        b = QPushButton("剪贴板")
        b.clicked.connect(lambda _=False: self._clip())
        row.addWidget(b)
        v.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_focus = QPushButton("开始专注")
        self.btn_focus.clicked.connect(self._toggle_focus)
        row.addWidget(self.btn_focus)
        self.btn_status = QPushButton("电脑状态")
        self.btn_status.setToolTip("只读 CPU / 内存 / 电量，不在这里卡着收内存")
        self.btn_status.clicked.connect(self._status)
        row.addWidget(self.btn_status)
        b = QPushButton("截图批注")
        b.clicked.connect(self._annot)
        row.addWidget(b)
        v.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(6)
        b = QPushButton("备忘便签")
        b.clicked.connect(self._notes)
        row.addWidget(b)
        b = QPushButton("设置")
        b.clicked.connect(self._settings)
        row.addWidget(b)
        b = QPushButton("关闭")
        b.clicked.connect(self.accept)
        row.addWidget(b)
        v.addLayout(row)
        v.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()
        self._refresh()
        attach_outside_close(self)

    def _refresh(self):
        state = system_volume_state()
        vol = "读不到" if state is None else "%d%%%s" % (
            state[0], "（静音）" if state[1] else "")
        focus = self.pet.focus_left_text() if getattr(self.pet, "focus_on", False) else "未开始"
        stats = self.pet.focus_stats_text() if hasattr(self.pet, "focus_stats_text") else ""
        self.lb_vol.setText("当前音量：%s" % vol)
        self.lb_focus.setText("专注：%s%s" % (focus, ("    " + stats) if stats else ""))
        self.btn_focus.setText("结束专注" if getattr(self.pet, "focus_on", False) else "开始专注")

    def _vol_to(self, pct):
        state = system_volume_state()
        msg = self._tool("set_volume", {"percent": int(pct),
                                        "mute": bool(state[1]) if state else False})
        self.lb_msg.setText(str(msg))
        self._refresh()

    def _vol(self, delta):
        state = system_volume_state()
        if state is None:
            self.lb_msg.setText("这台电脑读不到音量接口，先用键盘音量键。")
            return
        target = max(0, min(100, state[0] + delta))
        msg = self._tool("set_volume", {"percent": target, "mute": state[1]})
        self.lb_msg.setText(str(msg))
        self._refresh()

    def _mute(self):
        state = system_volume_state()
        if state is None:
            self.lb_msg.setText("这台电脑读不到音量接口，先用键盘音量键。")
            return
        msg = self._tool("set_volume", {"percent": state[0], "mute": not state[1]})
        self.lb_msg.setText(str(msg))
        self._refresh()

    def _bright(self, pct):
        msg = self._tool("set_brightness", {"percent": pct})
        self.lb_msg.setText(str(msg))
        try:
            CFG["last_brightness"] = int(pct)
            save_cfg(CFG)
        except Exception:
            softlog.log_exception('quick_panel._bright', gap=60)

    def _bright_delta(self, delta):
        now = system_brightness_state()
        if now is None:
            now = CFG.get("last_brightness")
        if now is None:
            self.lb_msg.setText("这台电脑读不到当前亮度，先点 10% / 100% 定一个档位。")
            return
        self._bright(max(0, min(100, int(now) + int(delta))))

    def _tool(self, name, args):
        old = getattr(self.pet, "_log_trigger", "内部")
        self.pet._log_trigger = "快捷控制"
        try:
            return self.pet.run_ai_tool(name, args)
        finally:
            self.pet._log_trigger = old

    def _toggle_focus(self):
        self.pet.toggle_focus()
        self._refresh()

    def _awake(self):
        msg = self._tool("keep_awake", {"minutes": 30})
        self.lb_msg.setText(str(msg))

    def _run_scene(self, scene):
        self.accept()
        self.pet.run_scene(scene)

    def _clip(self):
        self.accept()
        if hasattr(self.pet, "open_clipboard"):
            self.pet.open_clipboard()

    def _status(self):
        # run_ai_tool 是同步调用（可能起子进程查硬件）；processEvents 期间用户还能
        # 再点一次按钮，这里用标志位挡住重入，避免两次查询叠在同一个事件循环里。
        if getattr(self, "_status_busy", False):
            return
        self._status_busy = True
        try:
            self.btn_status.setEnabled(False)
        except Exception as exc:
            _ = exc
        old = getattr(self.pet, "_log_trigger", "内部")
        self.pet._log_trigger = "快捷控制"
        self.lb_msg.setText("正在读 CPU / 内存 / 电量…")
        QApplication.processEvents()
        try:
            # 只读状态，不在这里同步收内存，避免点一下卡好几秒。
            text = self.pet.run_ai_tool("get_system_status", {})
        finally:
            self.pet._log_trigger = old
            self._status_busy = False
            try:
                self.btn_status.setEnabled(True)
            except Exception as exc:
                _ = exc          # 面板可能在查询期间已经被关掉销毁了
        self.lb_msg.setText(str(text or "系统状态读不到"))

    def _annot(self):
        self.accept()
        self.pet.open_annotator()

    def _notes(self):
        self.accept()
        self.pet.open_notes()

    def _settings(self):
        self.accept()
        self.pet.open_settings()

    def closeEvent(self, ev):
        self._timer.stop()
        super().closeEvent(ev)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return QuickPanelDialog
