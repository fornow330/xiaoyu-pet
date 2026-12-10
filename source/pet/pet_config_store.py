# -*- coding: utf-8 -*-
"""默认配置、校验清洗、状态文件与防抖落盘 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
import atexit
import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import threading
import time

import config_migrate
import local_llm
import softlog

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")
CFG_PATH = os.path.join(DATA_DIR, "config.json")
STATE_PATH = os.path.join(DATA_DIR, "state.json")
STATE_KEYS = frozenset({
    "diary_ai_last", "guide_seen", "life_groups_seen", "life_seen",
    "life_seen_day", "life_last", "presence_history", "local_default_v2",
    "startup_history", "startup_last",
    "x", "y", "height", "pos_profiles",
})
BUILTIN_API_BASE = "https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions"
# 共享内置 Key 已移除：不再随包分发任何服务密钥。保留 base/model 只作为
# 「讯飞星火」预设的地址模板，Key 必须由使用者自己填。
BUILTIN_API_KEY = ""
BUILTIN_API_MODEL = "spark-x2.6"
BUILTIN_API_UNTIL = datetime.date(2026, 12, 1)
# 旧版内置 Key 的 SHA256 前缀，仅用于识别并清除老配置，不保存密钥本身。
LEGACY_BUILTIN_KEY_HASH_PREFIX = "3a7912cdb9691c32"


def builtin_api_active():
    return bool(BUILTIN_API_KEY) and datetime.date.today() < BUILTIN_API_UNTIL

_EXPORTS = ('DATA_DIR', 'CFG_PATH', 'STATE_PATH', 'STATE_KEYS', 'BUILTIN_API_BASE', 'BUILTIN_API_KEY', 'BUILTIN_API_MODEL', 'BUILTIN_API_UNTIL', 'builtin_api_active', 'DEFAULT_CFG', 'CFG_BACKUP_COUNT', 'CONFIG_VERSION', '_json_file_ok', '_cfg_backup_paths', '_backup_cfg_before_replace', '_cfg_int', '_cfg_time', 'CFG_RETIRED_KEYS', 'CFG_RANGES', 'validate_cfg', '_sanitize_cfg', '_load_state', '_CFG_NEEDS_SAVE', '_CFG_SCHEMA_ISSUES', 'SOFT_ERROR_COUNTS', 'load_cfg', '_CFG_SAVE_LOCK', '_CFG_SAVE_TIMER', '_CFG_DIRTY', '_CFG_RETRY_DELAY', '_CFG_LAST_SETTINGS', '_flush_cfg', '_schedule_cfg_retry', 'save_cfg')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ----------------------------------------------------------------- 配置
DEFAULT_CFG = {
    "config_version": 3,       # 配置结构版本；旧配置启动时自动补默认值/清洗非法值
    "x": None, "y": None,
    "height": 300,          # 人物显示高度（像素）；启动时按屏幕尺寸重新折算，见 ensure_display_fit
    "scale_min": 140,       # 能缩到的最小人物高度（同样按屏幕折算）
    "screen_w": None, "screen_h": None,   # 上次折算时用的屏幕尺寸，换分辨率就重新折算
    # 默认用随包内置的本地小模型；不再默认连任何云端服务
    "api_mode": "local_model" if local_llm.model_present() else "local",
    "api_base": "",
    "api_key": "",
    "api_model": "",
    "ai_tools": True,       # 允许大模型调用桌面小工具（开应用/搜索/截图/查系统）
    "auto_cloud_fallback": True,   # 本地模型超时/失败时，自动换云端再试一次
    "tts_enabled": True,
    "tts_engine": "edge",   # edge / off
    "tts_voice": "zh-CN-XiaoyiNeural",
    "tts_rate": 8,
    "tts_cache_mb": 1024,    # 语音缓存上限；默认 1G，超过才按最久未用清理
    "chat_quick": {},        # 常用聊天短语 {内容: 使用次数}；聊天框自动生成快捷按钮
    "chat_quick_pin": [],    # 手动置顶的快捷短语（最多 3 个，排在学习项前面）
    "chat_quick_mute": [],   # 明确不想再推荐的短语
    "speak_chat": True,
    "voice_wake": False,    # 语音唤醒：常驻监听“小羽”；默认关，开启前单独告知并同意
    "consent_wake": False,  # 是否已明确同意常驻麦克风
    "rem_water": True, "rem_water_min": 45,
    "rem_sit": True, "rem_sit_min": 60,
    "rem_eye": True, "rem_eye_min": 20,      # 护眼 20-20-20：每 20 分钟看远处 20 秒
    "battery_alert": True,                    # 笔记本低电量提醒；台式机没有电池就自动跳过
    "mem_guard": True,                        # 内存到 mem_guard_percent 时自动收回大进程工作集并提醒
    "mem_guard_percent": 96,
    "mem_guard_warn_percent": 90,             # 先到 90% 预警一次，不直接清理
    "mem_guard_whitelist": [],                # 不清理的进程名，如 ["chrome.exe"]
    "bubble_cooldown_sec": 45,                # 普通气泡最短间隔，避免同义句连发
    "quiet_on": True,                         # 夜间静默总开关，默认保持原行为
    "quiet_start": "23:00",                   # 免打扰开始，只压普通气泡，提醒/私教仍可过
    "quiet_end": "07:00",
    "tutor_lookback_days": 3,                 # 补课：最近几天没做完的继续带着做
    "pos_profiles": {},                       # 按“显示器+分辨率+缩放”记住位置
    "focus_stats": {"date": "", "minutes": 0, "sessions": 0},  # 今日专注统计
    "rem_hour": True,
    "roam": True,
    "stay_on_top": True,
    "prompts": {},          # 提示词覆盖：{key: [每行一句, ...]}，空表示用 DEFAULT_PROMPTS
    "persona": {},          # 台词库覆盖：{场景: [每行一句, ...]}，空表示用 DEFAULT_PERSONA
    "theme": "default",     # 换装配色：default / sakura / mint
    "affinity": 0,          # 亲密度（摸头、喂食累加）
    "first_day": None,      # 第一次运行的日子（算陪伴天数）
    "focus_min": 25,        # 番茄钟专注时长
    "last_brightness": 50,  # 上次设置的亮度，用于 +10% / -10% 起步
    "clip_on": False,       # 是否记录剪贴板（默认关；开启前单独告知并同意）
    "consent_clip": False,  # 是否已明确同意记录剪贴板文字
    "clip_system": False,   # 默认关闭：默认仍用自建历史（可搜、可留）；想用系统 Win+V 再勾上
    # 全局热键：写成 "Ctrl+Shift+A" 这种形式；空字符串=不启用
    "hotkeys": {"annot": "Ctrl+Shift+A", "domain": "Ctrl+L"},
    "domain_skin": "star",      # 默认领域皮肤：star / rain / aurora
    "domain_intro": True,       # 是否播放 4.6 秒展开动画
    "domain_auto_open": 5,      # 无操作多少分钟后自动展开；0=不自动展开
    "domain_open_anim": "random",  # 开场动画 O1/O2/O3/O4，random=每次随机
    # 陪伴感（都不读键盘内容，只统计按键次数/是否在出声）
    "input_aware": True,        # 敲键盘时轻微晃动，停手两分钟轻声关心
    "music_dance": True,        # 音乐软件出声时轻轻摇摆
    "care_on": True,            # 连续专注/深夜/久未互动的低频关心
    "memory_on": True,          # 本地记住名字/项目/偏好
    "memory": {"name": "", "notes": []},
    "ocr_on": False,            # 看懂当前前台窗口（默认关；开启前单独告知并同意）
    "consent_ocr": False,       # 是否已明确同意读屏/OCR
    "ocr_interval": 120,        # 同一窗口两次识别的最小间隔（秒）
    "privacy_on": True,         # 前台是密码框/UAC/锁屏时闭眼停手，期间一张截图都不抓
    "peek_on": True,            # 按住 Ctrl 悬停 → 变透明并放行点击（被挡住时用）
    "peek_opacity": 0.22,       # 让一让时的透明度，0.06~0.65
    "mcp_on": True,             # 本机 MCP 服务（127.0.0.1:27420/mcp），让别的 AI 读状态/让她说话
    "mcp_port": 27420,          # 被占用时自动往后找可用端口
    "doubao_auto": True,        # 发现豆包桌面端就把连接信息摆出来（不自动改它的账号配置）
    "doubao_link_at": "",       # 豆包真的调过本机 MCP 的时间，有值就算已连
    "doubao_link_by": "",       # 连接来源标记
    "live_on": False,           # OBS 直播透明源：默认关，开了才起 HTTP
    "live_port": 27421,         # OBS 浏览器源地址 http://127.0.0.1:27421/obs
    "power_save": True,         # 空闲 10 分钟进 0 帧深睡，有人动键鼠或看片时不睡
    "life_on": True,            # 按时间/系统状态触发生活动作
    "life_every_min": 3,        # 生活片段间隔（分钟）
    "tutor_on": True,           # 私教：学习计划提醒
    "tutor_time": "10:00",      # 每天从几点开始提醒
    "tutor_nag_min": 60,        # 没完成时隔多久再催一次（分钟）
    "city": "武汉",             # 生活动画的地域风格
    "city_auto_detect": False,  # 是否允许用公网 IP 向第三方猜城市
    "q_mode": True,             # 默认 Q 版造型（右键开关）
    "reminders": [],            # 用户让小羽记的定时提醒：[{id,due,text}]
    "notes": [],                # 本地备忘：[{id,text,created}]
    "action_history": [],       # 最近做过的动作/场景成果：[{time,title,detail,status}]
    # 费用控制：单价（元/百万 tokens），0 表示没填、只统计用量不估金额
    "cost_price_in": 0.0,
    "cost_price_out": 0.0,
    "cost_budget": 0.0,         # 每月预算（元）；0=不提醒
    # 表情包：聊天/语音回复带情绪时，顺手弹一张本地表情包
    "sticker_on": True,
    "diary_on": True,           # 最近 7 天记忆日记：聊天/回复/场景/唤醒都会记
    "qq_path": "",              # 手动指定的 QQ.exe；空=自动探测
    "debug_log": False,         # 打开后 quiet 级也写进主日志
}


CFG_BACKUP_COUNT = 3      # config.json.bak1..bak3，最近一份在最前
CONFIG_VERSION = config_migrate.CONFIG_VERSION


def _json_file_ok(path):
    """只备份能正常解析的 JSON；别拿坏文件把上一份好备份顶掉。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return isinstance(json.load(f), dict)
    except Exception:
        return False


def _cfg_backup_paths():
    return [CFG_PATH + ".bak%d" % i for i in range(1, CFG_BACKUP_COUNT + 1)]


def _backup_cfg_before_replace():
    """写盘前把旧配置轮转备份；主文件坏了还有最近 3 份能救回来。"""
    if not os.path.exists(CFG_PATH) or os.path.getsize(CFG_PATH) <= 0:
        return
    if not _json_file_ok(CFG_PATH):
        return
    try:
        for i in range(CFG_BACKUP_COUNT, 1, -1):
            older = CFG_PATH + ".bak%d" % (i - 1)
            newer = CFG_PATH + ".bak%d" % i
            if os.path.exists(older):
                os.replace(older, newer)
        shutil.copy2(CFG_PATH, CFG_PATH + ".bak1")
    except Exception:
        softlog.log_exception('main._backup_cfg_before_replace@677', gap=60)
        pass


def _cfg_num(value, default, integer=False):
    """把 extern 值转成数字：字符串、NaN、inf、None 全部回落到 default。

    配置是用户能手改的 JSON，任何数值读出来都可能是 "45分钟" 或 null；
    直接 int()/float() 会在设置页、启动阶段抛异常，这里统一兜底。
    """
    try:
        if isinstance(value, bool):
            num = int(value)
        elif isinstance(value, str):
            num = float(value.strip())
        else:
            num = float(value)
    except Exception:
        return int(default) if integer else float(default)
    if num != num or num in (float("inf"), float("-inf")):
        return int(default) if integer else float(default)
    return int(num) if integer else num


def _cfg_bool(value, default=False):
    """字符串 "false"/"0"/"关" 也要当 False，不能沿用 bool("false")=True。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("1", "true", "yes", "on", "开", "是"):
            return True
        if s in ("0", "false", "no", "off", "", "关", "否"):
            return False
        return bool(default)
    if isinstance(value, (int, float)):
        return bool(value)
    return bool(default)


def _cfg_int(cfg, key, lo, hi, default):
    v = _cfg_num(cfg.get(key, default), default, integer=True)
    if v < lo or v > hi:
        v = int(default)
    cfg[key] = v


def _cfg_time(text, default):
    s = str(text or "").strip()
    return s if re.match(r"^([01]\d|2[0-3]):[0-5]\d$", s) else default


# 旧版本已经合并/移除的键：读到就丢，避免配置里留幽灵项。
CFG_RETIRED_KEYS = (
    "domain_enabled", "domain_anykey", "domain_links", "domain_auto_close",
    "sapi_voice", "clip_limit", "quiet_until",
    "focus_goal", "focus_break", "builtin_local",
    "mem_guard_cooldown", "qq_watch",
    # 夜间免打扰已合并到 quiet_start/quiet_end；dnd_auto 没有界面，统一由环境触发
    "dnd_auto", "dnd_night", "dnd_start", "dnd_end",
)

CFG_RANGES = {
    "mem_guard_percent": (85, 99),
    "mem_guard_warn_percent": (70, 95),
    "domain_auto_open": (0, 120),
    "tutor_lookback_days": (1, 30),
    "bubble_cooldown_sec": (0, 300),
    "tts_cache_mb": (50, 2048),
    "focus_min": (5, 120),
    "ocr_interval": (30, 1800),
    "life_every_min": (1, 120),
}


def validate_cfg(cfg):
    """配置 schema 自检：类型和范围不合规的列出来，供修正和日志使用。"""
    issues = []
    for key, default in DEFAULT_CFG.items():
        if key not in cfg:
            continue
        val = cfg[key]
        if isinstance(default, bool):
            if not isinstance(val, bool):
                issues.append("%s 应为 bool" % key)
        elif isinstance(default, int):
            if isinstance(val, bool) or not isinstance(val, int):
                issues.append("%s 应为 int" % key)
        elif isinstance(default, float):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                issues.append("%s 应为 number" % key)
        elif isinstance(default, str):
            if not isinstance(val, str):
                issues.append("%s 应为 str" % key)
        elif isinstance(default, list):
            if not isinstance(val, list):
                issues.append("%s 应为 list" % key)
        elif isinstance(default, dict):
            if not isinstance(val, dict):
                issues.append("%s 应为 dict" % key)
    for key, (lo, hi) in CFG_RANGES.items():
        if key not in cfg:
            continue
        try:
            n = int(cfg[key])
        except Exception:
            issues.append("%s 不是整数" % key)
            continue
        if n < lo or n > hi:
            issues.append("%s=%s 超出 %d..%d" % (key, n, lo, hi))
    return issues


def _sanitize_cfg(cfg):
    """把被手改坏/旧版本遗留的配置拉回可用范围；未知键保留，不主动删。

    返回“内存里的配置和文件里的不一样”这件事，调用方据此决定要不要回写。
    """
    if not isinstance(cfg, dict):
        return False
    try:
        before = json.dumps(cfg, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        before = None
    try:
        old = int(cfg.get("config_version") or 0)
    except Exception:
        old = 0
    changed = old < CONFIG_VERSION
    # 先按默认值的类型整体过一遍：int/float/bool/str/list/dict 全部纠正。
    # 否则后面 int(CFG["focus_min"]) 这类调用会因为一个 "25 分钟" 直接把
    # 设置页或启动流程打断。
    for key, default in DEFAULT_CFG.items():
        if key not in cfg or default is None:
            continue
        value = cfg[key]
        if isinstance(default, bool):
            if not isinstance(value, bool):
                cfg[key] = _cfg_bool(value, default)
        elif isinstance(default, int):
            if isinstance(value, bool) or not isinstance(value, int):
                cfg[key] = _cfg_num(value, default, integer=True)
        elif isinstance(default, float):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                cfg[key] = _cfg_num(value, default)
        elif isinstance(default, str):
            if not isinstance(value, str):
                cfg[key] = "" if value is None else str(value)
        elif isinstance(default, list):
            if not isinstance(value, list):
                cfg[key] = []
        elif isinstance(default, dict):
            if not isinstance(value, dict):
                cfg[key] = copy.deepcopy(default)
    _cfg_int(cfg, "mem_guard_percent", 85, 99, 96)
    _cfg_int(cfg, "mem_guard_warn_percent", 70, 95, 90)
    _cfg_int(cfg, "domain_auto_open", 0, 120, 5)
    _cfg_int(cfg, "tutor_lookback_days", 1, 30, 3)
    _cfg_int(cfg, "bubble_cooldown_sec", 0, 300, 45)
    _cfg_int(cfg, "tts_cache_mb", 50, 2048, 1024)
    for key in ("focus_min", "ocr_interval", "life_every_min", "tts_rate",
                "rem_water_min", "rem_sit_min", "rem_eye_min", "tutor_nag_min",
                "height", "scale_min", "affinity"):
        default = DEFAULT_CFG.get(key)
        if key in cfg and isinstance(default, int) and not isinstance(cfg[key], bool):
            lo, hi = CFG_RANGES.get(key, (0, 100000))
            if not isinstance(cfg[key], int):
                cfg[key] = _cfg_num(cfg[key], default, integer=True)
            if cfg[key] < lo or cfg[key] > hi:
                cfg[key] = int(default)
    cfg["quiet_start"] = _cfg_time(cfg.get("quiet_start"), "23:00")
    cfg["quiet_end"] = _cfg_time(cfg.get("quiet_end"), "07:00")
    for key in ("x", "y", "screen_w", "screen_h"):
        value = cfg.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            cfg[key] = _cfg_num(value, 0, integer=True)
    white = cfg.get("mem_guard_whitelist")
    if not isinstance(white, list):
        white = []
    cfg["mem_guard_whitelist"] = [str(x).strip() for x in white
                                  if str(x).strip()][:40]
    if not isinstance(cfg.get("pos_profiles"), dict):
        cfg["pos_profiles"] = {}
    mode = str(cfg.get("api_mode") or "")
    if mode not in ("local_model", "api", "local"):
        cfg["api_mode"] = "local_model" if local_llm.model_present() else "local"
    # 旧版随包内置 Key 只清一次：按哈希识别，不把密钥原文留在代码里。
    _legacy_key = str(cfg.get("api_key") or "").strip()
    if _legacy_key:
        try:
            _legacy_hash = hashlib.sha256(_legacy_key.encode("utf-8")).hexdigest()
        except Exception:
            _legacy_hash = ""
        if _legacy_hash.startswith(LEGACY_BUILTIN_KEY_HASH_PREFIX):
            cfg["api_key"] = ""
            cfg["api_base"] = ""
            cfg["api_model"] = ""
            cfg["api_mode"] = "local_model" if local_llm.can_run_local() else "local"
    cfg["auto_cloud_fallback"] = bool(cfg.get("auto_cloud_fallback", True))
    # 读屏 / 剪贴板 / 常驻麦克风必须有对应的明示同意才允许保持开启。
    # 老配置里默认开着的，升级后也先关掉，等用户自己确认再开。
    for _flag, _consent in (("ocr_on", "consent_ocr"),
                            ("clip_on", "consent_clip"),
                            ("voice_wake", "consent_wake")):
        if bool(cfg.get(_flag)) and not bool(cfg.get(_consent)):
            cfg[_flag] = False
    quick = cfg.get("chat_quick")
    if not isinstance(quick, dict):
        quick = {}
    cleaned = {}
    for text, count in list(quick.items())[:80]:
        t = str(text).strip()
        if not t or len(t) > 20 or t == "领域展开" or "领域" in t or "://" in t:
            continue
        try:
            n = int(count)
        except Exception:
            n = 0
        if n > 0:
            cleaned[t] = min(n, 9999)
    cfg["chat_quick"] = dict(sorted(cleaned.items(),
                                   key=lambda kv: (-kv[1], kv[0]))[:40])
    def _clean_list(key, limit):
        vals = []
        for x in (cfg.get(key) or []):
            t = str(x).strip()
            if not t or len(t) > 20 or t == "领域展开" or "领域" in t or "://" in t:
                continue
            if t not in vals:
                vals.append(t)
        cfg[key] = vals[:limit]
    _clean_list("chat_quick_pin", 3)
    _clean_list("chat_quick_mute", 20)
    # VERSION / TUTOR_PLAN_PATH 由 main.py 注入：老版本注入缺失时用空值继续迁移，
    # 不能整段抛 NameError 被 except 吞掉，否则 install_id 之类的迁移永远不执行。
    current_version = globals().get("VERSION") or ""
    plan_path = globals().get("TUTOR_PLAN_PATH") or ""
    try:
        has_plan = bool(plan_path) and os.path.exists(str(plan_path))
    except Exception:
        has_plan = False
    try:
        changed = config_migrate.migrate(cfg, current_version, has_plan) or changed
    except Exception as exc:
        softlog.log_exception("main._sanitize_cfg.migrate", exc)
    try:
        after = json.dumps(cfg, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        after = None
    if before is None or after is None or before != after:
        changed = True
    return bool(changed)


def _load_state():
    """读运行态文件；损坏时返回空，不让状态文件拖垮启动。"""
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        clean = {k: v for k, v in data.items() if k in STATE_KEYS}
        # 状态文件也可能被手改坏：x/y/height 写成字符串会让窗口定位直接抛异常，
        # 这里按默认类型过一遍，坏值丢掉用默认。
        for key in list(clean):
            default = DEFAULT_CFG.get(key)
            value = clean[key]
            if default is None:
                continue
            if isinstance(default, int) and not isinstance(default, bool):
                if isinstance(value, bool) or not isinstance(value, int):
                    clean[key] = _cfg_num(value, default, integer=True)
            elif isinstance(default, dict) and not isinstance(value, dict):
                clean.pop(key, None)
        for key in ("x", "y", "screen_w", "screen_h"):
            if key in clean and clean[key] is not None:
                if isinstance(clean[key], bool) or not isinstance(clean[key], int):
                    clean[key] = _cfg_num(clean[key], 0, integer=True)
        return clean
    except Exception:
        softlog.log_exception('main._load_state@828', gap=60)
        pass
    return {}


_CFG_NEEDS_SAVE = [False]
_CFG_SCHEMA_ISSUES = []
# 静默兜底按位置计数：诊断包里能看出哪条链路一直在出错，而不是只留一行日志。
SOFT_ERROR_COUNTS = {}


def load_cfg():
    # 必须深拷贝：focus_stats / memory / prompts 等嵌套默认值会被运行时原地修改，
    # 浅拷贝会让 DEFAULT_CFG 跟着被污染，下次加载拿到的“默认值”已经是上次的数据。
    cfg = copy.deepcopy(DEFAULT_CFG)
    # 主配置优先；损坏/半截 JSON 时依次读最近备份，避免一坏就全默认。
    for path in [CFG_PATH] + _cfg_backup_paths():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
                break
        except Exception:
            continue
    # 状态文件覆盖旧 config 里的同名字段；首次迁移时两边都在，以 state 为准
    cfg.update(_load_state())
    if _sanitize_cfg(cfg):
        _CFG_NEEDS_SAVE[0] = True
    _CFG_SCHEMA_ISSUES[:] = validate_cfg(cfg)
    # 旧配置里的 hotkeys 可能只有旧的 3 个键，补齐新动作的默认值；
    # 用户主动清空的键（""）会保留，不会被默认值覆盖。
    hk = cfg.get("hotkeys")
    base_hk = dict(DEFAULT_CFG["hotkeys"])
    if isinstance(hk, dict):
        base_hk.update(hk)
    # 只保留截图和领域展开两个热键；旧的剪贴板/专注/快捷控制/静音/便签键退役
    cfg["hotkeys"] = {k: str(base_hk.get(k, "") or "") for k in DEFAULT_CFG["hotkeys"]}
    # 旧版领域选项已合并/移除，读到也丢掉，避免配置里留幽灵键
    for k in CFG_RETIRED_KEYS:
        cfg.pop(k, None)
    if cfg.get("tts_engine") not in ("edge", "off"):
        cfg["tts_engine"] = "edge"
    # 专注时长：配置被改坏（比如变成 1 分钟）时回落到默认 25 分钟
    try:
        fm = int(cfg.get("focus_min", 25))
    except Exception:
        fm = 25
    if fm < 5 or fm > 120:
        fm = int(DEFAULT_CFG["focus_min"])
    cfg["focus_min"] = fm
    # 本地模型没下载/运行库不全时不要静默拉 183MB，先降到预置台词兜底，
    # 等用户在设置里主动选择“本地 MNN-Pocket-0.3B”并同意后再下载启用。
    if cfg.get("api_mode") == "local_model" and not local_llm.can_run_local():
        cfg["api_mode"] = "local"
    # 反过来：模型齐全就别停在预置台词兜底，直接走本地小模型。
    if cfg.get("api_mode") == "local" and local_llm.can_run_local():
        cfg["api_mode"] = "local_model"
    # 云端模式没有 Key（新装默认、旧配置被清空）时不发无效请求：
    # 有本地模型就转本地小模型，没有才用预置台词。
    if cfg.get("api_mode") == "api" and not str(cfg.get("api_key") or "").strip():
        cfg["api_mode"] = "local_model" if local_llm.can_run_local() else "local"
    # 用户自己填了 Key 就尊重选择，不因为包里有模型就擅自降级。
    return cfg


_CFG_SAVE_LOCK = threading.RLock()
_CFG_SAVE_TIMER = [None]
_CFG_DIRTY = [False]
_CFG_RETRY_DELAY = [2.0]
_CFG_LAST_SETTINGS = [None]      # 上次成功写进 config.json 的设置内容，用来跳过“只改运行态”的重复写盘
_CFG_LAST_STATE = [None]         # 同上，状态文件内容没变就不再写+fsync


def _flush_cfg():
    """把配置原子落盘：先写临时文件再 replace，掉电也不会留下半截 JSON。"""
    global _CFG_SAVE_TIMER
    with _CFG_SAVE_LOCK:
        _CFG_SAVE_TIMER[0] = None
        if not _CFG_DIRTY[0]:
            return
        try:
            # 后台线程（城市识别、定时清理等）可能同时给 CFG 增删键，
            # 直接遍历会抛 dictionary changed size；多试几次拿一份顶层快照。
            snap = None
            for _ in range(5):
                try:
                    snap = dict(CFG)
                    break
                except RuntimeError:
                    time.sleep(0.01)
            if snap is None:
                _CFG_DIRTY[0] = True
                _schedule_cfg_retry()
                return
            state = {k: snap.get(k) for k in STATE_KEYS if k in snap}
            state_data = json.dumps(state, ensure_ascii=False, indent=2)
            # 位置/心情等状态每 2 秒就会被标脏一次；内容没变就别再 fsync 一遍，
            # 空闲时能少掉大量磁盘写（尤其机械盘和 OneDrive 同步目录）。
            if _CFG_LAST_STATE[0] != state_data or not os.path.exists(STATE_PATH):
                state_tmp = STATE_PATH + ".tmp"
                with open(state_tmp, "w", encoding="utf-8") as f:
                    f.write(state_data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(state_tmp, STATE_PATH)
                _CFG_LAST_STATE[0] = state_data

            settings = {k: v for k, v in snap.items() if k not in STATE_KEYS}
            data = json.dumps(settings, ensure_ascii=False, indent=2)
            # 生活片段等只改 STATE_KEYS：状态照写，设置文件没变就别再写 config
            # 和轮转三份备份。否则每 3 分钟一次生活片段会白写约 60KB 并 fsync。
            if _CFG_LAST_SETTINGS[0] != data or not os.path.exists(CFG_PATH):
                tmp = CFG_PATH + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                _backup_cfg_before_replace()
                os.replace(tmp, CFG_PATH)
                _CFG_LAST_SETTINGS[0] = data
            _CFG_DIRTY[0] = False
            _CFG_RETRY_DELAY[0] = 2.0
        except Exception as exc:
            softlog.log_exception("main._flush_cfg", exc, detail=STATE_PATH)
            _CFG_DIRTY[0] = True
            _schedule_cfg_retry()


def _schedule_cfg_retry():
    """写盘失败（并发改动/磁盘忙）隔一会儿再试，退避到 30 秒，别每 2 秒敲一次磁盘。"""
    try:
        with _CFG_SAVE_LOCK:
            if _CFG_SAVE_TIMER[0] is not None:
                return
            delay = max(1.0, float(_CFG_RETRY_DELAY[0]))
            _CFG_RETRY_DELAY[0] = min(30.0, delay * 2)
            t = threading.Timer(delay, _flush_cfg)
            t.daemon = True
            _CFG_SAVE_TIMER[0] = t
            t.start()
    except Exception:
        return


def save_cfg(cfg, immediate=False):
    """默认 2 秒合并写盘；启动/退出等关键点可 immediate=True。"""
    _CFG_DIRTY[0] = True
    if immediate:
        _flush_cfg()
        return
    with _CFG_SAVE_LOCK:
        if _CFG_SAVE_TIMER[0] is None:
            t = threading.Timer(2.0, _flush_cfg)
            t.daemon = True
            _CFG_SAVE_TIMER[0] = t
            t.start()


def _cfg_exit_flush():
    """退出钩子：模块全局可能已被清空，逐个 getattr 兜住，别在退出时再抛异常。"""
    try:
        _flush_cfg()
    except Exception as exc:
        _ = exc
    try:
        writer = globals().get("_tts_index_write")
        if callable(writer):
            writer(True)
    except Exception as exc:
        _ = exc


atexit.register(_cfg_exit_flush)
