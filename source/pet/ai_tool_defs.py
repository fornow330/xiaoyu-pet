# -*- coding: utf-8 -*-
"""AI 工具箱的静态定义：应用/文件夹白名单、工具标题与 function schema。

只放数据，不放 Qt 或运行时状态；main.py 从这里导入，避免主文件继续膨胀。
"""

AI_APP_NAMES = ["浏览器", "记事本", "计算器", "文件管理器", "设置", "画图",
                "任务管理器", "控制面板", "微信", "QQ", "WPS"]
AI_FOLDER_NAMES = ["桌面", "下载", "文档", "图片", "项目目录", "回收站"]

AI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "打开本机上的一个常用应用。只支持白名单里的应用，不要编造程序路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "enum": AI_APP_NAMES,
                             "description": "要打开的应用名"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_folder",
            "description": "打开一个常用文件夹。只支持白名单里的文件夹。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "enum": AI_FOLDER_NAMES,
                             "description": "要打开的文件夹名"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": "用默认浏览器打开一个 http/https 网址。用户只给关键词时不要用它，改用 web_search。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "完整网址，必须是 http 或 https"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "用默认浏览器搜索关键词；适合查天气、新闻、资料、教程。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screenshot",
            "description": "整屏截图：默认打开批注画板；mode=save 时直接保存到图片文件夹。",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "enum": ["annotate", "save"],
                             "description": "annotate 打开批注画板，save 直接保存 PNG"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_clipboard",
            "description": "读取用户当前剪贴板里的文字（最多 1200 字），用来总结、翻译或改写。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_status",
            "description": "读取当前 CPU、内存、电池和系统盘剩余空间；只读，不改系统。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lock_screen",
            "description": "锁定 Windows 屏幕。执行前会弹确认框，用户拒绝就不要锁。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_pet_window",
            "description": "打开小羽自己的窗口，不要重复开已经开着的。",
            "parameters": {
                "type": "object",
                "properties": {
                    "window": {"type": "string",
                               "enum": ["聊天", "设置", "提示词", "记忆", "剪贴板历史",
                                        "换装", "键鼠脚本目录", "截图批注",
                                        "备忘便签", "快捷控制"],
                               "description": "要打开的小羽窗口"},
                },
                "required": ["window"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "focus_timer",
            "description": "番茄钟：开始、停止或查询专注倒计时。开始前先确认用户要几分钟。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["start", "stop", "status"]},
                    "minutes": {"type": "integer", "minimum": 1, "maximum": 180,
                                "description": "专注分钟数，默认用户设置里的 25 分钟"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pet_action",
            "description": "让小羽睡觉、叫醒或动一动；只是聊天不要调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["sleep", "wake", "move"]},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "设置系统主音量或静音；改完告诉用户当前百分比。",
            "parameters": {
                "type": "object",
                "properties": {
                    "percent": {"type": "integer", "minimum": 0, "maximum": 100,
                                "description": "0-100 的音量百分比"},
                    "mute": {"type": "boolean", "description": "是否静音"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "media_control",
            "description": "控制正在播放的音乐/视频：播放暂停、上一首、下一首、停止。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string",
                               "enum": ["play_pause", "next", "prev", "stop"]},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "window_control",
            "description": "桌面窗口快捷操作：显示桌面、任务视图、最小化全部、恢复最小化的窗口。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string",
                               "enum": ["show_desktop", "task_view",
                                        "minimize_all", "restore_all"]},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_clipboard",
            "description": "把一段文字放进剪贴板，最多 2000 字；会覆盖当前剪贴板。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要复制的文字"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_reminder",
            "description": "管理本机定时提醒，重启后仍保留。用户说“定/提醒我”用 add；说“有哪些/看看提醒”用 list；说“取消/删掉 XX 提醒”必须用 cancel 并把 XX 放进 text。到点弹气泡+语音+托盘。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["add", "list", "cancel"],
                               "description": "add=新增（默认），list=查看，cancel=取消"},
                    "minutes": {"type": "integer", "minimum": 1, "maximum": 1440,
                                "description": "新增时：多少分钟后提醒"},
                    "text": {"type": "string", "description": "提醒内容；取消时也可以用它匹配"},
                    "id": {"type": "integer", "description": "取消时按编号"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_system_page",
            "description": "打开 Windows 设置里的具体页面，例如显示、声音、网络、蓝牙、打印机、更新、存储、电源。",
            "parameters": {
                "type": "object",
                "properties": {
                    "page": {"type": "string",
                             "enum": ["显示", "声音", "网络", "蓝牙", "打印机", "更新",
                                       "存储", "电源", "关于", "日期时间", "默认应用", "通知"],
                             "description": "要打开的系统设置页"},
                },
                "required": ["page"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keep_awake",
            "description": "让电脑在指定分钟数内不自动睡眠、不关屏；适合演示、下载、看资料。到时间自动恢复。",
            "parameters": {
                "type": "object",
                "properties": {
                    "minutes": {"type": "integer", "minimum": 1, "maximum": 480,
                                "description": "保持唤醒多少分钟"},
                    "cancel": {"type": "boolean", "description": "true 表示取消保持唤醒"},
                },
                "required": ["minutes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_brightness",
            "description": "调整屏幕亮度；笔记本走 LCD 背光接口，外接屏走 DDC/CI，失败就如实告诉用户。",
            "parameters": {
                "type": "object",
                "properties": {
                    "percent": {"type": "integer", "minimum": 0, "maximum": 100,
                                "description": "0-100 的屏幕亮度"},
                },
                "required": ["percent"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_windows",
            "description": "列出当前桌面可见的窗口标题，用来回答用户“现在开了哪些窗口”。只读，不点、不关。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "focus_window",
            "description": "按标题切换到一个已经打开的窗口；只匹配可见窗口，找到多个候选时返回列表让用户选，不瞎切。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "窗口标题里的关键词"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "window_layout",
            "description": "按标题调整已打开窗口：最大化、最小化、还原、左半屏、右半屏、居中。只操作可见窗口，多个候选先报列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "窗口标题里的关键词"},
                    "action": {"type": "string",
                               "enum": ["maximize", "minimize", "restore",
                                        "snap_left", "snap_right", "center"]},
                },
                "required": ["title", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_theme",
            "description": "切换 Windows 浅色/深色主题；改当前用户注册表并通知系统，部分应用要重开才变。",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "enum": ["dark", "light", "toggle"],
                             "description": "dark=深色，light=浅色，toggle=翻转当前"},
                },
                "required": ["mode"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "monitor_power",
            "description": "关闭显示器（只关屏，不锁屏）；移动鼠标或按键盘会亮回来。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["off"],
                               "description": "目前只支持 off"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "notes",
            "description": "本地备忘：记一条、查看、删除。只在本地配置里，不上传；用户说“记一下/备忘”用 add。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["add", "list", "delete"]},
                    "text": {"type": "string", "description": "备忘内容；删除时也可以匹配"},
                    "id": {"type": "integer", "description": "删除时按编号"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "qq_send_message",
            "description": ("用本机已登录的 QQ 给好友或群发一条消息：会唤起 QQ 客户端、搜索聊天对象、把内容粘进输入框并回车发送。"
                            "只在用户明确要求发 QQ 消息时用；contact 必须用用户原话里的昵称或群名，不确定就先问，绝对不要猜；"
                            "text 原样发送，不要自己改写。send=false 时只打开聊天不发送。"),
            "parameters": {
                "type": "object",
                "properties": {
                    "contact": {"type": "string", "description": "QQ 好友昵称或群名，必须来自用户原话"},
                    "text": {"type": "string", "description": "要发送的消息原文"},
                    "send": {"type": "boolean",
                             "description": "true=直接发送（默认），false=只打开聊天不发送"},
                },
                "required": ["contact", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "qzone_publish",
            "description": ("发一条 QQ 空间说说。需要用户已经在「QQ 空间工具」里扫码登录过空间；"
                            "scope 决定可见范围：all=所有人、friends=QQ 好友、self=仅自己可见（默认）。"
                            "可带一张本机图片的绝对路径。用户明确要求发说说时才用。"),
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "说说正文"},
                    "scope": {"type": "string", "enum": ["all", "friends", "self"],
                              "description": "可见范围，默认 self 仅自己"},
                    "image_path": {"type": "string", "description": "可选，本机图片绝对路径"},
                },
                "required": ["content"],
            },
        },
    },
]


TOOL_TITLES = {
    "open_app": "打开应用", "open_folder": "打开文件夹", "open_url": "打开网址",
    "web_search": "网页搜索", "screenshot": "截图", "read_clipboard": "读剪贴板",
    "get_system_status": "系统状态", "lock_screen": "锁屏",
    "open_pet_window": "打开小羽窗口", "focus_timer": "番茄钟",
    "pet_action": "小羽动作", "set_volume": "调音量", "media_control": "媒体控制",
    "window_control": "窗口操作", "write_clipboard": "写剪贴板",
    "set_reminder": "定时提醒", "open_system_page": "打开设置页",
    "keep_awake": "保持唤醒", "set_brightness": "调亮度",
    "list_windows": "窗口列表", "focus_window": "切换窗口",
    "window_layout": "窗口布局", "system_theme": "系统主题",
    "monitor_power": "关显示器", "notes": "本地备忘",
    "qq_send_message": "发QQ消息", "qzone_publish": "发QQ空间说说",
}
