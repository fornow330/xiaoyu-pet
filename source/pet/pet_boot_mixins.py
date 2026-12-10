# -*- coding: utf-8 -*-
"""启动后段之二：基础 mixin → 入口 mixin/热键。"""
import pet_boot_mixins_core
import pet_boot_mixins_entry


def build_core(ns):
    pet_boot_mixins_core.build(ns)


def build_entry(ns):
    pet_boot_mixins_entry.build(ns)
