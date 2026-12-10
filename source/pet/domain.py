# -*- coding: utf-8 -*-
"""小羽 · 领域展开（Domain Expansion）

聊天框输入「领域展开」：全屏播放一段 3D 展开动画（蓄力光环 → 透视隧道 → 扫描亮线
→ 4K 巨像淡入 → 光带 → 标题），之后桌面变成领域界面，桌宠隐藏，左侧浮出领域 HUD。

三种领域皮肤：星海之间 / 雨夜领域 / 极光领域。
不依赖 OpenGL，全部用 QPainter 以透视、粒子、扫描线模拟 3D 纵深，任何机器都能跑。
"""
import ctypes
import math
import os
import random
import softlog
import sys
import time

from PyQt5 import QtCore, QtGui
from PyQt5.QtCore import (QEasingCurve, QPropertyAnimation, Qt,
                          QTimer)
from PyQt5.QtGui import (QColor, QFont, QLinearGradient,
                         QPainter, QPainterPath, QPen, QPixmap,
                         QRadialGradient)
from PyQt5.QtWidgets import (QApplication, QLabel,
                             QPushButton, QVBoxLayout, QWidget)

# 领域皮肤：背景三段渐变 / 两种强调色 / 显示名
SKINS = {
    "star": {
        "name": "星海之间",
        "desc": "星尘与引力线织成的深空",
        "bg": [(5, 10, 28), (10, 26, 56), (3, 6, 18)],
        "a1": (90, 220, 255),
        "a2": (150, 120, 255),
        "eye": 0.55,
        "rain": 0.28,
        "code": 0.35,
    },
    "rain": {
        "name": "雨夜领域",
        "desc": "永不停歇的雨与代码之海",
        "bg": [(2, 7, 16), (6, 20, 34), (1, 4, 10)],
        "a1": (80, 255, 190),
        "a2": (60, 150, 235),
        "eye": 1.0,
        "rain": 1.0,
        "code": 1.0,
    },
    "aurora": {
        "name": "极光领域",
        "desc": "极夜之上流动的绿色与紫色光幕",
        "bg": [(7, 6, 24), (24, 12, 42), (3, 4, 14)],
        "a1": (120, 255, 210),
        "a2": (190, 120, 255),
        "eye": 0.35,
        "rain": 0.12,
        "code": 0.2,
    },
}
SKIN_ORDER = ["star", "rain", "aurora"]

# 三套「4K 电影级巨像」背景：放在 pet\assets\domain 下，缺图时自动回退到纯自绘
ART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "domain")
ART_FILES = {
    "star": "star.jpg",
    "rain": "rain.jpg",
    "aurora": "aurora.jpg",
}
# 每种领域对应的桌宠衣服色（只染布料，不碰头发与皮肤）
DOMAIN_CLOTH = {
    "star": (200, 224, 255, 255),
    "rain": (52, 132, 124, 255),
    "aurora": (160, 236, 208, 255),
}

DOMAIN_MENU_QSS = (
    "QMenu{background:#07131f;border:1px solid #2b6f83;border-radius:10px;padding:6px;}"
    "QMenu::item{padding:7px 22px;border-radius:6px;color:#bfe9ff;}"
    "QMenu::item:selected{background:#123a4d;color:#e8fbff;}"
    "QMenu::separator{height:1px;background:#1d4a5a;margin:4px 8px;}"
)

CODE_CHARS = ("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
              "言灵领域星海雨夜极光天地玄黄宇宙洪荒"
              "日月盈昃辰宿列張寒來暑往秋收冬藏")

# 聊天口令表：全部走精确匹配（normalize 后），避免把正常聊天里的单个字误判成命令。
OPEN_WORDS = {
    "领域展开", "展开领域", "进入领域", "开启领域", "打开领域", "领域开启",
    "领域模式", "展开结界", "开领域", "开结界", "启动领域", "释放领域",
    "领域释放", "领域展开启动", "领域展开模式", "展开领域模式",
    "domain", "domainexpansion", "opendomain", "enterdomain", "startdomain",
}
CLOSE_WORDS = {
    "领域收起", "收起领域", "关闭领域", "退出领域", "结束领域", "离开领域",
    "领域关闭", "领域收起模式", "收领域", "关领域", "收起结界", "关闭结界",
    "退出结界", "关闭领域模式", "回到正常桌面", "领域退场",
    "closedomain", "exitdomain", "enddomain", "leavedomain", "domainoff",
}
STATUS_WORDS = {
    "领域", "领域状态", "领域信息", "领域情况", "当前领域", "查看领域",
    "领域面板", "领域模式状态", "domainstatus", "domaininfo",
}
SKIN_WORDS = {
    "star": {
        "星海", "星海之间", "星海领域", "星空", "星空领域", "星辰", "星辰领域",
        "星河", "星河领域", "星海模式", "换星海", "切星海",
    },
    "rain": {
        "雨夜", "雨夜之间", "雨夜领域", "下雨", "下雨吧", "下雨了", "雨天",
        "雨天领域", "雨夜模式", "换雨夜", "切雨夜",
    },
    "aurora": {
        "极光", "极光之间", "极光领域", "极光之境", "北极光", "北极光领域",
        "极光之夜", "极光模式", "换极光", "切极光",
    },
}
_POLITE_HEAD = ("请帮我", "帮我", "我想看", "想看", "我想", "我要", "请", "麻烦",
                "小羽", "想", "可以", "能不能", "现在", "立刻", "马上", "给我")
_POLITE_TAIL = "吧呀啊哦啦嘛呢了"

# 领域时钟每帧都会画，但时间字符串一秒才变一次；缓存到秒，避免 30fps 反复
# 做 localtime/strftime（Windows 上这几个调用比想象中贵）。
_CLOCK_CACHE = {"sec": None, "parts": None}


def _clock_parts(now=None):
    sec = int(time.time() if now is None else now)
    if _CLOCK_CACHE["sec"] == sec:
        return _CLOCK_CACHE["parts"]
    lt = time.localtime(sec)
    parts = (time.strftime("%H:%M", lt), time.strftime("%S", lt),
             time.strftime("%Y.%m.%d", lt),
             ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")[lt.tm_wday])
    _CLOCK_CACHE["sec"] = sec
    _CLOCK_CACHE["parts"] = parts
    return parts

# 领域里字体和文本宽度都按秒级变化，没必要 22fps 反复构造 QFont / QFontMetrics。
_FONT_CACHE = {}
_TEXT_WIDTH_CACHE = {}

def _font(family, size, bold=False, spacing=None):
    key = (family, int(size), bool(bold), spacing)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = QFont(family, int(size), QFont.Bold if bold else QFont.Normal)
        if spacing:
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        _FONT_CACHE[key] = f
    return f

def _text_width(font, text):
    # 宽度依赖 Qt 当前屏幕的 DPI/缩放，换屏或改缩放后旧缓存会量出错误尺寸。
    app = QApplication.instance()
    scr = app.primaryScreen() if app is not None else None
    try:
        dpi = (round(scr.logicalDotsPerInchX(), 1),
               round(scr.logicalDotsPerInchY(), 1)) if scr is not None else None
    except Exception:
        dpi = None
    key = (id(font), text, dpi)
    w = _TEXT_WIDTH_CACHE.get(key)
    if w is None:
        w = QtGui.QFontMetrics(font).width(text)
        if len(_TEXT_WIDTH_CACHE) > 64:
            _TEXT_WIDTH_CACHE.clear()
        _TEXT_WIDTH_CACHE[key] = w
    return w

class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

def idle_seconds():
    """Windows 距离最后一次键鼠输入的秒数；取不到就返回 0（不会误触发展开）。"""
    if os.name != "nt":
        return 0.0
    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        tick_fn = ctypes.windll.kernel32.GetTickCount64
        tick_fn.restype = ctypes.c_ulonglong
        tick = tick_fn()
        return max(0.0, (int(tick) - int(info.dwTime)) / 1000.0)
    except Exception:
        return 0.0

def normalize(text):
    """命令归一化：去掉空白和常见标点，英文转小写。"""
    bad = " \t\r\n，。！？、,.!?~～…：:；;\"'“”‘’"
    out = "".join(ch for ch in (text or "") if ch not in bad)
    return out.lower()

def parse_command(text):
    """把一句聊天解析成领域动作；返回 (action, skin, cmd) 或 None。"""
    cmd = normalize(text)
    if not cmd:
        return None
    # 允许「请帮我展开领域」「小羽，进入领域吧」这类自然说法
    for _ in range(2):
        for head in _POLITE_HEAD:
            if cmd.startswith(head):
                cmd = cmd[len(head):]
                break
        else:
            break
    while cmd and cmd[-1] in _POLITE_TAIL:
        cmd = cmd[:-1]
    if not cmd:
        return None
    if cmd in OPEN_WORDS:
        return ("open", None, cmd)
    if cmd in CLOSE_WORDS:
        return ("close", None, cmd)
    if cmd in STATUS_WORDS:
        return ("status", None, cmd)
    # 「星海领域展开」「展开雨夜」「进入极光领域」这种一句话连皮肤一起说的
    for key, words in SKIN_WORDS.items():
        for w in words:
            if cmd in (w + "领域展开", w + "展开", "展开" + w,
                       "展开" + w + "领域", "进入" + w + "领域",
                       "打开" + w + "领域", "开启" + w + "领域"):
                return ("open", key, cmd)
    for key, words in SKIN_WORDS.items():
        if cmd in words:
            return ("skin", key, cmd)
    return None

class DomainBackdrop(QWidget):
    """铺满整块屏幕、点击穿透的领域背景。所有效果都是自绘。"""

    INTRO_DUR = 4.6
    OUTRO_DUR = 1.5
    # 开场动画编号：每次展开随机选一种；可在 config.json 用 "O1"…"O4" 固定
    OPEN_ANIMS = {
        "O1": "裂隙拉开",
        "O2": "虹膜光圈",
        "O3": "扫描显影",
        "O4": "星屑聚合",
    }

    def __init__(self, pet, skin="star"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool |
                         Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.pet = pet
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        scr = (QApplication.screenAt(pet.frameGeometry().center())
               or QApplication.primaryScreen())
        self.setGeometry(scr.geometry())
        self.W, self.H = self.width(), self.height()
        self.skin = skin if skin in SKINS else "star"
        self.t = 0.0
        self.intro = True
        self.phase = "intro"          # intro / live / outro
        self.open_variant = "O1"
        self._outro_t = 0.0
        self._last_tick = None
        self._close_cb = None
        self.focus = False
        self.gaze_until = 0.0
        self._intro_done = False
        self._bg = None
        self._bg_key = None
        self._art = None
        self._art_skin = None
        self._base = None
        self._base_key = None
        self._dyn = None
        self._dyn_key = None
        self._panel = None
        self._panel_key = None
        self._ghost_eye = 0.0
        self._burst_t = -99.0
        self._opacity_last = -1.0
        self._opacity_ts = 0.0
        self._stats = None
        self._stats_ts = 0.0
        self._net_last = None
        self._net_ts = 0.0
        self._disk_last = None
        self._disk_ts = 0.0
        self._net_ts = 0.0
        self._seed = 20261110
        self._build_particles()
        self._build_drops()
        self._build_code()
        self.timer = QTimer(self)
        # 30/22fps 的装饰动画不需要毫秒级唤醒；粗定时器能让 Windows 合并唤醒、少抬计时器精度。
        self.timer.setTimerType(Qt.CoarseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    # ---------------------------------------------------------------- 数据
    def _build_particles(self):
        rnd = random.Random(7)
        self.stars = [(rnd.random(), rnd.random(), rnd.random() * 6.28,
                       rnd.choice([0.6, 0.9, 1.3])) for _ in range(96)]
        self.converge = []
        for i in range(130):
            ang = rnd.random() * math.pi * 2
            rad = 180 + rnd.random() * 760
            self.converge.append((ang, rad, rnd.random()))

    def _build_drops(self):
        rnd = random.Random(11)
        self.drops = []
        n = 150
        for _ in range(n):
            self.drops.append((rnd.random(), rnd.random(), 90 + rnd.random() * 220,
                               10 + rnd.random() * 26, 0.25 + rnd.random() * 0.6,
                               0.6 + rnd.random() * 1.2))

    def _build_code(self):
        rnd = random.Random(23)
        self.code_cols = []
        for i in range(46):
            x = i * 42 + 12
            chars = "".join(rnd.choice(CODE_CHARS) for _ in range(9))
            self.code_cols.append((x, rnd.random() * 1600, 26 + rnd.random() * 70,
                                   chars, 0.25 + rnd.random() * 0.5))

    def accent(self, second=False):
        c = SKINS[self.skin]["a2" if second else "a1"]
        return QColor(c[0], c[1], c[2])

    # ---------------------------------------------------------------- 控制
    def set_skin(self, skin):
        if skin not in SKINS:
            return
        self.skin = skin
        self._bg = None
        self._art = None
        self._art_skin = None
        self._base = None
        self._base_key = None
        self._dyn = None
        self._dyn_key = None
        self._panel = None
        self._panel_key = None
        self._build_code()
        self.update()

    def set_focus(self, on):
        self.focus = bool(on)
        self.update()

    def prepare(self):
        """窗口 show 之前把最重的底图和动态层先画好，避免第一帧在屏幕上卡住。"""
        self._bg_pixmap()
        self._art_pixmap()
        self._base_pixmap()
        self._dyn_pixmap()

    def seek(self, t):
        """探针/截图用：直接把动画拨到某个时刻。"""
        if self.phase == "outro":
            return
        self.t = float(t)
        if self.t >= self.INTRO_DUR:
            self.phase = "live"
            self.intro = False
            if not self._intro_done:
                self._finish_intro()
        else:
            self.phase = "intro"
            self.intro = True
        self._sync_window_opacity()
        self.update()

    def start_outro(self, cb=None):
        """收场＝把本次开场倒放并加速；播完调用 cb，由控制器真正关窗。"""
        if self.phase == "outro":
            return
        self.phase = "outro"
        self.intro = False
        self._outro_t = 0.0
        self._last_tick = None
        self._close_cb = cb
        # 稳定态是 45ms 一帧，收场如果等第一次 tick 再切回高帧率，起手会先停半拍。
        self.timer.setInterval(16)
        self.timer.start()
        self._sync_window_opacity()
        self.update()

    def gaze(self):
        self.gaze_until = self.t + 3.2
        self.update()

    def burst(self):
        self._burst_t = self.t

    def _paint_burst(self, p, prog):
        cx, cy = self.W * 0.5, self.H * 0.44
        a1, a2 = self.accent(), self.accent(True)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        p.setBrush(Qt.NoBrush)
        for i in range(160):
            ang = i * 0.618 * math.pi * 2
            r0 = 40 + (i % 17) * 18
            r = r0 + prog * (700 + (i % 11) * 55)
            x = cx + math.cos(ang) * r * 1.6
            y = cy + math.sin(ang) * r
            al = int(max(0, 220 * (1.0 - prog) * (0.4 + (i % 5) * 0.12)))
            c = QColor(a1 if i % 2 else a2)
            c.setAlpha(al)
            p.setPen(QPen(c, 2))
            ln = 10 + prog * 26
            p.drawLine(QtCore.QPointF(x, y),
                       QtCore.QPointF(x + math.cos(ang) * ln, y + math.sin(ang) * ln))
        flash = max(0.0, 1.0 - prog * 2.4)
        p.fillRect(0, 0, self.W, self.H, QColor(210, 250, 255, int(60 * flash)))
        # 中心核 + 冲击环
        fade = max(0.0, 1.0 - prog)
        rr = 70 + prog * 620
        c = QColor(a1)
        c.setAlpha(int(170 * fade))
        p.setPen(QPen(c, 3))
        p.drawEllipse(QtCore.QRectF(cx - rr, cy - rr * 0.62, rr * 2, rr * 1.24))
        p.setPen(QPen(QColor(a2.red(), a2.green(), a2.blue(), int(110 * fade)), 6))
        p.drawEllipse(QtCore.QRectF(cx - rr * 0.7, cy - rr * 0.44, rr * 1.4, rr * 0.88))
        gr = QRadialGradient(cx, cy, 190)
        gr.setColorAt(0.0, QColor(235, 255, 255, int(170 * fade)))
        gr.setColorAt(0.45, QColor(a1.red(), a1.green(), a1.blue(), int(90 * fade)))
        gr.setColorAt(1.0, QColor(a2.red(), a2.green(), a2.blue(), 0))
        p.setBrush(gr)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QtCore.QRectF(cx - 190, cy - 130, 380, 260))
        p.restore()

    def _tick(self):
        # 开场/收场和爆发瞬间保持高帧率；进入常态后降到约 22fps，粒子仍顺滑但省一半重绘。
        live = (self.phase == "live" and self.gaze_until <= self.t
                and not (0 <= self.t - self._burst_t < 1.5))
        want = 45 if live else 16
        # 用户切去别的程序时，领域只当背景装饰：live 状态降到约 5fps。
        # 但领域窗口本身从不抢焦点，applicationState 几乎永远是 Inactive；
        # 开场/收场如果也按这个降频，4.6 秒演出会被拖成 9 秒，看起来就是卡。
        if self.phase not in ("intro", "outro"):
            try:
                app = QApplication.instance()
                if app is not None and app.applicationState() != Qt.ApplicationActive:
                    want = 200
            except Exception:
                softlog.log_exception('domain.DomainBackdrop._tick@391', gap=60)
                pass
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        now = time.monotonic()
        if self._last_tick is None:
            dt = 0.033
        else:
            dt = min(0.10, max(0.0, now - self._last_tick))
        self._last_tick = now
        if self.phase == "outro":
            self._outro_t = min(self.OUTRO_DUR, self._outro_t + dt)
            if self._outro_t >= self.OUTRO_DUR:
                self._finish_outro()
                return
        else:
            self.t += dt
            if self.intro and self.t >= self.INTRO_DUR:
                self.t = self.INTRO_DUR
                self._finish_intro()
        self._sync_window_opacity()
        self.update()

    def _finish_intro(self):
        self.intro = False
        self.phase = "live"
        self._intro_done = True
        self.setWindowOpacity(1.0)
        cb = getattr(self, "on_intro_done", None)
        if cb:
            cb()

    def _finish_outro(self):
        if self.phase != "outro":
            return
        self.phase = "closed"
        self.timer.stop()
        self.setWindowOpacity(0.10)
        cb = self._close_cb
        self._close_cb = None
        if cb:
            cb()

    def strike(self):
        """开场那一下闪光/震动，探针和实际都用它标记爆发时刻。"""
        self._ghost_eye = 1.0

    # ---------------------------------------------------------------- 绘制
    def _bg_pixmap(self):
        key = (self.W, self.H, self.skin)
        if self._bg is not None and self._bg_key == key:
            return self._bg
        pm = QPixmap(self.W, self.H)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        c = SKINS[self.skin]["bg"]
        g = QLinearGradient(0, 0, 0, self.H)
        g.setColorAt(0.0, QColor(c[0][0], c[0][1], c[0][2], 250))
        g.setColorAt(0.55, QColor(c[1][0], c[1][1], c[1][2], 252))
        g.setColorAt(1.0, QColor(c[2][0], c[2][1], c[2][2], 255))
        p.fillRect(0, 0, self.W, self.H, g)
        # 顶部/底部压暗 + 四周暗角
        vg = QRadialGradient(self.W * 0.5, self.H * 0.46, max(self.W, self.H) * 0.72)
        vg.setColorAt(0.0, QColor(0, 0, 0, 0))
        vg.setColorAt(0.62, QColor(0, 0, 8, 48))
        vg.setColorAt(1.0, QColor(0, 0, 6, 215))
        p.fillRect(0, 0, self.W, self.H, vg)
        # 极细的网格，撑出"结界"的纵深
        p.setPen(QPen(QColor(120, 200, 255, 14), 1))
        for x in range(0, self.W, 64):
            p.drawLine(x, 0, x, self.H)
        for y in range(0, self.H, 64):
            p.drawLine(0, y, self.W, y)
        p.end()
        self._bg = pm
        self._bg_key = key
        return pm

    def _art_pixmap(self):
        """按屏幕尺寸铺满的三套 4K 巨像；找不到图就返回 None，继续用自绘背景。"""
        if self._art is not None and self._art_skin == self.skin:
            return self._art
        path = os.path.join(ART_DIR, ART_FILES.get(self.skin, ""))
        pm = QPixmap(path) if os.path.exists(path) else QPixmap()
        if pm.isNull():
            self._art = None
            self._art_skin = self.skin
            return None
        pm = pm.scaled(self.W, self.H, Qt.KeepAspectRatioByExpanding,
                       Qt.SmoothTransformation)
        x = max(0, (pm.width() - self.W) // 2)
        y = max(0, (pm.height() - self.H) // 2)
        if pm.width() > self.W or pm.height() > self.H:
            pm = pm.copy(x, y, self.W, self.H)
        self._art = pm
        self._art_skin = self.skin
        return pm

    def _paint_art(self, p, alpha=1.0):
        """巨像背景 + 左侧可读性压暗；巨眼已由这张立绘取代。"""
        pm = self._art_pixmap()
        if pm is None:
            return
        p.save()
        p.setOpacity(max(0.0, min(1.0, alpha)))
        p.drawPixmap(0, 0, pm)
        # 凝视：在巨像眼部叠一层随呼吸的柔光，替代旧巨眼的"看向你"
        if self.gaze_until > self.t:
            a1 = self.accent()
            k = min(1.0, (self.gaze_until - self.t) / 1.2)
            gr = QRadialGradient(self.W * 0.72, self.H * 0.34, 300)
            gr.setColorAt(0.0, QColor(a1.red(), a1.green(), a1.blue(), int(70 * k)))
            gr.setColorAt(0.55, QColor(a1.red(), a1.green(), a1.blue(), int(28 * k)))
            gr.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(QtCore.QRectF(0, 0, self.W, self.H), gr)
        # 左侧给 HUD / 时钟留出干净的深色区，右侧人物保持亮部
        g = QLinearGradient(0, 0, self.W * 0.58, 0)
        g.setColorAt(0.0, QColor(1, 4, 10, 132))
        g.setColorAt(0.55, QColor(2, 8, 16, 66))
        g.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(QtCore.QRectF(0, 0, self.W * 0.58, self.H), g)
        p.restore()

    def _base_pixmap(self):
        """把背景渐变＋4K 立绘＋左侧压暗合成一张静态底图，直播阶段每帧只贴一次。"""
        key = (self.W, self.H, self.skin)
        if self._base is not None and self._base_key == key:
            return self._base
        pm = QPixmap(self.W, self.H)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.drawPixmap(0, 0, self._bg_pixmap())
        self._paint_art(q, 1.0)
        q.end()
        self._base = pm
        self._base_key = key
        return pm

    def _dyn_pixmap(self):
        """极光/星星/雨/代码合成到 0.7 倍半透明层，放大后叠到底图上。

        缓存必须带上时间片：这一层全是流动粒子，只按尺寸/皮肤缓存会把整个
        领域画面冻成一张静态图。开场/收场按 60fps 切片，避免缓存步长比定时器
        还大，导致粒子每两帧才动一次、看起来一顿一顿。
        """
        step = 0.016 if self.phase in ("intro", "outro") else 0.045
        key = (self.W, self.H, self.skin, int(self.t / step))
        if self._dyn is not None and self._dyn_key == key:
            return self._dyn
        # 极光用 Plus 混合画很宽的渐变带，是全套皮肤里最重的一层；
        # 极光是模糊柔光，降低到 0.45 倍再放大几乎看不出差别，但单帧能省几毫秒。
        k = 0.45 if self.skin == "aurora" else 0.55
        w = max(1, int(self.W * k))
        h = max(1, int(self.H * k))
        # 复用同一块画布：每 45ms 新建一张全屏 QPixmap 会持续制造十几 MB 的分配/释放，
        # 尺寸不变时只清空重画，显存和 GC 压力都小一截。
        pm = self._dyn
        if pm is None or pm.width() != w or pm.height() != h:
            pm = QPixmap(w, h)
            self._dyn = pm
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing, True)
        q.scale(w / float(self.W), h / float(self.H))
        skin = SKINS[self.skin]
        if self.skin == "aurora" or skin["rain"] > 0.5:
            self._paint_aurora(q, 0.30 if self.skin == "aurora" else 0.18)
        self._paint_stars(q)
        if skin["rain"] > 0.05:
            self._paint_rain(q, skin["rain"])
        if skin["code"] > 0.05:
            self._paint_code(q, skin["code"])
        q.end()
        self._dyn = pm
        self._dyn_key = key
        return pm

    def _panel_pixmap(self):
        """左上系统面板每秒最多重画一次，其余帧直接贴缓存。"""
        try:
            aff = int(getattr(self.pet, "affinity", 0))
        except Exception:
            aff = 0
        st = self._sys_stats()
        key = (self.skin, aff, int(self.t), tuple(sorted(st.items())))
        if self._panel is not None and self._panel_key == key:
            return self._panel
        pm = QPixmap(340, 182)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing, True)
        q.translate(-300, -46)
        self._paint_panels(q)
        q.end()
        self._panel = pm
        self._panel_key = key
        return pm

    def release(self):
        """收起领域时把几张大底图立刻放掉，不等 GC 慢慢收。"""
        self._bg = None
        self._bg_key = None
        self._art = None
        self._art_skin = None
        self._base = None
        self._base_key = None
        self._dyn = None
        self._dyn_key = None
        self._panel = None
        self._panel_key = None

    def closeEvent(self, ev):
        try:
            self.timer.stop()
        except Exception:
            softlog.log_exception('domain.DomainBackdrop.closeEvent@602', gap=60)
            pass
        self.release()
        try:
            super().closeEvent(ev)
        except Exception:
            softlog.log_exception('domain.DomainBackdrop.closeEvent@607', gap=60)
            pass

    def paintEvent(self, ev):
        p = QPainter(self)
        if self.phase == "outro":
            self.t = max(0.0, self.INTRO_DUR * (1.0 - self._outro_t / float(self.OUTRO_DUR)))
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        if self.phase == "live" and self.gaze_until <= self.t:
            p.drawPixmap(0, 0, self._base_pixmap())
        elif self.phase in ("intro", "outro") and self._intro_art_alpha() >= 0.999:
            # 除 O4 的立绘淡入外，开场/收场立绘本来就是全不透明；直接贴已经合成好的
            # 底图，少一次全屏 drawPixmap，展开那几秒能省下约 1/4 的绘制时间。
            p.drawPixmap(0, 0, self._base_pixmap())
        else:
            p.drawPixmap(0, 0, self._bg_pixmap())
            if self.phase in ("intro", "outro"):
                self._paint_art(p, self._intro_art_alpha())
            else:
                self._paint_art(p, 1.0)
        # 动态层统一走 0.7 倍缓冲：开场/收场也不再全分辨率重画极光、雨和代码雨，
        # 否则 30fps 的 4.6 秒演出会比稳定态重一倍，正好卡在最显眼的展开/收起阶段。
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(0, 0, self.W, self.H, self._dyn_pixmap())
        if self.phase == "intro":
            self._paint_intro(p)
        elif self.phase == "outro":
            self._paint_intro(p, draw_title=False)
        else:
            if 0 <= self.t - self._burst_t < 1.5:
                self._paint_burst(p, (self.t - self._burst_t) / 1.5)
            p.drawPixmap(300, 46, self._panel_pixmap())
            self._paint_clock(p)
            self._paint_frame_marks(p)
        if self.focus:
            p.fillRect(0, 0, self.W, self.H, QColor(1, 10, 18, 46))
        p.restore()

    # ---- 常用层
    def _paint_stars(self, p):
        a = self.accent()
        for fx, fy, ph, sp in self.stars:
            x = fx * self.W
            y = fy * self.H
            tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(self.t * sp + ph))
            r = 0.8 + (sp - 0.6) * 1.3
            col = QColor(a)
            col.setAlpha(int(150 * tw))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QtCore.QPointF(x, y), r, r)
            if tw > 0.92:
                p.setPen(QPen(QColor(a.red(), a.green(), a.blue(), 40), 1))
                p.drawLine(QtCore.QPointF(x - 6, y), QtCore.QPointF(x + 6, y))
                p.drawLine(QtCore.QPointF(x, y - 6), QtCore.QPointF(x, y + 6))
        p.setBrush(Qt.NoBrush)

    def _paint_aurora(self, p, strength):
        a1, a2 = self.accent(), self.accent(True)
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        for band in range(4):
            path = QPainterPath()
            y0 = self.H * (0.16 + band * 0.06)
            first = True
            for x in range(-40, self.W + 40, 18):
                y = (y0 + math.sin(x * 0.0045 + self.t * 0.6 + band * 1.7) * 55
                     + math.sin(x * 0.0016 - self.t * 0.35 + band) * 120)
                if first:
                    path.moveTo(x, y)
                    first = False
                else:
                    path.lineTo(x, y)
            g = QLinearGradient(0, 0, self.W, 0)
            c1 = QColor(a1)
            c1.setAlpha(int(30 * strength))
            c2 = QColor(a2)
            c2.setAlpha(int(22 * strength))
            g.setColorAt(0.0, QColor(0, 0, 0, 0))
            g.setColorAt(0.3, c1)
            g.setColorAt(0.65, c2)
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(QPen(g, 20 + band * 5))
            p.drawPath(path)
            p.setPen(QPen(g, 2))
            p.drawPath(path)
        p.restore()

    def _paint_rain(self, p, strength):
        a1 = self.accent()
        for fx, fy, spd, ln, alpha, wd in self.drops:
            x = fx * self.W
            y = (fy * self.H + spd * self.t) % (self.H + 80) - 60
            slant = ln * 0.26
            col = QColor(a1)
            col.setAlpha(int(210 * alpha * strength))
            p.setPen(QPen(col, wd))
            p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + slant, y + ln))

    def _paint_code(self, p, strength):
        a1 = self.accent()
        font = _font("Consolas", 13)
        p.setFont(font)
        for x, phase, spd, chars, alpha in self.code_cols:
            head = (phase + spd * self.t) % (self.H + 260) - 130
            for i, ch in enumerate(chars):
                y = head - i * 17
                if y < -20 or y > self.H + 20:
                    continue
                fade = max(0.0, 1.0 - i / len(chars))
                if i == 0:
                    p.setPen(QColor(225, 255, 255, int(220 * alpha * strength)))
                else:
                    c = QColor(a1)
                    c.setAlpha(int(150 * alpha * strength * fade))
                    p.setPen(c)
                p.drawText(QtCore.QPointF(x, y), ch)

    def _paint_frame_marks(self, p):
        a1 = self.accent()
        # 四角括线已按需求删除，只保留右侧刻度。
        p.setPen(QPen(QColor(a1.red(), a1.green(), a1.blue(), 45), 1))
        for y in range(int(self.H * 0.2), int(self.H * 0.8), 24):
            p.drawLine(self.W - 14, y, self.W - 14 - (10 if y % 48 else 18), y)

    @staticmethod
    def _rate(n):
        n = max(0.0, float(n))
        for unit in ("B/s", "KB/s", "MB/s"):
            if n < 1024 or unit == "MB/s":
                return ("%.0f %s" % (n, unit)) if unit == "B/s" else ("%.1f %s" % (n, unit))
            n /= 1024.0
        return "%.1f MB/s" % n

    def _sys_stats(self):
        """真实系统指标：CPU / 内存 / 网络 / 磁盘读写。psutil 不可用时退回占位。"""
        now = time.time()
        if self._stats is not None and now - self._stats_ts < 1.0:
            return self._stats
        cpu, mem, net, disk = 0, "—", "—", "—"
        net_down = net_up = "0.0 KB/s"
        disk_read = disk_write = "0.0 KB/s"
        try:
            import psutil
            cpu = int(round(psutil.cpu_percent(interval=None)))
            vm = psutil.virtual_memory()
            used = (vm.total - vm.available) / float(1024 ** 3)
            total = vm.total / float(1024 ** 3)
            mem = "%d%% · %.1f/%.1f GB" % (int(vm.percent), used, total)
            io = psutil.net_io_counters()
            if self._net_last is not None:
                dt = max(0.2, now - self._net_ts)
                down = (io.bytes_recv - self._net_last[0]) / dt
                up = (io.bytes_sent - self._net_last[1]) / dt
                net_down, net_up = self._rate(down), self._rate(up)
                net = "↓ %s  ↑ %s" % (net_down, net_up)
            else:
                net = "↓ 0.0 KB/s  ↑ 0.0 KB/s"
            self._net_last = (io.bytes_recv, io.bytes_sent)
            self._net_ts = now
            dio = psutil.disk_io_counters()
            if dio is not None:
                if self._disk_last is not None:
                    ddt = max(0.2, now - self._disk_ts)
                    rd = (dio.read_bytes - self._disk_last[0]) / ddt
                    wr = (dio.write_bytes - self._disk_last[1]) / ddt
                    disk_read, disk_write = self._rate(rd), self._rate(wr)
                    disk = "读 %s  写 %s" % (disk_read, disk_write)
                else:
                    disk = "读 0.0 KB/s  写 0.0 KB/s"
                self._disk_last = (dio.read_bytes, dio.write_bytes)
                self._disk_ts = now
            else:
                disk = "不可用"
        except Exception:
            mem = "不可用"
            net = "不可用"
            disk = "不可用"
        state = "运行正常" if cpu < 80 else "高负载"
        self._stats = {"cpu": "%d%%" % cpu, "mem": mem, "net": net,
                       "disk": disk, "state": state,
                       "net_down": net_down, "net_up": net_up,
                       "disk_read": disk_read, "disk_write": disk_write}
        self._stats_ts = now
        return self._stats

    def _paint_panels(self, p):
        """悬浮的全息信息板：左上系统状态；右下只保留网址，不再画元数据画面板。"""
        a1 = self.accent()
        pet = self.pet
        try:
            aff = int(getattr(pet, "affinity", 0))
        except Exception:
            aff = 0
        held = "%02d:%02d" % (int(self.t // 60), int(self.t % 60))
        st = self._sys_stats()
        panels = [
            (300, 46, 340, 182, "SYSTEM / 领域状态",
             [("域  名", SKINS[self.skin]["name"], ""),
              ("亲密度", "%d" % aff, ""),
              ("已展开", held, ""),
              ("C P U", st["cpu"], ""),
              ("内  存", st["mem"], ""),
              ("网  络", "↓ " + st.get("net_down", "—"), "↑ " + st.get("net_up", "—")),
              ("磁  盘", "读 " + st.get("disk_read", "—"), "写 " + st.get("disk_write", "—"))]),
        ]
        f_title = _font("Consolas", 10, spacing=2)
        
        f_body = _font("Consolas", 10)
        for x, y, w, h, title, lines in panels:
            path = QPainterPath()
            path.addRoundedRect(x, y, w, h, 6, 6)
            g = QLinearGradient(x, y, x, y + h)
            g.setColorAt(0.0, QColor(8, 24, 40, 205))
            g.setColorAt(1.0, QColor(4, 12, 24, 220))
            p.fillPath(path, g)
            p.setPen(QPen(QColor(a1.red(), a1.green(), a1.blue(), 105), 1))
            p.drawPath(path)
            p.setPen(QPen(QColor(a1.red(), a1.green(), a1.blue(), 160), 1))
            p.drawLine(x + 1, y + 1, x + w - 1, y + 1)
            p.setFont(f_title)
            p.setPen(QColor(a1.red(), a1.green(), a1.blue(), 225))
            p.drawText(QtCore.QPointF(x + 12, y + 21), title)
            p.setPen(QPen(QColor(a1.red(), a1.green(), a1.blue(), 60), 1))
            p.drawLine(x + 12, y + 28, x + w - 12, y + 28)
            p.setFont(f_body)
            for i, (label, value, extra) in enumerate(lines):
                c = QColor(160, 205, 225)
                c.setAlpha(222)
                p.setPen(c)
                y0 = y + 46 + i * 18
                p.drawText(QtCore.QPointF(x + 12, y0), label)
                p.drawText(QtCore.QPointF(x + 72, y0), value)
                if extra:
                    p.drawText(QtCore.QPointF(x + 190, y0), extra)

    def _paint_clock(self, p):
        """左侧粒子时钟：大号时间 + 环绕粒子 + 上升星尘。"""
        a1, a2 = self.accent(), self.accent(True)
        hhmm, ss, date, week = _clock_parts()
        x, y = 292.0, float(self.H - 232)
        cx, cy = x + 146, y - 48

        # 环绕粒子：两圈反向旋转，亮度随正弦脉动
        for i in range(56):
            ang = i * math.pi * 2 / 56 + self.t * (0.22 if i % 2 else -0.16)
            rx = 148 + math.sin(self.t * 0.9 + i) * 13
            ry = 47 + math.cos(self.t * 0.7 + i * 1.3) * 8
            px = cx + math.cos(ang) * rx
            py = cy + math.sin(ang) * ry
            al = int(65 + 120 * (0.5 + 0.5 * math.sin(self.t * 1.7 + i * 0.9)))
            c = QColor(a1 if i % 3 else a2)
            c.setAlpha(al)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QtCore.QPointF(px, py), 1.2 + (i % 3) * 0.6,
                          1.2 + (i % 3) * 0.6)

        # 上升星尘
        for i in range(22):
            ph = (self.t * (0.10 + (i % 5) * 0.025) + i * 0.137) % 1.0
            px = x + 4 + (i * 19) % 300
            py = y + 76 - ph * 120
            al = int(120 * (1.0 - ph))
            c = QColor(a1 if i % 2 else a2)
            c.setAlpha(max(0, al))
            p.setBrush(c)
            p.drawEllipse(QtCore.QPointF(px, py), 1.0 + (i % 2), 1.0 + (i % 2))

        # 标签
        f_lab = _font("Consolas", 9, spacing=2)
        
        p.setFont(f_lab)
        p.setPen(QColor(a1.red(), a1.green(), a1.blue(), 210))
        p.drawText(QtCore.QPointF(x, y - 96), "LOCAL TIME / 领域时刻")
        p.setPen(QPen(QColor(a1.red(), a1.green(), a1.blue(), 90), 1))
        p.drawLine(QtCore.QPointF(x, y - 88), QtCore.QPointF(x + 258, y - 88))

        # 大号时间：多层辉光 + 主字
        f_time = _font("Consolas", 66, True, spacing=2)
        
        p.setFont(f_time)
        for off, al in ((6, 20), (3, 45), (1, 70)):
            c = QColor(a1)
            c.setAlpha(al)
            p.setPen(c)
            p.drawText(QtCore.QPointF(x + off * 0.3, y + off), hhmm)
        p.setPen(QColor(232, 252, 255, 248))
        p.drawText(QtCore.QPointF(x, y), hhmm)
        tw = _text_width(f_time, hhmm)

        # 秒 + 日期
        f_ss = _font("Consolas", 22, True)
        p.setFont(f_ss)
        p.setPen(QColor(a2.red(), a2.green(), a2.blue(), 235))
        p.drawText(QtCore.QPointF(x + tw + 14, y - 2), ss)
        f_small = _font("Consolas", 10, spacing=1)
        
        p.setFont(f_small)
        p.setPen(QColor(170, 220, 235, 210))
        p.drawText(QtCore.QPointF(x, y + 28), date + "   " + week)
        p.setBrush(Qt.NoBrush)

    # ---- 开场动画
    # ---- 开场：四套编号动画，随机播放
    @staticmethod
    def _clamp01(k):
        return max(0.0, min(1.0, k))

    def _ease(self, k):
        k = self._clamp01(k)
        return 1.0 - (1.0 - k) ** 3

    def _intro_art_alpha(self):
        if self.open_variant == "O4":
            return self._ease((self.t - 1.05) / 1.55)
        return 1.0

    def _intro_fx_alpha(self):
        """开场整层从 90% 透明（约 0.1 不透明）逐渐变实，4.6 秒时完全不透明；倒放反之。"""
        return 0.10 + 0.90 * self._clamp01(self.t / float(self.INTRO_DUR))

    def _sync_window_opacity(self):
        if self.phase in ("intro", "outro"):
            target = self._intro_fx_alpha()
        elif self.phase == "live":
            target = 1.0
        else:
            return
        # setWindowOpacity 每次都会让 Windows 重新合成整块分层窗口；开场每帧
        # 改一点点透明度，等于 30～60 次/秒全屏重合成。量化到 2% 一步、最快
        # 60ms 一步，肉眼几乎看不出，但 DWM 少做一半以上的全屏合成。
        now = time.monotonic()
        if (abs(target - self._opacity_last) > 0.02
                and now - self._opacity_ts >= 0.06):
            self._opacity_last = target
            self._opacity_ts = now
            self.setWindowOpacity(target)

    def _paint_intro(self, p, draw_title=True):
        if self.open_variant == "O2":
            self._intro_iris(p)
        elif self.open_variant == "O3":
            self._intro_scan(p)
        elif self.open_variant == "O4":
            self._intro_bloom(p)
        else:
            self._intro_rift(p)
        # 3.35 起统一压标题，4.6 秒进入稳定态；倒放收场时不再弹标题
        if draw_title and self.t >= 3.35:
            self._paint_title(p, min(1.0, (self.t - 3.35) / 0.85))

    def _intro_rift(self, p):
        """O1 裂隙拉开：中间一道裂缝撕开，两侧仍是黑场。"""
        t = self.t
        k = self._clamp01((t - 0.18) / 3.0) ** 1.8
        gap = 2 + k * self.W * 1.16
        fade = 1.0 - self._clamp01((t - 3.05) / 0.85)
        # 裂缝还没拉开时先盖住中间亮缝，避免收场尾巴上出现一条灰白竖线
        if t < 2.0:
            p.fillRect(0, 0, self.W, self.H,
                       QColor(2, 5, 14,
                              int(255 * (1.0 - self._clamp01((t - 1.0) / 1.0)))))
        if gap < self.W + 24 and fade > 0:
            alpha = int(238 * fade)
            half = gap * 0.5
            for sign in (-1, 1):
                path = QPainterPath()
                edge_x = self.W * 0.5 + sign * half
                path.moveTo(0 if sign < 0 else self.W, 0)
                path.lineTo(edge_x, 0)
                for y in range(20, self.H + 20, 22):
                    wob = math.sin(y * 0.055 + t * 5.2) * 13 * (0.4 + k)
                    path.lineTo(edge_x + sign * wob, y)
                path.lineTo(0 if sign < 0 else self.W, self.H)
                path.closeSubpath()
                p.fillPath(path, QColor(2, 5, 14, alpha))
                # 裂缝边缘的冷光
                edge = QPainterPath()
                edge.moveTo(edge_x, 0)
                for y in range(20, self.H + 20, 22):
                    wob = math.sin(y * 0.055 + t * 5.2) * 13 * (0.4 + k)
                    edge.lineTo(edge_x + sign * wob, y)
                e = QColor(self.accent())
                seam = min(1.0, gap / (self.W * 0.30))
                e.setAlpha(int(150 * fade * (0.5 + 0.5 * k) * seam))
                p.setPen(QPen(e, 2))
                p.drawPath(edge)
        # 飞出来的碎石星屑
        if k > 0.15:
            for ang, rad, sp in self.converge[:80]:
                rr = rad * (0.3 + k * 0.9) * (0.6 + sp * 0.6)
                x = self.W * 0.5 + math.cos(ang) * rr * 1.5
                y = self.H * 0.46 + math.sin(ang) * rr
                a = QColor(self.accent() if sp < 0.6 else self.accent(True))
                a.setAlpha(int(120 * k * (1.0 - 0.45 * k)))
                p.setPen(QPen(a, 2))
                p.drawLine(QtCore.QPointF(x, y),
                           QtCore.QPointF(x - math.cos(ang) * 18, y - math.sin(ang) * 12))

    def _intro_iris(self, p):
        """O2 虹膜光圈：中心亮环一层层撑开，像镜头光圈。"""
        t = self.t
        cx, cy = self.W * 0.5, self.H * 0.46
        k = self._clamp01((t - 0.35) / 3.55) ** 1.5
        maxr = math.hypot(self.W, self.H) * 0.78
        r = max(6.0, maxr * k)
        g = QRadialGradient(cx, cy, r)
        g.setColorAt(0.0, QColor(0, 0, 0, 0))
        g.setColorAt(0.83, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(2, 5, 14, 242))
        p.fillRect(0, 0, self.W, self.H, g)
        if r < maxr * 0.96:
            ring = QColor(self.accent())
            ring.setAlpha(int(190 * (1.0 - k * 0.5)))
            p.setPen(QPen(ring, 2))
            p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
            glow = QColor(ring)
            glow.setAlpha(35)
            p.setPen(QPen(glow, 18))
            p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
        # 蓄力阶段的多层细环
        if t < 1.2:
            q = self._clamp01(t / 0.9)
            for i in range(5):
                rr = 40 + i * 46 + q * 70
                c = QColor(self.accent() if i % 2 == 0 else self.accent(True))
                c.setAlpha(int(90 * (1.0 - i / 6.0)))
                p.setPen(QPen(c, 1.4))
                p.drawEllipse(QtCore.QPointF(cx, cy), rr, rr * 0.82)
        # 光圈边上的粒子
        if k > 0.2:
            for i in range(48):
                ang = i * 0.618 * math.pi * 2 + t * 0.5
                rr = r + math.sin(t * 3 + i) * 22
                c = QColor(self.accent() if i % 2 else self.accent(True))
                c.setAlpha(int(120 * (1.0 - k)))
                p.setPen(QPen(c, 1))
                p.drawEllipse(QtCore.QPointF(cx + math.cos(ang) * rr,
                                             cy + math.sin(ang) * rr * 0.78), 2, 2)

    def _intro_scan(self, p):
        """O3 扫描显影：横向扫描线自上而下把画面刷出来。"""
        t = self.t
        for y in range(0, self.H, 8):
            local = self._clamp01((t - 0.42 - (y / float(self.H)) * 2.9) / 0.70)
            alpha = int(238 * (1.0 - local))
            if alpha > 0:
                p.fillRect(0, y, self.W, 8, QColor(2, 5, 14, alpha))
        # 竖向数据柱随扫描落下
        if 0.5 < t < 4.0:
            q = self._clamp01((t - 0.5) / 3.3)
            for i in range(26):
                x = int((i + 0.5) * self.W / 26.0)
                h = int(40 + (i % 7) * 26)
                yy = int((q * (self.H + h) + i * 47) % (self.H + h)) - h
                c = QColor(self.accent())
                c.setAlpha(int(38 * (1.0 - q)))
                p.fillRect(x, yy, 2, h, c)

    def _intro_bloom(self, p):
        """O4 星屑聚合：星尘向中心塌缩，再炸开显影。"""
        t = self.t
        prog = self._clamp01(t / 1.35)
        dark = int(228 * (1.0 - self._clamp01((t - 0.35) / 3.55)))
        if dark > 0:
            p.fillRect(0, 0, self.W, self.H, QColor(2, 5, 14, dark))
        cx, cy = self.W * 0.5, self.H * 0.46
        for ang, rad, sp in self.converge:
            r = rad * (1.0 - prog * 0.9) + 16
            x = cx + math.cos(ang + prog * 1.4) * r * 1.55
            y = cy + math.sin(ang + prog * 1.4) * r
            c = QColor(self.accent() if sp < 0.6 else self.accent(True))
            c.setAlpha(int(210 * (0.25 + prog)))
            p.setPen(QPen(c, 2))
            p.drawLine(QtCore.QPointF(x, y),
                       QtCore.QPointF(x - math.cos(ang) * 24, y - math.sin(ang) * 16))
        if 1.0 <= t < 1.7:
            flash = max(0.0, 1.0 - abs(t - 1.2) / 0.5)
            p.fillRect(0, 0, self.W, self.H, QColor(225, 255, 255, int(190 * flash)))
        if t > 1.15:
            q = self._clamp01((t - 1.15) / 3.3)
            rr = 40 + q * 640
            c = QColor(self.accent())
            c.setAlpha(int(160 * (1.0 - q)))
            p.setPen(QPen(c, 3))
            p.drawEllipse(QtCore.QPointF(cx, cy), rr, rr * 0.62)
            c2 = QColor(self.accent(True))
            c2.setAlpha(int(100 * (1.0 - q)))
            p.setPen(QPen(c2, 7))
            p.drawEllipse(QtCore.QPointF(cx, cy), rr * 0.7, rr * 0.44)

    def _paint_title(self, p, fade):
        a1 = self.accent()
        title = "领域展开"
        sub = "DOMAIN  ·  " + SKINS[self.skin]["name"]
        f = _font("Microsoft YaHei", 56, True)
        tw = _text_width(f, title)
        x = (self.W - tw) / 2.0
        y = self.H * 0.70
        p.save()
        p.setOpacity(fade)
        # 外发光
        for off, al in ((10, 20), (5, 45), (2, 80)):
            c = QColor(a1)
            c.setAlpha(al)
            p.setPen(c)
            p.setFont(f)
            p.drawText(QtCore.QPointF(x, y + off), title)
        p.setPen(QColor(240, 255, 255, 250))
        p.drawText(QtCore.QPointF(x, y), title)
        sf = _font("Microsoft YaHei", 14, spacing=4)
        
        p.setFont(sf)
        p.setPen(QColor(a1.red(), a1.green(), a1.blue(), 220))
        sw = _text_width(sf, sub)
        p.drawText(QtCore.QPointF((self.W - sw) / 2.0, y + 46), sub)
        p.restore()

    # 眨眼 / 凝视

class DomainLinks(QWidget):
    """领域右下角只保留不可点击的 fornow.cc；距右 24px、距底 24px，不避让任务栏。"""

    def __init__(self, backdrop, ctrl):
        super().__init__(backdrop, Qt.FramelessWindowHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus |
                         Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.ctrl = ctrl
        self.collapsed = False
        self.setFixedSize(200, 28)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        lab = QLabel("fornow.cc")
        lab.setFont(_font("Consolas", 10))
        lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lab.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        a1 = SKINS.get(getattr(ctrl, "skin", "star"), SKINS["star"])["a1"]
        lab.setStyleSheet("QLabel{background:transparent;color:rgba(%d,%d,%d,220);}"
                          % (a1[0], a1[1], a1[2]))
        v.addWidget(lab)
        self._place()

    def _place(self):
        backdrop = self.ctrl.backdrop
        if backdrop is None:
            return
        geo = backdrop.geometry()
        # 用户要求：屏幕右下角固定 24px，不按 availableGeometry 避开任务栏。
        self.move(geo.right() + 1 - self.width() - 24,
                  geo.bottom() + 1 - self.height() - 24)

    def refresh_geometry(self):
        self._place()

class DomainHud(QWidget):
    """领域左侧全息操作面板。"""

    def __init__(self, ctrl, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Tool)
        self.ctrl = ctrl
        self.collapsed = False
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(232, 300)
        scr = (QApplication.screenAt(ctrl.pet.frameGeometry().center())
               or QApplication.primaryScreen())
        g = scr.availableGeometry()
        self.move(g.left() + 24, g.top() + max(24, (g.height() - self.height()) // 2))
        self.setWindowOpacity(0.0)

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 18, 18, 16)
        v.setSpacing(7)
        title = QLabel("DOMAIN / 领域")
        title.setObjectName("dtitle")
        v.addWidget(title)
        self.lb_skin = QLabel(SKINS.get(ctrl.skin, SKINS["star"])["desc"])
        self.lb_skin.setObjectName("dsub")
        self.lb_skin.setWordWrap(True)
        v.addWidget(self.lb_skin)
        line = QLabel()
        line.setObjectName("dline")
        line.setFixedHeight(1)
        v.addWidget(line)
        v.addSpacing(3)

        self.skin_btns = {}
        for key in SKIN_ORDER:
            b = QPushButton(SKINS[key]["name"])
            b.setObjectName("dskin")
            b.setCheckable(True)
            b.setChecked(key == ctrl.skin)
            b.clicked.connect(lambda _c=False, k=key: self.ctrl.pet.domain_set_skin(k))
            v.addWidget(b)
            self.skin_btns[key] = b
        v.addSpacing(6)

        self.act_btns = {}
        v.addStretch(1)
        bchat = QPushButton("打开对话")
        bchat.setObjectName("dact")
        bchat.setToolTip("在这里输入「领域收起」「星海」「雨夜」等口令")
        bchat.clicked.connect(self.ctrl.pet.open_chat)
        v.addWidget(bchat)
        bclose = QPushButton("收起领域")
        bclose.setObjectName("dclose")
        bclose.setToolTip("回到桌面（聊天框输入「领域收起」也行）")
        bclose.clicked.connect(lambda *_a, ctrl=self.ctrl: ctrl.close(by_click=True))
        v.addWidget(bclose)
        self.setStyleSheet("""
            QLabel#dtitle { color:#e9fbff; font-size:15px; font-weight:700;
                            letter-spacing:2px; }
            QLabel#dsub { color:#7fb6c9; font-size:11px; }
            QLabel#dline { background:rgba(120,220,255,90); }
            QPushButton#dskin { text-align:left; padding:7px 12px; color:#a9d8e8;
                background:rgba(14,34,50,170); border:1px solid rgba(90,190,220,55);
                border-radius:8px; font-size:12px; }
            QPushButton#dskin:hover { background:rgba(30,72,96,220); color:#eaffff; }
            QPushButton#dskin:checked { background:rgba(70,200,230,210); color:#031018;
                font-weight:700; border-color:rgba(180,255,255,220); }
            QPushButton#dact { text-align:left; padding:8px 12px; color:#cfefff;
                background:rgba(20,44,62,190); border:1px solid rgba(120,220,255,70);
                border-radius:8px; font-size:13px; }
            QPushButton#dact:hover { background:rgba(42,100,126,225); border-color:rgba(170,245,255,190); }
            QPushButton#dclose { padding:8px 12px; color:#ffd9e6; background:rgba(70,26,48,190);
                border:1px solid rgba(255,120,170,90); border-radius:8px; }
            QPushButton#dclose:hover { background:rgba(120,40,80,230); }
            QLabel#dstate { color:#8fd8c8; font-size:11px; }
        """)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 14, 14)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0.0, QColor(8, 22, 36, 226))
        g.setColorAt(1.0, QColor(4, 12, 22, 232))
        p.fillPath(path, g)
        p.setPen(QPen(QColor(110, 220, 250, 110), 1))
        p.drawPath(path)
        # 顶部一条高光
        p.setPen(QPen(QColor(140, 245, 255, 150), 2))
        p.drawLine(18, 2, self.width() - 30, 2)

    def fade_in(self):
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(420)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start(QPropertyAnimation.DeleteWhenStopped)

    def refresh(self, skin=None, state=None):
        if skin in SKINS:
            desc = SKINS[skin]["desc"]
            # _tick_status 每秒都会调进来；setText 即使内容一样也会让整个
            # 半透明 HUD 标脏重绘，叠在全屏动画上就表现为小窗一直闪。
            if self.lb_skin.text() != desc:
                self.lb_skin.setText(desc)
            for k, b in self.skin_btns.items():
                want = (k == skin)
                if b.isChecked() != want:
                    b.setChecked(want)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.ctrl.close(by_key=True)
        else:
            super().keyPressEvent(ev)

class AnyKeyWatcher(QtCore.QThread):
    """全局监听：领域展开后，在桌面按任意非修饰键即可退出。

    只监听真实键盘（GetAsyncKeyState），不抢焦点；聊天框正在输入时由
    DomainController 过滤，不会把打字当成退出。
    """

    pressed = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._run = True
        self._grace = 1.4

    def stop(self):
        self._run = False

    def run(self):
        try:
            import ctypes
            user32 = ctypes.windll.user32
        except Exception:
            return
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_ushort
        vks = [v for v in range(0x08, 0xFF)
               if not (0x01 <= v <= 0x06) and v not in (0x10, 0x11, 0x12, 0x5B, 0x5C)]
        self.msleep(int(self._grace * 1000))
        # 以当前按下的键为基线，避免展开用的回车/点击残留直接触发
        down = {v: bool(user32.GetAsyncKeyState(v) & 0x8000) for v in vks}
        while self._run:
            mods = any(bool(user32.GetAsyncKeyState(m) & 0x8000)
                       for m in (0x11, 0x12, 0x5B, 0x5C))
            hit = False
            for v in vks:
                cur = bool(user32.GetAsyncKeyState(v) & 0x8000)
                if cur and not down[v] and not mods:
                    hit = True
                down[v] = cur
            if hit:
                self.pressed.emit()
                return
            self.msleep(40)

class DomainController(QtCore.QObject):
    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.skin = getattr(pet, "domain_skin", "star")
        if self.skin not in SKINS:
            self.skin = "star"
        self.active = False
        self.backdrop = None
        self.hud = None
        self.links = None
        self._top_timer = QTimer(self)
        self._top_timer.setInterval(5000)
        self._top_timer.timeout.connect(self._keep_top)
        self._watcher = None
        self._opened_at = 0.0
        self._intro_seen = False
        self._closing = False
        self.last_open_anim = ""
        self.last_close_anim = ""
        self._close_by_key = False
        self._close_by_click = False
        self._close_auto = False
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._tick_status)
        # 展开后每 30 秒自动换一套皮肤；手动选过就停，下次展开再恢复
        self._skin_auto = True
        self._skin_timer = QTimer(self)
        self._skin_timer.setInterval(30000)
        self._skin_timer.timeout.connect(self._auto_next_skin)

    # ---------------------------------------------------------------- 开关
    def _pick_anim(self, key, variants):
        val = self._cfg_val(key, "random")
        if val in variants:
            return val
        return random.choice(list(variants))

    def refresh_geometry(self):
        """换分辨率/换屏后把整屏开场层和 HUD 重新铺到桌宠所在的屏幕。"""
        if not self.active or self.backdrop is None:
            return
        # 字体宽度按旧屏幕 DPI 缓存过，换屏/改缩放后必须重新量。
        _TEXT_WIDTH_CACHE.clear()
        scr = (QApplication.screenAt(self.pet.frameGeometry().center())
               or QApplication.primaryScreen())
        self.backdrop.setGeometry(scr.geometry())
        self.backdrop.W = self.backdrop.width()
        self.backdrop.H = self.backdrop.height()
        if self.hud is not None:
            g = scr.availableGeometry()
            self.hud.move(g.left() + 24,
                          g.top() + max(24, (g.height() - self.hud.height()) // 2))
        if self.links is not None:
            self.links.refresh_geometry()
        self.backdrop.update()

    def open(self, skin=None):
        if skin in SKINS:
            self.skin = skin
        self.pet.domain_skin = self.skin
        if self.active:
            self.set_skin(self.skin)
            return
        # 先收桌宠和所有浮窗，再创建开场层：保证第一帧出现时就是干净桌面
        self.pet.hide()
        self.pet.close_all_floating()
        self.backdrop = DomainBackdrop(self.pet, self.skin)
        self.last_open_anim = self._pick_anim("domain_open_anim",
                                              DomainBackdrop.OPEN_ANIMS)
        self.backdrop.open_variant = self.last_open_anim
        self.backdrop.on_intro_done = self._intro_done
        self.hud = DomainHud(self, parent=self.backdrop)
        self.links = DomainLinks(self.backdrop, self)
        self.active = True
        self._intro_seen = False
        self._skin_auto = True
        self._opened_at = time.time()
        self._start_watcher()
        self.pet.set_domain_mode(True)
        self.pet.hide()
        # 先把底图和 0.7 倍动态层画进缓存，再上屏；否则 show 后第一帧要当场
        # 解 2590×1619 的 JPEG 并平滑缩放，会正好卡在“领域刚展开”那一下。
        try:
            self.backdrop.prepare()
        except Exception:
            softlog.log_exception('domain.DomainController.open.prepare', gap=60)
        self.backdrop.setWindowOpacity(0.10)
        self.backdrop.show()
        # 关掉开场动画：直接拨到稳定态，省掉 4.6 秒演出
        if not self._opt("domain_intro", True):
            self.backdrop.seek(self.backdrop.INTRO_DUR + 0.02)
        self._status_timer.start()
        self._skin_timer.start()
        self._top_timer.start()
        self._keep_top(force=True)
        self._tick_status()

    def _raise_topmost(self, win):
        """把窗口抬到任务栏上面：任务栏也是 topmost，普通 raise_ 压不住。"""
        if win is None:
            return
        try:
            if sys.platform == "win32":
                hwnd = int(win.winId())
                ok = ctypes.windll.user32.SetWindowPos(
                    hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0,
                    0x0001 | 0x0002 | 0x0004)   # NOSIZE | NOMOVE | NOACTIVATE
                if ok:
                    return
        except Exception:
            softlog.log_exception('domain.DomainController._raise_topmost@1438', gap=60)
            pass
        try:
            win.raise_()
        except Exception:
            softlog.log_exception('domain.DomainController._raise_topmost@1442', gap=60)
            pass

    def _keep_top(self, force=False):
        """领域展开期间定期顶一次背景，避免任务栏盖上来。

        HUD 和右下角署名是背景的 owned window，会跟着背景一起走；
        以前每 1.5 秒把三个窗口逐个 SetWindowPos，HUD 会被反复重排，
        看起来就是在闪。
        """
        if not self.active:
            return
        # 开场/收场正在全屏重绘，这时候再 SetWindowPos 会让 DWM 多合成一次，
        # 正好卡在演出里；等进入 live 再开始周期性置顶。
        if not force and self.backdrop is not None and self.backdrop.phase != "live":
            return
        self._raise_topmost(self.backdrop)
        # 聊天窗是领域层的临时客人：背景每次置顶后把它再抬回来，避免被全屏层压住。
        chat = getattr(self.pet, "chat", None)
        if chat is not None and chat.isVisible():
            self._raise_topmost(chat)

    def _cfg_val(self, key, default):
        """领域模块不直接 import main，避免循环；运行时从主模块取配置。"""
        for name in ("__main__", "main"):
            mod = sys.modules.get(name)
            if mod is not None and getattr(mod, "CFG", None) is not None:
                return mod.CFG.get(key, default)
        return default

    def _opt(self, key, default):
        return bool(self._cfg_val(key, default))

    def _intro_done(self):
        self._intro_seen = True
        if self.hud is not None and self.active:
            self.hud.show()
            self.hud.raise_()
            self.hud.fade_in()
        if self.links is not None and self.active:
            self.links.show()
            self.links.raise_()
        self._keep_top(force=True)

    def _start_watcher(self):
        if self._watcher is not None:
            return
        w = AnyKeyWatcher(self)
        w.pressed.connect(self._on_any_key, Qt.QueuedConnection)
        w.start()
        self._watcher = w

    def _stop_watcher(self):
        if self._watcher is None:
            return
        w = self._watcher
        self._watcher = None
        w.stop()
        if not w.wait(450):
            w.terminate()
            w.wait(200)

    def _can_any_key_exit(self):
        if not self.active:
            return False
        if time.time() - self._opened_at < 1.4:
            return False
        aw = QApplication.activeWindow()
        chat = getattr(self.pet, "chat", None)
        if chat is not None:
            # 聊天窗在前台，或焦点还在输入框里，都不能让任意键把领域收掉
            if aw is chat or (aw is not None and chat.isAncestorOf(aw)):
                return False
            fw = QApplication.focusWidget()
            if fw is not None and (fw is chat or chat.isAncestorOf(fw)):
                return False
        if self.hud is not None and aw is self.hud:
            return False
        for w in (getattr(self.pet, "settings_win", None),
                  getattr(self.pet, "prompt_win", None),
                  getattr(self.pet, "hotkey_win", None)):
            if w is not None and w.isVisible():
                return False
        if QApplication.activeModalWidget() is not None:
            return False
        return True

    def _on_any_key(self):
        """任意键退出：聊天框正在输入时不打断打字。"""
        if self._can_any_key_exit():
            self.close(by_key=True)

    def close(self, by_key=False, by_click=False):
        if not self.active or self._closing:
            return
        self._closing = True
        self._close_by_key = bool(by_key)
        self._close_by_click = bool(by_click)
        self._close_auto = bool(getattr(self.pet, "_domain_auto_opened", False))
        self._intro_seen = False
        self._status_timer.stop()
        self._skin_timer.stop()
        self._top_timer.stop()
        self._stop_watcher()
        if self.hud is not None:
            self.hud.close()
            self.hud.deleteLater()
            self.hud = None
        if self.links is not None:
            self.links.close()
            self.links.deleteLater()
            self.links = None
        base = self.last_open_anim
        if not base and self.backdrop is not None:
            base = self.backdrop.open_variant
        self.last_close_anim = "R" + (base or "O1")
        if self.backdrop is not None:
            # 收场＝本次开场的倒放，1.5 秒跑完 4.6 秒的逆向
            self.backdrop.start_outro(self._finish_close)
        else:
            self._finish_close()

    def _finish_close(self):
        if not self._closing:
            return
        self._closing = False
        self.active = False
        if self.backdrop is not None:
            self.backdrop.timer.stop()
            self.backdrop.close()
            self.backdrop.deleteLater()
            self.backdrop = None
        self.pet.set_domain_mode(False)
        self.pet.show()
        if self._close_by_key:
            self.pet.bubble.show_text("任意键 · 领域收起，桌面还给你。",
                                      self.pet.tail_point(), 2200)
        elif self._close_by_click:
            self.pet.bubble.show_text("点击 · 领域收起，桌面还给你。",
                                      self.pet.tail_point(), 2200)
        else:
            self.pet.bubble.show_text("领域收起，回到桌面。",
                                      self.pet.tail_point(), 2200)
        auto = self._close_auto
        self.pet._domain_auto_opened = False
        if auto and (self._close_by_key or self._close_by_click):
            # 无操作自动展开的领域被用户按键或点“收起领域”解除：直接锁屏（等价 Win+L）
            self.pet.lock_desktop()

    # ---------------------------------------------------------------- 功能
    def _auto_next_skin(self):
        if not self.active or not self._skin_auto:
            return
        try:
            idx = SKIN_ORDER.index(self.skin)
        except ValueError:
            idx = -1
        self.set_skin(SKIN_ORDER[(idx + 1) % len(SKIN_ORDER)])

    def set_skin(self, key, manual=False):
        if manual:
            # 手动选过一次，就停掉本轮展开的自动轮换
            self._skin_auto = False
            self._skin_timer.stop()
        if key not in SKINS or key == self.skin:
            if self.hud is not None:
                self.hud.refresh(skin=self.skin)
            return
        self.skin = key
        self.pet.domain_skin = key
        if self.backdrop is not None:
            self.backdrop.set_skin(key)
            self.backdrop.strike()
        if self.hud is not None:
            self.hud.refresh(skin=key)
        self._tick_status()

    def gaze(self):
        if self.backdrop is not None:
            self.backdrop.gaze()

    def burst(self):
        if self.backdrop is not None:
            self.backdrop.burst()

    def toggle_focus(self):
        self.pet.toggle_focus()
        if self.backdrop is not None:
            self.backdrop.set_focus(self.pet.focus_on)
        self._tick_status()

    def _tick_status(self):
        if self.hud is None:
            return
        if getattr(self.pet, "focus_on", False):
            st = "领域专注中 · %s" % self.pet.focus_left_text()
        else:
            st = "门已展开 · %s" % SKINS[self.skin]["name"]
        self.hud.refresh(skin=self.skin, state=st)

