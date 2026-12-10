# -*- coding: utf-8 -*-
"""PetWindow 的拖拽、点击与缩放方法组（mixin）。

从 main.py 拆出；鼠标事件、位置保存与边缘状态依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetDragMixin:
    def _dropped_paths(self, ev):
        try:
            urls = ev.mimeData().urls()
        except Exception:
            return []
        out = []
        for u in urls:
            try:
                if u.isLocalFile():
                    path = u.toLocalFile()
                    if path:
                        out.append(path)
            except Exception:
                softlog.log_exception('main.PetWindow._dropped_paths@10479', gap=60)
                pass
        return out

    def dragEnterEvent(self, ev):
        if self._dropped_paths(ev):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        if self._dropped_paths(ev):
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = self._dropped_paths(ev)
        if not paths:
            ev.ignore()
            return
        ev.acceptProposedAction()
        path = paths[0]
        if not os.path.exists(path):
            self.bubble.show_text("这个文件不在了，可能被移走了", self.tail_point(), 3000)
            return
        try:
            os.startfile(path)
        except Exception as e:
            self.bubble.show_text("打不开这个文件：" + str(e)[:50], self.tail_point(), 3500)
            return
        if len(paths) > 1:
            msg = "打开了 %s；另外 %d 个没动，怕一次开太多" % (
                os.path.basename(path.rstrip("\\/")) or path, len(paths) - 1)
        else:
            msg = "打开啦：%s" % (os.path.basename(path.rstrip("\\/")) or path)
        self.bubble.show_text(msg, self.tail_point(), 3000)

    # ---- 拖拽
    def mousePressEvent(self, ev):
        try:
            self.power_touch("点她")
        except Exception:
            _ = None
        if ev.button() == Qt.LeftButton:
            if self.edge_mode:
                self._detach_edge()     # 抓着探头/羽毛拖动时先恢复整身，不然拖走还是一颗头
            self.dragging = True
            self.drag_off = ev.globalPos() - self.pos()
            self.press_pos = ev.globalPos()
            self.press_local = ev.pos()
            self.idle_since = time.time()
            if self.sleeping:
                self.wake_from_sleep("tap")
            else:
                self.sleeping = False
                self.deep_sleep = False
            if self.face == "sleep":
                self.cur = "idle"
                self.set_face("idle", fade=0.3)
            ev.accept()
        elif ev.button() == Qt.RightButton:
            self.build_menu()          # 每次右键重建，菜单文案跟着语音陪聊状态变
            self.menu.exec_(ev.globalPos())
            ev.accept()

    def mouseMoveEvent(self, ev):
        if self.dragging:
            p = ev.globalPos() - self.drag_off
            self.move(*self._clamp_pos(p.x(), p.y(), tight=True))   # 拖拽按当前轮廓贴边，不留透明边距
            ev.accept()

    def _detach_edge(self):
        """离开贴边/探头/羽毛形态，原地恢复成整身站姿（拖动之前调用）。"""
        self.stop_wing_fall()
        cx = self.x() + self.width() // 2
        cy = self.y() + self.height() - 10
        self.edge_mode = None
        self.flip = False
        self.cur = "idle"
        w, h = self.sprites.window_size(self.scale_h)
        self.resize(w, h)
        self.move(int(cx - w // 2), int(cy - h + 10))
        self.set_face("idle", fade=0.25)
        self._apply_mask()
        self.update()

    def mouseReleaseEvent(self, ev):
        if self.dragging:
            self.dragging = False
            moved = (ev.globalPos() - getattr(self, "press_pos", ev.globalPos())).manhattanLength()
            self.save_pos()
            self.idle_since = time.time()
            if moved < 10:
                # 只是点了一下，不是拖拽 —— 用按下时的位置判区，
                # 避免手抖几像素后落点滑出脸颊/翅膀/兔子区，误触发“动一动”
                local = getattr(self, "press_local", ev.pos())
                if not self.on_tap(local):
                    self.do_something()
            else:
                self.check_edge()
            self._flush_reflow()
            ev.accept()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            # 双击开关聊天框：开着就收起来，关着就弹出来
            if self.chat.isVisible():
                self.chat.hide()
            else:
                self.open_chat()

    def wheelEvent(self, ev):
        """鼠标停在桌宠上滚轮缩放；最大放到立绘原始尺寸，再往上会糊。"""
        try:
            self.power_touch("滚轮")
        except Exception:
            _ = None
        delta = 120 if ev.angleDelta().y() > 0 else -120
        self.zoom_by(delta)
        ev.accept()

    def zoom_by(self, delta):
        g = geo_at(QtGui.QCursor.pos())
        k = self.sprites.char_h / float(self.sprites.canvas_h)
        screen_max = int(math.floor(g.height() * k))
        max_h = int(min(self.sprites.char_h, screen_max))
        step = 18 if delta > 0 else -18
        new_h = max(_num(CFG.get("scale_min"), 80, lo=10, hi=900), min(max_h, self.scale_h + step))
        if new_h == self.scale_h:
            return
        old_x, old_bottom, old_w = self.x(), self.y() + self.height(), self.width()
        self.scale_h = new_h
        CFG["height"] = new_h
        w, h = self.sprites.window_size(new_h)
        self.resize(w, h)
        self._apply_mask()
        nx = old_x - (w - old_w) // 2
        self.move(*self._clamp_pos(nx, old_bottom - h))
        self.save_pos()
        self.update()

    def save_pos(self):
        CFG["x"], CFG["y"] = self.x(), self.y()
        CFG["height"] = self.scale_h
        try:
            scr = screen_at(self.frameGeometry().center())
            g = scr.availableGeometry()
            profiles = CFG.get("pos_profiles")
            if not isinstance(profiles, dict):
                profiles = {}
            profiles[screen_profile_key(scr)] = {
                "rx": int(self.x()) - int(g.left()),
                "ry": int(self.y()) - int(g.top()),
                "height": int(self.scale_h),
                "screen_w": int(g.width()),
                "screen_h": int(g.height()),
            }
            # 只留最近 8 块屏，换过很多显示器也不会把配置撑大。
            if len(profiles) > 8:
                for k in list(profiles)[:-8]:
                    profiles.pop(k, None)
            CFG["pos_profiles"] = profiles
        except Exception:
            softlog.log_exception('main.PetWindow.save_pos@10632', gap=60)
            pass
        save_cfg(CFG)

    def reset_position(self):
        # 先退出贴边/探头/羽毛形态：否则只是把“一片羽毛”挪到右下角，人还是看不见。
        if getattr(self, "edge_mode", None) is not None:
            try:
                self._detach_edge()
            except Exception:
                softlog.log_exception('main.PetWindow.reset_position@10641', gap=60)
                pass
        # 和启动落位同一套 Qt 逻辑坐标；g.right()/bottom() 与 self.width()/height()
        # 可直接相减，不要再经过任何物理像素换算。
        g = geo_at(QtGui.QCursor.pos())
        self.move(g.right() - self.width() - 60, g.bottom() - self.height() - 6)
        self.save_pos()


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetDragMixin
