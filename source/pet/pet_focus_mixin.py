# -*- coding: utf-8 -*-
"""PetWindow 的专注计时与统计方法组（mixin）。

从 main.py 拆出；计时器、提示话术与配置依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num

from pet_controllers import next_seq_id


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetFocusMixin:
    # ---- 专注（番茄钟）
    def focus_left_text(self):
        if not self.focus_on:
            return ""
        left = int(max(0, self.focus_end - time.time()))
        return "%02d:%02d" % (left // 60, left % 60)

    def focus_stats_text(self):
        st = CFG.get("focus_stats")
        today = time.strftime("%Y-%m-%d")
        if not isinstance(st, dict) or st.get("date") != today:
            return "今日专注 0 分钟 / 0 次"
        return "今日专注 %d 分钟 / %d 次" % (
            int(st.get("minutes", 0) or 0), int(st.get("sessions", 0) or 0))

    def _bump_focus_stats(self, minutes):
        try:
            minutes = int(minutes)
        except Exception:
            return
        if minutes <= 0:
            return
        today = time.strftime("%Y-%m-%d")
        st = CFG.get("focus_stats")
        if not isinstance(st, dict) or st.get("date") != today:
            st = {"date": today, "minutes": 0, "sessions": 0}
        st["minutes"] = int(st.get("minutes", 0) or 0) + minutes
        st["sessions"] = int(st.get("sessions", 0) or 0) + 1
        CFG["focus_stats"] = st
        save_cfg(CFG)

    def open_folder_quick(self, name="桌面", *_):
        try:
            msg = str(self.run_ai_tool("open_folder", {"name": name}))
        except Exception as e:
            msg = "文件夹没打开：" + str(e)[:60]
        try:
            self.bubble.show_text(msg, self.tail_point(), 2200)
        except Exception:
            softlog.log_exception('main.PetWindow.open_folder_quick@11715', gap=60)
            pass
        return msg

    # ---- 一次性的快捷提醒
    def add_quick_reminder(self, minutes=10, text="时间到啦", *_):
        if isinstance(minutes, bool):
            minutes = 10
        try:
            mins = max(1, min(1440, int(minutes)))
        except Exception:
            mins = 10
        text = str(text or "时间到啦").strip()[:80] or "时间到啦"
        try:
            rs = self._reminder_records()
            rid = next_seq_id(CFG, "reminder_seq", rs)
            rec = {"id": rid, "due": time.time() + mins * 60, "text": text}
            rs.append(rec)
            saved = True
            try:
                save_cfg(CFG)
            except Exception:
                saved = False
            try:
                self._schedule_reminder(rec)
            except Exception:
                softlog.log_exception('main.PetWindow.add_quick_reminder@11741', gap=60)
                pass
            msg = "好，%d 分钟后提醒你「%s」" % (mins, text)
            if not saved:
                msg += "（配置没写成功，重启后可能丢）"
        except Exception as e:
            msg = "提醒没记上：" + str(e)[:60]
        try:
            self.bubble.show_text(msg, self.tail_point(), 3200)
        except Exception:
            softlog.log_exception('main.PetWindow.add_quick_reminder@11750', gap=60)
            pass
        return msg

    def ask_reminder(self, *_):
        mins, ok = QInputDialog.getInt(self, PET_NAME + " · 定时提醒",
                                       "几分钟后提醒你？", 10, 1, 1440, 1)
        if not ok:
            return
        text, ok2 = QInputDialog.getText(self, PET_NAME + " · 定时提醒",
                                         "提醒内容：", QLineEdit.Normal, "时间到啦")
        if not ok2:
            return
        self.add_quick_reminder(mins, text)

    def start_focus_minutes(self, mins):
        mins = max(1, min(180, int(mins)))
        log_action("专注", "开始专注", "%d 分钟" % mins, "ok")
        self.focus_on = True
        self.focus_end = time.time() + mins * 60
        self.t_focus.start(1000)
        self._focus_started_at = time.time()
        self.sleeping = False
        self.cur = "wave"
        self.set_face("wave", fade=0.2)
        self.pose_until = time.time() + 2.6
        self.bubble.show_text(prompt_one("focus_start"), self.tail_point(), 5000)
        self.tray.setToolTip("%s · 专注中 %02d:00" % (PET_NAME, mins))
        self.tray.showMessage(PET_NAME, "专注 %d 分钟，开始！" % mins,
                              QSystemTrayIcon.Information, 3000)

    def toggle_focus(self):
        if self.focus_on:
            self.end_focus(False)
            return
        self.start_focus_minutes(_num(CFG.get("focus_min", 25), 25, lo=1, hi=600))

    def on_focus_tick(self):
        if not self.focus_on:
            return
        left = self.focus_left_text()
        self.tray.setToolTip("%s · 专注中 %s" % (PET_NAME, left))
        if time.time() >= self.focus_end:
            self.end_focus(True)

    def end_focus(self, natural=True):
        log_action("专注", "结束专注", "自然到点" if natural else "手动结束", "ok")
        self.focus_on = False
        try:
            self.t_focus.stop()
        except Exception:
            softlog.log_exception('main.PetWindow.end_focus@11800', gap=60)
            pass
        try:
            started = float(getattr(self, "_focus_started_at", 0) or 0)
            if started > 0:
                mins = int((time.time() - started) / 60)
                if mins > 0:
                    self._bump_focus_stats(mins)
            self._focus_started_at = 0.0
        except Exception:
            softlog.log_exception('main.PetWindow.end_focus@11809', gap=60)
            pass
        self.tray.setToolTip(PET_NAME + " 在桌面上 · v" + VERSION)
        if not natural:
            self.bubble.show_text("专注结束～", self.tail_point(), 2000)
            return
        text = prompt_one("focus_end")
        self.bubble.show_text(text, self.tail_point(), 6000, speak=False)
        if CFG.get("tts_enabled"):
            self.speaker.say(text, interrupt=True)
        self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Information, 5000)
        self.cur = "wave"
        self.set_face("wave", fade=0.2)
        self.pose_until = time.time() + 3.0
        # 专注完顺手把久坐计时清零，接着就是休息提醒
        self.next_sit = time.time()

    # ---- 贴边：扒在屏幕边 → 变小翅膀 → 鼠标靠近唤醒
    CONTACT = 3      # 人物边缘离屏幕边 3px 以内算"贴上了"


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetFocusMixin
