# -*- coding: utf-8 -*-
"""PetWindow 的走动、移动与瞬移方法组（mixin）。

从 main.py 拆出；动画曲线与窗口几何依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetMotionMixin:
    def walk_random(self, kind):
        g = geo_at(QPoint(self.x() + self.width() // 2, self.y() + self.height() // 2))
        cur = self.x() + self.width() // 2
        lo_x = g.left() + 40
        hi_x = max(lo_x, g.right() - self.width() - 40)
        if kind == "teleport":
            # 传送要“远”：直接送到屏幕另一侧的靠边区域，至少跨过大半屏
            mid = g.left() + g.width() // 2
            if cur < mid:
                target = random.randint(g.right() - int(g.width() * 0.28),
                                        g.right() - int(g.width() * 0.08))
            else:
                target = random.randint(g.left() + int(g.width() * 0.08),
                                        g.left() + int(g.width() * 0.28))
            target_x = target - self.width() // 2
        else:
            # 走路/跳跃/飞：距离按“当前人物高度”算，不再用屏幕固定像素。
            # 走是小碎步；跳和飞按身高放大，个子越大跳/飞得越远。
            if kind == "jump":
                span = min(720, max(140, int(self.scale_h * 0.85)))
                low = max(90, span // 2)
            elif kind == "fly":
                span = min(820, max(160, int(self.scale_h * 1.05)))
                low = max(90, span // 2)
            else:
                span = min(300, max(90, int(self.scale_h * 0.55)))
                low = max(55, span // 3)
            dist = random.randint(low, span)
            target = cur + random.choice((-1, 1)) * dist
            target_x = target - self.width() // 2
        target_x = max(lo_x, min(hi_x, target_x))
        target_y = min(self.y(), g.bottom() - self.height() - 2)
        self.move_to(QPoint(target_x, target_y), kind)

    def do_something(self):
        """左键点一下 = 动一动：走 / 跳 / 飞 / 传送四种随机来一种。"""
        if self.edge_mode:
            self.leave_edge()
            return
        if self.busy_move or self.dragging:
            return
        kind = random.choice(["walk", "walk", "jump", "fly", "teleport"])
        self.walk_random(kind)

    def move_to(self, target: QPoint, kind="walk"):
        if self.busy_move:
            return
        self.busy_move = True
        self.sleeping = False
        start = QPoint(self.x(), self.y())
        dist = abs(target.x() - start.x())
        if kind == "teleport":
            self.do_teleport(target)
            return
        dur = {"walk": 420 + dist * 1.9, "jump": 520 + dist * 1.6, "fly": 700 + dist * 2.0}[kind]
        # 走路：一步约身高 10%（16px 起），每步 190ms —— 比原来慢、步幅小，
        # 走起来是小碎步；走多远、迈几步仍然绑死，不会脚底打滑。
        self._stride = max(16.0, 0.10 * self.scale_h)
        if kind == "walk":
            steps = max(1.0, dist / self._stride)
            dur = min(4000, max(720, steps * 190.0))
        dur = int(min(4000, max(380, dur)))
        self._dir = 1 if target.x() > start.x() else -1
        self._kind = kind
        self._frames = {"walk": ["walk_a", "walk_b"], "jump": ["idle", "happy"],
                        "fly": ["wave", "happy"]}[kind]
        self._fidx = 0
        # 侧身走两帧的原图人物是朝右的：向右走不翻，向左走整幅水平翻转
        self.flip = (kind == "walk" and self._dir < 0)
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(dur)
        anim.setEasingCurve(QEasingCurve.InOutQuad if kind != "jump" else QEasingCurve.Linear)
        anim.valueChanged.connect(self._on_move_value)
        anim.finished.connect(self._on_move_end)
        self._start = start
        self._target = target
        self._anim = anim
        anim.start()
        self.set_face(self._frames[0], fade=0.18)

    def _on_move_value(self, t):
        s, e = self._start, self._target
        x = s.x() + (e.x() - s.x()) * t
        y = s.y() + (e.y() - s.y()) * t
        walk_phase = 0.0
        if self._kind == "jump":
            y -= math.sin(math.pi * min(1, max(0, t))) * (70 + abs(e.x() - s.x()) * 0.15)
        elif self._kind == "fly":
            y -= math.sin(math.pi * min(1, max(0, t))) * (90 + abs(e.x() - s.x()) * 0.1)
            x += math.sin(t * math.pi * 3) * 12 * (1 - t)
        elif self._kind == "walk":
            # 脚步上下起伏直接由"走了多少步"驱动：迈一步、颠一下，和位移严格同步
            walk_phase = abs(x - s.x()) / max(1.0, getattr(self, "_stride", 24.0))
            y -= abs(math.sin(math.pi * walk_phase)) * max(2.0, 6.0 * self.scale_h / 480.0)
        self.move(int(x), int(y))
        if self._kind == "walk":
            idx = int(walk_phase) % len(self._frames)
        else:
            idx = int(t * 8) % len(self._frames)
        if idx != self._fidx and self.face != self._frames[idx]:
            self._fidx = idx
            self.set_face(self._frames[idx])

    def _on_move_end(self):
        self.busy_move = False
        self.flip = False
        self.cur = "idle"
        self.set_face("idle", fade=0.2)
        self.idle_since = time.time()
        self.save_pos()
        self.check_edge()
        self._flush_reflow()

    def do_teleport(self, target):
        self.set_face("happy", 0.15)
        self.bubble.show_text(prompt_one("teleport"), self.tail_point(), 900)
        anim = QVariantAnimation(self)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setDuration(220)
        anim.valueChanged.connect(lambda v: self.setWindowOpacity(max(0.05, v)))
        anim.finished.connect(lambda: self._teleport_jump(target))
        self._tp = anim
        anim.start()

    def _teleport_jump(self, target):
        self.move(target)
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(260)
        anim.valueChanged.connect(lambda v: self.setWindowOpacity(max(0.05, v)))
        anim.finished.connect(self._on_move_end)
        self._tp2 = anim
        anim.start()

    # ---- 把文件/文件夹拖到小羽身上，直接用默认程序打开


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetMotionMixin
