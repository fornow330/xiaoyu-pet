# -*- coding: utf-8 -*-
"""桌宠的小型控制器：先把提醒的存储/排程从 PetWindow 里剥出来。

只做状态和调度，不直接碰 Qt 控件；定时器由调用方注入，方便单测。
"""
from __future__ import annotations
from cfg_safe import num as _num

import time


def next_seq_id(cfg, seq_key, records):
    """配置里保存的单调编号；取消/删除后也不回收，避免旧定时器或旧引用命中新条目。"""
    try:
        seq = _num(cfg.get(seq_key), 0, lo=0, hi=1000000000)
    except Exception:
        seq = 0
    ids = []
    for rec in records or ():
        try:
            ids.append(int(rec.get("id", 0)))
        except Exception:
            continue
    seq = max(seq, max(ids) if ids else 0) + 1
    cfg[seq_key] = seq
    return seq


class VoiceMuteState:
    """临时闭麦的截止时间和“闭麦前是否在语音”，不碰界面。"""

    def __init__(self):
        self.until = 0.0
        self.prev_voice_on = False

    def left(self, now=None):
        now = time.time() if now is None else now
        return max(0, int(self.until - now))

    def muted(self, now=None):
        return self.left(now) > 0

    def start(self, minutes, voice_on=False, now=None):
        now = time.time() if now is None else now
        self.until = now + max(1, int(minutes or 5)) * 60
        self.prev_voice_on = bool(voice_on)

    def clear(self):
        """闭麦结束：返回闭麦前是否在语音，供调用方决定要不要恢复。"""
        was = self.prev_voice_on
        self.until = 0.0
        self.prev_voice_on = False
        return was


class ReminderController:
    """用户提醒的记录、排程和到点回调。"""

    # Qt 的 singleShot 间隔是 32 位毫秒：超过约 24 天会溢出成负数（立刻触发或永不触发）。
    # 这里统一按 12 小时一段接力，既安全又不会因为休眠/改系统时间漂太多。
    MAX_DELAY_MS = 12 * 3600 * 1000

    def __init__(self, owner, cfg, save, single_shot):
        self.owner = owner
        self.cfg = cfg
        self.save = save
        self.single_shot = single_shot

    @property
    def records(self):
        rs = self.cfg.get("reminders")
        if not isinstance(rs, list):
            rs = []
            self.cfg["reminders"] = rs
        return rs

    def schedule(self, rec):
        try:
            try:
                due = float(rec.get("due", 0))
            except Exception:
                # 坏 due 不能直接放弃排程，否则这条提醒永远不会再出现；按“现在到点”处理。
                due = time.time()
            delay = int((due - time.time()) * 1000)
            delay = max(0, min(delay, self.MAX_DELAY_MS))
            rid = rec.get("id", 0)
            self.single_shot(delay, lambda: self.fire(rid))
        except Exception:
            return False
        return True

    def _find(self, rs, rid):
        for r in rs:
            if not isinstance(r, dict):
                continue          # 配置被手改坏时混进的字符串条目，直接跳过
            try:
                if int(r.get("id", 0)) == int(rid):
                    return r
            except Exception:
                # 旧配置里的 id 可能是 "7" 这类字符串；数字比较失败时再用字符串兜底。
                if str(r.get("id", "")) == str(rid):
                    return r
        return None

    def fire(self, rid):
        rec = None
        try:
            rs = self.records
            rec = self._find(rs, rid)
            if not rec:
                return False
            # 分段计时到点但真实时间还没到（长提醒/系统时间被改）：接着排，不误报
            try:
                due = float(rec.get("due", 0))
            except Exception:
                # 坏 due 按“已经到点”处理，别让这条提醒永远卡在列表里。
                due = 0.0
            if due > time.time() + 1.0:
                self.schedule(rec)
                return False
            # 先弹提醒，成功后才从列表里删。之前先删再弹，界面一抛异常
            # 这条提醒就彻底丢了，用户连补看的地方都没有。
            self.owner._show_custom_reminder(rec.get("text"))
            rs.remove(rec)
            self.save(self.cfg)
            return True
        except Exception:
            # 弹窗偶发失败不能把这条提醒永久悬空：1 分钟后再试一次。
            # 新的 due 必须写回原记录并落盘，否则重启后 restore() 会拿着过期的
            # due 立刻再弹一次，和界面里显示的时间也对不上。
            if rec is not None:
                try:
                    rec["due"] = time.time() + 60
                except Exception as due_exc:
                    _ = due_exc
                    return False
                try:
                    self.save(self.cfg)
                except Exception as save_exc:
                    _ = save_exc
                try:
                    self.schedule(rec)
                except Exception as sched_exc:
                    _ = sched_exc
                    return False
            return False

    def restore(self):
        count = 0
        try:
            for rec in list(self.records):
                if not isinstance(rec, dict):
                    continue
                if self.schedule(rec):
                    count += 1
        except Exception:
            return count
        return count
