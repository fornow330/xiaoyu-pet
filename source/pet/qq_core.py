# -*- coding: utf-8 -*-
"""QQ / 微信窗口辅助与 QQ 空间接口：找窗口、切前台、粘贴、存登录态、发说说。

从 main.py 拆出；QQ 候选路径、配置、数据目录和日志/日记由 build(globals()) 注入。
只做本机辅助，不接管账号、不自动登录、不群发。
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import re
import subprocess
import time

from PyQt5 import QtCore
from PyQt5.QtWidgets import QApplication

import softlog


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


QZONE_SESSION_PATH = ""
def qq_path_from_process():
    """从正在运行的 QQ.exe 进程里取路径，应付注册表和候选目录都没有的情况。"""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        TH32CS_SNAPPROCESS = 0x2

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", ctypes.c_ulong),
                        ("cntUsage", ctypes.c_ulong),
                        ("th32ProcessID", ctypes.c_ulong),
                        ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", ctypes.c_ulong),
                        ("cntThreads", ctypes.c_ulong),
                        ("th32ParentProcessID", ctypes.c_ulong),
                        ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", ctypes.c_ulong),
                        ("szExeFile", ctypes.c_wchar * 260)]

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == -1:
            return ""
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        found = ""
        try:
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                if str(entry.szExeFile).lower() == "qq.exe":
                    pid = int(entry.th32ProcessID)
                    h = k32.OpenProcess(0x1000, False, pid)
                    if h:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            size = wintypes.DWORD(1024)
                            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                                p = buf.value
                                if p and os.path.isfile(p):
                                    found = p
                                    break
                        finally:
                            k32.CloseHandle(h)
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k32.CloseHandle(snap)
        return found
    except Exception:
        return ""


CHAT_APP_EXES = ("qq.exe", "weixin.exe", "wechat.exe")


def chat_app_windows():
    """枚举本机正在显示的 QQ / 微信顶层窗口，只做窗口列表，不检查安装状态。"""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        found = []

        def _exe_of(hwnd):
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            h = k32.OpenProcess(0x1000, False, pid.value)
            if not h:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    return os.path.basename(buf.value).lower()
            finally:
                k32.CloseHandle(h)
            return ""

        def _cb(hwnd, _lp):
            try:
                h = int(hwnd)
                if not user32.IsWindowVisible(h) or user32.IsIconic(h):
                    return True
                exe = _exe_of(h)
                if exe not in CHAT_APP_EXES:
                    return True
                tb = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(h, tb, 512)
                title = tb.value.strip()
                rect = wintypes.RECT()
                if not user32.GetWindowRect(h, ctypes.byref(rect)):
                    return True
                w, hh = rect.right - rect.left, rect.bottom - rect.top
                if w < 420 or hh < 320:
                    return True
                found.append({"hwnd": h, "title": title or exe,
                              "app": "QQ" if exe == "qq.exe" else "微信",
                              "bbox": (rect.left, rect.top, rect.right, rect.bottom),
                              "w": w, "h": hh})
            except Exception:
                softlog.log_exception('main.chat_app_windows._cb@2780', gap=60)
                pass
            return True

        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                             ctypes.c_void_p)(_cb), 0)
        found.sort(key=lambda x: x["w"] * x["h"], reverse=True)
        return found
    except Exception:
        return []


def find_qq_exe():
    path = str(CFG.get("qq_path") or "").strip()
    if path and os.path.isfile(path):
        return path
    running = qq_path_from_process()
    if running:
        return running
    for cand in QQ_CANDIDATES:
        if os.path.isfile(cand):
            return cand
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for sub in (r"SOFTWARE\Tencent\QQNT", r"SOFTWARE\Tencent\QQ"):
                try:
                    with winreg.OpenKey(hive, sub) as key:
                        for name in ("InstallLocation", "InstallPath", "Path", ""):
                            try:
                                val, _ = winreg.QueryValueEx(key, name)
                            except Exception:
                                continue
                            cand = str(val or "").strip()
                            if os.path.isdir(cand):
                                for fn in ("QQ.exe", "QQScLauncher.exe"):
                                    exe = os.path.join(cand, fn)
                                    if os.path.isfile(exe):
                                        return exe
                            elif cand.lower().endswith(".exe") and os.path.isfile(cand):
                                return cand
                except Exception:
                    continue
    except Exception:
        softlog.log_exception('main.find_qq_exe@2823', gap=60)
        pass
    return ""


def qq_find_window():
    """找 QQ 主窗口（QQNT 是 Chrome_WidgetWin_1，标题 QQ）；返回 (hwnd,left,top,w,h,visible)。"""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _cb(h, _l):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(h, b, n + 1)
                if b.value.strip() == "QQ":
                    cname = ctypes.create_unicode_buffer(256)
                    u.GetClassNameW(h, cname, 256)
                    if "Chrome_WidgetWin" in cname.value:
                        r = wintypes.RECT()
                        u.GetWindowRect(h, ctypes.byref(r))
                        w, ht = r.right - r.left, r.bottom - r.top
                        if w >= 600 and ht >= 480:
                            found.append((h, r.left, r.top, w, ht, bool(u.IsWindowVisible(h))))
            return True

        u.EnumWindows(_cb, 0)
        if not found:
            return None
        for item in found:
            if item[5]:
                return item
        return found[0]
    except Exception:
        return None


def qq_restore_from_taskbar():
    """QQ 只剩任务栏按钮时，点一下任务栏上的 QQ 把它恢复出来。"""
    try:
        import uiautomation as auto
        found = []

        def walk(c, d=0):
            if d > 6 or found:
                return
            for ch in c.GetChildren():
                try:
                    if (ch.ControlTypeName == "ButtonControl"
                            and (ch.Name or "").strip().startswith("QQ - ")
                            and "TaskListButton" in (ch.ClassName or "")):
                        found.append(ch)
                        return
                except Exception:
                    softlog.log_exception('main.qq_restore_from_taskbar.walk@2880', gap=60)
                    pass
                walk(ch, d + 1)

        root = auto.GetRootControl()
        for w in root.GetChildren():
            if w.ClassName in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                walk(w)
        if found:
            found[0].Click(simulateMove=False)
            return True
    except Exception:
        return False
    return False


def qq_show_window():
    """把 QQ 主窗口叫到前台；没有窗口就启动 QQ。返回 (ok,msg,窗口信息)。"""
    info = qq_find_window()
    if info:
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = info[0]
            u.ShowWindow(hwnd, 9)      # SW_RESTORE
            u.ShowWindow(hwnd, 5)      # SW_SHOW
            u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)   # TOPMOST + 不改位置大小
            u.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)   # 取消 TOPMOST
            u.keybd_event(0x12, 0, 0, 0)          # 轻点一下 ALT，解锁前台限制
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(hwnd)
            u.BringWindowToTop(hwnd)
            time.sleep(0.8)
            info = qq_find_window() or info
            if u.GetForegroundWindow() != hwnd:
                import pyautogui                 # 还压不住就点标题栏，不点内容区
                pyautogui.click(info[1] + int(info[3] * 0.5), info[2] + 12)
                time.sleep(0.4)
            return True, "已切到 QQ 窗口", info
        except Exception as e:
            return False, "叫不出 QQ 窗口：%s" % str(e)[:80], info
    if not qq_path_from_process():
        exe = find_qq_exe()
        if not exe:
            return False, "没找到 QQ，先在工具箱里指定 QQ.exe", None
        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe))
        except Exception as e:
            return False, "启动 QQ 失败：%s" % str(e)[:80], None
        for _ in range(30):
            time.sleep(0.5)
            info = qq_find_window()
            if info:
                return True, "已启动 QQ", info
        return False, "QQ 启动了但没找到主窗口，可能还在登录", None
    # QQ 进程在跑但主面板收进托盘了：先试任务栏按钮/全局热键，叫不出来再交给用户
    try:
        if qq_restore_from_taskbar():
            time.sleep(1.5)
            info = qq_find_window()
            if info:
                return True, "已从任务栏唤出 QQ", info
        import pyautogui
        pyautogui.hotkey("ctrl", "alt", "q")
        time.sleep(2.0)
        info = qq_find_window()
        if info:
            return True, "已从托盘唤出 QQ", info
    except Exception:
        softlog.log_exception('main.qq_show_window@2948', gap=60)
        pass
    return False, "QQ 缩在托盘里没有主窗口，双击右下角 QQ 图标打开主面板，再点一次发送", None


def qq_paste(text):
    """把文字放进剪贴板再 Ctrl+V；用 Win32 剪贴板，子线程里也安全。"""
    import pyautogui
    s = str(text or "")
    done = False
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalAlloc.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = [ctypes.c_void_p]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
        u32.SetClipboardData.restype = ctypes.c_void_p
        if u32.OpenClipboard(0):
            try:
                u32.EmptyClipboard()
                data = s.encode("utf-16-le") + b"\x00\x00"
                h = k32.GlobalAlloc(0x0042, len(data))
                if h:
                    p = k32.GlobalLock(h)
                    if p:
                        ctypes.memmove(p, data, len(data))
                        k32.GlobalUnlock(h)
                        if u32.SetClipboardData(13, h):
                            done = True
            finally:
                u32.CloseClipboard()
    except Exception:
        done = False
    if not done and QApplication.instance() is not None:
        # Qt 剪贴板只能在主线程碰；后台调用时宁可失败，也不跨线程摸 QApplication。
        try:
            if QtCore.QThread.currentThread() == QApplication.instance().thread():
                QApplication.clipboard().setText(s)
                done = True
        except Exception:
            softlog.log_exception('main.qq_paste@2992', gap=60)
            pass
    if not done:
        return False
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "v")
    return True


def qq_open_chat(contact):
    """把 QQ 叫到前台；不自动输入、不回车，避免把文字打偏到别的聊天里。"""
    ok, msg, info = qq_show_window()
    if not ok:
        return False, msg
    return True, "QQ 已切到前台；自动搜索会打偏聊天，请手动点开「%s」后粘贴发送" % contact


def qq_send_message(contact, text, send=True):
    """打开聊天；send=True 时把内容粘到输入框并回车发送。"""
    contact = str(contact or "").strip()
    text = str(text or "").strip()
    if not contact:
        return False, "先填联系人/群名"
    ok, msg = qq_open_chat(contact)
    if not ok:
        return False, msg
    if not send:
        return True, msg
    if not text:
        return False, "消息内容是空的"
    # 实测自动点输入框+回车会打偏到当前群聊，先停用盲发：只把内容放剪贴板，交给用户粘贴
    try:
        pasted = qq_paste(text)
    except Exception:
        pasted = False
    if not pasted:
        return True, ("已打开「%s」，但剪贴板没写进去；请从候选里手动复制内容再粘贴发送" % contact)
    return True, ("已打开「%s」，消息已放进剪贴板；自动回车发送暂时停用（会打偏到别的聊天），"
                  "请在 QQ 输入框里 Ctrl+V 后自己按发送" % contact)


# ---------------------------------------------------------------- QQ 空间接口


def qzone_session_load():
    """读取本地保存的空间登录态；没有或坏了都返回空字典。"""
    try:
        with open(QZONE_SESSION_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and str(data.get("cookie") or "").strip():
            return data
    except Exception:
        softlog.log_exception('main.qzone_session_load@3044', gap=60)
        pass
    return {}


def qzone_publish_text(content, ugc_right=1, image_path=""):
    """发一条说说（可选带一张图）；返回 {ok,msg,detail}。"""
    content = tidy_qq_text(content)
    if not content:
        return {"ok": False, "msg": "内容为空，先写点东西"}
    sess = qzone_session_load()
    if not sess:
        return {"ok": False, "msg": "还没登录空间，点「登录空间」扫码"}
    uin = int(sess.get("uin") or 0)
    if not uin:
        return {"ok": False, "msg": "登录态里没有 QQ 号，需要重新登录"}
    cookie = sess.get("cookie", "")
    g_tk = int(sess.get("g_tk") or 0)
    try:
        from qzone_api import QzoneApi
        from qzone_api.utils import bkn
        jar = {}
        for part in cookie.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                jar[k.strip()] = v.strip()
        g_tk = bkn(jar.get("p_skey") or jar.get("skey") or "")
        api = QzoneApi()

        async def _go():
            if image_path:
                up = await api.upload_image(uin, image_path,
                                            skey=jar.get("skey", ""),
                                            p_skey=jar.get("p_skey", ""),
                                            cookies=cookie, g_tk=g_tk)
                if not isinstance(up, dict) or not up.get("data"):
                    return {"code": -1, "message": "图片上传失败：%s" % str(up)[:200]}
                return await api.publish_image_message(uin, [up["data"]], cookie,
                                                       g_tk, content=content)
            return await api.publish_message(uin, content, cookie, g_tk,
                                             ugc_right=ugc_right)

        res = asyncio.run(asyncio.wait_for(_go(), timeout=45))
    except Exception as e:
        return {"ok": False, "msg": "发布异常：%s" % str(e)[:120]}
    detail = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
    detail = str(detail)[:400]
    if isinstance(res, dict):
        ok = (res.get("code") == 0 or res.get("ret") == 0)
    else:
        ok = False
        low = detail.lower()
        ok = ('"code": 0' in low.replace("\n", "") or '"ret": 0' in low.replace("\n", ""))
    if not isinstance(res, dict) and ("<html" in detail.lower() or "location.href" in detail.lower()):
        ok = False
        log_action("QQ空间", "失败 · 发布说说", "返回的是登录页 HTML，登录态大概率失效", "failed")
        return {"ok": False, "msg": "空间登录失效了，去「QQ 空间工具 → 登录空间」重新扫一次码", "detail": detail}
    if ok:
        log_action("QQ空间", "执行 · 发布说说",
                   "uin=%s · %d字 · 图片=%s · 可见=%s" % (
                       uin, len(content), "有" if image_path else "无", ugc_right), "ok")
        diary_add("工具", "发布 QQ 空间说说")
        return {"ok": True, "msg": "已发到你的空间（%d 字%s）" % (
            len(content), "，带 1 张图" if image_path else ""), "detail": detail}
    log_action("QQ空间", "失败 · 发布说说", "返回=%s" % detail, "failed")
    return {"ok": False, "msg": "发布失败，返回：%s" % detail[:160], "detail": detail}


def tidy_qq_text(text):
    """整理成能直接发的样子：去零宽字符、压空格、统一换行、去多余空行。"""
    s = str(text or "").replace("\u200b", "").replace("\ufeff", "")
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s

def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    global QZONE_SESSION_PATH
    QZONE_SESSION_PATH = os.path.join(ns["DATA_DIR"], "qzone_session.json")
    return (chat_app_windows, find_qq_exe, qq_find_window, qq_restore_from_taskbar,
            qq_show_window, qq_paste, qq_open_chat, qq_send_message,
            qzone_session_load, qzone_publish_text, tidy_qq_text)
