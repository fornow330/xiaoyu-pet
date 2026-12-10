# -*- coding: utf-8 -*-
"""功能依赖编排：运行时功能 → 界面模块。"""
import pet_app_deps_runtime
import pet_app_deps_ui


def publish(ns):
    pet_app_deps_runtime.publish(ns)
    pet_app_deps_ui.publish(ns)
