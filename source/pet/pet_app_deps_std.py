# -*- coding: utf-8 -*-
"""标准库、日志与热键：启动最早依赖的一层名字。"""
import asyncio
import atexit
from collections import deque
import ctypes
import datetime
import glob
import hashlib
import html as _html
import inspect
import json
import queue
import math
import os
import random
import re
import shutil
import softlog
from hotkeys import (HOTKEY_MODS, HotKeyThread, check_hotkeys, parse_hotkey,
                     suggest_hotkey)  # noqa: F401
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

# 兼容旧代码里的可用性判断；不再在主进程 import rapidocr。
try:
    import importlib.util as _ilu
    _rapidocr = object() if _ilu.find_spec("rapidocr_onnxruntime") else None
except Exception:
    _rapidocr = None


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
