# -*- coding: utf-8 -*-
"""对话框到位后的入口 mixin 与热键绑定。"""
import hotkey_ui
import pet_affinity_mixin
import pet_ai_tools_mixin
import pet_behavior_mixin
import pet_capture_mixin
import pet_chat_state_mixin
import pet_domain_mixin
import pet_drag_mixin
import pet_doubao_mixin
import pet_draw_mixin
import pet_edge_mixin
import pet_entry_mixin
import pet_feature_mixin
import pet_focus_mixin
import pet_health_mixin
import pet_init_mixin
import pet_lifecycle_mixin
import pet_mask_mixin
import pet_motion_mixin
import pet_paint_mixin
import pet_live_mixin
import pet_mcp_mixin
import pet_peek_mixin
import pet_power_mixin
import pet_privacy_mixin
import pet_reminder_mixin
import pet_screen_mixin
import pet_settings_mixin
import pet_shell_mixin
import pet_voice_mixin
import pet_win_tools_mixin


def build(ns):
    pet_feature_mixin.build(ns)
    pet_ai_tools_mixin.build(ns)
    pet_voice_mixin.build(ns)
    pet_entry_mixin.build(ns)
    pet_affinity_mixin.build(ns)
    pet_capture_mixin.build(ns)
    pet_paint_mixin.build(ns)
    pet_mask_mixin.build(ns)
    pet_settings_mixin.build(ns)
    pet_shell_mixin.build(ns)
    pet_domain_mixin.build(ns)
    pet_health_mixin.build(ns)
    pet_chat_state_mixin.build(ns)
    pet_init_mixin.build(ns)
    pet_edge_mixin.build(ns)
    pet_focus_mixin.build(ns)
    pet_drag_mixin.build(ns)
    pet_motion_mixin.build(ns)
    pet_behavior_mixin.build(ns)
    pet_draw_mixin.build(ns)
    pet_screen_mixin.build(ns)
    pet_lifecycle_mixin.build(ns)
    pet_win_tools_mixin.build(ns)
    pet_reminder_mixin.build(ns)
    pet_privacy_mixin.build(ns)
    pet_peek_mixin.build(ns)
    pet_mcp_mixin.build(ns)
    pet_live_mixin.build(ns)
    pet_power_mixin.build(ns)
    pet_doubao_mixin.build(ns)

    pw = ns["PetWindow"]
    (pw._log_hotkey_state, pw.hotkey_map, pw.fix_hotkey_conflicts,
     pw.notify_hotkey_conflicts, pw.notify_hotkey_autofixed,
     pw.start_hotkey, pw.suspend_hotkey,
     pw._hotkey_fire) = hotkey_ui.build(ns)

