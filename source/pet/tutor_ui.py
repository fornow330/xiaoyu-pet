# -*- coding: utf-8 -*-
"""私教窗：计划、今日任务、笔记和恢复/清除。

main 在全部辅助类和函数定义完成后调用 build(globals()) 注入依赖。
"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__") or k in ("TutorDialog",):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    class TutorDialog(_OutsideCloseMixin, QDialog):
        """私教：让大模型排学习计划，按天盯进度，随时答疑、整理资料。"""

        def __init__(self, pet):
            super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            self.pet = pet
            self.st = tutor_load()
            self.worker = None
            self._busy = False
            self.setWindowTitle(PET_NAME + " · 私教")
            self.setStyleSheet(STYLE_SET)
            self.resize(*dialog_size(560, 780, pet))
            v = QVBoxLayout(self)
            v.setContentsMargins(14, 12, 14, 12)

            # ---- 学习目标
            form = QGridLayout()
            form.setHorizontalSpacing(8)
            form.addWidget(QLabel("学什么"), 0, 0)
            self.ed_subject = QLineEdit(str(self.st.get("subject") or ""))
            self.ed_subject.setPlaceholderText("例如：Python 基础 / 监理规范 / 英语口语")
            form.addWidget(self.ed_subject, 0, 1, 1, 3)
            form.addWidget(QLabel("目标"), 1, 0)
            self.ed_goal = QLineEdit(str(self.st.get("goal") or ""))
            self.ed_goal.setPlaceholderText("例如：两周能独立写小脚本")
            form.addWidget(self.ed_goal, 1, 1, 1, 3)
            form.addWidget(QLabel("周期"), 2, 0)
            self.cb_days = QComboBox()
            for d in ("7 天", "14 天", "30 天"):
                self.cb_days.addItem(d)
            try:
                self.cb_days.setCurrentIndex(("7 天", "14 天", "30 天").index(
                    "%d 天" % int(self.st.get("days") or 14)))
            except Exception:
                self.cb_days.setCurrentIndex(1)
            form.addWidget(self.cb_days, 2, 1)
            form.addWidget(QLabel("每天"), 2, 2)
            self.sp_min = QSpinBox()
            self.sp_min.setRange(10, 240)
            self.sp_min.setSingleStep(5)
            self.sp_min.setValue(int(self.st.get("minutes") or 30))
            self.sp_min.setSuffix(" 分钟")
            form.addWidget(self.sp_min, 2, 3)
            form.addWidget(QLabel("水平"), 3, 0)
            self.cb_level = QComboBox()
            self.cb_level.addItems(("零基础", "入门", "进阶"))
            try:
                self.cb_level.setCurrentIndex(("零基础", "入门", "进阶").index(
                    str(self.st.get("level") or "入门")))
            except Exception:
                self.cb_level.setCurrentIndex(1)
            form.addWidget(self.cb_level, 3, 1)
            self.cb_remind = QCheckBox("每天提醒")
            self.cb_remind.setChecked(bool(CFG.get("tutor_on", True)))
            form.addWidget(self.cb_remind, 3, 2, 1, 2)
            form.addWidget(QLabel("提醒"), 4, 0)
            self.ed_time = QLineEdit(str(CFG.get("tutor_time") or "10:00"))
            self.ed_time.setPlaceholderText("每天几点提醒，如 10:00")
            form.addWidget(self.ed_time, 4, 1)
            form.addWidget(QLabel("隔"), 4, 2)
            self.sp_nag = QSpinBox()
            self.sp_nag.setRange(10, 240)
            self.sp_nag.setValue(_num(CFG.get("tutor_nag_min"), 60, lo=10, hi=720))
            self.sp_nag.setSuffix(" 分钟再催")
            form.addWidget(self.sp_nag, 4, 3)
            form.addWidget(QLabel("补课"), 5, 0)
            self.sp_lookback = QSpinBox()
            self.sp_lookback.setRange(1, 30)
            self.sp_lookback.setValue(_num(CFG.get("tutor_lookback_days", 3), 3, lo=1, hi=60))
            self.sp_lookback.setSuffix(" 天内没做完的带着做")
            form.addWidget(self.sp_lookback, 5, 1, 1, 3)
            v.addLayout(form)

            row = QHBoxLayout()
            self.btn_gen = QPushButton("生成 / 重新生成计划")
            self.btn_gen.clicked.connect(self.generate)
            row.addWidget(self.btn_gen)
            btn_plan = QPushButton("看完整计划")
            btn_plan.clicked.connect(self.show_full_plan)
            row.addWidget(btn_plan)
            self.btn_clear = QPushButton("清除计划")
            self.btn_clear.clicked.connect(self.clear_plan)
            row.addWidget(self.btn_clear)
            self.btn_prev = QPushButton("恢复上一版")
            self.btn_prev.setToolTip("换计划或清除前的版本还在，误操作可以退回去")
            self.btn_prev.clicked.connect(self.restore_prev)
            row.addWidget(self.btn_prev)
            self.lb_state = QLabel("")
            self.lb_state.setStyleSheet("color:#9a8471;font-size:11px;")
            self.lb_state.setWordWrap(True)
            row.addWidget(self.lb_state, 1)
            v.addLayout(row)

            # ---- 今日任务
            self.lb_today = QLabel("还没有学习计划")
            self.lb_today.setStyleSheet("color:#5f5548;font-size:12px;")
            self.lb_today.setWordWrap(True)
            v.addWidget(self.lb_today)
            self.lb_hint = QLabel("勾上代表完成；取消勾选可以撤回。")
            self.lb_hint.setStyleSheet("color:#9a8471;font-size:11px;")
            v.addWidget(self.lb_hint)
            self.list_tasks = QListWidget()
            self.list_tasks.setWordWrap(True)
            self.list_tasks.setMaximumHeight(170)
            self.list_tasks.itemChanged.connect(self.on_item_changed)
            v.addWidget(self.list_tasks)
            vt = QHBoxLayout()
            btn_now = QPushButton("现在提醒我")
            btn_now.clicked.connect(lambda: self.pet.tutor_remind(force=True))
            vt.addWidget(btn_now)
            btn_all = QPushButton("全部标记完成")
            btn_all.clicked.connect(self.mark_all)
            vt.addWidget(btn_all)
            btn_mute = QPushButton("今天别再催")
            btn_mute.clicked.connect(self.mute_today)
            vt.addWidget(btn_mute)
            btn_shift = QPushButton("顺延补做")
            btn_shift.setToolTip("把以前没做完的任务挪到今天，重新排进今日清单")
            btn_shift.clicked.connect(self.shift_back)
            vt.addWidget(btn_shift)
            btn_skip = QPushButton("跳过补做")
            btn_skip.setToolTip("不再催这些旧任务；不会算完成，也不会删计划")
            btn_skip.clicked.connect(self.skip_back)
            vt.addWidget(btn_skip)
            vt.addStretch(1)
            v.addLayout(vt)

            # ---- 问一句
            v.addWidget(QLabel("学习中卡住就问："))
            qa = QHBoxLayout()
            self.ed_q = QLineEdit()
            self.ed_q.setPlaceholderText("例如：这部分公式为什么要先乘系数？")
            self.ed_q.returnPressed.connect(self.ask)
            qa.addWidget(self.ed_q, 1)
            self.btn_ask = QPushButton("问")
            self.btn_ask.clicked.connect(self.ask)
            qa.addWidget(self.btn_ask)
            v.addLayout(qa)
            self.tb_answer = QTextBrowser()
            self.tb_answer.setMaximumHeight(120)
            v.addWidget(self.tb_answer)

            # ---- 资料整理
            v.addWidget(QLabel("资料整理（粘贴笔记/网页文字，整理成可复习的笔记）："))
            self.ed_material = QPlainTextEdit()
            self.ed_material.setPlaceholderText("把要整理的内容贴进来…")
            self.ed_material.setMaximumHeight(90)
            v.addWidget(self.ed_material)
            nm = QHBoxLayout()
            self.ed_topic = QLineEdit()
            self.ed_topic.setPlaceholderText("这段资料的主题，例如：网络分层")
            nm.addWidget(self.ed_topic, 1)
            self.btn_note = QPushButton("整理成笔记")
            self.btn_note.clicked.connect(self.make_note)
            nm.addWidget(self.btn_note)
            btn_notes = QPushButton("打开笔记")
            btn_notes.clicked.connect(self.open_notes)
            nm.addWidget(btn_notes)
            v.addLayout(nm)

            v.addStretch(1)
            close = QPushButton("关闭")
            close.clicked.connect(self.close)
            v.addWidget(close)
            self.refresh()
            attach_outside_close(self)

        # ---- 数据
        def closeEvent(self, e):
            try:
                self._save_settings()
            except Exception:
                softlog.log_exception('tutor_ui.build.TutorDialog.closeEvent@191', gap=60)
                pass
            # 窗口要销毁前先把还在跑的模型线程收掉，避免 QThread 被窗口带走
            for name in ("worker", "ask_worker", "note_worker"):
                w = getattr(self, name, None)
                if w is None:
                    continue
                try:
                    if w.isRunning():
                        w.wait(600)
                    if w.isRunning():
                        w.terminate()
                        w.wait(400)
                except Exception:
                    softlog.log_exception('tutor_ui.build.TutorDialog.closeEvent@204', gap=60)
                    pass
                try:
                    w.deleteLater()
                except Exception:
                    softlog.log_exception('tutor_ui.build.TutorDialog.closeEvent@208', gap=60)
                    pass
            super().closeEvent(e)

        def _save_settings(self):
            hhmm = self.ed_time.text().strip()
            if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", hhmm):
                hhmm = "10:00"
                self.ed_time.setText(hhmm)
            CFG["tutor_time"] = hhmm
            CFG["tutor_nag_min"] = int(self.sp_nag.value())
            CFG["tutor_lookback_days"] = int(self.sp_lookback.value())
            CFG["tutor_on"] = bool(self.cb_remind.isChecked())
            save_cfg(CFG)


        def _save_done(self, date_str, idxs):
            if not date_str:
                return
            done = self.st.setdefault("done", {})
            done[date_str] = sorted(set(int(i) for i in idxs))
            tutor_save(self.st)

        def _today_summary(self):
            rows = tutor_pending_rows(self.st)
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            today_rows = [r for r in rows if r["date"] == today_str and r["today"]]
            back_rows = [r for r in rows if r["date"] != today_str]
            return rows, today_rows, back_rows

        def refresh(self):
            self.st = tutor_load()
            try:
                self.btn_prev.setEnabled(bool(tutor_has_prev()))
            except Exception:
                softlog.log_exception('tutor_ui.build.TutorDialog.refresh@242', gap=60)
                pass
            if not (self.st.get("items") or []):
                if CFG.get("tutor_plan_inherited"):
                    try:
                        config_migrate.acknowledge_tutor_plan(CFG)
                        save_cfg(CFG)
                    except Exception:
                        softlog.log_exception('tutor_ui.build.TutorDialog.refresh@249', gap=60)
                        pass
                self.lb_today.setText("还没有学习计划：填好学什么和目标，再点「生成 / 重新生成计划」。")
                self.lb_hint.setVisible(False)
                self.list_tasks.clear()
                self.lb_state.setText("当前没有计划" +
                                      ("；可点「恢复上一版」找回" if tutor_has_prev() else ""))
                self.btn_clear.setEnabled(False)
                return
            self.lb_hint.setVisible(True)
            self.btn_clear.setEnabled(not self._busy)
            idx, tasks, title = tutor_today(self.st)
            total = int(self.st.get("days") or 0)
            pending, today_pending, back_pending = self._today_summary()
            rows = tutor_pending_rows(self.st, include_done=True)
            if not tasks and not pending:
                self.lb_today.setText("这份计划已经走完了；想继续可以重新生成。")
                self.list_tasks.clear()
                self.lb_state.setText("共 %d 天" % total if total else "")
                return
            if not tasks:
                self.lb_today.setText("计划已走完，还有 %d 项以前的没做完" % len(back_pending))
            else:
                done_n = len([i for i in tutor_done_for(
                    self.st, datetime.date.today().strftime("%Y-%m-%d")) if i < len(tasks)])
                extra = " · 另有 %d 项补做" % len(back_pending) if back_pending else ""
                self.lb_today.setText("第 %d/%d 天 · %s · 今日 %d/%d 项%s" % (
                    idx, total, title or "今日任务", done_n, len(tasks), extra))
            self.list_tasks.blockSignals(True)
            self.list_tasks.clear()
            # 完成率：按整份计划的任务数算，补做勾选也计入。
            all_tasks = sum(len(i.get("tasks") or []) for i in (self.st.get("items") or []))
            done_total = sum(len(v or []) for v in (self.st.get("done") or {}).values())
            skipped_total = sum(len(v or []) for v in (self.st.get("skipped") or {}).values())
            rate = int(round(done_total * 100.0 / all_tasks)) if all_tasks else 0
            self.lb_state.setText("计划完成 %d/%d 项 · %d%%%s%s" % (
                min(done_total, all_tasks), all_tasks, min(rate, 100),
                (" · 跳过 %d 项" % skipped_total) if skipped_total else "",
                " · 旧版本保留的计划" if CFG.get("tutor_plan_inherited") else ""))
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            for r in rows:
                label = r["text"] if r["date"] == today_str else \
                    "补 · 第 %d 天：%s" % (r["day"], r["text"])
                item = QListWidgetItem(label)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if r.get("done") else Qt.Unchecked)
                item.setData(Qt.UserRole, (r["date"], r["idx"]))
                self.list_tasks.addItem(item)
            self.list_tasks.blockSignals(False)

        def on_item_changed(self, item):
            self._apply_checks()
            log_action("私教", "执行 · 勾选今日任务", "已写回对应日期", "ok")

        def _apply_checks(self):
            by_date = {}
            checked = total = 0
            for i in range(self.list_tasks.count()):
                it = self.list_tasks.item(i)
                data = it.data(Qt.UserRole) or ()
                if len(data) != 2:
                    continue
                dstr, idx = data
                by_date.setdefault(dstr, set(tutor_done_for(self.st, dstr)))
                if it.checkState() == Qt.Checked:
                    by_date[dstr].add(int(idx))
                    checked += 1
                else:
                    by_date[dstr].discard(int(idx))
                total += 1
            for dstr, idxs in by_date.items():
                self._save_done(dstr, idxs)
            self.st = tutor_load() or self.st
            pending, today_pending, back_pending = self._today_summary()
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            idx, tasks, title = tutor_today(self.st)
            done_n = len([i for i in tutor_done_for(self.st, today_str) if i < len(tasks)])
            extra = " · 另有 %d 项补做" % len(back_pending) if back_pending else ""
            self.lb_today.setText("第 %d/%d 天 · %s · 今日 %d/%d 项%s" % (
                idx, int(self.st.get("days") or 0), title or "今日任务",
                done_n, len(tasks), extra))

        def clear_plan(self):
            if self._busy:
                return
            self.st = tutor_load()
            items = self.st.get("items") or []
            if not items:
                self.refresh()
                self.lb_state.setText("当前没有计划")
                return
            done_n = sum(len(v or []) for v in (self.st.get("done") or {}).values())
            tip = "清除后会删掉整份计划"
            if done_n:
                tip += "和已勾选的 %d 项进度" % done_n
            tip += "，笔记不会删。继续吗？"
            ans = QMessageBox.question(
                self, "清除学习计划", tip,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ans != QMessageBox.Yes:
                return
            tutor_archive_current()
            if not tutor_clear():
                QMessageBox.warning(self, "清除失败", "计划文件删不掉，请稍后再试。")
                return
            self.st = {}
            self.ed_subject.clear()
            self.ed_goal.clear()
            self.cb_level.setCurrentIndex(1)
            self.cb_days.setCurrentIndex(0)
            self.refresh()
            self.lb_state.setText("计划已清除")
            log_action("私教", "执行 · 清除学习计划",
                       "已删除计划与进度，笔记保留", "ok")
            if getattr(self.pet, "speaker", None):
                self.pet.speaker.say("计划清掉了。想开始时，填好科目和目标喊我就行。",
                                    interrupt=False, source="私教")

        def restore_prev(self):
            if self._busy:
                return
            if not tutor_has_prev():
                QMessageBox.information(self, "没有上一版", "还没有可恢复的旧计划。")
                return
            st = tutor_restore_prev()
            if not st:
                QMessageBox.warning(self, "恢复失败", "上一版计划读不出来，文件可能不完整。")
                return
            self.st = st
            self.refresh()
            self.lb_state.setText("已恢复上一版：%d 天 · 共 %d 项任务" % (
                len(st.get("items") or []),
                sum(len(i.get("tasks") or []) for i in (st.get("items") or []))))
            log_action("私教", "执行 · 恢复上一版计划",
                       "已恢复 %d 天计划" % len(st.get("items") or []), "ok")
            if getattr(self.pet, "speaker", None):
                self.pet.speaker.say("上一版计划找回来了，接着按它走。",
                                    interrupt=False, source="私教")

        def mark_all(self):
            self.list_tasks.blockSignals(True)
            for i in range(self.list_tasks.count()):
                self.list_tasks.item(i).setCheckState(Qt.Checked)
            self.list_tasks.blockSignals(False)
            self._apply_checks()
            log_action("私教", "执行 · 全部勾选", "今日与补做已全部标记完成", "ok")

        def _back_rows(self):
            self.st = tutor_load() or self.st
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            return [r for r in tutor_pending_rows(self.st) if r["date"] != today_str]

        def shift_back(self):
            """把旧任务挪进今天：不制造两个进度，旧那天直接标完成。"""
            back = self._back_rows()
            if not back:
                self.lb_state.setText("没有需要顺延的补做。")
                return
            ans = QMessageBox.question(
                self, "顺延补做",
                "把 %d 项以前没做完的任务挪到今天？\n旧日期会标完成，今日清单会变长。"
                % len(back), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans != QMessageBox.Yes:
                return
            idx, tasks, _title = tutor_today(self.st)
            item = next((x for x in (self.st.get("items") or [])
                         if int(x.get("day", 0) or 0) == idx), None)
            if item is None:
                self.lb_state.setText("找不到今天的计划，先生成一份。")
                return
            cur = list(item.get("tasks") or [])
            texts = set(str(t).strip() for t in cur)
            added = 0
            for r in back:
                text = str(r["text"]).strip()
                if text and text not in texts:
                    cur.append(text)
                    texts.add(text)
                    added += 1
                done = self.st.setdefault("done", {}).setdefault(r["date"], [])
                if int(r["idx"]) not in [int(x) for x in done if str(x).isdigit()]:
                    done.append(int(r["idx"]))
            item["tasks"] = cur
            tutor_save(self.st)
            self.refresh()
            self.lb_state.setText("已顺延 %d 项到今天（%d 项重复的没再复制）" %
                                  (len(back), len(back) - added))
            log_action("私教", "执行 · 顺延补做", "补做=%d 新增=%d" % (len(back), added), "ok")

        def skip_back(self):
            """跳过旧补做：只停止再催，不标记完成、不删任务。"""
            back = self._back_rows()
            if not back:
                self.lb_state.setText("没有需要跳过的补做。")
                return
            ans = QMessageBox.question(
                self, "跳过补做",
                "不再催这 %d 项旧任务？\n它们不会算完成，计划本身和今日任务都不动。"
                % len(back), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans != QMessageBox.Yes:
                return
            skipped = self.st.setdefault("skipped", {})
            for r in back:
                arr = skipped.setdefault(r["date"], [])
                if int(r["idx"]) not in [int(x) for x in arr if str(x).isdigit()]:
                    arr.append(int(r["idx"]))
            tutor_save(self.st)
            self.refresh()
            self.lb_state.setText("已跳过 %d 项旧补做" % len(back))
            log_action("私教", "执行 · 跳过补做", "跳过=%d" % len(back), "ok")

        def mute_today(self):
            self.st = tutor_load() or self.st
            self.st["mute_day"] = datetime.date.today().strftime("%Y-%m-%d")
            tutor_save(self.st)
            log_action("私教", "设置 · 今天不再提醒", "已静音到今天结束", "ok")
            if getattr(self.pet, "speaker", None):
                self.pet.speaker.say("好，今天就先不催了，想学时再喊我。",
                                    interrupt=False, source="私教")

        def open_notes(self):
            path = os.path.join(TUTOR_DIR, "notes")
            try:
                os.makedirs(path, exist_ok=True)
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
            except Exception:
                QMessageBox.information(self, "笔记目录", path)

        def show_full_plan(self):
            self.st = tutor_load() or self.st
            items = self.st.get("items") or []
            if not items:
                QMessageBox.information(self, "还没有计划", "先生成一份学习计划吧。")
                return
            dlg = QDialog(self)
            dlg.setWindowTitle(PET_NAME + " · 完整学习计划")
            dlg.setStyleSheet(STYLE_SET)
            dlg.resize(*dialog_size(540, 600, self.pet))
            vv = QVBoxLayout(dlg)
            tb = QTextBrowser()
            parts = ["<h3>%s · %d 天 · 每天 %d 分钟</h3>" % (
                _html.escape(str(self.st.get("subject") or "学习")),
                int(self.st.get("days") or len(items)),
                int(self.st.get("minutes") or 0))]
            if self.st.get("goal"):
                parts.append("<p>目标：%s</p>" % _html.escape(str(self.st.get("goal"))))
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            for it in items:
                day = int(it.get("day") or 0)
                dstr = tutor_date_for_day(self.st, day)
                done = tutor_done_for(self.st, dstr) if dstr else set()
                mark = "●" if dstr == today_str else ""
                parts.append("<p><b>第 %d 天 · %s %s</b><br>%s</p>" % (
                    day, _html.escape(dstr), mark, _html.escape(str(it.get("title") or ""))))
                for i, t in enumerate(it.get("tasks") or []):
                    parts.append("%s %s<br>" % (
                        "✓" if i in done else "○", _html.escape(str(t))))
            tb.setHtml("".join(parts))
            vv.addWidget(tb)
            b = QPushButton("关闭")
            b.clicked.connect(dlg.accept)
            vv.addWidget(b)
            dlg.exec_()

        # ---- 生成计划
        def generate(self):
            subject = self.ed_subject.text().strip()
            goal = self.ed_goal.text().strip()
            if not subject:
                QMessageBox.warning(self, "缺科目", "先写学什么，比如「Python 基础」。")
                return
            # 下拉项被清空/手改成没数字时不能让整个生成流程抛异常
            try:
                days = int(re.findall(r"\d+", self.cb_days.currentText())[0])
            except Exception:
                days = 7
            days = max(1, min(365, days))
            if self.st.get("items"):
                done_n = sum(len(v or []) for v in (self.st.get("done") or {}).values())
                if done_n:
                    ans = QMessageBox.question(
                        self, "重新生成？",
                        "新计划生成成功后才会替换当前计划，并清空已勾选的 %d 项进度；"
                        "生成失败会保留原计划。继续吗？" % done_n,
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                    if ans != QMessageBox.Yes:
                        return
            self._save_settings()
            self._busy = True
            self.btn_gen.setEnabled(False)
            self.btn_clear.setEnabled(False)
            self.lb_state.setText("正在生成…只有新计划成功保存后才会替换旧计划")
            log_action("私教", "请求 · 生成学习计划",
                       "科目=%s · 目标=%s · 水平=%s · %d 天 · 每天 %d 分钟" % (
                           subject, goal or "未填", self.cb_level.currentText(),
                           days, self.sp_min.value()), "ok")
            self.worker = TutorPlanWorker(subject, goal, days, self.sp_min.value(),
                                          self.cb_level.currentText())
            self.worker.done.connect(self._plan_ready)
            self.worker.failed.connect(self._plan_failed)
            self.worker.start()

        def _plan_ready(self, plan):
            self._busy = False
            self.btn_gen.setEnabled(True)
            if not tutor_plan_ok(plan):
                self._plan_failed("模型返回的计划不完整，新计划未保存，原计划保持不变")
                return
            # 新计划已经完整，先留旧版，再原子替换；任何一步失败都不动旧计划。
            self.st = tutor_load()
            tutor_archive_current()
            if not tutor_save(plan):
                self._plan_failed("计划保存失败，新计划未生效，原计划保持不变")
                return
            self.st = plan
            self.refresh()
            self.lb_state.setText("计划已生成：%d 天 · 共 %d 项任务；旧版可点「恢复上一版」" % (
                len(plan.get("items") or []),
                sum(len(i.get("tasks") or []) for i in (plan.get("items") or []))))
            log_action("私教", "回复 · 计划已排好",
                       "共 %d 天，今天：%s" % (len(plan.get("items") or []),
                                              "；".join(tutor_today(plan)[1])[:160]), "ok")
            if getattr(self.pet, "speaker", None):
                self.pet.speaker.say("计划排好了，今天先做这几件：%s" % (
                    "；".join(tutor_today(plan)[1])[:80] or "看第一天安排"), interrupt=False,
                    source="私教")

        def _plan_failed(self, msg):
            self._busy = False
            self.btn_gen.setEnabled(True)
            self.refresh()
            self.lb_state.setText(msg)
            log_action("私教", "失败 · 生成计划", msg, "failed")

        # ---- 问答
        def ask(self):
            q = self.ed_q.text().strip()
            if not q:
                return
            self.ed_q.clear()
            self.btn_ask.setEnabled(False)
            self.tb_answer.setPlainText("想一想…")
            log_action("私教", "请求 · 提问", q[:160], "ok")
            self.ask_worker = TutorAskWorker(q, self.st)
            self.ask_worker.done.connect(self._answer)
            self.ask_worker.start()

        def _answer(self, text):
            self.btn_ask.setEnabled(True)
            self.tb_answer.setPlainText(text)
            log_action("私教", "回复 · 答疑", text[:160], "ok")
            if getattr(self.pet, "speaker", None):
                self.pet.speaker.say(text[:120], interrupt=False, source="私教答疑")

        # ---- 资料整理
        def make_note(self):
            material = self.ed_material.toPlainText().strip()
            if len(material) < 20:
                QMessageBox.warning(self, "资料太短", "至少贴 20 个字，我才能整理出笔记。")
                return
            topic = self.ed_topic.text().strip() or "学习资料"
            self.btn_note.setEnabled(False)
            self.btn_note.setText("整理中…")
            log_action("私教", "请求 · 整理资料", "主题=%s · %d 字" % (topic, len(material)), "ok")
            self.note_worker = TutorNoteWorker(material, topic)
            self.note_worker.done.connect(self._note)
            self.note_worker.start()

        def _note(self, text):
            self.btn_note.setEnabled(True)
            self.btn_note.setText("整理成笔记")
            self.tb_answer.setPlainText(text)
            log_action("私教", "回复 · 笔记已整理",
                       "已存到 tutor\\notes · %d 字" % len(text), "ok" if text else "failed")

    return TutorDialog
