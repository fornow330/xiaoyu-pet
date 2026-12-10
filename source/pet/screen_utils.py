# -*- coding: utf-8 -*-
"""多显示器与坐标工具：屏幕可用区、换屏落点、人物高度和全屏判定。

从 main.py 拆出；坐标铁律不变：这里返回的都是 Qt 逻辑坐标，
只能喂给 move()/resize() 和窗口自身的几何，不要和 Win32 物理像素混用。
"""
from __future__ import annotations

from PyQt5.QtCore import QPoint, QRect
from PyQt5.QtWidgets import QApplication


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
def fit_height_for_screen(g=None):
    """按屏幕可用高度算一个人物高度：4K 上不至于缩成一个点，小屏上不至于顶满屏幕。"""
    g = g or QApplication.primaryScreen().availableGeometry()
    target = int(round(g.height() * FIT_RATIO))
    lo = max(110, int(round(g.height() * FIT_FLOOR_RATIO)))
    hi = int(min(FIT_CAP, max(lo + 60, int(round(g.height() * 0.62)))))
    return max(lo, min(hi, target))


def ensure_display_fit(force=False):
    """换分辨率/换显示器后重新折算人物高度与最小缩放；返回是否改过。"""
    x, y = CFG.get("x"), CFG.get("y")
    g = geo_at(QPoint(int(x), int(y))) if x is not None and y is not None else geo_at()
    if (not force and CFG.get("screen_w") == g.width()
            and CFG.get("screen_h") == g.height()):
        return False
    h = fit_height_for_screen(g)
    CFG["height"] = h
    CFG["scale_min"] = max(80, int(round(h * 0.42)))
    CFG["screen_w"], CFG["screen_h"] = g.width(), g.height()
    return True


# ------------------------------------------------------- 多显示器
# 坐标铁律（见文件头）：geo_at 返回的是 Qt 逻辑坐标，只能喂给 move()/resize()
# 和窗口自身的 x()/y()/width()/height()，不要再乘 DPI、也不要和 Win32 像素互换。
def screen_at(pt=None):
    """取某个屏幕坐标所在的显示器（鼠标/窗口跑到副屏时所有限制都跟着那块屏）。"""
    if pt is not None:
        sc = QApplication.screenAt(pt)
        if sc is not None:
            return sc
    return QApplication.primaryScreen()


def geo_at(pt=None):
    """那个屏幕的可用区域（扣掉任务栏）。"""
    return screen_at(pt).availableGeometry()


def screen_profile_key(scr=None):
    """位置档案键：显示器名 + 分辨率 + 缩放；同屏同设置才能精确还原。"""
    try:
        scr = scr or screen_at()
        g = scr.geometry()
        return "%s|%dx%d|%.2f" % (
            scr.name() or "screen", g.width(), g.height(),
            float(scr.devicePixelRatio()))
    except Exception:
        return "default|0x0|1.00"


def pos_profile(scr=None):
    """取当前屏幕保存过的位置；没有就返回空字典（首次启动落默认位）。"""
    try:
        profiles = CFG.get("pos_profiles")
        if not isinstance(profiles, dict):
            return {}
        p = profiles.get(screen_profile_key(scr))
        return p if isinstance(p, dict) else {}
    except Exception:
        return {}


def _screen_geometry_from_signature(sig, point):
    """从旧屏幕指纹里找窗口所在的那块屏；分辨率已变时窗口中心可能已经落在屏外。"""
    if not sig:
        return None
    best = None
    for item in sig:
        try:
            r = QRect(int(item[0]), int(item[1]), int(item[2]), int(item[3]))
        except Exception:
            continue
        if r.width() <= 0 or r.height() <= 0:
            continue
        if r.contains(point):
            return r
        dx = max(r.left() - point.x(), 0, point.x() - r.right())
        dy = max(r.top() - point.y(), 0, point.y() - r.bottom())
        d = dx * dx + dy * dy
        if best is None or d < best[0]:
            best = (d, r)
    return best[1] if best is not None else None


def map_relative_pos(x, y, w, h, old_geo, new_geo):
    """换分辨率/换屏时按占旧屏的比例落点，而不是保留绝对像素。"""
    try:
        if (old_geo is None or new_geo is None
                or old_geo.width() <= 0 or old_geo.height() <= 0):
            return int(x), int(y)
        rel_x = (float(x) - float(old_geo.left())) / float(old_geo.width())
        rel_y = (float(y) - float(old_geo.top())) / float(old_geo.height())
        nx = new_geo.left() + int(round(rel_x * max(0, new_geo.width() - int(w))))
        ny = new_geo.top() + int(round(rel_y * max(0, new_geo.height() - int(h))))
        return nx, ny
    except Exception:
        return int(x), int(y)


def _rect_covers_monitor(rect, monitor, tolerance=4):
    """窗口矩形是否真的铺满它所在的那块显示器（不是“尺寸够大”）。

    Qt 的逻辑坐标和 Win32 的物理坐标在 125%/150% 缩放下不是同一套，
    所以全屏判定只用 Win32 的窗口矩形 + MonitorFromWindow，避免高 DPI 误判。
    """
    try:
        l, t, r, b = (int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        ml, mt, mr, mb = (int(monitor[0]), int(monitor[1]),
                          int(monitor[2]), int(monitor[3]))
        tol = max(0, int(tolerance))
        return (l <= ml + tol and t <= mt + tol
                and r >= mr - tol and b >= mb - tol)
    except Exception:
        return False



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return (fit_height_for_screen, ensure_display_fit, screen_at, geo_at,
            screen_profile_key, pos_profile, _screen_geometry_from_signature,
            map_relative_pos, _rect_covers_monitor)
