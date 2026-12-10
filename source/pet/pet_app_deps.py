# -*- coding: utf-8 -*-
"""小羽依赖清单：按基础 / Qt / 功能 / mixin 四层播种到主命名空间。"""
import pet_app_deps_base
import pet_app_deps_features
import pet_app_deps_mixins
import pet_app_deps_qt

import pet_boot_core
import pet_boot_ui
import pet_boot_wire
import pet_launcher


def publish(ns):
    pet_app_deps_base.publish(ns)
    pet_app_deps_qt.publish(ns)
    pet_app_deps_features.publish(ns)
    pet_app_deps_mixins.publish(ns)
    ns.update({k: v for k, v in globals().items()
               if not k.startswith("__") and k != "publish"})
