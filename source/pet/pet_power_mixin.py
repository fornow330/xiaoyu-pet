# -*- coding: utf-8 -*-
"""PetWindow 的空闲省电方法组（mixin）：10 分钟没互动就进真正的 0 帧。

现在的“空闲”只是把帧率降到 180ms（约 5.5 帧/秒），定时器还在跑、
呼吸相位还在算、眨眼还在排——一整天挂着就是 5.5 次/秒的稳定唤醒。

这里改成两态：
- awake：原样跑，0.18s 一句，看得见她呼吸；
- sleep：动画表、眨眼表、姿势表全停，一帧都不画（真 0 FPS），
  只留一个 60 秒的心跳去问系统“刚才有人动键鼠吗”，有人动就立刻醒。

进深睡前还要过一道“别看片看到一半她睡了”：前台全屏、或者前台是
铺开的视频站/播放器，一律不睡（见 video_now）。

叫醒的入口很多：鼠标移到她身上、点她、拖她、全局热键、托盘、右键菜单、
MCP 调用、音乐响起来、提醒到点、显示/隐藏切换——都走 power_touch。
"""
from __future__ import annotations

import ctypes
import time

from PyQt5.QtCore import QTimer

import pet_logging_core


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _act(trigger, action, detail="", status="quiet"):
    fn = globals().get("log_action") or pet_logging_core.log_action
    try:
        fn(trigger, action, detail, status)
    except Exception:
        _ = None


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_ulong)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("rcMonitor", _RECT),
                ("rcWork", _RECT), ("dwFlags", ctypes.c_uint)]


GWL_STYLE = -16
WS_CAPTION = 0x00C00000
MONITOR_DEFAULTTONEAREST = 2
_TITLE_MAX = 300


def window_shot(hwnd=None):
    """前台窗口的一次性画像：是否全屏、占屏比例、标题、PID。

    只看几何和样式，不读窗口内容，开销在微秒级；调用方负责缓存。
    """
    u = ctypes.windll.user32
    try:
        if not hwnd:
            hwnd = u.GetForegroundWindow() or 0
        if not hwnd:
            return None
        pid = ctypes.c_uint(0)
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rect = _RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rect))
        mon = u.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        area = 1.0
        screeen = 1.0
        fullscreen = False
        if u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            m = mi.rcMonitor
            mw = max(1, m.right - m.left)
            mh = max(1, m.bottom - m.top)
            screeen = float(mw * mh)
            w = max(0, rect.right - rect.left)
            h = max(0, rect.bottom - rect.top)
            area = float(w * h) / screeen
            tol = 3
            fullscreen = (abs(rect.left - m.left) <= tol and abs(rect.top - m.top) <= tol
                          and abs(rect.right - m.right) <= tol and abs(rect.bottom - m.bottom) <= tol)
        style = int(u.GetWindowLongW(hwnd, GWL_STYLE) or 0)
        if style & WS_CAPTION:
            fullscreen = False       # 还有标题栏，就不算全屏
        buf = ctypes.create_unicode_buffer(_TITLE_MAX)
        u.GetWindowTextW(hwnd, buf, _TITLE_MAX)
        return {"hwnd": int(hwnd), "pid": int(pid.value), "title": buf.value or "",
                "fullscreen": bool(fullscreen), "area": round(area, 3),
                "screen_area": screeen}
    except Exception:
        return None


def last_input_age():
    """距上一次系统输入（键鼠）多少秒；读不到返回 None。"""
    try:
        li = _LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return None
        now = ctypes.windll.kernel32.GetTickCount64() & 0xFFFFFFFF
        delta = (now - int(li.dwTime)) & 0xFFFFFFFF
        return delta / 1000.0
    except Exception:
        return None


