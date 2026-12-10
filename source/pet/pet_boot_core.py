# -*- coding: utf-8 -*-
"""启动前半段：存储基础 → 数据装配 → 配置装载与运行时数据。"""
import pet_boot_data
import pet_boot_runtime
import pet_boot_storage


def boot(ns):
    pet_boot_storage.build(ns)
    pet_boot_data.build(ns)
    pet_boot_runtime.build(ns)
