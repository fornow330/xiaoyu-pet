# -*- coding: utf-8 -*-
"""右键菜单与托盘菜单：从 PetWindow 抽出的纯界面构建代码。"""

from __future__ import annotations

import time


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)

    # 菜单每次右键都会重建；表情包目录和费用统计不用每次都扫盘/算一遍。
    _menu_cache = {}

    def cached(key, ttl, fn):
        now = time.time()
        hit = _menu_cache.get(key)
        if hit is not None and now - hit[0] < ttl:
            return hit[1]
        try:
            val = fn()
        except Exception:
            val = hit[1] if hit is not None else 0
        _menu_cache[key] = (now, val)
        return val

    def build_menu(self):
        self.menu = QMenu()
        self.menu.setStyleSheet(STYLE_MENU)
        self.act_autostart = None

        def add(menu, text, slot=None):
            a = menu.addAction(text)
            if slot:
                def run_slot(_=False, _text=text, _slot=slot):
                    begin_flow("menu", 15)
                    self._log_trigger = "菜单 · " + _text
                    try:
                        _slot()
                        log_action("菜单", "点击 · 完成",
                                   "菜单项=“%s”" % _text, "ok")
                    except Exception as e:
                        log_action("菜单", "点击 · 失败",
                                   "菜单项=“%s” · %s %s" % (_text, type(e).__name__,
                                                           str(e)[:80]), "failed")
                        raise
                    finally:
                        self._log_trigger = "内部"
                a.triggered.connect(run_slot)
            if text in ("取消开机自启", "开机自启"):
                self.act_autostart = a
            return a

        add(self.menu, "跟我聊天", self.open_chat)
        add(self.menu, "语音陪聊（未开启）" if not self.voice_on else "结束语音陪聊（正在听）",
            self.toggle_voice_chat)
        add(self.menu, "语音唤醒（开）" if self.wake_on else "语音唤醒（关）", self.toggle_wake)
        add(self.menu, "快捷控制（音量/亮度/专注/场景）", self.open_quick_panel)
        if self.focus_on:
            add(self.menu, "结束专注（剩 %s）" % self.focus_left_text(), self.toggle_focus)
        self.menu.addSeparator()

        sub = self.menu.addMenu("陪伴互动")
        add(sub, "动一动（走/跳/飞/传送）", self.do_something)
        add(sub, "睡会儿 / 叫醒", self.toggle_sleep)
        add(sub, "喂她吃东西", self.feed)
        add(sub, "发张表情包", self.send_sticker_manual)
        add(sub, "表情包管理（%d 张）" % cached("stickers", 10.0, lambda: len(sticker_files())),
            self.open_stickers)

        sub = self.menu.addMenu("外观与资产")
        add(sub, "换装（当前：%s）" % extras.THEMES[extras.theme_index(self.theme)][0],
            self.open_outfit)
        add(sub, "角色资产工坊", self.open_workshop)
        add(sub, "Q版造型（%s）" % ("开" if self.sprites.q_mode else "关"), self.toggle_q_mode)
        add(sub, "按住 Ctrl 让一让（%s）" % ("开" if CFG.get("peek_on", True) else "关"),
            self.toggle_peek)
        add(sub, "密码场景闭眼（%s）" % ("开" if CFG.get("privacy_on", True) else "关"),
            self.toggle_privacy_guard)

        sub = self.menu.addMenu("记录与记忆")
        add(sub, "任务与成果", self.open_tasks)
        add(sub, "专属记忆库", self.open_memory)
        add(sub, "记忆日记（近 7 天）", self.open_diary)
        add(sub, "私教 · 学习计划", self.open_tutor)
        add(sub, "体检与日志（日志 / 自检 / 诊断）", self.open_health_log)

        sub = self.menu.addMenu("接口与直播")
        mcp_info = self.mcp_info() if hasattr(self, "mcp_info") else {"on": False}
        add(sub, "MCP 本机服务（%s）" % (
            ("开 · %d 端口" % mcp_info.get("port", 0)) if mcp_info.get("on") else "关"),
            self.toggle_mcp)
        live_info = self.live_info() if hasattr(self, "live_info") else {"on": False}
        act_live = sub.addAction("直播叠加（OBS）（%s）" % ("开" if live_info.get("on") else "关"))
        act_live.setToolTip("在 OBS 里加「浏览器」源，地址填本机 /obs 链接；只播她，不播桌面")
        act_live.triggered.connect(self.toggle_live)
        if hasattr(self, "doubao_status_text"):
            add(sub, "连接豆包（%s）" % self.doubao_status_text(), self.connect_doubao)
        add(sub, "空闲 0 帧省电（%s）" % ("开" if CFG.get("power_save", True) else "关"),
            self.toggle_power_save)
        if mcp_info.get("on") or live_info.get("on"):
            a_addr = sub.addAction("复制接口地址")
            a_addr.triggered.connect(self.copy_service_urls)

        sub = self.menu.addMenu("效率工具")
        add(sub, "备忘便签", self.open_notes)
        add(sub, "电脑状态播报 + 清理内存", self.announce_system_status)
        add(sub, "截图批注（Ctrl+Shift+A）", self.open_annotator)
        add(sub, "粘贴板（系统 Win+V）" if CFG.get("clip_system")
            else "剪贴板历史（%d 条）" % len(self.clip.items), self.open_clipboard)
        macro = sub.addMenu("键鼠脚本")
        if self.macro_rec is not None and self.macro_rec.isRunning():
            macro.addAction("结束录制（按 F10）", self.stop_macro_record)
        else:
            macro.addAction("录制键鼠操作（F10 结束）", self.start_macro_record)
        if self.macro_player is not None and self.macro_player.isRunning():
            macro.addAction("停止键鼠回放", self.stop_macro_play)
        macro.addSeparator()
        names = self.macros.names()
        if names:
            add(macro, "运行最近脚本（%s）" % names[0],
                lambda n=names[0]: self.run_macro(n))
        else:
            a0 = macro.addAction("还没有脚本，先录制一段")
            a0.setEnabled(False)
        add(macro, "管理脚本…", self.open_macro_manager)
        macro.addAction("打开脚本文件夹", self.open_macro_dir)

        folders = sub.addMenu("常用文件夹")
        for folder_name in ("桌面", "下载", "文档", "图片", "回收站"):
            a = folders.addAction(folder_name)
            a.triggered.connect(lambda _=False, n=folder_name: self.open_folder_quick(n))

        remind = sub.addMenu("定时提醒")
        for mins in (5, 15, 30):
            a = remind.addAction("%d 分钟后提醒" % mins)
            a.triggered.connect(lambda _=False, m=mins: self.add_quick_reminder(m))
        remind.addSeparator()
        remind.addAction("自定义提醒…").triggered.connect(self.ask_reminder)

        sub.addSeparator()
        add(sub, "万能链接解析", self.open_link_parse)
        add(sub, "API 费用（今日 %d 次）" % int(
            (cached("cost", 20.0, cost_stats).get("today") or {}).get("req", 0) or 0),
            self.open_cost)
        add(sub, "聊天助手（读 QQ/微信）", self.open_qq_tools)
        add(sub, "玩点游戏", self.open_game_site)

        self.menu.addSeparator()
        add(self.menu, "设置", self.open_settings)
        add(self.menu, "重置位置", self.reset_position)
        self.menu.addSeparator()
        add(self.menu, "隐藏到托盘", self.hide)
        add(self.menu, "取消开机自启" if self.autostart_on() else "开机自启",
            self.toggle_autostart)
        add(self.menu, "关于（v%s）" % VERSION, self.show_about)
        add(self.menu, "退出", self.quit)

    def build_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(PET_NAME + " 在桌面上 · v" + VERSION)
        tm = QMenu()
        tm.setStyleSheet(self.menu.styleSheet() if self.menu is not None else STYLE_MENU)
        a1 = tm.addAction("打开聊天")
        a1.triggered.connect(self.open_chat)
        a1b = tm.addAction("语音陪聊")
        a1b.triggered.connect(self.toggle_voice_chat)
        a1c = tm.addAction("快捷控制")
        a1c.triggered.connect(self.open_quick_panel)
        self.act_fix_hotkey = tm.addAction("一键修复热键冲突")
        self.act_fix_hotkey.triggered.connect(self.fix_hotkey_conflicts)
        a_diag = tm.addAction("体检与日志")
        a_diag.triggered.connect(self.open_health_log)
        a2 = tm.addAction("显示 / 隐藏")
        a2.triggered.connect(self.toggle_visible)
        a3 = tm.addAction("设置")
        a3.triggered.connect(self.open_settings)
        tm.addSeparator()
        a5 = tm.addAction("关于 v" + VERSION)
        a5.triggered.connect(self.show_about)
        a4 = tm.addAction("退出")
        a4.triggered.connect(self.quit)
        self.tray.setContextMenu(tm)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.show()

    return build_menu, build_tray
