# -*- coding: utf-8 -*-
"""小羽桌宠 · 键鼠录制 / 回放

录制：全局低级键鼠钩子，F10 结束；记录点击、滚轮、拖动路径和按键。
回放：SetCursorPos + mouse_event + keybd_event，按原时间间隔重放。
脚本：%APPDATA%\\XiaoyuPet\\macros\\<名字>.json，可命名、可手改。
"""
import json
import os
import re
import softlog
import time

from PyQt5.QtCore import QThread, pyqtSignal

# ---- Win32 常量
WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C
VK_F10 = 0x79
VK_F12 = 0x7B

# 虚拟桌面（所有显示器拼起来的矩形），用 Win32 的物理像素坐标，
# 和低级键鼠钩子、SetCursorPos 用的是同一套坐标。
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

_TRIGGER_WORDS = ("运行", "执行", "回放", "播放", "跑一遍", "跑一下",
                  "帮我做", "帮我跑", "来做", "用")

# 钩子回调在录到 3 万条后主动收尾：再录下去内存和 JSON 都会失控，
# 一段正常宏脚本远用不到这么多事件。
MAX_EVENTS = 30000


def _win():
    import ctypes
    from ctypes import wintypes

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("vkCode", ctypes.c_uint32), ("scanCode", ctypes.c_uint32),
                    ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("pt", POINT), ("mouseData", ctypes.c_uint32),
                    ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                    ("dwExtraInfo", ctypes.c_size_t)]

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_uint32]
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                      ctypes.c_uint, ctypes.c_void_p]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    user32.UnhookWindowsHookEx.restype = ctypes.c_int
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), ctypes.c_void_p,
                                   ctypes.c_uint, ctypes.c_uint]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = ctypes.c_int
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.PostThreadMessageW.argtypes = [ctypes.c_uint, ctypes.c_uint,
                                          ctypes.c_size_t, ctypes.c_size_t]
    user32.PostThreadMessageW.restype = ctypes.c_int
    return ctypes, wintypes, user32, kernel32, POINT, KBDLLHOOKSTRUCT, MSLLHOOKSTRUCT


