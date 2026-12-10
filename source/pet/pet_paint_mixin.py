# -*- coding: utf-8 -*-
"""PetWindow 的绘制入口与界面节拍方法组（mixin）。

从 main.py 拆出；绘制缓存、图层与定时器依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetPaintMixin:
    def paintEvent(self, ev):
        first_paint = not self._paint_first_marked
        if first_paint:
            self._paint_first_marked = True
            STARTUP.mark("first_paint_begin")
        pm = self.draw_pixmap()
        if pm is None:
            return
        p = QPainter(self)
        # 只重绘脏区时，先把这一块清成透明；否则呼吸上下移动会留下拖影
        upd = ev.rect()
        if upd != self.rect():
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(upd, Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        dy = int(round(self.breath))
        if dy:      # 呼吸位移不能把画面顶出窗口，否则头皮/脚底会缺一条
            fb = self._figure_box()
            if dy > 0:
                dy = min(dy, max(0, self.height() - 1 - fb.bottom()))
            else:
                dy = max(dy, -fb.top())
        simple = (not self.domain_on and self.trans_from is None and self.edge_mode is None)
        if not simple and getattr(self, "flip", False):
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        if self.domain_on:
            self._paint_domain_glow(p, pm, dy)
        if simple:
            p.drawPixmap(0, dy, self._person_layer(pm))
        elif self.trans_from is not None and self.trans_t < 1.0:
            p.setOpacity(1.0 - self.trans_t)
            p.drawPixmap(0, dy, self.trans_from)
            p.setOpacity(self.trans_t)
            p.drawPixmap(0, dy, pm)
        else:
            p.drawPixmap(0, dy, pm)
        # 换装配色：只给衣服（白裙/衬衫/袜子/拖鞋）叠色，头发和皮肤不动
        if not simple:
            tint = self.tint_layer(pm)
            if tint is not None:
                p.drawImage(0, dy, tint)
        if self.domain_on:
            dt = self.domain_tint_layer(pm)
            if dt is not None:
                p.drawImage(0, dy, dt)
            self._paint_domain_aura(p, pm, dy)
        # 鼠标靠近小翅膀：闪光提示（一圈渐隐的光晕）
        if self.edge_mode == "wing" and time.time() < self.wing_flash_until:
            t = max(0.0, (self.wing_flash_until - time.time()) / 0.55)
            p.setOpacity(0.55 * t)
            p.setPen(QtGui.QPen(QColor(255, 236, 190, 235), 3))
            r = self.rect().adjusted(4, 4, -4, -4)
            p.drawRoundedRect(r, r.width() * 0.4, r.height() * 0.4)
        self.life_draw(p, dy)
        if first_paint:
            STARTUP.mark("first_paint_end")

    def _aux_tick(self, now):
        """把眼神/贴边/剪贴板/键盘节奏合并到主循环，少开四个系统定时器。"""
        if not self.isVisible():
            return
        if now >= getattr(self, "_next_sense", 0.0):
            try:
                self.on_sense_tick()
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@10179', gap=60)
                pass
            # 键盘状态是 256 键整块查询，30fps 扫太浪费；12Hz 足够跟上打字节奏
            self._next_sense = now + 0.08
        if now >= self._next_eye:
            try:
                self.update_look()
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@10184', gap=60)
                pass
            self._next_eye = now + max(0.05, self._eye_gap)
        if now >= self._next_edge:
            try:
                self.edge_tick()
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@10190', gap=60)
                pass
            self._next_edge = now + 0.65
        if now >= self._next_clip:
            try:
                self.on_clip_tick()
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@10196', gap=60)
                pass
            self._next_clip = now + 0.90
        if now >= getattr(self, "_next_dnd", 0.0):
            try:
                self.on_dnd_tick()
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@10202', gap=60)
                pass
            self._next_dnd = now + 2.0
        # 密码框/锁屏：0.6 秒看一次就够了，输密码不可能快过这个
        if now >= getattr(self, "_next_privacy", 0.0):
            try:
                self.on_privacy_tick(now)
            except Exception:
                softlog.log_exception('main.PetWindow._aux_tick@privacy', gap=60)
                pass
            self._next_privacy = now + 0.6

    # ---- 主循环
    def _log_soft_error(self, where, exc):
        SOFT_ERROR_COUNTS[where] = SOFT_ERROR_COUNTS.get(where, 0) + 1
        log_exception(where, exc)

    def on_tick(self):
        """主循环薄包装：实际逻辑在 AnimController。"""
        self.anim_controller.tick()

    def schedule_blink(self):
        self.anim_controller.schedule_blink()

    def do_blink(self):
        self.anim_controller.do_blink()

    def rest_face(self):
        """当前逻辑姿态对应的站立帧（眼神/眨眼结束后回到这里）。"""
        return self.cur if self.cur in self.sprites.frames else "idle"


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetPaintMixin
