# -*- coding: utf-8 -*-
"""界面模块：样式、语音、聊天、私教、体检、设置与简单对话框。"""
import ui_kit
import voice
import chat_ui
import tutor_ui
import health_ui
import settings_ui
import simple_dialogs
import pet_controllers
from ui_kit import (SCROLLBAR_QSS, STYLE_SET, _OutsideCloseMixin,
                    attach_outside_close, attach_generic_outside_close,
                    outside_close_common)


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
