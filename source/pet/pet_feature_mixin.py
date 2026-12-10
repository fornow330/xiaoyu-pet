# -*- coding: utf-8 -*-
"""PetWindow 的功能窗口入口方法组（mixin）。

从 main.py 拆出；各类对话框、日志与行为依赖由 build(globals()) 注入。
"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetFeatureMixin:
    def open_memory(self):
        if self.memory_win is not None:
            self.memory_win.close()
            self.memory_win.deleteLater()
        self.memory_win = MemoryDialog(self)
        self.memory_win.show()
        self.memory_win.raise_()
        self.memory_win.activateWindow()

    def open_tutor(self):
        if self.tutor_win is not None:
            try:
                self.tutor_win.close()
                self.tutor_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_tutor@8319', gap=60)
                pass
        self.tutor_win = TutorDialog(self)
        self.tutor_win.show()
        self.tutor_win.raise_()
        self.tutor_win.activateWindow()

    def open_scenes(self):
        if self.scene_win is not None:
            try:
                self.scene_win.close()
                self.scene_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_scenes@8331', gap=60)
                pass
        self.scene_win = SceneDialog(self)
        self.scene_win.show()
        self.scene_win.raise_()
        self.scene_win.activateWindow()

    def open_quick_panel(self):
        if self.quick_win is not None:
            try:
                self.quick_win.close()
                self.quick_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_quick_panel@8343', gap=60)
                pass
        self.quick_win = QuickPanelDialog(self)
        self.quick_win.show()
        self.quick_win.raise_()
        self.quick_win.activateWindow()

    def open_notes(self):
        if self.notes_win is not None:
            try:
                self.notes_win.close()
                self.notes_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_notes@8355', gap=60)
                pass
        self.notes_win = NotesDialog(self)
        self.notes_win.show()
        self.notes_win.raise_()
        self.notes_win.activateWindow()


    def open_tasks(self):
        if self.task_win is not None:
            try:
                self.task_win.close()
                self.task_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_tasks@8753', gap=60)
                pass
        self.task_win = TaskCenterDialog(self)
        self.task_win.show()
        self.task_win.raise_()
        self.task_win.activateWindow()

    def open_workshop(self):
        if self.shop_win is not None:
            try:
                self.shop_win.close()
                self.shop_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_workshop@8765', gap=60)
                pass
        self.shop_win = AssetWorkshopDialog(self)
        self.shop_win.show()
        self.shop_win.raise_()
        self.shop_win.activateWindow()

    def open_diary(self):
        if self.diary_win is not None:
            try:
                self.diary_win.close()
                self.diary_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_diary@8777', gap=60)
                pass
        log_action("记忆日记", "打开 · 近 7 天", "共 %d 天有记录" % len(diary_days(7)), "ok")
        self.diary_win = DiaryDialog(self)
        self.diary_win.show()
        self.diary_win.raise_()
        self.diary_win.activateWindow()

    def open_link_parse(self):
        if self.link_win is not None:
            try:
                self.link_win.close()
                self.link_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_link_parse@8790', gap=60)
                pass
        log_action("链接解析", "打开 · 解析窗口", "", "ok")
        self.link_win = LinkDialog(self)
        self.link_win.show()
        self.link_win.raise_()
        self.link_win.activateWindow()

    def open_cost(self):
        if self.cost_win is not None:
            try:
                self.cost_win.close()
                self.cost_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_cost@8803', gap=60)
                pass
        log_action("费用", "打开 · 费用窗口", cost_text().replace("\n", " · ")[:150], "ok")
        self.cost_win = CostDialog(self)
        self.cost_win.show()
        self.cost_win.raise_()
        self.cost_win.activateWindow()

    def open_stickers(self):
        if self.sticker_win is not None:
            try:
                self.sticker_win.close()
                self.sticker_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_stickers@8816', gap=60)
                pass
        log_action("表情包", "打开 · 管理窗口", "现有 %d 张" % len(sticker_files()), "ok")
        self.sticker_win = StickerDialog(self)
        self.sticker_win.show()
        self.sticker_win.raise_()
        self.sticker_win.activateWindow()

    def open_qq_tools(self):
        if self.qq_win is not None:
            try:
                self.qq_win.close()
                self.qq_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.open_qq_tools@8829', gap=60)
                pass
        log_action("聊天助手", "打开 · 聊天助手", "Jev 式：先判断再给候选，只填入不发送", "ok")
        self.qq_win = ChatAssistantDialog(self)
        self.qq_win.show()
        self.qq_win.raise_()
        self.qq_win.activateWindow()

    def open_game_site(self):
        """用系统默认浏览器打开小游戏站。"""
        url = "https://fornow330.github.io/"
        log_action("游戏", "打开游戏站", url, "ok")
        try:
            webbrowser.open(url, new=2)
        except Exception:
            try:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))
            except Exception:
                self.bubble.show_text("浏览器没打开，地址是 %s" % url,
                                      self.tail_point(), 3200)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetFeatureMixin
