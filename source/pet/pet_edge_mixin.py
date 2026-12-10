# -*- coding: utf-8 -*-
"""PetWindow 的窗沿攀附与掉落方法组（mixin）。

从 main.py 拆出；边缘检测、贴边动画与遮罩依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetEdgeMixin:
    def _overhang(self):
        """按人物实际占位算越界（窗口有一圈透明边距，不能拿窗口矩形算）。>0 表示越出屏幕。"""
        g = geo_at(QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2))
        fb = self._figure_box()
        return {"left": g.left() - (self.x() + fb.left()),
                "right": (self.x() + fb.right()) - g.right(),
                "top": g.top() - (self.y() + fb.top()),
                "bottom": (self.y() + fb.bottom()) - g.bottom()}

    def check_edge(self, force=False, quiet=False):
        """人物贴到左/右/下边就切到贴边姿态；上边不吸附，只夹回屏幕内。"""
        if self.dragging or self.busy_move:
            return
        over = self._overhang()
        if self.edge_mode == "head":
            return      # 探头时窗口本来就贴着桌面底边，没有"越界"可言，只看鼠标/时间
        sides = ("left", "right", "bottom")
        worst = max(sides, key=lambda s: over[s])
        if self.edge_mode is None:
            if over[worst] >= -self.CONTACT:
                self.enter_cling(worst, quiet=quiet)
                return
            if over["top"] > 0:
                # 顶部不做贴边处理：夹回屏幕里，不留半截在屏幕外
                self.move(*self._clamp_pos(self.x(), self.y()))
                self.save_pos()
        elif max(over[s] for s in sides) < -(self.CONTACT + 4):
            self.leave_edge()

    def enter_cling(self, side, quiet=False):
        g = geo_at(QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2))
        k = float(self.scale_h) / self.sprites.char_h
        if side == "bottom" and self.sprites.ensure_head() is not None:
            # 贴下边：只从桌面下沿探出一颗头（参考 桌面\暗中观察.webp），别的都不露
            h = max(1, int(round(self.sprites.head_h * k)))
            w, h = self.sprites.head_size(h)
            cx = self.x() + self.width() // 2
            self.resize(w, h)
            x = max(g.left() + 2, min(cx - w // 2, g.right() - w - 2))
            y = g.bottom() - h   # 图像底边就是手指抓住的那条边，正好压在桌面底边
            self.flip = False
            self.edge_mode = "head"
        elif side in ("left", "right") and self.sprites.ensure_peek() is not None:
            # 侧边用"探身"帧：头→腰→一点点腿都露，身体右侧贴在屏幕竖直边缘上
            ph = int(round(self.sprites.char_h * self.sprites.peek_ratio * k))
            w, h = self.sprites.peek_size(ph)
            self.resize(w, h)
            f = self.sprites.peek_frac
            if side == "left":
                x = g.left() - int(w * f)
            else:
                x = g.right() - int(w * (1.0 - f))
            y = int(self.y())
            y = max(g.top() - int(h * 0.25), min(y, g.bottom() - int(h * 0.85)))
            self.flip = False      # 探身帧的镜像由 draw_pixmap 内部做，避免翻两次
            self.edge_mode = "cling"
        else:
            # 顶部不再吸附（用户口径：上边不做处理），其余情况退回整身站立
            self.edge_mode = None
            self.edge_side = None
            return
        self.edge_side = side
        self.busy_move = False
        self.move(int(x), int(y))
        self._apply_mask()
        self.cling_since = time.time()
        self.hover_since = 0.0
        self.save_pos()
        if quiet:
            return
        text = prompt_one("cling_head" if self.edge_mode == "head" else "cling_side")
        self.bubble.show_text(text, self.tail_point(), 2600)

    def to_wing(self):
        """只有左右贴墙的扒边姿态才会缩成羽毛；贴底探头、站立等其他姿态不变。"""
        if self.edge_mode != "cling" or self.edge_side not in ("left", "right") \
                or self.sprites.ensure_wing() is None:
            return
        self.edge_mode = "wing"
        box = self.wing_box()
        cx = self.x() + self.width() // 2
        cy = self.y() + int(self.height() * 0.30)
        self.resize(box, box)
        self.wing_angle = 0.0
        self.wing_draw_dy = 0
        g = geo_at(QPoint(cx, cy))
        # 羽毛整个留在屏幕内（只贴在边内侧），别让一半跑到屏幕外
        nx = max(g.left() + 2, min(cx - box // 2, g.right() - box - 2))
        ny = max(g.top() + 2, min(cy - box // 2, g.bottom() - box - 2))
        self.move(int(nx), int(ny))
        self.wing_center = QPoint(self.x() + box // 2, self.y() + box // 2)
        self._apply_mask()
        self.update()
        self.start_wing_fall()      # 缩成羽毛后往下慢慢飘，落到屏幕最低端
        self.bubble.show_text(prompt_one("wing"), self.wing_center, 2200)

    WING_LAND_ANGLE = 42.0        # 落地后羽毛的倾角：长轴基本放平，"躺"在任务栏上沿

    def _alpha_bottom(self, pm):
        """pm 里最下面一个不透明像素的 y（窗口内坐标），用来把羽毛真贴到地。"""
        try:
            from PyQt5.QtGui import QImage
            img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
            w, h = img.width(), img.height()
            if w <= 0 or h <= 0:
                return pm.height() - 1
            # 逐像素 pixelColor() 在透明区域要扫完整张图；直接读 ARGB 缓冲，
            # 一次找出所有不透明行，落地时不再卡主线程。
            try:
                import numpy as np
                ptr = img.constBits()
                ptr.setsize(img.byteCount())
                buf = np.frombuffer(ptr, dtype=np.uint8)
                stride = img.bytesPerLine()
                alpha = buf.reshape(h, stride)[:, 3::4][:, :w]
                rows = np.where((alpha > 40).any(axis=1))[0]
                if rows.size:
                    return int(rows[-1])
                return h - 1
            except Exception:
                # numpy 不可用或图像格式异常时退回原路径，功能优先。
                for y in range(h - 1, -1, -1):
                    for x in range(w):
                        if img.pixelColor(x, y).alpha() > 40:
                            return y
        except Exception:
            softlog.log_exception('main.PetWindow._alpha_bottom@11936', gap=60)
            pass
        return pm.height() - 1

    def start_wing_fall(self):
        """羽毛从脱离的位置轻飘着落到屏幕最低端，落地后躺平在任务栏上沿。"""
        box = self.wing_box()
        g = geo_at(QPoint(self.x() + box // 2, self.y() + box // 2))
        self.wing_fall_from = QPoint(self.x(), self.y())
        tx = max(g.left() + 2, min(self.x(), max(g.left() + 2, g.right() - box - 2)))
        # 躺平后羽毛的包围盒比窗口矮一截：窗口整体留在屏幕内，靠窗口内的下移补差，
        # 这样既不把窗口顶到屏幕外，羽毛又能真的贴在任务栏上沿
        self.wing_angle = self.WING_LAND_ANGLE
        bottom_local = self._alpha_bottom(self.draw_pixmap())
        self.wing_draw_dy = 0
        self.wing_land_dy = max(0, box - 1 - bottom_local)
        self.wing_angle = 0.0
        ty = g.bottom() - box - 2
        self.wing_fall_to = QPoint(int(tx), int(max(g.top() + 2, ty)))
        self.wing_fall_t0 = time.time()
        self.wing_fall_prog = 0.0
        # 横向摆幅：屏幕短边的 3.5%（12~46px），轻一点才不突兀
        self.wing_fall_amp = float(max(12, min(46, int(min(g.width(), g.height()) * 0.035))))
        # 慢速下坠：约 100px/s；近处保底 2.4 秒，远处最多 7.0 秒
        self.wing_fall_dur = max(2.4, min(7.0, (ty - self.y()) / 100.0))
        # 贴着右边/左边起跳时，向那一侧摆会被屏幕夹住（看起来像贴墙直落），
        # 把摆动相位翻半圈，先往屏幕内侧摆
        self.wing_fall_flip = 0.0
        if self.x() + box > g.right() - self.wing_fall_amp - 8:
            self.wing_fall_flip = math.pi
        if self.x() < g.left() + self.wing_fall_amp + 8:
            self.wing_fall_flip = math.pi
        self.wing_angle = 0.0
        if self.wing_fall_to.y() - self.y() <= 1:
            # 本来就在最底（比如从底边缩成羽毛）：不用飘，直接摆成躺平姿态
            self.wing_fall_on = False
            self.wing_fall_prog = 1.0
            self.wing_angle = self.WING_LAND_ANGLE
            self.wing_draw_dy = int(self.wing_land_dy)
            self.move(self.wing_fall_to)
            self.wing_center = QPoint(self.x() + box // 2, self.y() + box // 2)
            self._apply_mask()
            self.update()
            self.t_wingfall.stop()
            return
        self.wing_fall_on = True
        self.t_wingfall.start()

    def on_wing_fall(self):
        """羽毛飘落一帧：缓慢下坠 + 小幅度左右摆，最后 1/4 段慢慢放倒成躺平。"""
        if not getattr(self, "wing_fall_on", False) or self.edge_mode != "wing":
            self.wing_fall_on = False
            self.t_wingfall.stop()
            return
        p = min(1.0, (time.time() - self.wing_fall_t0) / max(0.01, self.wing_fall_dur))
        self.wing_fall_prog = p
        e = p * p * (3 - 2 * p)                       # smoothstep：起步轻、落地稳
        x0, y0 = self.wing_fall_from.x(), self.wing_fall_from.y()
        x1, y1 = self.wing_fall_to.x(), self.wing_fall_to.y()
        base_x = x0 + (x1 - x0) * e
        y = y0 + (y1 - y0) * (0.45 * p + 0.55 * e)
        phase = p * 2 * math.pi * 1.3 + getattr(self, "wing_fall_flip", 0.0)   # 全程约 1.3 个来回
        fade = max(0.0, 1.0 - p ** 3)                 # 落地前把摆动收掉，正好落准
        x = base_x + self.wing_fall_amp * math.sin(phase) * fade
        sway = 10.0 * math.sin(phase + 0.9) * fade
        # 最后一段慢慢倒向"平躺"，不是竖着挂在任务栏上
        lay = 0.0
        if p > 0.74:
            q = (p - 0.74) / 0.26
            lay = q * q * (3 - 2 * q)
        self.wing_angle = sway * (1.0 - lay) + self.WING_LAND_ANGLE * lay
        self.wing_draw_dy = int(round(getattr(self, "wing_land_dy", 0) * lay))
        g = geo_at(QPoint(int(round(x)), int(round(y))))
        x = max(g.left() + 2, min(x, g.right() - self.width() - 2))
        self.move(int(round(x)), int(round(y)))
        self.wing_center = QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2)
        if p >= 1.0:
            self.wing_fall_on = False
            self.t_wingfall.stop()
            self.wing_angle = self.WING_LAND_ANGLE   # 落地保持躺平
            self.wing_draw_dy = int(getattr(self, "wing_land_dy", 0))
            self.move(self.wing_fall_to)
            self.wing_center = QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2)
        self._apply_mask()                # 倾斜后轮廓变了，遮罩要跟着重算
        self.update()

    def stop_wing_fall(self):
        """打断飘落（被唤醒/拖动/离开该形态时调用）。"""
        if getattr(self, "wing_fall_on", False):
            self.wing_fall_on = False
        self.wing_angle = 0.0
        self.wing_draw_dy = 0
        self.t_wingfall.stop()

    def wake_from_wing(self):
        if self.edge_mode != "wing":
            return
        self.stop_wing_fall()
        self.wing_flash_until = time.time() + 0.55
        self.update()
        QTimer.singleShot(420, self._wing_to_cling)

    def _wing_to_cling(self):
        if self.edge_mode != "wing":
            return
        self.stop_wing_fall()
        anchor = QPoint(self.wing_center)
        side = self.edge_side if self.edge_side in ("left", "right", "bottom") else "right"
        self.edge_mode = None
        self.resize(self.wing_size()[0], self.wing_size()[1])
        self.move(anchor.x() - self.width() // 2, anchor.y() - self.height() // 2)
        self.enter_cling(side)
        self.cling_since = time.time()
        self.hover_since = time.time()
        self.bubble.show_text(prompt_one("wake_wing"), self.tail_point(), 2200)

    def leave_edge(self):
        """从边上走出来，回到桌面内侧。"""
        if not self.edge_mode:
            return
        self.stop_wing_fall()
        was_head = self.edge_mode == "head"
        self.edge_mode = None
        k = float(self.scale_h) / self.sprites.char_h
        g = geo_at(QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2))
        self.resize(max(1, int(round(self.sprites.canvas_w * k))),
                    max(1, int(round(self.sprites.canvas_h * k))))
        self.flip = False
        self.cur = "idle"
        self.set_face("idle", fade=0.3)
        self._apply_mask()
        w, h = self.width(), self.height()
        x = min(max(self.x(), g.left() - int(w * 0.2)), g.right() - int(w * 0.8))
        y = min(max(self.y(), g.top() - int(h * 0.1)), g.bottom() - int(h * 0.9))
        if was_head:
            y = g.bottom() - h - 6      # 从桌面底边整身站上来
        inward = 90 if self.x() + w // 2 < (g.left() + g.right()) // 2 else -90
        target = QPoint(x + inward, y)
        target.setX(max(g.left() + 8, min(target.x(), g.right() - w - 8)))
        target.setY(max(g.top() + 8, min(target.y(), g.bottom() - h - 8)))
        self.move(target) if abs(target.x() - self.x()) < 20 else self.move_to(target, "walk")
        self.save_pos()

    def edge_tick(self):
        """贴边状态下的鼠标感知：靠近唤回、停留久了走出来。"""
        pos = QtGui.QCursor.pos()
        if self.edge_mode == "cling" and self.edge_side in ("left", "right"):
            if time.time() - self.cling_since > 30.0:
                self.to_wing()
                return
            d = (pos - self.head_center()).manhattanLength()
            moved = (pos - getattr(self, "mouse_last", pos)).manhattanLength()
            if d < 110:
                self.hover_since += 0.0 if moved > 4 else 0.7
                if self.hover_since > 4.5:
                    self.hover_since = 0.0
                    self.bubble.show_text(prompt_one("leave_edge"), self.tail_point(), 1800)
                    QTimer.singleShot(600, self.leave_edge)
            else:
                self.hover_since = 0.0
        elif self.edge_mode == "wing":
            if (pos - self.wing_center).manhattanLength() < 96:
                if time.time() >= self.wing_flash_until:
                    self.wake_from_wing()
        self.mouse_last = pos

    # ---- 功能


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetEdgeMixin
