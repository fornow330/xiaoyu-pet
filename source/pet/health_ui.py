# -*- coding: utf-8 -*-
"""体检与日志三页：操作日志、一键自检、错误诊断，以及外框窗口。

main 在全部辅助类和函数定义完成后调用 build(globals()) 注入依赖。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__") or k in ("ActionLogPage", "SelfCheckPage",
                                        "DiagnosticsPage", "HealthLogDialog"):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    class ActionLogPage(QWidget):
        """操作日志页：什么时候、谁触发、做了什么、结果如何。"""

        def __init__(self, pet, parent=None):
            super().__init__(parent)
            self.pet = pet
            v = QVBoxLayout(self)
            v.setContentsMargins(10, 8, 10, 8)
            tip = QLabel("按链路记录：触发 → 识别 → 请求 → 回复 → 处理 → 执行结果；"
                         "每行开头的 #链路号 可以把同一次动作串起来看，同一条链路同一种底色。")
            tip.setStyleSheet("color:#8b7663;font-size:12px;")
            v.addWidget(tip)
            self.rows = []
            self.page_size = 300
            self._pages = 1
            self.filter = QLineEdit()
            self.filter.setPlaceholderText("筛选关键字：语音 / 大模型 / 唤醒 / 工具名 / 场景 / 链路号…")
            self.filter.textChanged.connect(self._filter_changed)
            self.only_bad = QCheckBox("只看失败")
            self.only_bad.stateChanged.connect(self._filter_changed)
            self.pause_watch = QCheckBox("暂停刷新")
            self.pause_watch.setToolTip("勾上后新日志先不刷新，方便停在某一段慢慢看；手动「刷新」仍可用")
            filter_row = QHBoxLayout()
            filter_row.addWidget(self.filter, 1)
            filter_row.addWidget(self.only_bad)
            filter_row.addWidget(self.pause_watch)
            v.addLayout(filter_row)
            self.view = QTextEdit()
            self.view.setReadOnly(True)
            self.view.setLineWrapMode(QTextEdit.WidgetWidth)
            self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.view.setStyleSheet(
                "QTextEdit{background:#fff;border:1px solid #e7cfc2;"
                "border-radius:8px;padding:6px;font-size:12px;}" + SCROLLBAR_QSS)
            self.view.installEventFilter(self)
            v.addWidget(self.view, 1)
            # 用户往上翻旧记录时，新日志只在右下角提示，不把人拽回底部
            self._new_hint = QLabel("↓ 有新日志，点这里回到底部", self.view)
            self._new_hint.setStyleSheet(
                "QLabel{background:#ffdcc6;color:#7a4a2c;border:1px solid #e7b79a;"
                "border-radius:10px;padding:3px 10px;font-size:12px;}")
            self._new_hint.setCursor(Qt.PointingHandCursor)
            self._new_hint.hide()
            self._new_hint.mousePressEvent = lambda _e: self._jump_bottom()
            self.view.verticalScrollBar().valueChanged.connect(self._on_scroll)
            row = QHBoxLayout()
            self.btn_earlier = QPushButton("加载更早")
            self.btn_earlier.setToolTip("每次再往前多读 300 条，避免一次把整份日志塞进窗口")
            self.btn_earlier.clicked.connect(self.load_earlier)
            row.addWidget(self.btn_earlier)
            b_refresh = QPushButton("刷新")
            b_refresh.clicked.connect(self.reload)
            row.addWidget(b_refresh)
            b_folder = QPushButton("打开日志文件夹")
            b_folder.clicked.connect(self.open_folder)
            row.addWidget(b_folder)
            b_export = QPushButton("导出当前视图")
            b_export.clicked.connect(self.export_view)
            row.addWidget(b_export)
            row.addStretch(1)
            b_clear = QPushButton("清空日志")
            b_clear.clicked.connect(self.clear)
            row.addWidget(b_clear)
            v.addLayout(row)
            self._last_sig = None
            self.reload()
            # 日志窗口开着时自动刷新：不用每次点“刷新”才能看到新动作
            self._watch = QTimer(self)
            self._watch.setInterval(2000)
            self._watch.timeout.connect(self._auto_reload)
            self._watch.start()

        def showEvent(self, event):
            super().showEvent(event)
            # 打开时默认停在最新一条
            QTimer.singleShot(0, self._jump_bottom)
            # 隐藏期间不读日志文件，重新打开再恢复自动刷新
            try:
                if not self._watch.isActive():
                    self._watch.start()
            except Exception:
                softlog.log_exception('health_ui.HealthDialog.showEvent', gap=60)

        def hideEvent(self, event):
            try:
                self._watch.stop()
            except Exception:
                softlog.log_exception('health_ui.HealthDialog.hideEvent', gap=60)
            super().hideEvent(event)

        def _filter_changed(self, *_):
            self._render()
            self._jump_bottom()

        def _tail_key(self):
            """最后一条日志的指纹，用来判断这次刷新有没有新内容。"""
            if not self.rows:
                return None
            r = self.rows[-1]
            return (str(r.get("time") or ""), str(r.get("action") or ""),
                    str(r.get("detail") or "")[:40])

        def _at_bottom(self):
            bar = self.view.verticalScrollBar()
            return bar.value() >= bar.maximum() - 4

        def _jump_bottom(self):
            bar = self.view.verticalScrollBar()
            bar.setValue(bar.maximum())
            self._new_hint.hide()

        def _on_scroll(self, _value=None):
            if self._at_bottom():
                self._new_hint.hide()
            else:
                self._place_hint()

        def _place_hint(self):
            """提示条贴在日志区右下角。"""
            self._new_hint.adjustSize()
            area = self.view.viewport()
            self._new_hint.move(max(8, area.width() - self._new_hint.width() - 16),
                                max(8, area.height() - self._new_hint.height() - 14))

        def eventFilter(self, obj, event):
            if obj is self.view and event.type() == QEvent.Resize and self._new_hint.isVisible():
                self._place_hint()
            return super().eventFilter(obj, event)

        def _auto_reload(self):
            if not self.isVisible() or self.pause_watch.isChecked():
                return
            try:
                st = os.stat(ACTION_LOG_PATH)
                sig = (st.st_mtime_ns, st.st_size)
            except Exception:
                sig = None
            if sig is not None and sig == self._last_sig:
                return
            self._last_sig = sig
            self.reload(keep_scroll=True)

        def reload(self, keep_scroll=False, prepend=False):
            pos = self.view.verticalScrollBar().value()
            old_max = self.view.verticalScrollBar().maximum()
            at_bottom = self._at_bottom()
            old_tail = self._tail_key()
            limit = self.page_size * self._pages
            raw = read_action_log(limit + 1)
            self._has_more = len(raw) > limit
            self.rows = raw[-limit:] if self._has_more else raw
            try:
                self.btn_earlier.setEnabled(bool(self._has_more))
            except Exception:
                softlog.log_exception('health_ui.build.ActionLogPage.reload@161', gap=60)
                pass
            self._render()
            bar = self.view.verticalScrollBar()
            if keep_scroll and not at_bottom:
                # 用户正往上翻旧记录时别把他拽回底部，只提示有新日志
                extra = bar.maximum() - old_max if prepend else 0
                bar.setValue(max(0, min(pos + max(0, extra), bar.maximum())))
                if self._tail_key() != old_tail:
                    self._new_hint.show()
                    self._new_hint.raise_()
                    self._place_hint()
            else:
                self._new_hint.hide()
                # 布局完成前 scrollbar 的 maximum 还是旧值，等这一轮事件处理完再落底
                QTimer.singleShot(0, self._jump_bottom)
            try:
                st = os.stat(ACTION_LOG_PATH)
                self._last_sig = (st.st_mtime_ns, st.st_size)
            except Exception:
                self._last_sig = None

        def load_earlier(self):
            """往前多翻一页；已经到顶就置灰，不再假装还有。"""
            if not getattr(self, "_has_more", False):
                self.btn_earlier.setEnabled(False)
                return
            self._pages += 1
            self.reload(keep_scroll=True, prepend=True)

        _FLOW_BG = ("#fff", "#ffeadf", "#e8f3ff", "#eaf6e7", "#fdf4d6",
                    "#f2eaf7", "#e3f4f2", "#fbeee6", "#eceff8", "#f7ead9")

        def _flow_bg(self, flow):
            """同一条链路固定同一种底色，方便一眼把一次动作串起来。"""
            if not flow:
                return "#faf7f4"
            code = int(hashlib.sha1(flow.encode("utf-8")).hexdigest()[:6], 16)
            return self._FLOW_BG[code % len(self._FLOW_BG)]

        def _render(self):
            query = self.filter.text().strip().lower()
            rows_html = []
            for r in self.rows:
                if self.only_bad.isChecked() and r.get("status") != "failed":
                    continue
                detail = str(r.get("detail") or "").replace("\n", " ")
                flow = str(r.get("flow") or "")
                raw_time = str(r.get("time") or "")
                if len(raw_time) >= 19:
                    # 11 月 17 日 09:23:50 → 1117-09:23:50，省几位给正文
                    stamp = raw_time[5:7] + raw_time[8:10] + "-" + raw_time[11:19]
                else:
                    stamp = raw_time
                flow_cell = ("#" + flow) if flow else ""
                act_cell = str(r.get("action") or "")
                if r.get("status") not in ("ok", "", None):
                    act_cell += "  [%s]" % r.get("status", "")
                line = " ".join((stamp, flow_cell, "[%s]" % r.get("trigger", ""),
                                 act_cell, detail))
                if query and query not in line.lower():
                    continue
                bg = self._flow_bg(flow)
                rows_html.append(
                    '<tr bgcolor="%s">'
                    '<td width="104" valign="top">%s</td>'
                    '<td width="52" valign="top">%s</td>'
                    '<td width="92" valign="top">%s</td>'
                    '<td width="132" valign="top">%s</td>'
                    '<td width="14" valign="top" align="center">|</td>'
                    '<td valign="top">%s</td>'
                    '</tr>' % (bg, self._cell(stamp), self._cell(flow_cell),
                               self._cell("[%s]" % r.get("trigger", "")),
                               self._cell(act_cell), self._detail_cell(detail)))
            if rows_html:
                # 用表格而不是空格补位：竖线是独立一列，字体不是严格等宽也永远同一位置
                self.view.setHtml(
                    "<body style='margin:0;background:#fff;'>"
                    "<table width='100%%' cellspacing='0' cellpadding='3' "
                    "style='font-family:Consolas,\"Microsoft YaHei Mono\",monospace;"
                    "font-size:12px;table-layout:fixed;'>%s</table></body>" % "".join(rows_html))
            else:
                self.view.setPlainText("没有匹配的日志。" if query else
                                       "还没有日志。点一下菜单、快捷控制或说一句话，就会记在这里。")

        @staticmethod
        def _cell(text):
            return _html.escape(str(text)).replace(" ", "&nbsp;")

        @staticmethod
        def _detail_cell(text):
            """详情列保留普通空格并插入可换行点，长路径也不会把窗口撑出横向滚动条。"""
            s = _html.escape(str(text).replace("\n", " "))
            for ch in ("/", "\\", "·", "，", "；", "、", " "):
                s = s.replace(ch, ch + "<wbr>")
            return s


        def open_folder(self):
            try:
                os.startfile(DATA_DIR)
            except Exception:
                softlog.log_exception('health_ui.build.ActionLogPage.open_folder@262', gap=60)
                pass

        def export_view(self):
            """把当前筛选后的日志导出成纯文本，方便发给别人或留档。"""
            default = os.path.join(os.path.expanduser("~"), "Desktop",
                                   "小羽日志_" + time.strftime("%Y%m%d_%H%M") + ".txt")
            path, _ = QFileDialog.getSaveFileName(self, "导出当前日志", default,
                                                 "文本文件 (*.txt)")
            if not path:
                return
            if not path.lower().endswith(".txt"):
                path += ".txt"
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write("小羽操作日志 · 导出 %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                    f.write("筛选：%s\n\n" % (self.filter.text().strip() or "无"))
                    f.write(self.view.toPlainText())
                QMessageBox.information(self, PET_NAME + " · 操作日志",
                                        "已导出到：\n" + path)
            except Exception as e:
                QMessageBox.warning(self, PET_NAME + " · 操作日志",
                                    "导出没成功：" + str(e)[:120])

        def clear(self):
            r = QMessageBox.question(self, PET_NAME + " · 操作日志",
                                     "清空本机操作日志？清空后不能恢复。",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
            try:
                open(ACTION_LOG_PATH, "w", encoding="utf-8").close()
            except Exception:
                softlog.log_exception('health_ui.build.ActionLogPage.clear@294', gap=60)
                pass
            self.reload()


    class SelfCheckPage(QWidget):
        """一键自检结果页：能选中复制、能重跑、能直接打开配置目录。"""

        def __init__(self, pet, rows=None, retry=None, parent=None):
            super().__init__(parent)
            self.pet = pet
            self.rows = list(rows or [])
            self._retry = retry
            v = QVBoxLayout(self)
            v.setContentsMargins(10, 8, 10, 8)
            self.head = QLabel("")
            self.head.setStyleSheet("font-size:14px;font-weight:600;color:#7a4a2c;")
            v.addWidget(self.head)

            self.view = QTextBrowser()
            self.view.setOpenExternalLinks(False)
            self.view.setStyleSheet(
                "QTextBrowser{background:#fffdf9;border:1px solid #eadfd2;"
                "border-radius:10px;padding:10px;color:#4a3b30;font-size:12px;}")
            v.addWidget(self.view, 1)

            row = QHBoxLayout()
            btn_retry = QPushButton("重新检查")
            btn_retry.clicked.connect(self._do_retry)
            row.addWidget(btn_retry)
            btn_copy = QPushButton("复制结果")
            btn_copy.clicked.connect(self._copy)
            row.addWidget(btn_copy)
            btn_dir = QPushButton("打开配置目录")
            btn_dir.clicked.connect(self._open_dir)
            row.addWidget(btn_dir)
            row.addStretch(1)
            v.addLayout(row)
            self.set_rows(self.rows)

        def set_rows(self, rows):
            self.rows = list(rows or [])
            self._render()

        def _render(self):
            if not self.rows:
                self.head.setText("还没检查，点「重新检查」跑一遍")
                self.head.setStyleSheet("font-size:14px;font-weight:600;color:#8b7663;")
                self.view.setPlainText("自检会检查本地模型、云端 Key、热键、OCR、磁盘、内存、备份和日志。")
                return
            bad = [r for r in self.rows
                   if str(r[1]).startswith(("异常", "偏低", "未设置"))]
            self.head.setText("共 %d 项，%s" % (
                len(self.rows),
                ("%d 项需要处理" % len(bad)) if bad else "全部正常"))
            self.head.setStyleSheet("font-size:14px;font-weight:600;color:%s;" %
                                   ("#b4553f" if bad else "#5f7a4d"))
            lines = []
            for name, text in self.rows:
                cls = "bad" if str(text).startswith(("异常", "偏低")) else \
                      ("warn" if str(text).startswith(("提示", "未设置")) else "ok")
                lines.append('<tr><td class="name">%s</td><td class="%s">%s</td></tr>' %
                             (_html.escape(str(name)), cls,
                              _html.escape(str(text))))
            self.view.setHtml(
                "<style>table{border-collapse:collapse;}"
                "td{padding:7px 6px;border-bottom:1px solid #f0e6dc;vertical-align:top;}"
                ".name{width:92px;color:#7a5a45;font-weight:600;}"
                ".ok{color:#4f6b40;}.warn{color:#9a6b2f;}.bad{color:#b4553f;}</style>"
                '<table width="100%%">%s</table>' % "".join(lines))

        def _copy(self):
            text = "小羽自检 %s\n" % time.strftime("%Y-%m-%d %H:%M:%S")
            text += "\n".join("%s：%s" % (k, v) for k, v in self.rows)
            QApplication.clipboard().setText(text)

        def _open_dir(self):
            try:
                os.startfile(DATA_DIR)
            except Exception:
                QMessageBox.information(self, "配置目录", DATA_DIR)

        def _do_retry(self):
            if callable(self._retry):
                QTimer.singleShot(0, self._retry)


    class DiagnosticsPage(QWidget):
        """错误诊断页：最近失败记录 + 崩溃日志 + 运行环境，一处复制给开发者。"""

        def __init__(self, pet, rerun=None, parent=None):
            super().__init__(parent)
            self.pet = pet
            self._rerun = rerun
            v = QVBoxLayout(self)
            v.setContentsMargins(10, 8, 10, 8)
            self.head = QLabel("正在收集…")
            self.head.setStyleSheet("font-size:14px;font-weight:600;color:#7a4a2c;")
            v.addWidget(self.head)
            self.view = QTextBrowser()
            self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.view.setStyleSheet(
                "QTextBrowser{background:#fffdf9;border:1px solid #eadfd2;"
                "border-radius:10px;padding:10px;color:#4a3b30;font-size:12px;}")
            v.addWidget(self.view, 1)
            row = QHBoxLayout()
            b_copy = QPushButton("复制诊断")
            b_copy.clicked.connect(self.copy_all)
            b_export = QPushButton("导出诊断包")
            b_export.clicked.connect(self.export_all)
            b_logs = QPushButton("打开日志目录")
            b_logs.clicked.connect(self.open_logs)
            b_check = QPushButton("重跑自检")
            b_check.clicked.connect(self.rerun_check)
            row.addWidget(b_copy)
            row.addWidget(b_export)
            row.addWidget(b_logs)
            row.addWidget(b_check)
            row.addStretch(1)
            v.addLayout(row)
            self.reload()

        def _crash_tail(self):
            try:
                return _tail_text(CRASH_LOG_PATH, 2500)
            except Exception:
                return ""

        def reload(self):
            errs = self.pet.recent_errors(12)
            crash = self._crash_tail()
            crash_old = False
            if crash:
                try:
                    crash_old = bool(crash_log_is_historical(
                        CRASH_LOG_PATH, RUN_STARTED_AT))
                except Exception:
                    crash_old = False
            self.head.setText("最近失败 %d 条%s" % (
                len(errs), (" · 历史崩溃日志（本次启动前）" if crash_old
                           else " · 有崩溃日志") if crash else " · 暂无崩溃日志"))
            parts = []
            if errs:
                rows = []
                for r in errs:
                    rows.append(
                        '<tr><td class="t">%s</td><td class="a">%s</td>'
                        '<td class="d">%s</td></tr>' % (
                            _html.escape(str(r.get("time") or "")),
                            _html.escape(str(r.get("action") or "")),
                            _html.escape(str(r.get("detail") or "")[:300])))
                parts.append("<h3>最近失败</h3><table>" + "".join(rows) + "</table>")
            else:
                parts.append("<h3>最近失败</h3><p>最近日志里没有失败记录。</p>")
            if crash:
                title = ("crash.log 历史末尾（本次启动前）" if crash_old
                         else "crash.log 末尾")
                parts.append("<h3>%s</h3><pre>%s</pre>" % (
                    title, _html.escape(crash)))
            try:
                env = ("版本 v%s\n配置目录 %s\n日志 %s\nPython %s" % (
                    VERSION, DATA_DIR, ACTION_LOG_PATH, sys.version.split()[0]))
                power = self.pet.power_state() if hasattr(self.pet, "power_state") else {}
                if power:
                    env += ("\n省电 %s · 空闲 %.0f 秒 · 本次叫醒 %d 次"
                            % (power.get("stage"), float(power.get("idle_sec") or 0),
                               int(power.get("wakes") or 0)))
                for name, getter in (("MCP", "mcp_info"), ("直播源", "live_info")):
                    if hasattr(self.pet, getter):
                        info = getattr(self.pet, getter)()
                        env += "\n%s %s" % (name, info.get("url") or "未开启")
            except Exception:
                env = ""
            parts.append("<h3>运行环境</h3><pre>%s</pre>" % _html.escape(env))
            try:
                import perf_probe
                trend = perf_probe.trend_text(os.path.join(DATA_DIR, "memory.log"), 30)
            except Exception:
                trend = ""
            if trend:
                parts.append("<h3>常驻内存（近 30 分钟）</h3><p>%s</p>"
                             % _html.escape(trend))
            self.view.setHtml(
                "<style>h3{margin:10px 0 4px;font-size:13px;color:#7a4a2c;}"
                "table{border-collapse:collapse;width:100%%;table-layout:fixed;}"
                "td{padding:6px 5px;border-bottom:1px solid #f0e6dc;vertical-align:top;"
                "word-wrap:break-word;}"
                ".t{width:118px;color:#8b7663;}.a{width:130px;font-weight:600;}"
                ".d{color:#a34b3a;}pre{white-space:pre-wrap;word-wrap:break-word;"
                "background:#fff7ef;padding:8px;border-radius:8px;font-size:11px;}</style>"
                + "".join(parts))
            self._plain = "\n".join("%s | %s | %s" % (
                r.get("time", ""), r.get("action", ""), r.get("detail", "")) for r in errs)

        def copy_all(self):
            text = "小羽错误诊断 %s\n版本 v%s\n\n%s\n\ncrash.log:\n%s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), VERSION,
                self._plain or "无失败记录", self._crash_tail())
            QApplication.clipboard().setText(text)

        def open_logs(self):
            try:
                os.startfile(DATA_DIR)
            except Exception:
                QMessageBox.information(self, "日志目录", DATA_DIR)

        def export_all(self):
            """导出脱敏诊断包，用户直接把 zip 发来就能查。"""
            info = {"version": VERSION, "data_dir": DATA_DIR,
                    "python": sys.version.split()[0], "frozen": bool(getattr(sys, "frozen", False)),
                    "platform": sys.platform,
                    "soft_errors": dict(SOFT_ERROR_COUNTS)}
            out, err = diagnostics.export_bundle(
                os.path.join(DATA_DIR, "diagnostics"), info,
                log_paths=[ACTION_LOG_PATH, DEBUG_LOG_PATH, CRASH_LOG_PATH,
                           os.path.join(DATA_DIR, "startup.log")],
                config_path=CFG_PATH,
                note=self._plain[-1500:] if getattr(self, "_plain", "") else "")
            if not out:
                QMessageBox.warning(self, "导出失败", str(err))
                return
            log_action("诊断", "导出诊断包", out, "ok")
            QMessageBox.information(self, "已导出", "诊断包已生成：\n" + out)
            try:
                os.startfile(os.path.dirname(out))
            except Exception:
                softlog.log_exception('health_ui.build.DiagnosticsPage.export_all@491', gap=60)
                pass

        def rerun_check(self):
            if callable(self._rerun):
                QTimer.singleShot(0, self._rerun)


    class HealthLogDialog(_OutsideCloseMixin, QDialog):
        """体检与日志：操作日志 / 一键自检 / 错误诊断，三页共用一个窗口。"""

        def __init__(self, pet, tab="log"):
            super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self._check_loaded = False
            self.setWindowTitle(PET_NAME + " · 体检与日志")
            self.setStyleSheet(STYLE_SET + """
                QTabWidget::pane{border:1px solid #eadfd2;background:#fffdf9;border-radius:8px;}
                QTabBar::tab{background:#f7eee7;color:#7a5a45;padding:7px 16px;margin-right:2px;
                             border:1px solid #eadfd2;border-bottom:none;
                             border-top-left-radius:8px;border-top-right-radius:8px;}
                QTabBar::tab:selected{background:#fffdf9;color:#6b4130;font-weight:600;}
            """)
            self.resize(*dialog_size(940, 620, pet))
            v = QVBoxLayout(self)
            v.setContentsMargins(12, 10, 12, 10)
            self.tabs = QTabWidget()
            self.log_page = ActionLogPage(pet, self.tabs)
            self.check_page = SelfCheckPage(pet, None, self.refresh_check, self.tabs)
            self.diag_page = DiagnosticsPage(pet, self.rerun_check, self.tabs)
            self.tabs.addTab(self.log_page, "操作日志")
            self.tabs.addTab(self.check_page, "一键自检")
            self.tabs.addTab(self.diag_page, "错误诊断")
            v.addWidget(self.tabs, 1)
            row = QHBoxLayout()
            row.addStretch(1)
            btn_close = QPushButton("关闭")
            btn_close.clicked.connect(self.accept)
            row.addWidget(btn_close)
            v.addLayout(row)
            self.tabs.currentChanged.connect(self._tab_changed)
            idx = {"log": 0, "check": 1, "diag": 2}.get(str(tab or "log"), 0)
            self.tabs.setCurrentIndex(idx)
            if idx == 0:
                QTimer.singleShot(0, self.log_page._jump_bottom)
            attach_outside_close(self)

        def refresh_check(self):
            rows = self.pet.selfcheck_rows()
            self.check_page.set_rows(rows)
            self._check_loaded = True
            return rows

        def rerun_check(self):
            self.tabs.setCurrentIndex(1)
            QTimer.singleShot(0, self.refresh_check)

        def _tab_changed(self, idx):
            if idx == 0:
                self.log_page.reload()
            elif idx == 1 and not self._check_loaded:
                QTimer.singleShot(0, self.refresh_check)
            elif idx == 2:
                self.diag_page.reload()

    return ActionLogPage, SelfCheckPage, DiagnosticsPage, HealthLogDialog
