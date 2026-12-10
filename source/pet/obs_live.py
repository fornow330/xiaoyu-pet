# -*- coding: utf-8 -*-
"""OBS 直播模式：本机给一个“免抠像”的透明画面源。

OBS 里加「浏览器」源，地址填 http://127.0.0.1:27421/obs 就能直接拿到
带透明通道的小羽，不需要推流、不需要绿幕、不需要虚拟摄像头。

实现上只有两件事：一个页面（canvas/img 收帧）和一条 SSE 帧流。
桌宠这边只在画面真的变了才推一帧，静止时不产生任何流量。
"""
from __future__ import annotations

import base64
import json
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>小羽 · OBS 源</title>
<style>
  html,body{margin:0;padding:0;background:transparent;overflow:hidden;}
  #stage{width:100vw;height:100vh;display:flex;align-items:flex-end;
         justify-content:center;}
  #v{max-width:100%;max-height:100%;object-fit:contain;
     image-rendering:auto;-webkit-user-drag:none;}
  #tip{position:fixed;left:8px;bottom:6px;font:12px system-ui;color:#8b7a6b;
       background:rgba(255,250,245,.82);padding:2px 8px;border-radius:8px;}
  body.solid #tip{display:none}
</style></head>
<body>
<div id="stage"><img id="v" alt=""></div>
<div id="tip">小羽直播源 · 已连接</div>
<script>
(function(){
  var img = document.getElementById('v');
  var q = new URLSearchParams(location.search);
  var bg = q.get('bg');
  if (bg) { document.body.style.background = bg; document.body.classList.add('solid'); }
  var scale = parseFloat(q.get('scale') || '1');
  if (scale > 0 && isFinite(scale)) { img.style.transform = 'scale(' + scale + ')'; }
  var es = new EventSource('/frames');
  es.onmessage = function(e){
    if (!e.data) return;
    img.src = 'data:image/png;base64,' + e.data;
  };
  es.onerror = function(){
    document.getElementById('tip').textContent = '小羽直播源 · 重连中';
  };
})();
</script>
</body></html>
"""


class _ExclusiveServer(ThreadingHTTPServer):
    """独占端口：Windows 的 SO_REUSEADDR 允许两个进程绑同一端口，必须禁掉。"""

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


class FrameHub:
    """最新一帧 + 版本号；推帧方和 SSE 消费方通过条件变量对接。"""

    def __init__(self):
        self._cv = threading.Condition()
        self._seq = 0
        self._data = ""
        self.size = (0, 0)
        self.clients = 0
        self.pushed = 0
        self.dropped = 0

    def publish(self, png_bytes, size=None):
        try:
            data = base64.b64encode(png_bytes).decode("ascii")
        except Exception:
            return
        with self._cv:
            # 没有观众就不留帧，省内存也省 base64 编码后的驻留
            if self.clients <= 0:
                self.dropped += 1
                return
            self._seq += 1
            self._data = data
            self.pushed += 1
            if size:
                self.size = (int(size[0]), int(size[1]))
            self._cv.notify_all()

    def wait(self, last_seq, timeout=15.0):
        """等到比 last_seq 新的一帧；超时返回 (last_seq, "")。"""
        with self._cv:
            if self._seq == last_seq:
                self._cv.wait(timeout)
            return self._seq, self._data


class ObsServer:
    def __init__(self, hub=None, host="127.0.0.1", port=27421, name="小羽"):
        self.hub = hub or FrameHub()
        self.host = host
        self.want_port = int(port)
        self.port = 0
        self.name = name
        self._httpd = None
        self._thread = None
        self.last_error = ""

    def start(self):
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
            self._thread = threading.Thread(target=self._serve, name="obs-http",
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

    def url(self, solid=None, scale=None):
        if not self.port:
            return ""
        base = "http://%s:%d/obs" % (self.host, self.port)
        extra = []
        if solid:
            extra.append("bg=%s" % str(solid).replace("#", "%23"))
        if scale:
            extra.append("scale=%s" % scale)
        return base + (("?" + "&".join(extra)) if extra else "")


def _make_handler(server: ObsServer):
    hub = server.hub

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "XiaoyuPetOBS"

        def log_message(self, fmt, *args):
            return

        def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)
            except Exception:
                _ = None

        def do_GET(self):
            path = (self.path or "/").split("?")[0]
            if path in ("/obs", "/", "/index.html"):
                return self._send(200, PAGE.encode("utf-8"),
                                  "text/html; charset=utf-8")
            if path == "/health":
                return self._send(200, json.dumps({
                    "ok": True, "port": server.port,
                    "clients": hub.clients, "pushed": hub.pushed,
                    "size": list(hub.size), "last_error": server.last_error,
                }, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")
            if path == "/frames":
                return self._stream()
            return self._send(404, b"not found")

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            hub.clients += 1
            last = 0
            try:
                self.wfile.write(b"retry: 1500\n\n")
                self.wfile.flush()
                while True:
                    seq, data = hub.wait(last, timeout=15.0)
                    if seq != last and data:
                        self.wfile.write(
                            ("data: %s\n\n" % data).encode("ascii"))
                        last = seq
                    else:
                        # 长连接保活；OBS 的浏览器源对这种注释帧不处理
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except Exception:
                _ = None
            finally:
                hub.clients = max(0, hub.clients - 1)

    return Handler


if __name__ == "__main__":      # 手动起一个空源，自测页面能否打开
    s = ObsServer()
    print(s.start())
    print(s.url())
    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        s.stop()