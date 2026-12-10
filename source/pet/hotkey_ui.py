# -*- coding: utf-8 -*-
"""热键检查、自动/手动换键和常驻线程启停。"""

from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)

    def _log_hotkey_state(self, bad):
        """记录本次热键检查结果；可用的键会交给常驻线程注册。"""
        try:
            now = [a for a, ok in (self.hotkey_ok or {}).items() if not ok]
        except Exception:
            now = list(bad or [])
        if now:
            names = {a: n for a, n, _d in HOTKEY_ACTIONS}
            log_action("快捷键", "失败 · 热键检查",
                       "被占用或不可用：%s（可用项照常监听，右键托盘可一键换键）"
                       % "、".join(names.get(a, a) for a in now), "failed")
        elif bad:
            log_action("快捷键", "恢复 · 热键检查", "重新检查已可用", "ok")

    def hotkey_map(self):
        """配置里的热键表（缺失项补默认），只返回当前保留的动作。"""
        base = dict(DEFAULT_CFG["hotkeys"])
        val = CFG.get("hotkeys")
        if isinstance(val, dict):
            base.update({k: str(v or "") for k, v in val.items()})
        return {a: str(base.get(a, "") or "") for a, _n, _d in HOTKEY_ACTIONS}

    def fix_hotkey_conflicts(self):
        """一键换键：只动被占用的项，自动找一个本机可用的组合。"""
        hk = self.hotkey_map()
        bad = [a for a, ok in (getattr(self, "hotkey_ok", {}) or {}).items() if not ok]
        if not bad:
            self.bubble.show_text("热键都能用，没有冲突。", self.tail_point(), 2000)
            return
        used = {str(v).upper() for v in hk.values() if v}
        fixed = []
        for action in bad:
            cand = suggest_hotkey(action, used)
            if cand:
                hk[action] = cand
                used.add(cand.upper())
                fixed.append((action, cand))
        if fixed:
            CFG["hotkeys"] = hk
            save_cfg(CFG)
            self.start_hotkey()
            names = {k: n for k, n, _d in HOTKEY_ACTIONS}
            text = "热键冲突处理好了：" + "；".join(
                "%s → %s" % (names.get(a, a), c) for a, c in fixed)
            self.bubble.show_text(text, self.tail_point(), 4200)
            log_action("热键", "操作 · 一键修复冲突", text, "ok")
        else:
            self.bubble.show_text("没找到空闲组合，请到热键设置里手动换一个。",
                                  self.tail_point(), 3000)

    def notify_hotkey_conflicts(self):
        bad = [a for a, ok in (getattr(self, "hotkey_ok", {}) or {}).items() if not ok]
        if not bad:
            return
        names = {k: n for k, n, _d in HOTKEY_ACTIONS}
        text = "「%s」被别的程序占用了；右键托盘点「一键修复热键」，我自动换一个。" % "、".join(
            names.get(a, a) for a in bad)
        try:
            self.bubble.show_text(text, self.tail_point(), 5200, speak=False)
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Warning, 4000)
        except Exception:
            softlog.log_exception('hotkey_ui.notify_hotkey_conflicts', gap=60)
        log_action("热键", "检测 · 冲突提醒", text, "quiet")

    def notify_hotkey_autofixed(self):
        fixed = list(getattr(self, "_auto_fixed_hotkeys", []) or [])
        if not fixed:
            return
        self._auto_fixed_hotkeys = []
        names = {k: n for k, n, _d in HOTKEY_ACTIONS}
        text = "热键被占用，已自动换键：" + "；".join(
            "%s → %s" % (names.get(a, a), c) for a, c in fixed)
        try:
            self.bubble.show_text(text, self.tail_point(), 4600, speak=False)
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Information, 3600)
        except Exception:
            softlog.log_exception('hotkey_ui.notify_hotkey_autofixed', gap=60)
        log_action("热键", "操作 · 自动换键", text, "ok")

    def start_hotkey(self, auto=True):
        """检查可用性，然后把能用的热键交给常驻线程真正注册。"""
        self.suspend_hotkey()
        hk = self.hotkey_map()
        bindings = [(a, hk.get(a, "")) for a, _n, _d in HOTKEY_ACTIONS if hk.get(a)]
        bad_before = [a for a, ok in (self.hotkey_ok or {}).items() if not ok]
        self.hotkey_ok = check_hotkeys(bindings)
        custom = CFG.get("hotkeys") if isinstance(CFG.get("hotkeys"), dict) else {}
        auto_fixed = []
        if auto:
            used = {str(v).upper() for v in hk.values() if v}
            for action in [a for a, ok in self.hotkey_ok.items() if not ok]:
                if action in custom:
                    continue
                cand = suggest_hotkey(action, used)
                if not cand:
                    continue
                hk[action] = cand
                used.add(cand.upper())
                auto_fixed.append((action, cand))
            if auto_fixed:
                CFG["hotkeys"] = hk
                save_cfg(CFG)
                bindings = [(a, hk.get(a, "")) for a, _n, _d in HOTKEY_ACTIONS
                            if hk.get(a)]
                self.hotkey_ok = check_hotkeys(bindings)
                self._auto_fixed_hotkeys = auto_fixed
        self.hotkey_checked_at = time.time()
        good = [(a, hk.get(a, "")) for a, _n, _d in HOTKEY_ACTIONS
                if hk.get(a) and self.hotkey_ok.get(a)]
        self.hotkey = None
        if good:
            try:
                self.hotkey = HotKeyThread(good)
                self.hotkey.triggered.connect(self._hotkey_fire)
                self.hotkey.start()
            except Exception:
                self.hotkey = None
        self._log_hotkey_state(bad_before)
        if auto_fixed:
            QTimer.singleShot(1500, self.notify_hotkey_autofixed)
        bad_now = tuple(a for a, ok in (self.hotkey_ok or {}).items() if not ok)
        if bad_now and bad_now != getattr(self, "_hotkey_conflict_sig", None):
            self._hotkey_conflict_sig = bad_now
            QTimer.singleShot(1400, self.notify_hotkey_conflicts)

    def suspend_hotkey(self):
        """停掉正在监听的热键线程，换键 / 退出前先释放组合键。"""
        if getattr(self, "hotkey", None) is not None:
            try:
                self.hotkey.stop()
                self.hotkey.wait(900)
                if self.hotkey.isRunning():
                    self.hotkey.terminate()
                    self.hotkey.wait(300)
            except Exception:
                softlog.log_exception('hotkey_ui.suspend_hotkey', gap=60)
            self.hotkey = None

    def _hotkey_fire(self, action="annot"):
        """热键线程发来信号：回主线程执行；只在操作日志留一行。"""
        begin_flow("hotkey", 15)
        try:
            self.power_touch("热键")
        except Exception:
            _ = None
        log_action("快捷键", "触发", str(action), "ok")
        if action == "domain":
            QTimer.singleShot(0, self.hotkey_domain)
        else:
            QTimer.singleShot(0, self.open_annotator)

    return (_log_hotkey_state, hotkey_map, fix_hotkey_conflicts,
            notify_hotkey_conflicts, notify_hotkey_autofixed, start_hotkey,
            suspend_hotkey, _hotkey_fire)
