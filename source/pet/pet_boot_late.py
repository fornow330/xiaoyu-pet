# -*- coding: utf-8 -*-
"""启动中段收尾：CFG 与日志齐备后，把状态、人格、度量等再绑定一次。"""
import pet_app_status
import pet_cache_core
import pet_diary_store
import pet_logging_core
import pet_persona_data
import pet_prompt_specs
import pet_system_state
import pet_tts_cache
import pet_tutor_helpers
import pet_ui_metrics


def build(ns):
    pet_system_state.build(ns)
    pet_persona_data.build(ns)
    pet_ui_metrics.build(ns)
    pet_prompt_specs.build(ns)
    pet_tutor_helpers.build(ns)
    pet_diary_store.build(ns)
    pet_logging_core.build(ns)
    pet_app_status.build(ns)
    pet_tts_cache.build(ns)
    pet_cache_core.build(ns)
