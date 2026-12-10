# -*- coding: utf-8 -*-
"""前台窗口的低频本地 OCR 观察器。

隐私边界：
- 只在内存里截当前前台窗口，不写任何图片文件；
- 标题命中密码/登录/支付/银行/验证码/隐私等词时直接跳过；
- 不采集键值，只把识别到的文字交给主程序做话题判断；
- 默认 120 秒一次；换窗口后等 3 秒再识别，避免抓到加载中的半页。
"""
import ctypes
import random
import re
import time
from ctypes import wintypes

from PyQt5.QtCore import QThread, pyqtSignal

import softlog

SENSITIVE_TITLE = (
    "密码", "登录", "登陆", "验证码", "支付", "银行", "支付宝", "微信支付",
    "账单", "隐私", "私密", "身份证", "安全中心", "邮箱", "outlook", "1password",
    "keepass", "bitwarden", "authenticator",
)
SKIP_CLASS = ("Progman", "WorkerW", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow")
PET_TITLE = "小羽"

# ctypes 默认按 32 位 int 传参，64 位系统上窗口句柄/DC 指针超范围就会报
# OverflowError: int too long to convert。把用到的 API 原型一次性声明好。
_PROTO_READY = False


def _proto():
    global _PROTO_READY
    if _PROTO_READY:
        return
    try:
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowDC.argtypes = [wintypes.HWND]
        user32.GetWindowDC.restype = wintypes.HDC
        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
        gdi32.SetBrushOrgEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_void_p]
        gdi32.StretchBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, wintypes.HDC,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, wintypes.DWORD]
        gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT,
                                    wintypes.UINT, ctypes.c_void_p,
                                    ctypes.POINTER(_BITMAPINFO), wintypes.UINT]
    except Exception:
        softlog.log_exception("presence._proto", gap=60)
    _PROTO_READY = True

TOPIC_RULES = (
    (("监理", "图纸", "cad", "施工", "工程", "标段", "三峡"),
     ("又在看工程资料呀，眼睛累不累？", "图纸又翻开了，我陪你慢慢看。",
      "这段工程资料看着挺费眼，歇一下再读？", "工程上的事我不懂，但我在旁边。",
      "图纸摊开啦，我先不吵你。", "这一页慢慢核对，我等你。", "眼睛离图纸远一点呀。",
      "这页图纸我陪你一页页看。", "工程资料看着就头大，先从一行开始。",
      "核对累了就把手放下歇会儿。", "施工的事我不懂，但你叫我我就在。")),
    (("会议", "纪要", "文档", "报告", "word", "wps", "excel"),
     ("在写东西呀，先喝口水吧。", "这段文字写了有一会儿了，手酸不酸？",
      "文档一页页翻过去，我安静陪着你。", "写累了就抬头看看我，歇两分钟。",
      "写文档的时候最容易忘了喝水。", "这一页写完就歇会儿吧。", "字斟句酌的，我等你。",
      "光标停在这儿好久了，卡住了吗？", "写不下去就先写一句，别硬撑。",
      "文档要学会分段，人也一样。", "眼睛和手腕都松一松。")),
    (("微信", "qq", "聊天", "消息", "邮件", "钉钉", "飞书"),
     ("在回消息呀，我等你。", "消息一条接一条，别急着全回完。",
      "回完这条就歇一下吧？", "你忙你的消息，我不吵你。",
      "先挑要紧的回，别全揽着。", "消息不会跑，慢慢来。", "回完记得让眼睛离开屏幕。",
      "回消息前先想一句最要紧的。", "别让红点牵着走，慢慢回。",
      "聊天也费神，回完这轮喝口水。", "有人找你不用秒回，先顾自己。")),
    (("vscode", "代码", "python", "程序", "终端", "github"),
     ("在写代码，我安静陪着你。", "代码跑起来了吗？我帮你盯着。",
      "又在改代码呀，眼睛离屏幕远一点。", "这一行行代码看得我眼花，你倒挺稳。",
      "报错别急，我陪你一起找。", "这段逻辑看着挺绕的。", "跑通了记得跟我说一声。",
      "这一行报错先看清再改。", "改代码前先存一下，稳一点。",
      "跑通了就奖励自己歇两分钟。", "盯着终端太久，看看远处。")),
    (("bilibili", "抖音", "视频", "youtube", "播放"),
     ("看视频呀，我也跟着看两眼。", "这个视频好看吗？分我一点快乐。",
      "看一会儿就起来走走呀。", "屏幕里的热闹，我陪你一起看。",
      "这一集好看吗？", "看完这集就起来走两步。", "别躺太久，腰会抗议。",
      "这一集看完就起来伸个懒腰。", "屏幕亮，房间暗，眼睛会累。",
      "好笑的地方分我一点。", "视频不会跑，先喝口水。")),
    (("游戏", "steam", "原神"),
     ("打游戏啦，赢了分我一点开心。", "这局稳不稳？我在后面给你加油。",
      "玩得正起劲呢，记得眨眨眼。", "输了也别气，我陪你再来一局。",
      "这一局打得漂亮。", "手速真快，我眼睛跟不上。", "输了也还有我。",
      "这一局别憋着，先活动一下手腕。", "赢了开心，输了也别往心里去。",
      "玩久了记得看看窗外。", "再打一局就歇会儿吧。")),
    (("浏览器", "搜索", "网页", "edge", "chrome", "百度"),
     ("在查东西？查到好玩的跟我说。", "网页开了一个又一个，找到想要的了吗？",
      "搜索框里敲了什么呀，我好奇。", "查资料别太久，脖子会酸。",
      "开了这么多页，找得过来吗？", "查到了就记一下，别一会儿又忘。", "网页看太久，眨眨眼。",
      "网页一个个关掉会清爽一点。", "查到的先记一句，别全靠脑子。",
      "搜索框里别敲太久，眼睛会花。", "找不到就先歇一下再想。")),
)


def _similar(a, b):
    import difflib
    a, b = str(a or "").strip(), str(b or "").strip()
    return bool(a and b) and difflib.SequenceMatcher(None, a, b).ratio() > 0.72


# 抓屏长边上限：OCR 最终按 max_width=900 识别，抓 4K 原图再缩放纯属浪费
MAX_CAPTURE_SIDE = 1280


def _capture_size(w, h, limit=MAX_CAPTURE_SIDE):
    """按长边等比缩小；本来就够小就原样返回，避免无谓的 StretchBlt。"""
    try:
        w, h = int(w), int(h)
        limit = int(limit)
    except Exception:
        return 1, 1
    if w <= 0 or h <= 0:
        return 1, 1
    m = max(w, h)
    if limit <= 0 or m <= limit:
        return w, h
    k = float(limit) / float(m)
    return max(1, int(round(w * k))), max(1, int(round(h * k)))


def _pick(cands, avoid):
    """从候选里挑一句最近没说过的；全说过就挑最不雷同的。"""
    cands = [c for c in cands if str(c).strip()]
    if not cands:
        return ""
    fresh = [c for c in cands if not any(_similar(c, a) for a in avoid)]
    if fresh:
        return random.choice(fresh)
    def score(c):
        return max([__import__("difflib").SequenceMatcher(None, str(c), str(a)).ratio()
                    for a in avoid] or [0])
    return min(cands, key=score)


def topic_reply(title, text, avoid=()):
    low = ((title or "") + " " + (text or "")[:800]).lower()
    for keys, lines in TOPIC_RULES:
        if any(k in low for k in keys):
            return _pick(lines, avoid)
    name = (title or "").strip()
    name = re.sub(r"\s*[-–—|]\s*(WPS Office|Microsoft|Google Chrome|Edge|"
                  r"Visual Studio Code|Notepad|记事本).*$", "", name,
                  flags=re.I).strip()
    name = name[:24]
    if name:
        return _pick([
            "在看「%s」呀，我在旁边。" % name,
            "你在忙「%s」，我陪你。" % name,
            "「%s」看完记得歇一下。" % name,
            "这个「%s」是什么呀？我跟着看看。" % name,
            "「%s」里有什么好玩的吗？" % name,
            "在「%s」忙呀，我安静待着。" % name,
            "「%s」看累了吧？" % name,
            "你在「%s」那边忙，我不催。" % name,
            "「%s」里的事慢慢做。" % name,
            "我把「%s」陪你看到底。" % name,
            "「%s」弄完叫我一声。" % name,
            "「%s」先做一小段就好。" % name,
        ], avoid)
    return _pick(["你忙你的，我在这儿。", "我看看你在做什么。", "我在旁边陪着。",
                  "我就在旁边，不打扰你。", "你专心做，我等你。",
                  "有我在，慢慢来。", "我在这儿，不催你。", "这一页看完了吗？",
                  "手指头歇一歇。", "屏幕暗一点会更舒服。", "脖子别往前伸。",
                  "喝口水再继续吧。", "今天不用一口气做完。", "我在旁边守着你。",
                  "忙完这阵就起来走走。", "眼睛离屏幕远一点。", "慢慢做，别赶。",
                  "先喘口气，我等你。"], avoid)


def _foreground():
    try:
        _proto()
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return None
        title_buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title_buf, 512)
        title = title_buf.value.strip()
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        cls = cls_buf.value.strip()
        if not title or cls in SKIP_CLASS:
            return None
        if PET_TITLE in title:
            return None
        low = title.lower()
        if any(k in low for k in SENSITIVE_TITLE):
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        w, h = rect.right - rect.left, rect.bottom - rect.top
        if w < 240 or h < 160:
            return None
        try:
            sw = int(ctypes.windll.user32.GetSystemMetrics(0))
            sh = int(ctypes.windll.user32.GetSystemMetrics(1))
            full = w >= sw - 8 and h >= sh - 8
        except Exception:
            full = False
        return {"hwnd": hwnd, "title": title, "class": cls,
                "bbox": (rect.left, rect.top, rect.right, rect.bottom),
                "w": w, "h": h, "fullscreen": full}
    except Exception:
        return None


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def _capture(info):
    """用 PrintWindow 直接抓目标窗口内容，不抓屏幕，不会带进桌宠/其他窗口。

    先把窗口画到原尺寸内存位图（PrintWindow 只认窗口尺寸），再 StretchBlt 缩到
    长边 1280，最后只读缩小后的像素。这样 4K 窗口的 DIB 缓冲从 33MB 降到 5MB，
    交给 OCR 的 PNG 也小一个量级。
    """
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    _proto()
    hwnd = info["hwnd"]
    w, h = int(info["w"]), int(info["h"])
    if w <= 0 or h <= 0 or w * h > 9000000:
        return None
    tw, th = _capture_size(w, h)
    hdc = user32.GetWindowDC(hwnd)
    if not hdc:
        return None
    memdc = None
    bmp = None
    sdc = None
    sbmp = None
    old_main = None
    old_small = None
    try:
        memdc = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
        old_main = gdi32.SelectObject(memdc, bmp)
        if not user32.PrintWindow(hwnd, memdc, 2):
            return None
        read_dc, read_bmp = memdc, bmp
        if (tw, th) != (w, h):
            sdc = gdi32.CreateCompatibleDC(hdc)
            sbmp = gdi32.CreateCompatibleBitmap(hdc, tw, th)
            old_small = gdi32.SelectObject(sdc, sbmp)
            gdi32.SetStretchBltMode(sdc, 4)          # HALFTONE，缩字更清楚
            gdi32.SetBrushOrgEx(sdc, 0, 0, None)
            if gdi32.StretchBlt(sdc, 0, 0, tw, th, memdc, 0, 0, w, h, 0x00CC0020):
                read_dc, read_bmp, w, h = sdc, sbmp, tw, th
            else:                                    # 缩放失败就退回原图，宁慢不丢
                if old_small:
                    gdi32.SelectObject(sdc, old_small)
                    old_small = None
                gdi32.DeleteObject(sbmp)
                gdi32.DeleteDC(sdc)
                sdc = sbmp = None
        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(read_dc, read_bmp, 0, h, buf, ctypes.byref(bmi), 0):
            return None
        from PIL import Image
        return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, -1).copy()
    except Exception as exc:
        softlog.log_exception("presence.capture", exc)
        return None
    finally:
        try:
            if sdc:
                if old_small:
                    gdi32.SelectObject(sdc, old_small)
                if sbmp:
                    gdi32.DeleteObject(sbmp)
                gdi32.DeleteDC(sdc)
            if memdc:
                if old_main:
                    gdi32.SelectObject(memdc, old_main)
                if bmp:
                    gdi32.DeleteObject(bmp)
                gdi32.DeleteDC(memdc)
            user32.ReleaseDC(hwnd, hdc)
        except Exception:
            softlog.log_exception('presence._capture@251', gap=60)
            pass


def _user_busy(ms=2000):
    """两秒内有键鼠输入就当作用户正在操作，这次 OCR 先跳过。"""
    try:
        li = wintypes.LASTINPUTINFO()
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return False
        idle = int(ctypes.windll.kernel32.GetTickCount()) - int(li.dwTime)
        return 0 <= idle < int(ms)
    except Exception:
        return False


def _fullscreen(info):
    """前台窗口几乎铺满主屏（游戏/全屏视频）时跳过，省得抢帧。"""
    try:
        if info.get("fullscreen"):
            return True
    except Exception:
        return False
    return False


class PresenceWorker(QThread):
    """后台线程：盯前台窗口，换窗或到间隔时做一次 OCR。"""

    context = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, interval=90, parent=None):
        super().__init__(parent)
        self.interval = max(30, int(interval))
        self._stop = False

    def stop(self, wait_ms=0, force=False):
        """请求停止；默认不阻塞 UI，退出时可传 wait_ms/force 做最终收尾。"""
        self._stop = True
        if wait_ms:
            try:
                self.wait(int(wait_ms))
            except Exception:
                softlog.log_exception('presence.PresenceWorker.stop@294', gap=60)
                pass
        if force and self.isRunning():
            try:
                self.terminate()
                self.wait(1000)
            except Exception:
                softlog.log_exception('presence.PresenceWorker.stop@300', gap=60)
                pass
        return self.isRunning()

    def _read(self, info):
        # 界面上正开着密码框/UAC/锁屏时一张都不抓：标题过滤靠不住，
        # 浏览器登录页的标题常常是"账户中心"，只能在控件层面判断。
        try:
            import privacy_guard
            if privacy_guard.check()[0]:
                return "", ""
        except Exception:
            _ = None          # 隐私模块坏了也不能让观察器停摆
        try:
            img = _capture(info)
            if img is None:
                return "", ""
            sig = ""
            try:
                small = img.convert("L").resize((32, 18))
                sig = hash(small.tobytes())
            except Exception:
                sig = ""
            import ocr_bridge
            items = ocr_bridge.read_image(img, max_width=900, timeout=30)
            lines = []
            for it in items:
                try:
                    txt = str(it.get("text") or "").strip()
                    score = float(it.get("score") or 0)
                except Exception:
                    continue
                if score < 0.55 or len(txt) < 2:
                    continue
                if txt not in lines:
                    lines.append(txt)
            return " ".join(lines)[:1200], sig
        except Exception:
            # 抓屏/OCR 失败此前完全静默；按 60 秒节流记一笔，排查“为什么今天没反应”。
            softlog.log_exception("presence.PresenceWorker._read", gap=60)
            return "", ""

    def _interval_for(self, title):
        """按配置的基础间隔采样；视频/游戏再多等一会儿，避免抢帧。"""
        low = (title or "").lower()
        base = max(30, int(self.interval))
        if any(k in low for k in ("bilibili", "youtube", "抖音", "视频", "播放",
                                 "steam", "游戏", "原神", "电影", "全屏")):
            return max(base, 300)
        return base

    def run(self):
        last_hwnd = 0
        stable_at = 0.0
        last_ocr = 0.0
        last_sig = None
        force = False
        while not self._stop:
            info = _foreground()
            now = time.time()
            if not info:
                last_hwnd = 0
                self.msleep(1800)
                continue
            if info["hwnd"] != last_hwnd:
                last_hwnd = info["hwnd"]
                stable_at = now + 3.0
                force = (last_ocr == 0 or now - last_ocr > 20)
                last_sig = None
            interval = self._interval_for(info.get("title", ""))
            checked = False
            if now >= stable_at and (force or now - last_ocr >= interval):
                checked = True
                # 正在用键盘/鼠标（比如打字）或前台是全屏游戏/视频时不抢 CPU
                if _user_busy() or _fullscreen(info):
                    self.msleep(2000)
                    continue
                text, sig = self._read(info)
                last_ocr = time.time()
                force = False
                if sig and sig == last_sig:
                    continue          # 画面没变，省掉一次推理和一句重复话
                last_sig = sig or last_sig
                if text:
                    self.context.emit({
                        "title": info["title"],
                        "text": text,
                        "at": last_ocr,
                        "w": info["w"],
                        "h": info["h"],
                    })
            # 刚做过识别就快点看下一屏；没到点的时间段 5 秒醒一次足够
            # （识别周期本身是 90~120 秒，2 秒一醒纯属白耗 CPU）。
            self.msleep(2000 if checked else 5000)
