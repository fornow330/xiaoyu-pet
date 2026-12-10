# -*- coding: utf-8 -*-
"""运行时功能模块：桌面能力、系统工具、模型与工作线程。"""
import extras
import domain
import desktop_ai
import macros
import macro_ui
import menu_ui
import hotkey_ui
import system_tools
import memory_ui
import quick_panel
import scene_ui
import task_ui
import workshop_ui
import chat_assistant_ui
import bubble_ui
import about_ui
import link_core
import cost_core
import persona_core
import qq_core
import link_ui
import screen_utils
import skin_utils
import memory_core
import diary_core
import prompt_text
import llm_client
import sticker_core
import presence_worker
import chat_worker
import ear_worker
import chat_assist_worker
import tutor_workers
import background_workers
import local_llm
import ocr_bridge
import presence
import life
import audio_level
import update as pet_update
import tutor_core
import startup_profile
import config_migrate
import diagnostics


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
