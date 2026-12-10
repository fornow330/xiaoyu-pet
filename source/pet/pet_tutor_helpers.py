# -*- coding: utf-8 -*-
"""私教计划存储包装 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import os
from cfg_safe import num as _num

import tutor_core

DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")

_EXPORTS = ('DATA_DIR', 'TUTOR_DIR', 'TUTOR_PLAN_PATH', 'TUTOR_PREV_PATH', '_TUTOR', 'tutor_has_prev', 'tutor_archive_current', 'tutor_restore_prev', 'tutor_load', 'tutor_save', 'tutor_clear', 'tutor_plan_ok', 'tutor_day_index', 'tutor_today', 'tutor_date_for_day', 'tutor_done_for', 'tutor_pending_rows', '_tutor_clean_task', 'tutor_parse_plan')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ------------------------------------------------- 私教：学习计划 / 督促 / 问答 / 资料整理
TUTOR_DIR = os.path.join(DATA_DIR, "tutor")
TUTOR_PLAN_PATH = os.path.join(TUTOR_DIR, "plan.json")
TUTOR_PREV_PATH = os.path.join(TUTOR_DIR, "plan_prev.json")
_TUTOR = tutor_core.TutorStore(TUTOR_DIR)


def tutor_has_prev():
    return _TUTOR.has_prev()


def tutor_archive_current():
    """换计划/清计划前留一份上一版，误点或新计划不合适时能一键恢复。"""
    return _TUTOR.archive_current()


def tutor_restore_prev():
    return _TUTOR.restore_prev()


def tutor_load():
    """主计划坏了才读 .bak1；主计划已被清除时直接返回空。"""
    return _TUTOR.load()


def tutor_save(st):
    """原子写入，失败时保留原有计划。"""
    return _TUTOR.save(st)


def tutor_clear(hard=False):
    """删除当前计划与运行时回退副本；hard=True 连上一版也删。"""
    ok = _TUTOR.clear(hard=hard)
    if ok:
        try:
            config_migrate.acknowledge_tutor_plan(CFG)
            save_cfg(CFG)
        except Exception:
            softlog.log_exception('main.tutor_clear@2199', gap=60)
            pass
    return ok


def tutor_plan_ok(plan):
    """只有天数齐全、每天都有任务，才算一份可替换旧计划的新计划。"""
    return tutor_core.plan_ok(plan)


def tutor_day_index(st):
    """今天是计划的第几天（从 1 开始）；计划开始前一天返回 0。"""
    return tutor_core.day_index(st)


def tutor_today(st):
    return tutor_core.today(st)


def tutor_date_for_day(st, day):
    """计划第 day 天对应的日历日期（YYYY-MM-DD）；算不出来返回空串。"""
    return tutor_core.date_for_day(st, day)


def tutor_done_for(st, date_str):
    return tutor_core.done_for(st, date_str)


def tutor_pending_rows(st, lookback=2, include_done=False):
    """今天 + 最近几天没做完的任务，供界面和提醒共用。"""
    try:
        lookback = _num(CFG.get("tutor_lookback_days"), lookback, lo=1, hi=60)
    except Exception:
        lookback = max(1, int(lookback))
    return tutor_core.pending_rows(st, lookback, include_done)


def _tutor_clean_task(text):
    return tutor_core.clean_task(text)


def tutor_parse_plan(text, days, subject, goal, minutes, level="入门"):
    return tutor_core.parse_plan(text, days, subject, goal, minutes, level)
