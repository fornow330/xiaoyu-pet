# -*- coding: utf-8 -*-
"""PetWindow 的 mixin 模块集中导出；类名由 pet_window.py 直接组合。"""
import pet_macro_mixin
import pet_presence_mixin
import pet_life_mixin
import pet_care_mixin
import pet_feature_mixin
import pet_ai_tools_mixin
import pet_voice_mixin
import pet_entry_mixin
import pet_affinity_mixin
import pet_capture_mixin
import pet_paint_mixin
import pet_mask_mixin
import pet_settings_mixin
import pet_shell_mixin
import pet_domain_mixin
import pet_health_mixin
import pet_chat_state_mixin
import pet_init_mixin
import pet_edge_mixin
import pet_focus_mixin
import pet_drag_mixin
import pet_motion_mixin
import pet_behavior_mixin
import pet_draw_mixin
import pet_screen_mixin
import pet_lifecycle_mixin
import pet_win_tools_mixin
import pet_reminder_mixin


def publish(ns):
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})