# -*- coding: utf-8 -*-
"""链接解析窗口：后台展开短链、抓标题摘要，结果可复制/打开。

从 main.py 拆出；链接解析、日志与日记由 build(globals()) 注入。
"""
from __future__ import annotations

import webbrowser

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QTextBrowser, QVBoxLayout)

import softlog
from ui_kit import (SCROLLBAR_QSS, STYLE_SET, _OutsideCloseMixin,
                    attach_outside_close)


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
class LinkWorker(QThread):
    done = pyqtSignal(dict)

    def __init__(self, url, hint=""):
        super().__init__()
        self.url = url
        self.hint = hint

    def run(self):
        try:
            self.done.emit(parse_link(self.url, self.hint))
        except Exception as e:
            self.done.emit({"ok": False, "url": self.url, "final": self.url,
                            "site": url_site(self.url), "title": "", "desc": "",
                            "err": type(e).__name__ + ": " + str(e)[:80]})


class LinkDialog(_OutsideCloseMixin, QDialog):
    """万能链接解析：抖音/B站/公众号/小红书短链先展开，再抓标题和摘要。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.worker = None
        self.result = None
        self.setWindowTitle(PET_NAME + " · 链接解析")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(520, 420, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("粘贴分享链接就行，短链会自动展开；解析只看公开页面，不用登录。")
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        tip.setWordWrap(True)
        v.addWidget(tip)
        row = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("粘贴链接，或整段「复制打开抖音… https://…」分享文案")
        clip = QApplication.clipboard().text().strip()
        if find_link(clip):
            self.ed.setText(clip[:600])
        row.addWidget(self.ed, 1)
        self.btn_parse = QPushButton("解析")
        self.btn_parse.clicked.connect(self.parse)
        row.addWidget(self.btn_parse)
        v.addLayout(row)
        self.out = QTextBrowser()
        self.out.setStyleSheet(
            "QTextBrowser{background:#fff;border:1px solid #e7cfc2;border-radius:8px;"
            "font-size:12px;}" + SCROLLBAR_QSS)
        self.out.setPlainText("粘贴链接后点「解析」。")
        v.addWidget(self.out, 1)
        bottom = QHBoxLayout()
        btn_copy = QPushButton("复制结果")
        btn_copy.clicked.connect(self.copy_result)
        bottom.addWidget(btn_copy)
        btn_open = QPushButton("打开链接")
        btn_open.clicked.connect(self.open_link)
        bottom.addWidget(btn_open)
        bottom.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.reject)
        bottom.addWidget(btn_close)
        v.addLayout(bottom)
        attach_outside_close(self)
        self.ed.returnPressed.connect(self.parse)

    def closeEvent(self, ev):
        worker = getattr(self, "worker", None)
        if worker is not None:
            try:
                if worker.isRunning():
                    worker.wait(800)
                if worker.isRunning():
                    worker.terminate()
                    worker.wait(400)
            except Exception:
                softlog.log_exception('main.LinkDialog.closeEvent@6757', gap=60)
                pass
            try:
                worker.deleteLater()
            except Exception:
                softlog.log_exception('main.LinkDialog.closeEvent@6761', gap=60)
                pass
            self.worker = None
        super().closeEvent(ev)

    def parse(self):
        raw = self.ed.text().strip()
        url = find_link(raw) or raw
        if not url:
            self.out.setPlainText("先贴一条链接。")
            return
        hint = share_hint(raw)
        self.btn_parse.setEnabled(False)
        self.out.setPlainText("解析中…（短链要跳一次，最多十几秒）")
        begin_flow("link", 120)
        log_action("链接解析", "触发 · 开始解析",
                   "链接=%s · 分享文案=%d字" % (url[:200], len(hint)), "ok")
        self.worker = LinkWorker(url, hint)
        self.worker.done.connect(self.on_done)
        self.worker.start()

    def on_done(self, res):
        self.result = res
        self.btn_parse.setEnabled(True)
        self.out.setPlainText(link_text(res))
        log_action("链接解析", "结果 · 解析完成" if res.get("ok") else "结果 · 解析失败",
                   "站点=%s · 标题=%s · 摘要=%d字 · %s" % (
                       res.get("site", ""), res.get("title", "")[:80],
                       len(res.get("desc", "") or ""), res.get("err", "")[:80]),
                   "ok" if res.get("ok") else "failed")
        if res.get("ok"):
            diary_add("链接", "%s｜%s" % (res.get("title") or res.get("site"),
                                          (res.get("desc") or "")[:80]))

    def copy_result(self):
        QApplication.clipboard().setText(self.out.toPlainText())

    def open_link(self):
        url = (self.result or {}).get("final") or find_link(self.ed.text())
        if url:
            webbrowser.open(url)



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return LinkWorker, LinkDialog
