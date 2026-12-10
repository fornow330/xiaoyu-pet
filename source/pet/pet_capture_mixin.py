# -*- coding: utf-8 -*-
"""PetWindow 的截图批注、剪贴板、换装与主题方法组（mixin）。

从 main.py 拆出；截图窗口、剪贴板与主题依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetCaptureMixin:
    def hotkey_domain(self):
        """Ctrl+L：展开 / 收起领域；开场还没完成时不重复触发。"""
        if getattr(self, "_domain_opening", False):
            return
        if getattr(self, "domain_on", False):
            self.stop_domain(by_key=True)
        else:
            self.start_domain()



    def open_annotator(self):
        """截整屏 → 拖框选区 → 弹出批注画板。"""
        ov = getattr(self, "overlay", None)
        if ov is not None:
            try:
                if ov.isVisible():
                    ov.close()
            except RuntimeError:
                # 上一张遮罩已经随 WA_DeleteOnClose 销毁，Python 包装对象失效
                softlog.log_exception('main.PetWindow.open_annotator@11373', gap=60)
                pass
            if getattr(self, "overlay", None) is ov:
                self.overlay = None
        pm, rect = extras.virtual_desktop()
        if pm.isNull():
            return
        self.overlay = extras.ShotOverlay(pm, rect)
        self.overlay.picked.connect(self._on_shot_picked)
        self.overlay.show()
        self.overlay.setFocus()

    def _on_shot_picked(self, rect, shot):
        if getattr(self, "annot_win", None) is not None:
            self.annot_win.close()
        self.annot_win = extras.AnnotatorWindow(shot, near=rect.topLeft())
        attach_generic_outside_close(self.annot_win)
        self.annot_win.show()
        self.annot_win.raise_()
        self.annot_win.activateWindow()

    # ---- 剪贴板历史
    def _clipboard_sequence(self):
        """Windows 剪贴板序号；取不到就返回 None，退回原来的文本比对。"""
        try:
            import ctypes
            return _valid_clipboard_sequence(
                ctypes.windll.user32.GetClipboardSequenceNumber())
        except Exception:
            return None

    def on_clip_tick(self):
        if (CFG.get("clip_system") or not CFG.get("clip_on", False)
                or not CFG.get("consent_clip", False)):
            return
        # 先读 Windows 的剪贴板序号：没变就不碰 Qt 剪贴板和系统 OpenClipboard。
        # 原来每 0.9 秒都去取一次文本，和输入法/剪贴板工具抢锁，属于纯浪费。
        seq = self._clipboard_sequence()
        if seq is not None and seq == getattr(self, "_clip_seq", None):
            return
        if seq is not None:
            self._clip_seq = seq
        first = not getattr(self, "_clip_ready", True)
        try:
            text = QApplication.clipboard().text()
        except Exception:
            return
        if first:
            # 拿不到剪贴板序号的老系统：第一次只建立文本基线，不推历史。
            self._clip_last = text
            self._clip_ready = True
            return
        if text == self._clip_last:
            return
        self._clip_last = text
        if text and len(text.strip()) >= 2:
            # 手机号/证件号/银行卡/密钥不写进剪贴板历史：这类内容宁可少一条，
            # 也不要留在本地 JSON 里被下一位用电脑的人看到。
            if is_sensitive_text(text):
                log_action("剪贴板监听", "跳过 · 敏感内容",
                           "含手机号/证件号/银行卡/密钥 · 正文不落盘", "quiet", flow="")
                return
            self.clip.push(text)
            log_action("剪贴板监听", "触发 · 复制了新内容",
                       "剪贴板变化 · %d 字（正文不写日志）" % len(text), "ok", flow="")
            if getattr(self, "clip_win", None) is not None and self.clip_win.isVisible():
                self.clip_win.reload()

    def _capture_foreground(self):
        try:
            import ctypes
            self._prev_hwnd = int(ctypes.windll.user32.GetForegroundWindow())
        except Exception:
            self._prev_hwnd = 0

    def _paste_back(self):
        """把剪贴板内容贴回刚才那个窗口：先切回去，再模拟 Ctrl+V。"""
        hwnd = getattr(self, "_prev_hwnd", 0)
        if not hwnd:
            return

        def _do():
            try:
                import ctypes
                user32 = ctypes.windll.user32
                user32.SetForegroundWindow(hwnd)
                time.sleep(0.15)
                VK_CONTROL, VK_V = 0x11, 0x56
                user32.keybd_event(VK_CONTROL, 0, 0, 0)
                user32.keybd_event(VK_V, 0, 0, 0)
                user32.keybd_event(VK_V, 0, 2, 0)
                user32.keybd_event(VK_CONTROL, 0, 2, 0)
            except Exception:
                softlog.log_exception('main.PetWindow._paste_back._do@11442', gap=60)
                pass

        threading.Thread(target=_do, daemon=True).start()

    def _win_v(self):
        """代替用户按 Win+V，唤起系统自带的剪贴板面板（菜单/热键触发后稍等再按）。"""
        def _do():
            try:
                import ctypes
                time.sleep(0.25)          # 等右键菜单 / 桌宠窗口先让出焦点
                u = ctypes.windll.user32
                VK_LWIN, VK_V = 0x5B, 0x56
                u.keybd_event(VK_LWIN, 0, 0, 0)
                u.keybd_event(VK_V, 0, 0, 0)
                time.sleep(0.05)
                u.keybd_event(VK_V, 0, 2, 0)
                u.keybd_event(VK_LWIN, 0, 2, 0)
            except Exception:
                softlog.log_exception('main.PetWindow._win_v._do@11460', gap=60)
                pass

        threading.Thread(target=_do, daemon=True).start()

    def open_clipboard(self):
        if CFG.get("clip_system"):
            self._win_v()
            return
        self._capture_foreground()
        if self.clip_win is None:
            self.clip_win = extras.ClipboardDialog(self, self.clip, self._paste_back)
        self.clip_win.reload()
        attach_generic_outside_close(self.clip_win, self)
        self.clip_win.show()
        self.clip_win.raise_()
        self.clip_win.activateWindow()

    # ---- 换装
    def open_outfit(self):
        if self.outfit_win is None:
            self.outfit_win = extras.OutfitDialog(self, self.scale_h)
        self.outfit_win.mark(self.theme)
        attach_generic_outside_close(self.outfit_win, self)
        self.outfit_win.show()
        self.outfit_win.raise_()
        self.outfit_win.activateWindow()

    def set_theme(self, key):
        self.theme = key if key in extras.THEME_KEYS else "default"
        CFG["theme"] = self.theme
        self._tint_cache.clear()
        save_cfg(CFG)
        self.update()

    def toggle_q_mode(self):
        if not self.sprites.q_frames:
            self.bubble.show_text("Q 版素材还没生成呢。", self.tail_point(), 3000)
            return
        on = not self.sprites.q_mode
        self.sprites.set_q_mode(on)
        CFG["q_mode"] = on
        save_cfg(CFG)
        # 同一脸名/尺寸下 Q 版和原版像素不同，旧合成层不能复用
        self._person_cache.clear()
        self._drawn_box_cache.clear()
        self._tint_cache.clear()
        # 正在贴边时换造型：窗口宽高要按新素材重新算，否则 Q 版会被裁切
        if self.edge_mode == "cling" and self.edge_side in ("left", "right"):
            self.enter_cling(self.edge_side, quiet=True)
        # 换一套帧后强制重算遮罩；脸名沿用，避免睡觉/招手状态被重置
        was = self.face if self.face in self.sprites._frame_set() else "idle"
        self.face = "__q__"
        self.set_face(was, fade=0.0)
        self.build_menu()
        self.bubble.show_text("换成 Q 版啦。" if on else "换回原来的样子。",
                              self.tail_point(), 2600)

    # ---- 亲密度


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetCaptureMixin
