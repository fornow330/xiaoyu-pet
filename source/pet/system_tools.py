# -*- coding: utf-8 -*-
"""电脑状态与内存守护：状态播报、工作集回收、内存预警。

从 main.py 拆出，仍用 build(globals()) 注入配置、日志、托盘和本地模型句柄。
"""

from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)

    def clean_memory(self, notify=False, big_only=False):
        """把可访问进程的工作集收回一些；失败/没权限如实计数，不结束任何进程。
        big_only=True 时只处理占用超过 150MB 的大进程，跳过一堆小进程。"""
        self.trim_visual_caches("内存守护")
        try:
            import ctypes
            import psutil
        except Exception as e:
            msg = "内存清理不可用：" + str(e)[:50]
            if notify:
                try:
                    self.bubble.show_text(msg, self.tail_point(), 3000)
                except Exception:
                    softlog.log_exception('system_tools.clean_memory', gap=60)
            return msg
        try:
            before = psutil.virtual_memory().available
        except Exception:
            before = None
        ok = 0
        fail = 0
        skipped = 0
        try:
            max_n = max(1, min(50, int(float(CFG.get("mem_guard_top_n") or 6))))
        except Exception:
            max_n = 6          # 配置被改成空/字符串时按默认清理前 6 个，别整段抛错
        white = {str(x).lower() for x in (CFG.get("mem_guard_whitelist") or []) if str(x).strip()}
        protect_pids = set()
        try:
            lp = local_llm.process_pid()
            if lp:
                protect_pids.add(int(lp))
            op = ocr_bridge.worker_pid()
            if op:
                protect_pids.add(int(op))
        except Exception:
            softlog.log_exception('system_tools.clean_memory.protect', gap=60)
        try:
            kernel32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
        except Exception as e:
            msg = "系统不支持内存清理：" + str(e)[:50]
            if notify:
                try:
                    self.bubble.show_text(msg, self.tail_point(), 3000)
                except Exception:
                    softlog.log_exception('system_tools.clean_memory.api', gap=60)
            return msg
        if big_only:
            # 先按 RSS 排序，只对最大的几个动工作集，避免把整机进程挨个 OpenProcess
            cands = []
            for proc in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    pid = int(proc.info.get("pid") or 0)
                    name = str(proc.info.get("name") or "").lower()
                    if pid <= 0 or pid == os.getpid():
                        continue
                    if name and name in white:
                        skipped += 1
                        continue
                    if pid in protect_pids:
                        skipped += 1
                        continue
                    rss = int(proc.info["memory_info"].rss)
                    if rss < 150 * 1024 * 1024:
                        continue
                    cands.append((rss, pid, name))
                except Exception:
                    continue
            cands.sort(reverse=True)
            targets = [(pid, name) for _rss, pid, name in cands[:max_n]]
        else:
            targets = []
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    info = proc.info or {}
                    pid = int(info.get("pid") or 0)
                    name = str(info.get("name") or "").lower()
                except Exception:
                    # 进程在枚举途中退出/权限不足时只跳过这一条，不能中断整轮清理。
                    continue
                if pid <= 0:
                    continue
                if name and name in white:
                    skipped += 1
                    continue
                if pid in protect_pids:
                    # 本地模型 sidecar / OCR worker 是常驻能力，只展示占用，不回收工作集
                    skipped += 1
                    continue
                targets.append((pid, name))
        for pid, _name in targets:
            handle = kernel32.OpenProcess(0x0400 | 0x0100, False, pid)
            if not handle:
                fail += 1
                continue
            try:
                if psapi.EmptyWorkingSet(handle):
                    ok += 1
                else:
                    fail += 1
            except Exception:
                fail += 1
            finally:
                kernel32.CloseHandle(handle)
        try:
            after = psutil.virtual_memory().available
            after_pct = psutil.virtual_memory().percent
        except Exception:
            after = None
            after_pct = None
        if before is None or after is None:
            msg = "内存清理：处理了 %d 个进程，%d 个没权限" % (ok, fail)
        else:
            delta = (after - before) / (1024.0 * 1024.0)
            if big_only and ok <= 0:
                msg = "内存清理：没找到能收的大占用进程（可能都在系统或别的账户下），现在 %.0f%%；%d 个没权限" % (
                    after_pct, fail)
            elif big_only:
                msg = "内存清理：%d 个大占用进程已释放，可用 %+.0f MB，现在 %.0f%%；%d 个没权限" % (
                    ok, delta, after_pct, fail)
            else:
                msg = "内存清理：%d 个进程已释放，可用内存 %+.0f MB；%d 个没权限" % (
                    ok, delta, fail)
        if notify:
            try:
                self.bubble.show_text(msg, self.tail_point(), 3500)
            except Exception:
                softlog.log_exception('system_tools.clean_memory.notify', gap=60)
        return msg

    def on_local_tick(self):
        """本地模型生命周期：只处理接口卡死；不做空闲自动退出。"""
        try:
            if local_llm.health_check():
                return
            # health_check() 为 False 且进程还在时，说明接口卡死；收掉，避免一直占内存。
            if local_llm.is_process_alive():
                local_llm.stop_local_model()
                log_action("本地模型", "健康检查失败 · 已退出", "下次对话会自动重新拉起", "quiet")
        except Exception:
            softlog.log_exception('system_tools.on_local_tick', gap=60)

    def top_memory(self, n=3):
        """当前最占内存的进程，给预警报告用；白名单进程也会列出来，只是不清理。"""
        try:
            import psutil
        except Exception:
            return []
        rows = []
        # 常驻 sidecar / OCR worker 也在总列表里，但标成自己人，避免被误当成普通大进程
        tags = {}
        try:
            lp = local_llm.process_pid()
            if lp:
                tags[int(lp)] = "本地模型"
        except Exception:
            softlog.log_exception('system_tools.top_memory.local', gap=60)
        try:
            op = ocr_bridge.worker_pid()
            if op:
                tags[int(op)] = "OCR worker"
        except Exception:
            softlog.log_exception('system_tools.top_memory.ocr', gap=60)
        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                info = proc.info
                rss = int(info["memory_info"].rss)
                pid = int(info.get("pid") or 0)
                name = tags.get(pid) or str(info.get("name") or "?")
                rows.append((rss, name, pid))
            except Exception:
                continue
        rows.sort(reverse=True)
        return [(name, pid, rss) for rss, name, pid in rows[:max(1, int(n))]]

    def on_mem_tick(self):
        """内存守护：90% 先预警，96% 再清一轮大进程工作集；不结束任何进程。"""
        if not CFG.get("mem_guard", True):
            return
        try:
            import psutil
            pct = float(psutil.virtual_memory().percent)
        except Exception:
            return
        try:
            line = int(float(CFG.get("mem_guard_percent") or 96))
            warn = int(float(CFG.get("mem_guard_warn_percent") or 90))
        except Exception:
            line, warn = 96, 90
        line = max(50, min(99, line))
        warn = max(30, min(line, warn))     # 预警阈值不能高于清理阈值
        # 预警只在 90%~96% 之间发，半小时最多一次，避免每 5 分钟刷一遍。
        if pct < line and pct >= warn:
            if time.time() < getattr(self, "_mem_warn_at", 0.0):
                return
            self._mem_warn_at = time.time() + 1800
            tops = self.top_memory(3)
            detail = "；".join("%s %.0fMB" % (n, rss / 1048576.0) for n, _p, rss in tops)
            text = "内存到 %.0f%% 了，还没到清理线 %d%%。\n最占的是：%s。\n先关掉不用的标签页或程序，我就先不动手。" % (
                pct, line, detail or "读不到进程明细")
            try:
                self.bubble.show_text(text, self.tail_point(), 6500, speak=True, priority=2)
            except Exception:
                softlog.log_exception('system_tools.on_mem_tick.warn', gap=60)
            try:
                self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Warning, 6000)
            except Exception:
                softlog.log_exception('system_tools.on_mem_tick.warn_tray', gap=60)
            log_action("内存守护", "预警 · 未清理",
                       "当前=%.0f%% · 预警线=%d%% · top=%s" % (pct, warn, detail[:180]), "ok")
            return
        if pct < line:
            return
        msg = self.clean_memory(notify=False, big_only=True)
        try:
            import psutil
            after = float(psutil.virtual_memory().percent)
        except Exception:
            after = pct
        tops = self.top_memory(3)
        top_line = "；".join("%s %.0fMB" % (n, rss / 1048576.0) for n, _p, rss in tops)
        if after >= line:
            tail = "还压着，建议关一个最占内存的程序（浏览器标签 / 游戏 / IDE）：%s。" % (
                top_line or "明细读不到")
        else:
            tail = "先这样，继续卡我再收一轮。"
        text = "内存到 %.0f%% 了，我清了一轮：%s\n%s" % (pct, msg, tail)
        try:
            self.bubble.show_text(text, self.tail_point(), 6500, speak=True, priority=2)
        except TypeError:
            try:
                self.bubble.show_text(text, self.tail_point(), 6500)
            except Exception:
                softlog.log_exception('system_tools.on_mem_tick.clean', gap=60)
        except Exception:
            softlog.log_exception('system_tools.on_mem_tick.clean2', gap=60)
        try:
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Warning, 6000)
        except Exception:
            softlog.log_exception('system_tools.on_mem_tick.clean_tray', gap=60)
        log_action("内存守护", "触发 · 自动清理",
                   "峰值=%.0f%% · 清理后=%.0f%% · %s" % (pct, after, msg), "ok")
        return text

    def announce_system_status(self):
        text = self.run_ai_tool("get_system_status", {})
        text = str(text or "系统状态读不到")
        # 只收占内存最多的几个进程，别为了播报把整机进程挨个 OpenProcess。
        clean = self.clean_memory(notify=False, big_only=True)
        text = text + "\n" + clean
        try:
            self.bubble.show_text(text, self.tail_point(), 7000)
            self.tray.showMessage(PET_NAME, text, QSystemTrayIcon.Information, 5000)
        except Exception:
            softlog.log_exception('system_tools.announce_system_status', gap=60)
        return text

    def _tool_get_system_status(self, args):
        def probe():
            import psutil
            cpu = psutil.cpu_percent(interval=0.2)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
            parts = ["CPU %.0f%%" % cpu, "内存 %.0f%%" % mem.percent,
                     "C盘剩余 %.1fGB" % (disk.free / 1073741824.0)]
            b = psutil.sensors_battery()
            if b is not None:
                parts.append("电量 %.0f%%%s" % (b.percent, "（充电中）" if b.power_plugged else ""))
            return "；".join(parts)

        # cpu_percent(interval=0.2) 会睡 200ms，放后台，界面照常响应。
        res = self._run_bg_tool(probe, timeout=10.0)
        return res if res else "系统状态读不到"

    return (clean_memory, on_local_tick, top_memory, on_mem_tick,
            announce_system_status, _tool_get_system_status)
