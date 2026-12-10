# -*- coding: utf-8 -*-
"""首次使用功能地图与任务成果库两个小窗口。

从 main.py 拆出；本地成果记录函数仍由 build(globals()) 注入。
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QMessageBox,
                             QPushButton, QTextBrowser, QVBoxLayout)

from ui_kit import STYLE_SET, _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class GuideDialog(_OutsideCloseMixin, QDialog):
    """首次使用引导：一张功能地图，点任意一块直接去用。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 功能地图")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(640, 520, pet))
        self.setMinimumSize(620, 500)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(10)
        title = QLabel("小羽能陪你做什么")
        title.setStyleSheet("font-size:18px;font-weight:600;color:#6b4130;")
        v.addWidget(title)
        tip = QLabel("第一次用可以从这里开始，之后都在右键菜单里找。")
        tip.setStyleSheet("color:#8b7663;font-size:12px;")
        tip.setWordWrap(True)
        v.addWidget(tip)
        # 首次就把“聊天现在靠什么”说清楚，免得以为话术少是坏了
        try:
            _ai_note = ""
            if str(CFG.get("api_mode") or "") == "local":
                _ai_note = ("本地小模型还没就绪，聊天先用预置台词；"
                            "在「设置 → 模型」启用本地模型或填自己的 Key。")
            if _ai_note:
                # 模型和运行时随包时，第一眼就告诉对方：不用下载也能用
                try:
                    try:
                        import local_llm as _llm
                    except Exception:
                        _llm = globals().get("local_llm")
                    if _llm is not None and _llm.can_run_local() \
                            and str(CFG.get("api_mode") or "") != "local_model":
                        _ai_note += ("包内已带本地小模型（183MB 模型 + 运行库），"
                                     "在「设置 → 模型」选「本地 MNN-Pocket」即可直接启用，不用下载。")
                except Exception:
                    _ = None
                note = QLabel(_ai_note)
                note.setStyleSheet("color:#9a6a4d;font-size:12px;background:#fdf1e6;"
                                   "border-radius:8px;padding:8px;")
                note.setWordWrap(True)
                v.addWidget(note)
        except Exception:
            _ = None

        grid = QGridLayout()
        grid.setSpacing(8)
        feats = [
            ("聊天", "打字 / 语音聊两句", self._chat),
            ("领域展开", "全屏星海 / 雨夜 / 极光", self._domain),
            ("私教计划", "7 天学习与练习安排", self._tutor),
            ("场景卡片", "一键跑工作流", self._scene),
            ("备忘与日记", "本地备忘、近 7 天日记", self._notes),
            ("设置", "模型 / 语音 / 外观 / 内存", self._settings),
            ("体检与日志", "日志 / 自检 / 诊断", self._health),
        ]
        for i, (name, desc, handler) in enumerate(feats):
            b = QPushButton("%s\n%s" % (name, desc))
            b.setMinimumHeight(72)
            b.setStyleSheet(
                "QPushButton{text-align:left;padding:10px 12px;background:#fffaf5;"
                "border:1px solid #ead9cc;border-radius:10px;color:#5b4334;font-size:13px;}"
                "QPushButton:hover{background:#fff0e2;border-color:#dfb79d;}")
            b.clicked.connect(handler)
            grid.addWidget(b, i // 2, i % 2)
        v.addLayout(grid, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        b_close = QPushButton("开始用")
        b_close.clicked.connect(self.accept)
        row.addWidget(b_close)
        v.addLayout(row)
        attach_outside_close(self)

    def _go(self, fn):
        self.accept()
        QTimer.singleShot(0, fn)

    def _chat(self):
        self._go(self.pet.open_chat)

    def _domain(self):
        self._go(lambda: self.pet.start_domain())

    def _tutor(self):
        self._go(self.pet.open_tutor)

    def _scene(self):
        self._go(self.pet.open_scenes)

    def _notes(self):
        self._go(self.pet.open_notes)

    def _settings(self):
        self._go(self.pet.open_settings)

    def _health(self):
        self._go(self.pet.open_health_log)


class TaskCenterDialog(_OutsideCloseMixin, QDialog):
    """任务面板 / 成果库：最近做过什么、结果在哪，都能回看。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 任务与成果")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(560, 430, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("只存本机，最多 120 条；截图保存路径、备忘、提醒结果都会留在这里。")
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.lst = QListWidget()
        self.lst.setStyleSheet("QListWidget{background:#fff;border:1px solid #eadfd2;"
                               "border-radius:8px;padding:4px;}")
        self.lst.currentRowChanged.connect(self._show_detail)
        v.addWidget(self.lst, 1)
        self.detail = QTextBrowser()
        self.detail.setFixedHeight(130)
        self.detail.setStyleSheet("background:#fbf7f1;border:1px solid #eadfd2;"
                                  "border-radius:8px;padding:6px;")
        v.addWidget(self.detail)
        row = QHBoxLayout()
        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self.reload)
        row.addWidget(btn_refresh)
        btn_clear = QPushButton("清空记录")
        btn_clear.clicked.connect(self._clear)
        row.addWidget(btn_clear)
        row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        row.addWidget(btn_close)
        v.addLayout(row)
        self.reload()
        attach_outside_close(self)

    def reload(self):
        self.lst.clear()
        self._records = list(reversed(_history_list()))
        if not self._records:
            item = QListWidgetItem("还没有记录。让小羽做件事，或跑一张场景卡片。")
            item.setFlags(Qt.NoItemFlags)
            self.lst.addItem(item)
            self.detail.setPlainText("")
            return
        for i, rec in enumerate(self._records):
            text = "%s  %s\n%s" % (rec.get("time", ""), rec.get("title", ""),
                                    str(rec.get("detail", ""))[:90])
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, i)
            self.lst.addItem(item)
        self.lst.setCurrentRow(0)

    def _show_detail(self, row):
        try:
            idx = self.lst.item(row).data(Qt.UserRole)
            if idx is None:
                return
            rec = self._records[idx]
            self.detail.setPlainText("时间：%s\n动作：%s\n状态：%s\n\n%s" % (
                rec.get("time", ""), rec.get("title", ""), rec.get("status", ""),
                rec.get("detail", "")))
        except Exception:
            self.detail.setPlainText("")

    def _clear(self):
        if QMessageBox.question(self, PET_NAME, "清空本机成果记录？（不会删截图或备忘）",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        clear_action_history()
        self.reload()


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return GuideDialog, TaskCenterDialog
