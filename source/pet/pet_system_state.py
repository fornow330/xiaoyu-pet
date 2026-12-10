# -*- coding: utf-8 -*-
"""系统音量与亮度状态 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
"""
import ctypes
import os

_EXPORTS = ('system_volume_state', 'system_brightness_state', 'system_volume_text')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ----------------------------------------------------------------- 桌宠窗口
# 快捷面板每秒刷一次音量；每次 GetSpeakers() 都要枚举一遍音频设备，
# 缓存住 EndpointVolume，设备切换/失效时再重建（COM 对象按线程缓存，
# 跨线程复用会直接抛异常，那时宁可不缓存）。
_VOL_ENDPOINT = [None]
_VOL_OWNER_THREAD = [None]


def _volume_endpoint():
    import threading
    tid = threading.get_ident()
    if _VOL_ENDPOINT[0] is not None and _VOL_OWNER_THREAD[0] == tid:
        return _VOL_ENDPOINT[0]
    from pycaw.pycaw import AudioUtilities
    endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    _VOL_ENDPOINT[0] = endpoint
    _VOL_OWNER_THREAD[0] = tid
    return endpoint


def system_volume_state():
    """当前系统音量 (百分比, 是否静音)；读不到返回 None，调用方要如实提示。"""
    try:
        vol = _volume_endpoint()
        pct = int(round(vol.GetMasterVolumeLevelScalar() * 100))
        return max(0, min(100, pct)), bool(vol.GetMute())
    except Exception:
        _VOL_ENDPOINT[0] = None      # 设备被拔掉/COM 失效：丢掉缓存，下次重建
        _VOL_OWNER_THREAD[0] = None
        return None


def system_brightness_state():
    """读当前屏幕亮度（0-100）；读不到返回 None，不猜。"""
    try:
        import ctypes
        from ctypes import wintypes

        class PHYSICAL_MONITOR(ctypes.Structure):
            _fields_ = [("hPhysicalMonitor", wintypes.HANDLE),
                        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128)]

        user32 = ctypes.windll.user32
        dxva2 = ctypes.windll.dxva2
        hmon = user32.MonitorFromWindow(user32.GetDesktopWindow(), 1)
        count = wintypes.DWORD()
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(count)) or count.value < 1:
            return None
        arr = (PHYSICAL_MONITOR * count.value)()
        if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, count.value, arr):
            return None
        mn, cur, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        ok = dxva2.GetMonitorBrightness(arr[0].hPhysicalMonitor,
                                        ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx))
        dxva2.DestroyPhysicalMonitors(count.value, arr)
        if ok and mx.value > 0:
            return max(0, min(100, int(round(cur.value * 100.0 / mx.value))))
        return CFG.get("last_brightness")
    except Exception:
        return CFG.get("last_brightness")


def system_volume_text():
    """给场景卡片显示当前音量；没装 pycaw 或没有音频设备时如实写读不到。"""
    state = system_volume_state()
    if state is None:
        return "读不到"
    pct, mute = state
    return "%d%%%s" % (pct, "（静音）" if mute else "")
