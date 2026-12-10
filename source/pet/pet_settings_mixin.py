# -*- coding: utf-8 -*-
"""PetWindow 的设置应用与尺寸计算方法组（mixin）。

从 main.py 拆出；配置、缩放与几何缓存依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetSettingsMixin:
    def apply_settings(self, first=False):
        if getattr(self, "speaker", None) is not None:
            self.speaker.reset_offline()
        prof = {}
        if first:
            try:
                px, py = CFG.get("x"), CFG.get("y")
                prof = pos_profile(screen_at(QPoint(int(px), int(py)))
                                   if px is not None and py is not None else None)
            except Exception:
                prof = pos_profile()
        if prof.get("height"):
            CFG["height"] = max(_num(CFG.get("scale_min"), 80, lo=10, hi=900), min(_num(self.sprites.char_h, 300, lo=40, hi=1200),
                                                           int(prof["height"])))
        self.scale_h = max(_num(CFG.get("scale_min"), 80, lo=10, hi=900), min(_num(self.sprites.char_h, 300, lo=40, hi=1200), _num(CFG.get("height"), 300, lo=40, hi=1200)))
        # 首次启动先把窗口亮出来，整窗并集遮罩延后 120ms 再算：遮罩要遍历所有姿态帧，
        # 在 init 里算会把第一帧硬拖后 0.2 秒；延后期间窗口仍是透明底，不影响显示。
        self.apply_scale(self.scale_h, remember=not first, defer_mask=bool(first))
        flags = self.windowFlags()
        if CFG.get("stay_on_top"):
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        if flags != self.windowFlags():
            was = self.isVisible()
            self.setWindowFlags(flags)
            if was:
                self.show()
        if first:
            # 同一块屏（型号/分辨率/缩放都一致）精确还原上次的位置；
            # 第一次运行或换了屏才落右下角默认位，避免偏左上。
            g = geo_at()
            if prof.get("rx") is not None and prof.get("ry") is not None:
                nx = g.left() + int(prof.get("rx") or 0)
                ny = g.top() + int(prof.get("ry") or 0)
                self.move(*self._clamp_pos(nx, ny))
                why = "恢复上次位置"
            else:
                self.move(g.right() - self.width() - 60,
                          g.bottom() - self.height() - 6)
                self.move(*self._clamp_pos(self.x(), self.y()))
                why = "首次/新屏 · 默认位"
            self.save_pos()
            log_action("启动位置", why,
                       "屏幕=%dx%d 窗口=%dx%d 坐标=%d,%d 档案=%s" % (
                           g.width(), g.height(), self.width(), self.height(),
                           self.x(), self.y(), screen_profile_key()), "quiet")
            self.reset_reminders()
            QTimer.singleShot(220, self._startup_place)

        skin = CFG.get("domain_skin")
        if skin in domain.SKINS:
            self.domain_skin = skin
            if self.domain_ctrl is not None:
                if self.domain_ctrl.active:
                    self.domain_ctrl.set_skin(skin, manual=True)
                else:
                    self.domain_ctrl.skin = skin
        self._sync_presence()
        QTimer.singleShot(1200 if first else 0, self._sync_wake)

    def apply_scale(self, height, remember=True, defer_mask=False):
        self.scale_h = int(height)
        w, h = self.sprites.window_size(self.scale_h)
        old_x, old_bottom, old_w = self.x(), self.y() + self.height(), self.width()
        self.resize(w, h)
        if not defer_mask:
            self._apply_mask()
        if remember:
            # 缩放时脚底不动、人也保持居中，不会"跳"一下；人物整体不允许越出屏幕
            nx = old_x - (w - old_w) // 2
            self.move(*self._clamp_pos(nx, old_bottom - h))
        self.update()

    def _drawn_box(self):
        """当前这一帧真正画出来的人物占位；拖拽夹边时用它，才能贴到屏幕最边。

        拖动时鼠标移动会按 60Hz 触发，同一帧反复转 QImage + generateAlphaMask
        很浪费；按帧缓存轮廓，换帧/换装/缩放/贴边形态变了才重算。
        """
        step = None if self.face in ("sleep", "blink_closed") else int(self.sway_phase) % Sprites.SWAY_STEPS
        key = (id(self.sprites), bool(self.sprites.q_mode), self.face, step,
               bool(getattr(self, "flip", False)), self.width(), self.height(),
               self.theme, self.edge_mode, self.edge_side,
               int(round(float(getattr(self, "wing_angle", 0.0)))),
               int(round(float(getattr(self, "wing_draw_dy", 0.0)))))
        if key in self._drawn_box_cache:
            return self._drawn_box_cache[key]
        pm = self.draw_pixmap()
        r = None
        if pm is not None:
            try:
                m = pm.toImage().createAlphaMask()
                r = QRegion(QtGui.QBitmap.fromImage(m)).boundingRect()
                if r.isNull():
                    r = None
            except Exception:
                r = None
        if r is not None:
            _lru_put(self._drawn_box_cache, key, r, 16)
        return r

    def _figure_box(self):
        """人物在窗口里的真实占位：常规姿态取所有帧的并集（走路伸出的肢体也算），
        贴边/羽毛这类特殊形态按当前绘制结果算。窗口本身有一圈透明边距，不能拿窗口矩形。"""
        if self.edge_mode is not None or self.width() < 60:
            r = self._drawn_box()
            if r is not None:
                return r
            return QRect(0, 0, self.width(), self.height())
        return self.sprites.content_box(self.scale_h)

    def _clamp_pos(self, x, y, tight=False):
        """把窗口坐标夹到“人物在屏幕内”。tight=True 时按当前帧轮廓算，
        拖拽到左右边缘不会被其他姿态帧的透明边距提前挡住。"""
        g = geo_at(QPoint(int(x) + self.width() // 2, int(y) + self.height() // 2))
        fb = self._drawn_box() if tight else self._figure_box()
        if fb is None:
            fb = self._figure_box()
        nx = max(g.left() - fb.left(), min(int(round(x)), g.right() - fb.right()))
        ny = max(g.top() - fb.top(), min(int(round(y)), g.bottom() - fb.bottom()))
        return int(nx), int(ny)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetSettingsMixin
