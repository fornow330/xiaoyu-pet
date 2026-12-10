# -*- coding: utf-8 -*-
"""小羽桌宠 · 小工具模块

截图批注 / 剪贴板历史 / 换装（配色）三个窗口放在这里，main.py 只负责入口和状态。
"""
import json
import math
import os
import re
import time
import webbrowser

from PyQt5 import QtGui, QtWidgets
from PyQt5.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QPainter, QPen, QPixmap)
from PyQt5.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QInputDialog,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                             QVBoxLayout, QWidget)

UI_FONT = "Microsoft YaHei"

STYLE_LITE = """
QDialog, QWidget { background: #fffaf6; color: #4a3c2e; font-family: "Microsoft YaHei", "Segoe UI"; font-size: 12px; }
QPushButton { background: #f6d3c4; border: none; border-radius: 8px; padding: 6px 14px; color: #6b4130; }
QPushButton:hover { background: #efb8a2; }
QPushButton:disabled { background: #eee3db; color: #b3a196; }
QListWidget { background: #fffdfb; border: 1px solid #e7cfc2; border-radius: 8px; }
QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #f2e4db; }
QListWidget::item:selected { background: #f8dfd2; color: #6b4130; }
QLabel { color: #4a3c2e; }
"""


# ------------------------------------------------------------- 换装（配色主题）
THEMES = [
    ("原色", "她自己本来的样子", None),
    ("樱花粉", "只染裙子、衬衫和拖鞋，头发皮肤不染", (255, 148, 180, 110)),
    ("薄荷绿", "只染裙子、衬衫和拖鞋，头发皮肤不染", (120, 232, 196, 105)),
]
THEME_KEYS = ["default", "sakura", "mint"]


def theme_index(key):
    try:
        return THEME_KEYS.index(key)
    except ValueError:
        return 0


def _hsv(r, g, b):
    mx, mn = max(r, g, b), min(r, g, b)
    v = mx / 255.0
    s = 0.0 if mx == 0 else (mx - mn) / float(mx)
    if mx == mn:
        h = 0.0
    elif mx == r:
        h = (60.0 * (g - b) / (mx - mn) + 360.0) % 360.0
    elif mx == g:
        h = 60.0 * (b - r) / (mx - mn) + 120.0
    else:
        h = 60.0 * (r - g) / (mx - mn) + 240.0
    return h, s, v


def is_cloth(r, g, b, a, x=None, y=None, pw=None, ph=None):
    """判断这个像素是不是"衣服"：白裙/白袜、蓝紫衬衫、粉色拖鞋。

    头发是暖棕（饱和度偏高）、皮肤是暖浅色（饱和度 0.1~0.3），两者都排除，
    所以换装只染布料，不染头发和身体。传入坐标时再扣掉两处非衣服：
    翅膀（在肩膀两侧、离中轴很远）和怀里的小兔子（胸前中央）。
    """
    if a < 120:
        return False
    h, s, v = _hsv(r, g, b)
    if v < 0.35:                       # 深色描边、阴影不染
        return False
    if x is not None and pw:
        cx = pw / 2.0
        yy = y / float(ph)
        if 0.32 <= yy <= 0.45 and abs(x - cx) < 0.115 * pw:     # 怀里的小兔子
            return False
    if 190 <= h <= 290 and s <= 0.50 and v >= 0.45:      # 蓝紫衬衫
        return True
    if s <= 0.055 and v >= 0.86:                         # 纯白裙摆、白袜、蕾丝
        return True
    if 195 <= h <= 285 and s <= 0.22 and v >= 0.72:      # 衬衫浅紫高光
        return True
    if (h >= 312 or h <= 10) and 0.10 <= s <= 0.30 and v >= 0.85 and r >= 210 and b >= 195:
        return True                                      # 粉色毛绒拖鞋
    return False


def clothing_tint(pm, rgba, div=3):
    """生成一张"只有衣服有颜色"的 tint 图层（原图透明处和皮肤处 alpha=0）。

    只给判定为布料的像素写 QColor：读像素走原始字节（一次批量拷出来），
    不再对每个像素调用 pixelColor —— 后者每次都要构造一个 QColor 对象，
    480×600 的图在 div=2 时是 7 万次调用，换装面板打开会明显卡一下。
    """
    small = pm.toImage().scaled(max(1, pm.width() // div), max(1, pm.height() // div),
                                Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    small = small.convertToFormat(QtGui.QImage.Format_ARGB32)
    w, h = small.width(), small.height()
    layer = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32_Premultiplied)
    layer.fill(Qt.transparent)
    cr, cg, cb, ca = rgba
    fill = QColor(cr, cg, cb, ca)
    if w <= 0 or h <= 0:
        return layer
    src = small.constBits()
    try:
        src.setsize(w * h * 4)
        data = bytes(src)
    except Exception:
        data = b""
    for y in range(h):
        base = y * w * 4
        for x in range(w):
            i = base + x * 4
            if not data:
                continue
            # ARGB32 在小端机器上是 BGRA 字节序
            b, g, r, a = data[i], data[i + 1], data[i + 2], data[i + 3]
            if a < 120:
                continue
            if is_cloth(r, g, b, a, x, y, w, h):
                layer.setPixelColor(x, y, fill)
    return layer.scaled(pm.width(), pm.height(), Qt.IgnoreAspectRatio,
                        Qt.SmoothTransformation)


# 同一张底图 + 同一组颜色的衣服色层算一次就够：换装面板 / 领域换装会反复请求
_TINT_CACHE = {}
_TINT_ORDER = []
_TINT_CACHE_MAX = 8


def tint_layer_cached(pm, rgba, div=3):
    """clothing_tint 的带缓存版本（按底图 cacheKey 区分，图变了自然失效）。"""
    try:
        key = (pm.cacheKey(), pm.width(), pm.height(), tuple(rgba), int(div))
    except Exception:
        return clothing_tint(pm, rgba, div)
    layer = _TINT_CACHE.get(key)
    if layer is not None:
        return layer
    layer = clothing_tint(pm, rgba, div)
    _TINT_CACHE[key] = layer
    _TINT_ORDER.append(key)
    while len(_TINT_ORDER) > _TINT_CACHE_MAX:
        _TINT_CACHE.pop(_TINT_ORDER.pop(0), None)
    return layer


def apply_theme(pm, key):
    """只给衣服叠一层配色（头发、皮肤、透明区都不动）；key=default 原样返回。"""
    i = theme_index(key)
    if i == 0 or pm is None or pm.isNull():
        return pm
    layer = tint_layer_cached(pm, THEMES[i][2], div=2)
    out = QPixmap(pm)               # 拷贝一份，别改到缓存
    p = QPainter(out)
    p.drawImage(0, 0, layer)
    p.end()
    return out


class OutfitDialog(QDialog):
    """3 套配色一排，点一下立刻全局换；选中的描边高亮。"""

    def __init__(self, pet, height=300):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.setWindowTitle("小羽 · 换装")
        self.setStyleSheet(STYLE_LITE)
        self.setFixedSize(430, 250)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        tip = QLabel("选一套配色，全身立绘立刻换。")
        tip.setStyleSheet("color:#8b7663;font-size:11px;")
        v.addWidget(tip)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.cards = []
        base = pet.sprites.scaled("idle", height)
        for i, (name, desc, _rgba) in enumerate(THEMES):
            card = _ThemeCard(name, desc, apply_theme(base, THEME_KEYS[i]), THEME_KEYS[i], self)
            card.clicked.connect(self.choose)
            row.addWidget(card)
            self.cards.append(card)
        v.addLayout(row)

        self.lb = QLabel("")
        self.lb.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(self.lb)
        self.mark(pet.theme)

    def choose(self, key):
        self.pet.set_theme(key)
        self.mark(key)
        self.lb.setText("已换成「%s」，点外面就关" % THEMES[theme_index(key)][0])

    def mark(self, key):
        for card in self.cards:
            card.set_active(card.key == key)


class _ThemeCard(QWidget):
    clicked = pyqtSignal(str)

    def __init__(self, name, desc, pix, key, parent=None):
        super().__init__(parent)
        self.key = key
        self.name = name
        self.desc = desc
        self.pm = pix
        self.active = False
        self.setFixedSize(126, 168)
        self.setCursor(Qt.PointingHandCursor)

    def set_active(self, on):
        self.active = bool(on)
        self.update()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit(self.key)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -2)
        p.setBrush(QColor("#fffdfb"))
        p.setPen(QPen(QColor("#e7cfc2"), 1))
        p.drawRoundedRect(r, 10, 10)
        if self.pm is not None and not self.pm.isNull():
            h = 112
            pm = self.pm.scaledToHeight(h, Qt.SmoothTransformation)
            p.drawPixmap((self.width() - pm.width()) // 2, 26, pm)
        f = QFont(UI_FONT)
        f.setPointSize(10)
        p.setFont(f)
        p.setPen(QColor("#6b4130"))
        p.drawText(QRect(0, 6, self.width(), 20), Qt.AlignHCenter, self.name)
        p.setPen(QColor("#9a8471"))
        p.drawText(QRect(4, 140, self.width() - 8, 24), Qt.AlignHCenter | Qt.TextWordWrap, self.desc)
        if self.active:
            p.setPen(QPen(QColor("#e58f74"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -2), 10, 10)
        p.end()


# ------------------------------------------------------------- 剪贴板历史
class ClipStore:
    def __init__(self, path, limit=60):
        self.path = path
        self.limit = limit
        self.items = []          # [{"t": 时间戳, "text": ...}]
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                # "t" 也要校验：手改过的历史文件可能只有 text，缺 t 时
                # ClipStore.push / reload 里的 it["t"] 会 KeyError，整个剪贴板窗打不开
                clean = []
                for x in data:
                    if not isinstance(x, dict):
                        continue
                    text = str(x.get("text") or "")
                    if not text:
                        continue
                    try:
                        ts = float(x.get("t") or 0)
                    except Exception:
                        ts = 0.0
                    clean.append({"t": ts, "text": text})
                self.items = clean[:self.limit]
        except Exception:
            self.items = []

    def save(self):
        """先写 .tmp 再替换：写到一半崩溃不会把整份剪贴板历史变成坏 JSON。"""
        tmp = self.path + ".tmp"
        try:
            parent = os.path.dirname(self.path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.items[:self.limit], f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except Exception:
            softlog.log_exception('extras.ClipStore.save@235', gap=60)
            pass
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                softlog.log_exception('extras.ClipStore.save.cleanup', gap=60)

    def push(self, text):
        text = (text or "").strip("\n")
        if not text or len(text) > 20000:
            return False
        if self.items and (self.items[0].get("text") or "") == text:
            return False
            return False
        self.items.insert(0, {"t": time.time(), "text": text})
        del self.items[self.limit:]
        self.save()
        return True

    def drop(self, i):
        if 0 <= i < len(self.items):
            del self.items[i]
            self.save()

    def clear(self):
        self.items = []
        self.save()


def first_url(text):
    """从一段文字里取第一个 http/https 链接；没有就返回空串。"""
    m = re.search(r"https?://[^\s<>\"']+", str(text or ""))
    if not m:
        return ""
    return m.group(0).rstrip(".,，。；;、）)】]》>\"'")


class ClipboardDialog(QDialog):
    """最近复制过的文字，点一下复制、按「粘贴」直接贴回刚才那个窗口。"""

    def __init__(self, pet, store, paste_back=None):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pet = pet
        self.store = store
        self.paste_back = paste_back
        self.setWindowTitle("小羽 · 剪贴板历史")
        self.setStyleSheet(STYLE_LITE)
        self.resize(420, 460)

        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 10)
        tip = QLabel("最多记 %d 条；双击＝直接贴到刚才那个窗口。" % store.limit)
        tip.setStyleSheet("color:#8b7663;font-size:11px;")
        v.addWidget(tip)

        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("搜历史内容，例如「链接」「地址」「单号」")
        self.ed_search.setClearButtonEnabled(True)
        self.ed_search.textChanged.connect(self.reload)
        v.addWidget(self.ed_search)

        self.lst = QListWidget()
        self.lst.itemClicked.connect(lambda *_: self.copy_only(False))
        self.lst.itemDoubleClicked.connect(lambda *_: self.copy_only(True))
        v.addWidget(self.lst, 1)

        row = QHBoxLayout()
        b_copy = QPushButton("复制")
        b_copy.clicked.connect(lambda: self.copy_only(False))
        b_paste = QPushButton("粘贴到刚才的窗口")
        b_paste.clicked.connect(lambda: self.copy_only(True))
        b_link = QPushButton("打开链接")
        b_link.clicked.connect(self.open_link)
        row.addWidget(b_copy)
        row.addWidget(b_paste)
        row.addWidget(b_link)
        v.addLayout(row)

        row2 = QHBoxLayout()
        b_del = QPushButton("删除选中")
        b_del.clicked.connect(self.drop)
        b_clear = QPushButton("全部清空")
        b_clear.clicked.connect(self.clear)
        b_img = QPushButton("保存图片")
        b_img.clicked.connect(self.save_image)
        b_speak = QPushButton("朗读")
        b_speak.clicked.connect(self.read_aloud)
        row2.addWidget(b_del)
        row2.addWidget(b_clear)
        row2.addWidget(b_img)
        row2.addWidget(b_speak)
        row2.addStretch(1)
        v.addLayout(row2)

        self.lb = QLabel("")
        self.lb.setStyleSheet("color:#9a8471;font-size:11px;")
        v.addWidget(self.lb)
        self.reload()

    def reload(self):
        keep = self._current_text() or ""
        self.lst.clear()
        query = ""
        try:
            query = self.ed_search.text().strip().lower()
        except Exception:
            softlog.log_exception('extras.ClipboardDialog.reload@334', gap=60)
            pass
        shown = 0
        select_row = -1
        for it in self.store.items:
            text = str(it.get("text") or "")
            if query and query not in text.lower():
                continue
            try:
                when = time.strftime("%H:%M", time.localtime(float(it.get("t") or 0)))
            except Exception:
                when = "—"
            text = text.replace("\r", " ").replace("\n", " ")
            head = text[:70] + ("…" if len(text) > 70 else "")
            row = QListWidgetItem("%s   %s" % (when, head))
            row.setToolTip(str(it.get("text") or "")[:300])
            row.setData(Qt.UserRole, text)
            row.setData(Qt.UserRole + 1, it.get("t") or 0)
            self.lst.addItem(row)
            if keep and str(it.get("text") or "") == keep:
                select_row = shown
            shown += 1
        if select_row < 0 and shown:
            select_row = 0
        if select_row >= 0:
            self.lst.setCurrentRow(select_row)
        if not self.store.items:
            self.lb.setText("还没有记录，复制点什么再来。")
        elif query:
            self.lb.setText("筛选出 %d 条 / 共 %d 条" % (shown, len(self.store.items))
                            if shown else "没有匹配的历史；换个词试试。")
        else:
            self.lb.setText("共 %d 条" % len(self.store.items))

    def _current_text(self):
        it = self.lst.currentItem()
        return it.data(Qt.UserRole) if it else None

    def copy_only(self, do_paste):
        text = self._current_text()
        if not text:
            self.lb.setText("先选一条")
            return
        QApplication.clipboard().setText(text)
        if not do_paste:
            self.lb.setText("已复制到剪贴板")
            return
        self.hide()
        if self.paste_back:
            self.paste_back()

    def open_link(self):
        text = self._current_text()
        if not text:
            self.lb.setText("先选一条")
            return
        url = first_url(text)
        if not url:
            self.lb.setText("这条里没有 http/https 链接")
            return
        try:
            opened = webbrowser.open(url)
            if opened:
                self.lb.setText("已用默认浏览器打开链接")
            else:
                self.lb.setText("浏览器没有响应，链接没打开")
        except Exception as e:
            self.lb.setText("链接没打开：" + str(e)[:60])

    def read_aloud(self):
        text = self._current_text()
        if not text and self.lst.count():
            # 列表打开后没点选也能直接念第一条，避免“按了没反应”。
            self.lst.setCurrentRow(0)
            text = self._current_text()
        if not text:
            self.lb.setText("先点一条历史再按朗读")
            return
        try:
            speaker = getattr(self.pet, "speaker", None)
            if speaker is None:
                self.lb.setText("语音还没准备好，稍后再试")
                return
            cfg = getattr(speaker, "cfg", {}) or {}
            if not cfg.get("tts_enabled", True) or cfg.get("tts_engine") == "off":
                self.lb.setText("语音播报现在关着，去设置里打开再念")
                return
            speaker.say(text, interrupt=True, source="剪贴板朗读")
            self.lb.setText("让小羽念这段…")
        except Exception as e:
            self.lb.setText("朗读没成功：" + str(e)[:60])

    def save_image(self, folder=None, *_):
        if isinstance(folder, bool):
            folder = None
        try:
            img = QApplication.clipboard().image()
        except Exception:
            img = None
        if img is None or img.isNull():
            self.lb.setText("剪贴板里现在没有图片，先复制一张图")
            return
        try:
            if not folder:
                folder = os.path.join(os.path.expanduser("~"), "Pictures", "小羽剪贴板")
            os.makedirs(folder, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(folder, "剪贴板_%s.png" % stamp)
            n = 2
            while os.path.exists(path):
                path = os.path.join(folder, "剪贴板_%s_%d.png" % (stamp, n))
                n += 1
            if not img.save(path, "PNG"):
                self.lb.setText("图片没保存成功，换个位置再试")
                return
            self.lb.setToolTip(path)
            self.lb.setText("已保存到 小羽剪贴板\\%s" % os.path.basename(path))
        except Exception as e:
            self.lb.setText("图片没保存成功：" + str(e)[:60])

    def drop(self):
        item = self.lst.currentItem()
        if item is None:
            self.lb.setText("先选一条")
            return
        text = item.data(Qt.UserRole)
        stamp = item.data(Qt.UserRole + 1)
        target = -1
        for i, it in enumerate(self.store.items):
            if it.get("text") == text and it.get("t") == stamp:
                target = i
                break
        if target < 0:
            self.lb.setText("没找到这条记录，刷新一下再试")
            return
        self.store.drop(target)
        self.reload()

    def clear(self):
        self.store.clear()
        self.reload()
        self.lb.setText("已清空")


# ------------------------------------------------------------- 截图批注
def virtual_desktop():
    """把所有屏幕拼成一张图，返回 (pixmap, 虚拟桌面矩形)。"""
    rect = QRect()
    shots = []
    for sc in QApplication.screens():
        g = sc.geometry()
        rect = rect.united(g) if not rect.isNull() else QRect(g)
        shots.append((g, sc.grabWindow(0)))
    if rect.isNull():
        return QPixmap(), QRect()
    out = QPixmap(rect.size())
    out.fill(QColor("#000000"))
    p = QPainter(out)
    for g, pm in shots:
        target = QRect(g.x() - rect.x(), g.y() - rect.y(), g.width(), g.height())
        p.drawPixmap(target, pm)
    p.end()
    return out, rect


_CROSS_PM = None


def crosshair_cursor():
    """自己画一枚醒目的十字准星（黑边＋玫红芯），在亮/暗背景上都看得清。"""
    global _CROSS_PM
    if _CROSS_PM is None:
        pm = QPixmap(34, 34)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, False)
        for color, dx in ((QColor(20, 20, 24, 235), 1), (QColor(255, 64, 128, 255), 0)):
            # 四条臂，中间留 5px 空档不挡视线；黑色粗描边垫在下面
            p.setPen(QPen(color, 3 if dx else 1))
            p.drawLine(1, 17, 12 + dx, 17)
            p.drawLine(22 - dx, 17, 33, 17)
            p.drawLine(17, 1, 17, 12 + dx)
            p.drawLine(17, 22 - dx, 17, 33)
        p.setPen(QPen(QColor(255, 64, 128, 255), 1))
        p.drawEllipse(15, 15, 4, 4)
        p.end()
        _CROSS_PM = pm
    return QtGui.QCursor(_CROSS_PM, 17, 17)


class ShotOverlay(QWidget):
    """整屏半透明遮罩，拖一个框选区；Esc 或右键取消。"""

    picked = pyqtSignal(QRect, QPixmap)   # 选区（虚拟桌面坐标）、已裁好的图
    cancelled = pyqtSignal()

    def __init__(self, pm, rect):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.pm = pm
        self.vrect = rect
        self.setGeometry(rect)
        self.setCursor(crosshair_cursor())
        self.setMouseTracking(True)
        self.origin = None
        self.cur = None
        self._mouse = None
        self.setAttribute(Qt.WA_DeleteOnClose, True)

    def showEvent(self, ev):
        self.raise_()
        self.activateWindow()
        super().showEvent(ev)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.pm)
        p.fillRect(self.rect(), QColor(0, 0, 0, 140))
        r = QRect()
        if self.origin and self.cur:
            r = QRect(self.origin, self.cur).normalized()
            p.drawPixmap(r, self.pm, r)
            # 框：外层深色描边 + 内层亮玫红，暗背景亮背景都跳出来
            p.setPen(QPen(QColor(24, 18, 24, 235), 6))
            p.drawRect(r.adjusted(-1, -1, 1, 1))
            p.setPen(QPen(QColor("#ff3d78"), 3))
            p.drawRect(r)
            # 四角小方块把手，一眼看出这是个可拖的框
            p.setPen(Qt.NoPen)
            h = 5
            for cx, cy in ((r.left(), r.top()), (r.right(), r.top()),
                           (r.left(), r.bottom()), (r.right(), r.bottom())):
                p.fillRect(QRect(cx - h, cy - h, h * 2, h * 2), QColor("#ff3d78"))
                p.setPen(QPen(QColor(24, 18, 24, 235), 2))
                p.drawRect(QRect(cx - h, cy - h, h * 2, h * 2))
                p.setPen(Qt.NoPen)
            # 尺寸标签：深底白字，直接压在框左上角
            txt = "%d × %d" % (r.width(), r.height())
            f = QFont(UI_FONT)
            f.setPointSize(11)
            f.setBold(True)
            p.setFont(f)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(txt) + 16
            th = fm.height() + 8
            box = QRect(r.left() - 1, r.top() - th - 4, tw, th)
            if box.top() < 0:
                box.moveTop(r.top() + 4)
            if box.right() > self.width():
                box.moveLeft(r.right() - tw)
            p.setBrush(QColor(30, 22, 30, 225))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor("#ffe6ee"))
            p.drawText(box, Qt.AlignCenter, txt)
        elif self._mouse is not None:
            # 还没框选时：整屏十字准星，实时指到哪
            mx, my = self._mouse.x(), self._mouse.y()
            p.setPen(QPen(QColor(20, 20, 24, 200), 3))
            p.drawLine(0, my, self.width(), my)
            p.drawLine(mx, 0, mx, self.height())
            p.setPen(QPen(QColor("#ff3d78"), 1))
            p.drawLine(0, my, self.width(), my)
            p.drawLine(mx, 0, mx, self.height())
        # 顶部操作提示条
        f = QFont(UI_FONT)
        f.setPointSize(10)
        p.setFont(f)
        tip = "按住左键拖出要截的区域　·　右键 / Esc 取消"
        tw = p.fontMetrics().horizontalAdvance(tip) + 28
        tbox = QRect((self.width() - tw) // 2, 14, tw, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(30, 22, 30, 215))
        p.drawRoundedRect(tbox, 9, 9)
        p.setPen(QColor("#ffd7e3"))
        p.drawText(tbox, Qt.AlignCenter, tip)
        p.end()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.RightButton:
            self.close()
            self.cancelled.emit()
            return
        if ev.button() == Qt.LeftButton:
            self.origin = ev.pos()
            self.cur = ev.pos()
            self._mouse = ev.pos()
            self.update()

    def mouseMoveEvent(self, ev):
        self._mouse = ev.pos()
        if self.origin:
            self.cur = ev.pos()
        self.update()

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.LeftButton or not self.origin:
            return
        r = QRect(self.origin, ev.pos()).normalized()
        if r.width() < 8 or r.height() < 8:
            self.origin = None
            self.update()
            return
        dpr = self.pm.width() / float(self.window().width() or 1)
        cut = self.pm.copy(QRect(int(r.x() * dpr), int(r.y() * dpr),
                                 int(r.width() * dpr), int(r.height() * dpr)))
        if cut.devicePixelRatio() != 1.0:
            cut.setDevicePixelRatio(1.0)
        g = self.geometry()
        self.close()
        self.picked.emit(QRect(g.x() + r.x(), g.y() + r.y(), r.width(), r.height()), cut)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.close()
            self.cancelled.emit()


class AnnotatorArea(QWidget):
    """画布：底图 + 画笔/矩形/箭头/文字，可撤销、可清空。"""

    def __init__(self, base):
        super().__init__()
        self.base = base
        self.shapes = []
        self.tool = "pen"
        self.color = QColor("#ff5a7a")
        self._drawing = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setMinimumSize(240, 160)
        self.resize(base.width(), base.height())

    def set_tool(self, tool):
        self.tool = tool
        self.setCursor(Qt.IBeamCursor if tool == "text" else Qt.CrossCursor)

    def undo(self):
        if self.shapes:
            self.shapes.pop()
            self.update()

    def clear(self):
        self.shapes = []
        self.update()

    def render(self):
        pm = QPixmap(self.base.size())
        pm.fill(QColor(0, 0, 0, 0))
        p = QPainter(pm)
        p.drawPixmap(0, 0, self.base)
        self._paint_shapes(p)
        p.end()
        return pm

    def _paint_shapes(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        for s in self.shapes:
            pen = QPen(s.get("color", QColor("#ff5a7a")), 3)
            p.setPen(pen)
            k = s["kind"]
            if k == "pen":
                pts = s["pts"]
                for a, b in zip(pts, pts[1:]):
                    p.drawLine(a, b)
            elif k == "rect":
                p.drawRect(QRect(s["a"], s["b"]).normalized())
            elif k == "arrow":
                a, b = s["a"], s["b"]
                p.drawLine(a, b)
                ang = math.atan2(a.y() - b.y(), a.x() - b.x())
                for da in (0.42, -0.42):
                    p.drawLine(b, QPoint(int(b.x() + 14 * math.cos(ang + da)),
                                         int(b.y() + 14 * math.sin(ang + da))))
            elif k == "text":
                f = QFont(UI_FONT)
                f.setPointSize(s.get("size", 14))
                f.setBold(True)
                p.setFont(f)
                p.setPen(QPen(s.get("color", QColor("#ff5a7a")), 1))
                p.drawText(s["pos"], s["text"])

    def paintEvent(self, ev):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.base)
        self._paint_shapes(p)
        if self._drawing:
            p.setPen(QPen(self.color, 3))
            k = self._drawing["kind"]
            if k == "pen":
                pts = self._drawing["pts"]
                for a, b in zip(pts, pts[1:]):
                    p.drawLine(a, b)
            elif k == "rect":
                p.drawRect(QRect(self._drawing["a"], self._drawing["b"]).normalized())
            elif k == "arrow":
                p.drawLine(self._drawing["a"], self._drawing["b"])
        p.end()

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.pos()
        if self.tool == "text":
            text, ok = QInputDialog.getText(self, "加文字", "要写的字：")
            if ok and text.strip():
                self.shapes.append({"kind": "text", "pos": pos, "text": text.strip(),
                                    "color": self.color, "size": 16})
                self.update()
            return
        self._drawing = {"kind": self.tool, "a": pos, "b": pos, "color": self.color}
        if self.tool == "pen":
            self._drawing["pts"] = [pos]

    def mouseMoveEvent(self, ev):
        if not self._drawing:
            return
        self._drawing["b"] = ev.pos()
        if self._drawing["kind"] == "pen":
            pts = self._drawing["pts"]
            # 一条长笔画每 1px 一个点，画满整屏能到上万点，撤销/重绘都会变慢
            if len(pts) < 4000:
                pts.append(ev.pos())
            else:
                pts[-1] = ev.pos()
        self.update()

    def mouseReleaseEvent(self, ev):
        if not self._drawing:
            return
        d = self._drawing
        if d["kind"] == "pen" and len(d["pts"]) < 2:
            self._drawing = None
            return
        if d["kind"] in ("rect", "arrow"):
            if (d["b"] - d["a"]).manhattanLength() < 4:
                self._drawing = None
                self.update()
                return
        self.shapes.append(self._drawing)
        self._drawing = None
        self.update()


class AnnotatorWindow(QDialog):
    """截图后的小画板：画笔 / 矩形 / 箭头 / 文字 + 撤销 + 复制 + 保存。"""

    def __init__(self, shot, near=None):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowTitle("小羽 · 截图批注")
        self.setStyleSheet(STYLE_LITE)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(6)

        bar = QHBoxLayout()
        self.btn_pen = QPushButton("画笔")
        self.btn_rect = QPushButton("框")
        self.btn_arrow = QPushButton("箭头")
        self.btn_text = QPushButton("文字")
        for b in (self.btn_pen, self.btn_rect, self.btn_arrow, self.btn_text):
            b.setCheckable(True)
            bar.addWidget(b)
        bar.addStretch(1)
        self.btn_undo = QPushButton("撤销")
        self.btn_clear = QPushButton("清空")
        bar.addWidget(self.btn_undo)
        bar.addWidget(self.btn_clear)
        v.addLayout(bar)

        self.area = AnnotatorArea(shot)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(self.area)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        max_w, max_h = 1100, 700
        v.addWidget(scroll, 1)

        bar2 = QHBoxLayout()
        self.lb = QLabel("")
        self.lb.setStyleSheet("color:#9a8471;font-size:11px;")
        bar2.addWidget(self.lb, 1)
        self.btn_copy = QPushButton("复制到剪贴板")
        self.btn_save = QPushButton("保存 PNG")
        bar2.addWidget(self.btn_copy)
        bar2.addWidget(self.btn_save)
        v.addLayout(bar2)

        self.btn_pen.setChecked(True)
        self.btn_pen.clicked.connect(lambda: self.set_tool("pen"))
        self.btn_rect.clicked.connect(lambda: self.set_tool("rect"))
        self.btn_arrow.clicked.connect(lambda: self.set_tool("arrow"))
        self.btn_text.clicked.connect(lambda: self.set_tool("text"))
        self.btn_undo.clicked.connect(self.area.undo)
        self.btn_clear.clicked.connect(self.area.clear)
        self.btn_copy.clicked.connect(self.do_copy)
        self.btn_save.clicked.connect(self.do_save)

        w = min(max_w, shot.width() + 30)
        h = min(max_h, shot.height() + 110)
        self.resize(max(300, w), max(220, h))
        if near:
            self.move(near.x() + 20, max(0, near.y() + 20))

    def set_tool(self, tool):
        self.area.set_tool(tool)
        for name, b in (("pen", self.btn_pen), ("rect", self.btn_rect),
                        ("arrow", self.btn_arrow), ("text", self.btn_text)):
            b.setChecked(name == tool)

    def do_copy(self):
        QApplication.clipboard().setPixmap(self.area.render())
        self.lb.setText("已复制到剪贴板，直接 Ctrl+V 就能贴")

    def do_save(self):
        pic_dir = os.path.join(os.path.expanduser("~"), "Pictures")
        name = time.strftime("批注_%Y%m%d_%H%M%S.png")
        path, _ = QFileDialog.getSaveFileName(self, "保存截图", os.path.join(pic_dir, name),
                                             "PNG 图片 (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if self.area.render().save(path, "PNG"):
            self.lb.setText("已保存到 %s" % path)
        else:
            self.lb.setText("保存失败，换个目录试试")
