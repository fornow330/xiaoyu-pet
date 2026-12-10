# -*- coding: utf-8 -*-
"""启动前半段之一：路径、缓存、启动信息、资源包、配置与日志。"""
import pet_asset_pak
import pet_config_store
import pet_logging_core
import pet_runtime_paths
import pet_startup_info
import pet_tts_cache


def build(ns):
    pet_runtime_paths.build(ns)
    pet_tts_cache.build(ns)
    pet_startup_info.build(ns)
    pet_asset_pak.build(ns)
    pet_config_store.build(ns)
    pet_logging_core.build(ns)
