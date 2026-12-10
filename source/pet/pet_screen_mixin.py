# -*- coding: utf-8 -*-
"""PetWindow 的屏幕适配与重排方法组（mixin）。

从 main.py 拆出；屏幕信号、位置与缩放依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetScreenMixin:
    def _screen_signature(self):
        """所有屏幕的几何指纹；只有真的变了才重排，避免启动时的空信号打断当前动作。

        除了分辨率/可用区域，还把可用区原点和 DPR 算进来：换了一台同分辨率的显示器、
        或系统缩放从 100% 调到 125%，几何可能一样但逻辑坐标体系已经变了。
        """
        return tuple(sorted(
            (scr.geometry().x(), scr.geometry().y(),
             scr.geometry().width(), scr.geometry().height(),
             scr.availableGeometry().x(), scr.availableGeometry().y(),
             scr.availableGeometry().width(), scr.availableGeometry().height(),
             round(float(scr.devicePixelRatio()), 3))
            for scr in QApplication.screens()))

    def _schedule_reflow(self, delay=350):
        """屏幕信号防抖：等系统把几何定下来再重排。"""
        try:
            self._reflow_timer.start(int(delay))
        except Exception:
            QTimer.singleShot(int(delay), self._reflow_for_screen)

    def _on_minute_tick(self):
        """合并后的分钟巡检：单项失败只记日志，不拖累其余三项。"""
        for where, fn in (
            ("屏幕巡检", self._check_screen_guard),
            ("喝水久坐", self.on_reminder),
            ("私教提醒", self.tutor_remind),
            ("本地模型", self.on_local_tick),
            ("内存采样", self._perf_note),
            ("空闲整理", self._trim_idle_caches),
        ):
            try:
                fn()
            except Exception as e:
                self._log_soft_error(where, e)

    def _perf_note(self):
        """每分钟记一条内存/句柄，滚动写 memory.log；诊断面板读它看趋势。"""
        sampler = getattr(self, "_perf", None)
        if sampler is None:
            return
        sampler.note({"stage": getattr(self, "_power_stage", "awake"),
                      "face": str(getattr(self, "face", ""))})

    def _check_screen_guard(self):
        """兜底：信号没来但屏幕指纹已经变了（驱动/远程桌面常见）。"""
        if self._screen_signature() != getattr(self, "_screen_sig", None):
            self._schedule_reflow()

    def _bind_screen_signals(self):
        """监听屏幕增加/移除/分辨率/缩放变化，运行中换设备也能立刻重新折算。"""
        app = QApplication.instance()
        if app is None:
            return
        if not self._screen_signals:
            app.screenAdded.connect(self._on_screens_changed)
            app.screenRemoved.connect(self._on_screens_changed)
            self._screen_signals = True
        for scr in app.screens():
            if id(scr) in self._bound_screen_ids:
                continue
            try:
                # 只跟分辨率/屏幕几何；任务栏自动隐藏导致的可用区域抖动不重排
                scr.geometryChanged.connect(self._on_screen_changed)
            except Exception:
                softlog.log_exception('main.PetWindow._bind_screen_signals@9589', gap=60)
                pass
            for name in ("logicalDotsPerInchChanged", "physicalDotsPerInchChanged"):
                sig = getattr(scr, name, None)
                if sig is not None:
                    try:
                        sig.connect(self._on_screen_changed)
                    except Exception:
                        softlog.log_exception('main.PetWindow._bind_screen_signals@9596', gap=60)
                        pass
            self._bound_screen_ids.add(id(scr))

    def _on_screens_changed(self, *_args):
        self._bind_screen_signals()
        self._schedule_reflow()

    def _on_screen_changed(self, *_args):
        self._schedule_reflow()

    def _reflow_for_screen(self):
        """分辨率/可用区域/换屏后：退出羽毛、重算高度、夹回屏幕、重新贴边。"""
        # 拖拽/移动动画中途不做，记下待办，等松手或动作结束再补一次。
        if self.dragging or self.busy_move:
            self._reflow_pending = True
            return
        self._reflow_pending = False
        sig = self._screen_signature()
        if sig == getattr(self, "_screen_sig", None):
            return
        prev_sig = getattr(self, "_screen_sig", None)
        self._screen_sig = sig
        # 目标屏有档案就精确还原（同一块屏换分辨率/缩放不是同一个 key，走相对比例）。
        # 这里只用 availableGeometry，自动避开任务栏和侧边 Dock。
        exact_xy = None
        exact_h = None
        try:
            target_scr = screen_at(self.frameGeometry().center())
            tg = target_scr.availableGeometry()
            prof = pos_profile(target_scr)
            if (prof and int(prof.get("screen_w", 0)) == tg.width()
                    and int(prof.get("screen_h", 0)) == tg.height()):
                exact_xy = (tg.left() + int(prof.get("rx", 0)),
                            tg.top() + int(prof.get("ry", 0)))
                exact_h = int(prof.get("height", 0) or 0)
        except Exception:
            exact_xy = None
        # 换设备/改分辨率时，按“占旧屏幕的比例”落到新屏幕的同一相对位置。
        # 旧屏几何只能从变更前的指纹里取：这时窗口还没移动，但 screenAt 已经可能
        # 指向新分辨率下的屏幕，再用它当“旧屏”会让比例恒等于自己，位置被夹到左上。
        old_geo = _screen_geometry_from_signature(prev_sig, self.frameGeometry().center())
        # 分辨率变化先把羽毛/探身恢复成整身：避免还按旧的“屏幕最低端”继续飘，
        # 也避免换屏后只留一小片羽毛在角落找不到。恢复后 check_edge 会按新边界重贴。
        if getattr(self, "edge_mode", None) is not None:
            try:
                self._detach_edge()
            except Exception:
                softlog.log_exception('main.PetWindow._reflow_for_screen@9650', gap=60)
                pass
        if ensure_display_fit():
            save_cfg(CFG)
        target = max(_num(CFG.get("scale_min"), 80, lo=10, hi=900),
                     min(int(self.sprites.char_h),
                         int(exact_h or CFG["height"])))
        if target != self.scale_h:
            self.apply_scale(target, remember=False)
        new_x, new_y = (exact_xy if exact_xy is not None else (self.x(), self.y()))
        try:
            new_scr = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
            new_geo = new_scr.geometry()
            if exact_xy is None and old_geo is not None:
                new_x, new_y = map_relative_pos(
                    self.x(), self.y(), self.width(), self.height(), old_geo, new_geo)
        except Exception:
            softlog.log_exception('main.PetWindow._reflow_for_screen@9668', gap=60)
            pass
        self.move(*self._clamp_pos(new_x, new_y, tight=True))
        self._apply_mask()
        self.save_pos()
        # 换分辨率只把她挪回屏内，不要再冒一句"拉我一把"盖掉正在说的话
        self.check_edge(force=True, quiet=True)
        # 气泡跟着新位置重算，别留在旧屏幕坐标上
        try:
            if self.bubble.isVisible():
                self.bubble.follow(self.tail_point())
        except Exception:
            softlog.log_exception('main.PetWindow._reflow_for_screen@9679', gap=60)
            pass
        if getattr(self, "domain_ctrl", None) is not None and self.domain_ctrl.active:
            self.domain_ctrl.refresh_geometry()

    def _flush_reflow(self):
        """拖拽/移动结束后补跑被跳过的屏幕重排。"""
        if getattr(self, "_reflow_pending", False):
            QTimer.singleShot(0, self._reflow_for_screen)

    def _startup_place(self):
        """启动时如果存档位置本来就贴在屏幕边，直接进入扒边形态，不用等拖一下。"""
        if self.edge_mode is not None or self.dragging or self.busy_move:
            return
        # 启动 220ms 内用户已经在喂她/聊天，就别再抢镜头改姿态、盖掉当前气泡
        if self.bubble.isVisible() or time.time() < getattr(self, "pose_until", 0.0):
            return
        self.move(*self._clamp_pos(self.x(), self.y()))
        self._apply_mask()
        self.check_edge(force=True)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetScreenMixin
