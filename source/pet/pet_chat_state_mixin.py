# -*- coding: utf-8 -*-
"""PetWindow 的聊天状态、日记与记忆方法组（mixin）。

从 main.py 拆出；聊天控制器、日记与视频证据依赖由 build(globals()) 注入。"""
from __future__ import annotations
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetChatStateMixin:
    @property
    def chat(self):
        if self._chat is None:
            self._chat = ChatWindow(self)
            STARTUP.mark("chat_window_ready")
        return self._chat

    def cloud_available(self):
        return bool(str(CFG.get("api_key") or "").strip())

    def _cloud_status_notice(self):
        """云端不可用时只提示一次，别让用户以为她突然变笨了。"""
        if self.cloud_available():
            return
        today = time.strftime("%Y-%m-%d")
        if CFG.get("cloud_notice_date") == today:
            return
        CFG["cloud_notice_date"] = today
        save_cfg(CFG)
        # 发布包不带 models\llm，得先看本地模型到底在不在，别许空头愿。
        try:
            has_local = bool(local_llm.can_run_local())
        except Exception:
            has_local = False
        if has_local:
            text = ("云端暂时用不了，我先用本地小模型陪你；"
                    "要查资料、写长文，去设置里补个 Key 就好。")
        else:
            text = ("云端暂时用不了（没填 Key 或网络不通），本地小模型还没就绪，我先用预置台词；"
                    "去「设置 → 模型」启用本地模型或填自己的 Key。")
        self.bubble.show_text(text, self.tail_point(), 6000, source="云端状态")

    def _prewarm_local(self):
        """启动后就把本地小模型拉起来，别等第一次要说话才冷启动。"""
        if CFG.get("api_mode") != "local_model" or not local_llm.can_run_local():
            return
        def _run():
            t0 = time.time()
            try:
                local_llm.ensure_local_model()
                log_action("本地模型", "预热 · 就绪",
                           "MNN-Pocket-0.3B · 耗时 %.1fs" % (time.time() - t0), "ok")
            except Exception as e:
                log_action("本地模型", "预热 · 失败",
                           type(e).__name__ + ": " + str(e)[:120], "failed")
        threading.Thread(target=_run, daemon=True).start()


    def tutor_remind(self, force=False):
        """私教：到点催今天 + 最近没做完的任务；每天有上限，可静音今天。"""
        if not force and not CFG.get("tutor_on", True):
            return
        st = tutor_load() or {}
        idx, tasks, title = tutor_today(st)
        rows = tutor_pending_rows(st)
        if not rows:
            if force and tasks:
                self.speaker.say("今天的计划已经全做完了，休息一下吧。", interrupt=False,
                                 source="私教")
            return
        day = datetime.date.today().strftime("%Y-%m-%d")
        today_str = day
        back_n = len([r for r in rows if r["date"] != today_str])
        if not force:
            hhmm = str(CFG.get("tutor_time") or "10:00")
            try:
                h, m = [int(x) for x in hhmm.split(":")[:2]]
            except Exception:
                h, m = 10, 0
            nowdt = datetime.datetime.now()
            if (nowdt.hour, nowdt.minute) < (h, m):
                return
            # 23:00-07:00 不打扰；手动“现在提醒我”不受限
            if nowdt.hour >= 23 or nowdt.hour < 7:
                return
            if st.get("mute_day") == day:
                return
            gap = _num(CFG.get("tutor_nag_min"), 60, lo=10, hi=720) * 60
            last = float(st.get("last_nag") or 0)
            if st.get("last_nag_day") == day and time.time() - last < gap:
                return
            # 每天最多 3 次自动催，避免没完没了
            if st.get("last_nag_day") == day and int(st.get("nag_count") or 0) >= 3:
                return
        texts = ["%s%s" % ("[补第%d天]" % r["day"] if r["date"] != today_str else "", r["text"])
                 for r in rows]
        line = "今天的「%s」还有 %d 项没做%s：%s" % (
            st.get("subject") or "学习", len(rows),
            "（含 %d 项补做）" % back_n if back_n else "", "；".join(texts)[:100])
        self.speaker.say(line, interrupt=False, source="私教")
        if st.get("last_nag_day") == day:
            st["nag_count"] = int(st.get("nag_count") or 0) + 1
        else:
            st["nag_count"] = 1
        st["last_nag"] = time.time()
        st["last_nag_day"] = day
        tutor_save(st)
        log_action("私教", "提醒 · 今日计划",
                   "第 %d 天 · %s · 剩 %d 项（补做 %d）：%s" % (
                       idx, title or "-", len(rows), back_n, "；".join(texts)[:120]), "ok")

    def maybe_diary_yesterday(self):
        """第二天开机后，用日志整理出昨天那篇 AI 日记，过一会儿不经意地说出来。"""
        if not CFG.get("diary_on", True) or CFG.get("api_mode") != "api":
            return
        y = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        text = diary_ai_load(y)
        if text and diary_text_ok(text):
            if str(CFG.get("diary_ai_last", "")) == y:
                return
            self._diary_say(y, text)
            return
        # 上一次留下的成品太短/被截断，别当成已完成；重新生成，成功后覆盖。
        if not diary_day_material(y).strip():
            return
        old = getattr(self, "diary_worker", None)
        if old is not None and old.isRunning():
            return
        self.diary_worker = DiaryComposeWorker(y)
        self.diary_worker.done.connect(lambda t, reason, d=y: self._diary_say(d, t, reason))
        self.diary_worker.start()

    def _diary_say(self, day, text, reason=""):
        if not text:
            log_action("记忆日记", "失败 · 整理昨天",
                       "%s %s" % (day, reason or "素材不足或模型没返回"), "failed")
            return
        wait = 3000 + random.randint(0, 15000)
        QTimer.singleShot(wait, lambda: self.speaker.say(text, interrupt=False,
                                                         source="记忆日记"))
        CFG["diary_ai_last"] = day
        save_cfg(CFG)
        log_action("记忆日记", "整理 · 昨天的日记",
                   "%s · %d 字 · 已安排随口说出" % (day, len(text)), "ok")

    def rewrite_yesterday_diary(self):
        """手动重写昨天那篇：模型换过、或者觉得上一篇不像她，就点这个。"""
        y = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        if CFG.get("api_mode") != "api":
            self.bubble.show_text("先在设置里切到 API 大模型，日记才写得更像话～",
                                  self.tail_point(), 2600)
            return
        if not diary_day_material(y).strip():
            self.bubble.show_text("昨天没留下什么记录，没什么可写的呀。",
                                  self.tail_point(), 2600)
            log_action("记忆日记", "重写 · 没有素材", y, "soft")
            return
        old = getattr(self, "diary_worker", None)
        if old is not None and old.isRunning():
            self.bubble.show_text("上一篇还在写，等我写完这篇再来～", self.tail_point(), 2600)
            return
        self.bubble.show_text("好，我把昨天那篇重新写一遍。", self.tail_point(), 2200)
        self.diary_worker = DiaryComposeWorker(y)
        self.diary_worker.done.connect(lambda t, reason: self._diary_rewrite_done(y, t, reason))
        self.diary_worker.start()
        log_action("记忆日记", "重写 · 昨天的日记", "%s 已开始重新生成" % y, "ok")

    def _diary_rewrite_done(self, day, text, reason=""):
        if not text:
            self.bubble.show_text("这次没写出来（%s），晚点再试？" % (reason or "模型没返回"),
                                  self.tail_point(), 3000)
            log_action("记忆日记", "重写 · 失败", "%s %s" % (day, reason), "failed")
            return
        self.bubble.show_text("写好了：%s" % text[:60], self.tail_point(), 4200)
        log_action("记忆日记", "重写 · 完成",
                   "%s · %d 字 · 已覆盖上一篇" % (day, len(text)), "ok")

    # ---- 建立界面
    # ---- 领域展开 ---------------------------------------------------------
    VIDEO_PROCESSES = (
        "vlc.exe", "potplayermini64.exe", "potplayermini.exe", "mpv.exe",
        "wmplayer.exe", "bilibili.exe", "iqiyi.exe", "qyclient.exe",
        "youku.exe", "pptv.exe", "douyin.exe",
    )
    VIDEO_TITLE_HINTS = (
        "youtube", "bilibili", "哔哩哔哩", "netflix", "腾讯视频", "爱奇艺",
        "优酷", "抖音", "正在播放", "视频播放",
    )

    @staticmethod
    def _video_window_evidence(pname, title):
        """只有播放器进程或明确的视频页标题才算视频；全屏本身不算。"""
        pname = str(pname or "").lower()
        low = str(title or "").lower()
        return pname in PetWindow.VIDEO_PROCESSES or any(
            k in low for k in PetWindow.VIDEO_TITLE_HINTS)

    def _video_is_playing(self):
        """判断前台是否在播视频，或是否有别的程序正在出声。"""
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                cls = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(hwnd, cls, 128)
                if cls.value not in ("Progman", "WorkerW", "Shell_TrayWnd"):
                    # 全屏本身不算视频：最大化写文档、看图纸、用桌面助手都很常见，
                    # 以前只要全屏就吞掉生活片段，结果这些场景一整天都不冒一句。
                    # 只有播放器进程或视频页标题才拦；全屏浏览器视频再靠下面的音频兜底。
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    try:
                        import psutil
                        pname = psutil.Process(int(pid.value)).name().lower()
                    except Exception:
                        pname = ""
                    title = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd, title, 256)
                    if self._video_window_evidence(pname, title.value):
                        return True
        except Exception:
            softlog.log_exception('main.PetWindow._video_is_playing@7564', gap=60)
            pass
        # 有别的进程在出声（视频/音乐），也算“正在看”
        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            for s in AudioUtilities.GetAllSessions():
                if s.ProcessId == os.getpid():
                    continue
                try:
                    peak = s._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue()
                except Exception:
                    continue
                if peak > 0.02:
                    return True
        except Exception:
            softlog.log_exception('main.PetWindow._video_is_playing@7578', gap=60)
            pass
        return False

    # ---- 相伴：键盘节奏 / 音乐 / 主动关心 ---------------------------------
    # ---- 前台窗口感知（本地 OCR）
    # ---- 生活片段（130 个程序化微动作）


    def remember_from_text(self, text):
        return memory_learn(text)

    def match_scene(self, text):
        """口令式场景：说“专注模式/开会模式/场景 开工”直接开跑，不绕模型。"""
        t = (text or "").strip()
        t = t.replace(PET_NAME, "").replace("帮我", "").replace("请", "").strip()
        if not t or "场景" not in t and not any(s["title"] in t for s in SCENE_CARDS):
            return None
        for scene in SCENE_CARDS:
            title = scene["title"]
            short = title.replace("模式", "")
            if title in t or (short and short in t and ("场景" in t or "模式" in title)):
                return scene
        return None


    def memory_summary_reply(self, text):
        """聊天/语音里明确要“总结记忆”时，直接答，不绕模型。"""
        t = (text or "").strip()
        if any(k in t for k in ("总结记忆", "总结一下记忆", "记忆总结",
                                "你记得我什么", "整理一下记忆")):
            return memory_summary_text()
        return None


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetChatStateMixin
