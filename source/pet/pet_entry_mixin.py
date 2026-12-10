# -*- coding: utf-8 -*-
"""PetWindow 的剩余窗口入口方法组（mixin）。

从 main.py 拆出；设置、提示词、睡觉与提醒重置依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetEntryMixin:
    def open_chat(self):
        if self.domain_on:
            self.chat.popup_left()
        else:
            self.chat.popup_near(self.head_center())
        self.sleeping = False
        if self.face == "sleep":
            self.cur = "idle"
            self.set_face("idle", 0.3)


    def open_settings(self):
        # 每次打开都新建：改完保存、或在别处改了配置后，重新打开看到的一定是当前值，
        # 不会因为复用旧窗口而显示成"保存后变回关闭"
        old = getattr(self, "settings_win", None)
        self.settings_win = None
        if old is not None:
            try:
                old.close()
                old.deleteLater()
            except Exception as exc:
                _ = exc       # 旧窗口可能已经被 Qt 销毁，不能让它挡住新窗口
        try:
            self.settings_win = SettingsDialog(self)
            self.settings_win.show()
            self.settings_win.raise_()
            self.settings_win.activateWindow()
        except Exception as exc:
            # 设置页构造失败（配置被改坏/缺字体）时不要把异常抛进 Qt 事件循环，
            # 否则窗口半死不活，用户连改回配置的入口都没有。
            self.settings_win = None
            try:
                softlog.log_exception("main.open_settings", exc)
            except Exception as log_exc:
                _ = log_exc
            try:
                self.bubble.show_text("设置窗口没打开成功，配置可能被改坏了，看一下 crash.log 好吗？",
                                      self.tail_point(), 3200)
            except Exception as tip_exc:
                _ = tip_exc


    def open_prompts(self):
        if getattr(self, "prompt_win", None) is None:
            self.prompt_win = PromptDialog(self)
        self.prompt_win.show()
        self.prompt_win.raise_()
        self.prompt_win.activateWindow()

    def toggle_sleep(self):
        self._night_auto = False
        self.sleeping = not self.sleeping
        if self.sleeping:
            self.deep_sleep = True
            self.sleep_since = time.time()
        else:
            self._night_hold_until = time.time() + 600
            self.deep_sleep = False
            self.sleep_since = 0.0
        self.cur = "sleep" if self.sleeping else "idle"
        self.set_face(self.cur, fade=0.4)
        if self.sleeping:
            self.bubble.show_text(prompt_one("sleep"), self.tail_point(), 2600)
        else:
            self.bubble.show_text(prompt_one("wake"), self.tail_point(), 2000)

    # ---- 提醒
    def _reminder_minutes(self, key, default):
        """提醒间隔来自配置，可能是 null/“45分钟”；坏值回落到默认，别让启动崩。"""
        try:
            value = _num(CFG.get(key, default), default)
        except Exception:
            value = default
        return max(1, value)

    def reset_reminders(self):
        now = time.time()
        self.next_water = now + self._reminder_minutes("rem_water_min", 45) * 60
        self.next_sit = now + self._reminder_minutes("rem_sit_min", 60) * 60
        self.next_eye = now + self._reminder_minutes("rem_eye_min", 20) * 60


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetEntryMixin
