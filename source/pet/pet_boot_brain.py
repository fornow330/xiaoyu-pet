# -*- coding: utf-8 -*-
"""启动中段之二：先人格与 LLM，再工作线程与语音识别。"""
import pet_boot_persona
import pet_boot_workers


def build(ns):
    pet_boot_persona.build(ns)
    pet_boot_workers.build(ns)
