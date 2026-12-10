# -*- coding: utf-8 -*-
"""小羽启动装配：依赖清单播种 → 三段 boot → 崩溃/启动器绑定。"""
import pet_app_deps
import pet_cache_core
import pet_boot_core
import pet_boot_ui
import pet_boot_wire
import pet_crash_boot
import pet_launcher


def build(ns):
    # 先把全部模块、Qt 名称与常量灌进主命名空间，供各 build(ns) 播种。
    pet_app_deps.publish(ns)
    pet_cache_core.build(ns)
    pet_boot_core.boot(ns)
    pet_boot_ui.boot(ns)
    pet_boot_wire.build(ns)
    pet_crash_boot.build(ns)
    pet_launcher.build(ns)
    # boot 模块可能新增名字，收尾再发布一次。
    pet_app_deps.publish(ns)
