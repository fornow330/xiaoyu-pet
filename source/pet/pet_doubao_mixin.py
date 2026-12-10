# -*- coding: utf-8 -*-
"""PetWindow 的豆包联动方法组（mixin）。

豆包桌面端可以挂 HTTP 自定义连接器，而小羽的 MCP 服务本身就是 127.0.0.1 上的
HTTP 端点——把地址填进豆包，那边的 AI 就能读她的状态、让她演动作。

这里负责：发现豆包、帮她把豆包开起来、把要填的几行摆到剪贴板、记住
"豆包真的调过我"（豆包第一次调 pet_doubao 就算连上，不用去猜它的配置）。
"""
from __future__ import annotations

import time

import doubao_link


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetDoubaoMixin:
    def doubao_link_info(self):
        srv = getattr(self, "_mcp_srv", None)
        url = srv.url() if srv is not None else ""
        found = doubao_link.probe()
        return {
            "name": doubao_link.CONNECTOR_NAME,
            "transport": doubao_link.TRANSPORT,
            "exe": found.get("exe") or "",
            "found": bool(found.get("exe")),
            "running": bool(found.get("running")),
            "on": bool(url),
            "url": url,
            "linked_at": CFG.get("doubao_link_at") or "",
            "linked": bool(CFG.get("doubao_link_at")),
        }

    def doubao_mark_linked(self, by="doubao"):
        """豆包那边调用了本机 MCP，就记一笔；这是"连上了"的最硬证据。"""
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        CFG["doubao_link_at"] = ts
        CFG["doubao_link_by"] = str(by or "doubao")
        try:
            save_cfg(CFG)
        except Exception:
            softlog.log_exception('doubao.mark_linked', gap=30)
        log_action("豆包", "连接成功", "调用来自 %s · %s" % (by, ts), "ok")
        return ts

    def doubao_spec(self):
        info = self.doubao_link_info()
        return doubao_link.connector_spec(info.get("url") or "")

    def _doubao_clipboard(self, text):
        try:
            QApplication.clipboard().setText(text)
            return True
        except Exception:
            softlog.log_exception('doubao.clipboard', gap=30)
            return False

    def connect_doubao(self, quiet=False):
        """一键连接：把服务开好、把豆包拉起来、要填的几行放进剪贴板。"""
        if not self.mcp_enabled():
            CFG["mcp_on"] = True
            try:
                save_cfg(CFG)
            except Exception:
                softlog.log_exception('doubao.save_cfg', gap=30)
        self.mcp_start(quiet=True)
        info = self.doubao_link_info()
        if not info.get("url"):
            self.bubble.show_text("MCP 没起来，先看一下端口是否被占。",
                                  self.tail_point(), 4000, speak=False)
            return {"ok": False, "why": "no-url"}
        ok, exe = doubao_link.ensure_running()
        text = doubao_link.copy_text(info["url"])
        self._doubao_clipboard(text)
        if not info.get("found"):
            head = "没在这台机器上找到豆包。"
            tail = "连接信息已经复制到剪贴板：\n%s" % info["url"]
        elif not ok:
            head = "找到豆包了，但没拉起来。"
            tail = "连接信息已复制，手动开一下豆包再粘：\n%s" % info["url"]
        else:
            head = "豆包连接信息准备好了（已复制到剪贴板）。"
            tail = "豆包里：插件·技能·伙伴 → +添加 → 新建自定义连接器，选 HTTP，粘贴即可。"
        if not quiet:
            self.bubble.show_text("%s\n%s" % (head, tail), self.tail_point(), 9000,
                                  speak=False, source="豆包", priority=2, force=True)
        log_action("豆包", "连接引导",
                   "发现=%s · 运行=%s · URL=%s" % (info.get("found"), ok, info["url"]),
                   "ok" if ok else "warn")
        try:
            self.build_menu()
        except Exception:
            _ = None
        return {"ok": bool(ok), "exe": exe, "url": info["url"], "clipboard": text}

    def doubao_probe_startup(self):
        """开机后看一眼：发现了豆包且一次没连过，就把连接信息摆出来。"""
        if not CFG.get("doubao_auto", True):
            return
        if CFG.get("doubao_link_at"):
            return
        info = self.doubao_link_info()
        if not info.get("found"):
            return
        self.connect_doubao(quiet=True)
        self.bubble.show_text("发现豆包了，连接信息已复制到剪贴板，\n去插件页粘一下就能连上。",
                              self.tail_point(), 7000, speak=False,
                              source="豆包", priority=1)
        CFG["doubao_hinted"] = True
        try:
            save_cfg(CFG)
        except Exception:
            _ = None

    def doubao_status_text(self):
        info = self.doubao_link_info()
        if info.get("linked"):
            return "已连 · %s" % str(info.get("linked_at") or "")[5:16]
        if not info.get("found"):
            return "没装豆包"
        if info.get("running"):
            return "可连（豆包在运行）"
        return "可连（豆包没开）"


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetDoubaoMixin
