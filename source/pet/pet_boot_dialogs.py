# -*- coding: utf-8 -*-
"""启动后段之一：先基础对话框，再扩展窗口与系统工具。"""
import pet_boot_dialogs_basic
import pet_boot_dialogs_extra


def build(ns):
    pet_boot_dialogs_basic.build(ns)
    pet_boot_dialogs_extra.build(ns)
