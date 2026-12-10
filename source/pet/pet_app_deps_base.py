# -*- coding: utf-8 -*-
"""基础依赖编排：标准库/日志热键 → 小羽基础模块。"""
import pet_app_deps_core
import pet_app_deps_std


def publish(ns):
    pet_app_deps_std.publish(ns)
    pet_app_deps_core.publish(ns)
