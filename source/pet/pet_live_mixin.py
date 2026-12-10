# -*- coding: utf-8 -*-
"""PetWindow 的直播投屏方法组（mixin）：给 OBS 一个免抠像的透明源。

开启后本机起一个 http://127.0.0.1:27421/obs 页面，OBS 加「浏览器」源
填这个地址就能直接拿到带透明通道的小羽，不需要绿幕、不需要推流。

只在画面真的变了才编码一帧（PNG + base64），静止时零流量零 CPU；
没有观众时连编码都不做。
"""
from __future__ import annotations

import time

from PyQt5.QtCore import QBuffer, QIODevice, QTimer

import obs_live
import pet_logging_core


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _act(trigger, action, detail="", status="ok"):
    fn = globals().get("log_action") or pet_logging_core.log_action
    try:
        fn(trigger, action, detail, status)
    except Exception:
        _ = None


class PetLiveMixin:
    def live_boot(self):
        self._live_srv = None
        self._live_last_key = None
        self._live_sig = None
        self._live_sig_at = 0.0
        self._live_pushed = 0
        self._live_t = QTimer(self)
        self._live_t.setInterval(50)          # 20fps 上限，真的变了才发
        self._live_t.timeout.connect(self._live_tick)
        if self.live_enabled():
            self.live_start(quiet=True)

    def live_enabled(self):
        try:
            return bool(CFG.get("live_on", False))
        except Exception:
            return False

    def live_start(self, quiet=False):
        if getattr(self, "_live_srv", None) is not None and self._live_srv.running:
            return True
        try:
            port = int(float(CFG.get("live_port") or 27421))
        except Exception:
            port = 27421
        srv = obs_live.ObsServer(host="127.0.0.1", port=port)
        res = srv.start()
        if not res.get("ok"):
            _act("直播", "启动失败", str(res.get("error") or ""), "failed")
            return False
        self._live_srv = srv
        self._live_sig = None
        timer = getattr(self, "_live_t", None)
        if timer is not None and not timer.isActive():
            timer.start()
        _act("直播", "透明源已开启", "地址=%s" % srv.url(), "ok")
        if not quiet:
            self.bubble.show_text(
                "直播叠加已开：在 OBS 里加「浏览器」源（需先装 OBS），地址填：\n%s\n只播她，不播桌面。"
                % srv.url(),
                self.tail_point(), 7000, speak=False, priority=2)
        return True

    def live_stop(self):
        srv = getattr(self, "_live_srv", None)
        timer = getattr(self, "_live_t", None)
        if timer is not None:
            try:
                timer.stop()
            except Exception:
                _ = None
        self._live_srv = None
        self._power_live_was = False      # 关掉后就别在醒来时又把定时器拉起来
        if srv is not None:
            try:
                srv.stop()
            except Exception:
                _ = None
            _act("直播", "透明源已关闭", "", "ok")

    def live_apply(self):
        """按配置开或关，供菜单/设置/MCP 共用。"""
        if self.live_enabled():
            return self.live_start()
        self.live_stop()
        return False

    def toggle_live(self):
        CFG["live_on"] = not self.live_enabled()
        try:
            save_cfg(CFG)
        except Exception:
            _ = None
        self.live_apply()
        try:
            self.build_menu()
        except Exception:
            _ = None

    def live_info(self):
        srv = getattr(self, "_live_srv", None)
        if srv is None or not srv.running:
            return {"on": False, "url": "", "clients": 0, "pushed": 0}
        return {"on": True, "url": srv.url(), "port": srv.port,
                "clients": int(srv.hub.clients), "pushed": int(srv.hub.pushed)}

    # ---- 出帧
    def _live_viewers(self):
        srv = getattr(self, "_live_srv", None)
        if srv is None or not srv.running:
            return 0
        try:
            return int(srv.hub.clients)
        except Exception:
            return 0

    STATIC_FORCE_SEC = 1.0      # 画面签名没变也最多停 1 秒，防止漏帧

    def _live_tick(self):
        srv = getattr(self, "_live_srv", None)
        if srv is None or not srv.running:
            return
        if srv.hub.clients <= 0:
            self._live_last_key = None      # 没人看就忘掉上一帧，回来时重发一次
            self._live_sig = None
            return
        if not self.isVisible():
            return
        # 先看“该不该画”：表情/呼吸/姿势都没动就跳过整次重绘，
        # 否则静止时也要 20 次/秒全画一遍。每秒至少强制一次兜底。
        sig = (str(getattr(self, "face", "")),
               int(round(float(getattr(self, "breath", 0.0)))),
               str(getattr(self, "cur", "")))
        now = time.time()
        if (sig == getattr(self, "_live_sig", None)
                and now - float(getattr(self, "_live_sig_at", 0.0)) < self.STATIC_FORCE_SEC):
            return
        try:
            pm = self.draw_pixmap()
        except Exception as e:
            pet_logging_core.log_exception("main.live_tick.draw", e, gap=120)
            return
        if pm is None or pm.isNull():
            return
        self._live_sig = sig
        self._live_sig_at = now
        key = (pm.cacheKey(), int(round(float(getattr(self, "breath", 0.0)))),
               str(getattr(self, "face", "")))
        if key == self._live_last_key:
            return
        try:
            img = pm.toImage()
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "PNG")
            data = bytes(buf.data())
            buf.close()
        except Exception as e:
            pet_logging_core.log_exception("main.live_tick.encode", e, gap=120)
            return
        srv.hub.publish(data, (img.width(), img.height()))
        self._live_last_key = key
        self._live_pushed = int(getattr(self, "_live_pushed", 0)) + 1

    def live_snapshot(self):
        """给 MCP/诊断读的一句话摘要。"""
        info = self.live_info()
        if not info.get("on"):
            return "未开启"
        return "%s · 观众 %d · 已推 %d 帧" % (
            info.get("url"), info.get("clients", 0), info.get("pushed", 0))


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetLiveMixin