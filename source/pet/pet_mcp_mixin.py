# -*- coding: utf-8 -*-
"""PetWindow 的本机 MCP 方法组（mixin）。

别的 AI（Claude Desktop / Cursor / 自己的脚本）连上 http://127.0.0.1:27420/mcp
就能：读小羽当前状态、让她说一句话、让她把工作进度演出来、改几个常用开关。

设计取舍：
- 只绑 127.0.0.1，不对外网开放，也不做鉴权（本机进程即等价于本机用户）；
- HTTP 线程绝不直接碰 Qt 控件，统一排队回主线程执行，避免崩溃；
- 任何工具失败都回 isError，不抛到协议层，也不写崩溃日志。
"""
from __future__ import annotations

import json
import threading
import time

from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from PyQt5.QtWidgets import QApplication

import mcp_server
import doubao_link
import pet_logging_core

# pet_act 支持的动作：键是给 AI 用的名字，值是（帧名, 人话）
ACTIONS = {
    "idle": ("idle", "站好"),
    "wave": ("wave", "招手打招呼"),
    "happy": ("happy", "开心"),
    "shy": ("pose_shift", "挪一下脚"),
    "tiptoe": ("pose_tiptoe", "踮脚张望"),
    "think": ("eyes_up", "在想事情"),
    "look_up": ("eye_up", "抬头看"),
    "look_down": ("eye_down", "低头看"),
    "look_left": ("eye_left", "往左看"),
    "look_right": ("eye_right", "往右看"),
    "peek": ("peek", "探头偷看"),
    "blink": ("blink_closed", "眨一下眼"),
    "cover_eyes": ("hands_eyes", "害羞地捂住眼睛"),
    "sleep": ("sleep", "睡着"),
}

CFG_READ_KEYS = ("privacy_on", "peek_on", "peek_opacity", "music_dance", "life_on",
                 "care_on", "quiet_on", "mcp_on", "live_on", "mcp_port", "live_port",
                 "ocr_interval", "roam", "stay_on_top", "height", "theme",
                 "doubao_auto", "doubao_link_at", "doubao_link_by")

CFG_WRITE_KEYS = ("privacy_on", "peek_on", "peek_opacity", "music_dance", "life_on",
                  "care_on", "quiet_on", "live_on")

# 只有“要她动起来”的工具才叫醒她；AI 轮询状态不该把睡着的桌宠弄醒
WAKE_TOOLS = ("pet_say", "pet_act", "pet_work", "pet_notify")


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _act(trigger, action, detail="", status="ok"):
    """写操作日志；注入缺失时退回 pet_logging_core，绝不因为日志炸掉主流程。"""
    fn = globals().get("log_action") or pet_logging_core.log_action
    try:
        fn(trigger, action, detail, status)
    except Exception:
        _ = None


class _GuiCall(QObject):
    """把 HTTP 线程的调用排回 GUI 线程执行，并带回返回值。

    PyQt5 的 BlockingQueuedConnection 没有超时，GUI 线程一旦被模态对话框
    或长任务占住，HTTP 线程就会无限挂起、越堆越多。所以改成：
    排队投递（立即返回）→ 用 threading.Event 等结果 → 超时直接回话。
    """

    def __init__(self):
        super().__init__()
        self.fn = None
        self.out = None
        self.err = None
        self.done = None

    @pyqtSlot()
    def run(self):
        try:
            self.out = self.fn() if self.fn is not None else None
        except Exception as e:
            self.err = e
        finally:
            self.fn = None
            done = self.done
            if done is not None:
                try:
                    done.set()
                except Exception:
                    _ = None


def _json_text(obj):
    return json.dumps(obj, ensure_ascii=False)


