# -*- coding: utf-8 -*-
"""配置结构迁移。

只处理“版本号 -> 新键”的兼容，不负责 UI：
- 旧配置升级时补 install_id / first_run_version / last_run_version；
- 如果升级时磁盘上已经有旧私教计划，打一个 tutor_plan_inherited 标记，
  让界面可以提示“这是旧版本留下的计划”，而不是假装新装自带计划；
- 不主动删除任何用户数据。
"""
from __future__ import annotations
from cfg_safe import num as _num

import secrets

CONFIG_VERSION = 3


def migrate(cfg: dict, current_version: str, has_tutor_plan: bool) -> bool:
    """原地迁移，返回是否发生了结构变化。"""
    changed = False
    try:
        old = _num(cfg.get("config_version"), 0, lo=0, hi=9999)
    except Exception:
        old = 0
    if old < CONFIG_VERSION:
        changed = True
        if has_tutor_plan and not cfg.get("tutor_plan_inherited"):
            cfg["tutor_plan_inherited"] = True
            cfg.setdefault("upgrade_notice", "已保留旧版本配置和私教计划，可在私教窗清除。")
        elif not has_tutor_plan:
            cfg.setdefault("upgrade_notice", "已保留旧版本配置。")
    if not cfg.get("install_id"):
        cfg["install_id"] = secrets.token_hex(8)
        changed = True
    if not cfg.get("first_run_version"):
        cfg["first_run_version"] = str(current_version or "")
        changed = True
    if cfg.get("last_run_version") != str(current_version or ""):
        cfg["last_run_version"] = str(current_version or "")
        changed = True
    cfg["config_version"] = CONFIG_VERSION
    return changed


def acknowledge_tutor_plan(cfg: dict):
    """用户已经看过/处理过继承计划后，清掉提示标记。"""
    cfg.pop("tutor_plan_inherited", None)
    cfg.pop("upgrade_notice", None)