class MacroRecorder(QThread):
    """全局录制线程。done 返回事件列表；F10 强制结束且不记录 F10。"""

    done = pyqtSignal(object)
    state = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._events = []
        self._stop = False
        self._t0 = 0.0
        self._tid = 0
        self._kb_hook = None
        self._ms_hook = None
        self._kb_cb = None
        self._ms_cb = None
        self._last_move = 0.0
        self._last_pos = None

    # ---- 公共入口
    def stop(self):
        self._request_stop()

    def _request_stop(self):
        self._stop = True
        if self._tid:
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(int(self._tid), 0x0012, 0, 0)
            except Exception:
                softlog.log_exception('macros.MacroRecorder._request_stop@121', gap=60)
                pass

    def trim_tail(self, ms=450):
        """菜单点“结束”时，把点菜单这一下从脚本尾巴里剪掉。"""
        if not self._events:
            return
        cut = self._events[-1].get("t", 0) - int(ms)
        while self._events and self._events[-1].get("t", 0) > cut:
            self._events.pop()

    def events(self):
        return list(self._events)

    # ---- 内部
    def _add(self, ev):
        if self._stop:
            return
        if len(self._events) >= MAX_EVENTS:
            self.state.emit("limit")
            self._request_stop()
            return
        self._events.append(ev)

    def _ts(self):
        return int((time.time() - self._t0) * 1000)

    def _key_proc(self, n_code, w_param, l_param):
        ctypes = self._ctypes
        try:
            if n_code < 0:
                return self._user32.CallNextHookEx(None, n_code, w_param, l_param)
            kb = ctypes.cast(l_param, ctypes.POINTER(self._KBD)).contents
            vk = int(kb.vkCode)
            if vk == VK_F10:
                # 吞掉 F10，避免被别的程序接走；只认按下，抬起不再录
                if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    self._stop = True
                    if self._tid:
                        self._user32.PostThreadMessageW(int(self._tid), 0x0012, 0, 0)
                return 1
            if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                self._add({"t": self._ts(), "type": "key_down", "vk": vk,
                           "scan": int(kb.scanCode), "ext": int(kb.flags) & 1})
            elif w_param in (WM_KEYUP, WM_SYSKEYUP):
                self._add({"t": self._ts(), "type": "key_up", "vk": vk,
                           "scan": int(kb.scanCode), "ext": int(kb.flags) & 1})
            return self._user32.CallNextHookEx(None, n_code, w_param, l_param)
        except Exception:
            return 1

    def _mouse_proc(self, n_code, w_param, l_param):
        ctypes = self._ctypes
        try:
            if n_code < 0:
                return self._user32.CallNextHookEx(None, n_code, w_param, l_param)
            ms = ctypes.cast(l_param, ctypes.POINTER(self._MS)).contents
            x, y = int(ms.pt.x), int(ms.pt.y)
            if w_param == WM_MOUSEMOVE:
                now = time.time()
                if now - self._last_move >= 0.05:
                    pos = (x, y)
                    if self._last_pos is None or abs(x - self._last_pos[0]) + abs(y - self._last_pos[1]) >= 2:
                        self._last_move = now
                        self._last_pos = pos
                        self._add({"t": self._ts(), "type": "mouse_move", "x": x, "y": y})
                return self._user32.CallNextHookEx(None, n_code, w_param, l_param)
            button = {WM_LBUTTONDOWN: "left", WM_LBUTTONUP: "left",
                      WM_RBUTTONDOWN: "right", WM_RBUTTONUP: "right",
                      WM_MBUTTONDOWN: "middle", WM_MBUTTONUP: "middle"}.get(w_param)
            if button:
                kind = "mouse_down" if w_param in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN) else "mouse_up"
                self._add({"t": self._ts(), "type": kind, "button": button, "x": x, "y": y})
            elif w_param in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                which = (int(ms.mouseData) >> 16) & 0xFFFF
                kind = "mouse_down" if w_param == WM_XBUTTONDOWN else "mouse_up"
                self._add({"t": self._ts(), "type": kind,
                           "button": "x1" if which == 1 else "x2", "x": x, "y": y})
            elif w_param == WM_MOUSEWHEEL:
                delta = ctypes.c_short((int(ms.mouseData) >> 16) & 0xFFFF).value
                self._add({"t": self._ts(), "type": "wheel", "delta": int(delta), "x": x, "y": y})
            return self._user32.CallNextHookEx(None, n_code, w_param, l_param)
        except Exception:
            return 1

    def run(self):
        (_ctypes, _wintypes, user32, kernel32, _POINT, _KBD, _MS) = _win()
        self._ctypes, self._user32, self._KBD, self._MS = _ctypes, user32, _KBD, _MS
        self._events = []
        self._stop = False
        self._t0 = time.time()
        self._last_move = 0.0
        self._last_pos = None
        self._tid = int(kernel32.GetCurrentThreadId())
        self.state.emit("recording")
        try:
            kb_proc = _ctypes.WINFUNCTYPE(_ctypes.c_ssize_t, _ctypes.c_int,
                                          _ctypes.c_uint, _ctypes.c_void_p)
            self._kb_cb = kb_proc(self._key_proc)
            self._ms_cb = kb_proc(self._mouse_proc)
            self._kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_cb, None, 0)
            self._ms_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_cb, None, 0)
            msg = _wintypes.MSG()
            while not self._stop:
                r = user32.GetMessageW(_ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(_ctypes.byref(msg))
                user32.DispatchMessageW(_ctypes.byref(msg))
        except Exception:
            softlog.log_exception('macros.MacroRecorder.run@230', gap=60)
            pass
        finally:
            try:
                if self._kb_hook:
                    user32.UnhookWindowsHookEx(self._kb_hook)
                if self._ms_hook:
                    user32.UnhookWindowsHookEx(self._ms_hook)
            except Exception:
                softlog.log_exception('macros.MacroRecorder.run@238', gap=60)
                pass
            self._kb_hook = self._ms_hook = None
            self._tid = 0
            self.state.emit("stopped")
            self.done.emit(list(self._events))


def virtual_screen_rect():
    """当前虚拟桌面的 [left, top, width, height]，读不到时返回 0。"""
    try:
        import ctypes
        gsm = ctypes.windll.user32.GetSystemMetrics
        return [int(gsm(SM_XVIRTUALSCREEN)), int(gsm(SM_YVIRTUALSCREEN)),
                int(gsm(SM_CXVIRTUALSCREEN)), int(gsm(SM_CYVIRTUALSCREEN))]
    except Exception:
        return [0, 0, 0, 0]


def map_point(x, y, recorded, current):
    """把录制时的虚拟桌面坐标映射到当前虚拟桌面。

    旧脚本没有 desktop 信息时，调用方继续走 scale_point；这里只处理
    有完整 [left, top, width, height] 的情况，包含副屏负坐标。
    """
    try:
        x, y = int(x), int(y)
        if not recorded or not current or len(recorded) < 4 or len(current) < 4:
            return x, y
        rx, ry, rw, rh = [int(v) for v in recorded[:4]]
        cx, cy, cw, ch = [int(v) for v in current[:4]]
        if rw <= 0 or rh <= 0 or cw <= 0 or ch <= 0:
            return x, y
        return (cx + int(round((x - rx) * cw / float(rw))),
                cy + int(round((y - ry) * ch / float(rh))))
    except Exception:
        try:
            return int(x), int(y)
        except Exception:
            return 0, 0


def scale_point(x, y, recorded, current):
    """把录制时的坐标按主屏比例换算到现在；跨屏负坐标保持原样。"""
    try:
        x, y = int(x), int(y)
        if not recorded or not current:
            return x, y
        rw, rh = int(recorded[0]), int(recorded[1])
        cw, ch = int(current[0]), int(current[1])
        if rw <= 0 or rh <= 0 or (rw, rh) == (cw, ch):
            return x, y
        if x < 0 or y < 0:          # 副屏坐标是虚拟桌面绝对值，按比例缩会跑偏
            return x, y
        return int(round(x * cw / float(rw))), int(round(y * ch / float(rh)))
    except Exception:
        try:
            return int(x), int(y)
        except Exception:
            return 0, 0


class MacroPlayer(QThread):
    """按原时间间隔回放。done(ok, 说明)。"""

    done = pyqtSignal(bool, str)

    _TYPES = ("mouse_move", "wheel", "mouse_down", "mouse_up", "key_down", "key_up")

    @classmethod
    def _clean_events(cls, events):
        """回放前洗一遍脚本：坏事件直接丢掉，别跑到一半才抛异常半途而废。"""
        out = []
        for ev in events or ():
            if not isinstance(ev, dict):
                continue
            typ = ev.get("type")
            if typ not in cls._TYPES:
                continue
            item = dict(ev)
            try:
                item["t"] = max(0, int(float(ev.get("t", 0) or 0)))
            except Exception:
                item["t"] = 0
            for key in ("x", "y"):
                try:
                    item[key] = int(float(ev.get(key, 0) or 0))
                except Exception:
                    item[key] = 0
            if typ == "wheel":
                try:
                    item["delta"] = int(float(ev.get("delta", 0) or 0))
                except Exception:
                    item["delta"] = 0
            if typ in ("key_down", "key_up"):
                try:
                    vk = int(ev.get("vk", 0) or 0)
                except Exception:
                    continue
                if not 0 < vk < 256:
                    continue
                item["vk"] = vk
            if typ in ("mouse_down", "mouse_up"):
                if ev.get("button") not in ("left", "right", "middle", "x1", "x2"):
                    continue
            out.append(item)
        out.sort(key=lambda e: e.get("t", 0))
        return out

    def __init__(self, events, screen=(1920, 1080), record_screen=None,
                 record_desktop=None, current_desktop=None):
        super().__init__()
        self.events = self._clean_events(events)
        self.screen = screen
        self.record_screen = record_screen
        self.record_desktop = record_desktop
        self.current_desktop = current_desktop
        self._stop = False
        self._held_keys = set()
        self._held_buttons = set()
        self._user32 = None
        self._hotkey_at = 0.0
        self._stopped_by_hotkey = False

    def stop(self):
        self._stop = True

    def _hotkey_stop(self):
        """回放期间按 F12 急停；不用注册全局热键，轮询按键状态即可。"""
        if self._user32 is None:
            return self._stop
        now = time.time()
        if now - self._hotkey_at < 0.05:
            return self._stop
        self._hotkey_at = now
        try:
            if int(self._user32.GetAsyncKeyState(VK_F12)) & 0x8000:
                self._stop = True
                self._stopped_by_hotkey = True
        except Exception:
            pass
        return self._stop

    def _stop_message(self):
        return "已按 F12 停止" if self._stopped_by_hotkey else "已停止"

    def _release_held(self, user32):
        """停止/异常退出时把还按着的键和鼠标键放掉，避免系统里留下“粘键”。"""
        for b in list(self._held_buttons):
            if not b:
                continue
            if b == "left":
                user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            elif b == "right":
                user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
            elif b == "middle":
                user32.mouse_event(MOUSEEVENTF_MIDDLEUP, 0, 0, 0, 0)
            else:
                user32.mouse_event(MOUSEEVENTF_XUP, 0, 0,
                                   1 if b == "x1" else 2, 0)
        self._held_buttons.clear()
        for vk in list(self._held_keys):
            user32.keybd_event(int(vk), 0, KEYEVENTF_KEYUP, 0)
        self._held_keys.clear()

    def _sleep_until(self, t_ms):
        end = time.time() + max(0.0, (t_ms - self._done_ms) / 1000.0)
        while not self._stop:
            self._hotkey_stop()
            left = end - time.time()
            if left <= 0:
                break
            # 20ms 一步等于每秒醒 50 次；F12 检查本身也有 50ms 节流，50ms 一步够用，
            # 长等待（几秒的停顿）能少一半以上的唤醒。
            time.sleep(min(0.05, left))

    def run(self):
        import ctypes
        user32 = ctypes.windll.user32
        # 显式声明签名，64 位下不靠 ctypes 默认 int 猜测，避免参数被截断。
        user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user32.SetCursorPos.restype = ctypes.c_int
        user32.mouse_event.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
                                       ctypes.c_uint, ctypes.c_size_t]
        user32.mouse_event.restype = None
        user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte,
                                       ctypes.c_uint, ctypes.c_size_t]
        user32.keybd_event.restype = None
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        self._user32 = user32
        self._done_ms = 0
        ok = True
        msg = "跑完了"
        try:
            for ev in self.events:
                self._hotkey_stop()
                if self._stop:
                    ok, msg = False, self._stop_message()
                    break
                self._sleep_until(int(ev.get("t", 0)))
                if self._stop:          # 等待期间被停止，不能再补放当前事件
                    ok, msg = False, self._stop_message()
                    break
                self._done_ms = int(ev.get("t", 0))
                typ = ev.get("type")
                if self.record_desktop and self.current_desktop:
                    x, y = map_point(ev.get("x", 0), ev.get("y", 0),
                                     self.record_desktop, self.current_desktop)
                else:
                    x, y = scale_point(ev.get("x", 0), ev.get("y", 0),
                                       self.record_screen, self.screen)
                if typ == "mouse_move":
                    user32.SetCursorPos(x, y)
                elif typ == "wheel":
                    user32.SetCursorPos(x, y)
                    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0,
                                       int(ev.get("delta", 0)), 0)
                elif typ in ("mouse_down", "mouse_up"):
                    user32.SetCursorPos(x, y)
                    b = ev.get("button")
                    down = typ == "mouse_down"
                    if down:
                        self._held_buttons.add(b)
                    else:
                        self._held_buttons.discard(b)
                    if b == "left":
                        flag = MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP
                    elif b == "right":
                        flag = MOUSEEVENTF_RIGHTDOWN if down else MOUSEEVENTF_RIGHTUP
                    elif b == "middle":
                        flag = MOUSEEVENTF_MIDDLEDOWN if down else MOUSEEVENTF_MIDDLEUP
                    else:
                        flag = MOUSEEVENTF_XDOWN if down else MOUSEEVENTF_XUP
                        user32.mouse_event(flag, 0, 0,
                                           1 if b == "x1" else 2, 0)
                        continue
                    user32.mouse_event(flag, 0, 0, 0, 0)
                elif typ in ("key_down", "key_up"):
                    vk = int(ev.get("vk", 0))
                    if typ == "key_down":
                        self._held_keys.add(vk)
                    else:
                        self._held_keys.discard(vk)
                    flags = 0
                    if int(ev.get("ext", 0)):
                        flags |= KEYEVENTF_EXTENDEDKEY
                    if typ == "key_up":
                        flags |= KEYEVENTF_KEYUP
                    user32.keybd_event(vk, int(ev.get("scan", 0)), flags, 0)
        except Exception as e:
            ok, msg = False, "回放出错：%s" % type(e).__name__
            self._stop = True
        finally:
            try:
                self._release_held(user32)
            except Exception:
                pass
        if self._stop and msg == "跑完了":
            ok, msg = False, self._stop_message()
        self.done.emit(ok, msg)


