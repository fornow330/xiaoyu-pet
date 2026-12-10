# -*- coding: utf-8 -*-
"""PetWindow 的大模型工具箱方法组（mixin）。

从 main.py 拆出；系统调用、对话框与 QQ/空间能力由 build(globals()) 注入。
"""
from __future__ import annotations
from cfg_safe import num as _num

from pet_controllers import next_seq_id


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _reminder_due(rec):
    """提醒时间防御：手改坏的 due 不应该让整个工具箱调用崩掉。"""
    try:
        return float(rec.get("due", 0))
    except Exception:
        return 0.0


def _next_reminder_id(cfg, records):
    """单调递增的提醒编号，取消后也不复用，避免旧 singleShot 误触发新提醒。"""
    return next_seq_id(cfg, "reminder_seq", records)


def _destroy_monitor(dxva2, handle):
    """释放一台显示器的物理句柄；释放失败也不影响其它显示器。"""
    try:
        dxva2.DestroyPhysicalMonitor(handle)
    except Exception:
        return


class PetAiToolsMixin:
    # ---- 大模型工具箱（全部在主线程执行）
    def _run_bg_tool(self, fn, timeout=45.0):
        """工具动作的后台执行入口：纯函数走 run_off_main，主线程等结果但界面不冻。"""
        return run_off_main(fn, timeout=timeout)

    def run_ai_tool(self, name, args):
        """所有工具动作的统一入口：执行完把触发来源、动作、参数摘要和结果记进操作日志。"""
        args = args or {}
        trigger = getattr(self, "_log_trigger", "内部")
        brief = ", ".join("%s=%s" % (k, str(v)[:60]) for k, v in list(args.items())[:6])
        try:
            result = self._run_ai_tool(name, args)
        except Exception as e:
            log_action(trigger, "执行 · 工具 · " + str(name),
                       ("参数：" + brief + " · " if brief else "") +
                       "执行异常：" + type(e).__name__ + " " + str(e)[:160], "failed")
            raise
        text = "工具没有返回结果" if result is None else str(result)
        bad = (not text.strip()) or any(
            k in text for k in ("失败", "没成", "没找到", "不支持", "打不开", "超时", "取消了"))
        log_action(trigger, "执行 · 工具 · " + str(name),
                   ("参数：" + brief + " · " if brief else "") +
                   ("结果：" if not bad else "失败结果：") + text[:400],
                   "failed" if bad else "ok")
        return result

    def _run_ai_tool(self, name, args):
        args = args or {}
        handlers = {
            "open_app": self._tool_open_app,
            "open_folder": self._tool_open_folder,
            "open_url": self._tool_open_url,
            "web_search": self._tool_web_search,
            "screenshot": self._tool_screenshot,
            "read_clipboard": self._tool_read_clipboard,
            "get_system_status": self._tool_get_system_status,
            "open_pet_window": self._tool_open_pet_window,
            "focus_timer": self._tool_focus_timer,
            "set_reminder": self._tool_set_reminder,
            "open_system_page": self._tool_open_system_page,
            "keep_awake": self._tool_keep_awake,
            "set_brightness": self._tool_set_brightness,
            "list_windows": self._tool_list_windows,
            "focus_window": self._tool_focus_window,
            "window_layout": self._tool_window_layout,
            "system_theme": self._tool_system_theme,
            "monitor_power": self._tool_monitor_power,
            "notes": self._tool_notes,
            "pet_action": self._tool_pet_action,
            "set_volume": self._tool_set_volume,
            "media_control": self._tool_media_control,
            "window_control": self._tool_window_control,
            "write_clipboard": self._tool_write_clipboard,
            "lock_screen": self._tool_lock_screen,
            "qq_send_message": self._tool_qq_send_message,
            "qzone_publish": self._tool_qzone_publish,
        }
        fn = handlers.get(str(name))
        if fn is None:
            return "这个工具我还没学会"
        return fn(args)

    def _tool_open_app(self, args):
        app = str(args.get("name") or "").strip()
        app = {"notepad": "记事本", "calc": "计算器", "calculator": "计算器",
               "explorer": "文件管理器", "mspaint": "画图", "paint": "画图",
               "taskmgr": "任务管理器", "settings": "设置", "wechat": "微信",
               "qq": "QQ", "wps": "WPS", "browser": "浏览器",
               "edge": "浏览器", "chrome": "浏览器"}.get(app.lower(), app)

        def launch(cmd, label=None):
            try:
                subprocess.Popen(cmd)
                return None
            except Exception as e:
                return "打不开%s：%s" % (label or (app or "这个应用"), str(e)[:60])

        if app == "浏览器":
            candidates = [
                shutil.which("msedge.exe"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                shutil.which("chrome.exe"),
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ]
            exe = next((p for p in candidates if p and os.path.exists(p)), None)
            if exe:
                err = launch([exe], "浏览器")
                return err or "浏览器打开啦"
            try:
                if not webbrowser.open("https://www.bing.com"):
                    return "浏览器没打开：系统没有响应打开请求"
            except Exception as e:
                return "浏览器没打开：" + str(e)[:60]
            return "浏览器打开啦"
        simple = {
            "记事本": "notepad.exe", "计算器": "calc.exe", "画图": "mspaint.exe",
            "任务管理器": "taskmgr.exe", "控制面板": "control.exe",
            "文件管理器": "explorer.exe",
        }
        if app in simple:
            return launch([simple[app]]) or ("打开啦：" + app)
        if app == "设置":
            try:
                os.startfile("ms-settings:")
            except Exception as e:
                return "设置打不开：" + str(e)[:60]
            return "打开设置啦"
        paths = {
            "微信": [r"C:\Program Files\Tencent\WeChat\WeChat.exe",
                     r"C:\Program Files\Tencent\WeChat\Weixin.exe",
                     r"C:\Program Files (x86)\Tencent\WeChat\WeChat.exe",
                     r"C:\Program Files (x86)\Tencent\WeChat\Weixin.exe"],
            "QQ": [r"C:\Program Files\Tencent\QQNT\QQ.exe",
                   r"C:\Program Files (x86)\Tencent\QQ\Bin\QQ.exe"],
        }
        wps = glob.glob(os.path.expandvars(
            r"%LOCALAPPDATA%\Kingsoft\WPS Office\*\office6\wps.exe"))
        if wps:
            paths["WPS"] = wps
        for p in paths.get(app, []):
            if os.path.exists(p):
                return launch([p], app) or ("打开啦：" + app)
        return "没找到%s，先手动打开一次吧" % (app or "这个应用")

    def _tool_open_folder(self, args):
        folder = str(args.get("name") or "").strip()
        folder = {"desktop": "桌面", "downloads": "下载", "documents": "文档",
                  "pictures": "图片", "project": "项目目录", "recycle": "回收站",
                  "recyclebin": "回收站"}.get(folder.lower(), folder)
        home = os.environ.get("USERPROFILE", "")
        mapping = {
            "桌面": os.path.join(home, "Desktop"),
            "下载": os.path.join(home, "Downloads"),
            "文档": os.path.join(home, "Documents"),
            "图片": os.path.join(home, "Pictures"),
            "项目目录": APP_DIR,
        }
        if folder == "回收站":
            try:
                os.startfile("shell:RecycleBinFolder")
            except Exception as e:
                return "回收站打不开：" + str(e)[:60]
            return "打开回收站啦"
        p = mapping.get(folder)
        if p and os.path.isdir(p):
            try:
                os.startfile(p)
            except Exception as e:
                return "文件夹打不开：" + str(e)[:60]
            return "打开啦：" + folder
        return "没找到这个文件夹"

    def _tool_open_url(self, args):
        u = str(args.get("url") or "").strip()
        try:
            parsed = urllib.parse.urlparse(u)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return "这个网址不安全，我只打开 http/https 的"
            ok = webbrowser.open(u, new=2)
            if not ok:
                os.startfile(u)
            return "网址打开啦"
        except Exception as e:
            return "网址打不开：" + str(e)[:60]

    def _tool_web_search(self, args):
        q = str(args.get("query") or "").strip()[:200]
        if not q:
            return "没给搜索词"
        url = "https://www.bing.com/search?q=" + urllib.parse.quote_plus(q)
        try:
            if not webbrowser.open(url, new=2):
                return "搜索页没打开：浏览器没有响应"
        except Exception as e:
            return "搜索页打不开：" + str(e)[:60]
        return "搜「%s」啦" % q

    def _tool_screenshot(self, args):
        mode = str(args.get("mode") or "annotate")
        # 模型自己发起的截图也受同一道隐私闸门管：前台是密码框就坚决不抓
        if self.privacy_blocks_capture():
            return "现在前台是密码/登录界面，我不截屏。"
        if mode == "save":
            pm, _rect = extras.virtual_desktop()
            if pm.isNull():
                return "截图失败：没抓到屏幕"
            folder = os.path.join(os.environ.get("USERPROFILE", ""),
                                  "Pictures", "小羽截图")
            os.makedirs(folder, exist_ok=True)
            # 同一秒内连续截图时文件名不能撞车，否则后一张会覆盖前一张。
            stem = time.strftime("小羽截图_%Y%m%d_%H%M%S")
            path = os.path.join(folder, stem + ".png")
            n = 2
            while os.path.exists(path):
                path = os.path.join(folder, "%s_%d.png" % (stem, n))
                n += 1
            # 抓屏本身在主线程（几十毫秒），PNG 编码和落盘可能几百毫秒，交给后台。
            img = pm.toImage()
            ok = self._run_bg_tool(lambda: bool(img.save(path, "PNG")), timeout=20.0)
            if ok is not True:
                return "截图保存失败：" + str(ok)[:80]
            return "截图保存好了：" + path
        self.open_annotator()
        return "截图批注打开了，拖框选一下就行"

    def _tool_read_clipboard(self, args):
        r = QMessageBox.question(self, "小羽想看剪贴板",
                                 "要把剪贴板里的文字读给小羽吗？",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return "用户没让读剪贴板"
        try:
            text = QApplication.clipboard().text() or ""
        except Exception as e:
            return "剪贴板读不到（可能被别的程序占用）：" + str(e)[:60]
        if not text.strip():
            return "剪贴板里没有文字"
        return "剪贴板内容：" + text[:1200]

    def _tool_open_pet_window(self, args):
        win = str(args.get("window") or "").strip()
        if win == "聊天":
            self.open_chat()
        elif win == "设置":
            self.open_settings()
        elif win == "提示词":
            self.open_prompts()
        elif win == "记忆":
            self.open_memory()
        elif win == "剪贴板历史":
            self.open_clipboard()
        elif win == "换装":
            self.open_outfit()
        elif win == "键鼠脚本目录":
            self.open_macro_dir()
        elif win == "截图批注":
            self.open_annotator()
        elif win == "备忘便签":
            self.open_notes()
        elif win == "快捷控制":
            self.open_quick_panel()
        else:
            return "小羽没有这个窗口"
        return "打开啦：" + win

    def _focus_default_minutes(self):
        try:
            return _num(CFG.get("focus_min", 25), 25, lo=1, hi=180)
        except Exception:
            return 25

    def _tool_focus_timer(self, args):
        action = str(args.get("action") or "status")
        if action == "stop":
            if self.focus_on:
                self.end_focus(False)
                return "专注结束啦"
            return "现在没在专注"
        if action == "status":
            if self.focus_on:
                return "还在专注，剩 " + self.focus_left_text()
            return "现在没在专注"
        mins = args.get("minutes")
        try:
            mins = int(mins) if mins is not None else self._focus_default_minutes()
        except Exception:
            # 配置里的 focus_min 也可能被手改成坏值；兜底不能再二次抛异常。
            mins = self._focus_default_minutes()
        if self.focus_on:
            self.end_focus(False)
        self.start_focus_minutes(mins)
        return "专注 %d 分钟开始，我安静陪着你" % max(1, min(180, mins))

    def _tool_set_reminder(self, args):
        action = str(args.get("action") or "add").strip().lower()
        rs = self._reminder_records()
        if action == "list":
            if not rs:
                return "现在没有记着的提醒"
            lines = []
            for rec in sorted(rs, key=_reminder_due):
                left = max(0, int((_reminder_due(rec) - time.time() + 59) / 60))
                lines.append("%s. %s（%d 分钟后）" % (rec.get("id"), rec.get("text"), left))
            return "现在记着：\n" + "\n".join(lines[:10])
        if action == "cancel":
            rid = args.get("id")
            needle = str(args.get("text") or "").strip()
            target = None
            if rid not in (None, ""):
                target = next((r for r in rs if str(r.get("id")) == str(rid)), None)
            elif needle:
                target = next((r for r in rs if needle in str(r.get("text", ""))), None)
            if target is None:
                return "没找到要取消的提醒；可以说编号或提醒内容"
            rs.remove(target)
            save_cfg(CFG)
            return "取消了「%s」" % target.get("text")
        try:
            minutes = int(args.get("minutes", 0))
        except Exception:
            minutes = 0
        if minutes < 1:
            return "要提醒几分钟？告诉我一个大于 0 的分钟数"
        minutes = min(1440, minutes)
        text = str(args.get("text") or "").strip()[:80] or "时间到啦"
        rid = _next_reminder_id(CFG, rs)
        rec = {"id": rid, "due": time.time() + minutes * 60, "text": text}
        rs.append(rec)
        save_cfg(CFG)
        self._schedule_reminder(rec)
        return "好，%d 分钟后提醒你「%s」（编号 %d）" % (minutes, text, rid)

    def _tool_open_system_page(self, args):
        page = str(args.get("page") or "").strip()
        uris = {
            "显示": "ms-settings:display",
            "声音": "ms-settings:sound",
            "网络": "ms-settings:network",
            "蓝牙": "ms-settings:bluetooth",
            "打印机": "ms-settings:printers",
            "更新": "ms-settings:windowsupdate",
            "存储": "ms-settings:storagesense",
            "电源": "ms-settings:powersleep",
            "关于": "ms-settings:about",
            "日期时间": "ms-settings:dateandtime",
            "默认应用": "ms-settings:defaultapps",
            "通知": "ms-settings:notifications",
        }
        uri = uris.get(page)
        if not uri:
            return "没有这个设置页"
        try:
            os.startfile(uri)
            return "打开「%s」设置啦" % page
        except Exception as e:
            return "设置页打不开：" + str(e)[:60]

    def _tool_keep_awake(self, args):
        if bool(args.get("cancel")):
            self._end_keep_awake()
            return "取消保持唤醒啦"
        try:
            minutes = max(1, min(480, int(args.get("minutes", 0))))
        except Exception:
            minutes = 0
        if minutes < 1:
            return "要让我保持唤醒几分钟？"
        try:
            import ctypes
            # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            res = ctypes.windll.kernel32.SetThreadExecutionState(
                0x80000000 | 0x00000001 | 0x00000002)
            if not res:
                return "系统没接受保持唤醒请求，可能被电源策略拦住了"
            self._awake_gen = getattr(self, "_awake_gen", 0) + 1
            gen = self._awake_gen
            QTimer.singleShot(minutes * 60000,
                              lambda: self._end_keep_awake(gen))
            return "接下来 %d 分钟不自动睡眠、不关屏" % minutes
        except Exception as e:
            return "保持唤醒没设成：" + str(e)[:60]

    def _tool_set_brightness(self, args):
        try:
            pct = max(0, min(100, int(args.get("percent", 0))))
            lcd = self._set_lcd_brightness(pct)
            if lcd:
                return lcd
            import ctypes
            from ctypes import wintypes

            class PHYSICAL_MONITOR(ctypes.Structure):
                _fields_ = [("hPhysicalMonitor", wintypes.HANDLE),
                            ("szPhysicalMonitorDescription", wintypes.WCHAR * 128)]

            user32 = ctypes.windll.user32
            dxva2 = ctypes.windll.dxva2
            hmon = user32.MonitorFromWindow(user32.GetDesktopWindow(), 1)
            count = wintypes.DWORD()
            if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(
                    hmon, ctypes.byref(count)) or count.value < 1:
                return "这台电脑的屏幕不支持调亮度"
            arr = (PHYSICAL_MONITOR * count.value)()
            if not dxva2.GetPhysicalMonitorsFromHMONITOR(
                    hmon, count.value, arr):
                return "没读到屏幕亮度接口"
            ok = 0
            for m in arr:
                try:
                    mn, cur, mx = (wintypes.DWORD(), wintypes.DWORD(),
                                   wintypes.DWORD())
                    if dxva2.GetMonitorBrightness(m.hPhysicalMonitor,
                                                  ctypes.byref(mn),
                                                  ctypes.byref(cur),
                                                  ctypes.byref(mx)):
                        target = int(mn.value + (mx.value - mn.value) * pct / 100.0)
                        if dxva2.SetMonitorBrightness(m.hPhysicalMonitor, target):
                            ok += 1
                finally:
                    # 单台显示器异常也不能漏掉句柄；否则每次调亮度都泄漏一个句柄。
                    _destroy_monitor(dxva2, m.hPhysicalMonitor)
            if ok:
                return "屏幕亮度调到 %d%% 啦" % pct
            return "这台电脑的屏幕不支持调亮度"
        except Exception as e:
            return "亮度没调成：" + str(e)[:60]

    def _tool_list_windows(self, args):
        wins = self._visible_windows()
        if not wins:
            return "现在没列出可见的窗口"
        lines = ["%d. %s" % (i + 1, w[1]) for i, w in enumerate(wins[:20])]
        return "现在开着：\n" + "\n".join(lines)

    def _tool_focus_window(self, args):
        msg, _ok = self._focus_by_title(args.get("title"))
        return msg

    def _tool_window_layout(self, args):
        msg, _ok = self._layout_by_title(args.get("title"), args.get("action"))
        return msg

    def _tool_system_theme(self, args):
        mode = str(args.get("mode") or "").strip().lower()
        if mode not in ("dark", "light", "toggle"):
            return "要深色还是浅色？"
        try:
            import ctypes
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                                winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                try:
                    cur = int(winreg.QueryValueEx(k, "AppsUseLightTheme")[0])
                except Exception:
                    cur = 1
                if mode == "toggle":
                    target = 0 if cur else 1
                else:
                    target = 0 if mode == "dark" else 1
                for val_name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                    winreg.SetValueEx(k, val_name, 0, winreg.REG_DWORD, int(target))
            res = ctypes.c_ulong()
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, ctypes.c_wchar_p("ImmersiveColorSet"),
                0x0002, 2000, ctypes.byref(res))
            return "切成%s主题啦（部分应用要重开才变）" % ("深色" if target == 0 else "浅色")
        except Exception as e:
            return "主题没切成功：" + str(e)[:60]

    def _tool_monitor_power(self, args):
        if str(args.get("action") or "").strip().lower() != "off":
            return "现在只支持关显示器"
        try:
            import ctypes
            res = ctypes.c_ulong()
            ok = ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x0112, 0xF170, 2, 0x0002, 2000, ctypes.byref(res))
            if not ok:
                return "系统没接受关屏请求"
            return "屏幕关啦，动一下鼠标或按键盘就亮"
        except Exception as e:
            return "关屏没成功：" + str(e)[:60]

    def _tool_notes(self, args):
        action = str(args.get("action") or "add").strip().lower()
        ns = CFG.get("notes")
        if not isinstance(ns, list):
            ns = []
            CFG["notes"] = ns
        if action == "list":
            if not ns:
                return "现在没有备忘"
            lines = ["%s. %s%s" % (n.get("id"), "✓ " if n.get("done") else "",
                                   n.get("text")) for n in ns[:20]]
            return "现在记着：\n" + "\n".join(lines)
        if action == "delete":
            rid = args.get("id")
            needle = str(args.get("text") or "").strip()
            target = None
            if rid not in (None, ""):
                target = next((n for n in ns if str(n.get("id")) == str(rid)), None)
            elif needle:
                target = next((n for n in ns if needle in str(n.get("text", ""))), None)
            if target is None:
                return "没找到要删的备忘；可以说编号或内容"
            ns.remove(target)
            save_cfg(CFG)
            return "删掉备忘「%s」啦" % target.get("text")
        text = str(args.get("text") or "").strip()[:200]
        if not text:
            return "要记什么？说一句我就存下来"
        nid = next_seq_id(CFG, "note_seq", ns)
        ns.append({"id": nid, "text": text, "created": time.time(), "done": False})
        save_cfg(CFG)
        return "记下啦（编号 %d）" % nid

    def _tool_pet_action(self, args):
        action = str(args.get("action") or "")
        if action == "sleep":
            if not self.sleeping:
                self.toggle_sleep()
            return "小羽睡下啦"
        if action == "wake":
            if self.sleeping:
                self.toggle_sleep()
            return "小羽醒啦"
        if action == "move":
            self.do_something()
            return "动一动～"
        return "不认识这个动作"

    def _tool_set_volume(self, args):
        try:
            from pycaw.pycaw import AudioUtilities
            vol = AudioUtilities.GetSpeakers().EndpointVolume
            percent = args.get("percent")
            if percent is not None:
                pct = max(0, min(100, int(percent)))
                vol.SetMasterVolumeLevelScalar(pct / 100.0, None)
            mute = args.get("mute")
            if mute is not None:
                vol.SetMute(bool(mute), None)
            now = int(round(vol.GetMasterVolumeLevelScalar() * 100))
            is_mute = bool(vol.GetMute())
            return "音量 %d%%%s" % (now, "，已静音" if is_mute else "")
        except Exception as e:
            return "音量没调成：" + str(e)[:60]

    def _tool_media_control(self, args):
        try:
            import ctypes
            vk = {"play_pause": 0xB3, "next": 0xB0,
                  "prev": 0xB1, "stop": 0xB2}.get(str(args.get("action") or ""))
            if vk is None:
                return "不认识这个媒体操作"
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
            if str(args.get("action")) == "play_pause":
                self.media_paused = True if getattr(self, "media_paused", None) in (None, False) else False
            elif str(args.get("action")) == "stop":
                self.media_paused = True
            return "媒体操作发出去啦"
        except Exception as e:
            return "媒体控制没成：" + str(e)[:60]

    def _tool_window_control(self, args):
        try:
            import ctypes
            action = str(args.get("action") or "")
            if action in ("minimize_all", "restore_all"):
                u = ctypes.windll.user32
                u.keybd_event(0x5B, 0, 0, 0)
                if action == "restore_all":
                    u.keybd_event(0x10, 0, 0, 0)
                u.keybd_event(0x4D, 0, 0, 0)
                u.keybd_event(0x4D, 0, 2, 0)
                if action == "restore_all":
                    u.keybd_event(0x10, 0, 2, 0)
                u.keybd_event(0x5B, 0, 2, 0)
                return "窗口都最小化了" if action == "minimize_all" else "恢复最小化的窗口啦"
            key = {"show_desktop": 0x44, "task_view": 0x09}.get(action)
            if key is None:
                return "不认识这个窗口操作"
            ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0)
            ctypes.windll.user32.keybd_event(key, 0, 0, 0)
            ctypes.windll.user32.keybd_event(key, 0, 2, 0)
            ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0)
            return "窗口操作完成"
        except Exception as e:
            return "窗口操作没成：" + str(e)[:60]

    def _tool_write_clipboard(self, args):
        text = str(args.get("text") or "")
        if not text:
            return "没有要复制的文字"
        try:
            QApplication.clipboard().setText(text[:2000])
        except Exception as e:
            return "复制到剪贴板失败（可能被占用）：" + str(e)[:60]
        return "复制到剪贴板啦"

    def _tool_lock_screen(self, args):
        r = QMessageBox.question(self, "小羽想锁屏", "要把屏幕锁上吗？",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return "用户取消了锁屏"
        try:
            import ctypes
            ctypes.windll.user32.LockWorkStation()
            return "锁屏了"
        except Exception as e:
            return "锁屏失败：" + str(e)[:60]

    def _tool_qq_send_message(self, args):
        contact = str(args.get("contact") or "").strip()
        text = str(args.get("text") or "").strip()
        if not contact:
            return "没给联系人，我不知道发给谁"
        if not text:
            return "消息内容是空的"
        do_send = bool(args.get("send", True))
        if do_send:
            ask = QMessageBox.question(
                self, "小羽要发 QQ 消息",
                "发给「%s」：\n\n%s\n\n确认发送吗？" % (contact, text[:300]),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ask != QMessageBox.Yes:
                return "用户取消了发送"
        if not do_send:
            # 预览也会唤窗/可能拉起 QQ，最坏要等十几秒；不能占着主线程把界面冻住。
            res = self._run_bg_tool(
                lambda: qq_send_message(contact, text, False)[1], timeout=25.0)
            return str(res or "QQ 窗口没打开")
        # 唤窗里有 0.8~2 秒的等待和 pyautogui 按键，放后台跑，别把界面冻住。
        return self._run_bg_tool(
            lambda: qq_send_message(contact, text, True)[1], timeout=25.0)

    def _tool_qzone_publish(self, args):
        content = str(args.get("content") or "").strip()
        if not content:
            return "说说内容是空的"
        scope = str(args.get("scope") or "self").strip().lower()
        right = {"all": 1, "friends": 4, "self": 64, "public": 1}.get(scope, 64)
        img = str(args.get("image_path") or "").strip()
        if img and not os.path.isfile(img):
            return "配图不存在：%s" % img[:80]
        res = self._run_bg_tool(
            lambda: qzone_publish_text(content, right, img), timeout=60)
        if isinstance(res, dict):
            return str(res.get("msg") or "发布没成功")
        return str(res or "发布没成功")


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetAiToolsMixin
