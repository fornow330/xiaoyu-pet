# -*- coding: utf-8 -*-
"""PetWindow 的感知、音乐律动与关心提醒方法组（mixin）。

从 main.py 拆出；键鼠、托盘、话术依赖由 build(globals()) 注入。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetCareMixin:

    def on_sense_tick(self):
        """只看“按下过几个键”，不看键值；用来让呼吸和摆动跟着敲键盘的节奏。"""
        if not CFG.get("input_aware", True):
            self._key_prev = frozenset()
            self._typing_hot = False
            return
        now = time.time()
        keys = _keyboard_down_keys()
        new_keys = keys - self._key_prev
        self._key_prev = keys
        if new_keys:
            if not self._work_since or now - self._last_key_ts > 600:
                self._work_since = now
            for _ in new_keys:
                self._key_times.append(now)
            self._last_key_ts = now
            self._pause_cared = False
        recent = sum(1 for t in self._key_times if now - t < 4.0)
        self._typing_hot = recent >= 7

    def on_music_tick(self):
        """音乐软件出声时轻轻摇；不把视频、系统提示音算进来。"""
        if not self.isVisible():
            return
        self.music_controller.tick()
        # 有音乐时 800ms 一跟；平时 3 秒；深睡时降到 15 秒（一次探测不到 2ms）
        if self._music_on:
            want = 800
        elif getattr(self, "_power_stage", "awake") == "sleep":
            want = 15000
        else:
            want = 3000
        if self.t_music.interval() != want:
            self.t_music.setInterval(want)
        if self._music_on:
            # 放歌就是“有人在用”，别让桌宠冻在那儿不动
            try:
                self.power_touch("音乐")
            except Exception:
                _ = None

    def _care_say(self, text, key, gap=1800):
        now = time.time()
        if now - self._care_last.get(key, 0) < gap:
            return
        self._care_last[key] = now
        if isinstance(text, (list, tuple)):
            text = pick_unsaid(text) or random.choice(text)
        self.bubble.show_text(text, self.tail_point(), 5200)

    def _check_battery_alert(self):
        """笔记本低电量：20% 以下提醒，10% 以下更急；台式机没电池就静默跳过。"""
        if not CFG.get("battery_alert", True) or getattr(self, "sleeping", False):
            return
        now = time.time()
        # 低电量阈值变化很慢，30 秒查一次是浪费；5 分钟足够，也减少 psutil 调用。
        if now - getattr(self, "_battery_check_at", 0.0) < 300:
            return
        self._battery_check_at = now
        try:
            import psutil
            b = psutil.sensors_battery()
            if b is None or b.power_plugged:
                return
            pct = int(b.percent)
            if pct > 20:
                return
            gap = 600 if pct <= 10 else 1800
            if now - getattr(self, "_battery_alert_last", 0.0) < gap:
                return
            self._battery_alert_last = now
            text = ("电量只剩 %d%% 了，先插上电源吧，别让它突然关机。" % pct
                    if pct <= 10 else
                    "电量到 %d%% 了，方便的话插上电源。" % pct)
            self.bubble.show_text(text, self.tail_point(), 6500, speak=False)
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Warning, 5000)
            if CFG.get("tts_enabled"):
                self.speaker.say(text, interrupt=True)
        except Exception:
            softlog.log_exception('main.PetWindow._check_battery_alert@8248', gap=60)
            pass

    def on_care_tick(self):
        self._check_battery_alert()
        if (not CFG.get("care_on", True) or self.domain_on or self.focus_on
                or getattr(self, "_dnd_reason", "")
                or self.sleeping or not self.isVisible()):
            return
        if self.bubble.isVisible():
            return
        now = time.time()
        hour = time.localtime().tm_hour
        # 深夜（23:00–03:00）是睡觉时间：一句话不说、不提醒、不粘人。
        # 只在上面保留了电量告警这类"设备本身"的提示，陪伴类关心一律静默。
        if hour >= 23 or hour < 3:
            return
        # 连续敲键盘 55 分钟，提醒站起来一下
        if (self._work_since and self._last_key_ts
                and now - self._work_since > 55 * 60
                and now - self._last_key_ts < 180):
            self._care_say(["忙了快一小时了，站起来伸个懒腰吧",
                            "坐得太久了，去窗边站两分钟",
                            "先停一下，活动活动肩膀",
                            "这一轮忙完就起来走走"], "work", 45 * 60)
            return
        # 刚刚还在敲，停手两分钟：轻声问一句
        if (self._last_key_ts and 120 < now - self._last_key_ts < 150
                and not getattr(self, "_pause_cared", False)):
            self._pause_cared = True
            self._care_say(["手停了两分钟，要不要喝口水？",
                            "刚停下来，喝口水再继续吧",
                            "手歇了，杯子也该续上了",
                            "趁现在喝两口，别等渴了"], "pause", 20 * 60)
            return
        # 白天很久没互动
        if 9 <= hour <= 21 and now - self.idle_since > 3 * 3600:
            self._care_say(["我在这儿呢，忙完叫我。",
                            "好久没听见你说话了，我还在。",
                            "你忙你的，我安静陪着。",
                            "需要歇一会儿就叫我。"], "lonely", 2 * 3600)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetCareMixin
