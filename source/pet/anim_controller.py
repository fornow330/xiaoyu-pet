# -*- coding: utf-8 -*-
"""桌宠主窗口的动画刷新与眨眼节拍。

只依赖传入的 PetWindow 实例，不导入 main，避免循环依赖。
"""
import math
import random
import time

from PyQt5.QtCore import QRect, QTimer


class AnimController:
    """把 on_tick 里的呼吸、摆动、过渡与局部重绘收在一起。"""

    ACTIVE_MS = 33
    IDLE_MS = 180

    def __init__(self, pet):
        self.pet = pet
        self._last_static_sig = None
        self._last_paint_rect = QRect()
        self._phase_at = None

    def tick(self):
        p = self.pet
        # 窗口被托盘收起或最小化时不再做相位计算和无意义重绘
        if not p.isVisible():
            self._phase_at = time.monotonic()
            return
        try:
            self._tick()
        except Exception as e:
            p._log_soft_error("动画刷新", e)

    def _tick(self):
        p = self.pet
        now = time.time()
        p._aux_tick(now)
        if p._life_scene is not None and now >= p._life_until:
            old = p._life_face
            p._life_scene = None
            p._life_face = None
            if old and p.face == old and not p.sleeping:
                p.set_face("idle", fade=0.18)

        active = bool(p.trans_from is not None or p.busy_move or p.dragging
                      or p.edge_mode or p._music_on or p._life_scene is not None
                      or p.domain_on)
        want = self.ACTIVE_MS if active else self.IDLE_MS
        if p.t_anim.interval() != want:
            p.t_anim.setInterval(want)

        # 呼吸/摆动按真实时间推进：动画定时器会在 33ms 和 180ms 之间切换，
        # 如果按帧数加相位，静止时呼吸会比活跃时慢 5 倍多，看起来像换了个角色。
        mono = time.monotonic()
        if self._phase_at is None:
            dt = 0.033
        else:
            dt = min(0.25, max(0.0, mono - self._phase_at))
        self._phase_at = mono
        amp = 2.2 if (p.sleeping or p.face == "sleep") else 3.4
        if p._music_on and not p.sleeping:
            amp += 1.2
        p.phase += (1.45 + (0.30 if p._music_on else 0.0)) * dt
        p.breath = math.sin(p.phase) * amp * (p.scale_h / p.sprites.char_h)

        # 摆动相位：比呼吸慢一点，一个循环约 2.6 秒；敲键盘/音乐时略快
        p.sway_phase += (3.94
                         + (1.52 if getattr(p, "_typing_hot", False) else 0.0)
                         + (2.73 if p._music_on else 0.0)) * dt

        # 过渡进度
        if p.trans_from is not None and p.trans_t < 1.0:
            p.trans_t = min(1.0, (now - p.trans_start) / max(0.01, p.trans_dur))
            if p.trans_t >= 1.0:
                p.trans_from = None

        if active:
            self._last_static_sig = None
            self._last_paint_rect = QRect()
            p.update()
            return

        # 静止时：呼吸位移/摆动帧/表情/翻转都没变，这一帧没有像素变化，跳过
        step = int(p.sway_phase) % p.sprites.SWAY_STEPS
        sig = (p.face, step, int(round(p.breath)),
               bool(getattr(p, "flip", False)), p.edge_mode,
               p.domain_on)
        if sig == self._last_static_sig:
            return
        self._last_static_sig = sig
        fb = p._figure_box()
        if fb is None or fb.isNull():
            self._last_paint_rect = QRect()
            p.update()
            return
        # 外扩一点覆盖呼吸位移和边缘抗锯齿，并把上一帧的区域一起带上
        r = fb.adjusted(-10, -10, 10, 10)
        if not self._last_paint_rect.isNull():
            r = r.united(self._last_paint_rect)
        self._last_paint_rect = QRect(r)
        p.update(r)

    def schedule_blink(self):
        self.pet._blink_timer.start(random.randint(2200, 6200))

    def do_blink(self):
        p = self.pet
        # 密码场景里她正用双手捂着眼，眨眼会把遮眼的帧顶掉
        if (p.edge_mode or p.busy_move or p.face == "sleep" or not p.isVisible()
                or getattr(p, "_secret_mode", False)
                or time.time() < getattr(p, "_face_hold_until", 0.0)):
            self.schedule_blink()
            return

        def restore():
            # 眨眼途中被托盘收起时也要把表情还原，否则下次露面还是一双闭着的眼
            if not p.sleeping:
                p.set_face(p.rest_face(), rebuild_mask=False)
            self.schedule_blink()

        p.set_face("blink_closed", rebuild_mask=False)
        QTimer.singleShot(110, restore)
