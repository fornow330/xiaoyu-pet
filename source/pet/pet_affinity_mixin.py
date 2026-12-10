# -*- coding: utf-8 -*-
"""PetWindow 的好感、睡眠与分区触摸方法组（mixin）。

从 main.py 拆出；好感存储、睡眠状态与点击区域依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetAffinityMixin:
    def add_affinity(self, n=1):
        self.affinity = max(0, self.affinity + n)
        CFG["affinity"] = self.affinity
        save_cfg(CFG)

    def wake_from_sleep(self, source="tap", quiet=False):
        """从睡眠里被叫醒。深睡时被鼠标/拖拽/语音吵醒会掉 1 点亲密度。"""
        if not self.sleeping:
            return False
        was_deep = self.deep_sleep
        self.sleeping = False
        self.deep_sleep = False
        self.sleep_since = 0.0
        now = time.time()
        self._just_woke_until = now + 6.0
        if source != "dawn" and self._night_auto:
            self._night_hold_until = now + 600
        self._night_auto = False
        if self.face == "sleep":
            self.cur = "idle"
            self.set_face("idle", fade=0.3)
        if source in ("tap", "drag", "voice") and was_deep:
            if now - self._wake_penalty_at > 600:
                self._wake_penalty_at = now
                self.add_affinity(-1)
                if not quiet:
                    self.bubble.show_text("唔…我睡着了，被你吵醒了。（亲密度 -1）",
                                          self.tail_point(), 3200)
            else:
                if not quiet:
                    self.bubble.show_text("唔…又醒了，我再眯一会儿。", self.tail_point(), 2200)
        return True

    def affinity_level(self):
        a = self.affinity
        level = AFFINITY_LEVELS[0][1]
        for need, name in AFFINITY_LEVELS:
            if a >= need:
                level = name
            else:
                break
        return level

    def affinity_next(self):
        """返回（下一级名称，还差多少点）；已满级返回（“”，0）。"""
        for need, name in AFFINITY_LEVELS:
            if self.affinity < need:
                return name, need - self.affinity
        return "", 0

    def affinity_text(self):
        level = self.affinity_level()
        nxt, need = self.affinity_next()
        if nxt:
            return "亲密度 %d · %s（距「%s」还差 %d）" % (
                self.affinity, level, nxt, need)
        return "亲密度 %d · %s（已满级）" % (self.affinity, level)

    def feed(self):
        self.add_affinity(3)
        if self.sleeping:
            self.wake_from_sleep("feed")
        else:
            self.sleeping = False
            self.deep_sleep = False
            self.sleep_since = 0.0
        self.cur = "happy"
        self.set_face("happy", fade=0.2)
        self.pose_until = time.time() + 3.2
        line = prompt_one("feed")
        self.bubble.show_text(line, self.tail_point(), 4000, speak=False)
        if CFG.get("tts_enabled"):
            self.speaker.say(line, interrupt=True)

    def on_pet_head(self):
        """鼠标在她头上揉来揉去：记一次摸头，偶尔冒一句话。"""
        now = time.time()
        if now < getattr(self, "_pet_until", 0.0):
            return
        self._pet_until = now + 1.2
        if now >= getattr(self, "_just_woke_until", 0.0):
            self.add_affinity(1)
        if not self.sleeping:
            self.cur = "happy"
            self.set_face("happy", fade=0.18)
            self.pose_until = now + 1.6
        if random.random() < 0.35:
            self.bubble.show_text(prompt_one("pet_head"), self.tail_point(), 2600)

    def tap_zone(self, pos):
        """按人物真实占位分区：头 / 脸颊 / 翅膀 / 兔子玩偶。

        用当前这一帧的真实 alpha 包围盒，而不是所有姿态的并集：
        走路伸腿、招手抬臂都会把并集拉宽，导致点击点归一化后整体偏移。
        """
        if self.edge_mode or self.domain_on:
            return None
        fb = self._tap_box()
        if fb.isNull() or not fb.contains(pos):
            return None
        rx = (pos.x() - fb.left()) / float(max(1, fb.width()))
        ry = (pos.y() - fb.top()) / float(max(1, fb.height()))

        # 翅膀先判：左右两侧的羽翼，纵向从肩下到腰上
        if 0.12 <= ry < 0.42 and (rx < 0.24 or rx > 0.76):
            return "wing"
        # 脸颊：脸两侧，避开额头和嘴中线
        if 0.15 <= ry < 0.24 and (0.30 <= rx < 0.46 or 0.54 < rx <= 0.70):
            return "cheek"
        # 怀里的兔子：胸前偏中右的位置
        if 0.24 <= ry < 0.46 and 0.44 <= rx <= 0.70:
            return "rabbit"
        # 头顶/额头
        if ry < 0.20:
            return "head"
        return None

    def _tap_box(self):
        """点击分区用的包围盒：优先当前帧，取不到时退回全帧并集。"""
        r = self._drawn_box()
        return r if r is not None else self._figure_box()

    def on_tap(self, pos):
        """点一下触摸区就回一句，不再触发走路/传送。"""
        zone = self.tap_zone(pos)
        if zone is None:
            return False
        # 睡着时点身体必须走 wake_from_sleep，否则会绕过深睡叫醒惩罚和夜间保持逻辑。
        if self.sleeping:
            self.wake_from_sleep("tap")
            return True
        now = time.time()
        if now < self._touch_until.get(zone, 0.0):
            return True
        self._touch_until[zone] = now + 0.9
        if zone == "head":
            self.on_pet_head()
            # 摸头偶尔才说话；单击头顶时补一句，避免“点了没反应”
            if not self.bubble.isVisible() or not self.bubble.text:
                self.bubble.show_text(prompt_one("pet_head"), self.tail_point(), 2400)
            return True
        self.add_affinity(1) if now >= getattr(self, "_just_woke_until", 0.0) else None
        self.sleeping = False
        self.cur = "happy"
        self.set_face("happy", fade=0.18)
        self.pose_until = now + 1.8
        msg = {
            "cheek": "脸颊被戳到了，有点痒～",
            "wing": "翅膀不能乱碰哦，会痒的。",
            "rabbit": "兔子说它也想被摸一摸。",
        }[zone]
        self.bubble.show_text(msg, self.tail_point(), 2800)
        QTimer.singleShot(1900, self._tap_back_idle)
        return True

    def _tap_back_idle(self):
        if self.edge_mode or self.sleeping or self.busy_move or self.dragging:
            return
        if self.cur == "happy":
            self.cur = "idle"
            self.set_face("idle", fade=0.25)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetAffinityMixin
