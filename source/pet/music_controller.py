# -*- coding: utf-8 -*-
"""音乐软件出声检测：只在真正的音乐播放器出声时触发摇摆。

跟旧版的区别（性能）：
旧版每 3~6 秒做一次 psutil.process_iter(["name"]) 全量扫进程——机器上
开 200 个进程时这一下就是十几毫秒，还带着大量临时对象的创建/回收，
一天下来光“有没有开 QQ 音乐”就烧掉可观的 CPU。

现在改成两条廉价路径，完全不碰 psutil：
1. 已经确认过的播放器 PID 直接记住，只做一次轻量存活检查；
2. 没有缓存时才枚举音频会话（通常个位数），按 PID 反查进程名，
   进程名用 ctypes 直接问内核并缓存。
单次探测超过 12ms 就自动把空跑间隔放长，不跟机器性能较劲。
"""
import ctypes
import ctypes.wintypes as wt
import os
import time

MUSIC_PROCESSES = (
    "cloudmusic.exe", "qqmusic.exe", "spotify.exe", "foobar2000.exe",
    "aimp.exe", "musicbee.exe", "wmplayer.exe", "zunemusic.exe",
)

_QUERY_LIMITED = 0x1000
_k32 = ctypes.windll.kernel32
_user32 = ctypes.windll.user32
_NAME_CACHE = {}        # pid -> (创建时间, 小写进程名)
_NAME_CACHE_MAX = 256
_WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def _window_pids():
    """枚举顶层窗口的 PID：比 pycaw 的会话枚举便宜一个量级。

    播放器哪怕缩到托盘也还有隐藏窗口，所以“有窗口”足以判断它开着；
    真正的“有没有出声”仍由 _tick 里的音频峰值说话。
    """
    pids = []
    u = _user32

    def cb(hwnd, _lparam):
        try:
            pid = wt.DWORD(0)
            u.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if pid.value:
                pids.append(int(pid.value))
        except Exception:
            _ = None
        return True

    try:
        u.EnumWindows(_WNDENUMPROC(cb), 0)
    except Exception:
        return []
    return pids


def _proc_key(pid):
    """拿到 (创建时间, 进程名)；进程不在了返回 None。"""
    pid = int(pid or 0)
    if pid <= 0:
        return None
    h = _k32.OpenProcess(_QUERY_LIMITED, False, pid)
    if not h:
        return None
    try:
        c = wt.FILETIME()
        e = wt.FILETIME()
        k = wt.FILETIME()
        u = wt.FILETIME()
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e),
                                    ctypes.byref(k), ctypes.byref(u)):
            return None
        created = (c.dwHighDateTime << 32) | c.dwLowDateTime
        cached = _NAME_CACHE.get(pid)
        if cached is not None and cached[0] == created:
            return cached
        buf = ctypes.create_unicode_buffer(520)
        size = ctypes.wintypes.DWORD(len(buf))
        if not _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return (created, "")
        name = os.path.basename(buf.value).lower()
        if len(_NAME_CACHE) > _NAME_CACHE_MAX:
            _NAME_CACHE.clear()
        _NAME_CACHE[pid] = (created, name)
        return (created, name)
    finally:
        _k32.CloseHandle(h)


def proc_name(pid):
    item = _proc_key(pid)
    return item[1] if item else ""


class MusicController:
    def __init__(self, pet, cfg_get):
        self.pet = pet
        self._cfg_get = cfg_get
        self._player_pids = set()
        self._proc_cache = False
        self._proc_check_at = 0.0
        self._last_probe_ms = 0.0
        self._last_error = 0.0

    # ---- 检测
    def _cached_players_alive(self):
        """缓存的播放器 PID 还活着就省掉一轮会话枚举。"""
        alive = set()
        for pid in list(self._player_pids):
            item = _proc_key(pid)
            if item and item[1] in MUSIC_PROCESSES:
                alive.add(pid)
        self._player_pids = alive
        return bool(alive)

    def _sniff_players(self):
        """扫一遍顶层窗口的进程名，认出播放器就记下 PID。

        不 import pycaw、不枚举音频会话、更不扫全量进程：窗口加上进程名
        缓存，一次通常只要一两毫秒。真正判断“有没有出声”在 _tick 里做。
        """
        me = os.getpid()
        found = False
        seen = set()
        for pid in _window_pids():
            if pid == me or pid in seen:
                continue
            seen.add(pid)
            if proc_name(pid) in MUSIC_PROCESSES:
                self._player_pids.add(pid)
                found = True
        return found

    def _music_process_open(self):
        now = time.time()
        if now < self._proc_check_at:
            return self._proc_cache
        t0 = time.perf_counter()
        found = self._cached_players_alive() or self._sniff_players()
        self._last_probe_ms = (time.perf_counter() - t0) * 1000.0
        self._proc_cache = bool(found)
        if found:
            gap = 3.0
        elif self._last_probe_ms > 12.0:
            gap = 15.0        # 机器上音频会话多、枚举贵，就别 6 秒一次了
        else:
            gap = 6.0
        self._proc_check_at = now + gap
        return self._proc_cache

    def probe_cost_ms(self):
        return round(float(self._last_probe_ms), 2)

    # ---- 对外
    def tick(self):
        p = self.pet
        if not self._cfg_get("music_dance", True):
            p._music_on = False
            return
        if not self._music_process_open():
            p._music_on = False
            return
        try:
            self._tick()
        except Exception as e:
            # 失败时不要每隔几秒刷一次诊断，交给 log_exception 的节流
            now = time.time()
            if now - self._last_error > 30:
                self._last_error = now
                p._log_soft_error("音乐律动", e)

    def _tick(self):
        p = self.pet
        now = time.time()
        peak = 0.0
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        for s in AudioUtilities.GetAllSessions():
            if s.ProcessId == os.getpid():
                continue
            if proc_name(s.ProcessId) not in MUSIC_PROCESSES:
                continue
            try:
                ctl = getattr(s, "_ctl", None)
                if ctl is None:
                    continue
                peak = max(peak, ctl.QueryInterface(IAudioMeterInformation).GetPeakValue())
            except Exception:
                continue

        p._music_peak = peak
        if peak > 0.025:
            p._music_idle_since = now
            if not p._music_on:
                p._music_on = True
                try:
                    p.power_touch("音乐")
                except Exception:
                    _ = None
                if now > getattr(p, "_music_greet_until", 0.0):
                    p._music_greet_until = now + 300
                    lines = ("这首好听，我晃两下～",
                             "音乐一响，翅膀就自己动了。",
                             "我跟着节拍摇一会儿。",
                             "这旋律不错，我陪你听。")
                    i = (getattr(p, "_music_greet_i", -1) + 1) % len(lines)
                    p._music_greet_i = i
                    p.bubble.show_text(lines[i], p.tail_point(), 2200)
        elif p._music_on and now - p._music_idle_since > 1.5:
            p._music_on = False