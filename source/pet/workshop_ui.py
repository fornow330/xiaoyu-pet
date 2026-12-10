# -*- coding: utf-8 -*-
"""角色资产工坊：导出台词贴纸、四连表情和导入自定义立绘。

从 main.py 拆出；素材读取、自定义皮肤路径与成果记录仍由 build(globals()) 注入。
"""
from __future__ import annotations

import os
import time

from PyQt5 import QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPainter, QRegion
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog,
                             QHBoxLayout, QLabel, QMessageBox, QPushButton,
                             QSpinBox, QVBoxLayout)

from ui_kit import STYLE_SET, _OutsideCloseMixin, attach_outside_close


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class AssetWorkshopDialog(_OutsideCloseMixin, QDialog):
    """角色资产工坊：本地导出台词贴纸、四连表情，或导入自定义立绘。

    不调用云端图像模型；缺透明通道、文件损坏、尺寸异常都会明确拒绝或提示。
    """

    POSES = [("idle", "站立"), ("wave", "招手"), ("happy", "开心"),
             ("sleep", "睡觉"), ("walk_a", "走路 A"), ("walk_b", "走路 B")]

    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 角色资产工坊")
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(500, 430, pet))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("本地工坊：导出现有立绘做贴纸/表情，或导入透明 PNG 当自定义 Q 版立绘。"
                     "不调用云端图像模型。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(tip)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(190)
        self.preview.setStyleSheet("background:#fbf7f1;border:1px solid #eadfd2;"
                                   "border-radius:10px;")
        v.addWidget(self.preview, 1)
        form = QHBoxLayout()
        form.addWidget(QLabel("姿势"))
        self.cb_pose = QComboBox()
        for key, label in self.POSES:
            if key in self.pet.sprites._frame_set():
                self.cb_pose.addItem(label, key)
        form.addWidget(self.cb_pose)
        form.addWidget(QLabel("尺寸"))
        self.sp_size = QSpinBox()
        self.sp_size.setRange(96, 1024)
        self.sp_size.setValue(512)
        self.sp_size.setSuffix(" px")
        form.addWidget(self.sp_size)
        self.cb_outline = QCheckBox("白色描边")
        self.cb_outline.setChecked(True)
        form.addWidget(self.cb_outline)
        form.addStretch(1)
        v.addLayout(form)
        row = QHBoxLayout()
        self.btn_one = QPushButton("导出贴纸")
        self.btn_one.clicked.connect(self.export_one)
        row.addWidget(self.btn_one)
        self.btn_four = QPushButton("四连表情")
        self.btn_four.clicked.connect(self.export_four)
        row.addWidget(self.btn_four)
        row.addStretch(1)
        self.btn_import = QPushButton("导入自定义立绘")
        self.btn_import.clicked.connect(self.import_skin)
        row.addWidget(self.btn_import)
        self.btn_reset = QPushButton("恢复默认")
        self.btn_reset.clicked.connect(self.reset_skin)
        row.addWidget(self.btn_reset)
        v.addLayout(row)
        # 自有资产导出暂不开放：按钮置灰、不可点击，避免把内置立绘导出分发
        self.btn_one.setEnabled(False)
        self.btn_four.setEnabled(False)
        for b in (self.btn_import, self.btn_reset):
            b.setEnabled(True)
            b.setMinimumHeight(30)
        self.btn_one.setToolTip("自有资产导出暂不开放")
        self.btn_four.setToolTip("自有资产导出暂不开放")
        self.lb_state = QLabel("当前：%s" % ("自定义立绘" if custom_skin_active() else "默认立绘"))
        self.lb_state.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(self.lb_state)
        self.cb_pose.currentIndexChanged.connect(self._refresh_preview)
        self.sp_size.valueChanged.connect(self._refresh_preview)
        self._refresh_preview()
        attach_outside_close(self)

    def _refresh_preview(self):
        key = self.cb_pose.currentData() or "idle"
        try:
            pm = self.pet.sprites.scaled(key, 260)
            self.preview.setPixmap(pm)
        except Exception:
            self.preview.setText("预览失败")

    @staticmethod
    def _trim(pm):
        img = pm.toImage()
        if img.isNull():
            return pm
        try:
            mask = img.createAlphaMask()
            r = QRegion(QtGui.QBitmap.fromImage(mask)).boundingRect()
            if r.width() > 0 and r.height() > 0:
                return pm.copy(r)
        except Exception:
            softlog.log_exception('workshop_ui.AssetWorkshopDialog._trim', gap=60)
        return pm

    @classmethod
    def _sticker(cls, pm, size, outline):
        pm = cls._trim(pm)
        target = max(32, int(size))
        pm = pm.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        edge = max(4, target // 48) if outline else 0
        pad = max(8, target // 20)
        out = QtGui.QPixmap(pm.width() + 2 * (pad + edge),
                            pm.height() + 2 * (pad + edge))
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing, True)
        if edge:
            sil = QtGui.QImage(pm.size(), QtGui.QImage.Format_ARGB32)
            sil.fill(Qt.transparent)
            sp = QPainter(sil)
            sp.drawPixmap(0, 0, pm)
            sp.setCompositionMode(QPainter.CompositionMode_SourceIn)
            sp.fillRect(sil.rect(), Qt.white)
            sp.end()
            white = QtGui.QPixmap.fromImage(sil)
            for dx, dy in ((-edge, 0), (edge, 0), (0, -edge), (0, edge),
                           (-edge, -edge), (-edge, edge), (edge, -edge), (edge, edge)):
                p.drawPixmap(pad + dx, pad + dy, white)
        p.drawPixmap(pad, pad, pm)
        p.end()
        return out

    def _save(self, key, name):
        folder = os.path.join(os.environ.get("USERPROFILE", ""), "Pictures", "小羽贴纸")
        os.makedirs(folder, exist_ok=True)
        pm = self.pet.sprites.scaled(key, 420)
        sticker = self._sticker(pm, self.sp_size.value(), self.cb_outline.isChecked())
        path = os.path.join(folder, "%s_%s.png" % (name, time.strftime("%Y%m%d_%H%M%S")))
        if not sticker.save(path, "PNG"):
            return None
        return path

    def export_one(self):
        key = self.cb_pose.currentData() or "idle"
        label = self.cb_pose.currentText().strip() or "贴纸"
        path = self._save(key, "小羽_%s" % label)
        if path:
            self.lb_state.setText("已导出：%s" % path)
            add_action_history("角色工坊 · 导出贴纸", path)
            try:
                os.startfile(os.path.dirname(path))
            except Exception:
                softlog.log_exception('workshop_ui.AssetWorkshopDialog.export_one', gap=60)
        else:
            QMessageBox.warning(self, PET_NAME, "贴纸保存失败，检查图片文件夹权限。")

    def export_four(self):
        keys = [("idle", "站立"), ("wave", "招手"), ("happy", "开心"), ("sleep", "睡觉")]
        paths = []
        for key, label in keys:
            if key not in self.pet.sprites._frame_set():
                continue
            p = self._save(key, "小羽_%s" % label)
            if p:
                paths.append(p)
        if paths:
            self.lb_state.setText("已导出 %d 张表情：%s" % (len(paths), os.path.dirname(paths[0])))
            add_action_history("角色工坊 · 四连表情", "\n".join(paths))
            try:
                os.startfile(os.path.dirname(paths[0]))
            except Exception:
                softlog.log_exception('workshop_ui.AssetWorkshopDialog.export_four', gap=60)
        else:
            QMessageBox.warning(self, PET_NAME, "没有可导出的姿势，先确认素材完整。")

    def import_skin(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择透明 PNG 立绘",
                                              os.path.join(os.environ.get("USERPROFILE", ""),
                                                           "Pictures"),
                                              "PNG 图片 (*.png)")
        if not path:
            return
        img = QtGui.QImage(path)
        if img.isNull():
            QMessageBox.warning(self, PET_NAME, "这张图读不出来，换一张 PNG 试试。")
            return
        if img.width() < 64 or img.height() < 64:
            QMessageBox.warning(self, PET_NAME, "图片太小了，至少 64×64。")
            return
        if not img.hasAlphaChannel():
            QMessageBox.warning(self, PET_NAME,
                                "这张图没有透明通道，直接导入会出现白底方块。\n"
                                "请先用抠图工具导出透明 PNG。")
            return
        try:
            os.makedirs(SKIN_DIR, exist_ok=True)
            if not img.save(custom_skin_path("idle"), "PNG"):
                raise RuntimeError("保存失败")
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "导入失败：%s" % str(e)[:80])
            return
        self.lb_state.setText("已导入。重启小羽后生效；原 assets.pak 没被修改。")
        add_action_history("角色工坊 · 导入自定义立绘", custom_skin_path("idle"))
        QMessageBox.information(self, PET_NAME, "导入成功，重启小羽后换成你的立绘。")

    def reset_skin(self):
        if not custom_skin_active():
            QMessageBox.information(self, PET_NAME, "现在用的就是默认立绘。")
            return
        if QMessageBox.question(self, PET_NAME, "删掉自定义立绘、恢复默认？",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            os.remove(custom_skin_path("idle"))
            self.lb_state.setText("已恢复默认，重启小羽后生效。")
            add_action_history("角色工坊 · 恢复默认立绘", "已删除自定义 idle.png")
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "恢复失败：%s" % str(e)[:80])


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return AssetWorkshopDialog
