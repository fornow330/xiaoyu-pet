# -*- coding: utf-8 -*-
"""配置装载：读取 CFG，并在首次运行或需要迁移时立即落盘。"""
import os

import pet_config_store
import pet_qq_targets


def build(ns):
    pet_qq_targets.build(ns)
    pet_config_store.build(ns)
    CFG = ns["load_cfg"]()
    ns["CFG"] = CFG
    pet_config_store.build(ns)
    ns["STARTUP"].mark("config_loaded")
    if not os.path.exists(ns["STATE_PATH"]) or ns["_CFG_NEEDS_SAVE"][0]:
        ns["save_cfg"](CFG, immediate=True)
