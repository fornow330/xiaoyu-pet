# -*- coding: utf-8 -*-
"""PetWindow 的初始化方法组（mixin）。

从 main.py 拆出；控件、窗口与运行时依赖由 build(globals()) 注入。"""
from __future__ import annotations
import os

import perf_probe
from cfg_safe import num as _num


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetInitMixin:
    def __init__(self):
        STARTUP.mark("pet_init_begin")
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowTitle(WINDOW_TITLE)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)
        self.sprites = Sprites(ASSET_DIR)
        STARTUP.mark("sprites_loaded")
        self.sprites.set_q_mode(bool(CFG.get("q_mode")))
        self.speaker = Speaker(CFG)
        STARTUP.mark("speaker_ready")
        self.bubble = SpeechBubble(self)
        self.speaker.owner = self
        self.speaker.say_bubble.connect(self.on_voice_bubble)
        self.speaker.offline.connect(self.on_voice_offline)
        self.reminders = pet_controllers.ReminderController(
            self, CFG, save_cfg, QTimer.singleShot)
        self.voice_mute = pet_controllers.VoiceMuteState()
        # 启动 4 秒后检查一次语音缓存；只有超过上限才会真正开始清理。
        QTimer.singleShot(4000, lambda: clean_tts_cache(CFG.get("tts_cache_mb", 1024)))
        # 聊天窗延迟到第一次真正需要时再建，冷启动少做一轮控件布局。
        self._chat = None
        STARTUP.mark("chat_window_lazy")
        self.settings_win = None
        self.prompt_win = None
        self.memory_win = None
        self.tutor_win = None
        self.scene_win = None
        self.scene_run_win = None
        self.task_win = None
        self.shop_win = None
        self.health_win = None
        self.diary_win = None
        self.link_win = None
        self.cost_win = None
        self.sticker_win = None
        self.qq_win = None
        self.qzone_win = None
        self.sticker_pop = None
        self.quick_win = None
        self.notes_win = None
        self.domain_on = False
        self.dev_mode = False
        self._delegate_busy = False
        self._delegate_worker = None
        self.domain_ctrl = None
        self.domain_skin = CFG.get("domain_skin") if CFG.get("domain_skin") in domain.SKINS else "star"
        self._domain_auto_opened = False   # 本次领域是否由“无操作超时”自动展开
        self._lock_on_auto_dismiss = True  # 自动展开后被任意键解除时锁屏
        self._domain_glow_cache = {}
        self._launch_ts = time.time()
        self._domain_idle_timer = QTimer(self)
        self._domain_idle_timer.setInterval(5000)
        self._domain_idle_timer.timeout.connect(self._maybe_auto_domain)
        self._domain_idle_timer.start()

        # 小工具：截图批注 / 剪贴板历史 / 换装
        self.annot_win = None
        self.overlay = None
        self.clip_win = None
        self.outfit_win = None
        self.clip = extras.ClipStore(os.path.join(DATA_DIR, "clipboard.json"), 99)
        self.macros = macros.MacroStore(os.path.join(DATA_DIR, "macros"))
        self.macro_rec = None
        self.macro_player = None
        self._clip_last = ""
        self._prev_hwnd = 0
        self.hotkey = None
        self.hotkey_ok = {}
        self.hotkey_checked_at = 0.0
        self._tint_cache = {}       # 换装配色缓存：只染衣服的 tint 图层

        # 亲密度 / 摸头
        self.affinity = _num(CFG.get("affinity", 0), 0, lo=0, hi=1000)
        if not CFG.get("first_day"):
            CFG["first_day"] = time.strftime("%Y-%m-%d")
            save_cfg(CFG)
        self._pet_acc = 0.0
        self._pet_last = QPoint()
        self._pet_until = 0.0
        # 键盘节奏 / 音乐 / 关心
        self._key_prev = frozenset()
        self._key_times = deque(maxlen=600)
        self._next_sense = 0.0
        self._last_key_ts = 0.0
        self._typing_hot = False
        self._work_since = 0.0
        self._care_last = {}
        self._music_on = False
        self._music_peak = 0.0
        self._music_idle_since = 0.0
        self._touch_until = {}
        self._pause_cared = False
        self._music_greet_until = 0.0

        # 专注（番茄钟）
        self.focus_on = False
        self.focus_end = 0.0
        self._log_trigger = "内部"
        self._focus_started_at = 0.0
        self.theme = CFG.get("theme") or "default"
        self.media_paused = None      # 最近一次播放/暂停由小羽发出后的状态

        self.cur = "idle"            # 逻辑状态
        self.face = "idle"           # 实际绘制帧
        self.trans_from = None       # 过渡起始帧
        self.trans_face_from = "idle"
        self.trans_t = 1.0
        self.trans_start = 0.0
        self.trans_dur = 0.2
        self.breath = 0.0
        self.phase = 0.0
        self._person_cache = {}           # 最终合成的人物帧（含换装色层），按姿态/尺寸缓存
        self._drawn_box_cache = {}        # 当前帧轮廓，拖拽时同一帧不重复 generateAlphaMask
        self.anim_controller = AnimController(self)
        self.music_controller = MusicController(self, lambda k, d=None: CFG.get(k, d))
        self._mask_applied_key = None     # 已经应用到窗口的遮罩 key，轮廓没变不重复 setMask
        self._mask_first_marked = False   # 启动日志只记第一次遮罩完成
        self._paint_first_marked = False  # 启动日志只记第一帧绘制
        self._eye_probe_pos = QPoint(-9999, -9999)
        self.dragging = False
        self.drag_off = QPoint()
        self.mouse_last = QPoint()
        self.mouse_last_move = time.time()
        self.idle_since = time.time()
        self.sleeping = False
        self.deep_sleep = False
        self.sleep_since = 0.0
        self._wake_penalty_at = 0.0
        self._just_woke_until = 0.0
        self._night_hold_until = 0.0
        self._night_auto = False
        self._presence = None
        self._presence_retired = []
        self._presence_worker = None
        self._quitting = False
        self._presence_say_at = 0.0
        self._presence_history = [str(x) for x in (CFG.get("presence_history") or [])
                                  if str(x).strip()][-30:]
        self._life_scene = None
        self._life_start = 0.0
        self._life_until = 0.0
        self._life_next = time.time() + _num(CFG.get("life_every_min", 3), 3, lo=1, hi=180) * 60
        self._life_face = None
        self._life_seen_day = str(CFG.get("life_seen_day") or "")
        self._life_seen = set(CFG.get("life_seen") or [])
        self._life_groups_seen = set(CFG.get("life_groups_seen") or [])
        self._life_last = {str(k): float(v) for k, v in (CFG.get("life_last") or {}).items()
                           if isinstance(v, (int, float))}
        self._life_city = str(CFG.get("city") or "").strip() or life.CITY_FALLBACK
        self._life_online = True
        self._life_battery = None
        self._life_net_at = 0.0
        self.pose_until = 0.0
        self.busy_move = False
        self.scale_h = _num(CFG.get("height"), 300, lo=40, hi=1200)
        self._bound_screen_ids = set()
        self._screen_signals = False
        self._move_anim = None
        self._blink_timer = QTimer(self)
        self._blink_timer.setSingleShot(True)
        self._blink_timer.timeout.connect(self.do_blink)
        self._blink_stage = 0

        # 贴边（扒在屏幕边 / 变成小羽毛）状态机
        self.edge_mode = None        # None / "cling"（左右边探身）/ "head"（底边半边脸探头）/ "wing"（一小片羽毛）
        self.edge_side = None        # "left" / "right" / "bottom"（顶部不吸附）
        self.cling_since = 0.0
        self.wing_center = QPoint()
        self.wing_flash_until = 0.0
        # 羽毛飘落：从贴边位置慢慢落到屏幕最低端，不原地停住
        self.wing_fall_on = False
        self.wing_fall_from = QPoint()
        self.wing_fall_to = QPoint()
        self.wing_fall_t0 = 0.0
        self.wing_fall_dur = 0.0
        self.wing_fall_prog = 0.0
        self.wing_fall_amp = 68.0
        self.wing_angle = 0.0
        self.hover_since = 0.0
        self.sway_phase = 0.0
        self.flip = False
        self.voice_dlg = None
        self.voice_on = False
        self.wake_on = False
        self.wake_ear = None
        self._wake_loading = False
        self.wake_preloaded.connect(self._on_wake_preloaded)
        self._wake_await = False
        self._wake_await_until = 0.0
        self._wake_pending = False
        self._wake_paused = False

        if ensure_display_fit():
            save_cfg(CFG)
        self.apply_settings(first=True)
        STARTUP.mark("settings_applied")
        # 右键菜单首次构建约 0.2 秒；先不挡启动，等首帧出来后再空闲建，
        # 右键若来得更早，contextMenuEvent 里会自己先建。
        self.menu = None
        QTimer.singleShot(1500, self._build_menu_lazy)
        self.build_tray()
        STARTUP.mark("tray_built")
        # 屏幕变化统一走一个 350ms 防抖：换显示器/改分辨率时系统会连发多个信号，
        # 等几何稳定后再重排，避免按中间态把桌宠夹到错误位置。
        self._reflow_pending = False
        self._reflow_timer = QTimer(self)
        self._reflow_timer.setSingleShot(True)
        self._reflow_timer.timeout.connect(self._reflow_for_screen)
        self._bind_screen_signals()
        self._screen_sig = self._screen_signature()
        STARTUP.mark("screen_bound")

        # 定时器：动画主循环 + 按需低频任务（眼神/贴边/剪贴板/键盘节奏合并进主循环）
        self.t_anim = QTimer(self)
        self.t_anim.timeout.connect(self.on_tick)
        self.t_anim.start(180)       # 静止约 5.5fps，且只重绘人物附近；过渡/移动/音乐时升到 30fps
        self._next_eye = time.time() + 0.09
        self._next_edge = time.time() + 0.65
        self._next_clip = time.time() + 0.90
        self._eye_gap = 0.09
        self.t_pose = QTimer(self)
        self.t_pose.timeout.connect(self.maybe_change_pose)
        self.t_pose.start(14000)
        # 遮挡透视：只在鼠标停在她身上时才跑，80ms 一帧查 Ctrl 和鼠标位置
        self._peeking = False
        self._peek_prev_opacity = 1.0
        self.t_peek = QTimer(self)
        self.t_peek.timeout.connect(self._peek_tick)
        self.t_peek.setInterval(80)
        # 隐私遮挡：密码框/锁屏时闭眼停手
        self._secret_mode = False
        self._secret_prev_face = "idle"
        self._secret_at = 0.0
        self._next_privacy = 0.0

        # 分钟巡检：屏幕指纹 / 喝水久坐 / 私教 / 本地模型健康，四个 60 秒任务
        # 合并成一个定时器，减少重复唤醒；旧属性名保留为同一对象，兼容探针。
        self.t_minute = QTimer(self)
        self.t_minute.timeout.connect(self._on_minute_tick)
        self.t_minute.start(60000)
        self.t_screen = self.t_rem = self.t_tutor = self.t_local = self.t_minute
        self.t_idle = QTimer(self)
        self.t_idle.timeout.connect(self.on_idle_check)
        self.t_idle.start(15000)
        # 羽毛飘落动画：30ms 一帧，只有飘落过程中才跑
        self.t_wingfall = QTimer(self)
        self.t_wingfall.timeout.connect(self.on_wing_fall)
        self.t_wingfall.setInterval(30)
        self.next_water = time.time() + CFG["rem_water_min"] * 60
        self.next_sit = time.time() + CFG["rem_sit_min"] * 60
        self.next_eye = time.time() + CFG["rem_eye_min"] * 60
        self.last_hour = time.localtime().tm_hour

        # 剪贴板历史：主循环里每 0.9 秒扫一次，记下新复制的文字
        # 启动时只记 Windows 剪贴板序号，不读正文：既避免和输入法/剪贴板工具抢锁，
        # 也保证启动前已有的内容不会被当成“新复制”写进历史。
        self._clip_last = ""
        self._clip_seq = self._clipboard_sequence()
        # 序号可用时说明启动前的内容已经“已知”；序号不可用时第一次巡检只做基线，
        # 不能把启动前就躺在剪贴板里的旧内容当成“刚复制”写进历史。
        self._clip_ready = self._clip_seq is not None
        # 专注倒计时
        self.t_focus = QTimer(self)
        self.t_focus.timeout.connect(self.on_focus_tick)
        # 只有专注计时真正开始时才启动 1 秒定时器，平时不空转。
        # 键盘节奏/音乐/关心：键盘节奏每帧顺带检查；音乐空闲 3s 一次；关心 30s 一次
        self.t_music = QTimer(self)
        self.t_music.timeout.connect(self.on_music_tick)
        self.t_music.start(3000)
        self.t_care = QTimer(self)
        self.t_care.timeout.connect(self.on_care_tick)
        self.t_care.start(30000)
        self.t_life = QTimer(self)
        self.t_life.timeout.connect(self.on_life_tick)
        self.t_life.start(20000)
        # 内存守护：5 分钟看一次占用，到 96% 自动清一轮并在气泡/托盘提醒
        self.t_mem = QTimer(self)
        self.t_mem.timeout.connect(self.on_mem_tick)
        self.t_mem.start(300000)
        # 省电（空闲 0 帧）、本机 MCP、OBS 透明源：都要等上面的定时器全建好
        self.power_boot()
        self._perf = perf_probe.Sampler(os.path.join(DATA_DIR, "memory.log"))
        QTimer.singleShot(5000, self.mcp_boot)
        QTimer.singleShot(5600, self.live_boot)
        # 豆包联动：等 MCP 起来后再探，发现了就把连接信息摆出来
        QTimer.singleShot(9000, self.doubao_probe_startup)
        self.start_hotkey()
        STARTUP.mark("hotkey_started")
        QTimer.singleShot(1800, self.maybe_show_guide)
        QTimer.singleShot(8000, self.maybe_diary_yesterday)
        self.schedule_blink()
        self.ensure_on_screen()
        STARTUP.mark("before_show")
        self.show()
        STARTUP.mark("first_show")
        if self._mask_applied_key is None:
            # 让首帧先上屏，再把“所有姿态并集”的点击遮罩补上；透明区最多 120ms 不穿透。
            QTimer.singleShot(120, self._apply_mask)
        # numpy 预热会抢 GIL 约 90ms；等首帧上屏后再做，别拖慢启动。
        QTimer.singleShot(2500, self._warmup_sprites)
        QTimer.singleShot(0, lambda: STARTUP.mark("event_loop_first"))
        QTimer.singleShot(260, self.bring_to_front)
        QTimer.singleShot(1200, self._sync_wake)
        QTimer.singleShot(2500, self._restore_reminders)
        QTimer.singleShot(4000, self._prewarm_masks)
        QTimer.singleShot(3000, self._sync_presence)
        threading.Thread(target=self._detect_city, daemon=True).start()
        # 先让窗口和托盘出来；本地 0.3B 预热是后台线程，晚一点再抢 CPU。
        # 第一次聊天仍会按需 ensure_local_model()，不会因为晚预热而没反应。
        QTimer.singleShot(8000, self._prewarm_local)
        QTimer.singleShot(5000, self._cloud_status_notice)
        STARTUP.mark("pet_init_end")

    def _build_menu_lazy(self):
        """首帧上屏后再建右键菜单；用户更早右键时 contextMenuEvent 会自己先建。"""
        if getattr(self, "menu", None) is None:
            self.build_menu()
            STARTUP.mark("menu_lazy_built")


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetInitMixin
