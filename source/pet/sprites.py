# -*- coding: utf-8 -*-
"""立绘帧、缩放、摆动和探头缓存。

从 main.py 抽出来的纯渲染层：不读全局配置、不碰窗口和计时器。
main 启动时用 bind() 注入素材读取函数，避免循环 import。
"""
from __future__ import annotations

import json
import math
import threading

from PyQt5 import QtGui
from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QPixmap, QRegion

import softlog

_NP = None
_NP_LOCK = threading.Lock()
_NP_STARTED = False

# Q 版眼神微动作：第一次需要某一方向时才生成，启动阶段不预渲染。
_Q_EYE_VARIANTS = {
    "eye_left": (-2, 0),
    "eye_right": (2, 0),
    "eye_up": (0, -2),
    "eye_down": (0, 2),
}


def _numpy():
    """摆动逐像素运算才需要 numpy；启动时不在主线程导入。"""
    global _NP
    if _NP is not None:
        return _NP
    with _NP_LOCK:
        if _NP is None:
            import numpy as _np
            _NP = _np
    return _NP


def warmup():
    """窗口显示后在后台把 numpy 读进内存，避免第一帧摆动时主线程卡一下。"""
    global _NP_STARTED
    if _NP is not None:
        return
    with _NP_LOCK:
        if _NP_STARTED:
            return
        _NP_STARTED = True

    def work():
        try:
            _numpy()
        except Exception:
            softlog.log_exception('sprites.warmup.work@58', gap=60)
            pass

    threading.Thread(target=work, name="sprite-warmup", daemon=True).start()

_ASSET_BYTES = None
_ASSET_PIXMAP = None
_CUSTOM_SKIN = None


def bind(asset_bytes, asset_pixmap, load_custom_skin):
    global _ASSET_BYTES, _ASSET_PIXMAP, _CUSTOM_SKIN
    _ASSET_BYTES = asset_bytes
    _ASSET_PIXMAP = asset_pixmap
    _CUSTOM_SKIN = load_custom_skin


def _asset_bytes(name):
    try:
        return _ASSET_BYTES(name) if _ASSET_BYTES else b""
    except Exception as exc:
        softlog.log_exception("sprites.asset_bytes", exc, detail=str(name))
        return b""


def _asset_pixmap(name):
    try:
        return _ASSET_PIXMAP(name) if _ASSET_PIXMAP else None
    except Exception as exc:
        softlog.log_exception("sprites.asset_pixmap", exc, detail=str(name))
        return None


def _lru_get(d, key, default=None):
    try:
        v = d.pop(key)
    except KeyError:
        return default
    d[key] = v
    return v


def _lru_put(d, key, val, maxn):
    try:
        d.pop(key, None)
    except Exception:
        softlog.log_exception('sprites._lru_put@103', gap=60)
        pass
    d[key] = val
    while len(d) > maxn:
        try:
            d.pop(next(iter(d)))
        except Exception:
            break


# 一张 pixmap 按 4 字节/像素估算；缩放缓存既有 48 张上限也有整体字节上限，
# 免得 4K 屏上“张数没超”但实际吃掉上百 MB 显存/内存。
_PIXMAP_BUDGET = 64 * 1024 * 1024
_SWAY_BUDGET = 40 * 1024 * 1024
_HEAD_BUDGET = 24 * 1024 * 1024
_PEEK_BUDGET = 16 * 1024 * 1024


def _pm_bytes(pm):
    try:
        return max(0, int(pm.width()) * int(pm.height()) * 4)
    except Exception:
        return 0


def cache_bytes(d):
    """缓存当前占用的估算字节数，给诊断面板和测试用。"""
    return sum(_pm_bytes(v) for v in d.values())


def _lru_put_budget(d, key, val, maxn, budget):
    _lru_put(d, key, val, maxn)
    while len(d) > 1 and cache_bytes(d) > budget:
        try:
            d.pop(next(iter(d)))
        except Exception:
            break


# 摆动用的坐标网格只跟画布尺寸有关，10 个相位共用一套，别每帧重新 np.arange
_PROFILE_CACHE = {}
_PROFILE_MAX = 8


def _profiles(w, h, char_box):
    key = (int(w), int(h), int(char_box.get("y", 0)), int(char_box.get("h", h)))
    hit = _PROFILE_CACHE.get(key)
    if hit is not None:
        return hit
    import numpy as np
    cb_top = float(char_box.get("y", 0))
    cb_bottom = cb_top + float(char_box.get("h", h))
    yy = np.arange(h, dtype=np.float32)[:, None]
    prof_y = np.clip((cb_bottom - yy) / max(1.0, cb_bottom - cb_top), 0.0, 1.0) ** 1.25
    xx = np.arange(w, dtype=np.float32)[None, :]
    half = w * 0.5
    prof_x = np.clip(np.abs(xx - half) / half, 0.0, 1.0) ** 2.2
    val = (xx, prof_y, prof_x, np.clip(prof_y * 1.5, 0.0, 1.0))
    if len(_PROFILE_CACHE) >= _PROFILE_MAX:
        try:
            _PROFILE_CACHE.pop(next(iter(_PROFILE_CACHE)))
        except Exception:
            softlog.log_exception('sprites._profiles@164', gap=60)
            pass
    _PROFILE_CACHE[key] = val
    return val


class Sprites:
    """统一画布上的各帧立绘；按显示高度缓存缩放结果。

    摆动（"丝滑"）用两档权重叠加实现：
    - 身体层：越靠上摆动越大、脚底为零，形成轻微的重心晃动；
    - 头发/翅膀层：靠画面外侧的像素走另一个相位，产生发型和翅膀的滞后摆动。
    逐像素横移是在原始画布尺寸上算好再缓存的，不会出现切片错位的接缝。
    """

    SWAY_STEPS = 10

    def __init__(self, folder):
        self.frames = {}
        self.cache = {}
        self.sway_cache = {}
        meta = {}
        try:
            data = _asset_bytes("parts.json")
            if data:
                meta = json.loads(data.decode("utf-8"))
        except Exception:
            softlog.log_exception('sprites.Sprites.__init__@190', gap=60)
            pass
        def _meta_num(key, default, cast=float):
            """素材元数据被改坏（"480px"、null）时不能让整个程序起不来。"""
            try:
                v = cast(meta.get(key, default))
            except Exception:
                return cast(default)
            if isinstance(v, float) and (v != v or v < 0):   # NaN / 负数
                return cast(default)
            return v

        self.char_h = _meta_num("char_height", 480) or 480.0
        self.char_box = meta.get("char_box") or {"x": 0, "y": 0, "w": 0, "h": 480}
        # hands_eyes：闭眼时用双手捂眼（隐私遮挡、AI 让她害羞时用）
        for name in ("idle", "wave", "happy", "sleep", "pose_tiptoe", "pose_shift",
                     "walk_a", "walk_b", "hands_eyes",
                     "eye_left", "eye_right", "eye_up", "eye_down", "blink_closed"):
            pm = _asset_pixmap(name + ".png")
            if pm is not None:
                self.frames[name] = pm
        if "idle" not in self.frames:
            raise RuntimeError("缺少 assets/idle.png，请先运行 tools\\make_sprites.py")
        self.canvas_w = self.frames["idle"].width()
        self.canvas_h = self.frames["idle"].height()
        # 贴边形态的三张素材默认不用；等第一次贴底/贴侧/缩羽毛时再解码。
        self.wing = None
        self._wing_loaded = False
        self.peek = None
        self._peek_loaded = False
        self.peek_frac = _meta_num("peek_frac", 0.33)
        self.peek_ratio = _meta_num("peek_ratio", 0.62)
        self.peek_cache = {}
        self.head = None
        self._head_loaded = False
        self.head_ratio = _meta_num("head_ratio", 0.30)
        self.head_h = _meta_num("head_h", 144, int)
        self.head_w = _meta_num("head_w", 150, int)
        self.head_cache = {}
        self.box_cache = {}
        self.q_frames = {}
        self._q_loaded = False
        # 默认是原版造型：启动只解码 Q 版 idle 作为“有没有 Q 版素材”的判断，
        # 其余 Q 版帧等第一次切 Q 版时再加载，省掉启动期无用的 PNG 解码。
        pm = _asset_pixmap("q_idle.png")
        if pm is not None:
            self.q_frames["idle"] = pm
        self.q_mode = False
        custom = _CUSTOM_SKIN(self.canvas_w, self.canvas_h) if _CUSTOM_SKIN else None
        self.custom_skin = custom is not None
        if custom is not None:
            self.q_frames = {"idle": custom}
            self._q_loaded = True
            self.frames["idle"] = custom
        # 眼神四向变体和 Q 版踮脚/换重心等程序化帧都先不做，等真正切到 Q 版时再生成。
        self.q_head = None
        self.q_peek = None
        self._q_peek_loaded = False
        if "idle" in self.q_frames:
            base = self.q_frames["idle"]
            self.q_head = base.copy(0, 0, base.width(), int(base.height() * 0.56))

    def ensure_head(self):
        if not self._head_loaded:
            self._head_loaded = True
            self.head = _asset_pixmap("head.png")
        return self.head

    def ensure_peek(self):
        if not self._peek_loaded:
            self._peek_loaded = True
            self.peek = _asset_pixmap("peek.png")
        return self.peek

    def ensure_wing(self):
        if not self._wing_loaded:
            self._wing_loaded = True
            self.wing = _asset_pixmap("wing.png")
        return self.wing

    def ensure_q_peek(self):
        if not self._q_peek_loaded:
            self._q_peek_loaded = True
            self.q_peek = _asset_pixmap("q_peek.png")
            if self.q_peek is None:
                self.q_peek = self.q_frames.get("idle")
        return self.q_peek

    def _render_q_variant(self, base, dx=0, dy=0, angle=0.0, sx=1.0, sy=1.0, shear=0.0):
        """用 Q 版 idle 程序化生成一个微动作帧；只在真正需要时调用。"""
        from PyQt5.QtGui import QPainter
        w, h = base.width(), base.height()
        pm = QtGui.QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        t = QtGui.QTransform()
        t.translate(w / 2.0 + dx, h + dy)
        t.shear(shear, 0.0)
        t.rotate(angle)
        t.scale(sx, sy)
        t.translate(-w / 2.0, -h)
        p.setTransform(t)
        p.drawPixmap(0, 0, base)
        p.end()
        return pm

    def _ensure_eye_variant(self, name):
        """眼神帧按需生成：不眨眼时完全不付这笔全画布合成成本。"""
        if name in self.q_frames:
            return
        spec = _Q_EYE_VARIANTS.get(name)
        base = self.q_frames.get("idle")
        if spec is None or base is None:
            return
        dx, dy = spec
        self.q_frames[name] = self._render_q_variant(base, dx=dx, dy=dy)

    def _load_q_frames(self):
        """按需加载 Q 版其余帧；默认原版启动时不付这部分解码成本。"""
        if self._q_loaded:
            return
        self._q_loaded = True
        if self.custom_skin:
            return
        for name in ("wave", "happy", "sleep", "blink_closed", "walk_a", "walk_b",
                     "hands_eyes"):
            if name in self.q_frames:
                continue
            pm = _asset_pixmap("q_" + name + ".png")
            if pm is None and name == "blink_closed":
                pm = _asset_pixmap("q_blink.png")
            if pm is not None:
                self.q_frames[name] = pm

    def _build_q_variants(self, with_eyes=True):
        if "idle" not in self.q_frames:
            return
        base = self.q_frames["idle"]
        # 走路帧来自 q_walk_a/b 素材；只有缺帧时才补程序化微动作，避免白渲染。
        variants = {
            "pose_tiptoe": {"sy": 1.035, "dy": -3},
            "pose_shift": {"dx": 4, "shear": 0.010},
            "walk_a": {"dx": -2, "angle": -3.0},
            "walk_b": {"dx": 2, "angle": 3.0},
        }
        for name, kwargs in variants.items():
            if name not in self.q_frames:
                self.q_frames[name] = self._render_q_variant(base, **kwargs)
        if with_eyes:
            for name in _Q_EYE_VARIANTS:
                self._ensure_eye_variant(name)

    def remember_box(self, height, box):
        """把 make_mask 顺手算出的并集包围盒记进 content_box 缓存，省一次全帧扫描。"""
        if box is not None and not box.isNull():
            _lru_put(self.box_cache, (int(round(height)), bool(self.q_mode)), box, 24)

    def content_box(self, height):
        key = (int(round(height)), bool(self.q_mode))
        box = self.box_cache.get(key)
        if box is not None:
            return box
        box = QRect()
        for name in self._frame_set():
            if name in ("eye_left", "eye_right", "eye_up", "eye_down", "blink_closed"):
                continue
            img = self.scaled(name, height).toImage()
            try:
                m = img.createAlphaMask()
                r = QRegion(QtGui.QBitmap.fromImage(m)).boundingRect()
            except Exception:
                continue
            box = r if box.isNull() else box.united(r)
        if box.isNull():
            box = QRect(0, 0, self.window_size(height)[0], self.window_size(height)[1])
        # 滚轮缩放会换出很多不同高度，按张数封顶，避免 box_cache 无界增长。
        _lru_put(self.box_cache, key, box, 24)
        return box

    def head_scaled(self, height):
        key = (int(round(height)), bool(self.q_mode))
        pm = self.head_cache.get(key)
        if pm is None:
            src = self.q_head if (self.q_mode and self.q_head is not None) else self.ensure_head()
            if src is None:
                return None
            k = float(height) / float(src.height())
            w = max(1, int(round(src.width() * k)))
            h = max(1, int(round(src.height() * k)))
            pm = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            _lru_put_budget(self.head_cache, key, pm, 24, _HEAD_BUDGET)
        return pm

    def peek_scaled(self, height, flip):
        key = (int(round(height)), bool(flip), bool(self.q_mode))
        pm = self.peek_cache.get(key)
        if pm is None:
            src = self.ensure_q_peek() if self.q_mode else self.ensure_peek()
            if src is None:
                return None
            k = float(height) / float(src.height())
            w = max(1, int(round(src.width() * k)))
            h = max(1, int(round(src.height() * k)))
            pm = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if flip:
                pm = pm.transformed(QtGui.QTransform().scale(-1, 1))
            _lru_put_budget(self.peek_cache, key, pm, 40, _PEEK_BUDGET)
        return pm

    def head_size(self, height):
        src = self.q_head if (self.q_mode and self.q_head is not None) else self.ensure_head()
        if src is None:
            return (max(1, int(round(height))), max(1, int(round(height))))
        k = float(height) / float(src.height())
        return (max(1, int(round(src.width() * k))), max(1, int(round(height))))

    def peek_size(self, height):
        src = self.ensure_q_peek() if self.q_mode else self.ensure_peek()
        if src is None:
            return (max(1, int(round(height))), max(1, int(round(height))))
        k = float(height) / float(src.height())
        return (max(1, int(round(src.width() * k))), max(1, int(round(height))))

    def _frame_set(self):
        return self.q_frames if (self.q_mode and self.q_frames) else self.frames

    def set_q_mode(self, on):
        if on:
            self._load_q_frames()
        on = bool(on and self.q_frames)
        if on == self.q_mode:
            return
        self.q_mode = on
        self.cache.clear()
        self.sway_cache.clear()
        self.box_cache.clear()
        if on:
            # Q 版真正启用时才补踮脚/换重心/走路微动作，默认原版启动不为它们付合成成本。
            self._build_q_variants(with_eyes=False)

    def swayed(self, name, step):
        if self.q_mode:
            self._ensure_eye_variant(name)
        frames = self._frame_set()
        name = name if name in frames else "idle"
        key = (name, step, self.q_mode)
        pm = _lru_get(self.sway_cache, key)
        if pm is not None:
            return pm
        base = frames[name]
        src = base.toImage().convertToFormat(QtGui.QImage.Format_RGBA8888)
        w, h = src.width(), src.height()
        np = _NP
        if np is None:
            # 后台还没把 numpy 读进来：先返回未摆动的帧，别让主线程卡在 import 上。
            warmup()
            return base
        buf = src.constBits()
        buf.setsize(h * w * 4)
        arr = np.frombuffer(buf, np.uint8).reshape(h, w, 4)
        ph = 2.0 * math.pi * step / float(self.SWAY_STEPS)

        cb = self.char_box
        xx, prof_y, prof_x, prof_y15 = _profiles(w, h, cb)

        amp_body = 3.2
        dxf = (amp_body * math.sin(ph) * prof_y
               + 2.2 * math.sin(ph + 1.15) * prof_x * prof_y15)
        dx = np.rint(dxf).astype(np.int32)

        src_idx = xx - dx
        valid = (src_idx >= 0) & (src_idx < w)
        src_idx = np.clip(src_idx, 0, w - 1).astype(np.int32)
        # 索引的通道维只有 1，take_along_axis 会按 arr 的 4 通道自动广播；
        # 以前先 repeat(4) 只是多分配一份和整帧一样大的索引数组。
        out = np.take_along_axis(arr, src_idx[..., None], axis=1)
        out[~valid] = 0
        img = QtGui.QImage(out.data, w, h, w * 4, QtGui.QImage.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(img)
        _lru_put_budget(self.sway_cache, key, pm, 2 * Sprites.SWAY_STEPS, _SWAY_BUDGET)
        return pm

    def scaled(self, name, height, step=None):
        if self.q_mode:
            self._ensure_eye_variant(name)
        frames = self._frame_set()
        name = name if name in frames else "idle"
        if step is None:
            key = (name, int(round(height)), self.q_mode)
        else:
            key = (name, int(round(height)), int(step), self.q_mode)
        pm = _lru_get(self.cache, key)
        if pm is None:
            k = float(height) / self.char_h
            w = max(1, int(round(self.canvas_w * k)))
            h = max(1, int(round(self.canvas_h * k)))
            ready_before = _NP is not None
            src = frames[name] if step is None else self.swayed(name, step)
            pm = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            # numpy 还没就绪时 swayed 返回的是未摆动帧；别把这个帧写进按 step 分的缓存。
            if step is None or ready_before:
                _lru_put_budget(self.cache, key, pm, 48, _PIXMAP_BUDGET)
        return pm

    def window_size(self, height):
        k = float(height) / self.char_h
        return (max(1, int(round(self.canvas_w * k))), max(1, int(round(self.canvas_h * k))))
