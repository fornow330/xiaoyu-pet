# -*- coding: utf-8 -*-
"""启动后段：按“基础 mixin → 对话框 → 入口 mixin/热键”的顺序装配。"""
import pet_boot_dialogs
import pet_boot_mixins


def build(ns):
    pet_boot_mixins.build_core(ns)
    pet_boot_dialogs.build(ns)
    pet_boot_mixins.build_entry(ns)
