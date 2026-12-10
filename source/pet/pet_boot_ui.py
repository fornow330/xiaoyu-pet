# -*- coding: utf-8 -*-
"""启动中段：先“看得见”，再“想得动”，最后补一次晚绑定。"""
import pet_boot_brain
import pet_boot_late
import pet_boot_view


def boot(ns):
    pet_boot_view.build(ns)
    pet_boot_brain.build(ns)
    pet_boot_late.build(ns)
