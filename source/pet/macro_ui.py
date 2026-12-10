# -*- coding: utf-8 -*-
"""键鼠脚本管理窗：把运行/改名/复制/导入导出/删除从右键子菜单里收出来。"""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QFileDialog, QGridLayout, QHBoxLayout,
                             QInputDialog, QLabel, QListWidget, QMessageBox,
                             QPushButton, QVBoxLayout)

import softlog


class MacroManagerDialog(QDialog):
    def __init__(self, pet):
        super().__init__(pet, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.macros = pet.macros
        self.setWindowTitle("小羽桌宠 · 键鼠脚本")
        self.resize(500, 420)

        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        tip = QLabel("选中一个脚本，再点下面的操作。双击也可以直接运行。")
        tip.setWordWrap(True)
        v.addWidget(tip)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _item: self._run())
        self.list.currentItemChanged.connect(lambda *_a: self._sync_buttons())
        v.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.btn_run = QPushButton("运行")
        self.btn_rename = QPushButton("重命名")
        self.btn_copy = QPushButton("复制")
        row.addWidget(self.btn_run)
        row.addWidget(self.btn_rename)
        row.addWidget(self.btn_copy)
        row.addStretch(1)
        v.addLayout(row)

        grid = QGridLayout()
        self.btn_export = QPushButton("导出…")
        self.btn_import = QPushButton("导入…")
        self.btn_delete = QPushButton("删除")
        self.btn_dir = QPushButton("打开文件夹")
        self.btn_close = QPushButton("关闭")
        grid.addWidget(self.btn_export, 0, 0)
        grid.addWidget(self.btn_import, 0, 1)
        grid.addWidget(self.btn_delete, 0, 2)
        grid.addWidget(self.btn_dir, 1, 0)
        grid.addWidget(self.btn_close, 1, 2)
        v.addLayout(grid)

        self.btn_run.clicked.connect(self._run)
        self.btn_rename.clicked.connect(self._rename)
        self.btn_copy.clicked.connect(self._copy)
        self.btn_export.clicked.connect(self._export)
        self.btn_import.clicked.connect(self._import)
        self.btn_delete.clicked.connect(self._delete)
        self.btn_dir.clicked.connect(self.pet.open_macro_dir)
        self.btn_close.clicked.connect(self.accept)

        self.refresh()

    def _say(self, text, ms=3000):
        try:
            self.pet.bubble.show_text(text, self.pet.tail_point(), ms)
        except Exception as e:
            softlog.log_exception("macro_ui.say", e, gap=60)

    def selected(self):
        item = self.list.currentItem()
        return item.text().strip() if item else ""

    def _sync_buttons(self):
        has = bool(self.selected())
        for b in (self.btn_run, self.btn_rename, self.btn_copy,
                  self.btn_export, self.btn_delete):
            b.setEnabled(has)

    def refresh(self):
        current = self.selected()
        self.list.clear()
        names = self.macros.names()
        self.list.addItems(names)
        if names:
            row = names.index(current) if current in names else 0
            self.list.setCurrentRow(row)
        self._sync_buttons()

    def _run(self):
        name = self.selected()
        if not name:
            return
        self.accept()
        self.pet.run_macro(name)

    def _rename(self):
        name = self.selected()
        if not name:
            return
        new, ok = QInputDialog.getText(self, "重命名键鼠脚本", "新名字：",
                                       text=name)
        if not ok or not (new or "").strip() or new.strip() == name:
            return
        try:
            saved = self.macros.rename(name, new.strip())
        except FileExistsError:
            self._say("已经有叫「%s」的脚本了，换一个名字。" % new.strip(), 3200)
            return
        except Exception as e:
            self._say("改名失败：%s" % type(e).__name__, 3200)
            return
        self.refresh()
        self._say("脚本已改名为「%s」。" % saved)

    def _copy(self):
        name = self.selected()
        if not name:
            return
        new, ok = QInputDialog.getText(self, "复制键鼠脚本", "新脚本名字：",
                                       text=name + "_副本")
        if not ok or not (new or "").strip():
            return
        try:
            saved = self.macros.copy(name, new.strip())
        except FileExistsError:
            self._say("已经有叫「%s」的脚本了，换一个名字。" % new.strip(), 3200)
            return
        except Exception as e:
            self._say("复制失败：%s" % type(e).__name__, 3200)
            return
        self.refresh()
        self._say("已复制为「%s」。" % saved)

    def _delete(self):
        name = self.selected()
        if not name:
            return
        r = QMessageBox.question(self, "删除键鼠脚本",
                                 "要删除「%s」吗？脚本文件会从电脑里移除。" % name,
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        try:
            ok = self.macros.delete(name)
        except Exception as e:
            self._say("删除失败：%s" % type(e).__name__, 3200)
            return
        self.refresh()
        self._say("「%s」已删除。" % name if ok else "脚本已经不在了。", 2600)

    def _export(self):
        name = self.selected()
        if not name:
            return
        path, _f = QFileDialog.getSaveFileName(
            self, "导出键鼠脚本", name + ".json", "JSON (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            self.macros.export_to(name, path)
        except Exception as e:
            self._say("导出失败：%s" % type(e).__name__, 3200)
            return
        self._say("「%s」已导出。" % name, 2600)

    def _import(self):
        path, _f = QFileDialog.getOpenFileName(
            self, "导入键鼠脚本", "", "JSON (*.json)")
        if not path:
            return
        try:
            saved = self.macros.import_from(path)
        except FileExistsError as e:
            self._say("导入失败：已经有叫「%s」的脚本了。" % str(e), 3200)
            return
        except Exception as e:
            self._say("导入失败：%s" % (str(e) or type(e).__name__), 3600)
            return
        self.refresh()
        self._say("已导入「%s」。" % saved, 2800)
