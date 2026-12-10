# -*- coding: utf-8 -*-
"""PetWindow 的遮罩、预热与翅膀几何方法组（mixin）。

从 main.py 拆出；精灵、遮罩缓存与几何依赖由 build(globals()) 注入。"""
from __future__ import annotations

import sprites


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetMaskMixin:
    def _warmup_sprites(self):
        """首帧之后再预热 numpy，避免导入阶段和启动争 GIL。"""
        STARTUP.mark("warmup_begin")
        try:
            sprites.warmup()
        finally:
            STARTUP.mark("warmup_end")

    def _prewarm_masks(self):
        """启动后在空闲时把各姿态的并集遮罩先算好，第一次摸她不会卡一下。"""
        STARTUP.mark("prewarm_masks_begin")
        try:
            self.make_mask()
            self.sprites.content_box(self.scale_h)
        except Exception:
            softlog.log_exception('main.PetWindow._prewarm_masks@9767', gap=60)
            pass
        finally:
            STARTUP.mark("prewarm_masks_end")

    def _apply_mask(self):
        """窗口遮罩只随“轮廓”变化：尺寸、贴边形态、羽毛角度、整套精灵变化。

        眼睛/眨眼帧的 alpha 轮廓完全一样，以前每次 set_face 都重设一次窗口遮罩，
        在鼠标追踪时是纯浪费。
        """
        try:
            key = (id(self.sprites), int(self.scale_h), bool(self.sprites.q_mode),
                   self.edge_mode, self.edge_side, self.width(), self.height(),
                   int(round(float(getattr(self, "wing_angle", 0.0)))),
                   int(round(float(getattr(self, "wing_draw_dy", 0.0)))))
            if key == self._mask_applied_key:
                return
            self.setMask(self.make_mask())
            self._mask_applied_key = key
            if not self._mask_first_marked:
                self._mask_first_marked = True
                STARTUP.mark("mask_applied")
        except Exception:
            try:
                self.setMask(self.make_mask())
            except Exception:
                softlog.log_exception('main.PetWindow._apply_mask@9791', gap=60)
                pass

    def make_mask(self):
        """按人物像素生成点击区域：透明处鼠标穿透，别人能点到桌面。

        常规姿态下用**所有帧的并集 ∪ 它的水平镜像**再外扩（横向 ±6px、纵向 ±5px）：
        走路/换重心时手脚会伸到 idle 轮廓之外、向左走还要整幅翻转，只按当前帧或只按并集算，
        都会在换帧/翻转瞬间把肢体或发丝裁掉，并集 + 镜像 + 外扩就能彻底避免"身体有块突然消失"。
        """
        if self.edge_mode is not None or self.width() < 60:
            pm = self.draw_pixmap()
            if pm is None:
                return QRegion()
            img = pm.toImage()
            try:
                m = img.createAlphaMask()
                return QRegion(QtGui.QBitmap.fromImage(m))
            except Exception:
                return QRegion()
        key = ("union", self.scale_h, self.sprites.q_mode)
        if getattr(self, "_mask_key", None) == key and getattr(self, "_mask_cache", None) is not None:
            return self._mask_cache
        region = QRegion()
        box = QRect()
        for name in self.sprites._frame_set():
            if name in ("eye_left", "eye_right", "eye_up", "eye_down", "blink_closed"):
                continue
            pm = self.sprites.scaled(name, self.scale_h)
            img = pm.toImage()
            try:
                m = img.createAlphaMask()
                r = QRegion(QtGui.QBitmap.fromImage(m))
            except Exception:
                continue
            region = region.united(r)
            br = r.boundingRect()
            box = br if box.isNull() else box.united(br)
        # 这次循环已经扫过所有姿态，把包围盒直接留给 content_box，避免启动后再算 1.5 秒。
        self.sprites.remember_box(self.scale_h, box)
        if region.isEmpty():
            region = QRegion(0, 0, self.width(), self.height())
        # 走路向左时整幅画面是水平镜像画的：遮罩取"并集 ∪ 镜像并集"，
        # 这样朝哪边走都不用重算遮罩，也不会出现"头发/衣服被切掉一块"
        w = self.width()
        mirrored = QRegion()
        for r in region.rects():
            mirrored = mirrored.united(QRegion(w - r.x() - r.width(), r.y(), r.width(), r.height()))
        region = region.united(mirrored)
        # 摆动会整幅横向平移（最多 ±6px）、呼吸上下浮动（±4px），
        # 遮罩必须提前扩出这些位移，否则画面边缘会缺一条
        for dx, dy in ((2, 0), (-2, 0), (0, 3), (0, -3),
                       (4, 0), (-4, 0), (6, 0), (-6, 0), (0, 5), (0, -5)):
            region = region.united(region.translated(dx, dy))
        self._mask_key = key
        self._mask_cache = region
        return region


    def wing_size(self):
        """缩小后的形态（一小片羽毛）：约人物高度的 0.20，安静地贴在边上不挡屏幕。"""
        side = int(max(44, min(120, round(self.scale_h * 0.20))))
        return side, side

    def wing_box(self):
        """羽毛窗口比羽毛本体大一圈：飘落时羽毛会左右倾斜，留出余量才不会被自己的窗口切角。"""
        return int(round(self.wing_size()[0] * 1.36))


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetMaskMixin
