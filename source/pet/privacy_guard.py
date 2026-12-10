# -*- coding: utf-8 -*-
"""密码输入场所识别：判断"此刻屏幕上有没有不该看的东西"。

对外只有 `check()` 一个入口，返回 (是否涉密, 原因)。纯本地读数，不碰键盘内容，
不认得的字一个都不记。三层判断，从便宜到贵：

1. 窗口类：UAC 凭据框（CredentialUIBroker）、锁屏（LockApp）。
2. 焦点控件：GetGUIThreadInfo 取前台线程的 hwndFocus，跨进程也能拿到。
   - 样式位 GWL_STYLE & ES_PASSWORD
   - 密码字符 EM_GETPASSWORDCHAR（WinForms / 老式控件走这条，不设样式位）
   命中任一即为密码框；焦点是普通 Edit 则明确判"不是"，这一层结论够硬。
3. UI Automation：浏览器、Electron、WPF 的输入框不在 Win32 层，
   只能问 UIA 焦点元素的 IsPassword。跨进程调用十几毫秒，
   所以：只在"自定义界面家族"的窗口里问、只在用户近 4 秒内有键鼠输入时问、
   结果缓存 1.2 秒。人不在电脑前时整个第三层是零开销。
"""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

user32 = ctypes.windll.user32

GWL_STYLE = -16
ES_PASSWORD = 0x0020
EM_GETPASSWORDCHAR = 0x00D2

# 系统级"正在要密码"的窗口类：UAC 提权框、锁屏界面
SECRET_CLASSES = {
    "CredentialUIBroker": "系统凭据窗口",
    "LockApp": "锁屏界面",
    "LogonUI": "登录界面",
}

# 这些窗口自绘界面，输入框信息只在 UIA 里，必须再问一层
CUSTOM_UI_HINT = (
    "Chrome_WidgetWin", "MozillaWindowClass", "Cef", "Electron",
    "ApplicationFrameWindow", "WinUIDesktopWin32WindowClass",
    "HwndWrapper", "Qt5QWindowIcon", "SunAwtFrame", "WindowsForms10",
)

_UIA_TTL = 1.2
_UIA_PID = 30019          # UIA_IsPasswordPropertyId

_state = {
    "secret": False,
    "reason": "",
    "uia_at": 0.0,
    "uia_key": None,
    "uia_secret": False,
    "uia_reason": "",
}
_lock = threading.Lock()
_uia_thread = None


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def _text_of(hwnd, kind):
    buf = ctypes.create_unicode_buffer(512)
    if kind == "class":
        user32.GetClassNameW(hwnd, buf, 512)
    else:
        user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value.strip()


def foreground():
    """(hwnd, 类名, 标题)；拿不到就 (0, "", "")。"""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return 0, "", ""
        return hwnd, _text_of(hwnd, "class"), _text_of(hwnd, "title")
    except Exception:
        return 0, "", ""


def _focused_child(hwnd):
    """前台窗口里当前拿焦点的那个控件（跨进程也能取，GetFocus 不行）。"""
    try:
        tid = user32.GetWindowThreadProcessId(hwnd, None)
        if not tid:
            return 0
        gti = GUITHREADINFO()
        gti.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not user32.GetGUIThreadInfo(tid, ctypes.byref(gti)):
            return 0
        return int(gti.hwndFocus or 0)
    except Exception:
        return 0


def _is_password_edit(hwnd):
    try:
        if int(user32.GetWindowLongW(hwnd, GWL_STYLE)) & ES_PASSWORD:
            return True
    except Exception:
        return False
    return False


def _password_char(hwnd):
    """EM_GETPASSWORDCHAR：设了密码字符（●）就返回非 0，WinForms 靠这个。"""
    try:
        return bool(user32.SendMessageW(hwnd, EM_GETPASSWORDCHAR, 0, 0))
    except Exception:
        return False


def _user_active(within_ms=4000):
    """用户最近有没有动过键鼠：没有就不做 UIA（输密码必然伴随按键）。"""
    try:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return True
        tick = ctypes.windll.kernel32.GetTickCount()
        return (int(tick) - int(info.dwTime)) <= within_ms
    except Exception:
        return True


def _fast(hwnd, cls, title):
    """返回 ("yes"|"no"|"maybe", 原因)。"""
    if cls in SECRET_CLASSES:
        return "yes", SECRET_CLASSES[cls]
    focus = _focused_child(hwnd)
    if focus:
        fcls = _text_of(focus, "class")
        if _is_password_edit(focus) or _password_char(focus):
            return "yes", "密码输入框"
        # 原生 / WinForms 的 Edit 没设密码字符：这一层可以明确说"不是密码"
        if "Edit" in fcls or "EDIT" in fcls:
            return "no", ""
    if any(k in cls for k in CUSTOM_UI_HINT):
        return "maybe", ""
    low = (cls or "").lower()
    if "login" in low or "lock" in low:
        return "maybe", ""
    return "no", ""


def _uia_probe():
    """问 UI Automation：焦点元素是不是密码框。只在后台线程里调用。"""
    try:
        import uiautomation as auto
        ctrl = auto.GetFocusedControl()
        if ctrl is None:
            return False, ""
        try:
            if bool(ctrl.GetPropertyValue(_UIA_PID)):
                return True, "密码输入框"
        except Exception:
            _ = None
        try:
            if bool(getattr(ctrl, "IsPassword", False)):
                return True, "密码输入框"
        except Exception:
            _ = None
        return False, ""
    except Exception:
        return False, ""


def _kick_uia(key):
    """后台刷新一次 UIA 结论；同一个 key 在 TTL 内不重复排。"""
    global _uia_thread
    with _lock:
        if _uia_thread is not None and _uia_thread.is_alive():
            return
        if _state["uia_key"] == key and time.time() - _state["uia_at"] < _UIA_TTL:
            return
        _uia_thread = threading.Thread(target=_uia_worker, args=(key,), daemon=True)
        _uia_thread.start()


def _uia_worker(key):
    secret, reason = _uia_probe()
    with _lock:
        _state["uia_secret"] = secret
        _state["uia_reason"] = reason
        _state["uia_key"] = key
        _state["uia_at"] = time.time()


def check():
    """(涉密?, 原因)。永远不抛异常；拿不准时按上一次 UIA 结论走。"""
    hwnd, cls, title = foreground()
    if not hwnd:
        return False, ""
    try:
        verdict, reason = _fast(hwnd, cls, title)
    except Exception:
        verdict, reason = "maybe", ""
    if verdict == "yes":
        with _lock:
            _state["secret"], _state["reason"] = True, reason
        return True, reason
    if verdict == "no":
        with _lock:
            _state["secret"], _state["reason"] = False, ""
        return False, ""
    key = (hwnd, _focused_child(hwnd))
    if _user_active(4000):
        _kick_uia(key)
    with _lock:
        fresh = _state["uia_key"] == key and time.time() - _state["uia_at"] < _UIA_TTL * 2
        secret = bool(_state["uia_secret"]) if fresh else False
        reason = _state["uia_reason"] if fresh else ""
        _state["secret"], _state["reason"] = secret, reason
    return secret, reason


def reset_cache():
    """窗口销毁 / 测试用：清掉缓存，下次重新问。"""
    with _lock:
        _state.update({"secret": False, "reason": "", "uia_at": 0.0,
                       "uia_key": None, "uia_secret": False, "uia_reason": ""})