class MacroStore:
    """脚本目录：%APPDATA%\\XiaoyuPet\\macros\\*.json"""

    def __init__(self, root):
        self.root = root
        os.makedirs(root, exist_ok=True)

    _RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                 *(f"lpt{i}" for i in range(1, 10))}

    def _safe_name(self, name):
        name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (name or "").strip())
        # Windows 不接受结尾的点和空格；CON/NUL 这类设备名会直接写不进去
        name = name.strip(" .")[:60] or "未命名操作"
        if name.lower() in self._RESERVED:
            name = "_" + name
        return name

    def path(self, name):
        return os.path.join(self.root, self._safe_name(name) + ".json")

    def names(self):
        try:
            files = [f[:-5] for f in os.listdir(self.root) if f.lower().endswith(".json")]
        except Exception:
            return []

        def _mtime(name):
            try:
                return os.path.getmtime(self.path(name))
            except OSError:
                return 0.0          # 文件刚好被删/改名时不至于让整次枚举失败

        return sorted(files, key=_mtime, reverse=True)

    def exists(self, name):
        return os.path.exists(self.path(name))

    def _write_data(self, name, data):
        name = self._safe_name(name)
        data = dict(data or {})
        data["name"] = name
        p = self.path(name)
        tmp = p + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)       # 原子替换，进程被收掉也不会留半截 JSON
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            raise
        return name

    def _read_data(self, name):
        with open(self.path(name), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("脚本格式不是对象")
        events = data.get("events") or []
        if not isinstance(events, list):
            raise ValueError("脚本事件不是列表")
        return data

    def save(self, name, events, screen=(0, 0), desktop=None):
        name = self._safe_name(name)

        def _int2(seq):
            try:
                return [int(seq[0]), int(seq[1])]
            except Exception:
                return [0, 0]

        if desktop and len(desktop) >= 4:
            try:
                desktop = [int(v) for v in desktop[:4]]
            except Exception:
                desktop = [0, 0, 0, 0]
        else:
            desktop = [0, 0, 0, 0]
        data = {"name": name, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "screen": _int2(screen or (0, 0)),
                "desktop": desktop,
                "events": list(events)}
        return self._write_data(name, data)

    def load_meta(self, name):
        """返回 (名字, 事件, 录制屏幕, 录制虚拟桌面)。"""
        try:
            data = self._read_data(name)
            events = data.get("events") or []
            screen = data.get("screen") or [0, 0]
            desktop = data.get("desktop") or [0, 0, 0, 0]
            try:
                screen = [int(screen[0]), int(screen[1])]
            except Exception:
                screen = [0, 0]
            try:
                desktop = [int(desktop[0]), int(desktop[1]),
                           int(desktop[2]), int(desktop[3])]
            except Exception:
                desktop = [0, 0, 0, 0]
            return data.get("name") or self._safe_name(name), events, screen, desktop
        except Exception:
            return None, [], [0, 0], [0, 0, 0, 0]

    def load(self, name):
        """兼容旧调用：只返回前三个字段。"""
        real, events, screen, _desktop = self.load_meta(name)
        return real, events, screen

    def rename(self, old, new):
        old = self._safe_name(old)
        new = self._safe_name(new)
        if old == new:
            return new
        if self.exists(new):
            raise FileExistsError(new)
        data = self._read_data(old)
        data["name"] = new
        self._write_data(new, data)
        os.remove(self.path(old))
        return new

    def copy(self, old, new):
        old = self._safe_name(old)
        new = self._safe_name(new)
        if self.exists(new):
            raise FileExistsError(new)
        data = self._read_data(old)
        data["name"] = new
        data["created"] = time.strftime("%Y-%m-%d %H:%M:%S")
        return self._write_data(new, data)

    def delete(self, name):
        p = self.path(name)
        if not os.path.exists(p):
            return False
        os.remove(p)
        return True

    def export_to(self, name, dest):
        src = self.path(name)
        if os.path.abspath(src) == os.path.abspath(dest):
            return dest
        with open(src, "rb") as f:
            payload = f.read()
        with open(dest, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        return dest

    def import_from(self, src):
        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("脚本格式不是对象")
        events = data.get("events")
        if not isinstance(events, list) or not events:
            raise ValueError("脚本没有可回放的事件")
        if len(events) > MAX_EVENTS:
            raise ValueError("事件数超过上限")
        name = data.get("name") or os.path.splitext(os.path.basename(src))[0]
        name = self._safe_name(name)
        if self.exists(name):
            raise FileExistsError(name)
        data["name"] = name
        return self._write_data(name, data)

    def match(self, text):
        """聊天里认出脚本名：完全同名，或“运行/回放/用 + 名字”。"""
        text = (text or "").strip()
        if not text:
            return None
        names = self.names()
        # 名字可能带空格/标点，先做一次宽松比较
        norm = re.sub(r"[\s，。！？、,.!?]+", "", text)
        for name in names:
            if norm == re.sub(r"[\s，。！？、,.!?]+", "", name):
                return name
        for name in names:
            if name and name in text and any(w in text for w in _TRIGGER_WORDS):
                return name
        return None
