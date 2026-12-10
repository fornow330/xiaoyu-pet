# -*- coding: utf-8 -*-
"""小羽自身基础模块：路径、配置、缓存、启动信息等。"""
import pet_system_state
import pet_persona_data
import pet_ui_metrics
import pet_prompt_specs
import pet_tutor_helpers
import pet_diary_store
import pet_logging_core
import pet_app_status
import pet_tts_cache
import pet_cache_core
import pet_crash_boot
import pet_ui_styles
import pet_vosk_model
import pet_chat_history
import pet_win_input
import pet_scene_cards
import pet_config_store
import pet_asset_pak
import pet_startup_info
import pet_runtime_paths
import pet_qq_targets
import pet_voice_data
import pet_sprites_bind
from pet_window import PetWindow


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
