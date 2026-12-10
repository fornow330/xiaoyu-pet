# -*- coding: utf-8 -*-
"""PetWindow 的托盘、显隐与窗口位置方法组（mixin）。

从 main.py 拆出；托盘、屏幕守卫与窗口几何依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetShellMixin:
    def on_tray_activated(self, reason):
        try:
            self.power_touch("托盘")
        except Exception:
            _ = None
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            # 左键是“叫她出来”，不是开关：窗口只是被别的窗口挡住时也要能置前。
            # 点托盘一律回到默认右下角，并先退出羽毛/贴边形态，免得只剩一片羽毛找不到。
            begin_flow("tray", 15)
            log_action("托盘", "左键召出桌宠", "原因=%s 回到默认位" % reason, "ok")
            self.reset_position()
            self.summon_pet()

    def ensure_on_screen(self):
        """把窗口拉回所在的屏幕：换分辨率、换显示器后不会留在屏幕外。

        关键：Qt 的 QWidget.x()/move() 和 QScreen.availableGeometry() 用的是同一套
        逻辑坐标（本机 125% 缩放时是 1920x1140 的虚拟桌面）。这里必须全程用逻辑
        坐标夹取，不能再换算成 1536x960 的物理像素——否则启动时会从右下角被
        拽到屏幕中间偏左上。
        """
        changed = False
        try:
            pt = self.frameGeometry().center()
            g = geo_at(pt)
            w, h = self.width(), self.height()
            max_x = max(g.left(), g.right() - w + 1)
            max_y = max(g.top(), g.bottom() - h + 1)
            x = max(g.left(), min(self.x(), max_x))
            y = max(g.top(), min(self.y(), max_y))
            if (x, y) != (self.x(), self.y()):
                self.move(x, y)
                changed = True
        except Exception:
            softlog.log_exception('main.PetWindow.ensure_on_screen@9388', gap=60)
            pass
        if changed:
            try:
                self.save_pos()
            except Exception:
                softlog.log_exception('main.PetWindow.ensure_on_screen@9393', gap=60)
                pass

    def bring_to_front(self):
        """把窗口真正抬到最前；Qt 的 raise_() 在别的置顶窗口前不一定够用。"""
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(int(self.winId()))
            top = wintypes.HWND(-1) if CFG.get("stay_on_top", True) else wintypes.HWND(0)
            flags = 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
            user32.SetWindowPos(hwnd, top, 0, 0, 0, 0, flags)
            user32.SetWindowPos(hwnd, wintypes.HWND(0), 0, 0, 0, 0, flags)
        except Exception:
            softlog.log_exception('main.PetWindow.bring_to_front@9407', gap=60)
            pass
        try:
            self.update()
            self.repaint()
        except Exception:
            softlog.log_exception('main.PetWindow.bring_to_front@9412', gap=60)
            pass

    def summon_pet(self):
        self.ensure_on_screen()
        try:
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        except Exception:
            softlog.log_exception('main.PetWindow.summon_pet@9419', gap=60)
            pass
        self.show()
        self.raise_()
        self.activateWindow()
        self.bring_to_front()

    def showEvent(self, ev):
        # 从托盘/领域收起后重新显示：恢复主循环，避免隐藏期间空转
        self._hidden_since = 0.0
        try:
            if getattr(self, "_power_stage", "awake") == "sleep":
                self.wake_from_deep_sleep("重新露面")
            else:
                self.power_touch("重新露面")
        except Exception:
            _ = None
        try:
            if not self.t_anim.isActive():
                self.t_anim.start()
            if not self._blink_timer.isActive():
                self.schedule_blink()
        except Exception:
            softlog.log_exception('main.PetWindow.showEvent@9431', gap=60)
            pass
        # 隐藏期间暂停的视觉类低频任务，回来后再接着跑
        for name in ("t_pose", "t_music", "t_life"):
            try:
                timer = getattr(self, name, None)
                if timer is not None and not timer.isActive():
                    timer.start()
            except Exception:
                softlog.log_exception('main.PetWindow.showEvent@9439', gap=60)
                pass
        if not getattr(self, "_quitting", False):
            QTimer.singleShot(3000, self._sync_presence)
        super().showEvent(ev)

    def hideEvent(self, ev):
        self._hidden_since = time.time()
        try:
            bubble = getattr(self, "bubble", None)
            if bubble is not None:
                bubble.hide()
        except Exception:
            softlog.log_exception('main.PetWindow.hideEvent@9450', gap=60)
            pass
        try:
            self.t_anim.stop()
            self._blink_timer.stop()
        except Exception:
            softlog.log_exception('main.PetWindow.hideEvent@9454', gap=60)
            pass
        # 看不见时不需要换姿势、扫音乐、演生活片段；停掉定时器比让它们空跑更省唤醒
        for name in ("t_pose", "t_music", "t_life"):
            try:
                timer = getattr(self, name, None)
                if timer is not None:
                    timer.stop()
            except Exception:
                softlog.log_exception('main.PetWindow.hideEvent@9462', gap=60)
                pass
        self._stop_presence()
        super().hideEvent(ev)

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.summon_pet()

    # ---- 配置应用


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetShellMixin
