# -*- coding: utf-8 -*-
"""本机 MCP 服务：让别的 AI 直接读桌宠状态、让她说话、让她演工作进度。

协议是 MCP 的 Streamable HTTP 形态（JSON-RPC 2.0 over POST /mcp），
只用标准库实现，不引入官方 SDK：桌宠要的是一个几十 KB 的常驻监听，
不是一套依赖树。只绑 127.0.0.1，外部机器连不上。

真正的业务逻辑（读状态、说话、演动作）由调用方通过 dispatch 注入，
本模块只负责协议、并发和错误兜底。
"""
from __future__ import annotations

import json
import os
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROTOCOL_VERSION = "2025-06-18"
MAX_BODY = 1 << 20      # 1MB，够用；再大就是误用，直接拒
MAX_CONCURRENCY = 6     # 同时处理的请求上限，多出来的回 503


class _ExclusiveServer(ThreadingHTTPServer):
    """独占端口：Windows 的 SO_REUSEADDR 允许多个进程绑同一端口，
    桌宠开两个实例时会出现“两个都以为自己在监听”的怪状，这里直接禁掉。"""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            try:
                self.socket.setsockopt(socket.SOL_SOCKET,
                                       socket.SO_EXCLUSIVEADDRUSE, 1)
            except Exception:
                _ = None
        super().server_bind()


class ToolError(Exception):
    """工具内部可预期的失败：回给调用方看，不写崩溃日志。"""


