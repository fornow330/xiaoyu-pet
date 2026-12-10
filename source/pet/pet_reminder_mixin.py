# -*- coding: utf-8 -*-
"""PetWindow 的免打扰与提醒方法组（mixin）。

从 main.py 拆出；提醒存储、系统状态与界面依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetReminderMixin:
    def _auto_dnd_reason(self):
        """自动免打扰：专注、全屏、会议。返回中文原因或空串。

        夜间不在这里判断：夜间只由 quiet_start/quiet_end 压普通气泡，
        健康提醒照常；避免再留一套 dnd_night 和它抢同一段时间。
        """
        if getattr(self, "focus_on", False):
            self._dnd_full_reset()
            return "专注计时"
        # 领域展开是本程序自己的沉浸画面，不是别人开的全屏应用；
        # 创建开场层期间桌宠会先隐藏，也要提前标记，避免那几秒被当成桌面全屏。
        if getattr(self, "domain_on", False) or getattr(self, "_domain_opening", False):
            self._dnd_full_reset()
            return ""
        try:
            import ctypes
            from ctypes import wintypes
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd:
                self._dnd_full_reset()
                return ""
            pid = wintypes.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if int(pid.value) == os.getpid():
                self._dnd_full_reset()
                return ""
            # 桌面 / 任务栏本身铺满整屏，不能当成"全屏应用"；否则领域或透明窗一盖，
            # 前台会落到 Progman/WorkerW，白白触发免打扰。
            cls = ctypes.create_unicode_buffer(128)
            ctypes.windll.user32.GetClassNameW(hwnd, cls, 128)
            if (cls.value or "") in ("Progman", "WorkerW", "Shell_TrayWnd",
                                     "Shell_SecondaryTrayWnd", "TaskListThumbnailWnd"):
                self._dnd_full_reset()
                return ""
            # 最大化但仍有标题栏的窗口是"最大化"，不是无边框全屏；任务栏自动隐藏时
            # 它的尺寸也会盖满屏幕，不能再靠尺寸一刀切。
            if ctypes.windll.user32.IsZoomed(hwnd):
                self._dnd_full_reset()
                return ""
            # 截图 / 录屏 / 取色器的全屏蒙层通常是分层、点击穿透的工具窗：
            # 它不是用户真在看的全屏内容，不能因此吞掉喝水提醒。
            ex = int(ctypes.windll.user32.GetWindowLongW(hwnd, -20) or 0)
            if (ex & 0x00000080) or ((ex & 0x00080000) and (ex & 0x00000020)):
                self._dnd_full_reset()
                return ""
            rect = wintypes.RECT()
            if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                self._dnd_full_reset()
                return ""
            # 用窗口自己所在的那块显示器判定，不再用“光标所在屏”与 Qt 逻辑尺寸：
            # 多屏时窗口可能在副屏、光标在主屏；高 DPI 下 Win32 物理像素和 Qt
            # 逻辑像素也不是同一套。MonitorFromWindow 同时解决这两个兼容性问题。
            mon = ctypes.windll.user32.MonitorFromWindow(hwnd, 2)  # NEAREST
            mon_box = None
            if mon:
                class _MONITORINFO(ctypes.Structure):
                    _fields_ = [("cbSize", wintypes.DWORD),
                                ("rcMonitor", wintypes.RECT),
                                ("rcWork", wintypes.RECT),
                                ("dwFlags", wintypes.DWORD)]
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if ctypes.windll.user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                    mon_box = (mi.rcMonitor.left, mi.rcMonitor.top,
                               mi.rcMonitor.right, mi.rcMonitor.bottom)
            full = bool(mon_box) and _rect_covers_monitor(
                (rect.left, rect.top, rect.right, rect.bottom), mon_box)
            if full:
                # 截图工具的全屏蒙层只存在两三秒；必须同一前台窗口持续铺满
                # 6 秒才算"真在看全屏内容"，短闪不再触发免打扰。
                if not self._dnd_full_stable(hwnd):
                    return ""
                return "全屏应用"
            self._dnd_full_reset()
            try:
                import psutil
                name = psutil.Process(int(pid.value)).name().lower()
            except Exception:
                name = ""
            for app, label in (("zoom", "会议中"), ("wemeetapp", "会议中"),
                               ("teams", "会议中"), ("dingtalk", "会议中"),
                               ("voov", "会议中"), ("skype", "通话中")):
                if app in name and ("会议" in label or "通话" in label):
                    return label
        except Exception:
            softlog.log_exception('main.PetWindow._auto_dnd_reason@12616', gap=60)
            pass
        return ""

    DND_FULL_DELAY = 6.0

    def _dnd_full_reset(self):
        self._dnd_full_hwnd = 0
        self._dnd_full_since = 0.0

    def _dnd_full_stable(self, hwnd, now=None):
        """同一个前台窗口连续铺满屏幕超过 6 秒，才认为用户真进入了全屏。"""
        now = time.monotonic() if now is None else now
        if int(getattr(self, "_dnd_full_hwnd", 0) or 0) != int(hwnd):
            self._dnd_full_hwnd = int(hwnd)
            self._dnd_full_since = now
            return False
        return now - float(getattr(self, "_dnd_full_since", now)) >= self.DND_FULL_DELAY

    def on_dnd_tick(self):
        reason = self._auto_dnd_reason()
        prev = getattr(self, "_dnd_reason", "")
        if reason == prev:
            return
        self._dnd_reason = reason
        if reason:
            self.show_status("自动免打扰 · " + reason)
            self.bubble.show_text("检测到%s，我先自动免打扰；喝水/久坐这类提醒先不弹。"
                                  % reason, self.tail_point(), 3200, speak=False)
            log_action("免打扰", "进入 · 自动免打扰", reason, "quiet")
        else:
            if str(getattr(self, "_head_status", "")).startswith("自动免打扰"):
                self.clear_status()
            if prev:
                self.bubble.show_text("免打扰结束，可以继续提醒你啦。", self.tail_point(), 2200)
                log_action("免打扰", "退出 · 自动免打扰", prev, "quiet")

    def on_reminder(self):
        if getattr(self, "sleeping", False):
            return          # 睡着时不弹喝水/久坐/整点提醒
        if self._auto_dnd_reason():
            return          # 专注 / 全屏 / 会议自动免打扰
        now = time.time()

        def _gap_min(key, default):
            """提醒间隔：配置被改成字符串/空值时回落到默认，别让定时槽整段抛错。"""
            try:
                v = int(CFG.get(key, default) or default)
            except Exception:
                v = default
            return max(1, min(1440, v))

        fired = None
        fired_kind = ""
        if CFG.get("rem_water") and now >= self.next_water:
            self.next_water = now + _gap_min("rem_water_min", 45) * 60
            fired = prompt_lines("rem_water")
            fired_kind = "喝水提醒"
        if CFG.get("rem_sit") and now >= self.next_sit:
            self.next_sit = now + _gap_min("rem_sit_min", 60) * 60
            fired = fired or prompt_lines("rem_sit")
            fired_kind = fired_kind or "久坐提醒"
        if CFG.get("rem_eye") and now >= self.next_eye:
            self.next_eye = now + _gap_min("rem_eye_min", 45) * 60
            fired = fired or prompt_lines("rem_eye")
            fired_kind = fired_kind or "护眼提醒"
        hour = time.localtime().tm_hour
        if CFG.get("rem_hour") and hour != self.last_hour:
            self.last_hour = hour
            fired = fired or [s.format(hour=cn_hour(hour)) for s in prompt_lines("rem_hour")]
            fired_kind = fired_kind or "整点报时"
        if fired:
            begin_flow("reminder", 30)
            text = pick_unsaid(fired) or random.choice(fired)
            log_action("定时提醒", "触发 · " + (fired_kind or "定时提醒"),
                       "到点触发 · 内容=“%s”" % text[:120], "ok")
            if self.edge_mode:
                # 提醒来了，从边上整个走出来再提醒
                self.bubble.show_text(prompt_one("edge_reminder"),
                                      self.wing_center if self.edge_mode == "wing" else self.tail_point(), 1500)
                self.leave_edge()
            log_action("定时提醒", "处理 · 气泡语音",
                       "显示=头顶气泡 · 朗读=%s" % ("开" if CFG.get("tts_enabled") else "关"),
                       "ok")
            self.bubble.show_text(text, self.tail_point(), 7000, speak=False, priority=2)
            if not self.sleeping and not self.busy_move:
                self.cur = "wave"
                self.set_face("wave", fade=0.2)
                self.pose_until = time.time() + 2.6
            if CFG.get("tts_enabled"):
                self.speaker.say(text, interrupt=True)
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Information, 4000)


    def _show_custom_reminder(self, text):
        """用户自己让她记的提醒：到点弹气泡 + 可选语音 + 托盘。"""
        if getattr(self, "edge_mode", None):
            try:
                self.leave_edge()
            except Exception:
                softlog.log_exception('main.PetWindow._show_custom_reminder@12708', gap=60)
                pass
        msg = "提醒你：" + str(text or "时间到啦")
        begin_flow("reminder", 30)
        log_action("定时提醒", "触发 · 我记下的提醒",
                   "到点触发 · 内容=“%s”" % msg[:120], "ok")
        self.bubble.show_text(msg, self.tail_point(), 7000, speak=False, priority=2)
        try:
            if CFG.get("tts_enabled") or getattr(self, "wake_on", False):
                self.speaker.say(msg, interrupt=True)
            self.tray.showMessage(PET_NAME, msg, QSystemTrayIcon.Information, 4000)
        except Exception:
            softlog.log_exception('main.PetWindow._show_custom_reminder@12719', gap=60)
            pass

    def _reminder_records(self):
        return self.reminders.records

    def _schedule_reminder(self, rec):
        return self.reminders.schedule(rec)

    def _fire_reminder(self, rid):
        return self.reminders.fire(rid)

    def _restore_reminders(self):
        """启动后恢复上次没到点的提醒；过期的也补弹一次。"""
        return self.reminders.restore()

    def _end_keep_awake(self, gen=None):
        if gen is not None and gen != getattr(self, "_awake_gen", 0):
            return
        try:
            import ctypes
            # 只保留 ES_CONTINUOUS，恢复系统默认的睡眠策略
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        except Exception:
            softlog.log_exception('main.PetWindow._end_keep_awake@12742', gap=60)
            pass

    def _set_lcd_brightness(self, pct):
        """笔记本背光：LCD 设备的 IOCTL_VIDEO_SET_DISPLAY_BRIGHTNESS。"""
        try:
            import ctypes
            from ctypes import wintypes
            pct = max(0, min(100, int(pct)))
            k32 = ctypes.windll.kernel32
            k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                        wintypes.DWORD, wintypes.LPVOID,
                                        wintypes.DWORD, wintypes.DWORD,
                                        wintypes.HANDLE]
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                             wintypes.LPVOID, wintypes.DWORD,
                                             wintypes.LPVOID, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD),
                                             wintypes.LPVOID]
            k32.DeviceIoControl.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]

            class DISPLAY_BRIGHTNESS(ctypes.Structure):
                _fields_ = [("policy", ctypes.c_ubyte),
                            ("ac", ctypes.c_ubyte),
                            ("dc", ctypes.c_ubyte)]

            h = k32.CreateFileW(r"\\.\LCD", 0x80000000 | 0x40000000,
                                0x00000001 | 0x00000002, None, 3, 0, None)
            if not h or h == wintypes.HANDLE(-1).value:
                return None
            db = DISPLAY_BRIGHTNESS(3, pct, pct)  # 3 = AC | DC
            ret = wintypes.DWORD()
            ok = k32.DeviceIoControl(h, 0x0023049C, ctypes.byref(db), 3,
                                     None, 0, ctypes.byref(ret), None)
            k32.CloseHandle(h)
            if ok:
                return "屏幕亮度调到 %d%% 啦" % pct
            return None
        except Exception:
            return None


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetReminderMixin
