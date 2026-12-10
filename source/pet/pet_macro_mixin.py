# -*- coding: utf-8 -*-
"""PetWindow 的键鼠宏录制/回放方法组（mixin）。

从 main.py 拆出；控件、脚本库与样式由 build(globals()) 注入。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetMacroMixin:

    def start_macro_record(self):
        if self.macro_rec is not None and self.macro_rec.isRunning():
            return
        if self.macro_player is not None and self.macro_player.isRunning():
            self.bubble.show_text("上一个键鼠脚本还在跑，等它跑完再录。", self.tail_point(), 2600)
            return
        self.macro_rec = macros.MacroRecorder()
        self.macro_rec.done.connect(self._on_macro_recorded)
        self.macro_rec.state.connect(self._on_macro_state)
        self.bubble.show_text("开始录制，按 F10 结束。", self.tail_point(), 3000)
        # 右键菜单关闭后再开钩子，别把“点录制”这一下录进去
        QTimer.singleShot(320, self._begin_macro_record)

    def _begin_macro_record(self):
        if self.macro_rec is not None and not self.macro_rec.isRunning():
            self.macro_rec.start()

    def stop_macro_record(self):
        if self.macro_rec is not None and self.macro_rec.isRunning():
            self.macro_rec.trim_tail(450)
            self.macro_rec.stop()

    def _on_macro_state(self, s):
        if s == "recording":
            self.show_status("正在录制键鼠…按 F10 结束")
        elif s == "limit":
            self.bubble.show_text("录制达到上限，已自动结束。", self.tail_point(), 2600)

    def _on_macro_recorded(self, events):
        self.macro_rec = None
        self.clear_status()
        if not events:
            self.bubble.show_text("没录到操作，这段就不存了。", self.tail_point(), 2600)
            return
        default = "操作_%s" % time.strftime("%m%d_%H%M")
        name, ok = QInputDialog.getText(self, "保存键鼠脚本", "给这段操作起个名字：",
                                        QLineEdit.Normal, default)
        if not ok or not (name or "").strip():
            self.bubble.show_text("这段操作没保存。", self.tail_point(), 2200)
            return
        name = name.strip()
        if self.macros.exists(name):
            r = QMessageBox.question(self, "脚本已存在",
                                     "已经有叫「%s」的脚本，要覆盖吗？" % name,
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                self.bubble.show_text("没有覆盖，换个名字再录一次吧。", self.tail_point(), 2400)
                return
        screen = QApplication.primaryScreen().size()
        saved = self.macros.save(name, events, (screen.width(), screen.height()),
                                 desktop=macros.virtual_screen_rect())
        self.bubble.show_text("「%s」录好了，跟我说“运行%s”就能回放。"
                              % (saved, saved), self.tail_point(), 4200)

    def open_macro_manager(self):
        win = macro_ui.MacroManagerDialog(self)
        win.setStyleSheet(STYLE_SET)
        win.exec_()

    def try_macro_command(self, text):
        """聊天 / 语音里认出脚本名并执行；返回给小羽的回复，没命中返回 None。"""
        name = self.macros.match(text)
        if not name:
            return None
        return self.run_macro(name)

    def run_macro(self, name):
        if self.macro_rec is not None and self.macro_rec.isRunning():
            return "正在录制键鼠操作，等 F10 结束再跑脚本。"
        if self.macro_player is not None and self.macro_player.isRunning():
            return "「%s」还在跑，等它跑完再叫下一个。" % getattr(self, "_macro_running", "")
        real, events, rec_screen, rec_desktop = self.macros.load_meta(name)
        if not events:
            return "没找到「%s」的操作脚本。" % name
        self._macro_running = real
        self.macro_player = macros.MacroPlayer(
            events, (QApplication.primaryScreen().size().width(),
                     QApplication.primaryScreen().size().height()),
            record_screen=rec_screen,
            record_desktop=rec_desktop,
            current_desktop=macros.virtual_screen_rect())
        self.macro_player.done.connect(self._on_macro_done)
        self.macro_player.start()
        self.bubble.show_text("开始运行「%s」，按 F12 可急停。" % real, self.tail_point(), 2600)
        return "好，我来跑「%s」。" % real

    def _on_macro_done(self, ok, msg):
        self.macro_player = None
        self.clear_status()
        if ok:
            self.bubble.show_text("「%s」跑完了。" % getattr(self, "_macro_running", ""),
                                  self.tail_point(), 2200)
        else:
            self.bubble.show_text("「%s」%s。" % (getattr(self, "_macro_running", ""), msg),
                                  self.tail_point(), 2600)

    def stop_macro_play(self):
        if self.macro_player is not None and self.macro_player.isRunning():
            self.macro_player.stop()
            self.bubble.show_text("键鼠回放已停止。", self.tail_point(), 2000)

    def open_macro_dir(self):
        try:
            os.startfile(self.macros.root)
        except Exception:
            self.bubble.show_text("脚本目录打不开：%s" % self.macros.root,
                                  self.tail_point(), 3600)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetMacroMixin
