# -*- coding: utf-8 -*-
"""运行路径与内置云端模型常量。

拆分前这些常量散在 main.py 里，config/asset 模块又各算一份；这里统一成
唯一来源，main.py 和需要早启动的模块都可以直接引用。
"""
import datetime
import os
import sys

if getattr(sys, "frozen", False):
    # 打包成 exe 后，素材、模型、图标跟 exe 放同一目录（不是 PyInstaller 的临时解包目录）。
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

ASSET_DIR = os.path.join(APP_DIR, "assets")
ASSET_PAK = os.path.join(APP_DIR, "assets.pak")
DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")
CFG_PATH = os.path.join(DATA_DIR, "config.json")
STATE_PATH = os.path.join(DATA_DIR, "state.json")
# 运行状态/缓存键单独写 state.json，避免 config 越滚越大。
STATE_KEYS = frozenset({
    "diary_ai_last", "guide_seen", "life_groups_seen", "life_seen",
    "life_seen_day", "life_last", "presence_history", "local_default_v2",
    "startup_history", "startup_last",
    "x", "y", "height", "pos_profiles",
})
TTS_DIR = os.path.join(DATA_DIR, "tts")
SKIN_DIR = os.path.join(DATA_DIR, "skin")
PET_NAME = "小羽"

# 内置云端大模型只保留地址/模型名作为「讯飞星火」预设模板；
# 共享 Key 已移除，必须由使用者自己填写，不再随包分发。
BUILTIN_API_BASE = "https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions"
BUILTIN_API_KEY = ""
BUILTIN_API_MODEL = "spark-x2.6"
BUILTIN_API_UNTIL = datetime.date(2026, 12, 1)


def builtin_api_active():
    return bool(BUILTIN_API_KEY) and datetime.date.today() < BUILTIN_API_UNTIL


_EXPORTS = (
    "APP_DIR", "ASSET_DIR", "ASSET_PAK", "DATA_DIR", "CFG_PATH", "STATE_PATH",
    "STATE_KEYS", "TTS_DIR", "SKIN_DIR", "PET_NAME", "BUILTIN_API_BASE",
    "BUILTIN_API_KEY", "BUILTIN_API_MODEL", "BUILTIN_API_UNTIL",
    "builtin_api_active",
)


def build(ns):
    ns.update({_n: globals()[_n] for _n in _EXPORTS})
