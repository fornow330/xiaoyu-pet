# -*- coding: utf-8 -*-
"""PetWindow 的立绘绘制与分层方法组（mixin）。

从 main.py 拆出；皮肤缓存、领域外观与气泡依赖由 build(globals()) 注入。"""
from __future__ import annotations

# 这几帧不做整身形变（呼吸摆动），否则五官/遮眼的手会被拉歪
_STATIC_FACES = ("sleep", "blink_closed", "hands_eyes")


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetDrawMixin:
    def draw_pixmap(self):
        if self.edge_mode == "head" and self.sprites.ensure_head() is not None:
            k = float(self.scale_h) / self.sprites.char_h
            return self.sprites.head_scaled(self.sprites.head_h * k)
        if self.edge_mode == "wing" and self.sprites.ensure_wing() is not None:
            # 窗口比羽毛大一圈，羽毛居中绘制并按 wing_angle 倾斜（飘落时左右摇）
            box = self.wing_box()
            side = self.wing_size()[0]
            pm = QtGui.QPixmap(box, box)
            pm.fill(Qt.transparent)
            feather = self.sprites.wing.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p = QPainter(pm)
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.translate(box / 2.0, box / 2.0 + float(getattr(self, "wing_draw_dy", 0)))
            p.rotate(float(getattr(self, "wing_angle", 0.0)))
            p.drawPixmap(-feather.width() // 2, -feather.height() // 2, feather)
            p.end()
            return pm
        if (self.edge_mode == "cling" and self.edge_side in ("left", "right")
                and self.sprites.ensure_peek() is not None):
            h = int(round(self.sprites.char_h * self.sprites.peek_ratio
                          * (float(self.scale_h) / self.sprites.char_h)))
            return self.sprites.peek_scaled(h, self.edge_side == "right")
        name = self.face if self.face in self.sprites.frames else "idle"
        step = int(self.sway_phase) % Sprites.SWAY_STEPS
        if name in _STATIC_FACES:
            step = None          # 蹲坐/闭眼/捂眼不做整身形变，避免五官被拉歪
        return self.sprites.scaled(name, self.scale_h, step)

    def head_center(self):
        """人物头部中心（屏幕坐标），眼神跟随用。"""
        if (self.edge_mode == "cling" and self.edge_side in ("left", "right")
                and self.sprites.ensure_peek() is not None):
            return QPoint(self.x() + self.width() // 2, self.y() + int(self.height() * 0.28))
        if self.edge_mode == "head":
            return QPoint(self.x() + self.width() // 2, self.y() + int(self.height() * 0.55))
        if self.edge_mode == "wing":
            return QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2)
        k = float(self.scale_h) / self.sprites.char_h
        cb = self.sprites.char_box
        x = self.x() + int((cb["x"] + cb["w"] * 0.5) * k)
        y = self.y() + int((cb["y"] + cb["h"] * 0.075) * k)
        return QPoint(x, y)

    def show_think(self):
        """头顶状态：正在想 / 正在办，带一点她自己的语气和记忆。"""
        name = str(memory_bucket().get("name") or "").strip()
        if name and random.random() < 0.45:
            text = "%s，让我想想～" % name
        else:
            lines = ("让我理一理…", "我在想…", "马上给你答复～",
                     "别急，我看看。", "等我一下下。")
            i = (getattr(self, "_think_i", -1) + 1) % len(lines)
            self._think_i = i
            text = lines[i]
        mode = "本地小模型" if CFG.get("api_mode") == "local_model" else "云端"
        self.show_status("%s · %s" % (mode, text))

    def show_status(self, text):
        self._head_status = str(text or "")
        self.bubble.show_status(text)
        try:
            self.tray.setToolTip(PET_NAME + (" · " + self._head_status if self._head_status else " 在桌面上"))

        except Exception:
            softlog.log_exception('main.PetWindow.show_status@9914', gap=60)
            pass

    def clear_status(self):
        self._head_status = ""
        self.bubble.clear_status()
        try:
            self.tray.setToolTip(PET_NAME + " 在桌面上 · v" + VERSION)
        except Exception:
            softlog.log_exception('main.PetWindow.clear_status@9922', gap=60)
            pass

    def on_voice_bubble(self, text, source=""):
        """任何真正出声的语音都配一条同文案气泡，语音和画面不错位。"""
        if not text:
            return
        try:
            # 长日记按字数延长展示时间，避免 113 字只闪十几秒、语音还没念完气泡就没了。
            hold = min(45000, max(6000, len(str(text)) * 300 + 2000))
            if self.bubble.isVisible() and getattr(self.bubble, "text", "") == text:
                # 同一句已经在屏幕上：不重置文字，只把停留时间续到覆盖这次朗读。
                self.bubble.extend(hold)
                return
            # 语音回显不能被“免打扰/普通气泡冷却”吞掉，否则会出现只有声音没有字。
            self.bubble.show_text(text, self.tail_point(), hold, speak=False,
                                  source=source or "语音播报回显", priority=1,
                                  force=True)
        except Exception:
            softlog.log_exception('main.PetWindow.on_voice_bubble@9934', gap=60)
            pass

    def on_voice_offline(self):
        """在线合成失败且没有缓存：不再出声，只回文字；正在语音陪聊就关掉。"""
        was_voice = getattr(self, "voice_on", False)
        self.voice_on = False
        self.chat.voice_mode = False
        self.clear_status()
        if was_voice:
            self.bubble.show_text("离线了，语音陪聊先关掉，我打字回你",
                                  self.tail_point(), 6000)
        else:
            self.bubble.show_text("离线了，这次只打字回你",
                                  self.tail_point(), 4000)

    def tail_point(self):
        """气泡锚点：当前姿态里人物真实头顶的中心，不是窗口中心。"""
        try:
            fb = self._drawn_box()
            if fb is None or fb.isEmpty():
                fb = self._figure_box()
            if fb is not None and not fb.isEmpty():
                return QPoint(self.x() + fb.center().x(), self.y() + fb.top())
        except Exception:
            softlog.log_exception('main.PetWindow.tail_point@9958', gap=60)
            pass
        return QPoint(self.x() + self.width() // 2, self.y() + 30)

    def moveEvent(self, ev):
        super().moveEvent(ev)
        try:
            tail = self.tail_point()
            self.bubble.follow(tail)
            if self.sticker_pop is not None:
                self.sticker_pop.follow(tail)
        except Exception:
            softlog.log_exception('main.PetWindow.moveEvent@9969', gap=60)
            pass

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        try:
            tail = self.tail_point()
            self.bubble.follow(tail)
            if self.sticker_pop is not None:
                self.sticker_pop.follow(tail)
        except Exception:
            softlog.log_exception('main.PetWindow.resizeEvent@9979', gap=60)
            pass

    # ---- 绘制
    def set_face(self, name, fade=0.0, rebuild_mask=True):
        if name not in self.sprites.frames:
            name = "idle"
        if self.face == name:
            return
        if fade <= 0:
            self.face = name
            self.trans_from = None
            self.trans_t = 1.0
            if rebuild_mask:
                self._apply_mask()
            self.update()
            return
        self.trans_from = self.draw_pixmap()
        self.trans_face_from = self.face
        self.trans_start = time.time()
        self.trans_dur = fade
        self.trans_t = 0.0
        self.face = name
        if rebuild_mask:
            self._apply_mask()
        self.update()

    def tint_layer(self, pm):
        """当前主题的"衣服色层"（QImage，alpha 只在布料上），按脸/尺寸缓存。"""
        idx = extras.theme_index(self.theme)
        if not idx or pm is None:
            return None
        key = (self.theme, pm.width(), pm.height(), self.face, pm.cacheKey())
        layer = _lru_get(self._tint_cache, key)
        if layer is None:
            layer = extras.clothing_tint(pm, extras.THEMES[idx][2], div=4)
            _lru_put_pix_budget(self._tint_cache, key, layer, 32, 24 * 1024 * 1024)
        return layer

    def domain_tint_layer(self, pm):
        """领域换装：只染布料，随 star / rain / aurora 换色。"""
        if pm is None or not self.domain_on:
            return None
        col = domain.DOMAIN_CLOTH.get(self.domain_skin)
        if not col:
            return None
        key = ("domain", self.domain_skin, pm.width(), pm.height(), self.face,
               pm.cacheKey())
        layer = _lru_get(self._tint_cache, key)
        if layer is None:
            layer = extras.clothing_tint(pm, col, div=4)
            _lru_put_pix_budget(self._tint_cache, key, layer, 32, 24 * 1024 * 1024)
        return layer

    def _domain_silhouette(self, pm):
        sk = domain.SKINS.get(self.domain_skin, domain.SKINS["star"])
        c = sk["a1"]
        key = (pm.cacheKey(), c)
        sil = _lru_get(self._domain_glow_cache, key)
        if sil is None:
            sil = QtGui.QPixmap(pm.size())
            sil.fill(Qt.transparent)
            q = QPainter(sil)
            q.drawPixmap(0, 0, pm)
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.fillRect(sil.rect(), QColor(c[0], c[1], c[2], 255))
            q.end()
            _lru_put_pix_budget(self._domain_glow_cache, key, sil, 10, 16 * 1024 * 1024)
        return sil

    def _paint_domain_glow(self, p, pm, dy):
        """先画在立绘背后：霓虹轮廓向外扩一点，只做外发光，不把人物洗白。"""
        sil = self._domain_silhouette(pm)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        for dx, off, op in ((-6, -5, 0.16), (6, 5, 0.16), (0, -3, 0.22), (0, 3, 0.18)):
            p.setOpacity(op)
            p.drawPixmap(dx, dy + off, sil)
        p.restore()

    def _paint_domain_aura(self, p, pm, dy):
        """人物上层的全息细节：扫描线 + 脚底能量环。"""
        sk = domain.SKINS.get(self.domain_skin, domain.SKINS["star"])
        c = sk["a1"]
        # 横向扫描线，只落在人物像素上
        mask = QRegion(pm.mask())
        if not mask.isEmpty():
            p.save()
            p.setClipRegion(mask.translated(0, dy))
            p.setPen(QColor(c[0], c[1], c[2], 34))
            for y in range(0, self.height(), 4):
                p.drawLine(0, y, self.width(), y)
            p.restore()
        # 脚底能量环
        t = time.time()
        pulse = 0.5 + 0.5 * math.sin(t * 2.2)
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        w = max(60, int(self.width() * 0.72))
        cy = self.height() - max(6, self.height() * 0.045)
        p.setPen(QtGui.QPen(QColor(c[0], c[1], c[2], int(90 + 80 * pulse)), 2))
        p.drawEllipse(QtCore.QRectF((self.width() - w) / 2.0, cy - 4, w, 9))
        p.setPen(QtGui.QPen(QColor(c[0], c[1], c[2], 45), 7))
        p.drawEllipse(QtCore.QRectF((self.width() - w * 0.8) / 2.0, cy - 3, w * 0.8, 7))
        p.restore()

    def _person_layer(self, pm):
        """把“立绘 + 换装色层”合成一张最终帧，静止/呼吸时直接复用，
        不再每帧重复做整幅染色和两次 drawPixmap。"""
        key = (id(self.sprites), bool(self.sprites.q_mode), self.theme, self.face,
               pm.width(), pm.height(), bool(getattr(self, "flip", False)),
               pm.cacheKey())
        # 摆动是按帧换图的：同一张脸不同 step 的像素不一样，必须一起进 key，
        # 否则缓存会把呼吸/摆头冻在第一帧。
        step = int(self.sway_phase) % Sprites.SWAY_STEPS
        if self.face in _STATIC_FACES:
            step = None
        key = key + (step,)
        layer = _lru_get(self._person_cache, key)
        if layer is None:
            layer = QtGui.QPixmap(pm.size())
            layer.fill(Qt.transparent)
            q = QPainter(layer)
            q.setRenderHint(QPainter.SmoothPixmapTransform, True)
            if getattr(self, "flip", False):
                q.translate(layer.width(), 0)
                q.scale(-1, 1)
            q.drawPixmap(0, 0, pm)
            tint = self.tint_layer(pm)
            if tint is not None:
                q.drawImage(0, 0, tint)
            q.end()
            _lru_put_pix_budget(self._person_cache, key, layer, 24, 24 * 1024 * 1024)
        return layer


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetDrawMixin
