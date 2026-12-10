# -*- coding: utf-8 -*-
"""备忘便签与专属记忆库两个窗口。

从 main.py 拆出；动态配置、存盘和记忆整理函数仍由 build(globals()) 注入，
避免把主文件的全局状态复制一份。
"""
from __future__ import annotations

import os
import time

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPlainTextEdit, QPushButton,
                             QVBoxLayout)

from ui_kit import (STYLE_SET, _OutsideCloseMixin, attach_outside_close,
                    outside_close_common)
from pet_controllers import next_seq_id


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class NotesDialog(_OutsideCloseMixin, QDialog):
    """桌面备忘便签：只存本机，能加、能删、能清空。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 备忘便签")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(420, 460, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("只存在本机，不会上传；勾选＝做完，聊天里说「记一下……」也会记到这里。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(tip)

        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("搜备忘内容")
        self.ed_search.setClearButtonEnabled(True)
        self.ed_search.textChanged.connect(self._reload)
        v.addWidget(self.ed_search)

        self.lst = QListWidget()
        self.lst.itemChanged.connect(self._check_changed)
        v.addWidget(self.lst, 1)

        row = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("写一条备忘，回车保存")
        self.ed.returnPressed.connect(self._add)
        row.addWidget(self.ed, 1)
        b = QPushButton("记下")
        b.clicked.connect(self._add)
        row.addWidget(b)
        v.addLayout(row)

        row = QHBoxLayout()
        b = QPushButton("删除选中")
        b.clicked.connect(self._delete)
        row.addWidget(b)
        b = QPushButton("清空")
        b.clicked.connect(self._clear)
        row.addWidget(b)
        row.addStretch(1)
        b = QPushButton("关闭")
        b.clicked.connect(self.accept)
        row.addWidget(b)
        v.addLayout(row)

        self.lb_msg = QLabel("")
        self.lb_msg.setStyleSheet("color:#9a7a66;font-size:11px;")
        v.addWidget(self.lb_msg)
        self._reload()
        attach_outside_close(self)

    def _records(self):
        ns = CFG.get("notes")
        if not isinstance(ns, list):
            ns = []
            CFG["notes"] = ns
        return ns

    def _reload(self, *_):
        query = ""
        try:
            query = self.ed_search.text().strip().lower()
        except Exception:
            softlog.log_exception('memory_ui.NotesDialog._reload', gap=60)
        self._loading = True
        self.lst.clear()
        shown = done = 0
        for n in self._records():
            text = str(n.get("text", ""))
            if query and query not in text.lower():
                continue
            item = QListWidgetItem("%s  %s" % (n.get("id", ""), text))
            item.setData(Qt.UserRole, n.get("id"))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if n.get("done") else Qt.Unchecked)
            self.lst.addItem(item)
            shown += 1
            if n.get("done"):
                done += 1
        self._loading = False
        total = len(self._records())
        if not total:
            self.lb_msg.setText("现在没有备忘。")
        elif query and not shown:
            self.lb_msg.setText("没有匹配的备忘；换个词试试。")
        elif query:
            self.lb_msg.setText("筛选出 %d 条，已完成 %d 条" % (shown, done))
        else:
            self.lb_msg.setText("共 %d 条，已完成 %d 条" % (total, done))

    def _check_changed(self, item):
        if getattr(self, "_loading", False):
            return
        rid = item.data(Qt.UserRole)
        target = next((n for n in self._records()
                       if str(n.get("id")) == str(rid)), None)
        if target is None:
            return
        target["done"] = item.checkState() == Qt.Checked
        save_cfg(CFG)
        total = len(self._records())
        done = sum(1 for n in self._records() if n.get("done"))
        self.lb_msg.setText("共 %d 条，已完成 %d 条" % (total, done))

    def _add(self):
        text = self.ed.text().strip()[:200]
        if not text:
            self.lb_msg.setText("先写点什么再记。")
            return
        ns = self._records()
        nid = next_seq_id(CFG, "note_seq", ns)
        ns.append({"id": nid, "text": text, "created": time.time(), "done": False})
        save_cfg(CFG)
        self.ed.clear()
        self._reload()
        self.lb_msg.setText("记下啦：%s" % text)

    def _delete(self):
        item = self.lst.currentItem()
        if item is None:
            self.lb_msg.setText("先选中一条。")
            return
        rid = item.data(Qt.UserRole)
        ns = self._records()
        target = next((n for n in ns if str(n.get("id")) == str(rid)), None)
        if target is None:
            self._reload()
            return
        ns.remove(target)
        save_cfg(CFG)
        self._reload()
        self.lb_msg.setText("删掉啦。")

    def _clear(self):
        ns = self._records()
        if not ns:
            self.lb_msg.setText("现在没有备忘。")
            return
        if QMessageBox.question(self, PET_NAME, "清空全部备忘？",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        CFG["notes"] = []
        save_cfg(CFG)
        self._reload()
        self.lb_msg.setText("清空啦。")


class MemoryDialog(_OutsideCloseMixin, QDialog):
    """专属记忆库：一看就懂的一张纸，能改也能删，启动时自动带进对话。"""

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 专属记忆库")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(420, 380, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("一行一件事，只存在本机；启动时自动带进对话，删掉哪行她就忘掉哪件。")
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.lb_sum = QLabel(memory_summary_text())
        self.lb_sum.setStyleSheet("color:#5f5548;font-size:12px;background:#fbf7f1;"
                                  "border:1px solid #eadfd2;border-radius:6px;padding:6px;")
        self.lb_sum.setWordWrap(True)
        v.addWidget(self.lb_sum)
        self.ed = QPlainTextEdit()
        self.ed.setPlainText("\n".join(memory_notes()))
        v.addWidget(self.ed, 1)

        find = QHBoxLayout()
        self.ed_find = QLineEdit()
        self.ed_find.setPlaceholderText("按需检索：输入关键词，回车跳到命中的那条")
        self.ed_find.returnPressed.connect(self.search_notes)
        find.addWidget(self.ed_find, 1)
        btn_find = QPushButton("检索")
        btn_find.clicked.connect(self.search_notes)
        find.addWidget(btn_find)
        btn_tidy = QPushButton("自动整理")
        btn_tidy.clicked.connect(self.organize_notes)
        find.addWidget(btn_tidy)
        btn_pin = QPushButton("置顶")
        btn_pin.setToolTip("把选中的记忆挪到最前面")
        btn_pin.clicked.connect(self.pin_selected)
        find.addWidget(btn_pin)
        btn_del = QPushButton("删除")
        btn_del.setToolTip("删掉选中的记忆；没选就删当前行")
        btn_del.clicked.connect(self.delete_selected)
        find.addWidget(btn_del)
        v.addLayout(find)
        self.lb_find = QLabel("")
        self.lb_find.setStyleSheet("color:#9a8471;font-size:11px;")
        self.lb_find.setWordWrap(True)
        v.addWidget(self.lb_find)

        quick = QHBoxLayout()
        self.cb_kind = QComboBox()
        self.cb_kind.addItems(["常用应用", "常用目录", "作息", "说话风格", "喜欢", "不喜欢"])
        quick.addWidget(self.cb_kind)
        self.ed_pref = QLineEdit()
        self.ed_pref.setPlaceholderText("例如：微信 / 桌面 Downloads / 晚上10点睡")
        quick.addWidget(self.ed_pref, 1)
        btn_add = QPushButton("记一条")
        btn_add.clicked.connect(self._quick_add)
        quick.addWidget(btn_add)
        v.addLayout(quick)

        row = QHBoxLayout()
        btn_clear = QPushButton("全部忘掉")
        btn_clear.clicked.connect(self.clear_all)
        row.addWidget(btn_clear)
        btn_export = QPushButton("导出")
        btn_export.setToolTip("把当前记忆导出成 txt，方便备份或换设备")
        btn_export.clicked.connect(self.export_notes)
        row.addWidget(btn_export)
        row.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        row.addWidget(btn_cancel)
        btn_ok = QPushButton("保存")
        btn_ok.clicked.connect(self.save)
        row.addWidget(btn_ok)
        v.addLayout(row)
        self._memory_initial = self.ed.toPlainText()
        attach_outside_close(self)

    def request_outside_close(self):
        if getattr(self, "_asking", False):
            return
        if not outside_close_common(self):
            return
        if self.ed.toPlainText() == getattr(self, "_memory_initial", ""):
            self.reject()
            return
        self._asking = True
        try:
            if QMessageBox.question(self, PET_NAME, "记忆还没保存，要保存吗？",
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.Yes) == QMessageBox.Yes:
                self.save()
            else:
                self.reject()
        finally:
            self._asking = False

    def _selected_lines(self):
        """返回 (当前行号, 选中的整行列表)；没选区时只取光标所在一行。"""
        lines = self.ed.toPlainText().splitlines()
        cur = self.ed.textCursor()
        n = cur.blockNumber()
        picked = cur.selectedText().replace("\u2029", "\n").splitlines()
        picked = [s.strip() for s in picked if s.strip()]
        if not picked and 0 <= n < len(lines):
            picked = [lines[n].strip()]
        return n, picked

    def pin_selected(self):
        _n, picked = self._selected_lines()
        if not picked:
            return
        lines = [s.strip() for s in self.ed.toPlainText().splitlines() if s.strip()]
        keep = [s for s in lines if s not in picked]
        self.ed.setPlainText("\n".join(picked + keep))
        self.lb_find.setText("已把 %d 条置顶。" % len(picked))
        log_action("记忆", "编辑 · 置顶", "置顶 %d 条" % len(picked), "ok")

    def delete_selected(self):
        _n, picked = self._selected_lines()
        if not picked:
            return
        if QMessageBox.question(
                self, "删除记忆", "删掉这 %d 条？删掉后她就不再记得。" % len(picked),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        lines = [s.strip() for s in self.ed.toPlainText().splitlines() if s.strip()]
        self.ed.setPlainText("\n".join([s for s in lines if s not in picked]))
        self.lb_find.setText("已删除 %d 条。" % len(picked))
        log_action("记忆", "编辑 · 删除", "删除 %d 条" % len(picked), "ok")

    def _quick_add(self):
        kind = self.cb_kind.currentText().strip()
        val = self.ed_pref.text().strip()
        if not val:
            return
        line = "%s：%s" % (kind, val)
        existing = [s.strip() for s in self.ed.toPlainText().splitlines()]
        if line not in existing:
            self.ed.appendPlainText(line)
        self.ed_pref.clear()

    def search_notes(self):
        q = self.ed_find.text().strip()
        if not q:
            self.lb_find.setText("先输一个关键词。")
            return
        doc = self.ed.document()
        first = None
        hits = 0
        cur = doc.find(q, 0)
        while not cur.isNull():
            hits += 1
            if first is None:
                first = cur
            cur = doc.find(q, cur.selectionEnd())
        if first is None:
            self.lb_find.setText("没找到“%s”；也可以点“自动整理”看看归到哪个类别了。" % q)
            return
        self.ed.setTextCursor(first)
        self.ed.centerCursor()
        self.lb_find.setText("命中 %d 条，已跳到第一条“%s”。" % (hits, first.selectedText()))

    def organize_notes(self):
        lines = [s.strip() for s in self.ed.toPlainText().splitlines() if s.strip()]
        if not lines:
            self.lb_find.setText("还没有记忆可以整理。")
            return
        path = memory_backup(lines)
        new_lines, stat = memory_organize(lines)
        self.ed.setPlainText("\n".join(new_lines))
        self.lb_find.setText("整理完：%d 条 → %d 条，合并 %d 条、去重 %d 条%s" % (
            stat["before"], stat["count"], stat["merged"], stat["deduped"],
            "（原样已备份）" if path else ""))
        log_action("记忆", "整理 · 自动归并",
                   "前=%d 后=%d 合并=%d 去重=%d 备份=%s" % (
                       stat["before"], stat["count"], stat["merged"],
                       stat["deduped"], os.path.basename(path) if path else "无"), "ok")

    def clear_all(self):
        if QMessageBox.question(
                self, "全部忘掉",
                "清空所有记忆？清空后立即保存，不能撤销。\n想留备份可以先点「导出」。",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            return
        self.ed.clear()
        self.save()          # save() 内部写盘；空列表也会保存成空记忆
        log_action("记忆", "清空 · 已保存", "notes=0", "ok")

    def export_notes(self):
        text = self.ed.toPlainText().strip()
        if not text:
            QMessageBox.information(self, PET_NAME, "现在还没有可导出的记忆。")
            return
        default = os.path.join(os.path.expanduser("~"),
                               "小羽记忆_%s.txt" % time.strftime("%Y%m%d"))
        path, _ = QFileDialog.getSaveFileName(
            self, "导出记忆", default, "文本文件 (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            log_action("记忆", "导出 · 手动备份",
                       "文件=%s · 行数=%d" % (path, len(text.splitlines())), "ok")
            QMessageBox.information(self, PET_NAME, "已导出到：\n" + path)
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "导出失败：%s" % e)

    def save(self):
        lines = [s.strip() for s in self.ed.toPlainText().splitlines() if s.strip()]
        conflicts = memory_conflicts(lines)
        if conflicts:
            desc = "；".join("%s → %s" % (k, " / ".join(v)) for k, v in conflicts[:3])
            ans = QMessageBox.question(
                self, "记忆有冲突",
                "同一类别有多个值：\n%s\n\n是 = 以最新一条为准（保留每类最后一条）\n"
                "否 = 保留全部（你自己再改）" % desc,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans == QMessageBox.Yes:
                # 中文冒号和英文冒号都要认，否则 "a: b" 这类行永远合并不掉
                def _cat(s):
                    for sep in ("：", ":"):
                        if sep in s:
                            return s.split(sep, 1)[0].strip()
                    return ""
                last = {}
                for s in lines:
                    k = _cat(s)
                    if k:
                        last[k] = s
                lines = [last.get(_cat(s), s) if _cat(s) else s for s in lines]
                lines = list(dict.fromkeys(lines))
        if len(lines) > 20:
            ans = QMessageBox.question(
                self, "记忆超上限",
                "现在有 %d 条，记忆库只保留最近 20 条。\n"
                "是 = 只留最近 20 条；否 = 先导出再自己删。" % len(lines),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans != QMessageBox.Yes:
                return
        mem = memory_bucket()
        mem["notes"] = lines[-20:]
        name = ""
        for line in lines:
            if line.startswith("名字："):
                name = line[3:].strip()
                break
        mem["name"] = name
        save_cfg(CFG)
        self.accept()


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return NotesDialog, MemoryDialog
