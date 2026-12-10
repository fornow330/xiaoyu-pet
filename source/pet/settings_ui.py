# -*- coding: utf-8 -*-
"""设置面板：从 main.py 整体拆出，靠 build(globals()) 注入依赖。"""

from PyQt5.QtCore import QTime, Qt
from PyQt5.QtWidgets import QDialog, QTimeEdit

_seeded = False


def _ci(value, default=0):
    """配置数值转 int：被改成 "25 分钟"、None、"" 时回落到默认，
    否则打开设置面板会在半路抛 ValueError，窗口根本出不来。"""
    try:
        return int(float(value))
    except Exception:
        try:
            return int(default)
        except Exception:
            return 0


def _seed(ns):
    global _seeded
    g = globals()
    for k, v in (ns or {}).items():
        if not k.startswith("__") and k != "SettingsDialog":
            g[k] = v
    _seeded = True


def build(ns):
    if not _seeded:
        _seed(ns)
    return SettingsDialog

class SettingsDialog(QDialog):
    def __init__(self, pet):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle(PET_NAME + " · 设置 v" + VERSION)
        self.setStyleSheet(STYLE_SET)
        self.resize(*dialog_size(460, 660, pet))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        nav = QHBoxLayout()
        self.cb_jump = QComboBox()
        self.cb_jump.setMinimumWidth(86)
        self.cb_jump.addItem("全部", "")
        self.cb_jump.currentIndexChanged.connect(self._jump_section)
        nav.addWidget(self.cb_jump)
        self.ed_find = QLineEdit()
        self.ed_find.setPlaceholderText("搜设置项，例如：内存 / 语音 / 热键")
        self.ed_find.setClearButtonEnabled(True)
        self.ed_find.textChanged.connect(self._search_section)
        nav.addWidget(self.ed_find, 1)
        outer.addLayout(nav)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(8)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        self._build_display(v)
        self._build_voice(v)
        self._build_chat(v)
        self._build_reminders(v)
        self._build_system(v)
        self._build_focus(v)
        self._build_companion(v)
        self._build_clipboard(v)
        self._build_other(v)
        self._build_hotkeys(v)
        self._build_prompts(v)

        for name in getattr(self, "_sections", {}):
            self.cb_jump.addItem(name, name)

        self._build_actions(outer)

        # 滚轮只滚主滚动条：下拉框/数字框/滑块都不响应滚轮
        self.scroll = scroll
        self._fit_narrow()
        for w in self.findChildren((QComboBox, QSpinBox, QDoubleSpinBox, QSlider, QTimeEdit)):
            w.setFocusPolicy(Qt.StrongFocus)
            w.installEventFilter(self)

        # 点外面就关（有未保存改动先问），脏值判断用打开时的快照
        self._snap = self._values()
        self._asking = False
        attach_outside_close(self)
        self.finished.connect(self._on_finish)
        # 设置窗里就有热键输入框：先清掉可能残留的旧版常驻线程
        self.pet.suspend_hotkey()
        self.finished.connect(lambda _r=0: self.pet.start_hotkey())

    def _build_display(self, v):
        # 显示
        v.addWidget(self._h("显示"))
        row = QHBoxLayout()
        row.addWidget(QLabel("人物高度"))
        # 可调上限＝立绘原尺寸（再大只是拉伸会糊），和滚轮缩放的上限保持一致
        geo = geo_at(self.pet.geometry().center())
        k = self.pet.sprites.char_h / float(self.pet.sprites.canvas_h)
        max_h = int(min(self.pet.sprites.char_h, math.floor(geo.height() * k)))
        min_h = _ci(CFG["scale_min"])
        self._orig_h = int(self.pet.scale_h)
        self.spin_h = QSpinBox()
        self.spin_h.setRange(min_h, max(min_h, max_h))
        self.spin_h.setValue(self._orig_h)          # 显示人物现在的真实高度，不是配置里的旧值
        self.spin_h.setSuffix(" px")
        self.spin_h.valueChanged.connect(self._preview_height)
        row.addWidget(self.spin_h)
        row.addStretch(1)
        v.addLayout(row)
        tip = QLabel("可调 %d–%d px；鼠标停在桌宠上滚轮也能缩放。"
                     % (min_h, max_h))
        tip.setStyleSheet("color:#9a8471;font-size:11px;")
        tip.setWordWrap(True)
        v.addWidget(tip)
        btn_pos = QPushButton("回到右下角")
        btn_pos.clicked.connect(self.pet.reset_position)
        v.addWidget(btn_pos)

        # 领域展开
        v.addWidget(self._h("领域展开"))
        row = QHBoxLayout()
        row.addWidget(QLabel("默认皮肤"))
        self.cb_domain_skin = QComboBox()
        for key in domain.SKIN_ORDER:
            self.cb_domain_skin.addItem(domain.SKINS[key]["name"], key)
        idx = self.cb_domain_skin.findData(CFG.get("domain_skin", "star"))
        self.cb_domain_skin.setCurrentIndex(max(0, idx))
        row.addWidget(self.cb_domain_skin, 1)
        v.addLayout(row)
        self.cb_domain_intro = QCheckBox("展开时播放 4.6 秒开场动画")
        self.cb_domain_intro.setChecked(bool(CFG.get("domain_intro", True)))
        v.addWidget(self.cb_domain_intro)
        row = QHBoxLayout()
        row.addWidget(QLabel("无操作自动展开"))
        self.sp_domain_auto = QSpinBox()
        self.sp_domain_auto.setRange(0, 180)
        self.sp_domain_auto.setSpecialValueText("不自动展开")
        self.sp_domain_auto.setValue(_ci(CFG.get("domain_auto_open", 5), 5))
        self.sp_domain_auto.setSuffix(" 分钟")
        row.addWidget(self.sp_domain_auto)
        row.addStretch(1)
        v.addLayout(row)
        tip_domain = QLabel("口令：领域展开 / 领域收起 / 星海 / 雨夜 / 极光。")
        tip_domain.setStyleSheet("color:#9a8471;font-size:11px;")
        tip_domain.setWordWrap(True)
        v.addWidget(tip_domain)


    def _build_voice(self, v):
        # 语音
        v.addWidget(self._h("语音播报"))
        self.cb_tts = QCheckBox("提醒时语音播报")
        self.cb_tts.setChecked(bool(CFG["tts_enabled"]))
        v.addWidget(self.cb_tts)
        self.cb_chat_tts = QCheckBox("聊天 / 语音唤醒回复必定朗读")
        self.cb_chat_tts.setChecked(True)
        self.cb_chat_tts.setEnabled(False)
        v.addWidget(self.cb_chat_tts)
        self.cb_wake = QCheckBox("语音唤醒（说「小羽」叫醒）")
        self.cb_wake.setChecked(bool(CFG.get("voice_wake", False)))
        v.addWidget(self.cb_wake)
        row = QHBoxLayout()
        row.addWidget(QLabel("引擎"))
        self.cb_engine = QComboBox()
        self.cb_engine.addItem("edge-tts（在线·甜美女声）", "edge")
        self.cb_engine.addItem("关闭", "off")
        idx = self.cb_engine.findData(CFG["tts_engine"])
        self.cb_engine.setCurrentIndex(max(0, idx))
        row.addWidget(self.cb_engine)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("声音"))
        self.cb_voice = QComboBox()
        row.addWidget(self.cb_voice, 1)
        v.addLayout(row)
        self.cb_engine.currentIndexChanged.connect(self._fill_voice_combo)
        self._fill_voice_combo()
        row = QHBoxLayout()
        row.addWidget(QLabel("语速"))
        self.sl_rate = QSlider(Qt.Horizontal)
        self.sl_rate.setRange(-20, 40)
        self.sl_rate.setValue(_ci(CFG["tts_rate"]))
        row.addWidget(self.sl_rate, 1)
        v.addLayout(row)
        row_cache = QHBoxLayout()
        row_cache.addWidget(QLabel("语音缓存上限"))
        self.sp_cache_mb = QSpinBox()
        self.sp_cache_mb.setRange(50, 2048)
        self.sp_cache_mb.setSuffix(" MB")
        self.sp_cache_mb.setValue(_ci(CFG.get("tts_cache_mb", 1024)))
        row_cache.addWidget(self.sp_cache_mb, 1)
        btn_cache = QPushButton("立即清理")
        btn_cache.clicked.connect(lambda: QMessageBox.information(
            self, PET_NAME, "清理了 %d 个最久没用的语音文件。" %
            clean_tts_cache(self.sp_cache_mb.value())))
        row_cache.addWidget(btn_cache)
        v.addLayout(row_cache)
        btn_try = QPushButton("试听：「主人，记得喝水哦～」")
        btn_try.clicked.connect(self.try_voice)
        v.addWidget(btn_try)


    def _build_chat(self, v):
        # 对话
        v.addWidget(self._h("对话"))
        row = QHBoxLayout()
        row.addWidget(QLabel("模式"))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("内置本地模型（0.3B，离线）", "local_model")
        self.cb_mode.addItem("调用云端大模型 API", "api")
        idx = self.cb_mode.findData(CFG["api_mode"])
        self.cb_mode.setCurrentIndex(max(0, idx))
        self.cb_mode.currentIndexChanged.connect(self._on_mode_changed)
        row.addWidget(self.cb_mode)
        v.addLayout(row)
        lb_mode_tip = QLabel("默认离线跑 0.3B 小模型，接不住时用预置台词；"
                             "要推理、查事实、写长文时自动转云端。")
        lb_mode_tip.setWordWrap(True)
        lb_mode_tip.setStyleSheet("color:#9a7f70;")
        v.addWidget(lb_mode_tip)
        self.cb_auto_cloud = QCheckBox("模型失败时自动换一路再试（本地 ↔ 云端）")
        self.cb_auto_cloud.setChecked(bool(CFG.get("auto_cloud_fallback", True)))
        v.addWidget(self.cb_auto_cloud)

        # API 四项单独装一个容器：只有“调用大模型 API”时显示
        self.api_box = QWidget()
        api = QVBoxLayout(self.api_box)
        api.setContentsMargins(0, 0, 0, 0)
        api.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(QLabel("预设"))
        self.cb_preset = QComboBox()
        # 不再内置共享额度；讯飞星火只保留地址模板，Key 必须自己填。
        self.cb_preset.addItem(
            "讯飞星火（需自备 Key）",
            (BUILTIN_API_BASE, BUILTIN_API_MODEL, ""))
        self.cb_preset.addItem("豆包 · 火山方舟", ("https://ark.cn-beijing.volces.com/api/v3",
                                                 "doubao-seed-1-6-250615"))
        self.cb_preset.addItem("DeepSeek", ("https://api.deepseek.com/v1", "deepseek-chat"))
        self.cb_preset.addItem("自定义（OpenAI 兼容）", ("__custom__", "", ""))
        want = str(CFG.get("api_preset") or "")
        idx = self.cb_preset.count() - 1
        if want and want != "__custom__":
            for i in range(self.cb_preset.count()):
                data = self.cb_preset.itemData(i)
                if data and data[0] == want:
                    idx = i
                    break
        elif not want:
            base = (CFG["api_base"] or "").rstrip("/")
            for i in range(self.cb_preset.count() - 1):
                data = self.cb_preset.itemData(i)
                if data and data[0].rstrip("/") == base:
                    idx = i
                    break
        self.cb_preset.setCurrentIndex(idx)
        self.cb_preset.currentIndexChanged.connect(self.apply_preset)
        row.addWidget(self.cb_preset, 1)
        api.addLayout(row)
        api.addWidget(QLabel("Base URL"))
        self.ed_base = QLineEdit(CFG["api_base"])
        api.addWidget(self.ed_base)
        api.addWidget(QLabel("API Key"))
        self.ed_key = QLineEdit(CFG["api_key"])
        self.ed_key.setEchoMode(QLineEdit.Password)
        self.ed_key.setPlaceholderText("填你自己的 Key；本项目不再内置共享额度")
        api.addWidget(self.ed_key)
        lb_key_tip = QLabel("云端 Key 只保存在本机；本项目不再随包内置共享 Key。")
        lb_key_tip.setStyleSheet("color:#9a7f70;")
        api.addWidget(lb_key_tip)
        self.lb_key_tip = lb_key_tip
        self._sync_key_tip()
        api.addWidget(QLabel("模型 / 接入点"))
        self.ed_model = QLineEdit(CFG["api_model"])
        api.addWidget(self.ed_model)
        row_test = QHBoxLayout()
        self.btn_test = QPushButton("测试接口")
        self.btn_test.clicked.connect(self._test_api)
        row_test.addWidget(self.btn_test)
        self.lb_test = QLabel("改完点一下，能通就说明地址、Key、模型都对得上。")
        self.lb_test.setWordWrap(True)
        self.lb_test.setStyleSheet("color:#9a7f70;font-size:11px;")
        row_test.addWidget(self.lb_test, 1)
        api.addLayout(row_test)
        for _w in (self.ed_base, self.ed_key, self.ed_model):
            _w.textEdited.connect(self._mark_custom_preset)
        self.cb_tools = QCheckBox("允许小羽动手（开应用 / 截图 / 音量等）")
        self.cb_tools.setChecked(bool(CFG.get("ai_tools", True)))
        api.addWidget(self.cb_tools)
        lb_tools_tip = QLabel("只开放低风险动作；删文件、发消息、付款、安装、上传不会自动做。")
        lb_tools_tip.setWordWrap(True)
        lb_tools_tip.setStyleSheet("color:#9a7f70;")
        api.addWidget(lb_tools_tip)
        v.addWidget(self.api_box)

        self.lb_local = QLabel(local_llm.status_text())
        self.lb_local.setWordWrap(True)
        self.lb_local.setStyleSheet("color:#9a7f70;")
        v.addWidget(self.lb_local)
        self._sync_mode_fields()


    def _build_reminders(self, v):
        # 提醒
        v.addWidget(self._h("提醒"))
        row = QHBoxLayout()
        self.cb_water = QCheckBox("喝水提醒，每")
        self.cb_water.setChecked(bool(CFG["rem_water"]))
        self.sp_water = QSpinBox()
        self.sp_water.setRange(10, 180)
        self.sp_water.setValue(_ci(CFG["rem_water_min"]))
        self.sp_water.setSuffix(" 分钟")
        row.addWidget(self.cb_water)
        row.addWidget(self.sp_water)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        self.cb_sit = QCheckBox("久坐提醒，每")
        self.cb_sit.setChecked(bool(CFG["rem_sit"]))
        self.sp_sit = QSpinBox()
        self.sp_sit.setRange(20, 240)
        self.sp_sit.setValue(_ci(CFG["rem_sit_min"]))
        self.sp_sit.setSuffix(" 分钟")
        row.addWidget(self.cb_sit)
        row.addWidget(self.sp_sit)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        self.cb_eye = QCheckBox("护眼提醒（20-20-20），每")
        self.cb_eye.setChecked(bool(CFG["rem_eye"]))
        self.sp_eye = QSpinBox()
        self.sp_eye.setRange(5, 120)
        self.sp_eye.setValue(_ci(CFG["rem_eye_min"]))
        self.sp_eye.setSuffix(" 分钟")
        row.addWidget(self.cb_eye)
        row.addWidget(self.sp_eye)
        row.addStretch(1)
        v.addLayout(row)
        self.cb_battery = QCheckBox("低电量提醒（<20%，无电池跳过）")
        self.cb_battery.setChecked(bool(CFG.get("battery_alert", True)))
        v.addWidget(self.cb_battery)
        # 夜间静默原来藏在配置里没有入口：补一个开关和起止时间，默认保持 23:00–07:00。
        self.cb_quiet = QCheckBox("夜间静默（只压普通气泡，健康提醒照常）")
        self.cb_quiet.setChecked(bool(CFG.get("quiet_on", True)))
        v.addWidget(self.cb_quiet)
        row = QHBoxLayout()
        row.addWidget(QLabel("从"))
        self.tm_quiet_start = QTimeEdit()
        self.tm_quiet_start.setDisplayFormat("HH:mm")
        t = QTime.fromString(str(CFG.get("quiet_start") or ""), "HH:mm")
        self.tm_quiet_start.setTime(t if t.isValid() else QTime(23, 0))
        row.addWidget(self.tm_quiet_start)
        row.addWidget(QLabel("到"))
        self.tm_quiet_end = QTimeEdit()
        self.tm_quiet_end.setDisplayFormat("HH:mm")
        t = QTime.fromString(str(CFG.get("quiet_end") or ""), "HH:mm")
        self.tm_quiet_end.setTime(t if t.isValid() else QTime(7, 0))
        row.addWidget(self.tm_quiet_end)
        row.addStretch(1)
        v.addLayout(row)
        self.tm_quiet_start.setEnabled(self.cb_quiet.isChecked())
        self.tm_quiet_end.setEnabled(self.cb_quiet.isChecked())
        self.cb_quiet.toggled.connect(self.tm_quiet_start.setEnabled)
        self.cb_quiet.toggled.connect(self.tm_quiet_end.setEnabled)
        self.cb_hour = QCheckBox("整点报时")
        self.cb_hour.setChecked(bool(CFG["rem_hour"]))
        v.addWidget(self.cb_hour)
        # 提醒组用一张小表驱动保存和脏检查，新增提醒项只改这里。
        self._reminder_specs = (
            ("rem_water", self.cb_water, "checked"),
            ("rem_water_min", self.sp_water, "value"),
            ("rem_sit", self.cb_sit, "checked"),
            ("rem_sit_min", self.sp_sit, "value"),
            ("rem_eye", self.cb_eye, "checked"),
            ("rem_eye_min", self.sp_eye, "value"),
            ("battery_alert", self.cb_battery, "checked"),
            ("quiet_on", self.cb_quiet, "checked"),
            ("quiet_start", self.tm_quiet_start, "time"),
            ("quiet_end", self.tm_quiet_end, "time"),
            ("rem_hour", self.cb_hour, "checked"),
        )


    def _build_system(self, v):
        # 系统
        v.addWidget(self._h("系统"))
        self.cb_mem_guard = QCheckBox("内存守护：90% 预警，96% 自动清理并提醒")
        self.cb_mem_guard.setChecked(bool(CFG.get("mem_guard", True)))
        v.addWidget(self.cb_mem_guard)
        row = QHBoxLayout()
        row.addWidget(QLabel("不清理"))
        self.ed_mem_white = QLineEdit(", ".join(CFG.get("mem_guard_whitelist") or []))
        self.ed_mem_white.setPlaceholderText("白名单进程名，逗号分隔，如 chrome.exe, Code.exe")
        row.addWidget(self.ed_mem_white, 1)
        v.addLayout(row)


    def _build_focus(self, v):
        # 专注（番茄钟）
        v.addWidget(self._h("专注"))
        row = QHBoxLayout()
        row.addWidget(QLabel("专注时长"))
        self.sp_focus = QSpinBox()
        self.sp_focus.setRange(5, 120)
        self.sp_focus.setValue(_ci(CFG.get("focus_min", 25)))
        self.sp_focus.setSuffix(" 分钟")
        row.addWidget(self.sp_focus)
        row.addStretch(1)
        v.addLayout(row)
        tip_focus = QLabel("专注期间她不出声、不提醒；右键菜单里开始/结束。")
        tip_focus.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(tip_focus)


    def _build_companion(self, v):
        v.addWidget(self._h("陪伴"))
        self.cb_sense = QCheckBox("敲键盘时轻轻跟着晃")
        self.cb_sense.setChecked(bool(CFG.get("input_aware", True)))
        v.addWidget(self.cb_sense)
        self.cb_music = QCheckBox("音乐响起时摇摆")
        self.cb_music.setChecked(bool(CFG.get("music_dance", True)))
        v.addWidget(self.cb_music)
        self.cb_care = QCheckBox("长时间专注或深夜时轻声关心")
        self.cb_care.setChecked(bool(CFG.get("care_on", True)))
        v.addWidget(self.cb_care)
        row_life = QHBoxLayout()
        self.cb_life = QCheckBox("偶尔做点生活小事")
        self.cb_life.setChecked(bool(CFG.get("life_on", True)))
        row_life.addWidget(self.cb_life)
        row_life.addSpacing(12)
        lb_life = QLabel("每")
        lb_life.setStyleSheet("color:#6b5244;font-size:12px;")
        row_life.addWidget(lb_life)
        self.sp_life = QSpinBox()
        self.sp_life.setRange(1, 60)
        self.sp_life.setValue(_ci(CFG.get("life_every_min", 3)))
        self.sp_life.setSuffix(" 分钟")
        self.sp_life.setFixedWidth(92)
        row_life.addWidget(self.sp_life)
        row_life.addStretch(1)
        v.addLayout(row_life)
        self.cb_city = QCheckBox("自动猜城市（下次启动生效）")
        self.cb_city.setToolTip("会请求 ipapi / ipinfo 获取大致城市，不发送其他信息")
        self.cb_city.setChecked(bool(CFG.get("city_auto_detect", False)))
        v.addWidget(self.cb_city)
        self.cb_ocr = QCheckBox("看懂当前窗口（本地 OCR）")
        self.cb_ocr.setChecked(bool(CFG.get("ocr_on", False)))
        v.addWidget(self.cb_ocr)
        tip_ocr = QLabel("只读前台窗口，不存截图；登录/支付/密码类窗口自动跳过。")
        tip_ocr.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(tip_ocr)
        self.lb_aff = QLabel(self.pet.affinity_text())
        self.lb_aff.setStyleSheet("color:#9a8471;font-size:11px;")
        self.lb_aff.setWordWrap(True)
        v.addWidget(self.lb_aff)
        btn_mem = QPushButton("小羽记得")
        btn_mem.clicked.connect(self.pet.open_memory)
        v.addWidget(btn_mem)


    def _build_clipboard(self, v):
        v.addWidget(self._h("剪贴板"))
        self.cb_clip = QCheckBox("记录剪贴板历史（仅本机，可清空）")
        self.cb_clip.setChecked(bool(CFG.get("clip_on", False)))
        v.addWidget(self.cb_clip)
        self.cb_clip_sys = QCheckBox("改用系统 Win+V（不再自己记录）")
        self.cb_clip_sys.setChecked(bool(CFG.get("clip_system", False)))
        v.addWidget(self.cb_clip_sys)
        self.cb_clip_sys.toggled.connect(
            lambda on: self.cb_clip.setEnabled(not on))
        self.cb_clip.setEnabled(not self.cb_clip_sys.isChecked())


    def _build_other(self, v):
        # 其他
        v.addWidget(self._h("其他"))
        self.cb_roam = QCheckBox("闲置时自己溜达")
        self.cb_roam.setChecked(bool(CFG["roam"]))
        v.addWidget(self.cb_roam)
        self.cb_top = QCheckBox("总在最前面")
        self.cb_top.setChecked(bool(CFG["stay_on_top"]))
        v.addWidget(self.cb_top)


    def _build_hotkeys(self, v):
        # 热键
        v.addWidget(self._h("热键"))
        tip_hk = QLabel("点框后直接按组合键（如 Ctrl+Shift+A、Alt+F2），留空＝不用这个热键；"
                        "保存时只检查一次是否被占用，不常驻监听，可在「一键自检」里复查。")
        tip_hk.setStyleSheet("color:#9a8471;font-size:11px;")
        tip_hk.setWordWrap(True)
        v.addWidget(tip_hk)
        hk_cur = self.pet.hotkey_map()
        self.ed_hk = {}
        for key, name, desc in HOTKEY_ACTIONS:
            row = QHBoxLayout()
            lb = QLabel(name)
            lb.setFixedWidth(64)
            row.addWidget(lb)
            ed = QtWidgets.QKeySequenceEdit()
            seq = hk_cur.get(key, "")
            ed.setKeySequence(QtGui.QKeySequence(seq) if seq else QtGui.QKeySequence())
            ed.setToolTip(desc)
            row.addWidget(ed, 1)
            btn_clear = QPushButton("清除")
            btn_clear.setFixedWidth(48)
            btn_clear.clicked.connect(lambda _=False, e=ed: e.setKeySequence(QtGui.QKeySequence()))
            row.addWidget(btn_clear)
            v.addLayout(row)
            self.ed_hk[key] = ed
        btn_hk_def = QPushButton("恢复默认热键")
        btn_hk_def.clicked.connect(self.restore_default_hotkeys)
        v.addWidget(btn_hk_def)


    def _build_prompts(self, v):
        # 提示词 / 台词库：默认折叠，免得设置页一打开就是几十个输入框
        v.addWidget(self._h("提示词 / 台词库"))
        bar_prompt = QHBoxLayout()
        lb_prompt_tip = QLabel("默认折叠；要改她说话的口吻时再展开。")
        lb_prompt_tip.setStyleSheet("color:#9a8471;font-size:11px;")
        bar_prompt.addWidget(lb_prompt_tip, 1)
        self.btn_prompt_toggle = QPushButton("展开编辑")
        self.btn_prompt_toggle.setCheckable(True)
        self.btn_prompt_toggle.setFixedWidth(96)
        self.btn_prompt_toggle.toggled.connect(self._toggle_prompt_panel)
        bar_prompt.addWidget(self.btn_prompt_toggle)
        v.addLayout(bar_prompt)
        self.prompt_box = QWidget()
        bv = QVBoxLayout(self.prompt_box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        v.addWidget(self.prompt_box)
        self.prompt_box.setVisible(False)
        tip2 = QLabel("一行一句，用到时随机挑一句；改完点最下面「保存」生效。")
        tip2.setStyleSheet("color:#9a8471;font-size:11px;")
        tip2.setWordWrap(True)
        bv.addWidget(tip2)
        btn_reset_all = QPushButton("提示词 / 台词库 全部恢复默认")
        btn_reset_all.clicked.connect(self.reset_prompts_all)
        bv.addWidget(btn_reset_all)
        self.prompt_editors = {}
        for gkey, gname, items in PROMPT_SPECS:
            lbg = QLabel(gname)
            lbg.setStyleSheet("color:#8a6a55;font-weight:600;font-size:12px;margin-top:8px;")
            bv.addWidget(lbg)
            for key, label, _lines in items:
                lb = QLabel(label)
                lb.setStyleSheet("color:#6b5a4a;font-size:11px;")
                bv.addWidget(lb)
                ed = QPlainTextEdit()
                text0 = "\n".join(prompt_lines(key))
                ed.setPlainText(text0)
                h0 = self._fit_edit_height(text0, 26, 120)
                ed.setFixedHeight(h0)
                ed.setTabChangesFocus(True)
                self._wire_auto_edit(ed, h0)
                bv.addWidget(ed)
                self.prompt_editors[key] = ed

        # 台词库（喂给本地小模型的口吻样例，也是模型接不住时的兜底句子）
        lbp = QLabel("台词库（本地小模型的口吻样例）")
        lbp.setStyleSheet("color:#8a6a55;font-weight:600;font-size:12px;margin-top:12px;")
        bv.addWidget(lbp)
        tip3 = QLabel("一行一句；这些句子会当口吻样例喂给本地小模型，模型接不住时按「兜底」随机挑一句。")
        tip3.setStyleSheet("color:#9a8471;font-size:11px;")
        tip3.setWordWrap(True)
        bv.addWidget(tip3)
        self.persona_editors = {}
        for i, (cat, cname, chint) in enumerate(PERSONA_CATS):
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(2)
            lb = QLabel("%s（%s）" % (cname, chint))
            lb.setStyleSheet("color:#6b5a4a;font-size:11px;")
            cv.addWidget(lb)
            ed = QPlainTextEdit()
            text0 = "\n".join(persona_lines(cat))
            ed.setPlainText(text0)
            h0 = self._fit_edit_height(text0, 26, 128)
            ed.setFixedHeight(h0)
            ed.setTabChangesFocus(True)
            self._wire_auto_edit(ed, h0)
            cv.addWidget(ed)
            bv.addWidget(cell)
            self.persona_editors[cat] = ed


    def _build_actions(self, outer):
        row = QHBoxLayout()
        btn_default = QPushButton("默认")
        btn_default.setToolTip("恢复外观与行为默认值；API Key、记忆、计划不动")
        btn_default.clicked.connect(self.restore_defaults)
        row.addWidget(btn_default)
        btn_export_cfg = QPushButton("导出")
        btn_export_cfg.setToolTip("导出当前配置为 JSON")
        btn_export_cfg.clicked.connect(self.export_config)
        row.addWidget(btn_export_cfg)
        btn_import_cfg = QPushButton("导入")
        btn_import_cfg.setToolTip("从 JSON 导入配置")
        btn_import_cfg.clicked.connect(self.import_config)
        row.addWidget(btn_import_cfg)
        row.addStretch(1)
        btn_ok = QPushButton("保存")
        btn_ok.clicked.connect(self.save)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        outer.addLayout(row)


    def _jump_section(self, *_):
        name = self.cb_jump.currentData()
        box = getattr(self, "_sections", {}).get(name)
        if box is not None:
            if name == "提示词 / 台词库":
                self.btn_prompt_toggle.setChecked(True)
            self.scroll.ensureWidgetVisible(box, 0, 12)

    def _search_section(self, text):
        q = (text or "").strip().lower()
        if not q:
            self.ed_find.setStyleSheet("")
            return
        hit_widget = None
        # 先走常用别名：没显示出来之前控件几何还没算，按坐标找会落到最后一组。
        aliases = {"内存": "系统", "清理": "系统", "语音": "语音播报",
                   "声音": "语音播报", "模型": "对话", "api": "对话",
                   "热键": "热键", "快捷键": "热键", "提醒": "提醒",
                   "陪伴": "陪伴", "专注": "专注", "剪贴板": "剪贴板",
                   "领域": "领域展开", "提示词": "提示词 / 台词库",
                   "人格": "提示词 / 台词库"}
        for key, sec in aliases.items():
            if (q in key or key in q) and self.cb_jump.findData(sec) >= 0:
                self.ed_find.setStyleSheet("")
                self.cb_jump.setCurrentIndex(self.cb_jump.findData(sec))
                if sec == "提示词 / 台词库":
                    self.btn_prompt_toggle.setChecked(True)
                self.scroll.ensureWidgetVisible(self._sections[sec], 0, 12)
                return
        for typ in (QLabel, QPushButton, QCheckBox, QRadioButton, QComboBox,
                    QSpinBox, QDoubleSpinBox, QLineEdit):
            for w in self.findChildren(typ):
                try:
                    txt = w.text() or ""
                except Exception:
                    txt = w.currentText() if isinstance(w, QComboBox) else ""
                if q in (txt or "").lower() or q in (w.toolTip() or "").lower():
                    hit_widget = w
                    break
            if hit_widget is not None:
                break
        if hit_widget is None:
            self.ed_find.setStyleSheet("border:1px solid #c46a55;")
            return
        self.ed_find.setStyleSheet("")
        # 控件不在 _h 的 box 里：按纵坐标找它上方最近的分组标题。
        inner = self.scroll.widget()
        hit_name = None
        hit_y = hit_widget.mapTo(inner, QPoint(0, 0)).y()
        for name, box in getattr(self, "_sections", {}).items():
            y = box.mapTo(inner, QPoint(0, 0)).y()
            if y <= hit_y:
                hit_name = name
        if hit_name is None:
            for name, box in getattr(self, "_sections", {}).items():
                self.scroll.ensureWidgetVisible(box, 0, 12)
                break
            return
        idx = self.cb_jump.findData(hit_name)
        if idx >= 0:
            self.cb_jump.setCurrentIndex(idx)
        self.scroll.ensureWidgetVisible(self._sections[hit_name], 0, 12)

    def restore_defaults(self):
        if QMessageBox.question(
                self, "恢复默认",
                "恢复外观/语音/提醒/系统的默认值？\nAPI Key、记忆、私教计划、热键不动。",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            return
        for key in ("height", "tts_enabled", "tts_engine", "tts_voice", "tts_rate",
                    "speak_chat", "bubble_sec", "bubble_cooldown_sec",
                    "mem_guard", "mem_guard_percent", "mem_guard_warn_percent",
                    "quiet_start", "quiet_end",
                    "auto_cloud_fallback", "tts_cache_mb", "tutor_lookback_days"):
            if key in DEFAULT_CFG:
                CFG[key] = DEFAULT_CFG[key]
        save_cfg()
        log_action("设置", "恢复默认", "外观/语音/提醒/系统默认值", "ok")
        QMessageBox.information(self, PET_NAME, "已恢复默认；窗口会自动关闭，重新打开即可看到。")
        self._snap = self._values()
        self.reject()

    def export_config(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出配置",
            os.path.join(os.path.expanduser("~"),
                         "小羽配置_%s.json" % time.strftime("%Y%m%d")),
            "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(CFG, f, ensure_ascii=False, indent=2)
            log_action("设置", "导出配置", path, "ok")
            QMessageBox.information(self, PET_NAME, "已导出：\n" + path)
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "导出失败：%s" % e)

    def import_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "导入配置", os.path.expanduser("~"), "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("不是配置对象")
            if QMessageBox.question(
                    self, "导入配置",
                    "把这份配置覆盖到当前设置？\n会保留当前记忆和私教计划。",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No) != QMessageBox.Yes:
                return
            # 对话框承诺“保留当前记忆和私教计划”，这里就必须真的保住：
            # 导入的文件里通常带着旧机器的 memory/notes，直接 update 会把本机记忆冲掉。
            keep_keys = ("memory", "reminders", "notes", "action_history",
                         "tutor_plan", "first_day", "affinity",
                         "memory_on", "install_id")
            kept = {k: CFG.get(k) for k in keep_keys if k in CFG}
            CFG.update(data)
            CFG.update(kept)
            _sanitize_cfg(CFG)
            save_cfg()
            log_action("设置", "导入配置", path, "ok")
            QMessageBox.information(self, PET_NAME, "已导入；部分外观改动重启后生效。")
            self._snap = self._values()
            self.reject()
        except Exception as e:
            QMessageBox.warning(self, PET_NAME, "导入失败：%s" % e)

    def _fit_narrow(self):
        """设置页只上下滚：长提示换行、下拉框按内容缩，不让任何控件把页面撑出横向滚动。"""
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        for cb in self.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(8)
            cb.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        for lb in self.findChildren(QLabel):
            if lb.minimumWidth() > 0 or lb.maximumWidth() < 16777215:
                continue
            if len(lb.text()) >= 16:
                lb.setWordWrap(True)
            lb.setMinimumWidth(0)

    def restore_default_hotkeys(self):
        for key, _n, _d in HOTKEY_ACTIONS:
            seq = DEFAULT_CFG["hotkeys"].get(key, "")
            self.ed_hk[key].setKeySequence(QtGui.QKeySequence(seq) if seq else QtGui.QKeySequence())

    def reset_prompts_all(self):
        for key, ed in self.prompt_editors.items():
            ed.blockSignals(True)
            ed.setPlainText("\n".join(DEFAULT_PROMPTS[key]))
            ed.blockSignals(False)
            h = self._fit_edit_height(ed.toPlainText(), 26, 120)
            ed._auto_base_h = h
            ed.setFixedHeight(h)
        for cat, ed in self.persona_editors.items():
            ed.blockSignals(True)
            ed.setPlainText("\n".join(DEFAULT_PERSONA[cat]))
            ed.blockSignals(False)
            h = self._fit_edit_height(ed.toPlainText(), 26, 128)
            ed._auto_base_h = h
            ed.setFixedHeight(h)

    def _preview_height(self, val):
        """数字框一改，桌宠立刻跟着变高矮（先不写配置，取消能退回去）。"""
        try:
            self.pet.apply_scale(int(val))
        except Exception:
            softlog.log_exception('settings_ui.SettingsDialog._preview_height@712', gap=60)
            pass

    def _on_finish(self, result):
        if result == 0:                      # 取消 / 点外面没保存：恢复到打开时的高度
            try:
                self.pet.apply_scale(self._orig_h)
            except Exception:
                softlog.log_exception('settings_ui.SettingsDialog._on_finish@719', gap=60)
                pass

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Wheel and isinstance(
                obj, (QComboBox, QSpinBox, QDoubleSpinBox, QSlider)):
            # 不消费滚轮，而是把它转给外层滚动条 —— 鼠标停在下拉框上滚也能翻页
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.value() - ev.angleDelta().y())
            return True
        if isinstance(obj, QPlainTextEdit) and ev.type() in (QtCore.QEvent.FocusIn,
                                                             QtCore.QEvent.FocusOut):
            self._auto_edit_height(obj, ev.type() == QtCore.QEvent.FocusIn)
            return False
        return super().eventFilter(obj, ev)

    def _wire_auto_edit(self, ed, base_h):
        """多行编辑框：内容超过 3 行时，获得焦点自动撑高，失焦回到常规高度。"""
        ed._auto_base_h = int(base_h)
        ed.installEventFilter(self)

    def _auto_edit_height(self, ed, focused):
        base = int(getattr(ed, "_auto_base_h", ed.height()))
        if focused:
            doc = ed.document()
            spacing = max(1, ed.fontMetrics().lineSpacing())
            rows = doc.size().height() / float(spacing)
            if rows <= 3.2:
                want = base
            else:
                want = max(base, min(320, int(doc.size().height()) + 12))
        else:
            want = self._fit_edit_height(ed.toPlainText(), 26, 120)
            ed._auto_base_h = want
        if ed.height() != want:
            ed.setFixedHeight(want)

    def _fit_edit_height(self, text0, chars_per_line=26, max_h=120):
        """按每行大约能放多少字，估算编辑框要几行高，避免出现内部滚动条把句子藏起来。"""
        rows = 0
        for s in (text0 or "").splitlines() or [""]:
            rows += max(1, (len(s) + chars_per_line - 1) // chars_per_line)
        return max(50, min(max_h, 22 + 18 * rows))

    def _toggle_prompt_panel(self, on):
        self.prompt_box.setVisible(bool(on))
        self.btn_prompt_toggle.setText("收起" if on else "展开编辑")

    def _h(self, t):
        """分组小标题；除第一组外，上面都加一条细分隔线，把不同分类隔开。"""
        box = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        if getattr(self, "_h_count", 0) > 0:
            line = QtWidgets.QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background:#e6cfc2;border:none;")
            col.addWidget(line)
        lb = QLabel(t)
        lb.setProperty("class", "h")
        lb.setStyleSheet("color:#b06a52;font-weight:600;margin-top:10px;")
        col.addWidget(lb)
        self._h_count = getattr(self, "_h_count", 0) + 1
        if not hasattr(self, "_sections"):
            self._sections = {}
        self._sections[t] = box
        if hasattr(self, "cb_jump") and self.cb_jump.count() <= 1:
            pass
        return box

    def apply_preset(self, i):
        data = self.cb_preset.itemData(i)
        if not data or data[0] == "__custom__":
            self._sync_key_tip()
            return
        self.ed_base.setText(data[0])
        self.ed_model.setText(data[1])
        if len(data) > 2 and data[2]:
            self.ed_key.setText(data[2])
        self._sync_key_tip()

    def _test_api(self):
        """当场打一次接口：地址/Key/模型名错在哪，比让她“不回话”直观。

        请求放后台线程里跑，界面只开一个 150ms 的轮询等结果：以前同步等
        15 秒，整个设置窗都点不动，看着像卡死了。
        """
        if getattr(self, "_test_busy", False):
            return
        import json as _json
        import threading as _th
        import urllib.error as _uerr
        import urllib.request as _ureq
        from PyQt5.QtCore import QTimer as _QTimer
        base = self.ed_base.text().strip().rstrip("/")
        key = self.ed_key.text().strip()
        model = self.ed_model.text().strip()
        if not base or not key or not model:
            self.lb_test.setText("先填好 Base URL、API Key 和模型名。")
            return
        if not base.startswith(("http://", "https://")):
            self.lb_test.setText("Base URL 要以 http:// 或 https:// 开头。")
            return
        url = base + ("" if base.endswith("/chat/completions") else "/chat/completions")
        payload = {"model": model,
                   "messages": [{"role": "user", "content": "用一句话说你好"}],
                   "temperature": 0.5, "max_tokens": 300, "stream": False,
                   # 推理型模型不关思考会把 300 token 全烧在思维链上，测出来只有
                   # 一段思考过程；关掉后一句话很快就回来。老接口则由下面退回。
                   "enable_thinking": False}
        self.lb_test.setText("测试中…（最多等 15 秒，可以继续改别的）")
        self.btn_test.setEnabled(False)
        self._test_busy = True
        res = {"done": False, "text": "", "code": None, "body": "", "err": "", "model": model}

        def _work():
            # 模型名核对也要联网拉列表，同样放进线程，别让界面先卡一轮。
            try:
                fixer = globals().get("resolve_model_id")
                if callable(fixer):
                    fixed = fixer(base, key, model)
                    if fixed and fixed != model:
                        res["model"] = fixed
                        payload["model"] = fixed
            except Exception:
                if "softlog" in globals():
                    softlog.log_exception("settings.test_fix_model", gap=60)
            try:
                def _send():
                    req = _ureq.Request(
                        url, data=_json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json",
                                 "Authorization": "Bearer " + key})
                    with _ureq.urlopen(req, timeout=15) as r:
                        return _json.loads(r.read().decode("utf-8", "ignore"))

                try:
                    data = _send()
                except _uerr.HTTPError as e:
                    if e.code in (400, 422) and payload.pop("enable_thinking", None) is not None:
                        data = _send()      # 这接口不认开关，去掉再测一次
                    else:
                        raise
                msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
                res["text"] = (str(msg.get("content") or "").strip()
                               or str(msg.get("reasoning_content") or "").strip())
                res["tokens"] = (data.get("usage") or {}).get("completion_tokens", "?")
            except _uerr.HTTPError as e:
                res["code"] = e.code
                try:
                    res["body"] = e.read().decode("utf-8", "ignore")[:120]
                except Exception:
                    if "softlog" in globals():
                        softlog.log_exception("settings.test_api_body", gap=60)
            except Exception as e:
                res["err"] = "%s: %s" % (type(e).__name__, str(e)[:80])
            finally:
                res["done"] = True

        _th.Thread(target=_work, name="api-test", daemon=True).start()
        timer = _QTimer(self)
        timer.setInterval(150)

        def _poll():
            # 窗子关掉/销毁后还在轮询会写进已销毁的控件，这里直接收摊。
            try:
                if not self.isVisible():
                    timer.stop()
                    self._test_busy = False
                    return
            except Exception:
                timer.stop()
                self._test_busy = False
                return
            if not res.get("done"):
                return
            timer.stop()
            self._test_busy = False
            self.btn_test.setEnabled(True)
            fixed = str(res.get("model") or model)
            if fixed != model:
                # 线程里核对出的正确模型名，回到界面线程再回填，Qt 控件别跨线程写。
                try:
                    self.ed_model.setText(fixed)
                except Exception:
                    if "softlog" in globals():
                        softlog.log_exception("settings.test_fill_model", gap=60)
            if res["err"]:
                self.lb_test.setText("不通 · " + res["err"])
            elif res["code"]:
                self.lb_test.setText("不通 · HTTP %s · %s" % (res["code"], res["body"]))
            elif res["text"]:
                self.lb_test.setText("能通 · 模型=%s · 回了 %d 字：%s"
                                     % (res.get("model") or model, len(res["text"]), res["text"][:40]))
            else:
                self.lb_test.setText("接上了（tokens=%s），但这次没吐出正文，再试一次或换个提示。"
                                     % res.get("tokens", "?"))

        timer.timeout.connect(_poll)
        timer.start()

    def _sync_key_tip(self):
        """讯飞星火预设只给地址模板，Key 必须自己填。"""
        data = self.cb_preset.currentData()
        legacy_preset = bool(data and data[0] == BUILTIN_API_BASE)
        self.lb_key_tip.setVisible(legacy_preset)
        self.ed_key.setPlaceholderText(
            "请填你自己的 Key（本项目不再内置共享额度）"
            if legacy_preset else "填服务商给你的 API Key")

    def _mark_custom_preset(self, *_):
        """用户手改 Base / Key / 模型后，预设切到“自定义”，保存后按自定义恢复。"""
        data = self.cb_preset.currentData()
        if not data or data[0] == "__custom__":
            return
        self.cb_preset.blockSignals(True)
        self.cb_preset.setCurrentIndex(self.cb_preset.count() - 1)
        self.cb_preset.blockSignals(False)
        self._sync_key_tip()

    def _on_mode_changed(self, *_):
        """切换对话模式；只有用户主动选本地模型且没下载时才询问下载。"""
        self._sync_mode_fields()
        mode = self.cb_mode.currentData() or "local"
        if mode != "local_model" or getattr(self, "_llm_busy", False):
            return
        if local_llm.can_run_local():
            self.lb_local.setText(local_llm.status_text())
            return
        box = QMessageBox(self)
        box.setWindowTitle(PET_NAME + " · 本地模型")
        box.setText("内置本地模型 MNN-Pocket-0.3B 还没齐全。")
        box.setInformativeText("模型约 183 MB；运行库约 24 MB。现在下载补齐并启用吗？")
        b_dl = box.addButton("下载并启用", QMessageBox.AcceptRole)
        b_local = box.addButton("以后再说", QMessageBox.RejectRole)
        box.setDefaultButton(b_local)
        box.exec_()
        if box.clickedButton() is not b_dl:
            # 「本地台词库」已并入本地模型兜底，不再作为可选模式：
            # 取消下载就退回原来的模式（没记录时优先云端，其次本地模型兜底）。
            prev = str(CFG.get("api_mode") or "")
            if prev not in ("api", "local_model"):
                prev = "api" if CFG.get("api_key") else "local_model"
            self.cb_mode.blockSignals(True)
            idx = self.cb_mode.findData(prev)
            self.cb_mode.setCurrentIndex(max(0, idx))
            self.cb_mode.blockSignals(False)
            self._sync_mode_fields()
            return
        self._download_local_model()

    def _download_local_model(self):
        """后台下载模型/运行库，完成后自动写入 local_model 并启用。"""
        self._llm_busy = True
        self.cb_mode.setEnabled(False)
        dlg = QProgressDialog("正在下载本地模型…", "", 0, 0, self)
        dlg.setWindowTitle(PET_NAME + " · 本地模型")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setCancelButton(None)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.show()
        self._llm_dialog = dlg
        th = LocalModelPrepWorker(self)
        th.progress.connect(dlg.setLabelText)
        th.result.connect(self._on_local_prepared)
        self._llm_thread = th
        th.start()

    def _on_local_prepared(self, ok, err):
        try:
            if getattr(self, "_llm_dialog", None) is not None:
                self._llm_dialog.close()
        except Exception:
            softlog.log_exception('settings_ui.SettingsDialog._on_local_prepared@852', gap=60)
            pass
        self._llm_dialog = None
        self._llm_busy = False
        self.cb_mode.setEnabled(True)
        if ok:
            CFG["api_mode"] = "local_model"
            save_cfg(CFG)
            self._sync_mode_fields()
            self.lb_local.setText(local_llm.status_text())
            try:
                self.pet.apply_settings()
            except Exception:
                softlog.log_exception('settings_ui.SettingsDialog._on_local_prepared@864', gap=60)
                pass
            QMessageBox.information(self, PET_NAME + " · 本地模型",
                                    "本地 MNN-Pocket-0.3B 已下载并启用，聊天时会自动启动。")
            return
        # 下载失败：本地台词库只作兜底，不再作为可选模式。
        # 有云端 Key 就退回云端；没有则保持本地模型，聊天失败时自动走人格兜底。
        target = "api" if CFG.get("api_key") else "local_model"
        self.cb_mode.blockSignals(True)
        idx = self.cb_mode.findData(target)
        self.cb_mode.setCurrentIndex(max(0, idx))
        self.cb_mode.blockSignals(False)
        CFG["api_mode"] = target
        save_cfg(CFG)
        self._sync_mode_fields()
        QMessageBox.warning(self, PET_NAME + " · 本地模型",
                            "下载失败：%s\n已先用%s兜底。" % (
                                err or "未知错误",
                                "云端大模型" if target == "api" else "本地模型（预置台词兜底）"))

    def _sync_mode_fields(self, *_):
        """只显示当前模式需要的字段：API 四项 / 本地模型状态。"""
        mode = self.cb_mode.currentData() or "local"
        self.api_box.setVisible(mode == "api")
        self.lb_local.setVisible(mode == "local_model")
        if mode == "local_model":
            self.lb_local.setText(local_llm.status_text())

    def _fill_voice_combo(self, *_):
        """列出可选在线女声；离线合成已移除，离线时只用缓存。"""
        eng = self.cb_engine.currentData() or "edge"
        self.cb_voice.blockSignals(True)
        self.cb_voice.clear()
        self.cb_voice.setEnabled(eng != "off")
        for vid, label in EDGE_VOICES:
            self.cb_voice.addItem(label, vid)
        want = CFG.get("tts_voice") or "zh-CN-XiaoyiNeural"
        idx = self.cb_voice.findData(want)
        self.cb_voice.setCurrentIndex(max(0, idx))
        self.cb_voice.blockSignals(False)

    def try_voice(self):
        eng = self.cb_engine.currentData() or "edge"
        if eng == "edge":
            CFG["tts_voice"] = self.cb_voice.currentData() or CFG["tts_voice"]
        CFG["tts_rate"] = self.sl_rate.value()
        CFG["tts_engine"] = eng
        self.pet.speaker.reset_offline()
        self.pet.speaker.say("主人，记得喝水哦～", interrupt=True)

    def save(self):
        if self._persist():
            self.accept()

    def _collect_prompts(self):
        out = {}
        for key, ed in self.prompt_editors.items():
            lines = [s.strip() for s in ed.toPlainText().splitlines()]
            lines = [s for s in lines if s]
            if lines != DEFAULT_PROMPTS.get(key):
                out[key] = lines
        return out

    def _collect_persona(self):
        out = {}
        for cat, ed in self.persona_editors.items():
            lines = [s.strip() for s in ed.toPlainText().splitlines()]
            lines = [s for s in lines if s]
            if lines != DEFAULT_PERSONA.get(cat):
                out[cat] = lines
        return out

    def _collect_hotkeys(self):
        out = {}
        for key, ed in self.ed_hk.items():
            out[key] = ed.keySequence().toString(QtGui.QKeySequence.PortableText)
        return out

    def _persist(self):
        hk = self._collect_hotkeys()
        for key, seq in hk.items():
            if seq and not parse_hotkey(seq):
                QMessageBox.warning(self, PET_NAME + " · 热键",
                                    "「%s」这个键不被支持，请用 Ctrl/Alt/Shift + 字母、数字或 F1~F24。" % seq)
                return False
        CFG["prompts"] = self._collect_prompts()
        CFG["persona"] = self._collect_persona()
        CFG["hotkeys"] = hk
        CFG["height"] = self.spin_h.value()
        CFG["domain_skin"] = self.cb_domain_skin.currentData() or "star"
        CFG["domain_intro"] = self.cb_domain_intro.isChecked()
        CFG["domain_auto_open"] = self.sp_domain_auto.value()
        CFG["tts_enabled"] = self.cb_tts.isChecked()
        CFG["speak_chat"] = self.cb_chat_tts.isChecked()
        if self.cb_wake.isChecked() and not CFG.get("consent_wake"):
            if not self.pet.ask_privacy_consent("wake"):
                self.cb_wake.setChecked(False)
                return False
        CFG["voice_wake"] = self.cb_wake.isChecked()
        eng = self.cb_engine.currentData() or "edge"
        CFG["tts_engine"] = eng
        if eng == "edge":
            CFG["tts_voice"] = self.cb_voice.currentData() or CFG["tts_voice"]
        CFG["tts_rate"] = self.sl_rate.value()
        CFG["tts_cache_mb"] = int(self.sp_cache_mb.value())
        CFG["api_mode"] = self.cb_mode.currentData() or "local"
        CFG["api_base"] = self.ed_base.text().strip()
        CFG["api_key"] = self.ed_key.text().strip()
        CFG["api_model"] = self.ed_model.text().strip()
        # 模型名填错（比如抄来带版本后缀）会每次 400；保存时顺手和接口列表核对一次
        if CFG["api_mode"] == "api" and CFG["api_model"]:
            try:
                fixer = globals().get("resolve_model_id")
                if not callable(fixer):
                    import llm_client as _lc
                    fixer = _lc.resolve_model_id
                fixed = fixer(CFG["api_base"], CFG["api_key"], CFG["api_model"])
                if fixed and fixed != CFG["api_model"]:
                    old_model = CFG["api_model"]
                    CFG["api_model"] = fixed
                    self.ed_model.setText(fixed)
                    log_action("设置", "校正 · 模型名",
                               "%s → %s（接口只认这个 id）" % (old_model, fixed), "ok")
            except Exception:
                softlog.log_exception("settings.fix_model", gap=60)
        _pv = self.cb_preset.currentData()
        CFG["api_preset"] = str(_pv[0]) if _pv else "__custom__"
        CFG["auto_cloud_fallback"] = self.cb_auto_cloud.isChecked()
        CFG["ai_tools"] = self.cb_tools.isChecked()
        self._apply_reminders()
        CFG["mem_guard"] = self.cb_mem_guard.isChecked()
        CFG["mem_guard_whitelist"] = [
            s.strip() for s in re.split(r"[,，;；\s]+", self.ed_mem_white.text()) if s.strip()]
        CFG["focus_min"] = self.sp_focus.value()
        CFG["input_aware"] = self.cb_sense.isChecked()
        CFG["music_dance"] = self.cb_music.isChecked()
        CFG["care_on"] = self.cb_care.isChecked()
        CFG["life_on"] = self.cb_life.isChecked()
        CFG["life_every_min"] = self.sp_life.value()
        CFG["city_auto_detect"] = self.cb_city.isChecked()
        if self.cb_ocr.isChecked() and not CFG.get("consent_ocr"):
            if not self.pet.ask_privacy_consent("ocr"):
                self.cb_ocr.setChecked(False)
                return False
        CFG["ocr_on"] = self.cb_ocr.isChecked()
        CFG["clip_system"] = self.cb_clip_sys.isChecked()
        if (self.cb_clip.isChecked() and not self.cb_clip_sys.isChecked()
                and not CFG.get("consent_clip")):
            if not self.pet.ask_privacy_consent("clip"):
                self.cb_clip.setChecked(False)
                return False
        CFG["clip_on"] = self.cb_clip.isChecked() and not self.cb_clip_sys.isChecked()
        CFG["roam"] = self.cb_roam.isChecked()
        CFG["stay_on_top"] = self.cb_top.isChecked()
        save_cfg(CFG)
        self.pet.apply_settings()
        return True

    def _reminder_values(self):
        vals = []
        for _key, widget, kind in self._reminder_specs:
            if kind == "checked":
                vals.append(widget.isChecked())
            elif kind == "time":
                vals.append(widget.time().toString("HH:mm"))
            else:
                vals.append(widget.value())
        return vals

    def _apply_reminders(self):
        for key, widget, kind in self._reminder_specs:
            if kind == "checked":
                CFG[key] = widget.isChecked()
            elif kind == "time":
                CFG[key] = widget.time().toString("HH:mm")
            else:
                CFG[key] = widget.value()

    # 点窗口外面就关；但有没保存的改动时，先问一句要不要保存
    def _values(self):
        return (self.spin_h.value(), self.cb_tts.isChecked(), self.cb_chat_tts.isChecked(),
                self.cb_wake.isChecked(),
                self.cb_engine.currentData(), self.cb_voice.currentData(), self.sl_rate.value(),
                self.sp_cache_mb.value(),
                self.cb_domain_skin.currentData(),
                self.cb_domain_intro.isChecked(), self.sp_domain_auto.value(),
                self.cb_mode.currentData(), self.ed_base.text().strip(),
                self.ed_key.text().strip(), self.ed_model.text().strip(),
                self.cb_auto_cloud.isChecked(),
                tuple(self._reminder_values()),
                self.cb_mem_guard.isChecked(),
                self.ed_mem_white.text().strip(),
                self.sp_focus.value(),
                self.cb_sense.isChecked(), self.cb_music.isChecked(),
                self.cb_care.isChecked(), self.cb_life.isChecked(), self.sp_life.value(),
                self.cb_city.isChecked(),
                self.cb_ocr.isChecked(),
                self.cb_clip.isChecked(), self.cb_clip_sys.isChecked(),
                self.cb_roam.isChecked(), self.cb_top.isChecked(),
                tuple(ed.keySequence().toString(QtGui.QKeySequence.PortableText)
                      for ed in self.ed_hk.values()),
                tuple(ed.toPlainText() for ed in self.prompt_editors.values()),
                tuple(ed.toPlainText() for ed in self.persona_editors.values()))

    def is_dirty(self):
        return self._values() != getattr(self, "_snap", None)

    def _llm_download_busy(self):
        """模型还在下载时不能关窗口：QThread 被销毁会直接让进程崩掉。"""
        try:
            th = getattr(self, "_llm_thread", None)
            return bool(getattr(self, "_llm_busy", False)) and th is not None and th.isRunning()
        except Exception:
            return False

    def _warn_download_busy(self):
        try:
            dlg = getattr(self, "_llm_dialog", None)
            if dlg is not None:
                dlg.setLabelText("模型还在下载，等它下完再关设置…")
                dlg.show()
            else:
                self.pet.bubble.show_text("模型还在下载，等它下完再关设置哦",
                                          self.pet.tail_point(), 3000)
        except Exception:
            softlog.log_exception('settings_ui.SettingsDialog._warn_download_busy', gap=60)

    def reject(self):
        if self._llm_download_busy():
            self._warn_download_busy()
            return
        super().reject()

    def closeEvent(self, ev):
        if self._llm_download_busy():
            ev.ignore()
            self._warn_download_busy()
            return
        super().closeEvent(ev)

    def request_outside_close(self):
        if getattr(self, "_asking", False):
            return
        if not outside_close_common(self):
            return
        if not self.is_dirty():
            self.close()
            return
        self._asking = True
        try:
            box = QMessageBox(self)
            box.setWindowTitle(PET_NAME + " · 设置")
            box.setText("设置还没保存，要保存吗？")
            box.setInformativeText("保存后立刻生效；不保存就丢掉刚才的改动。")
            b_save = box.addButton("保存", QMessageBox.AcceptRole)
            b_drop = box.addButton("不保存", QMessageBox.DestructiveRole)
            box.addButton("继续改", QMessageBox.RejectRole)
            box.setDefaultButton(b_save)
            box.exec_()
            clicked = box.clickedButton()
            if clicked is b_save:
                self.save()
            elif clicked is b_drop:
                self.reject()
            # 继续改：什么都不做，窗口留着
        finally:
            self._asking = False

    def showEvent(self, ev):
        self._shown_at = time.time()
        # 每次打开都以当下的值为基准判断"有没有改动"
        self._snap = self._values()
        super().showEvent(ev)

def bind(ns):
    return build(ns)