class PetMcpMixin:
    # ---- 工具清单
    def mcp_tools(self):
        return [
            {
                "name": "pet_status",
                "description": "读小羽现在的状态：表情、是否睡着、空闲多久、专注/提醒数量、"
                               "常驻内存、版本与运行时长。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "pet_say",
                "description": "让小羽在桌面上说一句话（气泡），可选是否朗读。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "要说的话，建议 40 字内"},
                        "seconds": {"type": "number", "description": "气泡停留秒数，默认 6"},
                        "speak": {"type": "boolean", "description": "是否语音朗读，默认 false"},
                    },
                    "required": ["text"],
                },
            },
            {
                "name": "pet_act",
                "description": "让小羽做一个动作/表情，用来可视化当前状态。"
                               "可选：" + "、".join("%s(%s)" % (k, v[1]) for k, v in ACTIONS.items())
                               + "，另有 walk/jump/fly 三个移动动作。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "description": "动作名"},
                        "seconds": {"type": "number", "description": "保持秒数，默认 3"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "pet_work",
                "description": "把工作状态演出来：working 显示任务与进度并进入专注姿态，"
                               "paused 显示暂停，done 显示完成并开心一下。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "state": {"type": "string", "enum": ["working", "paused", "done"],
                                  "description": "工作状态"},
                        "task": {"type": "string", "description": "正在做什么，一句话"},
                        "progress": {"type": "number", "description": "0-100 的进度百分比"},
                        "speak": {"type": "boolean", "description": "是否朗读，默认 false"},
                    },
                    "required": ["state"],
                },
            },
            {
                "name": "pet_notify",
                "description": "弹一条重要提醒：气泡 + 托盘通知，不会被动静打扰逻辑吞掉。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "title": {"type": "string", "description": "托盘通知标题，默认“小羽”"},
                    },
                    "required": ["text"],
                },
            },
            {
                "name": "pet_screen",
                "description": "读当前屏幕环境：前台窗口标题与进程、是否全屏、是否密码场景、"
                               "亮度是否偏低。只读元信息，不截图。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "pet_config_get",
                "description": "读配置项（隐私/透视/音乐/生活/免打扰/MCP/直播等常用开关）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "keys": {"type": "array", "items": {"type": "string"},
                                 "description": "留空=读全部常用项"},
                    },
                },
            },
            {
                "name": "pet_config_set",
                "description": "改一个开关（只允许：" + "、".join(CFG_WRITE_KEYS) + "）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string"},
                        "value": {"description": "布尔或数字"},
                    },
                    "required": ["key", "value"],
                },
            },
            {
                "name": "pet_doubao",
                "description": "豆包桌面端联动。status=看豆包在不在本机、连接地址与是否连过；"
                               "spec=给出「新建自定义连接器」要填的几行；open=把豆包拉起来；"
                               "linked=报告已连上（在豆包对话里调用一次即自动登记）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string",
                                   "enum": ["status", "spec", "open", "linked"],
                                   "description": "默认 status"},
                    },
                },
            },
        ]

    # ---- 生命周期
    def mcp_boot(self):
        """启动后调用一次：按配置决定是否开监听。"""
        self._mcp_srv = None
        self._mcp_caller = _GuiCall()        # 在主线程创建，亲和性才对
        self._mcp_lock = threading.Lock()
        self._mcp_work = {}
        if not self.mcp_enabled():
            return
        self.mcp_start(quiet=True)

    def mcp_enabled(self):
        try:
            return bool(CFG.get("mcp_on", True))
        except Exception:
            return False

    def mcp_start(self, quiet=False):
        if getattr(self, "_mcp_srv", None) is not None and self._mcp_srv.running:
            return True
        try:
            port = int(float(CFG.get("mcp_port") or 27420))
        except Exception:
            port = 27420
        srv = mcp_server.McpServer(self._mcp_bridge, self.mcp_tools(),
                                   host="127.0.0.1", port=port,
                                   name="xiaoyu-pet", version=str(VERSION))
        res = srv.start()
        if not res.get("ok"):
            _act("MCP", "启动失败", str(res.get("error") or ""), "failed")
            return False
        self._mcp_srv = srv
        srv.started_at = time.time()
        srv.on_client = self._mcp_on_client
        _act("MCP", "服务已启动", "地址=%s · 工具 %d 个" % (srv.url(), len(self.mcp_tools())), "ok")
        if not quiet:
            self.bubble.show_text("MCP 开好了，AI 可以来读了：\n%s" % srv.url(),
                                  self.tail_point(), 5200, speak=False, priority=1)
        return True

    def mcp_stop(self):
        srv = getattr(self, "_mcp_srv", None)
        if srv is None:
            return
        try:
            srv.stop()
        except Exception:
            _ = None
        self._mcp_srv = None
        _act("MCP", "服务已停止", "", "ok")

    def toggle_mcp(self):
        on = not self.mcp_enabled()
        CFG["mcp_on"] = on
        try:
            save_cfg(CFG)
        except Exception:
            _ = None
        if on:
            self.mcp_start()
        else:
            self.mcp_stop()
            self.bubble.show_text("MCP 关掉了。", self.tail_point(), 2600, speak=False)
        try:
            self.build_menu()
        except Exception:
            _ = None

    def _mcp_on_client(self, ua):
        """MCP 上冒出一个新客户端（HTTP 线程）。豆包类 UA 就当作已连。"""
        raw = str(ua or "")
        try:
            _act("MCP", "新客户端", raw, "ok")
        except Exception:
            _ = None
        low = raw.lower()
        if not ("doubao" in low or "豆包" in raw):
            return
        if CFG.get("doubao_link_at"):
            return
        caller = getattr(self, "_mcp_caller", None)
        if caller is None:
            return
        done = threading.Event()
        caller.out = None
        caller.err = None
        caller.done = done
        caller.fn = self._mcp_doubao_hello
        try:
            QtCore.QMetaObject.invokeMethod(caller, "run", QtCore.Qt.QueuedConnection)
        except Exception:
            return
        done.wait(2.0)

    def _mcp_doubao_hello(self):
        """主线程：豆包第一次来，登记“已连”并提示。"""
        if CFG.get("doubao_link_at"):
            return
        try:
            self.doubao_mark_linked("mcp-ua")
            self.build_menu()
            self.bubble.show_text("豆包连上了，她能读我的状态、也能让我动。",
                                  self.tail_point(), 4600, speak=False, priority=1)
        except Exception:
            _ = None

    def mcp_info(self):
        srv = getattr(self, "_mcp_srv", None)
        if srv is None or not srv.running:
            return {"on": False, "url": "", "port": 0, "calls": 0, "client": ""}
        return {"on": True, "url": srv.url(), "port": srv.port,
                "calls": int(getattr(srv, "calls", 0)),
                "client": str(getattr(srv, "last_client", "") or ""),
                "clients": list(getattr(srv, "clients", {}) or {}),
                "tools": [t.get("name") for t in self.mcp_tools()]}

    def copy_service_urls(self):
        """把 MCP / OBS 两个本机地址一起复制到剪贴板。"""
        lines = []
        info = self.mcp_info()
        if info.get("on"):
            lines.append("MCP：%s" % info.get("url"))
        live = self.live_info() if hasattr(self, "live_info") else {"on": False}
        if live.get("on"):
            lines.append("OBS：%s" % live.get("url"))
        text = "\n".join(lines) or "两个服务都没开。"
        try:
            QApplication.clipboard().setText(text)
        except Exception:
            _ = None
        self.bubble.show_text("地址复制好了：\n" + text, self.tail_point(), 5200,
                              speak=False, priority=1)

    # ---- 线程桥
    CALL_TIMEOUT_SEC = 3.0      # 主线程 3 秒没响应就算超时，别把 HTTP 线程吊死
    LOCK_TIMEOUT_SEC = 2.0      # 并发请求排队，最多等 2 秒

    def _mcp_bridge(self, name, args):
        """HTTP 线程入口：排队到 GUI 线程执行真正的动作。"""
        app = QApplication.instance()
        if app is None or QtCore.QThread.currentThread() is app.thread():
            return self._mcp_call(name, args)
        caller = getattr(self, "_mcp_caller", None)
        lock = getattr(self, "_mcp_lock", None)
        if caller is None or lock is None:
            return "小羽还没准备好，稍等一秒再试。"
        if not lock.acquire(timeout=self.LOCK_TIMEOUT_SEC):
            return "前面还有调用在排队，这次先跳过。"
        try:
            done = threading.Event()
            caller.out = None
            caller.err = None
            caller.done = done
            caller.fn = lambda: self._mcp_call(name, args)
            try:
                ok = QtCore.QMetaObject.invokeMethod(
                    caller, "run", QtCore.Qt.QueuedConnection)
            except Exception as e:
                return "调用主线程失败：%s: %s" % (type(e).__name__, e)
            # PyQt5 这个重载成功时返回 None（不是 True），只有明确 False 才算失败
            if ok is False:
                return "主线程忙不过来，调用被丢弃了。"
            if not done.wait(self.CALL_TIMEOUT_SEC):
                return ("小羽主线程 %.0f 秒没响应（可能被对话框或长任务占着），"
                        "这次调用没等到结果。" % self.CALL_TIMEOUT_SEC)
            if caller.err is not None:
                raise caller.err
            return caller.out
        finally:
            caller.done = None
            try:
                lock.release()
            except Exception:
                _ = None

    # ---- 工具实现
    def _mcp_call(self, name, args):
        handler = {
            "pet_status": self._mcp_status,
            "pet_say": self._mcp_say,
            "pet_act": self._mcp_act,
            "pet_work": self._mcp_work_tool,
            "pet_notify": self._mcp_notify,
            "pet_screen": self._mcp_screen,
            "pet_config_get": self._mcp_cfg_get,
            "pet_config_set": self._mcp_cfg_set,
            "pet_doubao": self._mcp_doubao,
        }.get(name)
        if handler is None:
            raise mcp_server.ToolError("没有这个工具：%s" % name)
        # 只读工具（status/screen/config_get）不打扰她睡觉，省电才真省得下来。
        # 需要“表现”的工具才叫醒，不然 AI 定时轮询就能让她永远醒着。
        if name in WAKE_TOOLS:
            try:
                if getattr(self, "_power_stage", "awake") == "sleep":
                    self.wake_from_deep_sleep("MCP")
            except Exception:
                _ = None
        t0 = time.time()
        out = handler(args or {})
        _act("MCP", "调用 · %s" % name,
             "%.0fms · %s" % ((time.time() - t0) * 1000,
                              str(out if isinstance(out, str) else _json_text(out))[:160]), "ok")
        return out

    def _mcp_status(self, _args):
        now = time.time()
        st = {
            "name": PET_NAME if "PET_NAME" in globals() else "小羽",
            "version": str(VERSION),
            "face": getattr(self, "face", ""),
            "pose": getattr(self, "cur", ""),
            "visible": bool(self.isVisible()),
            "sleeping": bool(getattr(self, "sleeping", False)),
            "deep_sleep": getattr(self, "_power_stage", "awake") == "sleep",
            "video": bool(self._power_video()),
            "sleep_after_sec": self.IDLE_SLEEP_SEC,
            "idle_sec": round(now - float(getattr(self, "_power_last", now)), 1),
            "uptime_sec": round(now - float(getattr(self, "_launch_ts", now)), 1),
            "affinity": int(getattr(self, "affinity", 0) or 0),
            "focus_on": bool(getattr(self, "focus_on", False)),
            "music_on": bool(getattr(self, "_music_on", False)),
            "secret_mode": bool(getattr(self, "_secret_mode", False)),
            "domain_on": bool(getattr(self, "domain_on", False)),
            "reminders": self._mcp_reminder_count(),
            "work": dict(getattr(self, "_mcp_work", {}) or {}),
            "privacy": {"on": bool(CFG.get("privacy_on", True)),
                        "peek_on": bool(CFG.get("peek_on", True))},
            "mcp": self.mcp_info(),
            "doubao": self.doubao_link_info(),
            "live": self.live_info() if hasattr(self, "live_info") else {"on": False},
        }
        try:
            import perf_probe
            row = perf_probe.sample()
            st["mem"] = {"rss_mb": row["rss_mb"], "private_mb": row["private_mb"],
                         "handles": row["handles"], "gdi": row["gdi"]}
        except Exception:
            st["mem"] = {}
        return _json_text(st)

    def _mcp_reminder_count(self):
        try:
            items = CFG.get("reminders") or []
            return len([x for x in items if isinstance(x, dict)])
        except Exception:
            return 0

    def _mcp_say(self, args):
        text = str(args.get("text") or "").strip()
        if not text:
            raise mcp_server.ToolError("text 不能为空")
        text = text[:200]
        try:
            sec = float(args.get("seconds") or 6)
        except Exception:
            sec = 6.0
        sec = max(2.0, min(30.0, sec))
        speak = bool(args.get("speak", False))
        self.bubble.show_text(text, self.tail_point(), int(sec * 1000),
                              speak=speak, source="MCP", priority=2, force=True)
        return "已说：%s" % text

    def _mcp_act(self, args):
        name = str(args.get("action") or "").strip().lower()
        if name in ("walk", "jump", "fly", "teleport"):
            mode = "teleport" if name == "teleport" else name
            self.walk_random(mode)
            return "已开始动作：%s" % name
        if name not in ACTIONS:
            raise mcp_server.ToolError(
                "没有这个动作：%s。可用：%s" % (name, "、".join(sorted(ACTIONS))))
        frame, word = ACTIONS[name]
        if frame not in getattr(self.sprites, "frames", {}):
            frame = "idle"
        try:
            sec = float(args.get("seconds") or 3)
        except Exception:
            sec = 3.0
        sec = max(0.5, min(60.0, sec))
        if name == "sleep":
            self.sleeping = True
            self.set_face("sleep", fade=0.3)
            return "演了：%s（%s）" % (name, word)
        self.sleeping = False
        self.cur = "idle"
        if name == "blink":
            # 眨眼只闪 110ms，不走“锁脸”那套
            self.set_face("blink_closed", fade=0.0)
            QTimer.singleShot(110, self._face_release)
            return "演了：%s（%s）" % (name, word)
        # 演完之前锁住这张脸，否则眼神跟随/定时眨眼会在下一帧把表情顶掉
        self._face_hold_until = time.time() + sec
        self.set_face(frame, fade=0.12)
        QTimer.singleShot(int(sec * 1000), self._face_release)
        return "演了：%s（%s）" % (name, word)

    def _face_release(self):
        """MCP 动作演完：解锁表情并回到当前姿态的站立帧。"""
        self._face_hold_until = 0.0
        if getattr(self, "sleeping", False) or getattr(self, "_secret_mode", False):
            return          # 睡着/捂眼期间别把表情改掉
        self.set_face(self.rest_face(), fade=0.2)

    def _mcp_work_tool(self, args):
        state = str(args.get("state") or "working").strip().lower()
        if state not in ("working", "paused", "done"):
            raise mcp_server.ToolError("state 只能是 working / paused / done")
        task = str(args.get("task") or "").strip()[:80]
        try:
            prog = int(float(args.get("progress") or 0))
        except Exception:
            prog = 0
        prog = max(0, min(100, prog))
        speak = bool(args.get("speak", False))
        self._mcp_work = {"state": state, "task": task, "progress": prog,
                          "at": time.strftime("%H:%M:%S")}
        if state == "working":
            text = "在做：%s" % (task or "手头这件事")
            if prog:
                text += " · %d%%" % prog
            face = "eyes_down"
        elif state == "paused":
            text = "先停一下%s" % ("：" + task if task else "")
            face = "pose_shift"
        else:
            text = "做完了%s" % ("：" + task if task else "") + ("（100%）" if prog >= 100 else "")
            face = "happy"
        self._face_hold_until = time.time() + (4.2 if state == "done" else 6.0)
        self.set_face(face, fade=0.16)
        self.bubble.show_text(text, self.tail_point(),
                              4800 if state != "working" else 6000,
                              speak=speak, source="MCP", priority=2, force=True)
        if state == "done":
            QTimer.singleShot(4200, self._face_release)
        return _json_text({"ok": True, "text": text})

    def _mcp_notify(self, args):
        text = str(args.get("text") or "").strip()
        if not text:
            raise mcp_server.ToolError("text 不能为空")
        default_title = globals().get("PET_NAME") or "小羽"
        title = str(args.get("title") or default_title)[:24]
        self.bubble.show_text(text[:300], self.tail_point(), 7000,
                              speak=False, source="MCP", priority=3, force=True)
        try:
            self.tray.showMessage(title, text[:160], QSystemTrayIcon.Information, 6000)
        except Exception:
            _ = None
        return "已提醒"

    def _mcp_screen(self, args):
        out = {"ok": True}
        try:
            import privacy_guard
            secret, reason = privacy_guard.check()
            out["secret"] = bool(secret)
            out["secret_reason"] = reason
        except Exception:
            out["secret"] = False
        try:
            import win32gui
            import win32process
            hwnd = win32gui.GetForegroundWindow()
            out["title"] = win32gui.GetWindowText(hwnd)[:120]
            _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
            out["pid"] = int(pid)
        except Exception:
            out.setdefault("title", "")
        try:
            out["fullscreen"] = bool(self._fullscreen())
        except Exception:
            out["fullscreen"] = False
        return _json_text(out)

    def _mcp_cfg_get(self, args):
        keys = args.get("keys") or []
        if not isinstance(keys, list) or not keys:
            keys = list(CFG_READ_KEYS)
        out = {}
        for k in keys[:40]:
            k = str(k)
            try:
                out[k] = CFG.get(k)
            except Exception:
                out[k] = None
        return _json_text(out)

    def _mcp_cfg_set(self, args):
        key = str(args.get("key") or "").strip()
        if key not in CFG_WRITE_KEYS:
            raise mcp_server.ToolError("这个键不允许改：%s（可改：%s）"
                                       % (key, "、".join(CFG_WRITE_KEYS)))
        if "value" not in args:
            raise mcp_server.ToolError("缺少 value")
        val = args.get("value")
        if key == "peek_opacity":
            try:
                val = max(0.06, min(0.65, float(val)))
            except Exception:
                raise mcp_server.ToolError("peek_opacity 要数字")
        elif isinstance(val, str):
            val = val.strip().lower() in ("1", "true", "yes", "on", "开")
        else:
            val = bool(val)
        CFG[key] = val
        try:
            save_cfg(CFG)
        except Exception:
            _ = None
        if key == "live_on" and hasattr(self, "live_apply"):
            self.live_apply()
        return _json_text({"ok": True, "key": key, "value": CFG.get(key)})

    def _mcp_doubao(self, args):
        """豆包桌面端联动：看她在不在、给填写说明、拉起它、登记已连。"""
        action = str(args.get("action") or "status").strip().lower()
        if action == "linked":
            ts = self.doubao_mark_linked("doubao-mcp")
            out = self.doubao_link_info()
            out.update({"linked": True, "linked_at": ts, "ok": True,
                        "message": "已登记：豆包连上了"})
            return _json_text(out)
        if action == "spec":
            out = self.doubao_link_info()
            out["spec"] = self.doubao_spec()
            return _json_text(out)
        if action == "open":
            ok, exe = doubao_link.ensure_running()
            out = self.doubao_link_info()
            out.update({"ok": bool(ok), "open_exe": exe})
            return _json_text(out)
        return _json_text(self.doubao_link_info())


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetMcpMixin