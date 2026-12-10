# -*- coding: utf-8 -*-
"""PetWindow 的自启、关于、退出方法组（mixin）。

从 main.py 拆出；托盘、线程与配置依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetLifecycleMixin:
    def autostart_on(self):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._run_key()) as k:
                winreg.QueryValueEx(k, "XiaoyuPet")
                return True
        except Exception:
            return False

    def _autostart_cmd(self):
        """开机自启写进注册表的命令行：exe 版直接指向 exe，源码版走 vbs（不弹黑框）。"""
        if getattr(sys, "frozen", False):
            return '"%s"' % os.path.abspath(sys.executable)
        vbs = os.path.join(APP_DIR, "启动小羽.vbs")
        return 'wscript.exe "%s"' % vbs

    def toggle_autostart(self):
        import winreg
        cmd = self._autostart_cmd()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._run_key(), 0,
                                winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
                if self.autostart_on():
                    winreg.DeleteValue(k, "XiaoyuPet")
                    QMessageBox.information(self, PET_NAME, "已取消开机自启。")
                else:
                    winreg.SetValueEx(k, "XiaoyuPet", 0, winreg.REG_SZ, cmd)
                    QMessageBox.information(self, PET_NAME, "已设置开机自启。")
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "设置失败：%s" % e)


    def show_about(self):
        days = 1
        try:
            first = time.strptime(str(CFG.get("first_day")), "%Y-%m-%d")
            days = max(1, int((time.time() - time.mktime(first)) // 86400) + 1)
        except Exception:
            softlog.log_exception('main.PetWindow.show_about@12965', gap=60)
            pass
        info = ("版本：v%s<br>作者：<a href=\"http://fornow.cc\" style=\"color:#b35c00;\">fornow</a><br>"
                "交流群：<a href=\"qqgroup\" style=\"color:#b35c00;\">728403008</a>"
                "（点击唤起 QQ，群号会自动复制）<br>"
                "开源许可：<a href=\"license\" style=\"color:#b35c00;\">THIRD_PARTY_NOTICES.md</a>"
                "（点击查看）<br>"
                "当前大脑：%s<br>"
                "陪了你 %d 天 · %s"
                % (_html.escape(str(VERSION)),
                   _html.escape(str(model_status_text())),
                   days,
                   _html.escape(str(self.affinity_text()))))
        dlg = AboutDialog(self, info)
        dlg.exec_()

    def _shutdown_workers(self):
        """退出前的线程/子进程收尾；与窗口关闭解耦，便于单独回归。"""
        self._quitting = True
        try:
            if getattr(self, "speaker", None) is not None:
                self.speaker.shutdown()
        except Exception:
            softlog.log_exception('main.PetWindow._shutdown_workers@12981', gap=60)
            pass
        try:
            if getattr(self, "_chat", None) is not None:
                self._chat.shutdown()
        except Exception:
            softlog.log_exception('main.PetWindow._shutdown_workers@12981', gap=60)
            pass
        self._stop_presence(wait_ms=3000, force=True)
        self._stop_retired_presence()
        self._stop_presence_reply()
        self._stop_text_workers()

    def quit(self):
        self._quitting = True
        self.save_pos()
        try:
            _flush_cfg()            # 防抖队列里没落盘的最后几秒配置，退出前补上
        except Exception:
            softlog.log_exception('main.PetWindow.quit@12993', gap=60)
            pass
        try:
            if self.domain_ctrl is not None:
                self.domain_ctrl.close()
        except Exception:
            softlog.log_exception('main.PetWindow.quit@12998', gap=60)
            pass
        try:
            if getattr(self, "hotkey", None) is not None:
                self.hotkey.stop()
        except Exception:
            softlog.log_exception('main.PetWindow.quit@13003', gap=60)
            pass
        try:
            if self.macro_rec is not None:
                self.macro_rec.stop()
                self.macro_rec.wait(1200)
            if self.macro_player is not None:
                self.macro_player.stop()
                self.macro_player.wait(1200)
        except Exception:
            softlog.log_exception('main.PetWindow.quit@13012', gap=60)
            pass
        try:
            local_llm.stop_local_model()
        except Exception:
            softlog.log_exception('main.PetWindow.quit@13016', gap=60)
            pass
        self._shutdown_workers()
        self.tray.hide()
        QApplication.quit()


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetLifecycleMixin
