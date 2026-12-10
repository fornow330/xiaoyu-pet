# -*- coding: utf-8 -*-
"""场景卡片与一键工作流 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""

_EXPORTS = ('SCENE_CARDS',)


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


SCENE_CARDS = [    {
        "id": "focus", "title": "专注模式",
        "desc": "静音 + 保持唤醒 + 25 分钟番茄钟",
        "steps": [
            ("set_volume", {"percent": 0, "mute": True}, "静音"),
            ("keep_awake", {"minutes": 30}, "30 分钟不自动睡眠"),
            ("focus_timer", {"action": "start", "minutes": 25}, "开始 25 分钟专注"),
        ],
    },
    {
        "id": "meeting", "title": "会议模式",
        "desc": "静音 + 60 分钟不关屏 + 45 分钟计时",
        "steps": [
            ("set_volume", {"percent": 0, "mute": True}, "静音"),
            ("keep_awake", {"minutes": 60}, "60 分钟保持唤醒"),
            ("focus_timer", {"action": "start", "minutes": 45}, "会议计时 45 分钟"),
        ],
    },
    {
        "id": "work", "title": "开工模式",
        "desc": "隐藏所有窗口 + 音量 20% + 亮度 100% + 开启专注",
        "steps": [
            ("window_control", {"action": "show_desktop"}, "隐藏所有窗口（显示桌面）"),
            ("set_volume", {"percent": 20, "mute": False}, "音量调到 20%"),
            ("set_brightness", {"percent": 100}, "亮度调到 100%（不支持会如实提示）"),
            ("focus_timer", {"action": "start", "minutes": 25}, "开始 25 分钟专注"),
        ],
    },
    {
        "id": "shot", "title": "截图整理",
        "desc": "只打开图片文件夹",
        "steps": [
            ("open_folder", {"name": "图片"}, "打开图片文件夹"),
        ],
    },
    {
        "id": "break", "title": "休息模式",
        "desc": "结束专注 + 取消保持唤醒 + 音量 15%",
        "steps": [
            ("focus_timer", {"action": "stop"}, "结束专注"),
            ("keep_awake", {"minutes": 1, "cancel": True}, "取消保持唤醒"),
            ("set_volume", {"percent": 15, "mute": False}, "音量调到 15%"),
            ("pet_action", {"action": "move"}, "小羽动一动"),
        ],
    },
    {
        "id": "night", "title": "夜间模式",
        "desc": "深色主题 + 音量 8% + 亮度 60%",
        "steps": [
            ("system_theme", {"mode": "dark"}, "切换深色主题"),
            ("set_volume", {"percent": 8, "mute": False}, "音量调到 8%"),
            ("set_brightness", {"percent": 60}, "亮度调到 60%（不支持会如实提示）"),
        ],
    },
    {
        "id": "present", "title": "演示模式",
        "desc": "保持唤醒 + 音量 80% + 显示桌面",
        "steps": [
            ("keep_awake", {"minutes": 120}, "2 小时保持唤醒"),
            ("set_volume", {"percent": 80, "mute": False}, "音量调到 80%"),
            ("window_control", {"action": "show_desktop"}, "显示桌面"),
        ],
    },
    {
        "id": "relax", "title": "摸鱼模式",
        "desc": "音量 40% + 播放/暂停媒体 + 小羽动一动",
        "steps": [
            ("set_volume", {"percent": 40, "mute": False}, "音量调到 40%"),
            ("media_control", {"action": "play_pause"}, "播放/暂停媒体"),
            ("pet_action", {"action": "move"}, "小羽动一动"),
        ],
    },
]