class McpServer:
    def __init__(self, dispatch, tools, host="127.0.0.1", port=27420,
                 name="xiaoyu-pet", version="0.0.0"):
        self._dispatch = dispatch
        self._tools = list(tools or [])
        self.host = host
        self.want_port = int(port)
        self.port = 0
        self.name = name
        self.version = version
        self._httpd = None
        self._thread = None
        self._session = ""
        self._slots = threading.BoundedSemaphore(MAX_CONCURRENCY)
        self.started_at = 0.0
        self.calls = 0
        self.last_error = ""
        self.last_client = ""
        self.clients = {}
        self.on_client = None

    # ---- 并发闸门
    def slot_acquire(self):
        """并发调用上限；挡不住就回 503，别让 ThreadingHTTPServer 无限起线程。"""
        try:
            return bool(self._slots.acquire(timeout=0.5))
        except Exception:
            return True

    def slot_release(self):
        try:
            self._slots.release()
        except Exception:
            _ = None

    # ---- 谁来过：记 User-Agent，首次出现时回调给上层（用来认定“豆包连上了”）
    def note_client(self, ua):
        ua = str(ua or "").strip()[:120]
        if not ua:
            ua = "unknown"
        first = ua not in self.clients
        self.clients[ua] = self.clients.get(ua, 0) + 1
        self.last_client = ua
        if first and self.on_client:
            try:
                self.on_client(ua)
            except Exception:
                _ = None
        return ua

    # ---- 生命周期
    def start(self):
        """绑定端口；被占用时依次试 +1..+9，全失败就返回错误说明。"""
        if self._httpd is not None:
            return {"ok": True, "port": self.port}
        last = ""
        for off in range(10):
            port = self.want_port + off
            try:
                httpd = _ExclusiveServer((self.host, port), _make_handler(self))
            except OSError as e:
                last = "%s:%s" % (port, e)
                continue
            httpd.daemon_threads = True
            self._httpd = httpd
            self.port = port
            self._session = uuid.uuid4().hex
            self._thread = threading.Thread(target=self._serve, name="mcp-http",
                                            daemon=True)
            self._thread.start()
            return {"ok": True, "port": port}
        self.last_error = last or "无可用端口"
        return {"ok": False, "port": 0, "error": self.last_error}

    def _serve(self):
        try:
            self._httpd.serve_forever(poll_interval=0.5)
        except Exception as e:
            self.last_error = "%s: %s" % (type(e).__name__, e)

    def stop(self):
        httpd, self._httpd = self._httpd, None
        self._thread = None
        self.port = 0
        if httpd is None:
            return
        try:
            httpd.shutdown()
        except Exception:
            _ = None
        try:
            httpd.server_close()
        except Exception:
            _ = None

    @property
    def running(self):
        return self._httpd is not None

    def url(self):
        return "http://%s:%d/mcp" % (self.host, self.port) if self.port else ""

    # ---- 协议
    def tools_schema(self):
        return self._tools

    def handle_message(self, msg):
        """单条 JSON-RPC；返回 (result_dict | None, is_notification)。"""
        if not isinstance(msg, dict):
            raise _RpcError(-32600, "invalid request")
        method = str(msg.get("method") or "")
        rid = msg.get("id", None)
        params = msg.get("params") or {}
        if not method:
            raise _RpcError(-32600, "missing method")
        notification = rid is None
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False},
                                 "resources": {}, "prompts": {}},
                "serverInfo": {"name": self.name, "version": self.version},
                "instructions": "小羽是本机的桌面伙伴。用 pet_say 让她说话，"
                                "用 pet_work 把进度演出来，用 pet_status 读状态。",
            }, notification
        if method.startswith("notifications/"):
            return None, True
        if method == "ping":
            return {}, notification
        if method == "tools/list":
            return {"tools": self.tools_schema()}, notification
        if method == "tools/call":
            name = str((params or {}).get("name") or "")
            args = (params or {}).get("arguments") or {}
            self.calls += 1
            try:
                text = self._dispatch(name, args if isinstance(args, dict) else {})
                return {"content": [{"type": "text", "text": str(text)}],
                        "isError": False}, notification
            except ToolError as e:
                return {"content": [{"type": "text", "text": str(e)}],
                        "isError": True}, notification
            except Exception as e:
                self.last_error = "%s: %s" % (type(e).__name__, e)
                return {"content": [{"type": "text", "text":
                                     "工具执行失败：%s: %s" % (type(e).__name__, e)}],
                        "isError": True}, notification
        if method in ("resources/list", "resources/templates/list"):
            return {"resources": []}, notification
        if method == "prompts/list":
            return {"prompts": []}, notification
        raise _RpcError(-32601, "method not found: %s" % method)


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _rpc_error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _make_handler(server: McpServer):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "XiaoyuPetMCP"

        def log_message(self, fmt, *args):      # 不往控制台/日志里刷访问记录
            return

        # ---- 工具方法
        def _send(self, code, body=b"", ctype="application/json; charset=utf-8",
                  extra=None):
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)
            except Exception:
                _ = None

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _read_body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except Exception:
                n = 0
            if n <= 0 or n > MAX_BODY:
                return b""
            return self.rfile.read(n)

        # ---- 路由
        def do_GET(self):
            path = (self.path or "/").split("?")[0]
            if path in ("/", "/index.html"):
                return self._landing()
            if path in ("/health", "/status.json"):
                return self._json({"ok": True, "server": server.name,
                                   "version": server.version,
                                   "port": server.port,
                                   "tools": [t.get("name") for t in server.tools_schema()],
                                   "calls": server.calls,
                                   "last_error": server.last_error})
            if path == "/mcp":
                # 不提供服务端主动推送流，按规范回 405 即可
                return self._send(405, b"", "text/plain; charset=utf-8")
            return self._send(404, b"", "text/plain; charset=utf-8")

        def do_DELETE(self):
            self._send(200, b"{}")

        def do_POST(self):
            path = (self.path or "/").split("?")[0]
            if path != "/mcp":
                return self._send(404, b"", "text/plain; charset=utf-8")
            if not server.slot_acquire():
                return self._json(_rpc_error(None, -32603,
                                             "服务忙：并发调用太多，稍后再试"), 503)
            try:
                try:
                    server.note_client(self.headers.get("User-Agent") or "")
                except Exception:
                    _ = None
                raw = self._read_body()
                if not raw:
                    return self._json(_rpc_error(None, -32700, "empty body"), 400)
                try:
                    payload = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    return self._json(_rpc_error(None, -32700, "parse error"), 400)
                batch = isinstance(payload, list)
                items = payload if batch else [payload]
                out = []
                for item in items:
                    rid = item.get("id", None) if isinstance(item, dict) else None
                    try:
                        result, note = server.handle_message(item)
                        if note or result is None:
                            continue
                        out.append({"jsonrpc": "2.0", "id": rid, "result": result})
                    except _RpcError as e:
                        out.append(_rpc_error(rid, e.code, e.message))
                    except Exception as e:
                        out.append(_rpc_error(rid, -32603, "%s: %s" % (type(e).__name__, e)))
                if not out:
                    return self._send(202, b"", "application/json; charset=utf-8")
                body = out if batch else out[0]
                self._json(body)
            finally:
                server.slot_release()

        def _landing(self):
            tools = "".join(
                "<li><code>%s</code> — %s</li>" % (
                    _esc(t.get("name")), _esc(t.get("description")))
                for t in server.tools_schema())
            html = (
                "<!doctype html><meta charset='utf-8'>"
                "<title>小羽 MCP</title>"
                "<body style='font:14px/1.7 system-ui;margin:32px;max-width:720px;"
                "color:#43382e;background:#fffaf5'>"
                "<h1 style='font-size:20px;margin:0 0 6px'>小羽 · 本机 MCP 服务</h1>"
                "<p style='color:#8b7a6b;margin:0 0 18px'>端口 <b>%d</b> · 版本 %s · "
                "已调用 %d 次<br>接口地址 <code>http://127.0.0.1:%d/mcp</code>"
                "（Streamable HTTP · JSON-RPC 2.0）</p>"
                "<h2 style='font-size:15px'>可用工具</h2><ul>%s</ul>"
                "<p style='color:#8b7a6b'>只监听 127.0.0.1，不对外网开放。</p>"
                "</body>" % (server.port, _esc(server.version), server.calls,
                             server.port, tools or "<li>（未注册）</li>"))
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")

    return Handler


def _esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))