class PetPowerMixin:
    IDLE_SLEEP_SEC = 600.0      # 10 分钟没有任何互动才进 0 帧
    HEARTBEAT_MS = 60000        # 睡着时每分钟问一次“有人动键鼠吗”
    SLEEP_MUSIC_MS = 15000
    SLEEP_IDLE_MS = 60000
    SLEEP_LIFE_MS = 60000
    SLEEP_DOMAIN_MS = 60000
    VIDEO_CHECK_MS = 5000       # 前台是不是在放片子，5 秒看一次就够
    BUSY_RETRY_MS = 30000       # 到点了但忙（看片/贴纸/气泡），半分钟后再判断
    VIDEO_BIG_AREA = 0.62       # 铺满 62% 屏幕以上才算“在看”，不是开着网页
    VIDEO_TITLE_HINTS = ("哔哩哔哩", "bilibili", "腾讯视频", "爱奇艺", "优酷",
                         "芒果tv", "youtube", "netflix", "西瓜视频", "斗鱼", "虎牙",
                         "twitch", "视频", "播放器", "mpc-hc", "potplayer", "vlc")
    NOW_PLAYING_TITLE_HINTS = ("正在播放", "正在观看", "- 播放")

    # ---- 生命周期
    def power_boot(self):
        self._power_stage = "awake"
        self._power_last = time.time()
        self._power_entered = 0.0
        self._power_wakes = 0
        self._power_live_was = False
        self._power_t = QTimer(self)
        self._power_t.setSingleShot(True)
        self._power_t.timeout.connect(self.power_step)
        self._power_arm()

    def _trim_idle_caches(self):
        """睡着时每半小时收一次场：清掉换装/合帧缓存，回收一次内存。

        这些缓存都是“用时再生成”的，清掉只会多一点合成开销，不会画错；
        一天挂机下来 RSS 会慢慢涨，靠这次整理把它拉回基线。
        """
        if getattr(self, "_power_stage", "awake") != "sleep":
            return
        now = time.time()
        if now - float(getattr(self, "_last_cache_trim", 0.0)) < 1800:
            return
        self._last_cache_trim = now
        trimmed = []
        for name, cap in (("_person_cache", 24), ("_drawn_box_cache", 8),
                          ("_tint_cache", 16), ("_domain_glow_cache", 16)):
            d = getattr(self, name, None)
            if isinstance(d, dict) and len(d) >= cap:
                d.clear()
                trimmed.append(name[1:])
        try:
            import gc
            gc.collect()
        except Exception:
            import softlog as _sl
            _sl.log_exception("power.gc", gap=60)
        if trimmed:
            _act("省电", "空闲整理", "清了 %s · 顺手回收内存" % "、".join(trimmed), "quiet")

    def power_state(self):        return {"stage": getattr(self, "_power_stage", "awake"),
                "idle_sec": round(time.time() - float(getattr(self, "_power_last", time.time())), 1),
                "wakes": int(getattr(self, "_power_wakes", 0)),
                "since_sleep": (round(time.time() - self._power_entered, 1)
                                if getattr(self, "_power_stage", "") == "sleep" else 0.0)}

    def _power_arm(self, ms=None):
        t = getattr(self, "_power_t", None)
        if t is None:
            return
        try:
            if ms is None:
                if getattr(self, "_power_stage", "awake") == "sleep":
                    ms = self.HEARTBEAT_MS
                else:
                    left = self._power_last + self.IDLE_SLEEP_SEC - time.time()
                    ms = max(1000, int(left * 1000) + 200)
            t.start(max(200, int(ms)))
        except Exception:
            _ = None

    # ---- 活动 / 唤醒
    def power_touch(self, reason=""):
        """任何“有人在用”的信号都走这里：延后休眠，睡着就立刻醒。"""
        self._power_last = time.time()
        if getattr(self, "_power_stage", "awake") != "awake":
            self.wake_from_deep_sleep(reason or "互动")
            return
        t = getattr(self, "_power_t", None)
        if t is not None and t.isActive():
            left = self._power_last + self.IDLE_SLEEP_SEC - time.time()
            if left > 1.0:
                self._power_arm(int(left * 1000) + 200)
                return
        self._power_arm()

    def power_can_sleep(self):
        """真正进 0 帧之前把“不能睡”的情况全排掉。"""
        try:
            if not CFG.get("power_save", True):
                return False
            if self._power_video():
                return False        # 在看片子/全屏玩，别冻住
            if not self.isVisible():
                return False
            if self.dragging or self.busy_move or self.trans_from is not None:
                return False
            if getattr(self, "domain_on", False) or getattr(self, "edge_mode", None):
                return False
            if getattr(self, "_life_scene", None) is not None:
                return False
            if getattr(self, "_music_on", False) or getattr(self, "_typing_hot", False):
                return False
            if getattr(self, "focus_on", False):
                return False
            if getattr(self, "voice_on", False) or getattr(self, "wake_on", False):
                return False
            if getattr(self, "_peeking", False) or getattr(self, "_secret_mode", False):
                return False
            if getattr(self, "_delegate_busy", False):
                return False
            live = getattr(self, "_live_viewers", None)
            if callable(live) and live() > 0:
                return False        # 有人在看直播就别冻住
            bubble = getattr(self, "bubble", None)
            if bubble is not None and bubble.isVisible():
                return False
            return True
        except Exception:
            return False

    # ---- 看视频/全屏：不睡
    def video_now(self):
        """前台是不是在全屏看片、或者铺开一个视频站/播放器。

        判据（任意一条成立就算“在忙”）：
        1. 前台铺满整块显示器且没有标题栏（全屏视频、全屏游戏、全屏幻灯片）；
        2. 前台标题像视频网站或播放器，且窗口占了屏幕 62% 以上
           （浏览器缩成小窗挂着 B 站不算）；
        3. 前台进程是自己人（vlc / potplayer / mpv / wmplayer）且窗口够大。
        不读任何窗口内容，只看几何、样式和标题。
        """
        shot = window_shot()
        if not shot:
            return False
        try:
            own = int(self.winId())
        except Exception:
            own = 0
        if own and shot["hwnd"] == own:
            return False            # 前台是自己，不算看片
        if shot["fullscreen"]:
            return True
        big = shot["area"] >= self.VIDEO_BIG_AREA
        if not big:
            return False
        title = (shot["title"] or "").lower()
        if any(h in title for h in self.VIDEO_TITLE_HINTS):
            return True
        if any(h in title for h in self.NOW_PLAYING_TITLE_HINTS):
            return True
        try:
            import music_controller
            name = (music_controller.proc_name(shot["pid"]) or "").lower()
        except Exception:
            name = ""
        if name and any(k in name for k in ("vlc", "potplayer", "mpv", "wmplayer",
                                            "mpc-hc", "kmp", "qqplayer")):
            return True
        return False

    def _power_video(self):
        """带 5 秒缓存：power_step 每次到点都会问，窗口几何变化没这么频繁。"""
        now = time.time()
        ts = float(getattr(self, "_power_video_ts", 0.0))
        if now - ts < self.VIDEO_CHECK_MS / 1000.0:
            return bool(getattr(self, "_power_video_val", False))
        val = False
        try:
            val = bool(self.video_now())
        except Exception:
            val = False
        self._power_video_ts = now
        self._power_video_val = val
        return val

    def _power_sleep(self):
        self._power_stage = "sleep"
        self._power_entered = time.time()
        for name in ("t_anim", "_blink_timer", "t_pose"):
            timer = getattr(self, name, None)
            try:
                if timer is not None:
                    timer.stop()
            except Exception:
                _ = None
        # 直播出帧定时器是 50ms 一次的，睡着时没人看，也一起停掉
        live_t = getattr(self, "_live_t", None)
        try:
            if live_t is not None and live_t.isActive():
                live_t.stop()
                self._power_live_was = True
        except Exception:
            _ = None
        self._power_set_interval("t_music", self.SLEEP_MUSIC_MS)
        self._power_set_interval("t_idle", self.SLEEP_IDLE_MS)
        self._power_set_interval("t_life", self.SLEEP_LIFE_MS)
        self._power_set_interval("_domain_idle_timer", self.SLEEP_DOMAIN_MS)
        _act("省电", "进入 0 帧", "空闲 %.0f 秒 · 停止动画与眨眼，只留 60 秒心跳"
             % (time.time() - self._power_last))
        self._power_arm()

    def wake_from_deep_sleep(self, reason=""):
        was = getattr(self, "_power_stage", "awake")
        self._power_stage = "awake"
        self._power_last = time.time()
        if was == "sleep":
            self._power_wakes = int(getattr(self, "_power_wakes", 0)) + 1
            _act("省电", "叫醒 · 恢复出帧",
                 "原因=%s · 睡了 %.0f 秒" % (reason or "互动",
                                            time.time() - float(getattr(self, "_power_entered", 0.0))))
        self._power_set_interval("t_music", 3000)
        self._power_set_interval("t_idle", 15000)
        self._power_set_interval("t_life", 20000)
        self._power_set_interval("_domain_idle_timer", 5000)
        if getattr(self, "_power_live_was", False):
            live_t = getattr(self, "_live_t", None)
            try:
                if live_t is not None and not live_t.isActive():
                    live_t.start()
            except Exception:
                _ = None
            self._power_live_was = False
        for name in ("t_anim", "t_pose"):
            timer = getattr(self, name, None)
            try:
                if timer is not None and not timer.isActive() and self.isVisible():
                    timer.start()
            except Exception:
                _ = None
        try:
            if self.isVisible() and not self._blink_timer.isActive():
                self.schedule_blink()
        except Exception:
            _ = None
        # 醒来立刻补一帧，否则鼠标停在身上时画面还是睡前的样子
        try:
            self.update()
        except Exception:
            _ = None
        self._power_arm()

    def _power_set_interval(self, name, ms):
        timer = getattr(self, name, None)
        if timer is None:
            return
        try:
            if timer.interval() != ms:
                timer.setInterval(ms)
        except Exception:
            _ = None

    # ---- 节拍
    def power_step(self):
        try:
            self._power_step()
        except Exception as e:
            pet_logging_core.log_exception("main.power_step", e, gap=120)
            self._power_arm(self.HEARTBEAT_MS)

    def toggle_power_save(self):
        on = not bool(CFG.get("power_save", True))
        CFG["power_save"] = on
        try:
            save_cfg(CFG)
        except Exception:
            _ = None
        if on:
            self.power_touch("手动开启省电")
            self.bubble.show_text("省电开了：我 10 分钟没被搭理、也没在看片子，"
                                  "就停下不画，你一碰我就回来。", self.tail_point(), 4200, speak=False)
        else:
            self.wake_from_deep_sleep("手动关闭省电")
            self.bubble.show_text("省电关了：我保持常亮。", self.tail_point(), 2600, speak=False)
        try:
            self.build_menu()
        except Exception:
            _ = None

    def _power_step(self):
        if getattr(self, "_quitting", False):
            return
        stage = getattr(self, "_power_stage", "awake")
        if stage == "sleep":
            self._power_heartbeat()
            return
        idle = time.time() - float(getattr(self, "_power_last", time.time()))
        if idle >= self.IDLE_SLEEP_SEC:
            if self.power_can_sleep():
                self._power_sleep()
            else:
                self._power_arm(self.BUSY_RETRY_MS)   # 这会儿不能睡，半分钟后再看
            return
        self._power_arm()

    def _power_heartbeat(self):
        """睡着时的唯一一次系统询问：有人动键鼠了吗？"""
        age = last_input_age()
        if age is not None and age <= 8.0:
            self.wake_from_deep_sleep("键鼠活动")
            return
        # 睡着期间有人把 OBS 页面打开了：得醒过来出帧，不然直播是黑的
        try:
            live = getattr(self, "_live_viewers", None)
            if callable(live) and live() > 0:
                self.wake_from_deep_sleep("直播有人看")
                return
        except Exception:
            _ = None
        # 睡着期间音乐可能响起来、提醒可能到点，这两条也算“有事”
        try:
            if self.music_controller is not None:
                self.music_controller.tick()
                if getattr(self, "_music_on", False):
                    self.wake_from_deep_sleep("音乐")
                    return
        except Exception:
            _ = None
        # 提醒到点了：t_minute 还在跑，这里只补一次判断，防止心跳和分钟巡检错位
        try:
            due = self._reminder_due_now()
            if due:
                self.wake_from_deep_sleep("提醒到点")
                return
        except Exception:
            _ = None
        self._power_arm(self.HEARTBEAT_MS)

    def _reminder_due_now(self):
        try:
            rem = getattr(self, "reminders", None)
            if rem is None:
                return False
            nxt = getattr(rem, "next_due", None)
            if callable(nxt):
                val = nxt()
                return bool(val) and float(val) <= time.time()
            items = CFG.get("reminders") or []
            now = time.time()
            return any(isinstance(x, dict) and float(x.get("due") or 0) <= now for x in items)
        except Exception:
            return False


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetPowerMixin