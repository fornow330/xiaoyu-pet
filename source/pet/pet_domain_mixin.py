# -*- coding: utf-8 -*-
"""PetWindow 的桌面领域与开发委托方法组（mixin）。

从 main.py 拆出；领域控制、开发工具与委托回调依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetDomainMixin:
    def _maybe_auto_domain(self, idle=None):
        """无操作达到设定分钟数时，自动展开领域；0=不自动展开。"""
        if self.domain_on:
            return False
        try:
            mins = _num(CFG.get("domain_auto_open", 5), 5, lo=0, hi=1440)
        except Exception:
            # 手改坏的配置不能让定时器回调反复抛异常，直接按默认 5 分钟处理。
            mins = 5
        if mins <= 0:
            return False
        # 刚启动的前 N 分钟不算“无操作”，避免一开机就盖住桌面
        if time.time() - self._launch_ts < mins * 60:
            return False
        if not self.isVisible():
            return False
        for w in (getattr(self, "chat", None),
                  getattr(self, "settings_win", None),
                  getattr(self, "prompt_win", None),
                  getattr(self, "hotkey_win", None)):
            if w is not None and w.isVisible():
                return False
        if QApplication.activeModalWidget() is not None:
            return False
        secs = domain.idle_seconds() if idle is None else float(idle)
        if secs < mins * 60:
            return False
        if self._video_is_playing():
            return False
        self.start_domain(auto=True)
        return self.domain_on

    def _domain(self):
        if self.domain_ctrl is None:
            self.domain_ctrl = domain.DomainController(self)
        return self.domain_ctrl

    def start_domain(self, skin=None, auto=False):
        self._domain_auto_opened = bool(auto)
        self._domain_opening = True
        try:
            self._domain().open(skin or self.domain_skin)
        finally:
            self._domain_opening = False
        return True

    def lock_desktop(self):
        """锁屏（等价 Win+L）；自动展开被解除时调用。"""
        if not self._lock_on_auto_dismiss:
            return False
        try:
            import ctypes
            ctypes.windll.user32.LockWorkStation()
            return True
        except Exception:
            return False

    def stop_domain(self, by_key=False, by_click=False):
        if self.domain_ctrl is not None:
            self.domain_ctrl.close(by_key=by_key, by_click=by_click)

    def close_all_floating(self):
        """领域展开/开始播放前，把桌宠身上所有浮窗一次收掉（含设置框）。"""
        self.bubble.timer.stop()
        self.bubble.hide()
        if getattr(self, "menu", None) is not None:
            self.menu.hide()
        for name in ("settings_win", "prompt_win", "memory_win", "clip_win", "outfit_win",
                     "annot_win", "overlay", "scene_win", "scene_run_win", "task_win",
                     "shop_win"):
            w = getattr(self, name, None)
            if w is None:
                continue
            try:
                if w.isVisible():
                    w.close()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.close_all_floating@8950', gap=60)
                pass
        # 兜底：热键窗、消息框、托盘菜单这些没存成员的浮窗也一并收掉
        for w in QApplication.topLevelWidgets():
            if w is self:
                continue
            if isinstance(w, (QDialog, QMenu)) and w.isVisible():
                try:
                    w.close()
                except RuntimeError:
                    softlog.log_exception('main.PetWindow.close_all_floating@8959', gap=60)
                    pass
        if self._chat is not None:
            self._chat.hide()

    def set_domain_mode(self, on):
        if self.domain_on == bool(on):
            return
        self.domain_on = bool(on)
        if self.menu is None:          # 菜单改为首帧后懒建，领域热键可能来得更早
            self.build_menu()
        if not self.domain_on:
            self.dev_mode = False
            self._delegate_busy = False
        if self.domain_on:
            self.bubble.timer.stop()
            self.bubble.hide()
            act = QAction("收起领域（Esc）", self)
            act.triggered.connect(lambda: self.stop_domain(by_click=True))
            self.act_domain_off = act
            if self.menu.actions():
                self.menu.insertAction(self.menu.actions()[0], act)
            else:
                self.menu.addAction(act)
            self.menu.setStyleSheet(domain.DOMAIN_MENU_QSS)
            self.chat.set_domain(True)
            if self.chat.isVisible():
                self.chat.popup_left()
        else:
            act = getattr(self, "act_domain_off", None)
            if act is not None:
                self.menu.removeAction(act)
                self.act_domain_off = None
            self.menu.setStyleSheet(STYLE_MENU)
            self.chat.set_domain(False)
        self._domain_glow_cache.clear()
        self._tint_cache.clear()
        self.update()

    def domain_set_skin(self, key):
        if key not in domain.SKINS:
            return
        if key != self.domain_skin:
            self.domain_skin = key
            CFG["domain_skin"] = key
            save_cfg(CFG)
            self._domain_glow_cache.clear()
            self._tint_cache.clear()
        self._domain().set_skin(key, manual=True)
        self.update()

    def domain_status_text(self):
        d = self._domain()
        return "门已展开 · %s" % domain.SKINS[d.skin]["name"] if d.active else "门还关着"

    def handle_domain_text(self, text):
        """聊天框里的"核心命令"。命中返回一句回复；没命中返回 None 走正常聊天。"""
        s = text.strip()
        if s.lower() == "alwaysmycage":
            if not self.domain_on:
                return "先把领域展开，再说这句暗号。"
            self.dev_mode = not self.dev_mode
            if self.dev_mode:
                return "开发者模式已开启。办不到的事，我会交给文心，办好再把结果拿回来。"
            return "开发者模式已关闭。"
        parsed = domain.parse_command(text)
        if parsed is None:
            return None
        action, key, cmd = parsed
        if action == "open":
            if self.domain_on:
                return "门已经开着（%s）。想换景就说「星海」「雨夜」「极光」。收起说「领域收起」。" % (
                    domain.SKINS[self.domain_skin]["name"])
            if key in domain.SKINS:
                self.domain_skin = key
                CFG["domain_skin"] = key
                save_cfg(CFG)
            self.start_domain(key if key in domain.SKINS else None)
            return ("领域展开——「%s」。" % domain.SKINS[self.domain_skin]["name"]
                    + "门开了，桌面归我管一会儿。")
        if action == "close":
            if not self.domain_on:
                return "门本来就关着呀。想开就说「领域展开」。"
            self.stop_domain()
            return "领域收起，桌面还给你。"
        if action == "skin":
            if key not in domain.SKINS:
                return None
            if not self.domain_on:
                self.domain_skin = key
                CFG["domain_skin"] = key
                save_cfg(CFG)
                return "记住了，下次「领域展开」用「%s」。要现在开吗？" % domain.SKINS[key]["name"]
            self.domain_set_skin(key)
            return "领域切换成「%s」。" % domain.SKINS[key]["name"]
        if action == "status":
            return (self.domain_status_text()
                    + "。命令：领域展开 / 领域收起 / 星海 / 雨夜 / 极光 / 领域状态"
                    + "（也认「进入领域」「开结界」「星空」「下雨」「北极光」）")
        return None

    # ---- 开发者模式：办不到的事交给桌面 AI
    DEV_HINTS = (
        "清理", "垃圾", "删除", "卸载", "整理", "批量", "重命名", "压缩", "解压",
        "下载", "安装", "备份", "恢复", "扫描", "查重", "转换", "翻译", "修复",
        "优化", "加速", "体检", "磁盘", "文件", "文件夹", "注册表", "启动项",
        "驱动", "网络", "打印机", "密码", "写代码", "做表格", "做ppt", "做PPT",
        "PPT", "Excel", "Word", "PDF", "剪辑", "修图", "爬取", "定时", "脚本",
        "命令", "怎么写", "帮我做", "帮我查", "帮我找", "怎么解决", "怎么办")

    def _dev_can_do(self, text):
        """桌宠自己能干的：领域口令、撒娇闲聊、提醒、截图、剪贴板、换装这些不转交。"""
        return not any(h in text for h in self.DEV_HINTS)

    def handle_dev_text(self, text):
        if not (self.dev_mode and self.domain_on):
            return None
        s = text.strip()
        if self._dev_can_do(s):
            return None
        if self._delegate_busy:
            return "上一件事还在文心那儿办，等它回来再说。"
        self._delegate_busy = True
        self.show_status("这件事我办不了，交给文心…")
        self._delegate_worker = DelegateWorker(s)
        self._delegate_worker.done.connect(self.on_delegate_done)
        self._delegate_worker.failed.connect(self.on_delegate_fail)
        self._delegate_worker.start()
        return "这个我自己办不了，交给文心试试；办好我把结果拿回来。"

    def on_delegate_done(self, txt):
        self._delegate_busy = False
        self.clear_status()
        if not (self.dev_mode and self.domain_on):
            return
        txt = (txt or "").strip()
        for junk in ("任务规划执行完成", "自动模式", "创作工具", "内容由AI生成，仅供参考"):
            txt = txt.replace(junk, "")
        txt = txt.strip()
        if not txt:
            txt = "文心没给出内容。"
        lines = txt.splitlines()
        if len(lines) > 1 and lines[0].strip().endswith(("：", ":")) and len(lines[0]) < 24:
            txt = "\n".join(lines[1:]).strip()
        if len(txt) > 2000:
            txt = txt[:2000] + "…"
        full = "文心办好了：\n" + txt
        self.chat.append_pet(full)
        if not self.chat.isVisible():
            self.bubble.show_text("文心把结果发回来了，打开对话看。", self.tail_point(), 5000, speak=False)
        if self.chat.isVisible():
            self.speaker.say("文心把结果发回来了。", interrupt=True)
        else:
            self.speaker.say("文心把结果发回来了，打开对话看。", interrupt=True)

    def on_delegate_fail(self, msg):
        self._delegate_busy = False
        self.clear_status()
        line = "文心那边没接上：%s" % (msg or "未知错误")
        self.chat.append_pet(line)
        if not self.chat.isVisible():
            self.bubble.show_text(line, self.tail_point(), 6000)

    # ---- 键鼠录制 / 回放


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetDomainMixin
