# -*- coding: utf-8 -*-
"""启动中段之一：屏幕、皮肤、立绘与语音这些“看得见”的部分。"""
import screen_utils
import skin_utils
import voice

import pet_prompt_specs
import pet_sprites_bind
import pet_ui_metrics
import pet_voice_data


def build(ns):
    pet_prompt_specs.build(ns)
    pet_ui_metrics.build(ns)
    (fit_height_for_screen, ensure_display_fit, screen_at, geo_at,
     screen_profile_key, pos_profile, screen_geometry_from_signature,
     map_relative_pos, rect_covers_monitor) = screen_utils.build(ns)
    ns.update({
        "fit_height_for_screen": fit_height_for_screen,
        "ensure_display_fit": ensure_display_fit,
        "screen_at": screen_at, "geo_at": geo_at,
        "screen_profile_key": screen_profile_key,
        "pos_profile": pos_profile,
        "_screen_geometry_from_signature": screen_geometry_from_signature,
        "map_relative_pos": map_relative_pos,
        "_rect_covers_monitor": rect_covers_monitor,
    })
    pet_ui_metrics.build(ns)

    (custom_skin_path, custom_skin_active,
     load_custom_skin) = skin_utils.build(ns)
    ns["custom_skin_path"] = custom_skin_path
    ns["custom_skin_active"] = custom_skin_active
    ns["load_custom_skin"] = load_custom_skin
    pet_sprites_bind.build(ns)

    pet_voice_data.build(ns)
    ns["Speaker"] = voice.build(ns)
