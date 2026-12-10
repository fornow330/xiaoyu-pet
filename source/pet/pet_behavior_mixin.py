# -*- coding: utf-8 -*-
"""PetWindow 的呼吸、眨眼与状态切换方法组（mixin）。

从 main.py 拆出；动画状态与计时依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetBehaviorMixin:
    def update_look(self):
        if self.edge_mode or self.sleeping or self.busy_move or self.face == "sleep":
            return
        if self.face in ("blink_closed", "hands_eyes"):
            return
        # 密码场景里她捂着眼，眼神跟随不能把遮眼的手顶掉
        if getattr(self, "_secret_mode", False):
            return
        # MCP 让她演的姿势还在台上，眼神别抢戏
        if getattr(self, "_face_hold_until", 0.0) > time.time():
            return
        if self.cur != "idle":
            return          # 正在踮脚/换脚/招手，别被眼神抢走
        pos = QtGui.QCursor.pos()
        # 鼠标不在任何屏幕上（远程桌面断开/切屏瞬间）就暂停追踪
        if QApplication.screenAt(pos) is None:
            return
        if pos != self.mouse_last:
            self.mouse_last = pos
            self.mouse_last_move = time.time()
        # 鼠标活跃时跟随主循环每帧判断；停下 2 秒后降到约 5.5fps
        self._eye_gap = 0.09 if time.time() - self.mouse_last_move < 2.0 else 0.18
        head = self.head_center()
        dx = pos.x() - head.x()
        dy = pos.y() - head.y()
        # 摸头：鼠标在她脑袋上蹭来蹭去，就算摸了一下。
        # 右键菜单打开时滚轮/移菜单不算摸头，否则菜单一滚就冒“好舒服”。
        popup = QApplication.activePopupWidget()
        menu_open = popup is not None and isinstance(popup, QMenu)
        if abs(dx) < max(40, 52 * (self.scale_h / 480.0)) and abs(dy) < 46 \
                and not self.dragging and not menu_open \
                and time.time() - self.mouse_last_move < 1.4:
            if (pos - self._pet_last).manhattanLength() >= 12:
                self._pet_last = pos
                self.on_pet_head()
        else:
            self._pet_last = pos
        if time.time() - self.mouse_last_move > 1.4:
            self.set_face("idle", rebuild_mask=False)
            return
        # 3px 死区：轻微抖动不切换眼神，避免每秒十几次 set_face
        if (pos - self._eye_probe_pos).manhattanLength() < 3:
            return
        self._eye_probe_pos = QPoint(pos)
        k = self.scale_h / 480.0
        face = "idle"
        if abs(dx) > max(60, 90 * k):
            face = "eye_right" if dx > 0 else "eye_left"
        elif abs(dy) > max(70, 100 * k):
            face = "eye_down" if dy > 0 else "eye_up"
        self.set_face(face, rebuild_mask=False)

    def maybe_change_pose(self):
        if not self.isVisible():
            return
        if self.edge_mode or self.sleeping or self.busy_move or self.dragging:
            return
        if getattr(self, "_secret_mode", False):
            return          # 捂眼期间不换姿势，免得把遮眼的手换掉
        if getattr(self, "_face_hold_until", 0.0) > time.time():
            return          # MCP 动作演到一半，别换姿势
        if self._life_scene is not None:
            return
        if time.time() < self.pose_until:
            return
        if self.cur != "idle":
            # 上一段姿态到点了，过渡回站立
            self.cur = "idle"
            self.flip = False
            self.set_face("idle", fade=0.26)
            self.pose_until = time.time() + 2.0
            return
        # 站立状态下定时换一个姿势；开心/睡觉/走路时不会被这里打断
        pose = random.choice(["pose_tiptoe", "pose_shift"])
        hold = random.uniform(4.5, 11.0)
        self.cur = pose
        self.set_face(pose, fade=0.26)
        self.pose_until = time.time() + hold

    def auto_night_sleep(self):
        """23:00–05:00 自动睡；05:00 后自动醒。用户叫醒后 10 分钟内不反复压回去。"""
        now = time.time()
        hour = time.localtime(now).tm_hour
        night = hour >= 23 or hour < 5
        if night:
            if (self.sleeping or self.busy_move or self.dragging
                    or getattr(self, "focus_on", False) or self.domain_on):
                return False
            if now < getattr(self, "_night_hold_until", 0.0):
                return False
            if self.edge_mode:
                self.leave_edge()
            self.sleeping = True
            self.deep_sleep = True
            self.sleep_since = now
            self._night_auto = True
            self.cur = "sleep"
            self.set_face("sleep", fade=0.55)
            self.bubble.show_text("很晚啦，我先睡，晚安～", self.tail_point(), 3000)
            return True
        if (self.sleeping and self._night_auto and 5 <= hour < 12):
            self._night_auto = False
            self.wake_from_sleep("dawn", quiet=True)
            self.idle_since = now
            self.bubble.show_text("天亮啦，我醒啦", self.tail_point(), 2400)
            return True
        return False

    def on_idle_check(self):
        now = time.time()
        idle = now - self.idle_since
        hidden_for = now - getattr(self, "_hidden_since", 0.0)
        last_trim = getattr(self, "_last_pix_trim", 0.0)
        if (now - last_trim > 1800
                and ((not self.isVisible() and hidden_for > 120)
                     or (self.sleeping and idle > 600))):
            self.trim_visual_caches("隐藏" if not self.isVisible() else "睡眠")
        if self.auto_night_sleep():
            return
        if idle > 90 and not self.sleeping and not self.busy_move and CFG.get("roam"):
            if random.random() < 0.3:
                self.walk_random(random.choice(["walk", "walk", "jump", "fly"]))

    # ---- 带动作的移动


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetBehaviorMixin
