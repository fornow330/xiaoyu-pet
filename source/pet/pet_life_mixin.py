# -*- coding: utf-8 -*-
"""PetWindow 的生活片段与微动作绘制方法组（mixin）。

从 main.py 拆出；话术、日志与绘图依赖由 build(globals()) 注入。
"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _life_dur(scene, default=10.0):
    """片段时长：配置/话术池里被改成字符串或负数时回落到默认值。"""
    try:
        v = float((scene or {}).get("dur", default))
    except Exception:
        return default
    if v != v or v <= 0 or v > 600:      # NaN / 负数 / 离谱长
        return default
    return v


class PetLifeMixin:

    def _detect_city(self):
        if not CFG.get("city_auto_detect", False):
            return
        city = life.detect_city()
        if city:
            self._life_city = city
            CFG["city"] = city
            save_cfg(CFG)

    def _check_life_env(self):
        self._life_online = life.network_online()
        try:
            import psutil
            b = psutil.sensors_battery()
            if b is not None:
                self._life_battery = int(b.percent)
        except Exception:
            self._life_battery = None

    def on_life_tick(self):
        if not self.isVisible():
            return
        now = time.time()
        if (not CFG.get("life_on", True) or self.sleeping or self.deep_sleep
                or self.domain_on or getattr(self, "focus_on", False)
                or getattr(self, "_dnd_reason", "")
                or self.busy_move or self.edge_mode or self.dragging):
            return
        # 网络/电量只影响“闲时/断网”文案，5 分钟刷新一次就够，别每分钟起线程。
        # 睡着/专注/免打扰时完全不需要这些文案，先返回再起线程，别让睡觉也偷偷联网。
        if now - self._life_net_at > 300:
            self._life_net_at = now
            threading.Thread(target=self._check_life_env, daemon=True).start()
        if self._life_scene is not None and now < self._life_until:
            return
        if self._life_scene is not None:
            self._life_scene = None
            if (self._life_face and self.face == self._life_face
                    and not self.sleeping):
                self.set_face("idle", fade=0.18)
            self._life_face = None
        if self.bubble.isVisible():
            return
        if now < getattr(self, "_life_next", 0.0):
            return
        # 用户在看视频/听歌时别插生活片段；一分钟后视窗还在播就继续顺延。
        if self._video_is_playing():
            self._life_next = now + 60
            return
        # 一天里同一句只说一次；早饭/午饭/傍晚这类时段组一天只出现一次
        day = datetime.datetime.now().strftime("%Y-%m-%d")
        if self._life_seen_day != day:
            self._life_seen_day = day
            self._life_seen = set()
            self._life_groups_seen = set()
        scene = life.choose(now=datetime.datetime.now(),
                            city=self._life_city,
                            online=self._life_online,
                            battery=self._life_battery,
                            seen=self._life_seen,
                            groups_seen=self._life_groups_seen,
                            last=self._life_last)
        key = scene.get("key", "")
        self._life_seen.add(key)
        self._life_last[key] = now
        self._life_groups_seen.add(scene.get("group", ""))
        CFG["life_seen_day"] = self._life_seen_day
        CFG["life_seen"] = sorted(self._life_seen)
        CFG["life_groups_seen"] = sorted(self._life_groups_seen)
        # 只留最近 120 个 key，状态文件别无限长
        if len(self._life_last) > 120:
            keep = sorted(self._life_last.items(), key=lambda kv: kv[1])[-120:]
            self._life_last = dict(keep)
        CFG["life_last"] = {k: round(v, 1) for k, v in self._life_last.items()}
        try:
            save_cfg(CFG)
        except Exception:
            softlog.log_exception('main.PetWindow.on_life_tick@7869', gap=60)
            pass
        self._life_next = now + _num(CFG.get("life_every_min", 3), 3, lo=1, hi=180) * 60
        self._life_scene = scene
        self._life_start = now
        self._life_until = now + _life_dur(scene)
        self._life_face = scene.get("face")
        self.set_face(self._life_face, fade=0.2)
        begin_flow("life", 15)
        log_action("生活片段", "触发 · 生活片段",
                   "片段=“%s” · 持续 %s 秒" % (str(scene.get("line", ""))[:80],
                                             scene.get("dur", 10)), "ok")
        # 原句交给内置小模型换个说法，几秒内没回来就先用原句
        self._life_token = int(getattr(self, "_life_token", 0)) + 1
        token = self._life_token
        old = getattr(self, "_life_worker", None)
        if not (old is not None and old.isRunning()):
            self._life_worker = LifeLineWorker(token, scene.get("line", ""), avoid=said_recent(6))
            self._life_worker.done.connect(self._life_line_ready)
            self._life_worker.start()
        QTimer.singleShot(5000, lambda: self._life_line_ready(token, scene.get("line", "")))

    def _life_line_ready(self, token, line):
        """同一次生活片段只显示一次：先到的（模型或超时兜底）算数。"""
        if token != getattr(self, "_life_token", 0):
            return
        if token == getattr(self, "_life_shown_token", 0):
            return
        self._life_shown_token = token
        scene = self._life_scene or {}
        line = str(line or scene.get("line", "")).strip()
        if not line:
            return
        if line_said(line, 0.8) and line == str(scene.get("line", "")).strip():
            log_action("生活片段", "跳过 · 这句话刚说过", "“%s”" % line[:60], "quiet")
            return
        self._life_until = time.time() + _life_dur(scene)
        log_action("生活片段", "处理 · 短句",
                   "原句=“%s” · 说法=“%s” · %d 字" % (
                       str(scene.get("line", ""))[:60], line[:60], len(line)), "ok")
        self.bubble.show_text(line, self.tail_point(), 4200)

    def _life_pos(self, prop):
        """道具放哪：天气/窗口类放左上，系统类放右上，其余放脚边。"""
        w, h = self.width(), self.height()
        if prop in ("sun", "sunset", "moon", "star", "window", "curtain",
                    "cloud", "rain", "wind", "river"):
            return int(w * 0.20), int(h * 0.18)
        if prop in ("battery", "wifi", "signal", "loading", "gear"):
            return int(w * 0.78), int(h * 0.20)
        return int(w * 0.76), int(h * 0.66)

    def life_draw(self, p, dy):
        scene = self._life_scene
        if not scene:
            return
        prop = scene.get("prop", "star")
        x, y = self._life_pos(prop)
        t = time.time() - self._life_start
        s = max(12, int(self.scale_h * 0.13))
        p.save()
        p.translate(0, dy)
        p.setRenderHint(QPainter.Antialiasing, True)
        self._draw_prop(p, prop, x, y, s, t)
        p.restore()

    def _draw_prop(self, p, prop, x, y, s, t):
        ink = QColor(107, 92, 78, 220)
        warm = QColor(255, 196, 120, 235)
        soft = QColor(255, 240, 214, 225)
        p.setPen(QtGui.QPen(ink, max(1.2, s * 0.045)))
        if prop in ("sun", "sunset"):
            pulse = 0.5 + 0.5 * math.sin(t * 2.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 205, 130, int(40 + 45 * pulse)))
            p.drawEllipse(QtCore.QRectF(x - s * 0.9, y - s * 0.9, s * 1.8, s * 1.8))
            p.setBrush(warm)
            p.drawEllipse(QtCore.QRectF(x - s * 0.46, y - s * 0.46, s * 0.92, s * 0.92))
            p.setPen(QtGui.QPen(QColor(255, 225, 170, 180), max(1, s * 0.05)))
            for i in range(8):
                a = i * math.pi / 4 + t * 0.2
                p.drawLine(QtCore.QPointF(x + math.cos(a) * s * 0.6, y + math.sin(a) * s * 0.6),
                           QtCore.QPointF(x + math.cos(a) * s * 0.9, y + math.sin(a) * s * 0.9))
        elif prop in ("moon",):
            path = QtGui.QPainterPath()
            path.addEllipse(QtCore.QRectF(x - s * 0.5, y - s * 0.5, s, s))
            cut = QtGui.QPainterPath()
            cut.addEllipse(QtCore.QRectF(x - s * 0.28, y - s * 0.62, s * 0.9, s * 0.9))
            path = path.subtracted(cut)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 245, 214, 230))
            p.drawPath(path)
        elif prop in ("clock", "gear", "loading"):
            p.setPen(QtGui.QPen(ink, max(1.2, s * 0.045)))
            p.setBrush(QColor(255, 248, 230, 230))
            p.drawEllipse(QtCore.QRectF(x - s * 0.42, y - s * 0.42, s * 0.84, s * 0.84))
            p.setBrush(ink)
            if prop == "clock":
                p.drawLine(x, y, x, y - int(s * 0.24))
                p.drawLine(x, y, x + int(s * 0.18), y + int(s * 0.1))
            elif prop == "gear":
                for i in range(8):
                    a = i * math.pi / 4 + t * 0.8
                    p.drawLine(QtCore.QPointF(x + math.cos(a) * s * 0.36, y + math.sin(a) * s * 0.36),
                               QtCore.QPointF(x + math.cos(a) * s * 0.5, y + math.sin(a) * s * 0.5))
                p.drawEllipse(QtCore.QRectF(x - s * 0.16, y - s * 0.16, s * 0.32, s * 0.32))
            else:
                p.setPen(QtGui.QPen(warm, max(2, s * 0.1)))
                p.drawArc(QtCore.QRectF(x - s * 0.28, y - s * 0.28, s * 0.56, s * 0.56),
                          int((t * 240) % 360 * 16), int(260 * 16))
        elif prop in ("curtain", "window", "towel", "quilt"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(238, 226, 208, 220))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.55, y - s * 0.62, s * 1.1, s * 1.2),
                              s * 0.08, s * 0.08)
            p.setPen(QtGui.QPen(QColor(180, 160, 135, 200), max(1, s * 0.04)))
            if prop == "window":
                p.drawLine(x, y - int(s * 0.6), x, y + int(s * 0.55))
                p.drawLine(x - int(s * 0.52), y, x + int(s * 0.52), y)
            else:
                for i in range(3):
                    xx = x - s * 0.35 + i * s * 0.35
                    p.drawLine(QtCore.QPointF(xx, y - s * 0.55),
                               QtCore.QPointF(xx + math.sin(t * 1.5 + i) * s * 0.06,
                                              y + s * 0.55))
        elif prop in ("phone",):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.26, y - s * 0.5, s * 0.52, s * 1.0),
                              s * 0.08, s * 0.08)
            p.setBrush(QColor(170, 220, 255, int(120 + 80 * (0.5 + 0.5 * math.sin(t * 3)))))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.18, y - s * 0.42, s * 0.36, s * 0.7),
                              s * 0.03, s * 0.03)
        elif prop in ("mug", "soy"):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.setBrush(soft)
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.24, y - s * 0.22, s * 0.48, s * 0.55),
                              s * 0.08, s * 0.08)
            p.drawArc(QtCore.QRectF(x + s * 0.18, y - s * 0.04, s * 0.24, s * 0.26), -90 * 16, 180 * 16)
            for i in range(3):
                yy = y - s * 0.35 - i * s * 0.12 + math.sin(t * 1.8 + i) * s * 0.04
                p.setPen(QtGui.QPen(QColor(255, 255, 255, 135), max(1, s * 0.03)))
                p.drawArc(QtCore.QRectF(x - s * 0.10, yy, s * 0.20, s * 0.16), 0, 180 * 16)
        elif prop in ("toothbrush", "pencil", "ruler"):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.08)))
            p.drawLine(QtCore.QPointF(x - s * 0.5, y + s * 0.35),
                       QtCore.QPointF(x + s * 0.35, y - s * 0.4))
            p.setPen(QtGui.QPen(warm, max(1, s * 0.1)))
            p.drawLine(QtCore.QPointF(x + s * 0.2, y - s * 0.28),
                       QtCore.QPointF(x + s * 0.42, y - s * 0.5))
            if prop == "ruler":
                p.setPen(QtGui.QPen(ink, max(1, s * 0.035)))
                for i in range(4):
                    p.drawLine(QtCore.QPointF(x - s * 0.4 + i * s * 0.22, y + s * 0.12),
                               QtCore.QPointF(x - s * 0.4 + i * s * 0.22, y + s * 0.28))
        elif prop in ("water", "rain"):
            p.setPen(Qt.NoPen)
            for i in range(4):
                yy = y - s * 0.35 + ((t * s * 1.8 + i * s * 0.4) % (s * 1.1))
                p.setBrush(QColor(160, 215, 255, 170))
                p.drawEllipse(QtCore.QRectF(x - s * 0.34 + i * s * 0.22, yy, s * 0.12, s * 0.2))
        elif prop in ("mirror", "eye"):
            p.setBrush(QColor(255, 255, 255, 190))
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.drawEllipse(QtCore.QRectF(x - s * 0.45, y - s * 0.28, s * 0.9, s * 0.56))
            p.setBrush(ink)
            blink = 0.65 + 0.35 * abs(math.sin(t * 2.2))
            p.drawEllipse(QtCore.QRectF(x - s * 0.1, y - s * 0.12 * blink, s * 0.2, s * 0.24 * blink))
        elif prop in ("soap", "flower", "heart", "cloud", "star", "feather"):
            if prop == "soap":
                p.setPen(Qt.NoPen)
                for i in range(5):
                    r = s * (0.12 + (i % 3) * 0.06)
                    p.setBrush(QColor(190, 230, 255, 120))
                    p.drawEllipse(QtCore.QRectF(x - s * 0.45 + i * s * 0.2,
                                                y - s * 0.35 + (i % 2) * s * 0.22, r, r))
            elif prop == "heart":
                path = QtGui.QPainterPath()
                path.moveTo(x, y + s * 0.32)
                path.cubicTo(x - s * 0.6, y - s * 0.22, x - s * 0.2, y - s * 0.55, x, y - s * 0.16)
                path.cubicTo(x + s * 0.2, y - s * 0.55, x + s * 0.6, y - s * 0.22, x, y + s * 0.32)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 150, 160, int(170 + 60 * math.sin(t * 2))))
                p.drawPath(path)
            elif prop == "cloud":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(245, 248, 255, 190))
                for i, (dx, dy, r) in enumerate(((-0.3, 0.0, 0.3), (0.0, -0.15, 0.4), (0.32, 0.0, 0.28))):
                    p.drawEllipse(QtCore.QRectF(x + dx * s, y + dy * s, r * s * 2, r * s * 2))
            elif prop == "star":
                pulse = 0.7 + 0.3 * math.sin(t * 2.4)
                pts = [QtCore.QPointF(x + math.cos(a) * s * (0.5 if i % 2 == 0 else 0.2) * pulse,
                                       y + math.sin(a) * s * (0.5 if i % 2 == 0 else 0.2) * pulse)
                       for i, a in enumerate([-math.pi / 2 + k * math.pi / 2.5 for k in range(5)])]
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 235, 170, 230))
                p.drawPolygon(QtGui.QPolygonF(pts))
            elif prop == "feather":
                p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 220), max(1, s * 0.04)))
                p.setBrush(QColor(255, 250, 235, 210))
                p.drawEllipse(QtCore.QRectF(x - s * 0.2, y - s * 0.5, s * 0.4, s * 0.9))
                p.drawLine(QtCore.QPointF(x, y - s * 0.45), QtCore.QPointF(x, y + s * 0.45))
            else:
                p.setPen(Qt.NoPen)
                for i in range(5):
                    a = i * math.pi * 2 / 5 + t * 0.1
                    p.setBrush(QColor(255, 190, 210, 210))
                    p.drawEllipse(QtCore.QRectF(x + math.cos(a) * s * 0.3 - s * 0.16,
                                                y + math.sin(a) * s * 0.3 - s * 0.16, s * 0.32, s * 0.32))
                p.setBrush(warm)
                p.drawEllipse(QtCore.QRectF(x - s * 0.12, y - s * 0.12, s * 0.24, s * 0.24))
        elif prop in ("bowl", "noodle", "rice", "soup", "bun", "egg"):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.setBrush(QColor(255, 250, 236, 225))
            p.drawArc(QtCore.QRectF(x - s * 0.5, y - s * 0.1, s, s * 0.55), 0, 180 * 16)
            p.setBrush(warm if prop in ("noodle", "egg") else soft)
            p.drawEllipse(QtCore.QRectF(x - s * 0.4, y - s * 0.18, s * 0.8, s * 0.24))
            if prop == "noodle":
                p.setPen(QtGui.QPen(QColor(220, 150, 80, 220), max(1, s * 0.035)))
                for i in range(3):
                    p.drawArc(QtCore.QRectF(x - s * 0.3 + i * s * 0.08, y - s * 0.42,
                                            s * 0.3, s * 0.4), 0, 180 * 16)
            elif prop in ("soup",):
                p.setPen(QtGui.QPen(QColor(255, 255, 255, 140), max(1, s * 0.03)))
                for i in range(2):
                    p.drawArc(QtCore.QRectF(x - s * 0.1 + i * s * 0.18, y - s * 0.5,
                                            s * 0.18, s * 0.3), 0, 180 * 16)
            elif prop == "egg":
                p.setBrush(QColor(255, 238, 170, 235))
                p.drawEllipse(QtCore.QRectF(x - s * 0.18, y - s * 0.36, s * 0.36, s * 0.3))
        elif prop in ("paper", "chart"):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.035)))
            p.setBrush(QColor(255, 255, 250, 225))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.42, y - s * 0.5, s * 0.84, s * 1.0),
                              s * 0.03, s * 0.03)
            p.setPen(QtGui.QPen(QColor(150, 150, 145, 200), max(1, s * 0.02)))
            for i in range(4):
                p.drawLine(QtCore.QPointF(x - s * 0.3, y - s * 0.3 + i * s * 0.16),
                           QtCore.QPointF(x + s * 0.3, y - s * 0.3 + i * s * 0.16))
            if prop == "chart":
                p.setPen(QtGui.QPen(QColor(90, 160, 220, 220), max(1, s * 0.04)))
                p.drawLine(QtCore.QPointF(x - s * 0.28, y + s * 0.22),
                           QtCore.QPointF(x - s * 0.05, y - s * 0.02))
                p.drawLine(QtCore.QPointF(x - s * 0.05, y - s * 0.02),
                           QtCore.QPointF(x + s * 0.25, y + s * 0.16))
        elif prop in ("laptop",):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.setBrush(QColor(245, 248, 255, 230))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.42, y - s * 0.45, s * 0.84, s * 0.62),
                              s * 0.04, s * 0.04)
            p.setBrush(QColor(175, 225, 255, 200))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.34, y - s * 0.37, s * 0.68, s * 0.44),
                              s * 0.02, s * 0.02)
            p.setBrush(QColor(220, 220, 220, 220))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.5, y + s * 0.2, s * 1.0, s * 0.1),
                              s * 0.03, s * 0.03)
        elif prop in ("fan",):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(190, 230, 255, 150))
            for i in range(3):
                p.save()
                p.translate(x, y)
                p.rotate(t * 90 + i * 120)
                p.drawEllipse(QtCore.QRectF(-s * 0.12, -s * 0.45, s * 0.24, s * 0.45))
                p.restore()
            p.setBrush(ink)
            p.drawEllipse(QtCore.QRectF(x - s * 0.07, y - s * 0.07, s * 0.14, s * 0.14))
        elif prop in ("pillow",):
            p.setPen(QtGui.QPen(QColor(210, 195, 175, 200), max(1, s * 0.03)))
            p.setBrush(QColor(255, 248, 235, 230))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.55, y - s * 0.25, s * 1.1, s * 0.5),
                              s * 0.18, s * 0.18)
        elif prop in ("river", "wind"):
            p.setPen(QtGui.QPen(QColor(150, 205, 255, 200), max(1, s * 0.05)))
            for i in range(3):
                yy = y + i * s * 0.16
                p.drawArc(QtCore.QRectF(x - s * 0.5, yy - s * 0.1, s, s * 0.25),
                          0, 180 * 16)
        elif prop in ("lamp",):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.setBrush(QColor(255, 245, 210, 230))
            p.drawPolygon(QtGui.QPolygonF([
                QtCore.QPointF(x - s * 0.3, y - s * 0.1),
                QtCore.QPointF(x + s * 0.3, y - s * 0.1),
                QtCore.QPointF(x + s * 0.18, y - s * 0.45),
                QtCore.QPointF(x - s * 0.18, y - s * 0.45)]))
            p.drawLine(QtCore.QPointF(x, y - s * 0.05), QtCore.QPointF(x, y + s * 0.4))
            p.drawLine(QtCore.QPointF(x - s * 0.22, y + s * 0.4),
                       QtCore.QPointF(x + s * 0.22, y + s * 0.4))
        elif prop in ("battery",):
            p.setPen(QtGui.QPen(ink, max(1, s * 0.04)))
            p.setBrush(QColor(255, 255, 255, 210))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.4, y - s * 0.22, s * 0.8, s * 0.44),
                              s * 0.05, s * 0.05)
            p.setBrush(QColor(240, 150, 90, 220))
            p.drawRoundedRect(QtCore.QRectF(x - s * 0.33, y - s * 0.15, s * 0.22, s * 0.3),
                              s * 0.03, s * 0.03)
            p.setBrush(ink)
            p.drawRoundedRect(QtCore.QRectF(x + s * 0.4, y - s * 0.08, s * 0.06, s * 0.16),
                              s * 0.02, s * 0.02)
        elif prop in ("wifi", "signal"):
            p.setPen(QtGui.QPen(QColor(150, 210, 255, 220), max(2, s * 0.07)))
            if prop == "wifi":
                for i, r in enumerate((0.2, 0.34, 0.48)):
                    p.drawArc(QtCore.QRectF(x - s * r, y - s * r * 0.8,
                                            s * r * 2, s * r * 1.6), 40 * 16, 100 * 16)
            else:
                for i, hh in enumerate((0.16, 0.28, 0.4)):
                    p.drawLine(QtCore.QPointF(x - s * 0.25 + i * s * 0.2, y + s * 0.2),
                               QtCore.QPointF(x - s * 0.25 + i * s * 0.2, y + s * 0.2 - s * hh))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(150, 210, 255, 230))
            p.drawEllipse(QtCore.QRectF(x - s * 0.06, y + s * 0.12, s * 0.12, s * 0.12))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 220, 160, 210))
            p.drawEllipse(QtCore.QRectF(x - s * 0.2, y - s * 0.2, s * 0.4, s * 0.4))


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetLifeMixin
