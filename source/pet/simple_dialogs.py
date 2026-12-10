# -*- coding: utf-8 -*-
"""费用、表情包、记忆日记三个小窗，从 main.py 增量拆出。

与 chat_ui 相同：main 在辅助函数/类全部定义后调用 build(globals())，注入依赖，
避免循环 import，也不需要在方法里逐个改成 main.xxx。
"""
from __future__ import annotations
from cfg_safe import num as _num


def build(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__") or k in ("CostDialog", "StickerDialog", "DiaryDialog"):
            continue
        g[k] = v

    class CostDialog(_OutsideCloseMixin, QDialog):
        """API 费用：看今日/本月用量，填单价和月预算后自动折算金额。"""

        def __init__(self, pet):
            super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self.setWindowTitle(PET_NAME + " · API 费用")
            self.setStyleSheet(STYLE_SET)
            self.resize(*dialog_size(440, 360, pet))
            v = QVBoxLayout(self)
            v.setContentsMargins(14, 12, 14, 12)
            tip = QLabel("用量取自每次模型请求返回的 tokens；单价按你填的算，没填就只统计用量，不猜价格。")
            tip.setStyleSheet("color:#9a8471;font-size:11px;")
            tip.setWordWrap(True)
            v.addWidget(tip)
            self.lb = QLabel(cost_text())
            self.lb.setStyleSheet("color:#5f5548;font-size:12px;background:#fbf7f1;"
                                  "border:1px solid #eadfd2;border-radius:6px;padding:8px;")
            self.lb.setWordWrap(True)
            v.addWidget(self.lb)

            form = QGridLayout()
            self.sp_in = QDoubleSpinBox()
            self.sp_in.setRange(0, 10000)
            self.sp_in.setDecimals(3)
            self.sp_in.setSuffix(" 元/百万")
            self.sp_in.setValue(_num(CFG.get("cost_price_in", 0), 0.0, lo=0.0, integer=False))
            self.sp_out = QDoubleSpinBox()
            self.sp_out.setRange(0, 10000)
            self.sp_out.setDecimals(3)
            self.sp_out.setSuffix(" 元/百万")
            self.sp_out.setValue(_num(CFG.get("cost_price_out", 0), 0.0, lo=0.0, integer=False))
            self.sp_budget = QDoubleSpinBox()
            self.sp_budget.setRange(0, 100000)
            self.sp_budget.setDecimals(2)
            self.sp_budget.setSuffix(" 元/月")
            self.sp_budget.setValue(_num(CFG.get("cost_budget", 0), 0.0, lo=0.0, integer=False))
            form.addWidget(QLabel("输入单价"), 0, 0)
            form.addWidget(self.sp_in, 0, 1)
            form.addWidget(QLabel("输出单价"), 1, 0)
            form.addWidget(self.sp_out, 1, 1)
            form.addWidget(QLabel("月预算"), 2, 0)
            form.addWidget(self.sp_budget, 2, 1)
            v.addLayout(form)

            row = QHBoxLayout()
            btn_refresh = QPushButton("刷新")
            btn_refresh.clicked.connect(lambda: self.lb.setText(cost_text()))
            row.addWidget(btn_refresh)
            row.addStretch(1)
            btn_cancel = QPushButton("取消")
            btn_cancel.clicked.connect(self.reject)
            row.addWidget(btn_cancel)
            btn_ok = QPushButton("保存")
            btn_ok.clicked.connect(self.save)
            row.addWidget(btn_ok)
            v.addLayout(row)
            attach_outside_close(self)

        def save(self):
            CFG["cost_price_in"] = float(self.sp_in.value())
            CFG["cost_price_out"] = float(self.sp_out.value())
            CFG["cost_budget"] = float(self.sp_budget.value())
            save_cfg(CFG)
            log_action("费用", "设置 · 单价与预算",
                       "输入=%.3f 元/百万 · 输出=%.3f 元/百万 · 预算=%.2f 元/月" % (
                           self.sp_in.value(), self.sp_out.value(), self.sp_budget.value()), "ok")
            self.accept()


    class StickerDialog(_OutsideCloseMixin, QDialog):
        """表情包管理：把 png/jpg/gif 放进本机目录，聊天带情绪时自动弹一张。"""

        def __init__(self, pet):
            super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self.setWindowTitle(PET_NAME + " · 表情包管理")
            self.setStyleSheet(STYLE_SET)
            self.resize(*dialog_size(480, 420, pet))
            v = QVBoxLayout(self)
            v.setContentsMargins(14, 12, 14, 12)
            tip = QLabel("支持 png / jpg / webp / gif；文件名带“开心、委屈、害羞、得意、惊讶”会优先按情绪匹配。")
            tip.setStyleSheet("color:#9a8471;font-size:11px;")
            tip.setWordWrap(True)
            v.addWidget(tip)
            self.list = QListWidget()
            self.list.setIconSize(QtCore.QSize(72, 72))
            v.addWidget(self.list, 1)
            row = QHBoxLayout()
            btn_add = QPushButton("导入图片…")
            btn_add.clicked.connect(self.import_files)
            row.addWidget(btn_add)
            btn_dir = QPushButton("打开文件夹")
            btn_dir.clicked.connect(lambda: open_path(STICKER_DIR))
            row.addWidget(btn_dir)
            btn_del = QPushButton("删除选中")
            btn_del.clicked.connect(self.delete_selected)
            row.addWidget(btn_del)
            row.addStretch(1)
            btn_send = QPushButton("发这张")
            btn_send.clicked.connect(self.send_selected)
            row.addWidget(btn_send)
            btn_close = QPushButton("关闭")
            btn_close.clicked.connect(self.reject)
            row.addWidget(btn_close)
            v.addLayout(row)
            self.reload()
            attach_outside_close(self)

        def reload(self):
            self.list.clear()
            files = sticker_files()
            if not files:
                item = QListWidgetItem("还没有表情包，点「导入图片…」加几张")
                item.setFlags(Qt.NoItemFlags)
                self.list.addItem(item)
                return
            for path in files:
                pm = QPixmap(path)
                icon = QIcon(pm) if not pm.isNull() else QIcon()
                item = QListWidgetItem(icon, os.path.basename(path))
                item.setData(Qt.UserRole, path)
                self.list.addItem(item)
            self.list.setCurrentRow(0)

        def import_files(self):
            paths, _ = QFileDialog.getOpenFileNames(
                self, "选表情包图片", "", "图片 (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
            if not paths:
                return
            _ensure_dir(STICKER_DIR)
            for src in paths:
                name = os.path.basename(src)
                dst = os.path.join(STICKER_DIR, name)
                if os.path.exists(dst):
                    stem, ext = os.path.splitext(name)
                    dst = os.path.join(STICKER_DIR, "%s_%s%s" % (
                        stem, time.strftime("%H%M%S"), ext))
                try:
                    shutil.copyfile(src, dst)
                except Exception as e:
                    log_action("表情包", "导入失败", "%s：%s" % (name, str(e)[:100]), "failed")
            log_action("表情包", "管理 · 导入", "新增 %d 张" % len(paths), "ok")
            self.reload()

        def delete_selected(self):
            item = self.list.currentItem()
            if item is None:
                return
            path = item.data(Qt.UserRole)
            if not path:
                return
            if QMessageBox.question(self, PET_NAME, "删掉这张表情包？\n%s" % os.path.basename(path),
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                return
            try:
                os.remove(path)
                log_action("表情包", "管理 · 删除", os.path.basename(path), "ok")
            except Exception as e:
                log_action("表情包", "删除失败", str(e)[:120], "failed")
            self.reload()

        def send_selected(self):
            item = self.list.currentItem()
            path = item.data(Qt.UserRole) if item is not None else ""
            if not path:
                return
            if self.pet.show_sticker("", path=path):
                self.accept()


    class DiaryDialog(_OutsideCloseMixin, QDialog):
        """最近 7 天记忆日记：按天倒序，能一眼看清哪天聊了什么、跑了什么场景。"""

        def __init__(self, pet):
            super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self.setWindowTitle(PET_NAME + " · 记忆日记（近 7 天）")
            self.setStyleSheet(STYLE_SET)
            self.resize(*dialog_size(480, 460, pet))
            v = QVBoxLayout(self)
            v.setContentsMargins(14, 12, 14, 12)
            tip = QLabel("只记在本机：聊天、回复、场景、唤醒各记一句；新会话会自动带上最近几天。")
            tip.setStyleSheet("color:#9a8471;font-size:11px;")
            tip.setWordWrap(True)
            v.addWidget(tip)
            self.browser = QTextBrowser()
            self.browser.setStyleSheet(
                "QTextBrowser{background:#fff;border:1px solid #e7cfc2;border-radius:8px;"
                "font-size:12px;}" + SCROLLBAR_QSS)
            v.addWidget(self.browser, 1)
            row = QHBoxLayout()
            btn_dir = QPushButton("打开日记文件夹")
            btn_dir.clicked.connect(lambda: open_path(DIARY_DIR))
            row.addWidget(btn_dir)
            btn_rewrite = QPushButton("重写昨天")
            btn_rewrite.setToolTip("让模型把昨天那篇重新写一遍并覆盖；写完这里会刷新")
            btn_rewrite.clicked.connect(self.rewrite_yesterday)
            row.addWidget(btn_rewrite)
            btn_read = QPushButton("念一篇")
            btn_read.clicked.connect(self.read_latest)
            row.addWidget(btn_read)
            btn_refresh = QPushButton("刷新")
            btn_refresh.clicked.connect(self.reload)
            row.addWidget(btn_refresh)
            row.addStretch(1)
            btn_close = QPushButton("关闭")
            btn_close.clicked.connect(self.reject)
            row.addWidget(btn_close)
            v.addLayout(row)
            self.reload()
            attach_outside_close(self)

        def _ai_text(self, day):
            """取那天她亲手写的那篇；读不到就返回空串，不打断流水记录。"""
            loader = globals().get("diary_ai_load")
            if not callable(loader):
                return ""
            try:
                return str(loader(day) or "").strip()
            except Exception:
                logger = globals().get("softlog")
                if logger is not None:
                    logger.log_exception("diary_dialog.load", gap=60)
                return ""

        def _newest_ai(self):
            for day, _rows in reversed(diary_days(7)):
                text = self._ai_text(day)
                if text:
                    return day, text
            return "", ""

        def rewrite_yesterday(self):
            """日记窗里直接重写昨天那篇；写完自动刷新这一页。"""
            pet = self.pet
            fn = getattr(pet, "rewrite_yesterday_diary", None)
            if not callable(fn):
                pet.bubble.show_text("这个版本还不能重写日记，先更新一下我吧。",
                                     pet.tail_point(), 2600)
                return
            before = getattr(pet, "diary_worker", None)
            try:
                fn()
            except Exception:
                logger = globals().get("softlog")
                if logger is not None:
                    logger.log_exception("diary_dialog.rewrite", gap=60)
                pet.bubble.show_text("重写没起来，看看日志再试一次。", pet.tail_point(), 2600)
                return
            worker = getattr(pet, "diary_worker", None)
            if worker is not None and worker is not before:
                self._rewrite_worker = worker
                try:
                    worker.done.connect(self._on_rewrite_done)
                except Exception:
                    logger = globals().get("softlog")
                    if logger is not None:
                        logger.log_exception("diary_dialog.rewrite_connect", gap=60)

        def _on_rewrite_done(self, *_a):
            """写完了刷新一下；窗口已经被关掉就别再碰销毁过的控件。"""
            try:
                if self.isVisible():
                    self.reload()
            except RuntimeError:
                return
            except Exception:
                logger = globals().get("softlog")
                if logger is not None:
                    logger.log_exception("diary_dialog.rewrite_done", gap=60)

        def closeEvent(self, ev):
            # 重写可能还要跑十几秒：关窗时断开，避免回调打到已销毁的 QTextBrowser
            worker = getattr(self, "_rewrite_worker", None)
            if worker is not None:
                try:
                    worker.done.disconnect(self._on_rewrite_done)
                except Exception:
                    logger = globals().get("softlog")
                    if logger is not None:
                        logger.log_exception("diary_dialog.rewrite_disconnect", gap=60)
                self._rewrite_worker = None
            super().closeEvent(ev)

        def read_latest(self):
            day, text = self._newest_ai()
            if not text:
                self.pet.bubble.show_text("还没有写好的日记可以念，等我第二天开机再写哦。",
                                          self.pet.tail_point(), 2600)
                return
            self.pet.speaker.say(text, interrupt=False, source="记忆日记")
            log_action("记忆日记", "朗读 · 日记窗", "%s · %d 字" % (day, len(text)), "ok")

        def reload(self):
            groups = diary_days(7)
            if not groups:
                self.browser.setHtml("<p style='color:#9a8471'>最近 7 天还没有记录。</p>")
                return
            html = []
            for day, rows in reversed(groups):
                html.append("<p style='margin:12px 0 4px;color:#b06a52;font-weight:600'>%s</p>"
                            % _html.escape(day))
                ai = self._ai_text(day)
                if ai:
                    html.append("<div style='margin:2px 0 8px 0;padding:6px 8px;"
                                "background:#fdf6ef;border-left:3px solid #e0b49c;"
                                "color:#5f5548;line-height:1.55'>%s</div>"
                                % _html.escape(ai).replace("\n", "<br>"))
                for rec in rows:
                    html.append("<div style='margin:2px 0;color:#5f5548'>"
                                "<span style='color:#a89280'>%s</span> "
                                "<span style='color:#9a6a52'>[%s]</span> %s</div>"
                                % (_html.escape(str(rec.get("time", ""))),
                                   _html.escape(str(rec.get("kind", ""))),
                                   _html.escape(str(rec.get("text", "")))))
            self.browser.setHtml("".join(html))
            self.browser.moveCursor(QtGui.QTextCursor.Start)

    return CostDialog, StickerDialog, DiaryDialog
