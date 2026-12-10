# -*- coding: utf-8 -*-
"""对话框之前就要可用的基础 mixin：宏、陪伴、生活与照料。"""
import pet_care_mixin
import pet_life_mixin
import pet_macro_mixin
import pet_presence_mixin


def build(ns):
    pet_macro_mixin.build(ns)
    pet_presence_mixin.build(ns)
    pet_life_mixin.build(ns)
    pet_care_mixin.build(ns)
