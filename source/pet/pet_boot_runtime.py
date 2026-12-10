# -*- coding: utf-8 -*-
"""数据运行时编排：配置装载后，再装配日记、QQ 与记忆。"""
import pet_boot_config
import pet_boot_memory


def build(ns):
    pet_boot_config.build(ns)
    pet_boot_memory.build(ns)
